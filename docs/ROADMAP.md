# Roadmap

## Phase 1 — 6-digit gesture OTP entry (this repo, MVP focus)
- ✅ MediaPipe Hands landmark extraction (`hand_tracking.py`)
- ✅ Orientation-agnostic finger counting per hand (`finger_counter.py`)
- ✅ Mode profiles: **mobile** (one hand free, digits 0-5, 6-digit code) vs
  **computer** (both hands free, digits 0-9 via sum of both hands)
- ✅ Debounced digit-confirmation + reset-gesture state machine (`otp_session.py`)
- ✅ Salted/hashed OTP storage + constant-time verification with attempt lockout (`security.py`)
- ✅ Webcam CLI demo (`cli.py`, `examples/demo_webcam_otp.py`)
- 🔲 Pluggable `CountingScheme` for culture-specific single-hand counting systems
  (e.g. some East Asian traditions use distinct 6-10 gestures on one hand instead
  of switching hands). This is a deliberate extension point, not a limitation —
  a big part of the value of this project is being able to plug in different
  regional gesture-to-digit mappings.

## Phase 2 — Motion-ID (dynamic gesture) biometrics
Move from "what digit did you show" to "how did *you* show it" — a
behavioral biometric layer on top of the OTP digits.
- Investigate/integrate ideas from:
  - [PB-Net-v2](https://github.com/SWJTU-GDS/PB-Net-v2)
  - [SCUT-DHGA](https://github.com/SCUT-BIP-Lab/SCUT-DHGA)
- Add a sequence embedding model (see `motion_id.py` stub) trained per-user,
  compared against an enrolled template rather than just checking digit values.
- This turns finger-counted OTP entry into a two-factor gesture: *something you
  know* (the code) fused with *something you are* (how you move).

## Phase 3 — Face authentication (secondary factor)
- Only applies when a stationary front camera is available (mobile front
  camera, or a computer's webcam) — always a secondary step *after* digit entry,
  never a replacement for it.
- MediaPipe Face Mesh for landmarks; a face-embedding model for template matching.
- See `face_auth.py` stub.

## Phase 4 — Liveness, LSH, and hardening
- Liveness checks (blink/challenge-response, texture cues) to resist photo/video replay.
- Locality-Sensitive Hashing (LSH) for fast, privacy-preserving approximate
  matching of biometric embeddings without storing raw templates.
- Rate limiting, encrypted-at-rest templates, replay protection, audit logging.

## Non-goals for now
- Training a full deep-learning motion-ID model from scratch (Phase 2 starts
  from the referenced research and existing pretrained approaches).
- Production-grade key management / HSM integration — this is a research
  prototype supporting a paper, not a production auth system (yet).
