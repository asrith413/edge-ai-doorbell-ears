"""Run the seven Team 20 checkpoints in one interactive demo."""

import argparse
import math
from pathlib import Path

import numpy as np

import doorbell as D
from board_link import board_session
from dataset import DATASET_NAME, build_dataset, verify_archive
from part3_flash import prompt_for_power_cycle, save_recording, verify_saved_recording
from stream_checks import stream_evidence

ROOT = Path(__file__).resolve().parent


def run_demo(port="COM3", speed=1.0, baud=2000000):
    archive = verify_archive(ROOT / DATASET_NAME)
    audio = D.all_clips()
    payload = D.pack(D.quantise(audio, 16, 1.0), 16)
    with board_session(port, baud) as b:
        print(f"CHECKPOINT 1 | BOARD MEMORY | {port}")
        info = b.info()
        print(f"{info['cpu_mhz']} MHz | {info['psram_size']:,} B PSRAM | "
              f"{info['fs_total']:,} B LittleFS")
        print(f"\nCHECKPOINT 2 | STREAM {len(D.CLIPS)} CLIPS AT {speed:g}x", flush=True)
        result = b.stream(payload, fs=D.FS, store="psram", speed=speed)
        evidence = stream_evidence(result, len(audio), 2)
        if not evidence["zero_loss"] or result["board"]["stored"] != len(payload):
            raise RuntimeError(f"Stream failed loss accounting: {evidence}")
        live = build_dataset(result["features"], result["first_sample"])
        print("\nCHECKPOINT 3 | BOARD COUNTERS")
        print(f"{evidence['received_samples']:,} samples | {evidence['received_features']:,} features | "
              f"{evidence['board']['avg_us']:,} us/frame | no CRC errors or sequence gaps")
        save_recording(b, payload)

    prompt_for_power_cycle()
    with board_session(port) as b:
        verify_saved_recording(b, payload, baud)

    print("\nCHECKPOINT 7 | LOSS ACCOUNTING AND DATASET")
    print(f"{evidence['packets_sent']:,} audio packets delivered")
    error = float(np.abs(live["features"] - archive["features"]).max())
    if error > 0.05:
        raise RuntimeError(f"Live features differ from the saved dataset by up to {error:.5f} dB")
    print(f"Live feature coordinates and labels verified. Saved feature max delta {error:.5f} dB.")
    print(live["class_summary"].item())
    print("\nAll seven checkpoints verified.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--speed", type=float, default=1.0)
    parser.add_argument("--baud", type=int, default=2000000)
    args = parser.parse_args()
    if not math.isfinite(args.speed) or args.speed <= 0:
        parser.error("--speed must be a finite positive number")
    try:
        run_demo(args.port, args.speed, args.baud)
    except (OSError, RuntimeError, TimeoutError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
