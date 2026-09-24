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
import tkinter as tk
import traceback
from tkinter import messagebox, ttk
from typing import Optional

import cv2
from PIL import Image, ImageTk

from .counting_scheme import DEFAULT_SCHEME
from .finger_counter import count_fingers
from .hand_tracking import HandTracker
from .modes import Mode, ModeProfile, get_profile
from .otp_session import EntryState, OTPEntrySession, OTPVerifier
from .results_store import ResultsStore, SessionRecord, utc_now_iso
from .security import generate_numeric_otp, hash_otp

FRAME_INTERVAL_MS = 20


class OtpDemoApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("Biometric Motion OTP - Demo")
        self.store = ResultsStore()

        self.cap: Optional[cv2.VideoCapture] = None
        self.tracker: Optional[HandTracker] = None
        self.session: Optional[OTPEntrySession] = None
        self.verifier: Optional[OTPVerifier] = None
        self.profile: Optional[ModeProfile] = None
        self.start_time: Optional[float] = None
        self.running = False
        self.current_name = ""
        self._photo_image = None  # must keep a reference or Tkinter garbage-collects it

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

        existing = self.store.lookup_participant(name)
        if existing is None:
            self.participant_label.config(text=f"New participant: {name}")
        else:
            self.participant_label.config(
                text=(f"Welcome back, {name}! Sessions so far: {existing.total_sessions} "
                      f"({existing.successful_sessions} successful). Last seen {existing.last_seen}.")
            )

        self.profile = get_profile(self.mode_var.get())
        expected_otp = self.otp_var.get().strip() or generate_numeric_otp(self.profile.otp_length)
        if not self.otp_var.get().strip():
            self.status_var.set(f"Generated OTP to enter with gestures: {expected_otp}")
        self.verifier = OTPVerifier(hashed_otp=hash_otp(expected_otp))
        self.session = OTPEntrySession(profile=self.profile)

        self.cap = cv2.VideoCapture(self.camera_var.get())
        if not self.cap.isOpened():
            messagebox.showerror("Camera error", f"Could not open camera index {self.camera_var.get()}.")
            self.cap = None
            return

        try:
            self.tracker = HandTracker(max_num_hands=self.profile.max_hands)
        except Exception as exc:  # noqa: BLE001 - surface any init failure to the user
            traceback.print_exc()
            messagebox.showerror("Hand tracker error", f"Failed to start MediaPipe Hands:\n{exc}")
            self.cap.release()
            self.cap = None
            return

        self.start_time = time.time()
        self.running = True
        self.current_name = name
        self.start_btn.config(state=tk.DISABLED)
        self.reset_btn.config(state=tk.NORMAL)
        self.stop_btn.config(state=tk.NORMAL)
        self.status_var.set(f"Camera {self.camera_var.get()} opened. Show your first digit.")
        self._tick()

    def reset_test(self) -> None:
        if self.session:
            self.session.reset()
        self.start_time = time.time()
        self.status_var.set("Reset. Show your first digit.")

    def stop_camera(self) -> None:
        self.running = False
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
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            hands = self.tracker.process(rgb)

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
            self._finish_attempt()
            return

        self.root.after(FRAME_INTERVAL_MS, self._tick)

    def _render_frame(self, frame_bgr) -> None:
        rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        image = Image.fromarray(rgb)
        self._photo_image = ImageTk.PhotoImage(image=image)
        self.video_label.configure(image=self._photo_image)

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
        self.results_var.set(
            f"{outcome} for {record.participant_name} | mode={record.mode} | "
            f"time={record.duration_seconds}s | attempt #{record.attempt_number}\n"
            f"Lifetime: {stats.total_sessions} sessions, {stats.successful_sessions} successful "
            f"(first seen {stats.first_seen}, last seen {stats.last_seen})"
        )

        if success or self.verifier.locked_out:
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
        self.root.destroy()


def main() -> int:
    root = tk.Tk()
    app = OtpDemoApp(root)
    root.protocol("WM_DELETE_WINDOW", app.on_close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
