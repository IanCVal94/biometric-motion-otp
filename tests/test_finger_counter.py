from landmark_builders import build_landmarks

from biometric_otp.finger_counter import count_fingers


def test_fist_is_zero():
    lm = build_landmarks()
    result = count_fingers(lm)
    assert result.extended_fingers == 0
    assert result.finger_states == [False, False, False, False, False]


def test_open_hand_is_five():
    lm = build_landmarks(thumb=True, index=True, middle=True, ring=True, pinky=True)
    result = count_fingers(lm)
    assert result.extended_fingers == 5


def test_three_fingers_index_middle_ring():
    lm = build_landmarks(index=True, middle=True, ring=True)
    result = count_fingers(lm)
    assert result.extended_fingers == 3
    assert result.finger_states == [False, True, True, True, False]


def test_thumb_only():
    lm = build_landmarks(thumb=True)
    result = count_fingers(lm)
    assert result.extended_fingers == 1
    assert result.finger_states[0] is True
