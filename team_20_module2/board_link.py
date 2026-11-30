"""
board_link.py -- talk to the board running doorbell_board_starter.ino
AI255TBD Edge AI, Module 2 "The Doorbell's Ears"

This moves bytes and keeps count of what got lost. Choosing the sampling rate,
the number format, the scale, the feature settings and where to store the
recording is your job, in your own code.

    from board_link import Board
    b = Board("COM5")                    # /dev/ttyACM0 or /dev/ttyUSB0 on Linux, /dev/cu.usbmodem... on a Mac
    print(b.info())

    # you quantise and pack the samples yourself, e.g. int16:
    payload = np.round(x * 32767).astype("<i2").tobytes()
    r = b.stream(payload, fs=16000, fmt="i16", win=480, hop=320, nfft=512, mels=40,
                 store="psram", speed=1.0)
    r["features"]        # (frames, 40) numpy array computed ON THE BOARD
    r["board"]           # the board's own summary: frames received, bad CRCs, gaps, compute time...
    r["lost_features"]   # feature frames you expected but never got back

Command line:
    python board_link.py ports
    python board_link.py --port COM5 info
    python board_link.py --port COM5 --baud 115200 baud 921600

Needs:  pip install pyserial numpy
"""
import argparse
import math
import struct
import threading
import time
import zlib
from contextlib import contextmanager, suppress

import numpy as np
import serial
import serial.tools.list_ports

_UP = b"\xA5\x5A"      # laptop -> board
_DOWN = b"\xB5\x5B"    # board -> laptop
_FMT_BYTES = {"f32": 4, "i16": 2, "i8": 1}
DEFAULT_BAUD = 921600


def _kv(text: str) -> dict:
    out = {}
    for tok in text.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            try:
                out[k] = int(v, 16) if k == "crc" else int(v)
            except ValueError:
                out[k] = v
    return out


def frame(ftype: bytes, seq: int, payload: bytes) -> bytes:
    """Build one laptop->board frame: A5 5A | type | seq u32 | len u16 | payload | crc32."""
    body = ftype + struct.pack("<IH", seq, len(payload)) + payload
    return _UP + body + struct.pack("<I", zlib.crc32(body))


