"""Explicitly download pinned official OpenCV Zoo face models; never runs on import.

YuNet is MIT licensed; SFace is Apache-2.0 licensed. License texts:
https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet/LICENSE
https://github.com/opencv/opencv_zoo/blob/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_recognition_sface/LICENSE
"""
from __future__ import annotations

import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from biometric_otp.face_auth import (  # noqa: E402
    MODEL_DIR, SFACE_FILENAME, SFACE_SHA256, YUNET_FILENAME, YUNET_SHA256,
)

REVISION = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
BASE_URL = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{REVISION}/models"
MODELS = (
    ("face_detection_yunet", YUNET_FILENAME, YUNET_SHA256, 232589),
    ("face_recognition_sface", SFACE_FILENAME, SFACE_SHA256, 38696353),
)


def main() -> None:
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    for folder, filename, expected_hash, size in MODELS:
        path = MODEL_DIR / filename
        if path.exists():
            if hashlib.sha256(path.read_bytes()).hexdigest() != expected_hash:
                raise ValueError(f"Existing model SHA-256 mismatch; remove it first: {path}")
            print(f"Verified {path}")
            continue
        url = f"{BASE_URL}/{folder}/{filename}"
        print(f"Downloading {url}")
        with urlopen(url, timeout=120) as response:
            content = response.read(size + 1)
        if len(content) != size or hashlib.sha256(content).hexdigest() != expected_hash:
            raise ValueError(f"Downloaded model failed size or SHA-256 verification: {url}")
        with path.open("xb") as model:
            try:
                model.write(content)
            except OSError:
                model.close()
                path.unlink(missing_ok=True)
                raise
        print(f"Verified and saved {path}")


if __name__ == "__main__":
    main()
