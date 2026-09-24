"""Synthetic MediaPipe-style landmark builders, so finger-counting logic can
be unit tested without a camera or the mediapipe runtime installed.
"""
from __future__ import annotations

from typing import List

from biometric_otp.finger_counter import (
    INDEX_MCP, INDEX_PIP, INDEX_TIP,
    MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP,
    PINKY_MCP, PINKY_PIP, PINKY_TIP,
    RING_MCP, RING_PIP, RING_TIP,
    THUMB_MCP, THUMB_TIP, WRIST,
)
from biometric_otp.hand_tracking import Landmark

_NON_THUMB = {
    "index": (INDEX_MCP, INDEX_PIP, INDEX_TIP, 0.60),
    "middle": (MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP, 0.65),
    "ring": (RING_MCP, RING_PIP, RING_TIP, 0.70),
    "pinky": (PINKY_MCP, PINKY_PIP, PINKY_TIP, 0.75),
}


def build_landmarks(thumb: bool = False, index: bool = False, middle: bool = False,
                     ring: bool = False, pinky: bool = False) -> List[Landmark]:
    lm = [Landmark(0.0, 0.0) for _ in range(21)]
    lm[WRIST] = Landmark(0.5, 0.9)
    lm[THUMB_MCP] = Landmark(0.4, 0.65)
    lm[THUMB_TIP] = Landmark(0.15, 0.65) if thumb else Landmark(0.42, 0.66)

    for name, extended in (("index", index), ("middle", middle), ("ring", ring), ("pinky", pinky)):
        mcp_i, pip_i, tip_i, x = _NON_THUMB[name]
        lm[mcp_i] = Landmark(x, 0.6)
        lm[pip_i] = Landmark(x, 0.5)
        lm[tip_i] = Landmark(x, 0.2 if extended else 0.62)

    return lm
