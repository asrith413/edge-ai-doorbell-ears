"""Part 3: Non-Volatile Storage & Physical Power-Cut Test (Member 3: Adithya P).

Covers:
- Checkpoint 4: SAVE command copying PSRAM buffer to LittleFS Flash (/rec.bin).
- Checkpoint 5: Physical board unplug and replug on camera.
- Checkpoint 6: dump("flash") and CRC check matching what was sent (and PSRAM empty).

Rerunning with empty PSRAM resumes verification of the saved flash recording.

Usage:
    python part3_flash.py [--port COM3] [--baud 2000000] [--verify-only]
"""
from __future__ import annotations

import argparse
import json
import time
import zlib
from contextlib import suppress
from pathlib import Path

from serial import SerialException

import doorbell as D
from board_link import Board, DEFAULT_BAUD, connect_board


def connect(port: str = "COM3") -> Board:
    return connect_board(port)


def wait_for_reconnect(port: str, baud: int = DEFAULT_BAUD, timeout: float = 20.0) -> Board:
    """Poll serial port after physical replug until board answers PING."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        b = None
        try:
            b = Board(port, baud)
            if b.ping():
                return b
        except (TimeoutError, SerialException):
            pass
        if b is not None:
            b.close()
        time.sleep(0.5)
    raise TimeoutError(f"Board did not respond on {port} within {timeout} seconds of replugging.")


def save_recording(b: Board, payload: bytes) -> dict:
    sent_crc = zlib.crc32(payload)
    staged = b.crc("psram")
    if staged.get("n") != len(payload) or staged.get("crc") != sent_crc:
        raise RuntimeError("PSRAM does not contain the expected Team 20 audio. Run Part 2 before SAVE.")
    print("\n[+] CHECKPOINT 4: Executing 'SAVE' Command to Flash LittleFS...")
    print("    Copying stored audio from PSRAM into /rec.bin on NOR Flash...")
    save_rep = b.save()
    flash_crc = b.crc("flash")
    info = b.info()
    saved = (save_rep.get("n") == flash_crc.get("n") == len(payload)
             and save_rep.get("crc") == flash_crc.get("crc") == sent_crc)

    print("\n    SAVE Execution Results:")
    print("    ------------------------------------------------------------")
    print(f"    Bytes Written to Flash:  {save_rep.get('n', 0):,} bytes")
    print(f"    Write Duration:          {save_rep.get('us', 0):,} us ({save_rep.get('us', 0)/1e6:.2f} s)")
    print(f"    Flash File CRC:          0x{flash_crc.get('crc', 0):08x}")
    print(f"    Transmitted Audio CRC:   0x{sent_crc:08x}")
    print(f"    Flash Validation:        {'SIZE AND CRC MATCH [OK]' if saved else 'SIZE OR CRC MISMATCH [FAIL]'}")
    print(f"    LittleFS Free Space:     {info['fs_total'] - info['fs_used']:,} bytes remaining")
    print("    ------------------------------------------------------------")
    if not saved:
        raise RuntimeError("Checkpoint 4 failed: saved recording differs from the transmitted audio")
    print("[OK] Checkpoint 4 verified: Recording saved to LittleFS with identical CRC!")
    return dict(sent_crc=f"{sent_crc:08x}", reply=save_rep, flash=flash_crc,
                fits=True, crc_ok=True, fs_room_left=info["fs_total"] - info["fs_used"])


def prompt_for_power_cycle() -> None:
    print("\n" + "!" * 72)
    print("  CHECKPOINT 5: PHYSICAL POWER-CYCLE TEST (ACTION ON CAMERA)")
    print("  ------------------------------------------------------------")
    print("  1. Aim camera at the ESP32-S3 board with RED POWER LED ON.")
    print("  2. Disconnect all USB cables and any other power source (LED turns OFF).")
    print("  3. Wait 2 seconds (proves volatile PSRAM is wiped).")
    print("  4. Physically PLUG the USB-C cable back in (LED turns ON).")
    print("  ------------------------------------------------------------")
    print("!" * 72)
    try:
        input("\n>>> Press [ENTER] once you have unplugged and reconnected the board... ")
    except EOFError as error:
        raise RuntimeError("The physical power-cycle check needs an interactive terminal.") from error


def verify_saved_recording(b: Board, payload: bytes, baud: int) -> dict:
    sent_crc = zlib.crc32(payload)
    print("\n[+] CHECKPOINT 6: Verifying the Saved Recording:")
    post_psram = b.crc("psram")
    post_flash = b.crc("flash")
    psram_wiped = post_psram.get("n") == 0 and post_psram.get("crc") == 0
    flash_preserved = post_flash.get("n") == len(payload) and post_flash.get("crc") == sent_crc

    print("    ------------------------------------------------------------")
    print(f"    PSRAM Buffer (Volatile):   {post_psram.get('n', 0)} bytes (CRC: 0x{post_psram.get('crc', 0):08x}) -> {'EMPTY [OK]' if psram_wiped else 'NOT EMPTY [FAIL]'}")
    print(f"    Flash LittleFS (Non-Vol):  {post_flash.get('n', 0):,} bytes (CRC: 0x{post_flash.get('crc', 0):08x}) -> {'SIZE AND CRC MATCH [OK]' if flash_preserved else 'SIZE OR CRC MISMATCH [FAIL]'}")
    print(f"    Original Transmitted CRC:  0x{sent_crc:08x}")
    print("    ------------------------------------------------------------")
    if not psram_wiped:
        raise RuntimeError("Checkpoint 6 requires empty PSRAM. Power-cycle the ESP32-S3 and rerun Part 3.")
    if not flash_preserved:
        raise RuntimeError("Flash has no matching recording. Run python part2_stream.py, then python part3_flash.py.")

    rates = (baud, DEFAULT_BAUD) if baud > DEFAULT_BAUD else (baud,)
    for rate in rates:
        print(f"\nReading {len(payload):,} bytes from flash at {rate:,} baud...")
        if b.ser.baudrate != rate:
            b.set_baud(rate)
        try:
            dumped_data = b.dump("flash")
            if dumped_data != payload:
                raise RuntimeError(f"received {len(dumped_data):,} bytes with CRC 0x{zlib.crc32(dumped_data):08x}")
        except (TimeoutError, RuntimeError) as error:
            if rate == rates[-1]:
                raise RuntimeError(f"Flash dump verification failed at {rate:,} baud: {error}") from error
            print(f"    Flash dump failed ({error}). Retrying at {DEFAULT_BAUD:,} baud.")
            continue
        print(f"    Dumped Bytes:            {len(dumped_data):,} bytes")
        print("    Byte-for-byte Match:     IDENTICAL (0 bytes corrupted) [OK]")
        return dict(flash=post_flash, psram=post_psram, flash_dump_ok=True,
                    dump_bytes=len(dumped_data), dump_baud=rate,
                    dump_crc=f"{zlib.crc32(dumped_data):08x}")


def main():
    parser = argparse.ArgumentParser(description="Part 3: Flash Storage & Power-Cut Test")
    parser.add_argument("--port", default="COM3", help="Serial port (default: COM3)")
    parser.add_argument("--baud", type=int, default=2000000, help="Dump baud rate (default: 2,000,000)")
    parser.add_argument("--verify-only", action="store_true", help="Verify an existing flash recording after the power cycle")
    parser.add_argument("--output", type=Path, help="Write verified flash and PSRAM counters to JSON")
    args = parser.parse_args()

    print("\n" + "=" * 72)
    print("  PART 3: NON-VOLATILE FLASH STORAGE & PHYSICAL POWER-CUT TEST")
    print("=" * 72)

    x = D.all_clips(fs=16000, antialias=True)
    payload = D.pack(D.quantise(x, 16, 1.0), 16)

    print(f"\nConnecting to ESP32-S3 on {args.port}...")
    b = connect(args.port)
    power_cycle_confirmed = False
    try:
        if not args.verify_only:
            if b.info()["stored"] > 0:
                save_recording(b, payload)
                b.close()
                prompt_for_power_cycle()
                print(f"\nReconnecting to ESP32-S3 on port '{args.port}'...")
                b = wait_for_reconnect(args.port)
                power_cycle_confirmed = True
                print("[OK] Board rebooted, enumerated, and ready!")
            else:
                print("PSRAM is empty. Checking for a recording saved by an earlier run.")
        evidence = verify_saved_recording(b, payload, args.baud)
    finally:
        if b.ser.is_open and b.ser.baudrate != DEFAULT_BAUD:
            with suppress(RuntimeError, TimeoutError, SerialException):
                b.set_baud(DEFAULT_BAUD)
        b.close()
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report = dict(port=args.port, power_cycle_confirmed=power_cycle_confirmed, **evidence)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print("[OK] Checkpoint 6 verified: PSRAM is empty and the flash recording matches byte for byte.\n")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, SerialException) as error:
        raise SystemExit(str(error)) from None
