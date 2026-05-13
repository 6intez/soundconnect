from pathlib import Path

import librosa


def inspect_normalized_audio(asset: dict) -> dict:
    normalized_file = Path(asset["normalized_path"])

    y, sr = librosa.load(
        path=str(normalized_file),
        sr=None,
        mono=True,
    )

    duration_seconds = float(librosa.get_duration(y=y, sr=sr))

    return {
        "asset_id": asset["asset_id"],
        "normalized_path": str(normalized_file),
        "samples_count": len(y),
        "sample_rate_loaded": sr,
        "duration_seconds_loaded": duration_seconds,
        "db_duration_seconds": asset["duration_seconds"],
        "db_sample_rate": asset["sample_rate"],
        "db_channels": asset["channels"],
        "status": asset["status"],
    }


def compute_baseline_embedding_vector(asset: dict) -> list:
    normalized_file = Path(asset["normalized_path"])

    y, sr = librosa.load(
        path=str(normalized_file),
        sr=None,
        mono=True,
    )

    mfcc = librosa.feature.mfcc(
        y=y,
        sr=sr,
        n_mfcc=64,
    )

    vector = []

    for row in mfcc:
        vector.append(float(row.mean()))

    for row in mfcc:
        vector.append(float(row.std()))

    if len(vector) < 128:
        vector.extend([0.0] * (128 - len(vector)))
    elif len(vector) > 128:
        vector = vector[:128]

    return vector


def compute_chroma_snapshot(asset: dict) -> dict:
    normalized_file = Path(asset["normalized_path"])

    y, sr = librosa.load(
        path=str(normalized_file),
        sr=None,
        mono=True,
    )

    chroma = librosa.feature.chroma_stft(
        y=y,
        sr=sr,
        n_chroma=12,
    )

    chroma_mean = [float(row.mean()) for row in chroma]
    chroma_std = [float(row.std()) for row in chroma]

    return {
        "sample_rate_loaded": int(sr),
        "frames_count": int(chroma.shape[1]),
        "chroma_mean": chroma_mean,
        "chroma_std": chroma_std,
    }