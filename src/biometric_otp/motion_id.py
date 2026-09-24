"""Phase 2 (not yet implemented): dynamic hand-motion biometric matching.

This is an interface placeholder only. The plan (see docs/ROADMAP.md and
docs/research_references.md) is to replace/augment static per-frame finger
counting with a short gesture *sequence* classifier/embedder in the style of
PB-Net-v2 (https://github.com/SWJTU-GDS/PB-Net-v2) and SCUT-DHGA
(https://github.com/SCUT-BIP-Lab/SCUT-DHGA), so the system authenticates
*how* a person moves their hand while forming each digit, not just the
digit itself.
"""
from __future__ import annotations

from typing import List, Protocol

from .hand_tracking import DetectedHand


class MotionIdentifier(Protocol):
    """A model that turns a short sequence of per-frame hand landmarks into
    a person-identifying embedding, for comparison against an enrolled
    template.
    """

    def embed_sequence(self, frames: List[List[DetectedHand]]) -> "list[float]":
        ...
