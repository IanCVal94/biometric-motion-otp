# Research references

## Dynamic hand-gesture / motion-ID biometrics
- **PB-Net-v2** — https://github.com/SWJTU-GDS/PB-Net-v2
  Deep-learning approach to hand/palm-based biometric gesture recognition.
  Candidate architecture for Phase 2's per-user motion embedding.
- **SCUT-DHGA** — https://github.com/SCUT-BIP-Lab/SCUT-DHGA
  Dynamic hand-gesture authentication dataset/models from SCUT-BIP-Lab.
  Useful both as a modeling reference and for benchmarking against a public dataset.

## Hand tracking
- [MediaPipe Hands](https://github.com/google-ai-edge/mediapipe) — real-time
  21-landmark hand tracking, used in Phase 1 for finger counting and will
  continue to feed the Phase 2 motion embeddings (same landmark stream, richer
  temporal model on top).

## Cultural counting variation (why `CountingScheme` is pluggable)
Finger-counting conventions are not universal — e.g. some single-hand
counting systems used in parts of East Asia represent 6 through 10 with
distinct hand shapes rather than switching hands, unlike common Western
"count up to 5 per hand" conventions. Rather than picking one "correct"
convention, Phase 1 isolates the digit-from-hands mapping behind
`counting_scheme.py` so region/culture-specific schemes can be added later
without touching the OTP entry state machine or security code. This is
intentionally treated as a feature (personalization/uniqueness signal) and
noted as a research angle, not a bug to "fix" toward a single standard.

## Face authentication / liveness (Phase 3-4 candidates)
- MediaPipe Face Mesh for landmarks and basic liveness cues (blink detection, etc).
- Standard face-embedding approaches (e.g. FaceNet-style triplet-loss embeddings)
  for the actual matching step — to be selected once Phase 3 starts.

## Contributing additional references
Add new papers/repos here with: link, one-line description of the technique,
and which phase/module it would plug into.
