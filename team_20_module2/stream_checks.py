"""Shared accounting for measured ESP32-S3 streams."""

import numpy as np


def stream_evidence(result, expected_samples, sample_bytes, *, gaps=0):
    """Record host timing separately from board-observed delivery."""
    board = result["board"]
    host_seconds = result["send_seconds"]
    board_samples = board["samples"] if board is not None else None
    board_seconds = board["ms"] / 1000 if board is not None else None
    received_bytes = board_samples * sample_bytes if board_samples is not None else None
    received_features = len(result["features"])
    clean = (
        board is not None
        and board["why"] == "end"
        and board_samples == expected_samples
        and board["frames_ok"] == result["packets_sent"] + 1  # END also has a CRC
        and board["seq_gaps"] == gaps
        and board["features"] == received_features
        and result["bad_crc_back"] == 0
        and result.get("bad_len_back", 0) == 0
        and result.get("dup_back", 0) == 0
        and all(board[key] == 0 for key in ("bad_crc", "bad_len", "dup", "uart_errors", "store_full"))
    )
    return dict(
        packets_sent=result["packets_sent"], expected_samples=expected_samples,
        received_samples=board_samples, received_bytes=received_bytes,
        audio_seconds=result["audio_seconds"], host_send_seconds=host_seconds,
        board_seconds=board_seconds,
        host_speed=result["audio_seconds"] / host_seconds if host_seconds else None,
        received_bytes_per_s=received_bytes / board_seconds if board_seconds else None,
        expected_features=result["expected_features"], received_features=received_features,
        return_crc_errors=result["bad_crc_back"],
        return_length_errors=result.get("bad_len_back", 0),
        return_duplicates=result.get("dup_back", 0), board=board,
        clean=clean, zero_loss=clean and gaps == 0 and received_features == result["expected_features"],
    )


def timing_summary(result):
    """Summarize feature timings when the board actually returned frames."""
    compute_us = result["compute_us"]
    lag_ms = result["lag_s"] * 1000
    return dict(
        compute_us_avg=float(np.mean(compute_us)) if len(compute_us) else None,
        compute_us_max=int(np.max(compute_us)) if len(compute_us) else None,
        lag_ms_median=float(np.median(lag_ms)) if len(lag_ms) else None,
        lag_ms_max=float(np.max(lag_ms)) if len(lag_ms) else None,
    )