class Board:
    def __init__(self, port: str, baud: int = 921600, timeout: float = 5.0):
        self.ser = serial.Serial(port, baud, timeout=timeout)
        time.sleep(0.2)
        self.ser.reset_input_buffer()

    def close(self):
        self.ser.close()

    # ------------------------------------------------------------ text commands
    def _line(self) -> str:
        raw = self.ser.readline()
        if not raw:
            raise TimeoutError("no reply from the board (right port? right baud? sketch flashed?)")
        return raw.decode(errors="replace").strip()

    def cmd(self, text: str) -> str:
        self.ser.write((text + "\n").encode())
        return self._line()

    def ping(self) -> bool:
        return self.cmd("PING") == "PONG"

    def info(self) -> dict:
        return _kv(self.cmd("INFO"))

    def set_baud(self, rate: int) -> None:
        """Changes the UART (COM) port's speed. The native USB port ignores it."""
        if not self.cmd(f"BAUD {rate}").startswith("OK"):
            raise RuntimeError("board refused BAUD")
        time.sleep(0.05)
        self.ser.baudrate = rate
        time.sleep(0.05)
        self.ser.reset_input_buffer()

    def save(self) -> dict:
        """Copy the last stored stream to flash, so it survives a power cut."""
        old = self.ser.timeout
        self.ser.timeout = max(old, 60) if old is not None else None
        try:
            rep = self.cmd("SAVE")
        finally:
            self.ser.timeout = old
        if not rep.startswith("OK"):
            raise RuntimeError(rep)
        return _kv(rep)

    def dump(self, where: str) -> bytes:
        # The Windows driver starts with a small queue for bursts between reads.
        set_buffer_size = getattr(self.ser, "set_buffer_size", None)
        if set_buffer_size is not None:
            set_buffer_size(rx_size=256 * 1024, tx_size=4096)

        old = self.ser.timeout
        extend_timeout = old is not None and old < 5
        if extend_timeout:
            self.ser.timeout = 5
        try:
            rep = self.cmd(f"DUMP {where}")
            parts = rep.split()
            if len(parts) != 2 or parts[0] != "DATA" or not parts[1].isdecimal():
                raise RuntimeError(rep)
            n = int(parts[1])
            buf = bytearray()
            while len(buf) < n:
                part = self.ser.read(min(16 * 1024, n - len(buf)))
                if not part:
                    raise TimeoutError(f"got {len(buf)} of {n} bytes")
                buf.extend(part)
            return bytes(buf)
        finally:
            if extend_timeout:
                self.ser.timeout = old

    def crc(self, where: str) -> dict:
        return _kv(self.cmd(f"CRC {where}"))

    def free(self):
        self.cmd("FREE")

    # ------------------------------------------------------------ streaming
    def stream(self, payload: bytes, fs: int, fmt: str = "i16", scale: float = 1.0,
               win: int = 480, hop: int = 320, nfft: int = 512, mels: int = 40, mfcc: int = 0,
               feat: bool = True, store: str = "none", max_bytes: int = 0,
               speed: float = 1.0, samples_per_packet: int = 320, skip: tuple = ()) -> dict:
        """Stream packed samples to the board and collect the features it sends back.

        payload            your samples, already quantised and packed in format `fmt`
        speed              1.0 = real time (one second of audio per second), 4.0 = four times
                           faster, 0 = as fast as the link allows
        samples_per_packet how many samples go in each frame (at most 4096 bytes per frame)
        store              'none', 'sram' or 'psram'; max_bytes = how much room to ask for
        skip               frame numbers to deliberately NOT send (to test your loss accounting)
        """
        if fmt not in _FMT_BYTES:
            raise ValueError(f"Unsupported sample format: {fmt}")
        if min(fs, win, hop, nfft, mels) <= 0 or not math.isfinite(speed) or speed < 0:
            raise ValueError("Stream dimensions and sample rate must be positive, and speed must be finite and non-negative")
        bps = _FMT_BYTES[fmt]
        if len(payload) % bps:
            raise ValueError("payload length is not a whole number of samples")
        step = samples_per_packet * bps
        if not 0 < step <= 4096:
            raise ValueError("a data frame must carry 1 to 4096 bytes")
        n_samples = len(payload) // bps
        packet_count = (len(payload) + step - 1) // step
        dropped = set(skip)
        if any(not isinstance(seq, (int, np.integer)) or not 0 <= seq < packet_count for seq in dropped):
            raise ValueError("Skipped packet numbers must refer to data packets in the stream")
        line = (f"STREAM fs={fs} fmt={fmt} scale={scale} win={win} hop={hop} nfft={nfft} "
                f"mels={mels} mfcc={mfcc} feat={int(feat)} store={store} "
                f"max={max_bytes or len(payload)} spp={samples_per_packet}")
        rep = self.cmd(line)
        if not rep.startswith("READY"):
            raise RuntimeError(rep)
        ready = _kv(rep)
        dim = ready.get("out", mfcc or mels)

        got = {"frames": {}, "summary": None, "bad_crc": 0, "bad_len": 0,
               "duplicates": 0, "arrive": {}, "error": None}
        stop = threading.Event()

        def read_frames():
            buf = bytearray()
            while not stop.is_set():
                chunk = self.ser.read(min(self.ser.in_waiting or 1, 16384))
                if not chunk:
                    continue
                buf += chunk
                while True:
                    i = buf.find(_DOWN)
                    if i < 0:
                        del buf[:-1]
                        break
                    if len(buf) < i + 9:
                        break
                    ftype = buf[i + 2]
                    seq, ln = struct.unpack_from("<IH", buf, i + 3)
                    if ln > 4096 or (ftype == ord("F") and ln != 8 + 4 * dim):
                        got["bad_len"] += 1
                        del buf[:i + 2]
                        continue
                    end = i + 9 + ln + 4
                    if len(buf) < end:
                        break
                    body = bytes(buf[i + 2:i + 9 + ln])
                    (crc,) = struct.unpack_from("<I", buf, i + 9 + ln)
                    del buf[:end]
                    if zlib.crc32(body) != crc:
                        got["bad_crc"] += 1
                        continue
                    pl = body[7:]
                    if ftype == ord("F"):
                        if seq in got["frames"]:
                            got["duplicates"] += 1
                            continue
                        first, us = struct.unpack_from("<II", pl, 0)
                        got["frames"][seq] = (first, us, np.frombuffer(pl, "<f4", offset=8))
                        got["arrive"][seq] = time.perf_counter()
                    elif ftype == ord("S"):
                        got["summary"] = _kv(pl.decode(errors="replace"))
                        stop.set()
                        return

        def reader():
            try:
                read_frames()
            except (OSError, ValueError) as error:
                if not stop.is_set():
                    got["error"] = error
                stop.set()

        th = threading.Thread(target=reader, daemon=True)
        original_timeout = self.ser.timeout
        adjust_timeout = original_timeout is None or original_timeout > 5
        if adjust_timeout:
            self.ser.timeout = 5
        t0 = time.perf_counter()
        bytes_sent = 0
        try:
            th.start()
            for seq, off in enumerate(range(0, len(payload), step)):
                if got["error"] is not None:
                    raise got["error"]
                end = min(off + step, len(payload))
                if speed > 0:   # Wait until the packet's final sample would exist.
                    due = t0 + end / (bps * fs * speed)
                    remaining = due - time.perf_counter()
                    while remaining > 0:
                        time.sleep(min(0.002, remaining))
                        remaining = due - time.perf_counter()
                if seq not in dropped:
                    wire = frame(b"D", seq, payload[off:end])
                    if self.ser.write(wire) != len(wire):
                        raise OSError(f"Short write while sending packet {seq}")
                    bytes_sent += end - off
            end_frame = frame(b"E", packet_count, b"")
            if self.ser.write(end_frame) != len(end_frame):
                raise OSError("Short write while sending the END frame")
            t_sent = time.perf_counter() - t0
            th.join(timeout=10 + n_samples / fs)
        finally:
            stop.set()
            if th.is_alive():
                with suppress(OSError):
                    self.ser.cancel_read()
                th.join()
            if adjust_timeout:
                self.ser.timeout = original_timeout
        if got["error"] is not None:
            raise got["error"]

        expected = 0 if n_samples < win or not feat else 1 + (n_samples - win) // hop
        nums = sorted(got["frames"])
        feats = np.array([got["frames"][k][2] for k in nums]).reshape(-1, dim) if nums else np.zeros((0, dim))
        first = np.array([got["frames"][k][0] for k in nums], dtype=np.int64)
        us = np.array([got["frames"][k][1] for k in nums], dtype=np.int64)
        # lag: how long after a frame's last sample existed (in real time) did its features arrive?
        if speed > 0 and nums:
            due = t0 + (first + win) / (fs * speed)
            lag = np.array([got["arrive"][k] for k in nums]) - due
        else:
            lag = np.array([])
        return dict(
            features=feats, frame_numbers=np.array(nums), first_sample=first, compute_us=us, lag_s=lag,
            expected_features=expected, lost_features=expected - len(nums), bad_crc_back=got["bad_crc"],
            bad_len_back=got["bad_len"], dup_back=got["duplicates"],
            packets_sent=packet_count - len(dropped), bytes_sent=bytes_sent, send_seconds=t_sent,
            audio_seconds=n_samples / fs, board=got["summary"], ready=ready,
        )


