"""Run the Tkinter demo GUI without installing the package.

Example:
    python examples/run_gui.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from biometric_otp.gui import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
