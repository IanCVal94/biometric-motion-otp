import hashlib
import importlib.util
from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, Mock, mock_open

import numpy as np
import pytest

from biometric_otp import face_auth as face


@pytest.fixture
def engine(monkeypatch):
    detector = Mock()
    recognizer = Mock()
    monkeypatch.setattr(face, "_check_model", Mock())
    monkeypatch.setattr(face.cv2.FaceDetectorYN, "create", Mock(return_value=detector))
    monkeypatch.setattr(face.cv2.FaceRecognizerSF, "create", Mock(return_value=recognizer))
    return face.FaceEngine(), detector, recognizer


def test_missing_models_report_expected_path_without_loading(monkeypatch):
    monkeypatch.setattr(face, "MODEL_DIR", face.MODEL_DIR / "not-present")
    create = Mock()
    monkeypatch.setattr(face.cv2.FaceDetectorYN, "create", create)
    with pytest.raises(FileNotFoundError, match="download_face_models"):
        face.FaceEngine()
    create.assert_not_called()


def test_model_integrity_mismatch(monkeypatch):
    path = Mock()
    path.is_file.return_value = True
    path.open.return_value = BytesIO(b"not an onnx model")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        face._check_model(path, face.YUNET_SHA256)


@pytest.mark.parametrize("detections,count", [(None, 0), (np.empty((0, 15)), 0), (np.zeros((2, 15)), 2)])
def test_capture_rejects_not_exactly_one_face(engine, detections, count):
    instance, detector, recognizer = engine
    detector.detect.return_value = (1, detections)
    with pytest.raises(face.FaceCaptureError, match=f"detected {count}"):
        instance.extract(np.zeros((40, 50, 3), dtype=np.uint8))
    detector.setInputSize.assert_called_once_with((50, 40))
    recognizer.alignCrop.assert_not_called()


def test_single_face_aligns_and_extracts_embedding(engine):
    instance, detector, recognizer = engine
    frame = np.zeros((40, 50, 3), dtype=np.uint8)
    detected = np.arange(15, dtype=np.float32).reshape(1, 15)
    detector.detect.return_value = (1, detected)
    aligned = object()
    recognizer.alignCrop.return_value = aligned
    recognizer.feature.return_value = np.arange(1, 129, dtype=np.float32).reshape(1, -1)
    result = instance.extract(frame)
    np.testing.assert_array_equal(recognizer.alignCrop.call_args.args[1], detected[0])
    assert recognizer.alignCrop.call_args.args[0] is frame
    recognizer.feature.assert_called_once_with(aligned)
    assert result == [float(i) for i in range(1, 129)]
    instance.close()
    instance.close()
    with pytest.raises(RuntimeError, match="closed"):
        instance.extract(frame)


@pytest.mark.parametrize("frame", [None, np.zeros((2, 2)), np.zeros((0, 2, 3), dtype=np.uint8), np.zeros((2, 2, 3))])
def test_invalid_frames(engine, frame):
    with pytest.raises(face.FaceCaptureError, match="BGR"):
        engine[0].extract(frame)
    engine[1].detect.assert_not_called()


@pytest.mark.parametrize("feature", [np.zeros((1, 128)), np.ones((1, 127)), np.full((1, 128), np.nan)])
def test_invalid_model_output(engine, feature):
    instance, detector, recognizer = engine
    detector.detect.return_value = (1, np.zeros((1, 15)))
    recognizer.feature.return_value = feature
    with pytest.raises(ValueError):
        instance.extract(np.zeros((10, 10, 3), dtype=np.uint8))


def test_mean_and_cosine():
    template = face.mean_embedding([[1, 0], [3, 0], [2, 3]])
    assert template == [2.0, 1.0]
    assert face.compare_embeddings(template, template) == pytest.approx(1.0)
    assert face.compare_embeddings([1, 0], [0, 1]) == pytest.approx(0.0)
    assert face.compare_embeddings([1, 0], [-1, 0]) == pytest.approx(-1.0)
    assert face.compare_embeddings([1e308, 1e308], [1e-300, 1e-300]) == pytest.approx(1.0)


@pytest.mark.parametrize("value", [[], [0, 0], [float("nan")], [float("inf")], [[1]], ["1"], [True], [1j]])
def test_invalid_vectors(value):
    with pytest.raises(ValueError):
        face.compare_embeddings(value, [1])
    with pytest.raises(ValueError):
        face.mean_embedding([[1], [1], value])


def test_mean_and_comparison_reject_mismatch_and_cancelled_mean():
    with pytest.raises(ValueError, match="three"):
        face.mean_embedding([[1], [1]])
    with pytest.raises(ValueError, match="dimensions"):
        face.mean_embedding([[1], [1], [1, 2]])
    with pytest.raises(ValueError, match="dimensions"):
        face.compare_embeddings([1], [1, 2])
    with pytest.raises(ValueError, match="non-zero"):
        face.mean_embedding([[1], [1], [-2]])


@pytest.mark.parametrize("valid", [True, False])
def test_downloader_verifies_before_writing(monkeypatch, valid):
    script = Path(__file__).resolve().parents[1] / "examples" / "download_face_models.py"
    spec = importlib.util.spec_from_file_location("download_face_models", script)
    downloader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(downloader)
    payload = b"public model bytes"
    digest = hashlib.sha256(payload if valid else b"different").hexdigest()
    monkeypatch.setattr(downloader, "MODELS", (("model", "model.onnx", digest, len(payload)),))
    model_path = Mock()
    model_path.exists.return_value = False
    model_path.open = mock_open()
    directory = MagicMock()
    directory.__truediv__ = Mock(return_value=model_path)
    monkeypatch.setattr(downloader, "MODEL_DIR", directory)
    monkeypatch.setattr(downloader, "urlopen", Mock(return_value=BytesIO(payload)))
    if valid:
        downloader.main()
        model_path.open().write.assert_called_once_with(payload)
    else:
        with pytest.raises(ValueError, match="verification"):
            downloader.main()
        model_path.open.assert_not_called()
