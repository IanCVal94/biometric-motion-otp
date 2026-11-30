"""Input modes for gesture-based OTP entry.

A phone is assumed to be held in one hand, so only the other hand is free
to make gestures -> digits 0-5 per gesture, one hand only.
A computer session has both hands free -> digits 0-9 per gesture (sum of
both hands), and can also enable the secondary face-auth step since a
front camera is normally available and stationary.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Mode(str, Enum):
    MOBILE = "mobile"
    COMPUTER = "computer"


@dataclass(frozen=True)
class ModeProfile:
    mode: Mode
    max_hands: int
    min_digit: int
    max_digit: int
    otp_length: int
    supports_face_secondary: bool


MODE_PROFILES: dict[Mode, ModeProfile] = {
    Mode.MOBILE: ModeProfile(
        mode=Mode.MOBILE,
        max_hands=1,
        min_digit=0,
        max_digit=5,
        otp_length=6,
        supports_face_secondary=True,  # front camera can add face auth after digit entry
    ),
    Mode.COMPUTER: ModeProfile(
        mode=Mode.COMPUTER,
        max_hands=2,
        min_digit=0,
        max_digit=9,
        otp_length=6,
        supports_face_secondary=True,
    ),
}


def get_profile(mode: Mode | str) -> ModeProfile:
    mode = Mode(mode)
    return MODE_PROFILES[mode]


def validate_demo_otp(otp: str, profile: ModeProfile) -> None:
    """Reject codes that cannot be entered using the selected demo mode."""
    allowed = "0123456789"[profile.min_digit:profile.max_digit + 1]
    if len(otp) != profile.otp_length or any(digit not in allowed for digit in otp):
        raise ValueError(
            f"OTP must contain exactly {profile.otp_length} digits "
            f"from {profile.min_digit} to {profile.max_digit} for {profile.mode.value} mode."
        )
