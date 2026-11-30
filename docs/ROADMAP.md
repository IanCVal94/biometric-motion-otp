# Roadmap

Phase 1 and experimental Phase 2 and Phase 3 baselines are implemented. They
are not validated biometric authentication or evidence of security. Phase 4
remains a research goal. See
[DEMO_AND_RESEARCH.md](DEMO_AND_RESEARCH.md) for phase-specific validation
and study guidance.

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
- Experimental GUI baseline: three fixed-code enrollment repetitions,
  encrypted local template, and subsequent OTP-plus-motion comparison.
  See [MOTION_ID_RESEARCH.md](MOTION_ID_RESEARCH.md). The handcrafted
  embedding and heuristic threshold have not been evaluated as biometrics.
- Investigate/integrate ideas from:
  - [PB-Net-v2](https://github.com/SWJTU-GDS/PB-Net-v2)
  - [SCUT-DHGA](https://github.com/SCUT-BIP-Lab/SCUT-DHGA)
- Investigate a pretrained sequence model and independently evaluate genuine
  and impostor trials before making any two-factor or accuracy claims.

## Phase 3 — Face authentication (secondary factor)
- Experimental GUI face enrollment and verification with a stationary
  front-facing camera, after a correct code (and successful motion verification
  when selected). See [FACE_AUTH_GUIDE.md](FACE_AUTH_GUIDE.md).
- Uses OpenCV Zoo YuNet five-point landmarks and pretrained SFace embeddings
  instead of MediaPipe Face Mesh. Face Mesh was not necessary for the chosen
  model's alignment and does not provide liveness or identity by itself.
- Model and threshold require independent evaluation; no liveness or replay
  protection is implemented.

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
