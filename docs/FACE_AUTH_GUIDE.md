# Phase 3: face experiment quick guide

## What this does

The GUI optionally checks a face **after a correct gesture code**. If motion
verification is also selected, that check must pass before the face step.
For enrollment, capture three face samples after the code; for verification,
capture one face after the code. Processing is local. This is a research
prototype, **not secure authentication**: it has no liveness or replay
protection, and a photograph or video may pass. Do not use it to protect an
account. Accuracy and demographic performance have not been evaluated here.
In OTP-only mode, the expected code is generated or supplied locally for
each demo; it is not an enrolled secret or a real independently delivered OTP.

The face check uses [OpenCV YuNet](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_detection_yunet)
to detect a face and its five alignment landmarks, then
[SFace](https://github.com/opencv/opencv_zoo/tree/48b10fa505aeb51fbd127fc60a5c660040e823b7/models/face_recognition_sface)
to extract a 128-number face embedding. YuNet is MIT licensed; SFace is
Apache-2.0 licensed. The original roadmap suggested MediaPipe Face Mesh;
YuNet's landmarks are used instead because SFace requires five-point
alignment. There is no Face Mesh or liveness analysis.

Exactly one **detected** face is required; the detector can miss faces.
The three enrollment embeddings are averaged and encrypted. Verification
computes cosine similarity against the stored mean: higher is more similar,
and the prototype reports a match at 0.363 or higher. That value is the
LFW threshold in the [OpenCV tutorial](https://docs.opencv.org/4.x/d0/dd4/tutorial_dnn_face.html),
not a validated threshold for this application, camera, users, enrollment
protocol, or threat model. The same image can match itself; that demonstrates
why this is not liveness detection.

For implementation details, see [face_auth.py](../src/biometric_otp/face_auth.py)
for detection, embeddings and similarity; [gui.py](../src/biometric_otp/gui.py)
for the gesture-before-face flow; and [face_store.py](../src/biometric_otp/face_store.py)
for encrypted templates and event storage. The model versions and checksums
are in `face_auth.py`; the pinned source URLs are in
[download_face_models.py](../examples/download_face_models.py).

## One-time setup

From the repository folder in PowerShell:

```powershell
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe examples\download_face_models.py
.\.venv\Scripts\python.exe -m biometric_otp.gui
```

For a fresh checkout, first create `.venv` and install the dependencies as
described in the [README](../README.md). The explicit model download fetches
approximately 39 MB from GitHub and verifies pinned SHA-256 checksums. It
downloads public models only; it does not upload camera frames or templates.
Normal network metadata such as an IP address is visible to the download
host. Models are stored under `data\face_models\` and are not committed.
If a model is missing or has the wrong checksum, the GUI reports an error;
restore verified files using the download script rather than bypassing checks.
Model download requires network access; normal face processing does not.

## Enroll and verify

1. Obtain the participant's informed consent and explain the purpose,
   experimental limitations, local data storage, access, retention, and
   withdrawal procedure. Prefer a pseudonymous participant code over a name.
   The checkbox records an operator selection, not a complete consent record.
2. Position one stationary, front-facing camera with good lighting. Only the
   participant should be in view. In **Test setup**, enter the participant
   code, select the computer or mobile mode, and choose a valid demo OTP
   (or leave it blank to generate one). The code is displayed for the demo.
3. In the motion panel, select **OTP only** for a face-only experiment, or
   choose **Verify** with an existing motion enrollment and its fixed code.
   Motion enrollment and face steps must be performed separately.
4. Enter a template passphrase in the motion panel's **Template passphrase**
   field; the face panel uses the same field. Use at least eight characters,
   preferably a longer unique passphrase. For combined motion and face
   verification, both templates must have been enrolled with that same
   passphrase. The passphrase protects stored templates; it does not replace
   the gesture check. It cannot be recovered if forgotten.
5. In the face panel choose **Enroll**, check consent and the stationary
   front-camera confirmation, and press **Start test**. Enter the code with
   gestures. After a successful code (and successful motion verification if
   enabled), face the camera and press **Capture face** three times on
   separate fresh frames, changing position slightly between captures.
   Wait for the confirmation that enrollment was saved.
6. To test later, choose **Verify**, enter the same participant code, mode,
   and face-template passphrase, check the two face boxes, and start again.
   After the gesture stage passes, face the camera and press **Capture face**.
   The result shows similarity, threshold, and match/mismatch. The demo OTP
   may differ from face enrollment unless motion verification requires its
   fixed enrollment code.
7. **View face results** shows up to 100 recent events. **View history**
   remains the Phase 1 OTP history; an OTP success there is not a successful
   face check. To stop or withdraw during capture, use **Stop camera**.

Re-enrolling an existing participant and mode requires its existing face
passphrase and a replacement confirmation. Enrollment does not carry over
to another mode or another device. For no face or multiple detected faces,
the GUI shows an error and waits for another capture; if tracking misses
someone, the single-detection check cannot guarantee they are absent.
Improve lighting, center the face, remove obstructions, and retry. A missing
camera, model error, wrong passphrase, or model-version mismatch is shown
instead of granting a match. If face processing has not begun, confirm the
gesture code and optional motion check actually passed.

## Where results are and how to inspect them

The local SQLite database is normally `data\results.db` in an editable
repository checkout. To see the path used by the current interpreter:

```powershell
.\.venv\Scripts\python.exe -c "from biometric_otp.results_store import DEFAULT_DB_PATH; print(DEFAULT_DB_PATH)"
```

Other devices and fresh clones have their own local data. A non-editable
installation may resolve the path relative to the installed package.
`data\` is git-ignored; still protect backups and check before sharing.

| Table | Contents |
| --- | --- |
| `face_templates` | participant code, mode and creation time in plaintext; salt, nonce and AES-GCM-encrypted face embedding, model identifier and threshold |
| `face_events` | participant code, UTC timestamp, mode, enrollment/verification, OTP result, optional motion result, face similarity, threshold, face result, duration and model identifier; **plaintext** |

The passphrase derives an encryption key with scrypt. Face templates are
sensitive biometric information even when encrypted; encryption does not
protect a compromised computer or the plaintext event metadata. The
application does not save raw camera images, face crops, landmarks, or
individual samples. Camera frames and samples are temporarily held in
memory. Model files are public and are not participant data.

Events are created only after a successful gesture stage and a completed face
enrollment or comparison. Failed gesture codes, no-face/multiple-face
captures, cancelled attempts and errors do not produce face-event rows.
`otp_match` is therefore always 1 in these rows; `motion_match` is NULL if
motion was not selected. For enrollment, similarity, threshold and face
result are NULL. For verification, `face_match` is 1 or 0 and similarity
and threshold are populated. Duration includes the gesture and face stages,
not just recognition. The separate Phase 1 and motion tables may contain
their own gesture-stage records; they do not prove that the face step passed.

Close the GUI, then export the face table to a **new** CSV:

```powershell
.\.venv\Scripts\python.exe examples\export_face_results.py --output data\face_events.csv
```

The script opens the database read-only and refuses to overwrite an existing
file. Use `--db` to select another database. The CSV is **not encrypted** and
contains participant codes; keep it in approved protected storage, do not
commit it, and handle backups and copies under the same retention policy.
Spreadsheet tools may interpret participant codes starting with `=`, `+`,
`-` or `@` as formulas: do not open untrusted exports directly as a
spreadsheet.

Parse results in Python, for example:

```python
import csv

with open(r"data\face_events.csv", encoding="utf-8", newline="") as file:
    for row in csv.DictReader(file):
        if row["event"] == "verify":
            print(row["participant_name"], float(row["face_similarity"]),
                  float(row["threshold"]), row["face_match"] == "1")
```

CSV fields are strings; empty fields represent SQLite NULL. These rows do
not identify genuine versus impostor trials and omit failed captures. They
cannot support false-accept, false-reject, fairness, or liveness claims.
The [general research guide](DEMO_AND_RESEARCH.md) describes the additional
study design and held-out labels required. Individual embeddings are not
available in the CSV, so another model or comparison cannot be computed
retroactively from this export alone. Existing verification similarities can
be compared with another threshold, but choosing that threshold on the same
data used for evaluation biases the result.

To remove a participant's face data, close the GUI and delete their rows
from both `face_templates` and `face_events` using a local SQLite tool,
following the study's approved deletion and backup policy. Deleting the whole
database also removes other phase results. SQLite journals, backups and CSV
exports may retain copies; normal deletion does not guarantee forensic
erasure.
