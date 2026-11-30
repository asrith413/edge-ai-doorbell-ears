"""Rebuild the Team 20 dataset offline or reproduce the full live experiment."""

import argparse
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from serial import SerialException

import doorbell as D
from board_link import board_session
from dataset import DATASET_NAME, build_dataset, class_counts, verify_archive, write_archive
from part3_flash import prompt_for_power_cycle, save_recording, verify_saved_recording
from stream_checks import stream_evidence

ROOT = Path(__file__).resolve().parent
SKIP = (10, 11, 200)
PACKET_SAMPLES = 320


def skip_test(board, payload, dataset):
    """Check exact surviving timestamps and feature values against the full run."""
    r = board.stream(payload, fs=D.FS, speed=1, samples_per_packet=PACKET_SAMPLES, skip=SKIP)
    samples = len(payload) // 2
    evidence = stream_evidence(r, samples - len(SKIP) * PACKET_SAMPLES, 2, gaps=len(SKIP))
    evidence["skip"] = list(SKIP)
    starts = dataset["first_sample_all"]
    starts = starts[starts + D.WIN <= samples]
    keep = np.ones(len(starts), dtype=bool)
    for seq in SKIP:
        gap_start = seq * PACKET_SAMPLES
        keep &= (starts + D.WIN <= gap_start) | (starts >= gap_start + PACKET_SAMPLES)
    max_delta = None
    alignment_ok = np.array_equal(r["first_sample"], starts[keep])
    if alignment_ok:
        max_delta = float(np.max(np.abs(r["features"] - dataset["features_all"][:len(starts)][keep])))
    evidence.update(
        alignment_ok=alignment_ok, max_difference_db=max_delta,
        expected_missing_features=int((~keep).sum()), observed_missing_features=r["lost_features"],
    )
    if not evidence["clean"] or max_delta is None or not max_delta <= 0.05:
        raise RuntimeError(f"Injected loss check failed: {evidence}")
    print(f"Detected {len(SKIP)} skipped packets and {r['lost_features']} missing windows. "
          f"All remaining timestamps matched; max feature delta {max_delta:.5f} dB.")
    return evidence


def write_evidence(output_dir, name, evidence):
    results = output_dir / "results"
    results.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=results, delete=False) as temporary:
        staged = Path(temporary.name)
    try:
        staged.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        staged.replace(results / name)
    finally:
        staged.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="Verify and rebuild the stored capture")
    mode.add_argument("--skip-only", action="store_true", help="Inject packet loss without writing flash")
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--baud", type=int, default=2000000)
    parser.add_argument("--skip-seconds", type=int, choices=range(5, 145), default=10,
                        metavar="5-144", help="Audio duration in --skip-only mode")
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()

    if args.offline:
        with np.load(ROOT / DATASET_NAME, allow_pickle=False) as source:
            dataset = build_dataset(source["features_all"], source["first_sample_all"])
        write_archive(args.output_dir / DATASET_NAME, dataset)
        print(dataset["class_summary"].item())
        return

    audio = D.all_clips(count=args.skip_seconds) if args.skip_only else D.all_clips()
    payload = D.pack(D.quantise(audio, 16, 1.0), 16)
    if args.skip_only:
        dataset = verify_archive(ROOT / DATASET_NAME)
        with board_session(args.port, args.baud) as board:
            skip = skip_test(board, payload, dataset)
        write_evidence(args.output_dir, "mission4_skip_check.json",
                       dict(port=args.port, baud=args.baud, skip=skip))
        return

    with board_session(args.port, args.baud) as board:
        print(f"Streaming {len(D.CLIPS)} clips using PSRAM at 1x on {args.port}...", flush=True)
        r = board.stream(payload, fs=D.FS, store="psram", speed=1, samples_per_packet=PACKET_SAMPLES)
        baseline = stream_evidence(r, len(audio), 2)
        if not baseline["zero_loss"]:
            raise RuntimeError(f"Baseline stream did not pass loss accounting: {baseline}")
        dataset = build_dataset(r["features"], r["first_sample"])
        saved = save_recording(board, payload)

    counts = {label: frames for label, _, _, frames in class_counts(dataset["label"], dataset["clip_id"])}
    evidence = dict(port=args.port, baud=args.baud, full_run=baseline, save=saved,
                    per_class=counts, status="saved")
    write_archive(args.output_dir / DATASET_NAME, dataset)
    write_evidence(args.output_dir, "mission4_live.json", evidence)
    prompt_for_power_cycle()
    with board_session(args.port, args.baud) as board:
        evidence["after_power_cycle"] = verify_saved_recording(board, payload, args.baud)
    evidence["status"] = "flash_verified"
    write_evidence(args.output_dir, "mission4_live.json", evidence)

    # Reopen after the bulk read so serial driver buffers start clean.
    with board_session(args.port, args.baud) as board:
        evidence["skip"] = skip_test(board, payload, dataset)
    evidence["status"] = "complete"
    write_evidence(args.output_dir, "mission4_live.json", evidence)
    print(dataset["class_summary"].item())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        raise SystemExit("Mission 4 interrupted. Completed checkpoints are recorded in the output folder.") from None
    except (RuntimeError, TimeoutError, ValueError, OSError, SerialException) as error:
        raise SystemExit(str(error)) from None
