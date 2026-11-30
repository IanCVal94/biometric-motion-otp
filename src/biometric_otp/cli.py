"""Webcam demo: enter a 6-digit OTP by showing fingers to the camera.

Usage:
    python -m biometric_otp.cli --mode computer
    python -m biometric_otp.cli --mode mobile --camera 1 --otp 202512

Controls:
    q  - quit
    r  - reset the current entry attempt
"""
from __future__ import annotations

import argparse
import sys
import time

from .counting_scheme import DEFAULT_SCHEME
from .finger_counter import count_fingers
from .hand_tracking import HandTracker
from .modes import Mode, get_profile, validate_demo_otp
from .otp_session import EntryState, OTPEntrySession, OTPVerifier
from .security import generate_numeric_otp, hash_otp


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.COMPUTER.value,
                         help="mobile = one hand, digits 0-5; computer = two hands, digits 0-9")
    parser.add_argument("--camera", type=int, default=0, help="OpenCV camera index")
    parser.add_argument("--otp", type=str, default=None,
                         help="Expected OTP to match against. If omitted, a random one is "
                              "generated and printed to the console so you can enter it yourself.")
    parser.add_argument("--mirror", action="store_true", default=True,
                         help="Flip the camera horizontally for a natural selfie view (default on).")
    parser.add_argument("--stable-frames", type=int, default=15,
                         help="Consecutive frames a gesture must hold to confirm a digit.")
    return parser.parse_args(argv)


def run(args: argparse.Namespace) -> int:
    profile = get_profile(args.mode)
    expected_otp = (
        generate_numeric_otp(profile.otp_length, profile.max_digit)
        if args.otp is None else args.otp
    )
    try:
        validate_demo_otp(expected_otp, profile)
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    try:
        import cv2
    except ImportError:
        print("opencv-python is required. Install with: pip install -r requirements.txt",
              file=sys.stderr)
        return 1

    if args.otp is None:
        print(f"[demo] Generated OTP to enter with gestures: {expected_otp}")
    verifier = OTPVerifier(hashed_otp=hash_otp(expected_otp))
    session = OTPEntrySession(profile=profile, stable_frames_required=args.stable_frames)

    cap = cv2.VideoCapture(args.camera)
    if not cap.isOpened():
        print(f"Could not open camera index {args.camera}", file=sys.stderr)
        return 1

    result_message = ""
    with HandTracker(max_num_hands=profile.max_hands) as tracker:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if args.mirror:
                frame = cv2.flip(frame, 1)

            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hands = tracker.process(rgb)

            digit = None
            if hands:
                hand_counts = [count_fingers(h.landmarks, h.handedness) for h in hands]
                digit = DEFAULT_SCHEME.digit_from_hands(hand_counts, profile)

            state = session.submit_reading(digit)
            _draw_overlay(frame, session, state, digit, profile)
            cv2.imshow("Biometric Motion OTP - press q to quit, r to reset", frame)

            if state == EntryState.COMPLETE and not result_message:
                success = verifier.check(session.code)
                result_message = "OTP MATCH" if success else "OTP MISMATCH"
                print(f"[demo] Entered: {session.code} -> {result_message} "
                      f"(attempts remaining: {verifier.attempts_remaining})")
                time.sleep(1.5)
                if success or verifier.locked_out:
                    break
                session.reset()
                result_message = ""

            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("r"):
                session.reset()
                result_message = ""

    cap.release()
    cv2.destroyAllWindows()
    return 0


def _draw_overlay(frame, session: OTPEntrySession, state, digit, profile) -> None:  # pragma: no cover
    import cv2

    lines = [
        f"Mode: {profile.mode.value} (digits {profile.min_digit}-{profile.max_digit}, "
        f"max {profile.max_hands} hand(s))",
        f"Progress: {session.progress}  Code so far: {session.code or '-'}",
        f"State: {state.value}  Reading: {digit if digit is not None else '-'}",
    ]
    for i, line in enumerate(lines):
        cv2.putText(frame, line, (10, 30 + i * 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7,
                    (0, 255, 0), 2, cv2.LINE_AA)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    return run(args)


if __name__ == "__main__":
    raise SystemExit(main())
