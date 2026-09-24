"""Phase 3 (not yet implemented): face authentication as a secondary factor.

Only meaningful once a stationary front camera is available (mobile
front-camera or a computer webcam), so this always runs *after* the digit
gesture step, never instead of it. Planned approach: MediaPipe Face Mesh
for landmarks/liveness cues, plus a face-embedding model for matching
against an enrolled template. See docs/ROADMAP.md for phasing.
"""
from __future__ import annotations

from typing import Protocol


class FaceAuthenticator(Protocol):
    def verify_face(self, frame_rgb) -> bool:
        ...
