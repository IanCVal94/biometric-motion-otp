# Demo and research guide

## What exists today

This repository demonstrates camera-based entry of a six-digit code,
experimental motion matching, and an opt-in face-matching prototype.
Liveness is not implemented. Neither matching step is validated biometric
authentication; see [MOTION_ID_RESEARCH.md](MOTION_ID_RESEARCH.md) and
[FACE_AUTH_GUIDE.md](FACE_AUTH_GUIDE.md).
Tests using synthetic landmarks verify parts of the software logic, not
camera accuracy or biometric security. Do not present future phases as
implemented, or use this demo to protect a real account.

Computer mode accepts digits 0-9; mobile mode accepts 0-5. A random mobile
code therefore has at most 6^6 possibilities rather than 10^6; it is not
equivalent to a conventional six-digit numeric OTP. Codes and entered
digits are intentionally visible during the demonstration. The code is
locally generated, not delivered by an independent authentication service.
Lockout applies to the current verifier, not across restarted sessions.

## Preparing the demonstration

1. On a machine with a working webcam, Python, and camera permission, follow
   the installation steps in the [README](../README.md). Run `pytest -q`;
   record the revision and the result rather than presenting a test run
   from another machine as evidence.
2. Connect the camera, close other camera-using applications, and choose a
   well-lit, uncluttered background. Camera index 0 is the usual starting
   point; try another index if the chosen device cannot open.
3. Start `python -m biometric_otp.gui`. Use a participant code rather than a
   real name if collecting study data; the field is saved in local SQLite.
   Obtain consent before collecting any participant data or recording video.
4. Choose computer or mobile mode. Leave OTP blank to generate an enterable
   demonstration code, or enter exactly six ASCII digits in the mode's
   range. The generated code is visible in the setup panel during the test.
5. Press **Start test**. Hold each finger count steady until the progress
   increments, then remove the hand(s) from view until the state changes
   from `awaiting_reset` to `awaiting_digit`. Repeat for all six digits.
   In computer mode ten extended fingers also maps to zero; a visible closed
   hand can represent zero in either mode.
6. Show a successful entry and, separately, a deliberate wrong entry. An
   incorrect completed code can be retried until the current verifier locks
   out. **Reset** clears current entry progress; it does not undo a failed
   attempt. **Stop camera** ends the run; starting a new test creates a new
   verifier. **View history** shows local participant aggregates.

If tracking is inconsistent, reposition the camera and hands, improve
lighting, and hold gestures steady. If the camera cannot open, check camera
index and operating-system permission. A test failure or inability to open
the camera is a limitation to report, not a successful demonstration.
If showing the interface publicly, use a throwaway code and a test database;
do not expose participant names, a real OTP, or a real authentication flow.

## What the current results mean

For OTP-only tests, the local database contains participant identifiers, timestamps, mode,
pass/fail, completed-attempt duration, digit count, and attempt number.
It does not contain images, landmark sequences, the expected code, an
impostor label, liveness outcome, individual digit errors, or aborted runs.
Each row is a completed attempt, not necessarily a distinct session or
participant. Duration begins when the camera starts or an attempt resets,
so it includes setup/idle time and is not pure gesture-entry time.

You may report completed-attempt success as successes divided by completed
attempts, and summarize the recorded durations with a median and range.
Always report the numerator, denominator, number of distinct participants,
mode, exclusions, and how repeated attempts are handled. Such descriptive
statistics are not a false-accept rate, false-reject rate, liveness score,
or proof of biometric identity: the existing data has no labels or model
trial labels needed to calculate those quantities. Motion-event scores are
stored separately; see [MOTION_ID_RESEARCH.md](MOTION_ID_RESEARCH.md).
Avoid treating attempts from
the same participant as independent participants.

## A study plan for a paper

Before recruitment, specify the research question, eligibility, consent and
withdrawal process, recording policy, retention period, device setup,
analysis plan, and any required ethics/IRB review. Explain that participation
is voluntary, the system is experimental, and no security benefit is
promised. Use pseudonymous participant codes, keep any identity key
separately, restrict access to the database and backups, define deletion
procedures, and collect only information necessary for the study. A
participant code is still potentially identifiable data. Do not collect face
images or motion templates until consent, storage protection, and deletion
procedures are in place.

For the implemented phase, a possible question is: "How reliably and how
quickly can participants enter a six-digit code with finger gestures under
defined camera conditions?" Define success before testing. Record device,
camera, software revision, mode, lighting, handedness if relevant and
consented to, attempt order, practice opportunities, failures to start,
aborted attempts, and deviations in a separate study log. Do not write OTPs
or identifying details into that log. The current app does not collect most
of these fields; do not infer them from its database. Use the same scripted
instructions for each participant and state whether codes are fixed or
random. A comparison with keypad entry needs a separately defined and
measured keypad condition; the current app has none.

Separate pilot/practice from the prespecified evaluation, and report how
participants and attempts were selected. Summarize success and duration by
mode and participant, including counts and uncertainty appropriate to the
study design. Small convenience samples, repeated measures, learning effects,
occlusion, lighting, device differences, hand mobility, and digit-range
differences limit generalization. Do not claim statistical significance,
security, fairness, or population accuracy without a justified analysis and
adequate data.

For the paper, describe the system and its actual configuration, participant
and consent procedures, task and hardware, outcome definitions, analysis,
results including failures, limitations, and reproducibility information.
Distinguish observations from future proposals and cite sources only after
checking that they support the statements made. Do not invent results.

## Gates for later phases

Progress to the next phase only after its implementation and tests pass;
record failed tests and unresolved assumptions. The following are acceptance
targets, not claims about current functionality:

- **Motion identity:** select and evaluate an appropriately licensed model
  and data source, define enrollment and a held-out evaluation, then test
  matching, rejection, missing/short sequences, enrollment replacement, and
  failure handling. Report genuine and impostor trials and a threshold chosen
  without using the final test set. Digit classification alone is not
  identity verification.
- **Face authentication:** define explicit enrollment and consent, choose
  and evaluate a suitable model, and verify that a face check happens only
  after a correct OTP. Test absent/multiple faces, failed enrollment, wrong
  identity, and camera errors. A face match alone is not liveness.
- **Liveness and hardening:** define a threat model and evaluate attacks with
  authorized test material. Test freshness and replay handling, lockout
  across restarts if claimed, template encryption/key handling, deletion,
  audit behavior, and error paths. A blink or a hash is not by itself proof
  against replay, nor is locality-sensitive hashing automatically private.

Biometric evaluation requires explicitly labeled genuine and impostor
attempts, separate enrollment/calibration/test data, documented thresholds,
and sufficient participants and trials. For genuine attempts, false-reject
rate is rejected genuine attempts divided by genuine attempts; for impostor
attempts, false-accept rate is accepted impostor attempts divided by impostor
attempts. Report denominators, uncertainty, repeated-measures design and
conditions; separately evaluate presentation attacks and failure-to-enroll.
None of these biometric rates can be computed from the current results table.
