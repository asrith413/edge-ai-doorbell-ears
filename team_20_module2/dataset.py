"""Build and verify the labelled Team 20 feature archive."""

from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

import doorbell as D

DATASET_NAME = "team_20_features_i16_16k.npz"


def class_counts(labels, clip_ids):
    for label in D.CLASSES:
        _, frames = np.unique(clip_ids[labels == label], return_counts=True)
        yield label, len(frames), np.unique(frames), int(frames.sum())


def class_summary(labels, clip_ids):
    lines = ["", f"{'Class':<9} {'Clips':>5} {'Fr/clip':>7} {'Frames':>6}"]
    for label, clips, per_clip, frames in class_counts(labels, clip_ids):
        per_clip_text = "/".join(map(str, per_clip))
        lines.append(f"{label:<9} {clips:>5,} {per_clip_text:>7} {frames:>6,}")
    lines.append(f"{'Total':<9} {len(np.unique(clip_ids)):>5,} {'':>7} {len(labels):>6,}")
    return "\n".join(lines)


def build_dataset(features, first_sample):
    samples = len(D.CLIPS) * D.FS
    expected_first = np.arange(0, samples - D.WIN + 1, D.HOP, dtype=np.int64)
    if not np.array_equal(first_sample, expected_first):
        raise ValueError("The baseline capture has missing or misaligned frame coordinates")
    if features.shape != (len(expected_first), D.MELS) or not np.isfinite(features).all():
        raise ValueError("The baseline capture has invalid feature values or dimensions")
    features = features.astype(np.float32)
    keep, clip_ids, labels = D.label_frames(expected_first)
    clean_labels = np.asarray(labels[keep], dtype="U8")
    clean_clips = clip_ids[keep].astype(np.int32)
    return dict(
        class_summary=np.asarray(class_summary(clean_labels, clean_clips)),
        features=features[keep], label=clean_labels, clip_id=clean_clips,
        first_sample=expected_first[keep], features_all=features, first_sample_all=expected_first,
        fs=np.int32(D.FS), win=np.int32(D.WIN), hop=np.int32(D.HOP), nfft=np.int32(D.NFFT),
        mels=np.int32(D.MELS), fmt=np.asarray("i16"), scale=np.float32(1), team=np.int32(D.TEAM),
    )


def verify_archive(path):
    with np.load(path, allow_pickle=False) as data:
        regenerated = build_dataset(data["features_all"], data["first_sample_all"])
        for name, expected in regenerated.items():
            if name == "class_summary" and name not in data.files:
                continue  # Accept original archives that predate the viewer summary.
            if not np.array_equal(data[name], expected):
                raise ValueError(f"The stored {name} does not match the regenerated dataset")
    return regenerated


def write_archive(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, suffix=".npz", delete=False) as temporary:
        staged = Path(temporary.name)
    try:
        np.savez_compressed(staged, **data)
        verify_archive(staged)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)
