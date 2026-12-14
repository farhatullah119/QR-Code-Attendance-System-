"""QR detection and scan handling. Camera code is isolated in CameraWorker."""
import queue
import sys
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np

from . import security


@dataclass
class Detected:
    text: str
    points: np.ndarray


@dataclass
class ScanEvent:
    ok: bool
    kind: str          # marked | duplicate | unknown | forged | format
    message: str
    student: object = None
    status: str = ""
    time: str = ""


def make_detector():
    # The ArUco-based detector is more tolerant of tilt and blur when OpenCV has it.
    if hasattr(cv2, "QRCodeDetectorAruco"):
        return cv2.QRCodeDetectorAruco()
    return cv2.QRCodeDetector()


def decode_frame(frame, detector=None):
    """Return every QR code readable in a BGR frame."""
    detector = detector or make_detector()
    found = []
    try:
        ok, texts, points, _ = detector.detectAndDecodeMulti(frame)
        if ok and texts is not None:
            found = [Detected(t, np.asarray(p).astype(int)) for t, p in zip(texts, points) if t]
    except cv2.error:
        found = []
    if not found:
        try:
            text, points, _ = detector.detectAndDecode(frame)
            if text and points is not None:
                found = [Detected(text, np.asarray(points).reshape(-1, 2).astype(int))]
        except cv2.error:
            pass
    return found


def annotate(frame, detections, colour=(80, 200, 80)):
    for d in detections:
        pts = d.points.reshape(-1, 1, 2).astype(np.int32)
        cv2.polylines(frame, [pts], True, colour, 3)
    return frame


class ScanProcessor:
    """Turns raw QR text into attendance, ignoring the same code repeated in quick succession."""

    def __init__(self, db, clock=time.monotonic):
        self.db = db
        self._clock = clock
        self._last = {}

    def handle(self, raw, now=None):
        """Return a ScanEvent, or None if this code was just handled (cooldown)."""
        cooldown = self.db.get_int("cooldown_seconds")
        t = self._clock()
        last = self._last.get(raw)
        if last is not None and t - last < cooldown:
            return None
        self._last[raw] = t
        if len(self._last) > 500:
            self._last = {k: v for k, v in self._last.items() if t - v < cooldown}
        try:
            parsed = security.parse(raw, self.db.secret(), self.db.get_setting("accept_legacy") == "1")
        except security.InvalidCode as error:
            return ScanEvent(False, error.reason, str(error))
        result = self.db.mark_attendance(parsed.admission_number, when=now, method="qr")
        return ScanEvent(result.ok, result.code, result.message, result.student, result.status, result.time)

    def handle_manual(self, text, now=None):
        """Typed entry (or a keyboard-style handheld scanner). Accepts a plain admission number or a code."""
        text = (text or "").strip()
        if not text:
            return None
        if text.startswith(security.PREFIX + ":"):
            return self.handle(text, now)
        result = self.db.mark_attendance(text, when=now, method="manual")
        return ScanEvent(result.ok, result.code, result.message, result.student, result.status, result.time)


class CameraWorker(threading.Thread):
    """Reads the webcam and decodes codes off the UI thread.

    The UI polls `latest()` for a frame to draw and `codes` for newly seen text.
    """

    def __init__(self, index=0):
        super().__init__(daemon=True)
        self.index = index
        self.codes = queue.Queue()
        self.error = None
        self.running = False
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._frame = None
        self._detections = []

    def run(self):
        backend = cv2.CAP_DSHOW if sys.platform.startswith("win") else cv2.CAP_ANY
        cap = cv2.VideoCapture(self.index, backend)
        if not cap.isOpened():
            self.error = "Could not open the camera. Check that it is connected and not used by another app."
            return
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        detector = make_detector()
        self.running = True
        count = 0
        try:
            while not self._stop_event.is_set():
                ok, frame = cap.read()
                if not ok:
                    self.error = "The camera stopped sending pictures."
                    break
                count += 1
                detections = decode_frame(frame, detector) if count % 2 == 0 else None
                with self._lock:
                    self._frame = frame
                    if detections is not None:
                        self._detections = detections
                for d in detections or []:
                    self.codes.put(d.text)
        finally:
            cap.release()
            self.running = False

    def latest(self):
        with self._lock:
            return (None if self._frame is None else self._frame.copy()), list(self._detections)

    def stop(self):
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=2)
