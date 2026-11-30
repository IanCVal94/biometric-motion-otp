"""Tkinter demo GUI for the gesture OTP test.

Run with: python -m biometric_otp.gui

Shows the live camera feed with the same overlay as the CLI demo, but adds:
- a required "name" field so results can be tied to a participant
- an automatic "new vs returning participant" lookup before each test
- a results panel with pass/fail, timing, and lifetime stats
- a "View history" window listing every participant tested so far

Intended for running a live demo in front of a group: one person can drive
the setup fields while each participant steps up to the camera.
"""
from __future__ import annotations

import time
import sqlite3
import tkinter as tk
import traceback
from tkinter import messagebox, ttk
from typing import Optional

import cv2
from PIL import Image, ImageTk

from .counting_scheme import DEFAULT_SCHEME
from .finger_counter import count_fingers
from .face_auth import (
    EXPERIMENTAL_COSINE_THRESHOLD, FaceCaptureError, FaceEngine, compare_embeddings,
    mean_embedding,
)
from .face_store import FaceStore, StoredFaceTemplate
from .hand_tracking import HandTracker
from .modes import Mode, ModeProfile, get_profile, validate_demo_otp
from .motion_id import distance, embed_sequence, enroll
from .motion_store import MotionStore, StoredMotionTemplate
from .otp_session import EntryState, OTPEntrySession, OTPVerifier
from .results_store import ResultsStore, SessionRecord, utc_now_iso
from .security import generate_numeric_otp, hash_otp, verify_otp

FRAME_INTERVAL_MS = 20
MOTION_SAMPLES_REQUIRED = 3
MAX_MOTION_FRAMES = 9000
FACE_SAMPLES_REQUIRED = 3


class OtpDemoApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Biometric Motion OTP - Demo")
        self.store = ResultsStore()
        self.motion_store = MotionStore()
        self.face_store = FaceStore()

        self.cap: Optional[cv2.VideoCapture] = None
        self.tracker: Optional[HandTracker] = None
        self.session: Optional[OTPEntrySession] = None
        self.verifier: Optional[OTPVerifier] = None
        self.profile: Optional[ModeProfile] = None
        self.start_time: Optional[float] = None
        self.running = False
        self.current_name = ""
        self._photo_image = None  # must keep a reference or Tkinter garbage-collects it
        self.motion_action = "otp"
        self.motion_frames = []
        self.motion_samples = []
        self.motion_template = None
        self.motion_passphrase = ""
        self.motion_waiting = False
        self.face_action = "off"
        self.face_engine = None
        self.face_template = None
        self.face_passphrase = ""
        self.face_samples = []
        self.face_frame = None
        self.face_frame_time = 0.0
        self.face_frame_number = 0
        self.face_last_capture = -1
        self.face_pending = False
        self.face_motion_match = None

        self._build_widgets()

    # ---- UI construction ---------------------------------------------------
    def _build_widgets(self) -> None:
        setup = ttk.LabelFrame(self.root, text="Test setup")
        setup.grid(row=0, column=0, sticky="nsew", padx=8, pady=8)

        ttk.Label(setup, text="Name:").grid(row=0, column=0, sticky="w")
        self.name_var = tk.StringVar()
        ttk.Entry(setup, textvariable=self.name_var, width=24).grid(row=0, column=1, padx=4)

        ttk.Label(setup, text="Mode:").grid(row=1, column=0, sticky="w")
        self.mode_var = tk.StringVar(value=Mode.COMPUTER.value)
        ttk.Radiobutton(setup, text="Computer (2 hands, 0-9)", variable=self.mode_var,
                         value=Mode.COMPUTER.value).grid(row=1, column=1, sticky="w")
        ttk.Radiobutton(setup, text="Mobile (1 hand, 0-5)", variable=self.mode_var,
                         value=Mode.MOBILE.value).grid(row=2, column=1, sticky="w")

        ttk.Label(setup, text="OTP (blank = random):").grid(row=3, column=0, sticky="w")
        self.otp_var = tk.StringVar()
        ttk.Entry(setup, textvariable=self.otp_var, width=24).grid(row=3, column=1, padx=4)

        ttk.Label(setup, text="Camera index:").grid(row=4, column=0, sticky="w")
        self.camera_var = tk.IntVar(value=0)
        ttk.Entry(setup, textvariable=self.camera_var, width=6).grid(row=4, column=1, sticky="w")

        btns = ttk.Frame(setup)
        btns.grid(row=5, column=0, columnspan=2, pady=6)
        self.start_btn = ttk.Button(btns, text="Start test", command=self.start_test)
        self.start_btn.grid(row=0, column=0, padx=4)
        self.reset_btn = ttk.Button(btns, text="Reset", command=self.reset_test, state=tk.DISABLED)
        self.reset_btn.grid(row=0, column=1, padx=4)
        self.stop_btn = ttk.Button(btns, text="Stop camera", command=self.stop_camera, state=tk.DISABLED)
        self.stop_btn.grid(row=0, column=2, padx=4)
        ttk.Button(btns, text="View history", command=self.show_history).grid(row=0, column=3, padx=4)

        self.participant_label = ttk.Label(setup, text="", foreground="blue", wraplength=280, justify="left")
        self.participant_label.grid(row=6, column=0, columnspan=2, sticky="w", pady=(6, 0))

        self.demo_otp_var = tk.StringVar()
        ttk.Label(setup, textvariable=self.demo_otp_var, wraplength=280).grid(
            row=7, column=0, columnspan=2, sticky="w"
        )

        motion = ttk.LabelFrame(setup, text="Experimental motion ID (not secure authentication)")
        motion.grid(row=8, column=0, columnspan=2, sticky="ew", pady=6)
        self.motion_action_var = tk.StringVar(value="otp")
        for column, (label, value) in enumerate((
            ("OTP only", "otp"), ("Enroll", "enroll"), ("Verify", "verify")
        )):
            ttk.Radiobutton(motion, text=label, variable=self.motion_action_var,
                            value=value).grid(row=0, column=column, sticky="w")
        ttk.Label(motion, text="Template passphrase:").grid(row=1, column=0, sticky="w")
        self.passphrase_var = tk.StringVar()
        ttk.Entry(motion, textvariable=self.passphrase_var, show="*", width=20).grid(
            row=1, column=1, columnspan=2, sticky="w"
        )
        self.motion_consent_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            motion, text="Consent to local biometric template and result storage",
            variable=self.motion_consent_var,
        ).grid(row=2, column=0, columnspan=3, sticky="w")
        self.next_sample_btn = ttk.Button(
            motion, text="Start next enrollment sample", command=self.next_motion_sample,
            state=tk.DISABLED,
        )
        self.next_sample_btn.grid(row=3, column=0, columnspan=3, sticky="w")

        face = ttk.LabelFrame(setup, text="Experimental face check (not secure authentication)")
        face.grid(row=9, column=0, columnspan=2, sticky="ew", pady=6)
        self.face_action_var = tk.StringVar(value="off")
        for column, (label, value) in enumerate((
            ("Off", "off"), ("Enroll", "enroll"), ("Verify", "verify")
        )):
            ttk.Radiobutton(face, text=label, variable=self.face_action_var,
                            value=value).grid(row=0, column=column, sticky="w")
        ttk.Label(face, text="Uses the template passphrase above.").grid(
            row=4, column=0, columnspan=3, sticky="w"
        )
        self.face_consent_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(face, text="Consent to local face template and results storage",
                        variable=self.face_consent_var).grid(row=1, column=0, columnspan=3, sticky="w")
        self.face_camera_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(face, text="Using a stationary, front-facing camera",
                        variable=self.face_camera_var).grid(row=2, column=0, columnspan=3, sticky="w")
        self.face_capture_btn = ttk.Button(face, text="Capture face", command=self.capture_face,
                                           state=tk.DISABLED)
        self.face_capture_btn.grid(row=3, column=0, columnspan=2, sticky="w")
        ttk.Button(face, text="View face results", command=self.show_face_history).grid(
            row=3, column=2, sticky="w"
        )

        video_frame = ttk.LabelFrame(self.root, text="Camera")
        video_frame.grid(row=0, column=1, rowspan=2, padx=8, pady=8)
        self.video_label = ttk.Label(video_frame)
        self.video_label.grid(row=0, column=0)

        status = ttk.LabelFrame(self.root, text="Status")
        status.grid(row=1, column=0, sticky="nsew", padx=8, pady=8)
        self.status_var = tk.StringVar(value="Enter your name and press Start test.")
        ttk.Label(status, textvariable=self.status_var, wraplength=280, justify="left").grid(row=0, column=0, sticky="w")

        results = ttk.LabelFrame(self.root, text="Last result")
        results.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=8, pady=8)
        self.results_var = tk.StringVar(value="No test run yet.")
        ttk.Label(results, textvariable=self.results_var, wraplength=560, justify="left").grid(row=0, column=0, sticky="w")

    # ---- Test lifecycle -----------------------------------------------------
    def start_test(self) -> None:
        name = self.name_var.get().strip()
        if not name:
            messagebox.showwarning("Name required", "Please enter a name before starting the test.")
            return

        self.profile = get_profile(self.mode_var.get())
        custom_otp = self.otp_var.get().strip()
        action = self.motion_action_var.get()
        face_action = self.face_action_var.get()
        if action not in ("otp", "enroll", "verify"):
            messagebox.showwarning("Invalid action", "Select an available test action.")
            return
        if face_action not in ("off", "enroll", "verify"):
            messagebox.showwarning("Invalid action", "Select an available face action.")
            return
        if face_action != "off":
            if action == "enroll":
                messagebox.showwarning("Separate enrollment", "Complete motion enrollment before using face mode.")
                return
            if not self.face_consent_var.get() or not self.face_camera_var.get():
                messagebox.showwarning("Face setup required", "Consent and a stationary front-facing camera are required.")
                return
            if len(self.passphrase_var.get()) < 8:
                messagebox.showwarning("Passphrase required", "Use a passphrase of at least 8 characters.")
                return
        if action != "otp":
            if not self.motion_consent_var.get():
                messagebox.showwarning("Consent required", "Consent is required for motion ID.")
                return
            if not custom_otp:
                messagebox.showwarning("OTP required", "Motion ID requires a fixed demo OTP for enrollment and verification.")
                return
            if len(self.passphrase_var.get()) < 8:
                messagebox.showwarning("Passphrase required", "Use a passphrase of at least 8 characters.")
                return
        expected_otp = custom_otp or generate_numeric_otp(
            self.profile.otp_length, self.profile.max_digit
        )
        try:
            validate_demo_otp(expected_otp, self.profile)
        except ValueError as exc:
            messagebox.showwarning("Invalid OTP", str(exc))
            return

        template = None
        face_template = None
        face_engine = None
        if action != "otp":
            try:
                if action == "enroll" and self.motion_store.exists(name, self.profile.mode.value):
                    if not messagebox.askyesno(
                        "Replace enrollment", "Replace the existing motion template for this participant and mode?"
                    ):
                        return
                if action == "verify":
                    template = self.motion_store.load(name, self.profile.mode.value, self.passphrase_var.get())
                    if not verify_otp(expected_otp, template.otp):
                        raise ValueError("The fixed demo OTP does not match this enrollment.")
            except (ValueError, sqlite3.Error) as exc:
                messagebox.showerror("Motion ID error", str(exc))
                return

        if face_action != "off":
            try:
                if face_action == "enroll" and self.face_store.exists(name, self.profile.mode.value):
                    self.face_store.load(name, self.profile.mode.value, self.passphrase_var.get())
                    if not messagebox.askyesno(
                        "Replace face enrollment", "Replace the existing face template for this participant and mode?"
                    ):
                        return
                if face_action == "verify":
                    face_template = self.face_store.load(name, self.profile.mode.value, self.passphrase_var.get())
                face_engine = FaceEngine()
                if face_template is not None and face_template.model_id != face_engine.model_id:
                    face_engine.close()
                    raise ValueError("This face template was created with a different model; re-enroll.")
            except (ValueError, RuntimeError, sqlite3.Error, OSError, cv2.error) as exc:
                messagebox.showerror("Face setup error", str(exc))
                return

        existing = self.store.lookup_participant(name)
        if existing is None:
            self.participant_label.config(text=f"New participant: {name}")
        else:
            self.participant_label.config(
                text=(f"Welcome back, {name}! Sessions so far: {existing.total_sessions} "
                      f"({existing.successful_sessions} successful). Last seen {existing.last_seen}.")
            )

        self.verifier = OTPVerifier(hashed_otp=template.otp if template else hash_otp(expected_otp))
        self.session = OTPEntrySession(profile=self.profile)

        self.cap = cv2.VideoCapture(self.camera_var.get())
        if not self.cap.isOpened():
            messagebox.showerror("Camera error", f"Could not open camera index {self.camera_var.get()}.")
            if face_engine is not None:
                face_engine.close()
            self.cap.release()
            self.cap = None
            return

        try:
            self.tracker = HandTracker(max_num_hands=self.profile.max_hands)
        except Exception as exc:  # noqa: BLE001 - surface any init failure to the user
            traceback.print_exc()
            messagebox.showerror("Hand tracker error", f"Failed to start MediaPipe Hands:\n{exc}")
            if face_engine is not None:
                face_engine.close()
            self.cap.release()
            self.cap = None
            return

        self.start_time = time.time()
        self.running = True
        self.current_name = name
        self.motion_action = action
        self.motion_frames = []
        self.motion_samples = []
        self.motion_template = template
        self.motion_passphrase = self.passphrase_var.get() if action == "enroll" else ""
        self.motion_waiting = False
        self.face_action = face_action
        self.face_engine = face_engine
        self.face_template = face_template
        self.face_passphrase = self.passphrase_var.get() if face_action == "enroll" else ""
        self.face_pending = False
        self.face_samples = []
        self.face_frame = None
        self.face_motion_match = None
        self.face_last_capture = -1
        self.start_btn.config(state=tk.DISABLED)
        self.reset_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL)
        self.demo_otp_var.set(f"Demo OTP: {expected_otp}" if not custom_otp else "")
        self.status_var.set(f"Camera {self.camera_var.get()} opened. Show your first digit.")
        self._tick()

    def reset_test(self) -> None:
        if self.session:
            self.session.reset()
        self.motion_frames = []
        self.motion_waiting = False
        self.face_pending = False
        self.face_samples = []
        self.face_frame = None
        self.face_capture_btn.config(state=tk.DISABLED)
        self.next_sample_btn.config(state=tk.DISABLED)
        self.start_time = time.time()
        self.status_var.set("Reset. Show your first digit.")

    def stop_camera(self) -> None:
        self.running = False
        self.demo_otp_var.set("")
        self.motion_frames = []
        self.motion_samples = []
        self.motion_template = None
        self.motion_passphrase = ""
        self.passphrase_var.set("")
        self.motion_consent_var.set(False)
        self.motion_waiting = False
        self.face_action = "off"
        self.face_pending = False
        self.face_frame = None
        self.face_samples = []
        if self.face_engine is not None:
            self.face_engine.close()
        self.face_engine = None
        self.face_template = None
        self.face_passphrase = ""
        self.face_consent_var.set(False)
        self.face_camera_var.set(False)
        self.face_capture_btn.config(state=tk.DISABLED)
        self.next_sample_btn.config(state=tk.DISABLED)
        if self.tracker:
            self.tracker.close()
            self.tracker = None
        if self.cap:
            self.cap.release()
            self.cap = None
        self.start_btn.config(state=tk.NORMAL)
        self.reset_btn.config(state=tk.DISABLED)
        self.stop_btn.config(state=tk.DISABLED)

    def _tick(self) -> None:
        if not self.running or self.cap is None or self.session is None or self.profile is None:
            return

        try:
            ok, frame = self.cap.read()
            if not ok or frame is None:
                self.face_frame = None
                self._camera_fail_count = getattr(self, "_camera_fail_count", 0) + 1
                self.status_var.set(f"Camera read failed ({self._camera_fail_count}x). Check that no "
                                     f"other app is using the camera and that camera access is allowed "
                                     f"for desktop apps in Windows privacy settings.")
                if self._camera_fail_count >= 100:
                    messagebox.showerror("Camera error",
                                         "No frames received after 100 attempts. Stopping camera.")
                    self.stop_camera()
                    return
                self.root.after(FRAME_INTERVAL_MS, self._tick)
                return
            self._camera_fail_count = 0

            frame = cv2.flip(frame, 1)
            if self.face_pending:
                self.face_frame = frame
                self.face_frame_time = time.monotonic()
                self.face_frame_number += 1
                self._render_frame(frame)
                self.root.after(FRAME_INTERVAL_MS, self._tick)
                return
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hands = self.tracker.process(rgb)

            if self.motion_waiting:
                self._render_frame(frame)
                self.root.after(FRAME_INTERVAL_MS, self._tick)
                return
            if self.motion_action != "otp" and (hands or self.motion_frames):
                if len(self.motion_frames) >= MAX_MOTION_FRAMES:
                    raise ValueError("Motion capture exceeded the frame limit. Please restart the attempt.")
                self.motion_frames.append((time.monotonic(), hands))

            digit = None
            if hands:
                hand_counts = [count_fingers(h.landmarks, h.handedness) for h in hands]
                digit = DEFAULT_SCHEME.digit_from_hands(hand_counts, self.profile)

            state = self.session.submit_reading(digit)
            self.status_var.set(
                f"Progress: {self.session.progress}  Code so far: {self.session.code or '-'}\n"
                f"State: {state.value}  Reading: {digit if digit is not None else '-'}"
            )
            self._render_frame(frame)
        except Exception as exc:  # noqa: BLE001 - never let a frame error silently freeze the UI
            traceback.print_exc()
            messagebox.showerror("Unexpected error", f"{type(exc).__name__}: {exc}\n\nSee console for details.")
            self.stop_camera()
            return

        if state == EntryState.COMPLETE:
            if self.motion_action == "otp":
                self._finish_attempt()
            else:
                try:
                    self._finish_motion_attempt()
                except (ValueError, sqlite3.Error) as exc:
                    messagebox.showerror("Motion ID error", str(exc))
                    self.stop_camera()
            return

        self.root.after(FRAME_INTERVAL_MS, self._tick)

    def _render_frame(self, frame_bgr) -> None:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        self._photo_image = ImageTk.PhotoImage(image=image)
        self.video_label.configure(image=self._photo_image)

    def next_motion_sample(self) -> None:
        if not self.running or not self.motion_waiting or self.session is None:
            return
        self.session.reset()
        self.motion_frames = []
        self.motion_waiting = False
        self.start_time = time.time()
        self.next_sample_btn.config(state=tk.DISABLED)
        self.status_var.set("Show the first digit for the next enrollment sample.")

    def _finish_motion_attempt(self) -> None:
        assert self.session is not None and self.verifier is not None
        assert self.start_time is not None and self.profile is not None
        duration = time.time() - self.start_time
        otp_ok = self.verifier.check(self.session.code)
        mode = self.profile.mode.value
        if not otp_ok:
            self.motion_store.record_event(
                self.current_name, mode, self.motion_action, False, None, None, None, duration
            )
            self.results_var.set("OTP mismatch; motion was not evaluated.")
            if self.verifier.locked_out:
                self.status_var.set("Locked out after too many failed attempts.")
                self.stop_camera()
            else:
                self.session.reset()
                self.motion_frames = []
                self.start_time = time.time()
                self.status_var.set(f"Incorrect code. Attempts remaining: {self.verifier.attempts_remaining}.")
                self.root.after(FRAME_INTERVAL_MS, self._tick)
            return

        embedding = embed_sequence(self.motion_frames)
        self.motion_frames = []
        if self.motion_action == "enroll":
            self.motion_samples.append(embedding)
            self.motion_store.record_event(
                self.current_name, mode, "enroll", True, None, None, None, duration
            )
            if len(self.motion_samples) < MOTION_SAMPLES_REQUIRED:
                self.verifier = OTPVerifier(hashed_otp=self.verifier.hashed_otp)
                self.motion_waiting = True
                self.next_sample_btn.config(state=tk.NORMAL)
                self.status_var.set(
                    f"Enrollment sample {len(self.motion_samples)}/{MOTION_SAMPLES_REQUIRED} captured. "
                    "Remove hands, then start the next sample."
                )
                self.root.after(FRAME_INTERVAL_MS, self._tick)
                return
            template = enroll(self.motion_samples)
            threshold = max(distance(template, sample) for sample in self.motion_samples) * 1.5 + 0.02
            self.motion_store.save(
                self.current_name, mode, self.motion_passphrase,
                StoredMotionTemplate(template, self.verifier.hashed_otp, threshold, len(self.motion_samples)),
            )
            self.results_var.set(f"Motion enrollment saved. Experimental threshold: {threshold:.4f}")
            self.status_var.set("Enrollment complete. Select Verify for a separate attempt.")
            self.stop_camera()
            return

        assert self.motion_template is not None
        score = distance(self.motion_template.embedding, embedding)
        matched = score <= self.motion_template.threshold
        self.motion_store.record_event(
            self.current_name, mode, "verify", True, score,
            self.motion_template.threshold, matched, duration,
        )
        self.results_var.set(
            f"OTP match; experimental motion {'MATCH' if matched else 'MISMATCH'}. "
            f"Distance {score:.4f}, threshold {self.motion_template.threshold:.4f}."
        )
        if matched and self.face_action != "off":
            self._begin_face_check(motion_match=True)
            return
        self.status_var.set("Motion test complete; this is not validated authentication.")
        self.stop_camera()

    def _finish_attempt(self) -> None:
        assert self.session is not None and self.verifier is not None
        assert self.start_time is not None and self.profile is not None

        duration = time.time() - self.start_time
        success = self.verifier.check(self.session.code)
        record = SessionRecord(
            participant_name=self.current_name,
            timestamp=utc_now_iso(),
            mode=self.profile.mode.value,
            success=success,
            duration_seconds=round(duration, 2),
            digits_entered=len(self.session.entered_digits),
            attempt_number=self.verifier.attempts_made,
        )
        stats = self.store.record_session(record)

        outcome = "MATCH" if success else "MISMATCH"
        result_outcome = "OTP MATCH (face check pending)" if success and self.face_action != "off" else outcome
        self.results_var.set(
            f"{result_outcome} for {record.participant_name} | mode={record.mode} | "
            f"time={record.duration_seconds}s | attempt #{record.attempt_number}\n"
            f"Lifetime: {stats.total_sessions} sessions, {stats.successful_sessions} successful "
            f"(first seen {stats.first_seen}, last seen {stats.last_seen})"
        )

        if success and self.face_action != "off":
            self._begin_face_check(motion_match=None)
        elif success or self.verifier.locked_out:
            reason = "Locked out after too many failed attempts." if self.verifier.locked_out else "Success!"
            self.status_var.set(f"Test complete: {outcome}. {reason}")
            self.stop_camera()
        else:
            self.session.reset()
            self.start_time = time.time()
            self.status_var.set(
                f"Incorrect code. Attempts remaining: {self.verifier.attempts_remaining}. Try again."
            )
            self.root.after(FRAME_INTERVAL_MS, self._tick)

    def _begin_face_check(self, motion_match: Optional[bool]) -> None:
        self.face_pending = True
        self.face_motion_match = motion_match
        self.face_frame = None
        self.face_frame_number = 0
        self.face_last_capture = -1
        self.face_capture_btn.config(state=tk.NORMAL)
        self.status_var.set(
            "Gesture check passed. Face the camera and press Capture face "
            "(three captures for enrollment)." if self.face_action == "enroll" else
            "Gesture check passed. Face the camera and press Capture face."
        )
        self.root.after(FRAME_INTERVAL_MS, self._tick)

    def capture_face(self) -> None:
        if not self.running or not self.face_pending or self.face_engine is None:
            return
        if (self.face_frame is None or time.monotonic() - self.face_frame_time > 1.0
                or self.face_last_capture == self.face_frame_number):
            messagebox.showwarning("Camera frame unavailable", "Wait for a new camera frame and try again.")
            return
        try:
            embedding = self.face_engine.extract(self.face_frame)
            self.face_last_capture = self.face_frame_number
            self.face_frame = None
            assert self.profile is not None and self.start_time is not None
            mode = self.profile.mode.value
            duration = time.time() - self.start_time
            if self.face_action == "enroll":
                self.face_samples.append(embedding)
                if len(self.face_samples) < FACE_SAMPLES_REQUIRED:
                    self.status_var.set(
                        f"Face sample {len(self.face_samples)}/{FACE_SAMPLES_REQUIRED}. "
                        "Slightly change position, then capture another frame."
                    )
                    return
                template = StoredFaceTemplate(
                    mean_embedding(self.face_samples), self.face_engine.model_id,
                    EXPERIMENTAL_COSINE_THRESHOLD, len(self.face_samples),
                )
                self.face_store.save(self.current_name, mode, self.face_passphrase, template)
                self.face_store.record_event(self.current_name, mode, "enroll", self.face_motion_match,
                                             None, None, None, duration, self.face_engine.model_id)
                self.results_var.set("Face enrollment saved. This is not validated authentication.")
                self.status_var.set("Enrollment complete. Select face Verify for a separate attempt.")
            else:
                assert self.face_template is not None
                score = compare_embeddings(self.face_template.embedding, embedding)
                matched = score >= self.face_template.threshold
                self.face_store.record_event(
                    self.current_name, mode, "verify", self.face_motion_match, score,
                    self.face_template.threshold, matched, duration, self.face_engine.model_id,
                )
                self.results_var.set(
                    f"Gesture passed; experimental face {'MATCH' if matched else 'MISMATCH'}. "
                    f"Similarity {score:.4f}, threshold {self.face_template.threshold:.4f}."
                )
                self.status_var.set("Face test complete; this is not validated authentication.")
            self.stop_camera()
        except FaceCaptureError as exc:
            self.face_frame = None
            messagebox.showwarning("Face capture", str(exc))
        except (ValueError, sqlite3.Error, RuntimeError, cv2.error) as exc:
            messagebox.showerror("Face check error", str(exc))
            self.stop_camera()

    def show_face_history(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("Recent face experiment results (up to 100)")
        columns = ("timestamp", "participant", "mode", "event", "motion", "similarity", "threshold", "face")
        tree = ttk.Treeview(window, columns=columns, show="headings")
        for column in columns:
            tree.heading(column, text=column.replace("_", " ").title())
            tree.column(column, width=120)
        for row in self.face_store.recent_events():
            tree.insert("", tk.END, values=row)
        tree.pack(fill=tk.BOTH, expand=True)

    def show_history(self) -> None:
        window = tk.Toplevel(self.root)
        window.title("Participant history")
        columns = ("name", "sessions", "successful", "first_seen", "last_seen")
        tree = ttk.Treeview(window, columns=columns, show="headings")
        for col, label in zip(columns, ("Name", "Sessions", "Successful", "First seen", "Last seen")):
            tree.heading(col, text=label)
            tree.column(col, width=140)
        for participant in self.store.all_participants():
            tree.insert("", tk.END, values=(
                participant.name, participant.total_sessions, participant.successful_sessions,
                participant.first_seen, participant.last_seen,
            ))
        tree.pack(fill=tk.BOTH, expand=True)

    def on_close(self) -> None:
        self.stop_camera()
        self.store.close()
        self.motion_store.close()
        self.face_store.close()
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    app = OtpDemoApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
