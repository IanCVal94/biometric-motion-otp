import time
from itertools import count
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
from landmark_builders import build_landmarks

from biometric_otp.gui import OtpDemoApp
from biometric_otp.hand_tracking import DetectedHand, Landmark
from biometric_otp.modes import get_profile
from biometric_otp.motion_store import MotionStore
from biometric_otp.otp_session import OTPEntrySession, OTPVerifier
from biometric_otp.security import hash_otp


def _app(store, action, otp, template=None):
    app = OtpDemoApp.__new__(OtpDemoApp)
    app.motion_store = store
    app.motion_action = action
    app.motion_template = template
    app.motion_passphrase = "research passphrase"
    app.motion_samples = []
    app.motion_frames = []
    app.motion_waiting = False
    app.face_action = "off"
    app.face_engine = None
    app.face_action_var = Mock(get=Mock(return_value="off"))
    app.face_pending = False
    app.face_consent_var = Mock()
    app.face_camera_var = Mock()
    app.face_capture_btn = Mock()
    app.running = True
    app.current_name = "P01"
    app.profile = get_profile("mobile")
    app.verifier = OTPVerifier(hashed_otp=hash_otp("123450") if template is None else template.otp)
    app.session = Mock(code=otp)
    app.start_time = time.time()
    app.root = Mock()
    app.status_var = Mock()
    app.results_var = Mock()
    app.demo_otp_var = Mock()
    app.passphrase_var = Mock()
    app.motion_consent_var = Mock()
    app.next_sample_btn = Mock()
    app.start_btn = Mock()
    app.reset_btn = Mock()
    app.stop_btn = Mock()
    app.tracker = None
    app.cap = None
    return app