def connect_board(port: str, baud: int = DEFAULT_BAUD) -> Board:
    """Find the running firmware and switch to the requested baud."""
    last_error = "no PONG reply"
    for candidate in dict.fromkeys((DEFAULT_BAUD, baud, 2000000, 115200)):
        b = None
        connected = False
        try:
            b = Board(port, candidate, timeout=2)
            # End any partial command left by a previous baud probe.
            b.ser.write(b"\n")
            time.sleep(0.05)
            b.ser.reset_input_buffer()
            if not b.ping():
                continue
            if candidate != baud:
                b.set_baud(baud)
            b.ser.timeout = 5
            connected = True
            return b
        except (TimeoutError, RuntimeError, serial.SerialException) as error:
            last_error = str(error)
        finally:
            if b is not None and not connected:
                b.close()
    raise RuntimeError(f"Could not connect to ESP32-S3 on {port}. {last_error}")


def describe_port(port: str, transport: str) -> dict:
    """Record the OS identification and catch a UART/native USB mix-up."""
    match = next((p for p in serial.tools.list_ports.comports()
                  if p.device.casefold() == port.casefold()), None)
    if match is None:
        return dict(description=None, usb_vid_pid=None)
    if ((transport == "usb" and match.vid in (0x1A86, 0x10C4, 0x0403))
            or (transport == "uart" and match.vid == 0x303A)):
        raise RuntimeError(f"{port} is {match.description}. Select the {transport} port.")
    vid_pid = f"{match.vid:04X}:{match.pid:04X}" if match.vid is not None and match.pid is not None else None
    return dict(description=match.description, usb_vid_pid=vid_pid)


@contextmanager
def board_session(port: str, baud: int = DEFAULT_BAUD):
    """Release the port and restore the firmware's normal baud on exit."""
    b = connect_board(port, baud)
    try:
        yield b
    finally:
        if b.ser.baudrate != DEFAULT_BAUD:
            with suppress(TimeoutError, RuntimeError, serial.SerialException):
                b.set_baud(DEFAULT_BAUD)
        b.close()


def _main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    ap.add_argument("--baud", type=int, default=921600)
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("ports"); sub.add_parser("ping"); sub.add_parser("info")
    r = sub.add_parser("baud"); r.add_argument("rate", type=int)
    a = ap.parse_args()
    if a.what == "ports":
        for p in serial.tools.list_ports.comports():
            print(f"{p.device:20s} {p.description}")
        return
    if not a.port:
        ap.error("--port is needed (python board_link.py ports lists them)")
    b = Board(a.port, a.baud)
    if a.what == "ping":
        print("PONG" if b.ping() else "no reply")
    elif a.what == "info":
        for k, v in b.info().items():
            print(f"{k:14s} {v:>12,}" if isinstance(v, int) else f"{k:14s} {v}")
    elif a.what == "baud":
        b.set_baud(a.rate)
        print(f"UART port now at {a.rate} baud; PING -> {'PONG' if b.ping() else 'nothing'}")
    b.close()


if __name__ == "__main__":
    _main()
