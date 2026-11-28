"""Mission 5 -- laptop vs board (domain shift).

Run with --offline to use the saved i16 dataset only.  Without the flag the
script also streams the i8 and 8 kHz settings from the board (needs COM3).
"""
from __future__ import annotations

import argparse
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

import doorbell as D
from team_audio import get_clip

ROOT = D.__file__.rsplit("\\", 1)[0] + "\\"
RESULTS, FIGURES = ROOT + "results\\", ROOT + "figures\\"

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


def stream_setting(name, cfg):
    from board_link import Board
    payload_path = RESULTS + f"board_{name}.npz"
    if os.path.exists(payload_path):
        d = np.load(payload_path)
        return d["features"], d["first_sample"]
    x = D.all_clips(fs=cfg["fs"], antialias=cfg["antialias"])
    q = D.quantise(x, cfg["bits"], cfg["S"])
    payload = D.pack(q, cfg["bits"])
    b = Board("COM3", 921600)
    b.ping()
    try:
        r = b.stream(payload, fs=cfg["fs"], fmt=D.fmt_for(cfg["bits"]), scale=cfg["S"],
                     win=cfg["win"], hop=cfg["hop"], nfft=cfg["nfft"], mels=cfg["mels"],
                     mfcc=cfg["mfcc"], feat=True, store="none", speed=4.0,
                     samples_per_packet=max(64, cfg["fs"] // 50))
        f, first = r["features"], r["first_sample"]
        np.savez_compressed(payload_path, features=f, first_sample=first,
                            lost=r["lost_features"], board=json.dumps(r["board"], default=str))
        print(f"  streamed {name}: {len(f)} frames, lost {r['lost_features']}, "
              f"avg {r['board']['avg_us']} us")
        return f, first
    finally:
        try:
            b.set_baud(921600)
        except Exception:
            pass
        b.close()


def board_features(name, cfg, offline):
    if cfg.get("from_dataset"):
        d = np.load(ROOT + "team_20_features_i16_16k.npz")
        return d["features_all"], d["first_sample_all"]
    if offline:
        return None, None
    return stream_setting(name, cfg)


def per_class_matrix(diff, labels):
    out = np.zeros((len(D.CLASSES), diff.shape[1]))
    for i, lab in enumerate(D.CLASSES):
        m = labels == lab
        out[i] = diff[m].mean(axis=0) if m.any() else np.nan
    return out


def draw_heat(name, mat, title):
    fig, ax = plt.subplots(figsize=(9, 3.2))
    im = ax.imshow(mat, aspect="auto", cmap="inferno")
    ax.set_yticks(range(len(D.CLASSES))); ax.set_yticklabels(D.CLASSES)
    ax.set_xlabel("mel band"); ax.set_title(title)
    fig.colorbar(im, ax=ax, label="mean |dB difference|")
    fig.tight_layout(); fig.savefig(FIGURES + f"m5_heat_{name}.png", dpi=150); plt.close(fig)


def nearest_centroid(laptop, board, labels, seed=0):
    """Per-clip (mean,std) -> 80-d vector; 2/3 train, 1/3 test."""
    nclip = len(labels)
    def clip_vectors(F):
        out = np.zeros((nclip, 2 * F.shape[1]), dtype=np.float32)
        for c in range(nclip):
            m = labels == c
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
        return float(np.mean(D.CLASSES[np.argmin(d, axis=1)] == D.CLIP_LABELS[te]))
    return acc(Zl), acc(Zb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    out = {"settings": {}, "offline": args.offline}
    accs = []

    for name, cfg in SETTINGS.items():
        print("setting", name)
        fboard, first = board_features(name, cfg, args.offline)
        if fboard is None:
            out["settings"][name] = {"status": "needs board (ESP disconnected)"}
            print("  skipped: needs board")
            continue

        x = D.all_clips(fs=cfg["fs"], antialias=cfg["antialias"])
        q = D.quantise(x, cfg["bits"], cfg["S"])
        f_laptop = D.features(x, cfg["fs"], cfg["win"], cfg["hop"], cfg["nfft"], cfg["mels"])
        f_quant = D.features(D.dequantise(q, cfg["bits"], cfg["S"]), cfg["fs"],
                             cfg["win"], cfg["hop"], cfg["nfft"], cfg["mels"])
        keep, cid, labels = D.label_frames(first, win=cfg["win"], clip_len=cfg["fs"])
        cid, labels = cid[keep], labels[keep]
        idx = (first[keep] // cfg["hop"]).astype(int)
        fl, fq, fb = f_laptop[idx], f_quant[idx], fboard[keep]
        n = min(len(fl), len(fb))
        fl, fq, fb, cid, labels = fl[:n], fq[:n], fb[:n], cid[:n], labels[:n]

        dl = np.abs(fl - fb)
        dq = np.abs(fq - fb)
        dquant = np.abs(fl - fq)
        cls_idx = np.array([D.CLASSES.index(l) for l in labels])
        res = dict(
            frames=n, per_clip=int(len(np.unique(cid))),
            laptop_vs_board=dict(mean=float(dl.mean()), worst=float(dl.max()),
                                 per_band_mean=dl.mean(axis=0).tolist(),
                                 per_band_worst=dl.max(axis=0).tolist()),
            board_vs_quant=dict(mean=float(dq.mean()), worst=float(dq.max()),
                                per_band_mean=dq.mean(axis=0).tolist()),
            laptop_vs_quant=dict(mean=float(dquant.mean()), worst=float(dquant.max())),
        )
        lb = np.array([D.CLASSES.index(l) for l in labels])
        res["laptop_vs_board_per_class"] = {
            lab: dict(mean=float(dl[lb == i].mean()), worst=float(dl[lb == i].max()))
            for i, lab in enumerate(D.CLASSES)}
        res["clip_mean_std"] = {}

        # nearest centroid using clean frames, per clip (144 clips)
        nclip = len(D.CLIPS)
        def clip_vectors(F):
            o = np.zeros((nclip, 2 * F.shape[1]), dtype=np.float32)
            for c in range(nclip):
                m = cid == c
                o[c, :F.shape[1]] = F[m].mean(axis=0)
                o[c, F.shape[1]:] = F[m].std(axis=0) + 1e-6
            return o
        Xl, Xb = clip_vectors(fl), clip_vectors(fb)
        rng = np.random.default_rng(0)
        perm = rng.permutation(nclip); cut = int(2 * nclip / 3)
        tr, te = perm[:cut], perm[cut:]
        mu, sd = Xl[tr].mean(axis=0), Xl[tr].std(axis=0) + 1e-6
        Zl, Zb = (Xl - mu) / sd, (Xb - mu) / sd
        cent = np.array([Zl[tr][D.CLIP_LABELS[tr] == lab].mean(axis=0) for lab in D.CLASSES])
        def acc(Z):
            dd = ((Z[te, None, :] - cent[None, :, :]) ** 2).sum(axis=2)
            return float(np.mean(np.asarray(D.CLASSES)[np.argmin(dd, axis=1)] == D.CLIP_LABELS[te]))
        res["nearest_centroid"] = dict(laptop=acc(Zl), board=acc(Zb))
        accs.append((name, res["nearest_centroid"]["laptop"], res["nearest_centroid"]["board"]))
        out["settings"][name] = res

        print(f"  laptop vs board: mean {res['laptop_vs_board']['mean']:.2f} dB, "
              f"worst {res['laptop_vs_board']['worst']:.2f} dB; "
              f"board vs quant {res['board_vs_quant']['mean']:.4f} dB")
        print(f"  nearest centroid: laptop {res['nearest_centroid']['laptop']:.3f}, "
              f"board {res['nearest_centroid']['board']:.3f}")

        draw_heat(name + "_laptop", per_class_matrix(dl, labels),
                  f"{name}: laptop float32 vs board")
        draw_heat(name + "_quant", per_class_matrix(dq, labels),
                  f"{name}: board vs NumPy on the same quantised samples")

    # accuracy summary
    if accs:
        fig, ax = plt.subplots(figsize=(7.5, 4))
        x = np.arange(len(accs))
        ax.bar(x - 0.2, [a[1] for a in accs], 0.4, label="laptop features")
        ax.bar(x + 0.2, [a[2] for a in accs], 0.4, label="board features")
        ax.set_xticks(x); ax.set_xticklabels([a[0] for a in accs], rotation=20, ha="right", fontsize=8)
        ax.set_ylabel("accuracy"); ax.set_ylim(0, 1.05); ax.legend(); ax.grid(axis="y", alpha=0.3)
        ax.set_title("Mission 5: nearest-centroid accuracy, train on laptop / test on laptop vs board")
        fig.tight_layout(); fig.savefig(FIGURES + "m5_accuracy.png", dpi=150); plt.close(fig)

    with open(RESULTS + "mission5.json", "w") as f:
        json.dump(out, f, indent=2)
    print("wrote results/mission5.json")


if __name__ == "__main__":
    main()
