"""Deterministic experimental embeddings for short tracked-hand motions.

Each sequence is interpolated onto eight equally spaced points in elapsed
time. At each point, Left and Right slots contain a presence flag, the
observed wrist position, and the other 20 landmarks relative to the wrist
and normalized by hand size. Missing slots are zero-filled with a zero
presence flag. The final feature is elapsed duration in seconds.

This interpretable fixed-layout representation is not a trained model and
has not been validated as a biometric or security control.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from collections.abc import Sequence
from numbers import Real
from typing import Optional

from .hand_tracking import DetectedHand

MotionSample = tuple[float, list[DetectedHand]]

_LANDMARK_COUNT = 21
_TEMPORAL_BINS = 8
_HAND_SLOTS = ("Left", "Right")
_FEATURES_PER_HAND = 64
_EMBEDDING_DIMENSION = _TEMPORAL_BINS * len(_HAND_SLOTS) * _FEATURES_PER_HAND + 1


def _finite_number(value: object, description: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{description} must be a finite number")
    try:
        result = float(value)
    except (OverflowError, TypeError, ValueError) as exc:
        raise ValueError(f"{description} must be a finite number") from exc
    if not math.isfinite(result):
        raise ValueError(f"{description} must be a finite number")
    return result


def _read_hand(hand: object) -> tuple[str, tuple[tuple[float, float, float], ...]]:
    if not isinstance(hand, DetectedHand):
        raise ValueError("each detected hand must be a DetectedHand")
    if hand.handedness not in _HAND_SLOTS:
        raise ValueError("handedness must be 'Left' or 'Right'")
    score = _finite_number(hand.score, "hand score")
    if not 0.0 <= score <= 1.0:
        raise ValueError("hand score must be between 0 and 1")
    if (not isinstance(hand.landmarks, Sequence)
            or isinstance(hand.landmarks, (str, bytes))
            or len(hand.landmarks) != _LANDMARK_COUNT):
        raise ValueError(f"each hand must have exactly {_LANDMARK_COUNT} landmarks")

    coordinates = []
    for landmark in hand.landmarks:
        try:
            x = _finite_number(landmark.x, "landmark x")
            y = _finite_number(landmark.y, "landmark y")
            z = _finite_number(landmark.z, "landmark z")
        except AttributeError as exc:
            raise ValueError("each landmark must provide x, y, and z coordinates") from exc
        coordinates.append((x, y, z))
    return hand.handedness, tuple(coordinates)


def _validate_samples(
    samples: Sequence[MotionSample],
) -> tuple[list[float], list[dict[str, tuple[tuple[float, float, float], ...]]]]:
    if (not isinstance(samples, Sequence)
            or isinstance(samples, (str, bytes))
            or len(samples) < 3):
        raise ValueError("a motion sequence must contain at least 3 samples")

    timestamps: list[float] = []
    frames: list[dict[str, tuple[tuple[float, float, float], ...]]] = []
    detected_frame_count = 0
    for sample in samples:
        if not isinstance(sample, tuple) or len(sample) != 2:
            raise ValueError("each sample must be a (timestamp, hands) tuple")
        timestamp = _finite_number(sample[0], "timestamp")
        hands = sample[1]
        if (not isinstance(hands, list)
                or len(hands) > len(_HAND_SLOTS)):
            raise ValueError("each sample must contain a list of at most 2 hands")
        frame: dict[str, tuple[tuple[float, float, float], ...]] = {}
        for hand in hands:
            label, coordinates = _read_hand(hand)
            if label in frame:
                raise ValueError("a sample cannot contain duplicate handedness labels")
            frame[label] = coordinates
        if frame:
            detected_frame_count += 1
        timestamps.append(timestamp)
        frames.append(frame)

    if detected_frame_count < 3:
        raise ValueError("a motion sequence must have detected hands in at least 3 samples")
    if any(later <= earlier for earlier, later in zip(timestamps, timestamps[1:])):
        raise ValueError("timestamps must be strictly increasing")
    duration = timestamps[-1] - timestamps[0]
    if not math.isfinite(duration) or duration <= 0.0:
        raise ValueError("motion duration must be finite and positive")
    return timestamps, frames


def _interpolated_landmarks(
    target_time: float,
    timestamps: list[float],
    frames: list[dict[str, tuple[tuple[float, float, float], ...]]],
    handedness: str,
) -> Optional[tuple[tuple[float, float, float], ...]]:
    right = bisect_left(timestamps, target_time)
    if right < len(timestamps) and timestamps[right] == target_time:
        return frames[right].get(handedness)
    if right == 0:
        return frames[0].get(handedness)
    if right == len(timestamps):
        return frames[-1].get(handedness)

    left = right - 1
    left_hand = frames[left].get(handedness)
    right_hand = frames[right].get(handedness)
    if left_hand is None or right_hand is None:
        return None

    fraction = (target_time - timestamps[left]) / (timestamps[right] - timestamps[left])
    return tuple(
        tuple((1.0 - fraction) * a + fraction * b for a, b in zip(a_point, b_point))
        for a_point, b_point in zip(left_hand, right_hand)
    )


def _hand_features(
    landmarks: Optional[tuple[tuple[float, float, float], ...]],
) -> list[float]:
    if landmarks is None:
        return [0.0] * _FEATURES_PER_HAND

    wrist = landmarks[0]
    scale = max(
        (math.hypot(point[0] - wrist[0], point[1] - wrist[1])
         for point in landmarks[1:]),
        default=0.0,
    )
    if not math.isfinite(scale):
        raise ValueError("landmark coordinates have an unrepresentable scale")
    if scale == 0.0:
        scale = 1.0
    features = [1.0, *wrist]
    for point in landmarks[1:]:
        features.extend((
            (point[0] - wrist[0]) / scale,
            (point[1] - wrist[1]) / scale,
            (point[2] - wrist[2]) / scale,
        ))
    if not all(math.isfinite(value) for value in features):
        raise ValueError("landmark coordinates produce non-finite motion features")
    return features


def embed_sequence(samples: Sequence[MotionSample]) -> list[float]:
    """Return a fixed 1,025-value temporal embedding for one motion sequence.

    The sequence needs at least three timestamped samples with detected hands.
    Input timestamps must be finite and strictly increasing; each detected hand
    must have 21 finite landmarks and a Left/Right handedness label.
    """
    timestamps, frames = _validate_samples(samples)
    duration = timestamps[-1] - timestamps[0]
    embedding: list[float] = []
    for bin_index in range(_TEMPORAL_BINS):
        target_time = timestamps[0] + duration / (_TEMPORAL_BINS - 1) * bin_index
        for handedness in _HAND_SLOTS:
            landmarks = _interpolated_landmarks(
                target_time, timestamps, frames, handedness
            )
            embedding.extend(_hand_features(landmarks))
    embedding.append(duration)
    if len(embedding) != _EMBEDDING_DIMENSION:
        raise ValueError("motion embedding has an unexpected dimension")
    return embedding


def _numeric_vector(vector: Sequence[float], name: str) -> list[float]:
    if (not isinstance(vector, Sequence)
            or isinstance(vector, (str, bytes))
            or len(vector) == 0):
        raise ValueError(f"{name} must be a non-empty numeric sequence")
    return [_finite_number(value, f"{name} value") for value in vector]


def enroll(samples: Sequence[Sequence[float]]) -> list[float]:
    """Return the centroid of at least three finite, equal-sized embeddings."""
    if (not isinstance(samples, Sequence)
            or isinstance(samples, (str, bytes))
            or len(samples) < 3):
        raise ValueError("enrollment requires at least 3 embeddings")
    embeddings = [_numeric_vector(embedding, "embedding") for embedding in samples]
    dimension = len(embeddings[0])
    if any(len(embedding) != dimension for embedding in embeddings[1:]):
        raise ValueError("enrollment embeddings must have the same dimension")
    centroid = [
        math.fsum(embedding[index] / len(embeddings) for embedding in embeddings)
        for index in range(dimension)
    ]
    if not all(math.isfinite(value) for value in centroid):
        raise ValueError("enrollment centroid contains non-finite values")
    return centroid


def distance(template: Sequence[float], candidate: Sequence[float]) -> float:
    """Return root-mean-square component distance for equal-length vectors."""
    vectors = [
        _numeric_vector(template, "template"),
        _numeric_vector(candidate, "candidate"),
    ]
    if len(vectors[0]) != len(vectors[1]):
        raise ValueError("template and candidate dimensions must match")
    norm = math.hypot(*(left - right for left, right in zip(*vectors)))
    result = norm / math.sqrt(len(vectors[0]))
    if not math.isfinite(result):
        raise ValueError("distance is not representable as a finite number")
    return result
