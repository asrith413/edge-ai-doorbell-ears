"""Mission 4 -- nothing lost: full 144-clip run, loss accounting and dataset."""
from __future__ import annotations

import collections
import json
import time
import zlib

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import serial

import doorbell as D
from board_link import Board
from team_audio import get_clip

ROOT = D.__file__.rsplit("\\", 1)[0] + "\\"
RESULTS, FIGURES = ROOT + "results\\", ROOT + "figures\\"
PORT = "COM3"
SPS = 320


def open_at(baud=921600):
    for try_baud in (921600, 2000000, 115200):
        try:
            b = Board(PORT, try_baud)
            if b.ping():
                if baud != try_baud:
                    b.set_baud(baud)
                return b
            try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()
        except Exception:
            pass
    raise RuntimeError(f"cannot connect to board on {PORT}")


def dump_retry(b, where, tries=4):
    last = None
    for i in range(tries):
        try:
            return b.dump(where)
        except Exception as e:                  # a long UART dump can lose the tail
            last = e
            print(f"  dump {where} retry {i+1}/{tries}: {e}")
            time.sleep(1.0)
    raise last


def save_out(out, path):
    with open(path, "w") as f:
        json.dump(out, f, indent=2,
                  default=lambda o: int(o) if isinstance(o, np.integer) else o)


def reset_and_open(baud=921600):
    s = serial.Serial(PORT, 921600, timeout=1)
    s.setDTR(False); s.setRTS(True); time.sleep(0.15)
    s.setRTS(False); s.setDTR(False); time.sleep(1.5); s.close()
    for _ in range(12):
        try:
            b = Board(PORT, 921600)
            if b.ping():
                if baud != 921600:
                    b.set_baud(baud)
                return b
            try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()
        except Exception:
            pass
        time.sleep(0.5)
    raise RuntimeError("board did not answer after reset")


