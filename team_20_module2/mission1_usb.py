"""Measure the native USB CDC port (COM6) and merge with mission1.json."""
from __future__ import annotations

import json
import time

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import doorbell as D
from board_link import Board

ROOT = D.__file__.rsplit("\\", 1)[0] + "\\"
RES, FIG = ROOT + "results\\", ROOT + "figures\\"
PORT = "COM6"


def payload_for(seconds, fs, bits):
    from team_audio import get_clip
    x = np.resize(np.concatenate([get_clip(D.TEAM, c, fs=fs, antialias=True)
                                  for c in range(6)]), int(seconds * fs)).astype(np.float32)
    if bits == 32:
        return x.astype("<f4").tobytes(), "f32"
    q = D.quantise(x, bits, 1.0)
    return D.pack(q, bits), D.fmt_for(bits)


def main():
    b = Board(PORT, 921600)
    b.ping()
    out = {"port": PORT, "vid_pid": "303A:1001 (native USB CDC)",
           "note": "baud setting is ignored by USB CDC; port re-enumerated as COM6 after user reconnected the USB cable",
           "bauds": {}, "realtime": []}
    pl, fmt = payload_for(5, 16000, 16)
    b.stream(pl[: len(pl) // 10], fs=16000, fmt=fmt, feat=False, store="none", speed=0)
    for baud in (115200, 921600, 2000000):
        # board_link changes the PC speed; the board ignores it on USB CDC
        b.ser.baudrate = baud
        time.sleep(0.1)
        r = b.stream(pl, fs=16000, fmt=fmt, feat=False, store="none", speed=0,
                     samples_per_packet=320)
        out["bauds"][str(baud)] = dict(baud=baud, bytes_sent=r["bytes_sent"],
                                       send_seconds=r["send_seconds"],
                                       bytes_per_s=r["bytes_sent"] / r["send_seconds"])
        print(f"USB baud {baud:>8}: {out['bauds'][str(baud)]['bytes_per_s']/1000:.2f} kB/s")
    b.ser.baudrate = 921600

    for fs, bits in [(16000, 32), (16000, 16), (16000, 8), (8000, 16), (8000, 8)]:
        pl, fmt = payload_for(1, fs, bits)
        r = b.stream(pl, fs=fs, fmt=fmt, feat=False, store="none", speed=1.0,
                     samples_per_packet=max(64, fs // 50))
        row = dict(fs=fs, bits=bits, audio_s=r["audio_seconds"], send_s=r["send_seconds"],
                   ratio=r["send_seconds"] / r["audio_seconds"],
                   carries=r["send_seconds"] <= r["audio_seconds"] * 1.05)
        out["realtime"].append(row)
        print(f"USB {fs} Hz {bits}bit: ratio {row['ratio']:.2f} carries={row['carries']}")
    b.close()

    with open(RES + "mission1_usb.json", "w") as f:
        json.dump(out, f, indent=2)

    # merge into mission1.json and redraw the speed plot with both ports
    with open(RES + "mission1.json") as f:
        m1 = json.load(f)
    m1["usb"] = out
    m1["note"] = ("both ports measured: COM3 CH343 UART bridge and COM6 native USB CDC; "
                  "COM3 was unplugged when COM6 was connected, so the two were measured separately")
    with open(RES + "mission1.json", "w") as f:
        json.dump(m1, f, indent=2)

    xs = [int(k) for k in m1["bauds"]]
    ys = [m1["bauds"][k]["bytes_per_s"] for k in m1["bauds"]]
    uy = [out["bauds"][str(k)]["bytes_per_s"] for k in xs]
    fig, ax = plt.subplots(figsize=(7.5, 4.4))
    ax.plot(xs, ys, "o-", label="COM3 (CH343 UART bridge)")
    ax.plot(xs, uy, "s-", label="COM6 (native USB CDC)")
    ax.plot(xs, [x / 10 for x in xs], "--", label="UART limit = baud/10")
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("baud setting"); ax.set_ylabel("payload bytes / second")
    ax.set_title("Mission 1: measured throughput, both ports")
    ax.grid(True, which="both", alpha=0.3); ax.legend()
    fig.tight_layout(); fig.savefig(FIG + "m1_speed_baud.png", dpi=150); plt.close(fig)
    print("wrote results/mission1_usb.json, updated mission1.json and figure")


if __name__ == "__main__":
    main()
