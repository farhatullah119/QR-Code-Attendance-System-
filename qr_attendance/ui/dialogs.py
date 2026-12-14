"""Pop-up windows: add/edit student, ID card preview, manual attendance."""
import tkinter as tk
from datetime import date, datetime
from tkinter import filedialog, ttk

from PIL import ImageTk

from .. import config, qrcodes
from ..database import STATUSES, DuplicateError, ValidationError
from . import theme
from .widgets import Dialog, button_row


def _heading(parent, text):
    p = theme.palette()
    tk.Label(parent, text=text, font="App.Heading", bg=p["card"], fg=p["text"]).grid(
        row=0, column=0, columnspan=2, sticky="w", pady=(0, 14))


def _field_label(parent, row, text):
    p = theme.palette()
    tk.Label(parent, text=text, font="App.Small", bg=p["card"], fg=p["muted"]).grid(
        row=row, column=0, sticky="w", padx=(0, 16), pady=6)


class StudentDialog(Dialog):
    def __init__(self, parent, db, student=None):
        super().__init__(parent, "Edit student" if student else "Add student")
        self.db, self.student = db, student
        p = theme.palette()
        form = tk.Frame(self.body, bg=p["card"])
        form.pack()
        _heading(form, "Edit student" if student else "Register a student")
        self.vars = {key: tk.StringVar(value=getattr(student, key, "") if student else "")
                     for key in ("admission_number", "name", "class_name", "email", "phone")}
        rows = [("admission_number", "Admission number"), ("name", "Full name"), ("class_name", "Class"),
                ("email", "Email (optional)"), ("phone", "Phone (optional)")]
        first = None
        for i, (key, text) in enumerate(rows, start=1):
            _field_label(form, i, text)
            if key == "class_name":
                widget = ttk.Combobox(form, textvariable=self.vars[key], values=db.classes(), width=32)
            else:
                widget = ttk.Entry(form, textvariable=self.vars[key], width=34)
            widget.grid(row=i, column=1, pady=6, sticky="ew")
            if key == "admission_number" and student:
                widget.state(["disabled"])
            elif first is None:
                first = widget
        self.error = tk.Label(form, text="", fg=p["danger"], bg=p["card"], wraplength=360, justify="left")
        self.error.grid(row=len(rows) + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        actions = button_row(form, [("Save", "Primary.TButton", self.save), ("Cancel", "TButton", self.destroy)])
        actions.grid(row=len(rows) + 2, column=0, columnspan=2, sticky="e", pady=(16, 0))
        self.bind("<Return>", lambda _e: self.save())
        if first is not None:
            first.focus_set()

    def save(self):
        v = {k: var.get() for k, var in self.vars.items()}
        try:
            if self.student:
                self.db.update_student(self.student.admission_number, v["name"], v["class_name"],
                                       v["email"], v["phone"])
            else:
                self.db.add_student(v["admission_number"], v["name"], v["class_name"], v["email"], v["phone"])
        except (ValidationError, DuplicateError) as error:
            self.error.configure(text=str(error))
            return
        self.finish(True)


class CardDialog(Dialog):
    """Shows the ID card, with the signed QR code, and lets the user save it."""

    def __init__(self, parent, db, student):
        super().__init__(parent, f"ID card - {student.name}")
        self.db, self.student = db, student
        self.token = db.token_for(student.admission_number)
        self.card = qrcodes.make_card(student, self.token, db.get_setting("school_name"), (800, 500))
        self.photo = ImageTk.PhotoImage(self.card.resize((560, 350)))
        p = theme.palette()
        tk.Label(self.body, image=self.photo, bg=p["card"], bd=1, relief="solid").pack()   # type: ignore[arg-type]
        tk.Label(self.body, text="Print this card or share it with the student. The code is signed, so it only works with this system.",
                 font="App.Small", fg=p["muted"], bg=p["card"], wraplength=540, justify="left").pack(anchor="w", pady=(10, 14))
        button_row(self.body, [("Save card (PNG)", "Primary.TButton", self.save_card),
                               ("Save QR only", "TButton", self.save_qr),
                               ("Close", "TButton", self.destroy)]).pack(anchor="e")

    def _ask(self, suffix):
        initial = qrcodes.safe_filename(self.student.admission_number) + suffix
        return filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=initial,
                                            initialdir=config.ensure_dir(config.qr_dir()),
                                            filetypes=[("PNG image", "*.png")])

    def save_card(self):
        path = self._ask("-card.png")
        if path:
            self.card.save(path)

    def save_qr(self):
        path = self._ask(".png")
        if path:
            qrcodes.render_qr(self.token, box=14).save(path)


class ManualMarkDialog(Dialog):
    """Record or correct attendance by hand, for example an excused absence."""

    def __init__(self, parent, db, admission_number=None):
        super().__init__(parent, "Mark attendance manually")
        self.db = db
        p = theme.palette()
        form = tk.Frame(self.body, bg=p["card"])
        form.pack()
        _heading(form, "Mark attendance")
        students = db.get_students()
        self.labels = {f"{s.name}  ({s.admission_number})": s.admission_number for s in students}
        self.student_var = tk.StringVar()
        self.date_var = tk.StringVar(value=date.today().isoformat())
        self.status_var = tk.StringVar(value="present")
        self.note_var = tk.StringVar()
        if admission_number:
            for text, adm in self.labels.items():
                if adm == admission_number:
                    self.student_var.set(text)
        _field_label(form, 1, "Student")
        ttk.Combobox(form, textvariable=self.student_var, values=list(self.labels), width=38,
                     state="readonly").grid(row=1, column=1, pady=6)
        _field_label(form, 2, "Date (YYYY-MM-DD)")
        ttk.Entry(form, textvariable=self.date_var, width=40).grid(row=2, column=1, pady=6, sticky="ew")
        _field_label(form, 3, "Status")
        ttk.Combobox(form, textvariable=self.status_var, values=list(STATUSES), width=38,
                     state="readonly").grid(row=3, column=1, pady=6)
        _field_label(form, 4, "Note (optional)")
        ttk.Entry(form, textvariable=self.note_var, width=40).grid(row=4, column=1, pady=6, sticky="ew")
        self.error = tk.Label(form, text="", fg=p["danger"], bg=p["card"], wraplength=380, justify="left")
        self.error.grid(row=5, column=0, columnspan=2, sticky="w")
        button_row(form, [("Save", "Primary.TButton", self.save), ("Cancel", "TButton", self.destroy)]).grid(
            row=6, column=0, columnspan=2, sticky="e", pady=(14, 0))

    def save(self):
        admission = self.labels.get(self.student_var.get())
        if not admission:
            self.error.configure(text="Choose a student.")
            return
        try:
            day = datetime.strptime(self.date_var.get().strip(), "%Y-%m-%d").date().isoformat()
        except ValueError:
            self.error.configure(text="Date must look like 2026-03-10.")
            return
        try:
            self.db.set_status(admission, day, self.status_var.get(), self.note_var.get().strip()[:200])
        except ValidationError as error:
            self.error.configure(text=str(error))
            return
        self.finish(True)