def main():
    out = {"predictions": {
        "packets": 144 * 16000 // SPS,
        "samples": 144 * 16000,
        "feature_frames": 1 + (144 * 16000 - 480) // 320,
        "bytes": 144 * 16000 * 2,
    }}
    x = D.all_clips()
    q = D.quantise(x, 16, 1.0)
    payload = D.pack(q, 16)
    print(f"payload {len(payload)} bytes, {len(payload)//(SPS*2)} packets, "
          f"{out['predictions']['feature_frames']} expected feature frames")

    # ------------------------------------------------------------ full run at speed=1
    b = open_at(2_000_000)
    t0 = time.perf_counter()
    r = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320, nfft=512,
                 mels=40, mfcc=0, feat=True, store="psram", max_bytes=len(payload),
                 speed=1.0, samples_per_packet=SPS)
    wall = time.perf_counter() - t0
    bd = r["board"]
    out["full_run"] = dict(
        packets_sent=r["packets_sent"], bytes_sent=r["bytes_sent"],
        send_seconds=r["send_seconds"], wall_s=wall, audio_seconds=r["audio_seconds"],
        expected_features=r["expected_features"], received_features=len(r["features"]),
        lost_features=r["lost_features"], bad_crc_back=r["bad_crc_back"],
        frames_ok=bd["frames_ok"], seq_gaps=bd["seq_gaps"], bad_crc=bd["bad_crc"],
        bad_len=bd["bad_len"], dup=bd["dup"], samples=bd["samples"],
        stored=bd["stored"], store_full=bd["store_full"], features=bd["features"],
        uart_errors=bd["uart_errors"], avg_us=bd["avg_us"], max_us=bd["max_us"],
        why=bd["why"])
    f = out["full_run"]
    print(f"full run: {f['packets_sent']} packets, {f['received_features']}/{f['expected_features']} frames, "
          f"lost {f['lost_features']}, seq_gaps {f['seq_gaps']}, bad_crc {f['bad_crc']}, "
          f"samples {f['samples']}, stored {f['stored']}, uart_errors {f['uart_errors']}")

    # ------------------------------------------------------------ SAVE + flash check
    sent_crc = zlib.crc32(payload)
    rep = b.save()
    flash = b.crc("flash")
    info = b.info()
    out["save"] = dict(sent_crc=f"{sent_crc:08x}", reply=rep, flash=flash, info=info,
                       fits=rep.get("n") == len(payload),
                       crc_ok=rep.get("crc") == sent_crc,
                       dump_crc_ok=flash.get("crc") == sent_crc,
                       fs_room_left=info["fs_total"] - info["fs_used"])
    print(f"SAVE {rep}  crc_ok={out['save']['crc_ok']}  "
          f"fs used {info['fs_used']} of {info['fs_total']} (room {out['save']['fs_room_left']})")

    # dump the whole flash file and compare byte for byte
    dump = dump_retry(b, "flash")
    out["save"]["dump_bytes"] = len(dump)
    out["save"]["dump_ok"] = dump == payload
    print(f"dump flash: {len(dump)} bytes, identical={out['save']['dump_ok']}")
    b.free(); b.close()

    # ------------------------------------------------------------ power cycle
    b = reset_and_open(2_000_000)
    out["after_power_cycle"] = dict(
        flash=b.crc("flash"), psram=b.crc("psram"),
        flash_dump_ok=dump_retry(b, "flash") == payload,
        psram_dump_len=len(b.dump("psram")), info=b.info())
    print("after power-cycle:", out["after_power_cycle"]["flash"],
          "flash_dump_ok", out["after_power_cycle"]["flash_dump_ok"],
          "psram_dump_len", out["after_power_cycle"]["psram_dump_len"])
    b.set_baud(921600)
    b.free(); b.close()

    # ------------------------------------------------------------ dataset
    keep, cid, labels = D.label_frames(r["first_sample"], win=480)
    feats = r["features"]
    out["dataset"] = dict(
        total_frames=len(feats), kept_frames=int(keep.sum()),
        dropped_straddling=int((~keep).sum()),
        per_class={k: int(v) for k, v in collections.Counter(labels[keep]).items()})
    np.savez_compressed(
        ROOT + "team_20_features_i16_16k.npz",
        features=feats[keep].astype(np.float32),
        label=np.asarray(labels[keep], dtype="U8"),
        clip_id=cid[keep].astype(np.int32),
        first_sample=r["first_sample"][keep].astype(np.int64),
        features_all=feats.astype(np.float32),
        first_sample_all=r["first_sample"].astype(np.int64),
        fs=np.int32(16000), win=np.int32(480), hop=np.int32(320), nfft=np.int32(512),
        mels=np.int32(40), fmt=np.array("i16"), scale=np.float32(1.0),
        team=np.int32(D.TEAM))
    print("dataset:", out["dataset"])

    # ------------------------------------------------------------ skip test
    print("skip=(10,11,200) full stream at speed=0")
    b = open_at(2_000_000)
    r2 = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320, nfft=512,
                  mels=40, mfcc=0, feat=True, store="none", speed=0.0,
                  samples_per_packet=SPS, skip=(10, 11, 200))
    bd2 = r2["board"]
    fs2 = r2["first_sample"]
    keep2, cid2, lab2 = D.label_frames(fs2, win=480)
    out["skip"] = dict(
        skip=[10, 11, 200], packets_sent=r2["packets_sent"],
        frames_ok=bd2["frames_ok"], seq_gaps=bd2["seq_gaps"], bad_crc=bd2["bad_crc"],
        samples=bd2["samples"], expected_features=r2["expected_features"],
        received_features=len(r2["features"]), lost_features=r2["lost_features"],
        first_sample_non_multiple=int(np.sum(fs2 % SPS != 0)),
        lost_samples_expected=3 * SPS,
        per_class={k: int(v) for k, v in collections.Counter(lab2[keep2]).items()},
        first_samples_around_gap1=[int(v) for v in fs2 if 2400 <= v <= 4200][:10],
        first_samples_around_gap2=[int(v) for v in fs2 if 62500 <= v <= 65500][:10])
    print(f"skip: packets_sent {out['skip']['packets_sent']}, seq_gaps {out['skip']['seq_gaps']}, "
          f"samples {out['skip']['samples']}, frames {out['skip']['received_features']}/"
          f"{out['skip']['expected_features']}, lost {out['skip']['lost_features']}, "
          f"non-multiple first_sample {out['skip']['first_sample_non_multiple']}")
    try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()

    # ------------------------------------------------------------ fastest zero-loss speed
    payload5 = payload[: 5 * 16000 * 2]
    out["speed_search"] = []
    for baud in (921600, 2_000_000):
        b = open_at(baud)
        try:
            for speed in (1.0, 2.0, 3.0, 4.0, 6.0, 8.0, 12.0):
                if baud == 921600 and speed > 4.0:
                    continue
                rr = b.stream(payload5, fs=16000, fmt="i16", scale=1.0, win=480, hop=320,
                              nfft=512, mels=40, mfcc=0, feat=True, store="none",
                              speed=speed, samples_per_packet=SPS)
                bb = rr["board"] or {}
                row = dict(baud=baud, speed=speed, send_s=rr["send_seconds"],
                           audio_s=rr["audio_seconds"], lost=rr["lost_features"],
                           seq_gaps=bb.get("seq_gaps", -1), bad_crc=bb.get("bad_crc", -1),
                           uart_errors=bb.get("uart_errors", -1), avg_us=bb.get("avg_us", -1),
                           summary=rr["board"] is not None)
                out["speed_search"].append(row)
                print(f"  {baud} baud speed={speed:>4}: send {row['send_s']:.2f}s, "
                      f"lost {row['lost']}, gaps {row['seq_gaps']}, crc {row['bad_crc']}, "
                      f"uart_err {row['uart_errors']}")
                time.sleep(0.2)
        finally:
            try:
                b.set_baud(921600)
            except Exception:
                pass
            try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()
        zero = [r for r in out["speed_search"] if r["baud"] == baud and r["lost"] == 0
                and r["seq_gaps"] == 0 and r["bad_crc"] == 0]
        out[f"fastest_zero_loss_{baud}"] = max(r["speed"] for r in zero) if zero else None
        print(f"  fastest zero-loss on {baud}: {out[f'fastest_zero_loss_{baud}']}x")

    with open(RESULTS + "mission4.json", "w") as f:
        json.dump(out, f, indent=2, default=lambda o: int(o) if isinstance(o, np.integer) else o)

    # ------------------------------------------------------------ pictures
    fig, ax = plt.subplots(figsize=(11, 3.4))
    ax.eventplot(r["first_sample"] / 16000.0, colors="tab:blue", lineoffsets=1, linelengths=0.6)
    ax.set_xlim(0, 144); ax.set_yticks([]); ax.set_xlabel("clip time (s)")
    ax.set_title(f"Mission 4: {len(r['first_sample'])} feature frames, "
                 f"{f['lost_features']} lost, {f['seq_gaps']} seq gaps")
    fig.tight_layout(); fig.savefig(FIGURES + "m4_frames.png", dpi=150); plt.close(fig)

    cmap = {lab: i for i, lab in enumerate(D.CLASSES)}
    fig, ax = plt.subplots(figsize=(11, 3.2))
    ax.scatter(r["first_sample"][keep] / 16000, [cmap[l] for l in labels[keep]],
               s=2, c=[cmap[l] for l in labels[keep]], cmap="tab10")
    ax.set_yticks(range(len(D.CLASSES))); ax.set_yticklabels(D.CLASSES)
    ax.set_xlim(0, 144); ax.set_xlabel("clip time (s)")
    ax.set_title("Mission 4: labelled dataset after dropping straddling frames")
    fig.tight_layout(); fig.savefig(FIGURES + "m4_labels.png", dpi=150); plt.close(fig)
    print("wrote results/mission4.json, dataset and 2 figures")


if __name__ == "__main__":
    main()

