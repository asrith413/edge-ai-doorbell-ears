"""Part 2: Audio Streaming & On-Board Feature Extraction (Member 2: Tejas Kurnool).

Streams all 144 one-second clips to the ESP32-S3 and reports:
- Checkpoint 2: Live streaming at configured speed (e.g. 4.0x or 1.0x) with PSRAM storage.
- Checkpoint 3: Board execution summary (frames_ok, bad_crc, seq_gaps, compute latency per frame).

Usage:
    python part2_stream.py [--speed 4.0] [--port COM3] [--baud 2000000]
"""
from __future__ import annotations

import argparse
import json
import os
import time
import zlib

import numpy as np

import doorbell as D
from board_link import board_session
from dataset import build_dataset
from stream_checks import stream_evidence

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(ROOT, "demo_stream_cache.json")


def main():
    parser = argparse.ArgumentParser(description="Part 2: Streaming & On-Board Features")
    parser.add_argument("--port", default="COM3", help="Serial port (default: COM3)")
    parser.add_argument("--speed", type=float, default=1.0, help="Stream speed multiplier (default: 1.0x)")
    parser.add_argument("--baud", type=int, default=2000000, help="UART baud rate (default: 2,000,000)")
    args = parser.parse_args()
    if not args.speed > 0 or not np.isfinite(args.speed):
        parser.error("--speed must be a finite positive number")

    print("\n" + "=" * 72)
    print(f"  PART 2: AUDIO STREAMING ({args.speed:.1f}x) & ON-BOARD FEATURE EXTRACTION")
    print("=" * 72)

    print("\n[+] Preparing Team 20 Audio Dataset (144 clips of 1 second)...")
    x = D.all_clips(fs=16000, antialias=True)
    q = D.quantise(x, 16, 1.0)
    payload = D.pack(q, 16)
    sent_crc = zlib.crc32(payload)

    print("    - Audio Duration:        144.0 seconds (144 clips)")
    print("    - Format & Scale:        16 kHz, int16, Scale S = 1.0, Anti-alias Filter ON")
    print(f"    - Payload Size:          {len(payload):,} bytes ({len(payload)//640:,} packets @ 320 spp)")
    print("    - Feature Spec:          30 ms window (480), 20 ms hop (320), 512-pt FFT, 40 Mel bands")
    print("    - Storage Target:        8 MB Octal PSRAM (store='psram')")
    print(f"    - Transmission Speed:    {args.speed:.1f}x ({144.0/args.speed:.1f} seconds transmission time)")
    print(f"    - UART Link Speed:       {args.baud:,} baud")

    print(f"\nConnecting to ESP32-S3 on {args.port}...")
    print("\n[+] Streaming audio in progress... (please observe board)")
    t0 = time.perf_counter()
    with board_session(args.port, args.baud) as b:
        r = b.stream(payload, fs=16000, fmt="i16", scale=1.0, win=480, hop=320, nfft=512,
                     mels=40, mfcc=0, feat=True, store="psram", max_bytes=len(payload),
                     speed=args.speed, samples_per_packet=320)
    wall_sec = time.perf_counter() - t0

    evidence = stream_evidence(r, len(x), 2)
    if not evidence["zero_loss"] or r["board"]["stored"] != len(payload):
        raise RuntimeError(f"Stream failed loss accounting: {evidence}")
    build_dataset(r["features"], r["first_sample"])

    print(f"[OK] Streaming completed in {wall_sec:.2f} seconds ({r['audio_seconds'] / wall_sec:.2f}x speedup).")

    # -------------------------------------------------------------------------
    # CHECKPOINT 3: Board Summary Metrics
    # -------------------------------------------------------------------------
    bd = r["board"]
    print("\n[+] CHECKPOINT 3: Board Execution Summary (Reported by Hardware):")
    print("    ------------------------------------------------------------")
    print(f"    Audio Packets Received:  {bd['frames_ok'] - 1:,} / {r['packets_sent']:,}")
    print(f"    Damaged Packets (bad_crc): {bd['bad_crc']}")
    print(f"    Missing Packets (seq_gaps):{bd['seq_gaps']}")
    print(f"    Audio Samples Processed: {bd['samples']:,} / 2,304,000")
    print(f"    Bytes Buffered in PSRAM: {bd['stored']:,} / {len(payload):,}")
    print(f"    Storage Full Flag:       {bd['store_full']}")
    print(f"    Feature Frames Sent:     {bd['features']:,} / 7,199")
    print(f"    Average Compute Latency: {bd['avg_us']:,} us per frame (Budget: 20,000 us -> {bd['avg_us']/200:.1f}% CPU)")
    print(f"    Peak Compute Latency:    {bd['max_us']:,} us per frame")
    print(f"    Hardware UART Errors:    {bd['uart_errors']}")
    print(f"    Stream Exit Reason:      '{bd['why']}'")
    print("    ------------------------------------------------------------")
    print(f"[OK] Checkpoints 2 & 3 verified: all packets received, {bd['avg_us']:,} us/frame.\n")

    # Save the measured counters for Part 4.
    cache = {
        "sent_crc": f"{sent_crc:08x}",
        "payload_len": len(payload),
        "packets_sent": r["packets_sent"],
        "expected_features": r["expected_features"],
        "received_features": len(r["features"]),
        "lost_features": r["lost_features"],
        "return_crc_errors": r["bad_crc_back"],
        "board": bd
    }
    with open(CACHE_FILE, "w") as f:
        json.dump(cache, f, indent=2)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, ValueError) as error:
        raise SystemExit(str(error)) from None
