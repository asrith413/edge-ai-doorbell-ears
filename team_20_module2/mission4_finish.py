"""Finish Mission 4: skip test, speed search and figures on the reconnected board."""
from __future__ import annotations

import collections
import json
import time

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import serial.tools.list_ports

import doorbell as D
from board_link import Board

ROOT = D.__file__.rsplit("\\", 1)[0] + "\\"
RES, FIG = ROOT + "results\\", ROOT + "figures\\"
SPS = 320


def pick_port():
    ports = list(serial.tools.list_ports.comports())
    for p in ports:
        if "303A" in p.hwid or "USB Serial Device" in p.description:
            return p.device
    return ports[0].device if ports else None


PORT = pick_port()


def main():
    with open(RES + "mission4.json") as f:
        out = json.load(f)
    x = D.all_clips()
    payload = D.pack(D.quantise(x, 16, 1.0), 16)

    print("port", PORT)
    b = Board(PORT, 921600)
    b.ping()
    t0 = time.perf_counter()
    r2 = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320,
                  nfft=512, mels=40, mfcc=0, feat=True, store="none", speed=0.0,
                  samples_per_packet=SPS, skip=(10, 11, 200))
    bd = r2["board"] or {}
    fs2 = r2["first_sample"]
    keep2, cid2, lab2 = D.label_frames(fs2, win=480)
    out["skip"] = dict(
        port=PORT, skip=[10, 11, 200], packets_sent=r2["packets_sent"],
        frames_ok=bd.get("frames_ok"), seq_gaps=bd.get("seq_gaps"),
        bad_crc=bd.get("bad_crc"), samples=bd.get("samples"),
        expected_features=r2["expected_features"],
        received_features=len(r2["features"]), lost_features=r2["lost_features"],
        lost_samples_expected=3 * SPS,
        first_sample_non_multiple=int(np.sum(fs2 % SPS != 0)),
        per_class={k: int(v) for k, v in collections.Counter(lab2[keep2]).items()},
        first_samples_around_gap1=[int(v) for v in fs2 if 2400 <= v <= 4200][:10],
        first_samples_around_gap2=[int(v) for v in fs2 if 62500 <= v <= 65500][:10],
        seconds=time.perf_counter() - t0)
    print("skip:", {k: out["skip"][k] for k in
                    ["packets_sent", "seq_gaps", "samples", "received_features",
                     "lost_features", "first_sample_non_multiple"]})
    b.close(); time.sleep(0.5)

    payload5 = payload[: 5 * 16000 * 2]
    out["speed_search"] = []
    b = Board(PORT, 921600)
    b.ping()
    try:
        for speed in (1.0, 2.0, 4.0, 8.0, 12.0, 16.0):
            rr = b.stream(payload5, fs=16000, fmt="i16", scale=1.0, win=480, hop=320,
                          nfft=512, mels=40, mfcc=0, feat=True, store="none",
                          speed=speed, samples_per_packet=SPS)
            bb = rr["board"] or {}
            row = dict(port=PORT, speed=speed, send_s=rr["send_seconds"],
                       audio_s=rr["audio_seconds"], lost=rr["lost_features"],
                       seq_gaps=bb.get("seq_gaps", -1), bad_crc=bb.get("bad_crc", -1),
                       uart_errors=bb.get("uart_errors", -1),
                       avg_us=bb.get("avg_us", -1), summary=rr["board"] is not None)
            out["speed_search"].append(row)
            print(f"speed {speed:>4}: send {row['send_s']:.2f}s, lost {row['lost']}, "
                  f"gaps {row['seq_gaps']}, crc {row['bad_crc']}, uart_err {row['uart_errors']}")
            time.sleep(0.3)
    finally:
        b.close()
    zero = [r for r in out["speed_search"] if r["lost"] == 0 and r["seq_gaps"] == 0
            and r["bad_crc"] == 0]
    out[f"fastest_zero_loss_{PORT}"] = max((r["speed"] for r in zero), default=None)
    out["fastest_zero_loss_note"] = (
        "COM3 CH343 was unplugged when the native USB port was reconnected; COM3 "
        "throughput measured in mission1.json implies ~5.8x real time, but the "
        "zero-loss search on COM3 was not repeated.")
    print("fastest zero-loss on", PORT, out[f"fastest_zero_loss_{PORT}"])

    # figures from the saved dataset (no board needed)
    d = np.load(ROOT + "team_20_features_i16_16k.npz")
    first = d["first_sample_all"]
    keep, cid, labels = D.label_frames(first, win=480)
    fig, ax = plt.subplots(figsize=(11, 3.4))
    ax.eventplot(first / 16000.0, colors="tab:blue", lineoffsets=1, linelengths=0.6)
    ax.set_xlim(0, 144); ax.set_yticks([]); ax.set_xlabel("clip time (s)")
    ax.set_title(f"Mission 4: {len(first)} feature frames, 0 lost, 0 seq gaps")
    fig.tight_layout(); fig.savefig(FIG + "m4_frames.png", dpi=150); plt.close(fig)

    cmap = {lab: i for i, lab in enumerate(D.CLASSES)}
    fig, ax = plt.subplots(figsize=(11, 3.2))
    v = [cmap[l] for l in labels[keep]]
    ax.scatter(first[keep] / 16000, v, s=2, c=v, cmap="tab10")
    ax.set_yticks(range(len(D.CLASSES))); ax.set_yticklabels(D.CLASSES)
    ax.set_xlim(0, 144); ax.set_xlabel("clip time (s)")
    ax.set_title("Mission 4: labelled dataset after dropping straddling frames")
    fig.tight_layout(); fig.savefig(FIG + "m4_labels.png", dpi=150); plt.close(fig)

    with open(RES + "mission4.json", "w") as f:
        json.dump(out, f, indent=2)
    print("mission4.json updated")


if __name__ == "__main__":
    main()
