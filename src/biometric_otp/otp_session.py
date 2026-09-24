"""Debounced state machine that turns a stream of per-frame digit readings
into a confirmed N-digit OTP code.

Why debounce + a reset gesture is required: a user holding up "3" for two
seconds should count as ONE digit, not dozens. We require the same digit to
be read for `stable_frames_required` consecutive frames to confirm it, and
then require the hand to be lowered / no valid digit for
`reset_frames_required` frames before the next digit can be captured.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

from .modes import ModeProfile
from .security import HashedOtp, verify_otp


class EntryState(str, Enum):
    AWAITING_DIGIT = "awaiting_digit"
    HOLDING = "holding"
    AWAITING_RESET = "awaiting_reset"
    COMPLETE = "complete"


@dataclass
class OTPEntrySession:
    profile: ModeProfile
    stable_frames_required: int = 15
    reset_frames_required: int = 5

    entered_digits: List[int] = field(default_factory=list)
    _state: EntryState = field(default=EntryState.AWAITING_DIGIT, init=False, repr=False)
    _candidate_digit: Optional[int] = field(default=None, init=False, repr=False)
    _candidate_streak: int = field(default=0, init=False, repr=False)
    _reset_streak: int = field(default=0, init=False, repr=False)

    @property
    def state(self) -> EntryState:
        return self._state

    @property
    def is_complete(self) -> bool:
        return len(self.entered_digits) >= self.profile.otp_length

    @property
    def code(self) -> str:
        return "".join(str(d) for d in self.entered_digits)

    @property
    def progress(self) -> str:
        return f"{len(self.entered_digits)}/{self.profile.otp_length}"

    def reset(self) -> None:
        self.entered_digits.clear()
        self._state = EntryState.AWAITING_DIGIT
        self._candidate_digit = None
        self._candidate_streak = 0
        self._reset_streak = 0

    def submit_reading(self, digit: Optional[int]) -> EntryState:
        """Feed one frame's detected digit (None = no hand / invalid reading)."""
        if self.is_complete:
            self._state = EntryState.COMPLETE
            return self._state

        if self._state == EntryState.AWAITING_RESET:
            self._reset_streak = self._reset_streak + 1 if digit is None else 0
            if self._reset_streak >= self.reset_frames_required:
                self._state = EntryState.AWAITING_DIGIT
                self._reset_streak = 0
            return self._state

        if digit is None:
            self._candidate_digit = None
            self._candidate_streak = 0
            self._state = EntryState.AWAITING_DIGIT
            return self._state

        if digit == self._candidate_digit:
            self._candidate_streak += 1
        else:
            self._candidate_digit = digit
            self._candidate_streak = 1
        self._state = EntryState.HOLDING

        if self._candidate_streak >= self.stable_frames_required:
            self.entered_digits.append(self._candidate_digit)  # type: ignore[arg-type]
            self._candidate_digit = None
            self._candidate_streak = 0
            self._state = EntryState.COMPLETE if self.is_complete else EntryState.AWAITING_RESET

        return self._state


@dataclass
class OTPVerifier:
    """Wraps a hashed OTP with attempt lockout, so entry sessions never
    need to touch the raw expected code.
    """

    hashed_otp: HashedOtp
    max_attempts: int = 5
    _attempts: int = field(default=0, init=False, repr=False)
    _locked: bool = field(default=False, init=False, repr=False)

    @property
    def locked_out(self) -> bool:
        return self._locked

    @property
    def attempts_remaining(self) -> int:
        return max(0, self.max_attempts - self._attempts)

    @property
    def attempts_made(self) -> int:
        return self._attempts

    def check(self, candidate_code: str) -> bool:
        if self._locked:
            return False
        self._attempts += 1
        ok = verify_otp(candidate_code, self.hashed_otp)
        if not ok and self._attempts >= self.max_attempts:
            self._locked = True
        return ok
