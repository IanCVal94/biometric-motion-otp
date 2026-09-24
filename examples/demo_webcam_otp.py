"""Run the webcam OTP-entry demo.

Example:
    python examples/demo_webcam_otp.py --mode computer
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from biometric_otp.cli import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
