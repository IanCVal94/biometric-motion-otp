from biometric_otp.counting_scheme import SumFingersScheme
from biometric_otp.finger_counter import HandCount
from biometric_otp.modes import get_profile


def _hand(count: int) -> HandCount:
    return HandCount(handedness="Right", extended_fingers=count, finger_states=[])


def test_mobile_single_hand_zero_to_five():
    profile = get_profile("mobile")
    scheme = SumFingersScheme()
    for n in range(0, 6):
        assert scheme.digit_from_hands([_hand(n)], profile) == n


def test_mobile_rejects_two_hands():
    profile = get_profile("mobile")
    scheme = SumFingersScheme()
    assert scheme.digit_from_hands([_hand(2), _hand(3)], profile) is None


def test_computer_two_hands_sum_zero_to_nine():
    profile = get_profile("computer")
    scheme = SumFingersScheme()
    assert scheme.digit_from_hands([_hand(4), _hand(5)], profile) == 9
    assert scheme.digit_from_hands([_hand(0), _hand(0)], profile) == 0


def test_computer_ten_fingers_wraps_to_zero():
    profile = get_profile("computer")
    scheme = SumFingersScheme()
    assert scheme.digit_from_hands([_hand(5), _hand(5)], profile) == 0


def test_no_hands_returns_none():
    profile = get_profile("computer")
    scheme = SumFingersScheme()
    assert scheme.digit_from_hands([], profile) is None
