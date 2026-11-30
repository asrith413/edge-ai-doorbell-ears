"""Mission 3 -- features on the board: windowing, log-mel, speed of compute."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import doorbell as D
from board_link import Board, board_session, describe_port
from stream_checks import stream_evidence, timing_summary
from team_audio import get_clip

ROOT = D.__file__.rsplit("\\", 1)[0] + "\\"
RESULTS, FIGURES = ROOT + "results\\", ROOT + "figures\\"
PORT = "COM3"


def open_at(baud=921600):
    b = Board(PORT, 921600)
    b.ping()
    if baud != 921600:
        b.set_baud(baud)
    return b


def close_reset(b, baud=921600):
    try:
        if baud != 921600:
            b.set_baud(921600)
    except Exception:
        pass
    b.close()


def run(baud, seconds=10, feat=True, win=480, hop=320, nfft=512, mels=40, mfcc=0,
        speed=1.0, sps=320):
    n = int(seconds * 16000)
    x = D.all_clips()[:n].astype(np.float32)
    q = D.quantise(x, 16, 1.0)
    payload = D.pack(q, 16)
    b = open_at(baud)
    try:
        r = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=win, hop=hop,
                     nfft=nfft, mels=mels, mfcc=mfcc, feat=feat, store="none",
                     speed=speed, samples_per_packet=sps)
    finally:
        close_reset(b, baud)
    return r


def measure_link(port, transport, baud, firmware, output):
    """Run the same 10-second real-time workload on either physical link."""
    port_info = describe_port(port, transport)
    audio = D.all_clips()[:10 * D.FS]
    q = D.quantise(audio, 16, 1.0)
    payload = D.pack(q, 16)
    with board_session(port, baud) as b:
        result = b.stream(payload, fs=D.FS, speed=1.0)
    evidence = stream_evidence(result, len(audio), 2)
    expected = np.arange(0, len(audio) - D.WIN + 1, D.HOP)
    aligned = np.array_equal(result["first_sample"], expected)
    tolerance = None
    if aligned:
        reference = D.features(D.dequantise(q, 16, 1.0))
        tolerance = float(np.max(np.abs(result["features"] - reference)))
    timing = timing_summary(result)
    budget = D.HOP * 1e6 / D.FS
    data = dict(port=port, transport=transport, baud=baud, firmware=firmware, budget_us=budget,
                stream=evidence, alignment_ok=aligned, max_difference_db=tolerance, **port_info, **timing)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"{transport} on {port}: {evidence['received_features']}/{len(expected)} features, "
          f"avg compute {timing['compute_us_avg']} us, median lag {timing['lag_ms_median']} ms. "
          f"Saved {output}")
    if firmware == "fft" and (not evidence["zero_loss"] or tolerance is None or not tolerance <= 0.05):
        raise RuntimeError("FFT capture failed loss, timestamp, or feature-tolerance checks")


def main():
    global PORT
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default=PORT)
    parser.add_argument("--compare-link", choices=("uart", "usb"))
    parser.add_argument("--baud", type=int)
    parser.add_argument("--firmware", choices=("fft", "starter"), default="fft",
                        help="Label the firmware already flashed on the board")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    PORT = args.port
    if args.compare_link:
        baud = args.baud or (2000000 if args.compare_link == "uart" else 921600)
        output = args.output or Path(__file__).resolve().parent / "results" / (
            f"mission3_{args.firmware}_{args.compare_link}.json"
        )
        measure_link(PORT, args.compare_link, baud, args.firmware, output)
        return
    out = {}
    # ------------------------------------------------ log-mel pictures per class
    fig, axs = plt.subplots(2, 3, figsize=(12, 6), sharex=True, sharey=True)
    picks = {}
    seen = set()
    for cid, lab in D.CLIPS:
        if lab not in seen:
            picks[lab] = cid
            seen.add(lab)
    for ax, lab in zip(axs.ravel(), D.CLASSES):
        x = get_clip(D.TEAM, picks[lab], fs=16000, antialias=True)
        F = D.features(x)
        im = ax.imshow(F.T, origin="lower", aspect="auto", cmap="magma",
                       extent=[0, len(x) / 16000, 0, 40])
        ax.set_title(f"{lab} (clip {picks[lab]})")
        ax.set_xlabel("time (s)"); ax.set_ylabel("mel band")
    fig.colorbar(im, ax=axs, label="dB")
    fig.suptitle("Mission 3: laptop log-mel features, one clip per class")
    fig.savefig(FIGURES + "m3_logmel_classes.png", dpi=150, bbox_inches="tight"); plt.close(fig)
    out["class_clips"] = {k: int(v) for k, v in picks.items()}

    # ------------------------------------------------ speed=1, features on, both ports
    out["speed1"] = []
    print("speed=1, 10 s, 40 log-mel, features on")
    for baud in (921600, 2000000):
        r = run(baud, seconds=10, feat=True, speed=1.0)
        row = dict(baud=baud, frames=len(r["features"]), expected=r["expected_features"],
                   lost=r["lost_features"], compute_us_avg=float(np.mean(r["compute_us"])),
                   compute_us_max=int(np.max(r["compute_us"])),
                   lag_ms_median=float(np.median(r["lag_s"]) * 1e3) if len(r["lag_s"]) else None,
                   lag_ms_max=float(np.max(r["lag_s"]) * 1e3) if len(r["lag_s"]) else None,
                   send_s=r["send_seconds"], board=r["board"])
        out["speed1"].append(row)
        print(f"  {baud:>8} baud: frames {row['frames']}/{row['expected']} lost {row['lost']}, "
              f"compute {row['compute_us_avg']:.0f} us (max {row['compute_us_max']}), "
              f"lag {row['lag_ms_median']:.1f}/{row['lag_ms_max']:.1f} ms")
        time.sleep(0.5)

    # ------------------------------------------------ fastest speed, feat off/on
    out["fastest"] = {}
    print("speed=0, 10 s, 2 Mbaud")
    for feat in (False, True):
        r = run(2000000, seconds=10, feat=feat, speed=0.0)
        row = dict(feat=feat, send_s=r["send_seconds"], audio_s=r["audio_seconds"],
                   speedup=r["audio_seconds"] / r["send_seconds"],
                   frames=len(r["features"]),
                   compute_us_avg=float(np.mean(r["compute_us"])) if feat else 0,
                   board=r["board"])
        out["fastest"]["feat=1" if feat else "feat=0"] = row
        print(f"  feat={int(feat)}: {row['speedup']:.2f}x real time "
              f"({row['audio_s']:.0f} s in {row['send_s']:.2f} s)")
        time.sleep(0.5)

    # ------------------------------------------------ alternative feature settings
    out["settings"] = {}
    print("alternative feature settings, 5 s, speed=1, 2 Mbaud")
    for name, kw in [("logmel40_30_20", dict(win=480, hop=320, nfft=512, mels=40, mfcc=0)),
                     ("mfcc13_25_10", dict(win=400, hop=160, nfft=512, mels=40, mfcc=13))]:
        r = run(2000000, seconds=5, feat=True, speed=1.0, **kw)
        fps = 16000 / kw["hop"]
        dim = kw["mfcc"] or kw["mels"]
        row = dict(frames=len(r["features"]), expected=r["expected_features"],
                   lost=r["lost_features"], dim=dim,
                   compute_us_avg=float(np.mean(r["compute_us"])),
                   compute_us_max=int(np.max(r["compute_us"])),
                   bytes_back_s=fps * (13 + 8 + 4 * dim), budget_us=1e6 / fps,
                   board=r["board"])
        out["settings"][name] = row
        print(f"  {name}: compute {row['compute_us_avg']:.0f} us / {row['budget_us']:.0f} us budget, "
              f"{row['bytes_back_s']:.0f} B/s back")
        time.sleep(0.5)

    # ------------------------------------------------ board vs NumPy on the same int16 samples
    x = get_clip(D.TEAM, 0, fs=16000, antialias=True)
    q = D.quantise(x, 16, 1.0)
    r = run(2000000, seconds=1, feat=True, speed=0.0)
    # run() streamed the first second of all clips (clip 0), so x is the same clip
    them = D.features(D.dequantise(q, 16, 1.0))
    n = min(len(r["features"]), len(them))
    diff = np.abs(r["features"][:n] - them[:n])
    out["board_vs_numpy"] = dict(frames=n, max_db=float(diff.max()), mean_db=float(diff.mean()),
                                 p99_db=float(np.percentile(diff, 99)))
    print(f"board vs NumPy (same int16 samples): max {diff.max():.5f} dB, "
          f"mean {diff.mean():.6f} dB over {n} frames")

    out["compute_before_us"] = 1855934
    out["compute_after_us"] = out["speed1"][0]["compute_us_avg"]
    out["speedup"] = out["compute_before_us"] / out["compute_after_us"]
    out["note_usb"] = ("native USB CDC port was not enumerated on this laptop; "
                       "both measurements are on the COM3 UART bridge")
    print(f"features.h: {out['compute_before_us']} us before -> "
          f"{out['compute_after_us']:.0f} us after ({out['speedup']:.0f}x faster)")

    with open(RESULTS + "mission3.json", "w") as f:
        json.dump(out, f, indent=2, default=lambda o: int(o) if isinstance(o, np.integer) else o)

    # compute time picture
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    names = ["starter\nDFT", "optimised\nFFT", "budget\n(hop 20 ms)"]
    vals = [out["compute_before_us"] / 1000, out["compute_after_us"] / 1000, 20.0]
    ax.bar(names, vals, color=["tab:red", "tab:green", "tab:gray"])
    ax.set_yscale("log"); ax.set_ylabel("milliseconds per frame")
    ax.set_title("Mission 3: compute time per feature frame (win 30 ms / hop 20 ms)")
    for i, v in enumerate(vals):
        ax.text(i, v * 1.15, f"{v:.2f} ms", ha="center")
    ax.grid(axis="y", alpha=0.3, which="both"); fig.tight_layout()
    fig.savefig(FIGURES + "m3_compute.png", dpi=150); plt.close(fig)
    print("wrote results/mission3.json and 2 figures")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError) as error:
        raise SystemExit(str(error)) from None