def _sequence():
    frames = []
    for i in range(10):
        points = [
            Landmark(0.3 + i * 0.002 + (j % 5) * 0.01,
                     0.3 + (j // 5) * 0.01, j * 0.001)
            for j in range(21)
        ]
        frames.append((i * 0.1, [DetectedHand(points, "Left", 0.9)]))
    return frames


def test_gui_enrollment_then_verification_with_real_motion_model(tmp_path):
    store = MotionStore(tmp_path / "results.db")
    app = _app(store, "enroll", "123450")
    for sample in range(3):
        app.motion_frames = _sequence()
        app._finish_motion_attempt()
        if sample < 2:
            assert app.motion_waiting
            assert not store.exists("P01", "mobile")
            app.next_motion_sample()
    assert not app.running
    template = store.load("P01", "mobile", "research passphrase")

    verification = _app(store, "verify", "123450", template)
    verification.motion_frames = _sequence()
    verification._finish_motion_attempt()
    assert not verification.running
    verification.motion_consent_var.set.assert_called_once_with(False)
    verification.results_var.set.assert_called_once()
    assert "motion MATCH" in verification.results_var.set.call_args.args[0]
    events = store._conn.execute(
        "SELECT event, otp_match, motion_match FROM motion_events ORDER BY id"
    ).fetchall()
    assert events == [("enroll", 1, None)] * 3 + [("verify", 1, 1)]
    store.close()


def test_wrong_otp_never_scores_motion(tmp_path, monkeypatch):
    store = MotionStore(tmp_path / "results.db")
    app = _app(store, "verify", "000000")
    monkeypatch.setattr("biometric_otp.gui.embed_sequence", Mock(side_effect=AssertionError))
    app.motion_frames = _sequence()

    app._finish_motion_attempt()

    row = store._conn.execute(
        "SELECT otp_match, motion_distance, motion_match FROM motion_events"
    ).fetchone()
    assert row == (0, None, None)
    assert not app.motion_frames
    store.close()


def test_correct_otp_with_different_motion_is_rejected(tmp_path):
    from biometric_otp.motion_id import embed_sequence
    from biometric_otp.motion_store import StoredMotionTemplate

    store = MotionStore(tmp_path / "results.db")
    template = StoredMotionTemplate(embed_sequence(_sequence()), hash_otp("123450"), 0.02, 3)
    app = _app(store, "verify", "123450", template)
    app.face_action = "verify"
    app.motion_frames = [(timestamp * 4, hands) for timestamp, hands in _sequence()]

    app._finish_motion_attempt()

    assert not app.running
    assert not app.face_pending
    assert "motion MISMATCH" in app.results_var.set.call_args.args[0]
    row = store._conn.execute(
        "SELECT otp_match, motion_distance, threshold, motion_match FROM motion_events"
    ).fetchone()
    assert row[0] == 1
    assert row[1] > row[2]
    assert row[3] == 0
    store.close()


def test_motion_match_proceeds_to_face_only_after_scoring(tmp_path):
    from biometric_otp.motion_id import embed_sequence
    from biometric_otp.motion_store import StoredMotionTemplate

    store = MotionStore(tmp_path / "results.db")
    template = StoredMotionTemplate(embed_sequence(_sequence()), hash_otp("123450"), 0.02, 3)
    app = _app(store, "verify", "123450", template)
    app.face_action = "verify"
    app.motion_frames = _sequence()
    app._finish_motion_attempt()
    assert app.face_pending
    assert app.face_motion_match is True
    assert app.running
    app.stop_camera()
    store.close()


def test_motion_start_requires_consent_before_camera(monkeypatch):
    app = OtpDemoApp.__new__(OtpDemoApp)
    app.name_var = Mock(get=Mock(return_value="P01"))
    app.mode_var = Mock(get=Mock(return_value="mobile"))
    app.otp_var = Mock(get=Mock(return_value="123450"))
    app.motion_action_var = Mock(get=Mock(return_value="enroll"))
    app.face_action_var = Mock(get=Mock(return_value="off"))
    app.motion_consent_var = Mock(get=Mock(return_value=False))
    warning = Mock()
    camera = Mock()
    monkeypatch.setattr("biometric_otp.gui.messagebox.showwarning", warning)
    monkeypatch.setattr("biometric_otp.gui.cv2.VideoCapture", camera)

    app.start_test()

    warning.assert_called_once()
    camera.assert_not_called()


def test_verify_start_loads_persisted_template_and_requires_matching_otp(tmp_path, monkeypatch):
    from biometric_otp.motion_id import embed_sequence
    from biometric_otp.motion_store import StoredMotionTemplate

    store = MotionStore(tmp_path / "results.db")
    template = StoredMotionTemplate(embed_sequence(_sequence()), hash_otp("123450"), 0.1, 3)
    store.save("P01", "mobile", "research passphrase", template)
    app = _app(store, "verify", "123450")
    app.name_var = Mock(get=Mock(return_value="P01"))
    app.mode_var = Mock(get=Mock(return_value="mobile"))
    app.otp_var = Mock(get=Mock(return_value="000000"))
    app.motion_action_var = Mock(get=Mock(return_value="verify"))
    app.motion_consent_var = Mock(get=Mock(return_value=True))
    app.passphrase_var = Mock(get=Mock(return_value="research passphrase"))
    app.camera_var = Mock(get=Mock(return_value=0))
    app.store = Mock()
    app.store.lookup_participant.return_value = None
    app.participant_label = Mock()
    app._tick = Mock()
    camera = Mock()
    camera.isOpened.return_value = True
    capture = Mock(return_value=camera)
    error = Mock()
    monkeypatch.setattr("biometric_otp.gui.cv2.VideoCapture", capture)
    monkeypatch.setattr("biometric_otp.gui.HandTracker", Mock())
    monkeypatch.setattr("biometric_otp.gui.messagebox.showerror", error)

    app.start_test()
    error.assert_called_once()
    capture.assert_not_called()
    app.otp_var.get.return_value = "123450"
    app.start_test()
    capture.assert_called_once_with(0)
    assert app.motion_template == template
    assert app.motion_action == "verify"
    app.motion_frames = _sequence()
    app.session.entered_digits[:] = [1, 2, 3, 4, 5, 0]
    app._finish_motion_attempt()
    assert "motion MATCH" in app.results_var.set.call_args.args[0]
    store.close()


def test_camera_tick_captures_finger_sequence_for_enrollment_and_verification(tmp_path, monkeypatch):
    counter = count()
    monkeypatch.setattr(
        "biometric_otp.gui.time",
        SimpleNamespace(time=time.time, monotonic=lambda: next(counter) * 0.1),
    )
    store = MotionStore(tmp_path / "results.db")
    gestures = [
        dict(index=True),
        dict(index=True, middle=True),
        dict(index=True, middle=True, ring=True),
        dict(index=True, middle=True, ring=True, pinky=True),
        dict(thumb=True, index=True, middle=True, ring=True, pinky=True),
        {},
    ]

    def prepare(app):
        readings = []
        for i, gesture in enumerate(gestures):
            hand = DetectedHand(build_landmarks(**gesture), "Left", 0.99)
            readings.extend([[hand], [hand]])
            if i < len(gestures) - 1:
                readings.append([])
        app.tracker = Mock()
        app.tracker.process.side_effect = readings
        app.cap = Mock()
        app.cap.read.return_value = (True, np.zeros((2, 2, 3), dtype=np.uint8))
        app.session = OTPEntrySession(get_profile("mobile"), stable_frames_required=2, reset_frames_required=1)
        app._render_frame = Mock()
        return len(readings)

    app = _app(store, "enroll", "123450")
    for sample in range(3):
        for _ in range(prepare(app)):
            app._tick()
        if sample < 2:
            assert app.motion_waiting
            app.next_motion_sample()
    template = store.load("P01", "mobile", "research passphrase")
    verification = _app(store, "verify", "123450", template)
    for _ in range(prepare(verification)):
        verification._tick()
    assert "motion MATCH" in verification.results_var.set.call_args.args[0]
    store.close()
