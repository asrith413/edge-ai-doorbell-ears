"""Measure native USB throughput using the board's validated sample counters."""

import argparse
import json
from pathlib import Path

import doorbell as D
from board_link import DEFAULT_BAUD, board_session, describe_port
from stream_checks import stream_evidence

ROOT = Path(__file__).resolve().parent


def measure_usb(port):
    info = describe_port(port, "usb")
    out = dict(port=port, transport="native USB CDC", **info, bauds={}, paced=[], realtime=[])
    audio = D.all_clips(count=5)
    payload = D.pack(D.quantise(audio, 16, 1.0), 16)
    with board_session(port) as b:
        b.stream(payload[:32000], fs=D.FS, feat=False, speed=0)
        for baud in (115200, DEFAULT_BAUD, 2000000):
            b.ser.baudrate = baud  # Native USB ignores the nominal baud.
            r = b.stream(payload, fs=D.FS, feat=False, speed=0)
            evidence = stream_evidence(r, len(audio), 2)
            out["bauds"][str(baud)] = evidence
            print(f"{baud:>7} nominal baud | {evidence['received_samples']}/{len(audio)} samples | "
                  f"received {evidence['received_bytes_per_s']} B/s | zero loss={evidence['zero_loss']}")

        b.ser.baudrate = DEFAULT_BAUD
        for speed in (2, 4, 6, 8):
            r = b.stream(payload, fs=D.FS, feat=False, speed=speed)
            evidence = stream_evidence(r, len(audio), 2)
            out["paced"].append(dict(requested_speed=speed, **evidence))
            print(f"{speed}x paced | {evidence['received_samples']}/{len(audio)} samples | "
                  f"received {evidence['received_bytes_per_s']} B/s | zero loss={evidence['zero_loss']}")

        short_clips = {D.FS: audio[:D.FS], 8000: D.all_clips(fs=8000, count=1)}
        for fs, bits in ((16000, 32), (16000, 16), (16000, 8), (8000, 16), (8000, 8)):
            x = short_clips[fs]
            pcm = x.astype("<f4").tobytes() if bits == 32 else D.pack(D.quantise(x, bits, 1.0), bits)
            fmt = "f32" if bits == 32 else D.fmt_for(bits)
            r = b.stream(pcm, fs=fs, fmt=fmt, feat=False, speed=1,
                         samples_per_packet=fs // 50)
            evidence = stream_evidence(r, fs, bits // 8)
            carries = evidence["zero_loss"] and evidence["board_seconds"] <= 1.05
            out["realtime"].append(dict(fs=fs, bits=bits, carries=carries, **evidence))
            print(f"{fs} Hz, {bits} bits | {evidence['received_samples']}/{fs} samples | "
                  f"real-time pass={carries}")
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM6", help="Native ESP32-S3 USB port")
    parser.add_argument("--output", type=Path, default=ROOT / "results" / "mission1_usb_delivery.json")
    args = parser.parse_args()
    evidence = measure_usb(args.port)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
    print(f"Saved board counters and delivery rates to {args.output}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError) as error:
        raise SystemExit(str(error)) from None
