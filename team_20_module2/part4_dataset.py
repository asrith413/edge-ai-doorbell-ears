"""Show measured loss counters and verify the labelled Team 20 dataset."""

import argparse
import json
from pathlib import Path

import numpy as np

import doorbell as D
from dataset import DATASET_NAME, verify_archive

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / DATASET_NAME)
    parser.add_argument("--run", type=Path, help="Mission 4 results or a Part 2 demo cache")
    args = parser.parse_args()

    dataset = verify_archive(args.dataset)
    raw = len(dataset["features_all"])
    retained = len(dataset["features"])
    candidates = (ROOT / "demo_stream_cache.json", ROOT / "results" / "mission4_live.json")
    path = args.run or next((p for p in candidates if p.is_file()), ROOT / "results" / "mission4.json")
    results = json.loads(path.read_text(encoding="utf-8"))
    run = results.get("full_run", results)
    board = run.get("board") or run
    packets = run["packets_sent"]
    end_frames = 1 if board["why"] == "end" else 0
    expected_packets = len(D.CLIPS) * D.FS // D.HOP
    expected_samples = len(D.CLIPS) * D.FS

    print("CHECKPOINT 7A | LOSS ACCOUNTING")
    print(f"Source: {path.name}")
    print(f"{'Metric':<24} {'Expected':>12} {'Observed':>12}")
    checks = (
        ("Audio packets sent", expected_packets, packets),
        ("Audio packets received", expected_packets, board["frames_ok"] - end_frames),
        ("Samples received", expected_samples, board["samples"]),
        ("Feature frames received", raw, run["received_features"]),
        ("Forward CRC errors", 0, board["bad_crc"]),
        ("Return CRC errors", 0, run.get("return_crc_errors", run.get("bad_crc_back", 0))),
        ("Invalid packet lengths", 0, board["bad_len"]),
        ("Duplicate packets", 0, board["dup"]),
        ("Sequence gaps", 0, board["seq_gaps"]),
        ("Lost feature frames", 0, run.get("lost_features", raw - run["received_features"])),
        ("UART errors", 0, board["uart_errors"]),
    )
    for label, expected, observed in checks:
        print(f"{label:<24} {expected:>12,} {observed:>12,}")
    if board["why"] != "end" or any(expected != observed for _, expected, observed in checks):
        raise ValueError("The saved run does not pass baseline loss accounting")

    print(f"\nCHECKPOINT 7B | DATASET INSPECTION | {args.dataset.name}")
    print(f"{raw:,} raw frames; {raw - retained:,} boundary-straddling frames dropped")
    print(f"{retained:,} retained frames, {dataset['features'].shape[1]} log-mel bands per frame")
    print(f"{len(np.unique(dataset['clip_id'])):,} one-second clips")
    print(dataset["class_summary"].item())
    print("\nVerified all retained feature rows, clip labels and sample coordinates.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, KeyError) as error:
        raise SystemExit(str(error)) from None
