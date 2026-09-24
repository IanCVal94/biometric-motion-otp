from biometric_otp.modes import get_profile
from biometric_otp.otp_session import EntryState, OTPEntrySession, OTPVerifier
from biometric_otp.security import hash_otp


def _enter_digit(session: OTPEntrySession, digit: int, frames: int, reset_frames: int = 5):
    state = None
    for _ in range(frames):
        state = session.submit_reading(digit)
    # release the gesture long enough to satisfy the reset debounce
    for _ in range(reset_frames):
        state = session.submit_reading(None)
    return state


def test_full_six_digit_entry_computer_mode():
    profile = get_profile("computer")
    session = OTPEntrySession(profile=profile, stable_frames_required=5, reset_frames_required=3)

    for digit in [2, 0, 2, 5, 1, 2]:
        _enter_digit(session, digit, frames=5)

    assert session.is_complete
    assert session.code == "202512"
    assert session.state == EntryState.COMPLETE


def test_holding_same_gesture_only_counts_once():
    profile = get_profile("computer")
    session = OTPEntrySession(profile=profile, stable_frames_required=5, reset_frames_required=3)

    for _ in range(30):  # hold "3" far longer than the debounce window
        session.submit_reading(3)

    assert session.entered_digits == [3]
    assert session.state == EntryState.AWAITING_RESET


def test_reset_clears_progress():
    profile = get_profile("mobile")
    session = OTPEntrySession(profile=profile, stable_frames_required=3, reset_frames_required=2)
    _enter_digit(session, 4, frames=3, reset_frames=2)
    assert session.entered_digits == [4]

    session.reset()
    assert session.entered_digits == []
    assert session.state == EntryState.AWAITING_DIGIT


def test_verifier_locks_out_after_max_failed_attempts():
    hashed = hash_otp("202512")
    verifier = OTPVerifier(hashed_otp=hashed, max_attempts=2)

    assert verifier.check("000000") is False
    assert verifier.locked_out is False
    assert verifier.check("111111") is False
    assert verifier.locked_out is True
    # locked out now, even the correct code is rejected
    assert verifier.check("202512") is False


def test_verifier_success_on_correct_code():
    hashed = hash_otp("111111")
    verifier = OTPVerifier(hashed_otp=hashed)
    assert verifier.check("111111") is True
