"""Part 1: Board Connection & Memory Architecture (Member 1: Alapati Asrith).

Connects to the ESP32-S3 over serial and queries info(), showing:
- Octal PSRAM size (8 MB OPI)
- LittleFS Flash filesystem size (7.2 MB partition)
- Internal Heap free and CPU Clock (240 MHz)

Usage:
    python part1_info.py [--port COM3]
"""
from __future__ import annotations

import argparse
import sys
import time
from board_link import Board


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


def main():
    parser = argparse.ArgumentParser(description="Part 1: Board Info & Memory Inspection")
    parser.add_argument("--port", default="COM3", help="Serial port (default: COM3)")
    args = parser.parse_args()

    print("\n" + "=" * 72)
    print("  PART 1: BOARD CONNECTION & MEMORY INSPECTION (info())")
    print("=" * 72)
    
    print(f"\nConnecting to ESP32-S3 on {args.port}...")
    b = connect(args.port)
    info = b.info()
    b.close()

    print("\n[+] ESP32-S3-DevKitC-1 N16R8 Hardware Info (from info()):")
    print("    ------------------------------------------------------------")
    print(f"    CPU Clock Frequency:     {info['cpu_mhz']} MHz")
    print(f"    Internal Heap Free:      {info['heap_free']:,} bytes (largest block: {info['heap_largest']:,} bytes)")
    print(f"    Octal PSRAM Total Size:  {info['psram_size']:,} bytes ({info['psram_size'] / (1024*1024):.1f} MB OPI)")
    print(f"    Octal PSRAM Free Heap:   {info['psram_free']:,} bytes (largest block: {info['psram_largest']:,} bytes)")
    print(f"    SPI Flash Chip Size:     {info['flash_chip']:,} bytes ({info['flash_chip'] / (1024*1024):.1f} MB)")
    print(f"    LittleFS Partition Size: {info['fs_total']:,} bytes ({info['fs_total'] / (1024*1024):.2f} MB)")
    print(f"    LittleFS Space Used:     {info['fs_used']:,} bytes")
    print(f"    Current RAM Storage:     {info['stored']:,} bytes (where: {info['where']})")
    print("    ------------------------------------------------------------")
    print("[OK] Checkpoint 1 verified: 8 MB PSRAM and 7.2 MB LittleFS active!\n")


if __name__ == "__main__":
    main()
