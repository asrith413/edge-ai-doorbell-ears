"""Mission 5 -- laptop vs board (domain shift).

Use --offline to reproduce every comparison from the committed board captures.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import doorbell as D
from board_link import board_session
from stream_checks import stream_evidence

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"

SETTINGS = {
    "i16_16k_S1": dict(bits=16, S=1.0, fs=16000, antialias=True, win=480, hop=320,
                       nfft=512, mels=40, mfcc=0, from_dataset=True),
    "i8_16k_S1": dict(bits=8, S=1.0, fs=16000, antialias=True, win=480, hop=320,
                      nfft=512, mels=40, mfcc=0),
    "i8_16k_S05": dict(bits=8, S=0.5, fs=16000, antialias=True, win=480, hop=320,
                       nfft=512, mels=40, mfcc=0),
    "i16_8k_nofilter": dict(bits=16, S=1.0, fs=8000, antialias=False, win=240, hop=160,
                            nfft=512, mels=40, mfcc=0),
}


def stream_setting(name, cfg, port, baud):
    payload_path = RESULTS / f"board_{name}.npz"
    x = D.all_clips(fs=cfg["fs"], antialias=cfg["antialias"])
    q = D.quantise(x, cfg["bits"], cfg["S"])
    payload = D.pack(q, cfg["bits"])
    with board_session(port, baud) as b:
        r = b.stream(payload, fs=cfg["fs"], fmt=D.fmt_for(cfg["bits"]), scale=cfg["S"],
                     win=cfg["win"], hop=cfg["hop"], nfft=cfg["nfft"], mels=cfg["mels"],
                     mfcc=cfg["mfcc"], feat=True, store="none", speed=1.0,
                     samples_per_packet=max(64, cfg["fs"] // 50))
    if not stream_evidence(r, len(x), cfg["bits"] // 8)["zero_loss"]:
        raise RuntimeError(f"Incomplete board capture for {name}")
    f, first = r["features"], r["first_sample"]
    np.savez_compressed(payload_path, features=f, first_sample=first,
                        lost=r["lost_features"], board=json.dumps(r["board"]))
    return f, first


def board_features(name, cfg, offline, port, baud):
    if cfg.get("from_dataset"):
        with np.load(ROOT / "team_20_features_i16_16k.npz", allow_pickle=False) as data:
            return data["features_all"], data["first_sample_all"]
    path = RESULTS / f"board_{name}.npz"
    if path.is_file():
        with np.load(path, allow_pickle=False) as data:
            return data["features"], data["first_sample"]
    if offline:
        raise RuntimeError(f"Missing board capture for {name}: {path}")
    return stream_setting(name, cfg, port, baud)


def per_class_matrix(diff, labels):
    out = np.zeros((len(D.CLASSES), diff.shape[1]))
    for i, lab in enumerate(D.CLASSES):
        m = labels == lab
        out[i] = diff[m].mean(axis=0) if m.any() else np.nan
    return out


def draw_heat(figures, name, mat, title):
    fig, ax = plt.subplots(figsize=(9, 3.2))
    im = ax.imshow(mat, aspect="auto", cmap="inferno")
    ax.set_yticks(range(len(D.CLASSES))); ax.set_yticklabels(D.CLASSES)
    ax.set_xlabel("mel band"); ax.set_title(title)
    fig.colorbar(im, ax=ax, label="mean |dB difference|")
    fig.tight_layout()
    fig.savefig(figures / f"m5_heat_{name}.png", dpi=150)
    plt.close(fig)


def nearest_centroid(laptop, board, clip_ids, seed=0):
    """Per-clip (mean,std) -> 80-d vector; 2/3 train, 1/3 test."""
    nclip = len(D.CLIPS)
    def clip_vectors(F):
        out = np.zeros((nclip, 2 * F.shape[1]), dtype=np.float32)
        for c in range(nclip):
            m = clip_ids == c
            v = F[m]
            out[c, :F.shape[1]] = v.mean(axis=0)
            out[c, F.shape[1]:] = v.std(axis=0) + 1e-6
        return out
    Xl, Xb = clip_vectors(laptop), clip_vectors(board)
    rng = np.random.default_rng(seed)
    perm = rng.permutation(nclip)
    cut = int(2 * nclip / 3)
    tr, te = perm[:cut], perm[cut:]
    mu, sd = Xl[tr].mean(axis=0), Xl[tr].std(axis=0) + 1e-6
    Zl = (Xl - mu) / sd
    Zb = (Xb - mu) / sd
    cent = np.array([Zl[tr][D.CLIP_LABELS[tr] == lab].mean(axis=0) for lab in D.CLASSES])
    def acc(Z):
        d = ((Z[te, None, :] - cent[None, :, :]) ** 2).sum(axis=2)
        return float(np.mean(np.asarray(D.CLASSES)[np.argmin(d, axis=1)] == D.CLIP_LABELS[te]))
    return acc(Zl), acc(Zb)



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Require saved board captures")
    parser.add_argument("--port", default="COM3")
    parser.add_argument("--baud", type=int, default=2000000)
    parser.add_argument("--output-dir", type=Path, default=ROOT)
    args = parser.parse_args()
    figures, results = args.output_dir / "figures", args.output_dir / "results"
    figures.mkdir(parents=True, exist_ok=True)
    results.mkdir(parents=True, exist_ok=True)
    out = {"settings": {}}
    accuracy_rows = []

    for name, cfg in SETTINGS.items():
        print(f"Setting {name}")
        board, first = board_features(name, cfg, args.offline, args.port, args.baud)
        fs, win, hop = (cfg[key] for key in ("fs", "win", "hop"))
        recipe = (fs, win, hop, cfg["nfft"], cfg["mels"])
        audio = D.all_clips(fs=fs, antialias=cfg["antialias"])
        filtered = audio if cfg["antialias"] else D.all_clips(fs=fs, antialias=True)
        quantised = D.quantise(audio, cfg["bits"], cfg["S"])

        laptop = D.features(filtered, *recipe)
        expected_first = np.arange(0, len(audio) - win + 1, hop)
        if board.shape != laptop.shape or not np.array_equal(first, expected_first):
            raise RuntimeError(f"Incomplete or misaligned capture for {name}")
        if not np.isfinite(board).all():
            raise RuntimeError(f"Non-finite features in {name}")

        keep, clip_ids, labels = D.label_frames(first, win=win, clip_len=fs)
        clip_ids, labels = clip_ids[keep], labels[keep]
        laptop, board = laptop[keep], board[keep]
        same_input = D.features(D.dequantise(quantised, cfg["bits"], cfg["S"]), *recipe)[keep]
        unquantised_input = laptop if cfg["antialias"] else D.features(audio, *recipe)[keep]
        total = np.abs(laptop - board)
        compute = np.abs(same_input - board)
        quantisation = np.abs(unquantised_input - same_input)
        if compute.max() > 0.05:
            raise RuntimeError(f"{name} exceeds the 0.05 dB same-input tolerance")

        laptop_acc, board_acc = nearest_centroid(laptop, board, clip_ids)
        accuracy_rows.append((name, laptop_acc, board_acc))
        result = dict(
            frames=len(board), clips=int(len(np.unique(clip_ids))),
            laptop_antialias=True, board_antialias=cfg["antialias"],
            laptop_vs_board=dict(mean=float(total.mean()), worst=float(total.max()),
                                 per_band_mean=total.mean(axis=0).tolist(),
                                 per_band_worst=total.max(axis=0).tolist()),
            board_vs_quant=dict(mean=float(compute.mean()), worst=float(compute.max()),
                                per_band_mean=compute.mean(axis=0).tolist()),
            quantisation_only=dict(mean=float(quantisation.mean()), worst=float(quantisation.max())),
            laptop_vs_board_per_class={
                label: dict(mean=float(total[labels == label].mean()),
                            worst=float(total[labels == label].max())) for label in D.CLASSES
            },
            nearest_centroid=dict(laptop=laptop_acc, board=board_acc),
        )
        if not cfg["antialias"]:
            aliasing = np.abs(laptop - unquantised_input)
            result["aliasing_only"] = dict(mean=float(aliasing.mean()), worst=float(aliasing.max()))
            draw_heat(figures, name + "_aliasing", per_class_matrix(aliasing, labels),
                      "8 kHz: filtered versus unfiltered laptop audio")
        out["settings"][name] = result
        print(f"  Mean difference {total.mean():.4f} dB | max {total.max():.2f} dB | "
              f"same-input max {compute.max():.6f} dB")
        print(f"  Classifier: laptop {laptop_acc:.2%}, board {board_acc:.2%}")

        draw_heat(figures, name + "_laptop", per_class_matrix(total, labels),
                  f"{name}: filtered laptop float32 versus board")
        draw_heat(figures, name + "_quant", per_class_matrix(compute, labels),
                  f"{name}: NumPy versus board on the same quantised samples")

    fig, ax = plt.subplots(figsize=(9, 4))
    positions = np.arange(len(accuracy_rows))
    ax.bar(positions - 0.19, [r[1] for r in accuracy_rows], width=0.38, label="Laptop features")
    ax.bar(positions + 0.19, [r[2] for r in accuracy_rows], width=0.38, label="Board features")
    ax.set_xticks(positions, [r[0] for r in accuracy_rows], rotation=15, ha="right")
    ax.set_ylim(0, 1)
    ax.set_ylabel("Held-out clip accuracy")
    ax.set_title("Mission 5: nearest-centroid classifier on filtered laptop references")
    ax.legend()
    fig.tight_layout()
    fig.savefig(figures / "m5_accuracy.png", dpi=150)
    plt.close(fig)
    (results / "mission5.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, TimeoutError, ValueError) as error:
        raise SystemExit(str(error)) from None
