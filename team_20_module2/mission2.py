"""Mission 2 -- sampling, quantisation and storage.

* alias peak in an 8 kHz stream with the anti-alias filter off
* SQNR for int16 and int8, on a word and on silence
* longest SRAM recording, PSRAM allocation, LittleFS SAVE and reboot test
"""
from __future__ import annotations

import argparse
import json
from contextlib import closing
from pathlib import Path
import time
import zlib

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import serial

import doorbell as D
from board_link import board_session, describe_port
from part3_flash import wait_for_reconnect
from stream_checks import stream_evidence
from team_audio import get_clip, _team

ROOT = Path(__file__).resolve().parent
RESULTS, FIGURES = ROOT / "results", ROOT / "figures"
PORT = "COM3"


def spectrum_db(x, fs):
    n = len(x)
    w = np.hanning(n)
    X = np.fft.rfft(x * w)
    f = np.fft.rfftfreq(n, 1.0 / fs)
    p = (np.abs(X) ** 2) / n
    return f, 10 * np.log10(np.maximum(p, 1e-20))


def peak(x, fs, fmin, fmax):
    f, db = spectrum_db(x, fs)
    band = (f >= fmin) & (f <= fmax)
    i = np.flatnonzero(band)[np.argmax(db[band])]
    if 0 < i < len(f) - 1:                      # parabolic interpolation on dB
        y0, y1, y2 = db[i - 1], db[i], db[i + 1]
        d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-30)
        return float(f[i] + d * (f[i + 1] - f[i])), float(db[i])
    return float(f[i]), float(db[i])


def sqnr(x, bits, S):
    q = D.quantise(x, bits, S)
    xh = D.dequantise(q, bits, S)
    sig = float(np.mean(np.asarray(x, dtype=np.float64) ** 2))
    err = float(np.mean((np.asarray(x, dtype=np.float64) - xh) ** 2))
    clip = float(np.mean(np.abs(np.asarray(x)) > S))
    return (10 * np.log10(sig / err) if err else float("inf")), clip, xh


def try_alloc(b, want, where):
    payload, fmt, _ = D.make_small_payload(1)
    try:
        b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320,
                 nfft=512, mels=40, feat=False, store=where, max_bytes=want, speed=0)
        return True, ""
    except RuntimeError as e:
        return False, str(e)


