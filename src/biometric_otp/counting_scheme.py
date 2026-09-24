"""Combine per-hand finger counts into a single digit (0-9), per mode.

Kept pluggable because different cultures count differently on one hand
(e.g. some East-Asian single-hand systems use distinct gestures for 6-10
instead of switching to a second hand). Phase 1 ships the simple
"sum fingers" scheme used by most Western counting conventions; later
schemes can be added and selected without touching the OTP session logic.
"""
from __future__ import annotations

from typing import List, Optional, Protocol

from .finger_counter import HandCount
from .modes import ModeProfile


class CountingScheme(Protocol):
    name: str

    def digit_from_hands(self, hands: List[HandCount], profile: ModeProfile) -> Optional[int]:
        ...


class SumFingersScheme:
    """digit = sum of extended fingers across all detected hands.

    Ten extended fingers (two full open hands) maps to 0, mirroring the
    common "closed the loop after 9" convention. Anything above the mode's
    max_digit (e.g. > 5 on mobile with one hand) is rejected as invalid
    rather than silently clamped, to avoid accidentally accepting the wrong
    digit.
    """

    name = "sum_fingers"

    def digit_from_hands(self, hands: List[HandCount], profile: ModeProfile) -> Optional[int]:
        if not hands or len(hands) > profile.max_hands:
            return None

        total = sum(h.extended_fingers for h in hands)
        if total == 10:
            total = 0

        if profile.min_digit <= total <= profile.max_digit:
            return total
        return None


DEFAULT_SCHEME = SumFingersScheme()
