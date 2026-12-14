import queue
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, ttk

import cv2
import numpy as np
from PIL import Image, ImageTk

from .. import scanning
from . import theme
from .system import beep
from .widgets import card, label, make_table, page_header

IDLE_TEXT = "Show a QR code to the camera"


class ScannerView(tk.Frame):
    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        self.processor = scanning.ScanProcessor(app.db)
        self.worker = None
        self.photo = None
        self._tick_job = None
        self._reset_job = None
        self._events = 0

        page_header(self, "Scan attendance", "Hold each student's QR card up to the camera.").pack(fill="x", pady=(0, 14))
        body = tk.Frame(self, bg=p["bg"])
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=3)
        body.columnconfigure(1, weight=2)
        body.rowconfigure(0, weight=1)

        left = card(body)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        # The box has a fixed request, so the picture inside can never change the layout.
        self.preview_box = tk.Frame(left, bg="#0b1220", width=10, height=10)
        self.preview_box.pack_propagate(False)
        self.preview_box.pack(fill="both", expand=True, padx=14, pady=14)
        self.preview = tk.Label(self.preview_box, bg="#0b1220", fg="#8fa3c4", font="App.Body",
                                text="Camera is off.\nPress Start camera.")
        self.preview.place(relx=0, rely=0, relwidth=1, relheight=1)
        controls = tk.Frame(left, bg=p["card"])
        controls.pack(fill="x", padx=14, pady=(0, 14))
        self.start_button = ttk.Button(controls, text="Start camera", style="Success.TButton", command=self.start)
        self.start_button.pack(side="left")
        self.stop_button = ttk.Button(controls, text="Stop", command=self.stop, state="disabled")
        self.stop_button.pack(side="left", padx=8)
        ttk.Button(controls, text="Scan from image file...", command=self.scan_file).pack(side="right")

        right = tk.Frame(body, bg=p["bg"])
        right.grid(row=0, column=1, sticky="nsew")
        right.rowconfigure(2, weight=1)
        right.columnconfigure(0, weight=1)

        self.banner = tk.Label(right, text=IDLE_TEXT, font="App.Banner", wraplength=330, justify="center",
                               bg=p["info_bg"], fg=p["info"], pady=26)
        self.banner.grid(row=0, column=0, sticky="ew")

        manual = card(right)
        manual.grid(row=1, column=0, sticky="ew", pady=12)
        label(manual, "Manual check-in", "App.Bold").pack(anchor="w", padx=14, pady=(12, 2))
        label(manual, "Type an admission number, or use a handheld scanner here.", "App.Small", fg="muted").pack(
            anchor="w", padx=14)
        row = tk.Frame(manual, bg=p["card"])
        row.pack(fill="x", padx=14, pady=(8, 14))
        self.manual_var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.manual_var)
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda _e: self.manual())
        ttk.Button(row, text="Mark", style="Primary.TButton", command=self.manual).pack(side="left", padx=(8, 0))

        recent = card(right)
        recent.grid(row=2, column=0, sticky="nsew")
        label(recent, "This session", "App.Bold").pack(anchor="w", padx=14, pady=(12, 4))
        frame, self.log = make_table(recent, [("time", "Time", 70, "w"), ("message", "Result", 260, "w")], 6)
        frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    # --------------------------------------------------------------- camera
    def start(self):
        if self.worker is not None:
            return
        self.processor = scanning.ScanProcessor(self.app.db)
        self.worker = scanning.CameraWorker(self.app.db.get_int("camera_index"))
        self.worker.start()
        self.start_button.state(["disabled"])
        self.stop_button.state(["!disabled"])
        self.preview.configure(text="Starting camera...")
        self._tick()

    def stop(self):
        if self._tick_job is not None:
            self.after_cancel(self._tick_job)
            self._tick_job = None
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.start_button.state(["!disabled"])
        self.stop_button.state(["disabled"])
        self.photo = None
        self.preview.configure(image="", text="Camera is off.\nPress Start camera.")

    def on_hide(self):
        self.stop()

    def _tick(self):
        worker = self.worker
        if worker is None:
            return
        if worker.error:
            message = worker.error
            self.stop()
            self.show_banner(message, "danger")
            return
        frame, detections = worker.latest()
        if frame is not None:
            colour = (80, 200, 80) if detections else (255, 255, 255)
            self._draw(scanning.annotate(frame, detections, colour))
        try:
            while True:
                event = self.processor.handle(worker.codes.get_nowait())
                if event:
                    self.report(event)
        except queue.Empty:
            pass
        self._tick_job = self.after(40, self._tick)

    def _draw(self, frame):
        h, w = frame.shape[:2]
        scale = min(self.preview_box.winfo_width() / w, self.preview_box.winfo_height() / h)
        if scale <= 0:
            scale = 0.5
        size = (max(1, int(w * scale)), max(1, int(h * scale)))
        image = Image.fromarray(cv2.cvtColor(cv2.resize(frame, size), cv2.COLOR_BGR2RGB))
        self.photo = ImageTk.PhotoImage(image)
        self.preview.configure(image=self.photo, text="")       # type: ignore[arg-type]

    # -------------------------------------------------------------- results
    def show_banner(self, text, kind):
        p = theme.palette()
        self.banner.configure(text=text, bg=p[kind + "_bg"], fg=p[kind])
        if self._reset_job is not None:
            self.after_cancel(self._reset_job)
        self._reset_job = self.after(4000, lambda: self.show_banner(IDLE_TEXT, "info"))

    def report(self, event):
        if event.ok:
            kind = "warning" if event.status == "late" else "success"
            text = f"{event.student.name}\n{event.status.title()} at {event.time}"
        elif event.kind == "duplicate":
            kind, text = "info", f"{event.student.name}\nAlready marked at {event.time}"
        else:
            kind, text = "danger", event.message
        self.show_banner(text, kind)
        if self.app.db.get_setting("sound") == "1":
            beep(self.app.root, event.ok or event.kind == "duplicate")
        self._events += 1
        row = (str(self._events), (datetime.now().strftime("%H:%M:%S"), event.message))
        self.log.insert("", 0, iid=row[0], values=row[1], tags=(kind,))
        self.app.data_changed()

    def manual(self):
        event = self.processor.handle_manual(self.manual_var.get())
        if event:
            self.manual_var.set("")
            self.report(event)

    def scan_file(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("Images", "*.png *.jpg *.jpeg *.bmp"), ("All", "*.*")])
        if not path:
            return
        try:
            frame = cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)
        except OSError:
            frame = None
        if frame is None:
            self.show_banner("That file is not a readable image.", "danger")
            return
        found = scanning.decode_frame(frame)
        if not found:
            self.show_banner("No QR code found in that image.", "warning")
            return
        for item in found:
            event = self.processor.handle(item.text)
            if event:
                self.report(event)

    def refresh(self):
        pass
