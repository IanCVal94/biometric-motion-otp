import math

import pytest

from biometric_otp.hand_tracking import DetectedHand, Landmark
from biometric_otp.motion_id import distance, embed_sequence, enroll


def _hand(x, y=0.4, shape=1.0, handedness="Left"):
    landmarks = [
        Landmark(
            x + (index % 5) * 0.01 * shape,
            y + (index // 5) * 0.012 * shape,
            (index % 3) * 0.002 * shape,
        )
        for index in range(21)
    ]
    return DetectedHand(landmarks=landmarks, handedness=handedness, score=0.99)


def _sequence(times, motion, handedness="Left"):
    return [
        (time, [_hand(motion(progress), handedness=handedness)])
        for time, progress in times
    ]


def test_embedding_matches_same_motion_with_different_sample_rates():
    sparse = _sequence(
        [(0.0, 0.0), (0.6, 0.3), (1.4, 0.7), (2.0, 1.0)],
        lambda progress: 0.2 + 0.12 * progress,
    )
    dense = _sequence(
        [(0.0, 0.0), (0.2, 0.1), (0.8, 0.4), (1.5, 0.75), (2.0, 1.0)],
        lambda progress: 0.2 + 0.12 * progress,
    )

    sparse_embedding = embed_sequence(sparse)
    dense_embedding = embed_sequence(dense)

    assert len(sparse_embedding) == 1025
    assert all(math.isfinite(value) for value in sparse_embedding)
    assert distance(sparse_embedding, dense_embedding) < 1e-12


def test_embedding_distinguishes_different_motion_and_temporal_order():
    outward_and_back = _sequence(
        [(float(index), index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.12 * math.sin(math.pi * progress),
    )
    two_pulses = _sequence(
        [(float(index), index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.12 * math.sin(2 * math.pi * progress),
    )
    forward = _sequence(
        [(float(index), index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.12 * progress,
    )
    backward = _sequence(
        [(float(index), index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.12 * (1 - progress),
    )

    assert distance(embed_sequence(outward_and_back), embed_sequence(two_pulses)) > 0.005
    assert distance(embed_sequence(forward), embed_sequence(backward)) > 0.005


def test_embedding_supports_two_hands_and_encodes_missing_hand_frames():
    both_hands = [
        (float(index), [
            _hand(0.2 + index * 0.01, handedness="Left"),
            _hand(0.7 - index * 0.01, handedness="Right"),
        ])
        for index in range(5)
    ]
    intermittent_right = [
        (time, hands if index != 2 else hands[:1])
        for index, (time, hands) in enumerate(both_hands)
    ]
    single_hand = [(time, hands[:1]) for time, hands in both_hands]

    assert len(embed_sequence(single_hand)) == 1025
    assert distance(embed_sequence(both_hands), embed_sequence(intermittent_right)) > 0.005


def test_duration_is_part_of_embedding():
    fast = _sequence(
        [(float(index), index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.1 * progress,
    )
    slow = _sequence(
        [(float(index) * 2, index / 4) for index in range(5)],
        lambda progress: 0.2 + 0.1 * progress,
    )

    assert distance(embed_sequence(fast), embed_sequence(slow)) > 0


@pytest.mark.parametrize(
    "samples",
    [
        [(0.0, [_hand(0.2)]), (1.0, [_hand(0.3)])],
        [(0.0, [_hand(0.2)]), (1.0, [_hand(0.3)]), (1.0, [_hand(0.4)])],
        [(0.0, []), (1.0, []), (2.0, [])],
        [(0.0, [_hand(0.2)]), (1.0, []), (2.0, [])],
        [(0.0, [_hand(0.2)]), (1.0, [_hand(0.3)]), (float("nan"), [_hand(0.4)])],
    ],
)
def test_invalid_or_insufficient_sequences_raise_value_error(samples):
    with pytest.raises(ValueError):
        embed_sequence(samples)


def test_rejects_nonfinite_coordinates_and_wrong_landmark_count():
    invalid_coordinate = DetectedHand(
        landmarks=[Landmark(float("nan"), 0.0) for _ in range(21)],
        handedness="Left",
        score=0.9,
    )
    wrong_length = DetectedHand(
        landmarks=[Landmark(0.0, 0.0) for _ in range(20)],
        handedness="Left",
        score=0.9,
    )

    for hand in (invalid_coordinate, wrong_length):
        samples = [(float(index), [hand]) for index in range(3)]
        with pytest.raises(ValueError):
            embed_sequence(samples)


def test_rejects_invalid_sample_shape_and_duplicate_hand_labels():
    valid_hand = _hand(0.2)
    with pytest.raises(ValueError, match="timestamp, hands"):
        embed_sequence([[0.0, [valid_hand]], (1.0, [valid_hand]), (2.0, [valid_hand])])
    with pytest.raises(ValueError, match="duplicate handedness"):
        embed_sequence([
            (0.0, [valid_hand, _hand(0.7)]),
            (1.0, [valid_hand, _hand(0.7)]),
            (2.0, [valid_hand, _hand(0.7)]),
        ])


def test_enroll_averages_embeddings_and_validates_minimum_count():
    with pytest.raises(ValueError, match="at least 3"):
        enroll([[1.0, 3.0], [3.0, 5.0]])

    template = enroll([[1.0, 3.0], [3.0, 5.0], [5.0, 7.0]])
    assert template == [3.0, 5.0]
    assert distance(template, [3.0, 5.0]) == 0.0


@pytest.mark.parametrize(
    "embeddings",
    [
        [[], [1.0], [2.0]],
        [[1.0], [2.0, 3.0], [4.0]],
        [[1.0], [2.0], [float("nan")]],
    ],
)
def test_enroll_rejects_empty_mismatched_or_nonfinite_embeddings(embeddings):
    with pytest.raises(ValueError):
        enroll(embeddings)


@pytest.mark.parametrize(
    "template, candidate",
    [
        ([], []),
        ([0.0], [0.0, 1.0]),
        ([float("inf")], [0.0]),
    ],
)
def test_distance_rejects_empty_mismatched_or_nonfinite_vectors(template, candidate):
    with pytest.raises(ValueError):
        distance(template, candidate)
