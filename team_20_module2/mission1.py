"""Mission 1 -- the pipe: data rate and data type.

Measures what the COM (UART bridge) port really carries at 115200, 921600 and
2,000,000 baud, the cost of the 13-byte frame header, and whether each audio
format fits in real time.  The native USB port was not enumerated on this
laptop (only COM3 / CH343 was present), so the USB-CDC column is theoretical.
"""
from __future__ import annotations

import json
import time

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import doorbell as D
from board_link import Board
from team_audio import get_clip

PORT = "COM3"
BAUDS = [115200, 921600, 2000000]
SPS = 320
RESULTS = D.__file__.rsplit("\\", 1)[0] + "\\results\\"
FIGURES = D.__file__.rsplit("\\", 1)[0] + "\\figures\\"


def make_payload(seconds=5, fs=16000, bits=16, S=1.0):
    n = int(seconds * fs)
    x = np.concatenate([get_clip(D.TEAM, c, fs=fs, antialias=True) for c in range(6)])
    x = np.resize(x, n).astype(np.float32)
    if bits == 32:
        return x.astype("<f4").tobytes(), "f32", x
    q = D.quantise(x, bits, S)
    return D.pack(q, bits), D.fmt_for(bits), D.dequantise(q, bits, S)


def open_at(baud):
    b = Board(PORT, 921600)
    b.ping()
    if baud != 921600:
        b.set_baud(baud)
    return b


