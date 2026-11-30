import time
from unittest.mock import Mock

import numpy as np
from landmark_builders import build_landmarks

from biometric_otp.face_auth import FaceCaptureError
from biometric_otp.face_store import FaceStore
from biometric_otp.gui import OtpDemoApp
from biometric_otp.hand_tracking import DetectedHand
from biometric_otp.modes import get_profile
from biometric_otp.otp_session import OTPEntrySession, OTPVerifier
from biometric_otp.results_store import ResultsStore
from biometric_otp.security import hash_otp


def _app(path, action, otp="123450", embedding=None):
    app = OtpDemoApp.__new__(OtpDemoApp)
    app.store = ResultsStore(path)
    app.face_store = FaceStore(path)
    app.face_engine = Mock()
    app.face_engine.model_id = "test-model"
    app.face_engine.extract.return_value = embedding or [1.0, 0.0]
    app.face_action = action
    app.face_template = None
    app.face_passphrase = "research passphrase"
    app.face_pending = False
    app.face_frame = None
    app.face_samples = []
    app.face_capture_btn = Mock()
    app.face_camera_var = Mock()
    app.face_consent_var = Mock()
    app.face_motion_match = None
    app.motion_action = "otp"
    app.motion_waiting = False
    app.motion_consent_var = Mock()
    app.passphrase_var = Mock()
    app.demo_otp_var = Mock()
    app.next_sample_btn = Mock()
    app.start_btn = Mock()
    app.reset_btn = Mock()
    app.stop_btn = Mock()
    app.tracker = None
    app.cap = None
    app.running = True
    app.current_name = "P01"
    app.profile = get_profile("mobile")
    app.session = Mock(code=otp, entered_digits=[1, 2, 3, 4, 5, 0])
    app.verifier = OTPVerifier(hash_otp("123450"))
    app.start_time = time.time()
    app.root = Mock()
    app.status_var = Mock()
    app.results_var = Mock()
    return app


def _capture(app, number):
    app.face_frame_number = number
    app.face_frame_time = time.monotonic()
    app.face_frame = np.zeros((10, 10, 3), dtype=np.uint8)
    app.capture_face()


def test_otp_then_face_enrollment_and_verification(tmp_path):
    database = tmp_path / "results.db"
    app = _app(database, "enroll")
    engine = app.face_engine
    app._finish_attempt()
    assert app.face_pending and app.running
    engine.extract.assert_not_called()
    for i in range(3):
        _capture(app, i)
    assert not app.running
    template = app.face_store.load("P01", "mobile", "research passphrase")
    assert template.model_id == "test-model"
    app.store.close()
    app.face_store.close()

    verification = _app(database, "verify")
    verification.face_template = template
    verification._finish_attempt()
    assert verification.face_pending
    _capture(verification, 1)
    assert not verification.running
    assert "face MATCH" in verification.results_var.set.call_args.args[0]
    assert [row[3] for row in verification.face_store.recent_events()] == ["verify", "enroll"]
    verification.store.close()
    verification.face_store.close()


def test_wrong_otp_never_processes_face(tmp_path):
    app = _app(tmp_path / "results.db", "verify", otp="000000")
    app._finish_attempt()
    assert not app.face_pending
    app.face_engine.extract.assert_not_called()
    assert app.face_store.recent_events() == []
    app.store.close()
    app.face_store.close()


def test_face_mismatch_and_detection_failure_do_not_match(tmp_path, monkeypatch):
    database = tmp_path / "results.db"
    app = _app(database, "enroll")
    app._finish_attempt()
    for i in range(3):
        _capture(app, i)
    template = app.face_store.load("P01", "mobile", "research passphrase")
    app.store.close()
    app.face_store.close()
    app = _app(database, "verify", embedding=[0.0, 1.0])
    app.face_template = template
    app._finish_attempt()
    engine = app.face_engine
    engine.extract.side_effect = FaceCaptureError("Exactly one face required.")
    warning = Mock()
    monkeypatch.setattr("biometric_otp.gui.messagebox.showwarning", warning)
    _capture(app, 1)
    assert app.running and app.face_pending
    assert app.face_store.recent_events()[0][3] == "enroll"
    warning.assert_called_once()
    engine.extract.side_effect = None
    _capture(app, 2)
    assert "face MISMATCH" in app.results_var.set.call_args.args[0]
    assert app.face_store.recent_events()[0][-1] == 0
    app.store.close()
    app.face_store.close()


def test_face_start_requires_consent_and_front_camera(monkeypatch):
    app = OtpDemoApp.__new__(OtpDemoApp)
    app.name_var = Mock(get=Mock(return_value="P01"))
    app.mode_var = Mock(get=Mock(return_value="mobile"))
    app.otp_var = Mock(get=Mock(return_value="123450"))
    app.motion_action_var = Mock(get=Mock(return_value="otp"))
    app.face_action_var = Mock(get=Mock(return_value="enroll"))
    app.face_consent_var = Mock(get=Mock(return_value=False))
    warning = Mock()
    camera = Mock()
    monkeypatch.setattr("biometric_otp.gui.messagebox.showwarning", warning)
    monkeypatch.setattr("biometric_otp.gui.cv2.VideoCapture", camera)
    app.start_test()
    warning.assert_called_once()
    camera.assert_not_called()


def test_enroll_and_verify_via_camera_tick_pipeline(tmp_path, monkeypatch):
    database = tmp_path / "results.db"
    def unexpected_dialog(title, text):
        raise AssertionError(f"{title}: {text}")

    monkeypatch.setattr("biometric_otp.gui.messagebox.showerror", unexpected_dialog)
    monkeypatch.setattr("biometric_otp.gui.messagebox.showwarning", unexpected_dialog)
    gestures = [
        dict(index=True), dict(index=True, middle=True),
        dict(index=True, middle=True, ring=True),
        dict(index=True, middle=True, ring=True, pinky=True),
        dict(thumb=True, index=True, middle=True, ring=True, pinky=True), {},
    ]

    def submit_gesture(app):
        readings = []
        for i, gesture in enumerate(gestures):
            hand = DetectedHand(build_landmarks(**gesture), "Left", 0.99)
            readings.extend([[hand], [hand]])
            if i < len(gestures) - 1:
                readings.append([])
        app.tracker = Mock()
        app.tracker.process.side_effect = readings
        app.cap = Mock()
        app.cap.read.return_value = (True, np.zeros((20, 20, 3), dtype=np.uint8))
        app.session = OTPEntrySession(get_profile("mobile"), stable_frames_required=2, reset_frames_required=1)
        app._render_frame = Mock()
        for _ in readings:
            app._tick()
        assert app.face_pending

    app = _app(database, "enroll")
    submit_gesture(app)
    for _ in range(3):
        app._tick()
        app.capture_face()
    template = app.face_store.load("P01", "mobile", "research passphrase")
    app.store.close()
    app.face_store.close()

    app = _app(database, "verify")
    app.face_template = template
    submit_gesture(app)
    app._tick()
    app.capture_face()
    assert "face MATCH" in app.results_var.set.call_args.args[0]
    app.store.close()
    app.face_store.close()
