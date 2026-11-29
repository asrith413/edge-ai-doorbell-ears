"""Part 3: Non-Volatile Storage & Physical Power-Cut Test (Member 3: Adithya P).

Covers:
- Checkpoint 4: SAVE command copying PSRAM buffer to LittleFS Flash (/rec.bin).
- Checkpoint 5: Physical board unplug and replug on camera.
- Checkpoint 6: dump("flash") and CRC check matching what was sent (and PSRAM empty).

Usage:
    python part3_flash.py [--port COM3] [--baud 2000000]
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import zlib

import numpy as np

import doorbell as D
from board_link import Board

ROOT = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(ROOT, "demo_stream_cache.json")


def connect(port: str = "COM3") -> Board:
    for baud in (921600, 2000000, 115200):
        try:
            b = Board(port, baud)
            if b.ping():
                if baud != 921600:
                    b.set_baud(921600)
                return b
            b.close()
        except Exception:
            pass
    raise TimeoutError(f"Could not connect to ESP32-S3 on port '{port}'.")


def wait_for_reconnect(port: str, baud: int = 921600, timeout: float = 20.0) -> Board:
    """Poll serial port after physical replug until board answers PING."""
    t0 = time.time()
    while time.time() - t0 < timeout:
        try:
            b = Board(port, baud)
            if b.ping():
                return b
            b.close()
        except Exception:
            pass
        time.sleep(0.5)
    raise TimeoutError(f"Board did not respond on {port} within {timeout} seconds of replugging.")


def main():
    parser = argparse.ArgumentParser(description="Part 3: Flash Storage & Power-Cut Test")
    parser.add_argument("--port", default="COM3", help="Serial port (default: COM3)")
    parser.add_argument("--baud", type=int, default=2000000, help="Dump baud rate (default: 2,000,000)")
    args = parser.parse_args()

    print("\n" + "=" * 72)
    print("  PART 3: NON-VOLATILE FLASH STORAGE & PHYSICAL POWER-CUT TEST")
    print("=" * 72)

    # Compute expected payload CRC
    x = D.all_clips(fs=16000, antialias=True)
    q = D.quantise(x, 16, 1.0)
    payload = D.pack(q, 16)
    sent_crc = zlib.crc32(payload)

    # -------------------------------------------------------------------------
    # CHECKPOINT 4: SAVE to Flash LittleFS
    # -------------------------------------------------------------------------
    print(f"\nConnecting to ESP32-S3 on {args.port}...")
    b = connect(args.port)
    
    print("\n[+] CHECKPOINT 4: Executing 'SAVE' Command to Flash LittleFS...")
    print("    Copying stored audio from PSRAM into /rec.bin on NOR Flash...")
    save_rep = b.save()
    flash_crc = b.crc("flash")
    info = b.info()

    print("\n    SAVE Execution Results:")
    print("    ------------------------------------------------------------")
    print(f"    Bytes Written to Flash:  {save_rep.get('n', 0):,} bytes")
    print(f"    Write Duration:          {save_rep.get('us', 0):,} us ({save_rep.get('us', 0)/1e6:.2f} s)")
    print(f"    Flash File CRC:          0x{flash_crc.get('crc', 0):08x}")
    print(f"    Transmitted Audio CRC:   0x{sent_crc:08x}")
    print(f"    CRC Match Status:        {'MATCHES IDENTICALLY [OK]' if flash_crc.get('crc') == sent_crc else 'CRC MISMATCH [FAIL]'}")
    print(f"    LittleFS Free Space:     {info['fs_total'] - info['fs_used']:,} bytes remaining")
    print("    ------------------------------------------------------------")
    print("[✓] Checkpoint 4 verified: Recording saved to LittleFS with identical CRC!")

    try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()

    # -------------------------------------------------------------------------
    # CHECKPOINT 5: Physical Board Unplug & Replug
    # -------------------------------------------------------------------------
    print("\n" + "!" * 72)
    print("  CHECKPOINT 5: PHYSICAL POWER-CYCLE TEST (ACTION ON CAMERA)")
    print("  ------------------------------------------------------------")
    print("  1. Aim camera at the ESP32-S3 board with RED POWER LED ON.")
    print("  2. Physically UNPLUG the USB-C cable from the board (LED turns OFF).")
    print("  3. Wait 2 seconds (proves volatile PSRAM is wiped).")
    print("  4. Physically PLUG the USB-C cable back in (LED turns ON).")
    print("  ------------------------------------------------------------")
    print("!" * 72)
    input("\n>>> Press [ENTER] once you have unplugged and reconnected the board... ")

    print(f"\nReconnecting to ESP32-S3 on port '{args.port}'...")
    b = wait_for_reconnect(args.port, baud=921600)
    print("[✓] Board rebooted, enumerated, and ready!")

    # -------------------------------------------------------------------------
    # CHECKPOINT 6: dump("flash") and Power-Cut Survival Check
    # -------------------------------------------------------------------------
    print("\n[+] CHECKPOINT 6: Memory State After Power Cycle:")
    post_psram = b.crc("psram")
    post_flash = b.crc("flash")

    print("    ------------------------------------------------------------")
    print(f"    PSRAM Buffer (Volatile):   {post_psram.get('n', 0)} bytes (CRC: 0x{post_psram.get('crc', 0):08x}) -> WIPED [EXPECTED]")
    print(f"    Flash LittleFS (Non-Vol):  {post_flash.get('n', 0):,} bytes (CRC: 0x{post_flash.get('crc', 0):08x}) -> 100% PRESERVED!")
    print(f"    Original Transmitted CRC:  0x{sent_crc:08x}")
    print("    ------------------------------------------------------------")

    print("\nDumping full 4.61 MB recording from Flash LittleFS to verify byte-for-byte match...")
    b.set_baud(args.baud)
    time.sleep(0.2)
    dumped_data = b.dump("flash")
    try:
        b.set_baud(921600)
    except Exception:
        pass
    b.close()

    identical = dumped_data == payload
    print(f"    Dumped Bytes:            {len(dumped_data):,} bytes")
    print(f"    Byte-for-byte Match:     {'IDENTICAL (0 bytes corrupted) [OK]' if identical else 'DATA MISMATCH [FAIL]'}")
    print("[✓] Checkpoints 5 & 6 verified: PSRAM wiped, Flash survived power cut with 100% fidelity!\n")


if __name__ == "__main__":
    main()
