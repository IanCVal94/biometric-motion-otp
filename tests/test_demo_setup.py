from unittest.mock import Mock

from biometric_otp import cli, gui


def test_cli_rejects_invalid_mobile_otp_before_opening_camera(capsys):
    args = cli.parse_args(["--mode", "mobile", "--otp", "123456"])
    assert cli.run(args) == 1
    assert "digits from 0 to 5" in capsys.readouterr().err


def test_gui_keeps_generated_code_visible_while_status_changes(monkeypatch):
    app = gui.OtpDemoApp.__new__(gui.OtpDemoApp)
    app.name_var = Mock(get=Mock(return_value="Test participant"))
    app.mode_var = Mock(get=Mock(return_value="mobile"))
    app.otp_var = Mock(get=Mock(return_value=""))
    app.camera_var = Mock(get=Mock(return_value=0))
    app.motion_action_var = Mock(get=Mock(return_value="otp"))
    app.face_action_var = Mock(get=Mock(return_value="off"))
    app.face_consent_var = Mock()
    app.face_camera_var = Mock()
    app.face_capture_btn = Mock()
    app.face_engine = None
    app.passphrase_var = Mock(get=Mock(return_value=""))
    app.motion_consent_var = Mock()
    app.store = Mock()
    app.store.lookup_participant.return_value = None
    app.participant_label = Mock()
    app.demo_otp_var = Mock()
    app.status_var = Mock()
    app.start_btn = Mock()
    app.reset_btn = Mock()
    app.stop_btn = Mock()
    app.next_sample_btn = Mock()
    app._tick = Mock()
    camera = Mock()
    camera.isOpened.return_value = True
    monkeypatch.setattr(gui.cv2, "VideoCapture", lambda index: camera)
    monkeypatch.setattr(gui, "HandTracker", Mock())
    monkeypatch.setattr(gui, "generate_numeric_otp", lambda length, max_digit: "012345")

    app.start_test()

    app.demo_otp_var.set.assert_called_once_with("Demo OTP: 012345")
    app.status_var.set.assert_called_with("Camera 0 opened. Show your first digit.")
    app._tick.assert_called_once()
    app.stop_camera()
    app.demo_otp_var.set.assert_called_with("")


def test_gui_rejects_invalid_code_without_opening_camera(monkeypatch):
    app = gui.OtpDemoApp.__new__(gui.OtpDemoApp)
    app.name_var = Mock(get=Mock(return_value="Test participant"))
    app.mode_var = Mock(get=Mock(return_value="mobile"))
    app.otp_var = Mock(get=Mock(return_value="999999"))
    app.motion_action_var = Mock(get=Mock(return_value="otp"))
    app.face_action_var = Mock(get=Mock(return_value="off"))
    warning = Mock()
    camera = Mock()
    monkeypatch.setattr(gui.messagebox, "showwarning", warning)
    monkeypatch.setattr(gui.cv2, "VideoCapture", camera)

    app.start_test()

    warning.assert_called_once()
    camera.assert_not_called()
