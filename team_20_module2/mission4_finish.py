"""Measure achieved zero-loss feature streaming rates on a selected port."""

import argparse
import json
from pathlib import Path

import numpy as np
from serial import SerialException

import doorbell as D
from board_link import board_session, describe_port
from stream_checks import stream_evidence

ROOT = Path(__file__).resolve().parent


def compare_surviving(result, first_sample, features):
    """Join usable frames to their baseline by absolute sample coordinate."""
    coordinates = result["first_sample"]
    indices = np.searchsorted(first_sample, coordinates)
    if (not len(coordinates) or np.any(indices == len(first_sample))
            or not np.array_equal(first_sample[indices], coordinates)
            or np.any(np.diff(coordinates) <= 0)):
        return dict(frames_matched=0, max_difference_db=None)
    difference = np.abs(result["features"] - features[indices])
    if not np.isfinite(difference).all():
        return dict(frames_matched=0, max_difference_db=None)
    max_difference = float(np.max(difference))
    matches = int(np.count_nonzero(np.all(difference <= 0.05, axis=1)))
    return dict(frames_matched=matches, max_difference_db=max_difference)


def sweep(port, transport, baud, seconds, hop=D.HOP):
    port_info = describe_port(port, transport)
    samples = seconds * D.FS
    audio = D.all_clips(count=seconds)
    payload = D.pack(D.quantise(audio, 16, 1.0), 16)
    coordinates = np.arange(0, samples - D.WIN + 1, hop)
    baseline_features = None
    trials = []
    with board_session(port, baud) as board:
        for speed in (1, 2, 3, 4, 5, 6, 8, 0):
            r = board.stream(payload, fs=D.FS, hop=hop, speed=speed, samples_per_packet=D.HOP)
            trial = stream_evidence(r, samples, 2)
            trial["requested_speed"] = speed
            trial["alignment_ok"] = np.array_equal(r["first_sample"], coordinates)
            trial["zero_loss"] &= trial["alignment_ok"]
            if baseline_features is None and trial["zero_loss"]:
                baseline_features = r["features"]
            if baseline_features is not None:
                trial["surviving_alignment"] = compare_surviving(r, coordinates, baseline_features)
            trials.append(trial)
            setting = f"{speed}x" if speed else "unlimited"
            print(f"{setting:>9} requested | {trial['host_speed']:.2f}x host | "
                  f"{trial['received_samples']}/{samples} samples | "
                  f"{trial['received_features']}/{len(coordinates)} features | "
                  f"{'PASS' if trial['zero_loss'] else 'FAIL'}", flush=True)

    passing = [t for t in trials if t["zero_loss"] and t["board_seconds"]]
    fastest = max(passing, key=lambda t: t["received_bytes_per_s"], default=None)
    best = fastest["received_bytes_per_s"] / (2 * D.FS) if fastest else None
    return dict(port=port, transport=transport, baud=baud, seconds=seconds, **port_info,
                window=D.WIN, hop=hop, trials=trials,
                fastest_measured_zero_loss_speed=best,
                best_requested_speed=fastest["requested_speed"] if fastest else None,
                loss_observed=any(not t["zero_loss"] for t in trials))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", required=True)
    parser.add_argument("--transport", choices=("uart", "usb"), required=True)
    parser.add_argument("--baud", type=int)
    parser.add_argument("--seconds", type=int, choices=range(1, 145), default=5, metavar="1-144")
    parser.add_argument("--hop", type=int, choices=(160, 320), default=D.HOP)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    baud = args.baud or (2000000 if args.transport == "uart" else 921600)
    stress = "" if args.hop == D.HOP else f"_hop{args.hop}"
    output = args.output or ROOT / "results" / f"mission4_{args.transport}_sweep{stress}.json"
    report = sweep(args.port, args.transport, baud, args.seconds, args.hop)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    best = report["fastest_measured_zero_loss_speed"]
    if best is None:
        raise RuntimeError(f"No zero-loss run. The raw results are in {output}.")
    print(f"Fastest observed zero-loss board rate: {best:.2f}x. Saved {output}")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, TimeoutError, SerialException) as error:
        raise SystemExit(str(error)) from None
