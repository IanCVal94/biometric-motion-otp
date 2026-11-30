# Phase 2: motion-ID demo and data guide

## What this implementation is

The GUI's opt-in motion mode is an experimental, locally enrolled baseline.
It fits a per-participant template to three repetitions of the **same fixed
demo OTP**, compares a later recording with that template, and reports a
distance and decision after a correct OTP. The implementation uses
hand-landmark sequences; it is not PB-Net-v2, SCUT-DHGA, a pretrained neural
network, or a validated biometric authentication system. Its threshold is
derived only from the three enrollment samples. It has not been calibrated
against impostors and can accept an impostor or reject its owner. It does
not implement liveness or replay protection. Do not use it to protect an
account or make accuracy or security claims based on the demo.

The OTP is deliberately fixed across enrollment and verification because
the template depends on the sequence of digits. This makes it a research
challenge, not a practical rotating one-time passcode. The entered code is
visible in the interface. A verifier's lockout is in memory and restarting a
test resets it. Templates can be replaced without an existing passphrase.

## Run a study demonstration

From the repository root, install the updated dependencies and launch the
GUI using the project's environment:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m biometric_otp.gui
```

For a new checkout, first create `.venv` and install the dependencies as
described in the [README](../README.md). Camera permissions and a compatible
Python/MediaPipe installation are necessary. Run `pytest -q` as a software
check; passing tests alone does not establish real-world biometric accuracy.

1. Obtain informed, explicit consent before capturing a participant's
   biometrics. Use a pseudonymous participant code and explain local storage,
   access, retention, withdrawal, and the lack of security validation.
2. Select a mode and provide a six-digit fixed demo OTP allowed in that mode.
   Enter a template passphrase of at least eight characters. Remember both
   the code and passphrase; the app has no recovery function. A longer
   unique passphrase is preferable. The six-digit code has a small search
   space and its hash is not a substitute for a strong passphrase.
3. Select **Enroll**, check the consent box, and select **Start test**.
   Enter the same code three times. After each of the first two samples,
   remove hands from view and select **Start next enrollment sample**.
   The interface reports when enrollment is saved and shows the threshold.
   Re-enrollment of the same participant and mode asks before replacement.
4. Select **Verify**, enter the same participant code, mode, fixed OTP and
   passphrase, check consent, and select **Start test**. Enter the OTP again
   with gestures. The result shows the distance and whether it is at or
   below the experimental threshold. Wrong OTPs are not motion-scored.
   Recording and evaluation happen locally; no camera images are saved.
5. Repeat with separately consented participants and independent trials if
   studying performance. A visible match for one person is a demonstration,
   not evidence of false-accept or false-reject rates. Stop the camera if
   a participant withdraws or the camera behaves unexpectedly.

Enrollment and verification must use the same mode, camera orientation,
gesture code, and roughly similar setup. Changes in lighting, framing,
tracking, frame rate, speed, or hand use may affect results. Use the same
setup and document it for reproducibility. If a sequence cannot be used,
the GUI shows an error rather than declaring success; restart the run.

## How to trace the implementation

- [hand_tracking.py](../src/biometric_otp/hand_tracking.py) extracts
  MediaPipe hand landmarks; [gui.py](../src/biometric_otp/gui.py) captures
  timestamped frames during completed OTP attempts and coordinates the flow.
- [motion_id.py](../src/biometric_otp/motion_id.py) contains the temporal
  feature extraction, enrollment and distance calculation.
- [motion_store.py](../src/biometric_otp/motion_store.py) encrypts and saves
  templates and records experiment events; [security.py](../src/biometric_otp/security.py)
  hashes and checks the fixed OTP.
- [test_motion_id.py](../tests/test_motion_id.py) and
  [test_motion_store.py](../tests/test_motion_store.py) exercise synthetic
  sequences and storage. These are engineering tests, not human-subject
  evaluation. See the [general research guide](DEMO_AND_RESEARCH.md) for
  consent, study design, and the denominators needed for biometric metrics.

At enrollment, each correct repetition is embedded, and the per-user
template is the mean of the three embeddings. The experimental threshold is
`1.5 * maximum enrollment distance from that mean + 0.02`. Verification
computes the distance to the stored mean and accepts if the distance is at
most the threshold. This heuristic does not establish an operating point;
thresholds must be selected on separate calibration data and evaluated on
held-out genuine and impostor trials before making performance claims.

The embedding interpolates the captured sequence at eight equally spaced
times. At each time it allocates separate left and right hand slots containing
a presence flag, wrist position, and 20 landmarks relative to the wrist and
scaled by hand size. A missing hand is zero-filled. Elapsed duration is
appended, for 1,025 features in total. Distance is the root-mean-square
difference across those features. This simple representation can be
sensitive to tracking gaps, camera position, hand-label errors and speed;
the feature weights and threshold have not been empirically validated.

## Where the data is stored

By default the database is `data\results.db` under the repository root on
the machine running the GUI. A fresh clone creates its own local database;
it does not receive another user's data. `data\` is git-ignored, but verify
your own version-control and backup practices before sharing. The database
is SQLite, **not CSV**. Existing Phase 1 `participants` and `sessions`
tables remain as described in the README.

To see the exact default path used by the selected interpreter, run:

```powershell
.\.venv\Scripts\python.exe -c "from biometric_otp.results_store import DEFAULT_DB_PATH; print(DEFAULT_DB_PATH)"
```

Editable installs use the source checkout path. A non-editable installation
may resolve the database relative to the installed package instead.

Phase 2 adds:

| Table | Contents | Protection |
| --- | --- | --- |
| `motion_templates` | participant code, mode, creation time, salt, nonce, encrypted fitted template and hashed fixed OTP | AES-GCM encrypts the template payload using a key derived from the passphrase with scrypt; participant code, mode and creation time remain readable |
| `motion_events` | participant code, UTC timestamp, mode, event, OTP result, distance, threshold, motion result and duration | plaintext SQLite; sensitive study metadata |

No raw video, raw landmarks, or individual enrollment embeddings are saved.
The encrypted fitted template nevertheless contains biometric features
derived from landmark coordinates and must be treated as sensitive.
Landmark frames are held in memory during the attempt and cleared after the
attempt or on stop. Enrollment samples are held in memory until saved or
cancelled. SQLite files, backups, logs, CSV exports, and computer access must
be protected; database encryption of templates does not encrypt metadata,
secure a compromised device, or guarantee secure deletion. Losing the
passphrase makes the template unusable. Do not put passphrases or OTPs in
study notes or version control.

`motion_events` contains one row for each completed, OTP-checked enrollment
or verification attempt. `event` is `enroll` or `verify`; `otp_match` is
1 or 0. For enrollment or an incorrect OTP, `motion_distance`, `threshold`
and `motion_match` are NULL. For an OTP-correct verification, `motion_match`
is 1 or 0 and the distance and threshold are recorded. Aborted captures,
errors, setup refusals and incomplete attempts are not included. Time is
wall-clock time since the start of the attempt, not pure motion time.
The table does not label whether a trial was genuine or an impostor.

## Inspect and export results

After closing the GUI, from the repository root:

```powershell
.\.venv\Scripts\python.exe examples\export_motion_results.py --output data\motion_events.csv
```

The exporter opens the database read-only, writes a new UTF-8 CSV with a
header and refuses to overwrite an existing output file. Use `--db` to point
to another local results database. The CSV includes participant codes and is
**not encrypted**: keep it in approved protected storage and do not commit or
share it without appropriate consent. Spreadsheet programs can interpret
participant codes beginning with `=`, `+`, `-` or `@` as formulas; treat
untrusted CSV as data and do not open it directly in a spreadsheet.

For example, parse the export with Python without additional packages:

```python
import csv

with open(r"data\motion_events.csv", encoding="utf-8", newline="") as file:
    for row in csv.DictReader(file):
        if row["event"] == "verify" and row["motion_distance"]:
            distance = float(row["motion_distance"])
            threshold = float(row["threshold"])
            print(row["participant_name"], distance, threshold, row["motion_match"])
```

CSV empty fields represent SQLite NULL. Values read by `csv.DictReader` are
strings; convert them before numerical analysis. The verification count is
not the number of people, and successful motion matches are not a measured
false-accept rate. For a defensible evaluation, collect trial labels and
independent held-out data in a separately designed, consented protocol.
Individual sample embeddings are not retained, so the CSV cannot be used to
reconstruct trajectories, fit a different model, or recompute distances at a
later time.

To erase a participant's motion records, close the GUI, make an approved
backup only if your retention policy requires one, and use a local SQLite
tool to delete their rows from both `motion_templates` and `motion_events`.
Deleting the whole `data\results.db` also removes the Phase 1 history.
Backups, exports and SQLite journal files may retain copies; normal deletion
does not guarantee forensic erasure. Follow your study's retention and
withdrawal procedures for every copy.
