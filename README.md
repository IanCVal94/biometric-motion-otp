# Biometric Motion OTP

Gesture-based one-time-passcode (OTP) entry: show fingers to a camera to type
a 6-digit code, using [MediaPipe Hands](https://github.com/google-ai-edge/mediapipe)
for real-time hand-landmark tracking. This is the foundation for a broader
biometric authentication research project that layers on dynamic
motion-ID gestures, face authentication, and liveness/security hardening
(see [docs/ROADMAP.md](docs/ROADMAP.md)).

## Why this exists

Typing a 6-digit OTP normally means a keypad. This project explores entering
that same 6-digit code by holding up fingers to a camera instead:

- **Mobile**: one hand holds the phone, so only the other hand is free.
  Digits are **0-5** (fingers on one hand), 6 gestures -> 6-digit code
  (e.g. `2 0 2 5 1 2`). Works with either the front or back camera.
- **Computer**: both hands are free, so digits are **0-9** (sum of fingers
  across both hands), also 6 gestures -> 6-digit code.
- **Front camera** (mobile or computer) additionally opens the door to a
  secondary experimental face-verification step (Phase 3).

Finger-counting conventions differ across cultures (some single-hand systems
represent 6-10 with distinct shapes instead of switching hands). Phase 1
deliberately isolates this behind a pluggable `CountingScheme` so
region-specific gesture systems can be added later — see
[docs/research_references.md](docs/research_references.md).

## Status: OTP entry and experimental motion and face matching

This is the current, working focus of the repo:

1. Track hand landmarks per frame with MediaPipe Hands.
2. Count extended fingers per hand, orientation-agnostic (works regardless
   of left/right hand or a mirrored webcam feed).
3. Combine hand(s) into a single digit according to the active mode
   (mobile: 0-5/one hand, computer: 0-9/two hands).
4. Debounce readings into confirmed digits (a gesture must hold steady for
   N frames, then the hand must reset before the next digit) until a full
   6-digit code has been entered.
5. Compare the entered code against a salted/hashed expected OTP using a
   constant-time check, with attempt lockout.

The GUI also supports an **experimental Phase 2 motion baseline**: enroll
three repetitions of a fixed demo code and compare a later repetition with
the encrypted local template. It is not a pretrained model, validated
biometric authentication, or replay protection. Follow the
[motion-ID guide](docs/MOTION_ID_RESEARCH.md) for consent, setup, data
handling, and interpretation.

Further work (validation, liveness + LSH) is
tracked in [docs/ROADMAP.md](docs/ROADMAP.md) and referenced research is in
[docs/research_references.md](docs/research_references.md), including:
- https://github.com/SWJTU-GDS/PB-Net-v2
- https://github.com/SCUT-BIP-Lab/SCUT-DHGA

## Project layout

```
src/biometric_otp/
  hand_tracking.py     MediaPipe Hands wrapper -> per-hand landmarks
  finger_counter.py     landmark geometry -> extended-finger count per hand
  counting_scheme.py    per-hand counts -> single digit (pluggable per mode/culture)
  modes.py               mobile vs computer profiles (hand count, digit range)
  otp_session.py         debounced digit-confirmation state machine + verifier
  security.py             salted/hashed OTP storage, constant-time compare
  results_store.py         local SQLite storage of per-participant demo results
  cli.py                   webcam demo entry point
  gui.py                   Tkinter demo GUI (named participants, results, history)
  motion_id.py             experimental motion embeddings and comparison
  motion_store.py          encrypted templates and motion result metadata
  face_auth.py             local face detection and pretrained face embedding
  face_store.py            encrypted face templates and local result metadata
examples/demo_webcam_otp.py   run the webcam demo without installing the package
examples/run_gui.py            run the Tkinter demo GUI without installing the package
tests/                          unit tests (no camera / mediapipe needed for most)
docs/ROADMAP.md, docs/research_references.md
```

## Quickstart

TEST QUICK WITH THIS:
.\.venv\Scripts\Activate.ps1
pip install -e .
python -m biometric_otp.gui

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
pip install -e .   # installs this package itself, so `python -m biometric_otp...` resolves

# Run the unit tests (no camera required)
pytest -q

# Run the webcam demo (needs a camera + mediapipe/opencv)
python -m biometric_otp.cli --mode computer
python -m biometric_otp.cli --mode mobile --camera 0
```

If you skip `pip install -e .`, use the `examples/` scripts instead
(`python examples/demo_webcam_otp.py`, `python examples/run_gui.py`), which
add `src/` to `sys.path` themselves.

When run without `--otp`, the demo generates a random 6-digit code and prints
it to the console so you can practice entering it with gestures. Pass
`--otp 202512` to test against a specific code. Press `q` to quit, `r` to
reset the current attempt. Random codes use only digits available in the
selected mode; supplied codes must be six ASCII digits in that mode's range.

## Demo GUI (for showing this to other people)

For live demos with multiple people testing the system, use the Tkinter GUI
instead of the bare CLI window:

```powershell
python -m biometric_otp.gui
# or, without installing the package:
python examples/run_gui.py
```

What it gives you over the CLI demo:

- **Name field is required** before a test can start. Behind the scenes this
  is looked up in a local SQLite database
  (`data/results.db`, created automatically, git-ignored), so the app tells
  you up front whether this is a **new participant** or someone
  **returning** (with their session count and past success rate).
- Live camera feed with the same progress/state overlay as the CLI, embedded
  directly in the window.
- A **results panel** after each attempt showing match/mismatch, time taken,
  which attempt number it was, and the participant's lifetime stats.
- A **"View history"** button that opens a table of every participant tested
  so far (sessions run, successful count, first/last seen) — handy for
  showing a group how the demo has gone across everyone who has tried it.
- Mode (mobile/computer), a custom OTP, and camera index are all pickable
  from the form, same as the CLI's `--mode`/`--otp`/`--camera` flags.
- When the OTP is generated automatically, it remains visible in the setup
  panel until the camera is stopped. This is for demonstrations, not secret
  delivery in a real authentication system.
- Opt-in motion enrollment and verification with a fixed demonstration code
  and passphrase; see [docs/MOTION_ID_RESEARCH.md](docs/MOTION_ID_RESEARCH.md).
  Motion results are separate from the Phase 1 history panel.
- Opt-in experimental face enrollment and verification after gesture entry.
  Models must be downloaded separately; see
  [docs/FACE_AUTH_GUIDE.md](docs/FACE_AUTH_GUIDE.md).

Notes:

- Only completed 6-digit attempts are recorded (an aborted/half-entered
  attempt isn't saved). A mismatch doesn't end the session — it resets the
  gesture entry so the same person can retry, up to `OTPVerifier`'s attempt
  lockout, same as the CLI.
- Phase 1 stores names, timestamps, mode, pass/fail, duration, and attempt
  number. Opt-in motion and face steps add encrypted biometric templates and
  plaintext event metadata. No raw OTP or camera imagery is stored.
- `data/` is git-ignored on purpose since it accumulates participant names;
  delete `data/results.db` any time to reset the demo history.

## Security notes

- The OTP is never compared as plaintext: it's salted + PBKDF2-HMAC-SHA256
  hashed, and verification uses `hmac.compare_digest` to avoid timing leaks.
- Failed verification attempts count toward a lockout (`OTPVerifier.max_attempts`).
- This is a research prototype supporting a paper/demo, not a hardened
  production authentication system — see the Phase 4 items in
  [docs/ROADMAP.md](docs/ROADMAP.md) for what's still missing before it would be.

## Running tests

```powershell
pytest -q
```

Finger-counting and OTP-session tests use synthetic landmark data
(`tests/landmark_builders.py`) so they run without a camera or the
`mediapipe` package installed.

For a step-by-step demonstration, research protocol, and limitations of the
current data, see [docs/DEMO_AND_RESEARCH.md](docs/DEMO_AND_RESEARCH.md).
