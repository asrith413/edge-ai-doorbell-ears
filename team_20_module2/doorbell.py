"""Shared helpers for the Module 2 doorbell project (team 20).

Everything here is written from the definitions in README section 5 so the
laptop pipeline and the board pipeline can be compared on the same numbers.
"""
from __future__ import annotations

import numpy as np

from team_audio import CLASSES, CLIPS_PER_CLASS, clip_list, get_clip

TEAM = 20
TEAM_NAME = "ontheedge"
FS = 16000
WIN = 480          # 30 ms
HOP = 320          # 20 ms
NFFT = 512
MELS = 40
MFCC = 0
CLIP_LEN = 16000   # one second per clip
CLIPS = clip_list(TEAM)
CLIP_LABELS = np.array([lab for _, lab in CLIPS])


# ------------------------------------------------------------------ quantisation
def quantise(x, bits: int = 16, S: float = 1.0):
    """q = clip(round(x/S*(2^(b-1)-1)), -2^(b-1), 2^(b-1)-1)."""
    x = np.asarray(x, dtype=np.float32)
    qmax = 2 ** (bits - 1) - 1
    qmin = -2 ** (bits - 1)
    q = np.clip(np.round(x / S * qmax), qmin, qmax)
    return q.astype("<i2" if bits == 16 else np.int8)


def dequantise(q, bits: int = 16, S: float = 1.0):
    qmax = 2 ** (bits - 1) - 1
    return (np.asarray(q, dtype=np.float32) * (S / qmax)).astype(np.float32)


def pack(q, bits: int = 16) -> bytes:
    if bits == 16:
        return np.asarray(q, dtype="<i2").tobytes()
    if bits == 8:
        return np.asarray(q, dtype=np.int8).tobytes()
    raise ValueError("bits must be 16 or 8")


def unpack(buf: bytes, bits: int = 16, S: float = 1.0):
    if bits == 16:
        q = np.frombuffer(buf, dtype="<i2")
    elif bits == 8:
        q = np.frombuffer(buf, dtype=np.int8)
    else:
        raise ValueError("bits must be 16 or 8")
    return dequantise(q, bits, S)


def fmt_for(bits: int) -> str:
    return {16: "i16", 8: "i8"}[bits]


# ------------------------------------------------------------------ features
def _mel_matrix(fs: int, nfft: int, mels: int) -> np.ndarray:
    """Exactly the board's HTK triangles: 20 Hz .. fs/2, float32 weights."""
    hz2mel = lambda f: 2595.0 * np.log10(1.0 + f / 700.0)
    mel2hz = lambda m: 700.0 * (10.0 ** (m / 2595.0) - 1.0)
    m0, m1 = hz2mel(20.0), hz2mel(fs / 2.0)
    edge = np.array([mel2hz(m0 + (m1 - m0) * i / (mels + 1)) for i in range(mels + 2)])
    nb = nfft // 2 + 1
    f = np.arange(nb, dtype=np.float64) * fs / nfft
    w = np.zeros((mels, nb), dtype=np.float32)
    for m in range(mels):
        lo, ce, hi = edge[m], edge[m + 1], edge[m + 2]
        rising = (f > lo) & (f <= ce)
        falling = (f > ce) & (f < hi)
        w[m, rising] = ((f[rising] - lo) / (ce - lo)).astype(np.float32)
        w[m, falling] = ((hi - f[falling]) / (hi - ce)).astype(np.float32)
    return w


def _dct_matrix(mels: int, mfcc: int) -> np.ndarray:
    q = np.arange(mfcc)[:, None]
    m = np.arange(mels)[None, :]
    scale = np.where(q == 0, np.sqrt(1.0 / mels), np.sqrt(2.0 / mels))
    return (scale * np.cos(np.pi * q * (2 * m + 1) / (2.0 * mels))).astype(np.float32)


def features(x, fs: int = FS, win: int = WIN, hop: int = HOP, nfft: int = NFFT,
             mels: int = MELS, mfcc: int = MFCC) -> np.ndarray:
    """NumPy implementation of the board's feature recipe. Returns (frames, dim)."""
    x = np.asarray(x, dtype=np.float32)
    n = len(x)
    if n < win:
        return np.zeros((0, mfcc or mels), dtype=np.float32)
    windows = np.lib.stride_tricks.sliding_window_view(x, win)[::hop]
    frames = windows * np.hanning(win).astype(np.float32)
    spec = np.fft.rfft(frames, n=nfft, axis=1)
    pw = (spec.real.astype(np.float32) ** 2 + spec.imag.astype(np.float32) ** 2) / np.float32(nfft)
    mel = pw @ _mel_matrix(fs, nfft, mels).T
    logmel = 10.0 * np.log10(np.maximum(mel, np.float32(1e-10)))
    if not mfcc:
        return logmel.astype(np.float32)
    return (logmel @ _dct_matrix(mels, mfcc).T).astype(np.float32)


# ------------------------------------------------------------------ labelling
def label_frames(first_sample, win: int = WIN, clip_len: int = CLIP_LEN):
    """Return (keep_mask, clip_id, label) for frames whose whole window sits in one clip."""
    first = np.asarray(first_sample, dtype=np.int64)
    cid = first // clip_len
    last = first + win - 1
    keep = (cid == last // clip_len) & (cid >= 0) & (cid < len(CLIPS))
    labels = np.full(cid.shape, None, dtype=object)
    valid = (cid >= 0) & (cid < len(CLIPS))
    labels[valid] = CLIP_LABELS[cid[valid]]
    return keep, cid, labels


def all_clips(fs: int = FS, antialias: bool = True, *, count: int = len(CLIPS)) -> np.ndarray:
    """Return the first count one-second clips in team order."""
    if not 1 <= count <= len(CLIPS):
        raise ValueError(f"count must be between 1 and {len(CLIPS)}")
    return np.concatenate([get_clip(TEAM, cid, fs=fs, antialias=antialias) for cid, _ in CLIPS[:count]])


def make_small_payload(seconds: float = 1.0):
    """A short 16 kHz i16 payload, for allocation and command tests."""
    n = int(seconds * FS)
    x = np.concatenate([get_clip(TEAM, cid, fs=FS, antialias=True) for cid, _ in CLIPS[:6]])
    x = np.resize(x, n).astype(np.float32)
    q = quantise(x, 16, 1.0)
    return pack(q, 16), "i16", dequantise(q, 16, 1.0)


def setting(bits: int, S: float, fs: int = FS, antialias: bool = True,
            win: int = WIN, hop: int = HOP, nfft: int = NFFT, mels: int = MELS,
            mfcc: int = MFCC):
    """Convenience: build (payload, fmt, meta) for one stream setting."""
    x = all_clips(fs=fs, antialias=antialias)
    q = quantise(x, bits=bits, S=S)
    return dict(payload=pack(q, bits), fmt=fmt_for(bits), bits=bits, S=S, fs=fs,
                antialias=antialias, win=win, hop=hop, nfft=nfft, mels=mels, mfcc=mfcc,
                quantised_samples=q, samples=dequantise(q, bits, S))
