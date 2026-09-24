"""Thin wrapper around MediaPipe Hands for landmark extraction.

Kept separate from finger-counting logic so the counting math can be unit
tested with synthetic landmarks, without needing a camera or the mediapipe
runtime installed.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple


@dataclass(frozen=True)
class Landmark:
    x: float
    y: float
    z: float = 0.0


@dataclass(frozen=True)
class DetectedHand:
    landmarks: List[Landmark]
    handedness: str  # "Left" or "Right", as reported by MediaPipe
    score: float


class HandTracker:
    """Wraps mediapipe.solutions.hands.Hands.

    Import of mediapipe is deferred to __init__ so the rest of the package
    (and its unit tests) can be used without the dependency installed.
    """

    def __init__(self, max_num_hands: int = 2, min_detection_confidence: float = 0.6,
                 min_tracking_confidence: float = 0.5) -> None:
        try:
            import mediapipe as mp
        except ImportError as exc:  # pragma: no cover - exercised only without the dep
            raise RuntimeError(
                "mediapipe is required for live hand tracking. Install it with "
                "`pip install -r requirements.txt`."
            ) from exc

        self._mp_hands = mp.solutions.hands
        self._hands = self._mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=max_num_hands,
            min_detection_confidence=min_detection_confidence,
            min_tracking_confidence=min_tracking_confidence,
        )
        self.mp_drawing = mp.solutions.drawing_utils
        self.mp_hands_module = self._mp_hands

    def process(self, frame_rgb) -> List[DetectedHand]:
        """Run detection on an RGB frame (numpy array) and return hands found."""
        results = self._hands.process(frame_rgb)
        hands: List[DetectedHand] = []
        if not results.multi_hand_landmarks:
            return hands

        handedness_list = results.multi_handedness or []
        for idx, hand_landmarks in enumerate(results.multi_hand_landmarks):
            label = "Right"
            score = 0.0
            if idx < len(handedness_list):
                classification = handedness_list[idx].classification[0]
                label = classification.label
                score = classification.score
            landmarks = [Landmark(lm.x, lm.y, lm.z) for lm in hand_landmarks.landmark]
            hands.append(DetectedHand(landmarks=landmarks, handedness=label, score=score))
        return hands

    def draw(self, frame_bgr, raw_mediapipe_results) -> None:  # pragma: no cover - visual only
        if raw_mediapipe_results.multi_hand_landmarks:
            for hand_landmarks in raw_mediapipe_results.multi_hand_landmarks:
                self.mp_drawing.draw_landmarks(
                    frame_bgr, hand_landmarks, self.mp_hands_module.HAND_CONNECTIONS
                )

    def close(self) -> None:
        self._hands.close()

    def __enter__(self) -> "HandTracker":
        return self

    def __exit__(self, *exc_info) -> None:
        self.close()
