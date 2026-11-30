"""Experimental, offline YuNet/SFace face embeddings; not an authentication system.

The LFW cosine threshold below is from OpenCV's face recognition tutorial. It
has not been validated for this application's cameras, users, or enrollment
procedure. This module does not provide liveness or presentation-attack detection.
"""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Protocol, Sequence

import cv2
import numpy as np


MODEL_DIR = Path(__file__).resolve().parents[2] / "data" / "face_models"
YUNET_FILENAME = "face_detection_yunet_2023mar.onnx"
SFACE_FILENAME = "face_recognition_sface_2021dec.onnx"
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
SFACE_SHA256 = "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"
EXPERIMENTAL_COSINE_THRESHOLD = 0.363


class FaceAuthenticator(Protocol):
    def verify_face(self, frame_rgb) -> bool:
        ...


class FaceCaptureError(ValueError):
    """The input is invalid or does not contain exactly one detected face."""


def _check_model(path: Path, expected_hash: str) -> None:
    if not path.is_file():
        raise FileNotFoundError(
            f"Face model not found: {path}. Run python examples\\download_face_models.py"
        )
    with path.open("rb") as model:
        digest = hashlib.sha256()
        for chunk in iter(lambda: model.read(1024 * 1024), b""):
            digest.update(chunk)
    if digest.hexdigest() != expected_hash:
        raise ValueError(f"Face model SHA-256 mismatch: {path}")


class FaceEngine:
    """Extract 128-dimensional SFace embeddings from BGR uint8 frames.

    The detector count applies only to faces YuNet actually detects. Instances
    are not thread-safe because the detector's input size is mutable.
    """

    model_id = "opencv-zoo-yunet-2023mar-sface-2021dec"

    def __init__(self, model_dir: Path | str | None = None):
        directory = Path(model_dir) if model_dir is not None else MODEL_DIR
        detector_path = directory / YUNET_FILENAME
        recognizer_path = directory / SFACE_FILENAME
        _check_model(detector_path, YUNET_SHA256)
        _check_model(recognizer_path, SFACE_SHA256)
        self._detector = cv2.FaceDetectorYN.create(str(detector_path), "", (320, 320))
        self._recognizer = cv2.FaceRecognizerSF.create(str(recognizer_path), "")

    def extract(self, frame_bgr: np.ndarray) -> list[float]:
        if (
            not isinstance(frame_bgr, np.ndarray)
            or frame_bgr.dtype != np.uint8
            or frame_bgr.ndim != 3
            or frame_bgr.shape[2] != 3
            or frame_bgr.shape[0] == 0
            or frame_bgr.shape[1] == 0
        ):
            raise FaceCaptureError("Expected a non-empty uint8 BGR image")
        if self._detector is None or self._recognizer is None:
            raise RuntimeError("FaceEngine is closed")
        self._detector.setInputSize((frame_bgr.shape[1], frame_bgr.shape[0]))
        _, faces = self._detector.detect(frame_bgr)
        count = 0 if faces is None else len(faces)
        if count != 1:
            raise FaceCaptureError(f"Expected exactly one face; detected {count}")
        aligned = self._recognizer.alignCrop(frame_bgr, faces[0])
        embedding = self._recognizer.feature(aligned).reshape(-1)
        if embedding.size != 128:
            raise ValueError("SFace returned an invalid embedding dimension")
        return _vector(embedding).tolist()

    def close(self) -> None:
        """Release OpenCV model references. Calling close repeatedly is safe."""
        self._detector = None
        self._recognizer = None


def _vector(values: Sequence[float]) -> np.ndarray:
    try:
        vector = np.asarray(values)
        if vector.ndim != 1 or vector.size == 0 or vector.dtype.kind not in "iuf":
            raise ValueError
        vector = vector.astype(np.float64)
        if not np.all(np.isfinite(vector)) or not np.any(vector):
            raise ValueError
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError("Embedding must be a non-empty, finite, non-zero numeric vector") from exc
    return vector


def mean_embedding(samples: Sequence[Sequence[float]]) -> list[float]:
    """Arithmetic mean of at least three valid, equally sized embeddings."""
    if len(samples) < 3:
        raise ValueError("At least three embeddings are required")
    vectors = [_vector(sample) for sample in samples]
    if any(vector.size != vectors[0].size for vector in vectors[1:]):
        raise ValueError("Embedding dimensions must match")
    mean = np.sum(np.stack(vectors) / len(vectors), axis=0)
    return _vector(mean).tolist()


def compare_embeddings(template: Sequence[float], candidate: Sequence[float]) -> float:
    """Return cosine similarity in [-1, 1], rejecting invalid vectors."""
    left, right = _vector(template), _vector(candidate)
    if left.size != right.size:
        raise ValueError("Embedding dimensions must match")
    left = left / np.max(np.abs(left))
    right = right / np.max(np.abs(right))
    score = np.dot(left / np.linalg.norm(left), right / np.linalg.norm(right))
    return float(np.clip(score, -1.0, 1.0))