def reset_board(port):
    # UART bridge reset is a reboot. The physical power-cut check is in Mission 4.
    with serial.Serial(port, 921600, timeout=1) as ser:
        ser.setDTR(False)
        ser.setRTS(True)
        time.sleep(0.15)
        ser.setRTS(False)
        time.sleep(1.5)
    return wait_for_reconnect(port)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT, help="UART bridge used for the reboot check")
    parser.add_argument("--replace-recording", action="store_true",
                        help="Allow the short SAVE test to replace an existing flash recording")
    args = parser.parse_args()
    describe_port(args.port, "uart")
    out = {"port": args.port}
    team = _team(D.TEAM)
    out["room"] = team
    silence_id = 5 * 24
    word_id = 0

    # ---------------------------------------------------- A: anti-alias spectra
    x48 = get_clip(D.TEAM, silence_id, fs=48000, antialias=False)
    x8n = get_clip(D.TEAM, silence_id, fs=8000, antialias=False)
    x8f = get_clip(D.TEAM, silence_id, fs=8000, antialias=True)
    ft, _ = peak(x48, 48000, 4000, 10000)
    fa, dba = peak(x8n, 8000, 200, 3900)
    faf, dbaf = peak(x8f, 8000, 200, 3900)
    alias_pred = abs(team["whine"] - 8000.0 * round(team["whine"] / 8000.0))
    out["antialias"] = dict(whine_true_hz=team["whine"], peak_48k_hz=ft,
                            alias_measured_hz=fa, alias_predicted_hz=alias_pred,
                            alias_db=dba, filtered_peak_hz=faf, filtered_peak_db=dbaf,
                            attenuation_db=dba - dbaf)
    print("A  whine %.1f Hz -> 8k unfiltered alias %.1f Hz (predicted %.1f), "
          "filtered peak %.1f (%.1f dB lower)" %
          (team["whine"], fa, alias_pred, faf, dba - dbaf))

    fig, axs = plt.subplots(1, 3, figsize=(13, 3.8))
    for ax, (x, fs, title) in zip(axs, [(x48, 48000, "48 kHz, no filter"),
                                        (x8n, 8000, "8 kHz, no filter"),
                                        (x8f, 8000, "8 kHz, anti-alias on")]):
        f, db = spectrum_db(x, fs)
        ax.plot(f / 1000, db, lw=0.7)
        ax.set_xlabel("kHz"); ax.set_ylabel("dB"); ax.set_title(title)
        ax.grid(alpha=0.3); ax.set_xlim(0, fs / 2000)
    axs[0].axvline(team["whine"] / 1000, color="r", ls="--", lw=1)
    axs[1].axvline(fa / 1000, color="r", ls="--", lw=1)
    axs[2].axvline(fa / 1000, color="r", ls="--", lw=1)
    fig.suptitle("Mission 2: the regulator whine and its alias")
    fig.tight_layout(); fig.savefig(FIGURES / "m2_spectra.png", dpi=150); plt.close(fig)

    # ---------------------------------------------------- B: SQNR
    xw = get_clip(D.TEAM, word_id, fs=16000, antialias=True)
    xs = get_clip(D.TEAM, silence_id, fs=16000, antialias=True)
    settings = [(16, 1.0), (8, 1.0), (8, 0.5), (8, 0.25)]
    out["sqnr"] = []
    print("B  SQNR")
    for name, x in [("word", xw), ("silence", xs)]:
        for bits, S in settings:
            v, clip, _ = sqnr(x, bits, S)
            out["sqnr"].append(dict(clip=name, bits=bits, S=S, sqnr_db=v, clipped=clip))
            print(f"   {name:7s} {bits:2d}-bit S={S:<5} {v:8.2f} dB  clipped {clip*100:5.2f}%")

    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    labels = [f"{r['clip']}\n{r['bits']}b S={r['S']}" for r in out["sqnr"]]
    ax.bar(range(len(labels)), [r["sqnr_db"] for r in out["sqnr"]],
           color=["tab:blue" if r["clip"] == "word" else "tab:orange" for r in out["sqnr"]])
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("SQNR (dB)"); ax.set_title("Mission 2: measured SQNR")
    ax.grid(axis="y", alpha=0.3); fig.tight_layout()
    fig.savefig(FIGURES / "m2_sqnr.png", dpi=150); plt.close(fig)

    # ---------------------------------------------------- C: storage
    with board_session(args.port) as b:
        previous = b.crc("flash")
        if previous.get("n", 0) and not args.replace_recording:
            raise RuntimeError("Flash already contains a recording. Use Mission 4 to verify it, "
                               "or --replace-recording to run the short SAVE experiment.")
        info = b.info()
        out["info_before"] = info
        lo, hi = 0, (info["heap_largest"] // 4096 + 1) * 4096
        while hi - lo > 4096:
            mid = ((lo + hi) // 2 // 4096) * 4096
            ok, _ = try_alloc(b, mid, "sram")
            if ok:
                lo = mid
            else:
                hi = mid
            time.sleep(0.05)
        best = lo
        b.free()
        out["sram_max_bytes"] = best
        out["sram_seconds_i16"] = best / (16000 * 2)
        out["sram_seconds_i8"] = best / 16000
        print(f"C  longest SRAM recording: {best} bytes = {best/32000:.2f} s i16 "
              f"({best/16000:.2f} s i8); INFO heap_largest={info['heap_largest']}")

        psram_sizes = {}
        for want in (1_000_000, 4_608_000, 7_500_000, 9_000_000):
            ok, msg = try_alloc(b, want, "psram")
            psram_sizes[str(want)] = dict(ok=ok, msg=msg)
            print(f"   PSRAM max={want:>9}: {'OK' if ok else 'FAIL ' + msg.strip()}")
            time.sleep(0.05)
        b.free()
        out["psram_alloc"] = psram_sizes
        out["flash_needed_144_i16"] = 144 * 16000 * 2
        out["flash_free_at_start"] = info["fs_total"] - info["fs_used"]

        # SAVE + power-cut persistence on a short recording (3 clips)
        payload = D.pack(D.quantise(np.concatenate(
            [get_clip(D.TEAM, c, fs=16000, antialias=True) for c in range(3)]), 16, 1.0), 16)
        r = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320, nfft=512,
                     mels=40, feat=False, store="psram", max_bytes=len(payload), speed=0)
        sent_crc = zlib.crc32(payload)
        if not stream_evidence(r, len(payload) // 2, 2)["zero_loss"]:
            raise RuntimeError("The short SAVE test did not receive the full stream")
        rep = b.save()
        flash_crc = b.crc("flash")
        psram_crc = b.crc("psram")
        dump = b.dump("flash")
        out["save"] = dict(sent_bytes=len(payload), sent_crc=f"{sent_crc:08x}",
                           save=rep, flash=flash_crc, psram=psram_crc,
                           dump_ok=dump == payload, psram_dump_ok=b.dump("psram") == payload,
                           board=r["board"], info_after_save=b.info())
        if not (out["save"]["dump_ok"] and out["save"]["psram_dump_ok"]):
            raise RuntimeError("The received recording differs from the original bytes")
        print(f"C  SAVE n={rep.get('n')} us={rep.get('us')} crc={rep.get('crc')}  "
              f"flash crc={flash_crc.get('crc')}  dump_ok={out['save']['dump_ok']}")

    with closing(reset_board(args.port)) as b:
        out["after_reset"] = dict(flash=b.crc("flash"), psram=b.crc("psram"), sram=b.crc("sram"),
                                  flash_dump_ok=b.dump("flash") == payload,
                                  psram_dump_len=len(b.dump("psram")), info=b.info())
    after = out["after_reset"]
    if not after["flash_dump_ok"] or after["psram_dump_len"] != 0:
        raise RuntimeError("The short recording failed reboot verification")
    print("C  after reboot: flash", after["flash"], "psram", after["psram"])


    with open(RESULTS / "mission2.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, default=lambda o: int(o) if isinstance(o, np.integer) else o)

    # storage bar chart
    fig, ax = plt.subplots(figsize=(7.5, 3.8))
    names = ["SRAM max\n(i16)", "PSRAM\n(8 MB)", "Flash FS\n(7.2 MB)", "144 clips\ni16 (4.61 MB)"]
    vals = [best / 1e6, 8.0, info["fs_total"] / 1e6, 4.608]
    ax.bar(names, vals, color=["tab:red", "tab:green", "tab:blue", "tab:gray"])
    ax.set_ylabel("MB"); ax.set_title("Mission 2: where the recording can live")
    ax.grid(axis="y", alpha=0.3); fig.tight_layout()
    fig.savefig(FIGURES / "m2_storage.png", dpi=150); plt.close(fig)
    print("wrote results/mission2.json and 3 figures")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError) as error:
        raise SystemExit(str(error)) from None