def measure(baud, seconds=5, sps=SPS, bits=16, fs=16000):
    payload, fmt, _ = make_payload(seconds, fs, bits)
    b = open_at(baud)
    try:
        b.stream(payload[: max(4096, len(payload) // 10)], fs=fs, fmt=fmt, scale=1.0,
                 win=480, hop=320, nfft=512, mels=40, feat=False, store="none",
                 speed=0, samples_per_packet=sps)                     # warm-up
        r = b.stream(payload, fs=fs, fmt=fmt, scale=1.0, win=480, hop=320, nfft=512,
                     mels=40, feat=False, store="none", speed=0,
                     samples_per_packet=sps)
        return dict(baud=baud, sps=sps, fmt=fmt, fs=fs, seconds=seconds,
                    bytes_sent=r["bytes_sent"], send_seconds=r["send_seconds"],
                    bytes_per_s=r["bytes_sent"] / r["send_seconds"],
                    packets=r["packets_sent"], board=r["board"])
    finally:
        try:
            b.set_baud(921600)
        except Exception:
            pass
        b.close()


def realtime_row(baud, fs, bits, S=1.0):
    seconds = 1.0
    payload, fmt, _ = make_payload(seconds, fs, bits, S)
    b = open_at(baud)
    try:
        r = b.stream(payload, fs=fs, fmt=fmt, scale=S, win=480, hop=320, nfft=512,
                     mels=40, feat=False, store="none", speed=1.0,
                     samples_per_packet=sps_for(fs))
        audio = r["audio_seconds"]
        return dict(baud=baud, fs=fs, bits=bits, bytes_per_s=len(payload) / audio,
                    audio_s=audio, send_s=r["send_seconds"],
                    ratio=r["send_seconds"] / audio,
                    carries=r["send_seconds"] <= audio * 1.05,
                    board=r["board"])
    finally:
        try:
            b.set_baud(921600)
        except Exception:
            pass
        b.close()


def sps_for(fs):
    return max(8, min(1024, fs // 50))


def main():
    out = {"port": PORT, "bauds": {}, "packet_sizes": [], "realtime": [],
           "note": "native USB port not enumerated; only COM3 CH343 present"}
    print("Ba-ud sweep (5 s of 16 kHz i16, feat=off, store=none, speed=0)")
    for baud in BAUDS:
        row = measure(baud)
        out["bauds"][str(baud)] = row
        print(f"  {baud:>8}: {row['bytes_per_s']/1000:8.2f} kB/s  ({row['send_seconds']:.2f} s)")
        time.sleep(0.3)

    print("Samples-per-packet sweep at 2 Mbaud (5 s, 16 kHz i16)")
    for sps in (8, 64, 320, 1024):
        row = measure(2000000, sps=sps)
        out["packet_sizes"].append(row)
        print(f"  sps={sps:>4}: {row['bytes_per_s']/1000:8.2f} kB/s  ({row['send_seconds']:.2f} s)")
        time.sleep(0.3)

    print("Real-time check at speed=1 (1 s of audio each)")
    combos = [(16000, 32), (16000, 16), (16000, 8), (8000, 16), (8000, 8)]
    for fs, bits in combos:
        for baud in BAUDS:
            row = realtime_row(baud, fs, bits)
            out["realtime"].append(row)
            print(f"  fs={fs} b{bits:>2} @ {baud:>8}: send {row['send_s']:.2f}s "
                  f"ratio {row['ratio']:.2f}  carries={row['carries']}")
            time.sleep(0.2)

    # Bytes per second the board sends back as features.
    nfft, mels, mfcc = 512, 40, 0
    fps = 16000 / 320
    out["features_back"] = {
        "frames_per_s": fps,
        "bytes_per_frame": 13 + 8 + 4 * mels,
        "bytes_per_s": fps * (13 + 8 + 4 * mels),
        "mfcc13_10ms": {
            "frames_per_s": 16000 / 160,
            "bytes_per_frame": 13 + 8 + 4 * 13,
            "bytes_per_s": (16000 / 160) * (13 + 8 + 4 * 13),
        },
    }

    with open(RESULTS + "mission1.json", "w") as f:
        json.dump(out, f, indent=2, default=lambda o: int(o) if isinstance(o, np.integer) else o)

    # ---- plot 1: measured throughput vs baud
    xs = [int(k) for k in out["bauds"]]
    ys = [out["bauds"][k]["bytes_per_s"] for k in out["bauds"]]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(xs, ys, "o-", label="measured COM3 (UART bridge)")
    ax.plot(xs, [x / 10 for x in xs], "--", label="UART limit = baud/10")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("baud"); ax.set_ylabel("payload bytes / second")
    ax.set_title("Mission 1: measured COM3 throughput")
    ax.grid(True, which="both", alpha=0.3); ax.legend()
    fig.tight_layout(); fig.savefig(FIGURES + "m1_speed_baud.png", dpi=150); plt.close(fig)

    # ---- plot 2: samples-per-packet
    sp = [r["sps"] for r in out["packet_sizes"]]
    th = [r["bytes_per_s"] / 1000 for r in out["packet_sizes"]]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    ax.plot(sp, th, "o-")
    ax.set_xscale("log"); ax.set_xlabel("samples per packet")
    ax.set_ylabel("effective kB/s (2 Mbaud)")
    ax.set_title("Mission 1: 13-byte frame overhead vs packet size")
    ax.grid(True, which="both", alpha=0.3)
    fig.tight_layout(); fig.savefig(FIGURES + "m1_packet_size.png", dpi=150); plt.close(fig)

    # ---- plot 3: real-time ratio
    fig, ax = plt.subplots(figsize=(8, 4.6))
    labels, ratios, colors = [], [], []
    for row in out["realtime"]:
        labels.append(f"{row['fs']//1000}k/{row['bits']}b\n{row['baud']//1000}k")
        ratios.append(row["ratio"])
        colors.append("tab:green" if row["carries"] else "tab:red")
    ax.bar(range(len(ratios)), ratios, color=colors)
    ax.axhline(1.0, color="black", ls="--", lw=1, label="real time")
    ax.set_xticks(range(len(labels))); ax.set_xticklabels(labels, fontsize=7)
    ax.set_ylabel("send time / audio time")
    ax.set_title("Mission 1: can each port carry each format at speed=1?")
    ax.legend(); fig.tight_layout(); fig.savefig(FIGURES + "m1_realtime.png", dpi=150); plt.close(fig)
    print("wrote results/mission1.json and 3 figures")


if __name__ == "__main__":
    main()
