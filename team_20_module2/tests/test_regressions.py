import struct
import threading
import unittest
from unittest.mock import Mock

import numpy as np

import doorbell as D
from board_link import Board, frame
from mission4_finish import compare_surviving


def reply(kind, seq, content):
    return b"\xB5\x5B" + frame(kind, seq, content)[2:]


class SerialReply:
    """Block reads until the sender finishes or cancels the transfer."""

    def __init__(self, data, *, fail_write=False):
        self.data = bytearray(data)
        self.ready = threading.Event()
        self.reader_started = threading.Event()
        self.timeout = None
        self.fail_write = fail_write
        self.cancelled = False
        self.in_waiting = 0

    def write(self, data):
        if self.fail_write:
            if not self.reader_started.wait(2):
                raise OSError("Simulated reader did not start")
            return 0
        if data[2:3] == b"E":
            self.ready.set()
        return len(data)

    def read(self, size):
        self.reader_started.set()
        if not self.ready.wait(2):
            raise OSError("Simulated read was not released")
        result = bytes(self.data[:size])
        del self.data[:size]
        return result

    def cancel_read(self):
        self.cancelled = True
        self.ready.set()


class StreamTests(unittest.TestCase):
    def make_board(self, serial):
        board = Board.__new__(Board)
        board.ser = serial
        board.cmd = Mock(return_value="READY out=1")
        return board

    def test_malformed_and_duplicate_feature_frames_are_counted(self):
        feature = struct.pack("<IIf", 320, 1500, 1.25)
        serial = SerialReply(reply(b"F", 0, b"bad")
                             + reply(b"F", 0, feature)
                             + reply(b"F", 0, feature)
                             + reply(b"S", 0, b"why=end"))
        board = self.make_board(serial)
        result = board.stream(bytes(1280), fs=16000, mels=1, speed=0, skip=(0, 0))
        self.assertIn("spp=320", board.cmd.call_args.args[0])
        self.assertEqual(result["packets_sent"], 1)
        self.assertEqual(result["bytes_sent"], 640)
        self.assertEqual(result["bad_len_back"], 1)
        self.assertEqual(result["dup_back"], 1)
        self.assertEqual(result["board"], {"why": "end"})
        np.testing.assert_array_equal(result["features"], [[1.25]])
        self.assertIsNone(serial.timeout)

    def test_write_failure_releases_reader_and_restores_timeout(self):
        serial = SerialReply(b"", fail_write=True)
        board = self.make_board(serial)
        with self.assertRaisesRegex(OSError, "Short write"):
            board.stream(bytes(640), fs=16000, speed=0)
        self.assertTrue(serial.cancelled)
        self.assertIsNone(serial.timeout)

    def test_invalid_skip_is_rejected_before_entering_binary_mode(self):
        board = self.make_board(SerialReply(b""))
        with self.assertRaisesRegex(ValueError, "Skipped packet"):
            board.stream(bytes(640), fs=16000, skip=(1,))
        board.cmd.assert_not_called()

    def test_reader_error_reaches_the_caller(self):
        class Disconnected(SerialReply):
            def read(self, size):
                super().read(size)
                raise OSError("Board disconnected")

        serial = Disconnected(b"")
        board = self.make_board(serial)
        with self.assertRaisesRegex(OSError, "Board disconnected"):
            board.stream(bytes(640), fs=16000, speed=0)
        self.assertIsNone(serial.timeout)


class DatasetTests(unittest.TestCase):
    def test_out_of_range_coordinates_have_no_label(self):
        starts = np.array([-1, 0, 16000 - 320, len(D.CLIPS) * D.FS])
        keep, _, labels = D.label_frames(starts)
        self.assertEqual(keep.tolist(), [False, True, False, False])
        self.assertEqual(labels.tolist(), [None, "on", "on", None])

    def test_surviving_coordinates_join_back_to_baseline(self):
        baseline_starts = np.array([0, 320, 640])
        baseline_features = np.array([[1.0], [2.0], [3.0]])
        surviving = dict(first_sample=np.array([0, 640]), features=np.array([[1.0], [3.0]]))
        self.assertEqual(compare_surviving(surviving, baseline_starts, baseline_features),
                         {"frames_matched": 2, "max_difference_db": 0.0})
        surviving["first_sample"] = np.array([0, 641])
        self.assertEqual(compare_surviving(surviving, baseline_starts, baseline_features),
                         {"frames_matched": 0, "max_difference_db": None})


if __name__ == "__main__":
    unittest.main()
