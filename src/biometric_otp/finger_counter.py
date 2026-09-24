"""Finger-counting math on MediaPipe-style hand landmarks.

This module is pure geometry (no camera / mediapipe import needed) so it can
be unit tested with hand-built landmark coordinates.

MediaPipe Hands landmark indices used:
    0  WRIST
    1-4   THUMB  (CMC, MCP, IP, TIP)
    5-8   INDEX  (MCP, PIP, DIP, TIP)
    9-12  MIDDLE (MCP, PIP, DIP, TIP)
    13-16 RING   (MCP, PIP, DIP, TIP)
    17-20 PINKY  (MCP, PIP, DIP, TIP)
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Sequence

from .hand_tracking import Landmark

WRIST = 0
THUMB_CMC, THUMB_MCP, THUMB_IP, THUMB_TIP = 1, 2, 3, 4
INDEX_MCP, INDEX_PIP, INDEX_DIP, INDEX_TIP = 5, 6, 7, 8
MIDDLE_MCP, MIDDLE_PIP, MIDDLE_DIP, MIDDLE_TIP = 9, 10, 11, 12
RING_MCP, RING_PIP, RING_DIP, RING_TIP = 13, 14, 15, 16
PINKY_MCP, PINKY_PIP, PINKY_DIP, PINKY_TIP = 17, 18, 19, 20

_NON_THUMB_FINGERS = (
    (INDEX_MCP, INDEX_PIP, INDEX_TIP),
    (MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP),
    (RING_MCP, RING_PIP, RING_TIP),
    (PINKY_MCP, PINKY_PIP, PINKY_TIP),
)


def _dist(a: Landmark, b: Landmark) -> float:
    return math.hypot(a.x - b.x, a.y - b.y)


@dataclass(frozen=True)
class HandCount:
    handedness: str
    extended_fingers: int  # 0-5
    finger_states: List[bool]  # [thumb, index, middle, ring, pinky]


def _finger_extended(landmarks: Sequence[Landmark], mcp: int, pip: int, tip: int,
                      margin_ratio: float = 0.02, hand_scale: float = 1.0) -> bool:
    """A non-thumb finger is "up" when its tip is above both the PIP and MCP
    joints (smaller y = higher on screen), with a small noise margin scaled
    to the hand's own size so it works at any distance from the camera.
    """
    margin = margin_ratio * hand_scale
    return landmarks[tip].y < landmarks[pip].y - margin and landmarks[tip].y < landmarks[mcp].y - margin


def _thumb_extended(landmarks: Sequence[Landmark], hand_scale: float,
                     extension_ratio: float = 1.15) -> bool:
    """Orientation-agnostic thumb check: the thumb tip sticks out away from
    the palm, so its distance to the pinky-MCP grows noticeably once
    extended, relative to the thumb's own base (MCP) distance to the same
    reference point. This avoids depending on left/right handedness or
    whether the camera image was mirrored.
    """
    tip_to_ref = _dist(landmarks[THUMB_TIP], landmarks[PINKY_MCP])
    base_to_ref = _dist(landmarks[THUMB_MCP], landmarks[PINKY_MCP])
    if base_to_ref == 0:
        return False
    return tip_to_ref > base_to_ref * extension_ratio


def count_fingers(landmarks: Sequence[Landmark], handedness: str = "Right") -> HandCount:
    if len(landmarks) < 21:
        raise ValueError("Expected 21 hand landmarks (MediaPipe Hands format).")

    hand_scale = _dist(landmarks[WRIST], landmarks[MIDDLE_MCP]) or 1.0

    thumb_up = _thumb_extended(landmarks, hand_scale)
    states = [thumb_up]
    for mcp, pip, tip in _NON_THUMB_FINGERS:
        states.append(_finger_extended(landmarks, mcp, pip, tip, hand_scale=hand_scale))

    return HandCount(
        handedness=handedness,
        extended_fingers=sum(states),
        finger_states=states,
    )
