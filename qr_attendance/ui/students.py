import os
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .. import config, qrcodes, reports
from ..database import ValidationError
from . import theme
from .dialogs import CardDialog, ManualMarkDialog, StudentDialog
from .system import open_path
from .widgets import card, fill_table, label, make_table, page_header

ALL = "All classes"


class StudentsView(tk.Frame):
    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        page_header(self, "Students", "Register students and print their QR ID cards.").pack(fill="x", pady=(0, 14))

        panel = card(self)
        panel.pack(fill="both", expand=True)

        top = tk.Frame(panel, bg=p["card"])
        top.pack(fill="x", padx=16, pady=(14, 8))
        self.search = tk.StringVar()
        self.class_var = tk.StringVar(value=ALL)
        entry = ttk.Entry(top, textvariable=self.search, width=28)
        entry.pack(side="left")
        self.search.trace_add("write", lambda *_: self.refresh())
        self.class_box = ttk.Combobox(top, textvariable=self.class_var, values=[ALL], state="readonly", width=16)
        self.class_box.pack(side="left", padx=8)
        self.class_box.bind("<<ComboboxSelected>>", lambda _e: self.refresh())
        self.count = label(top, "", "App.Small", fg="muted")
        self.count.pack(side="left", padx=8)
        ttk.Button(top, text="Add student", style="Primary.TButton", command=self.add).pack(side="right")

        actions = tk.Frame(panel, bg=p["card"])
        actions.pack(fill="x", padx=16, pady=(0, 10))
        for text, command in [("Edit", self.edit), ("ID card / QR", self.show_card), ("Mark attendance", self.mark),
                              ("Delete", self.delete)]:
            style = "Danger.TButton" if text == "Delete" else "TButton"
            ttk.Button(actions, text=text, style=style, command=command).pack(side="left", padx=(0, 8))
        for text, command in [("Print all cards (PDF)", self.print_cards), ("Save all QR images", self.save_all_qr),
                              ("Import CSV", self.import_csv), ("Export CSV", self.export_csv)]:
            ttk.Button(actions, text=text, command=command).pack(side="right", padx=(8, 0))

        frame, self.tree = make_table(panel, [("admission", "Admission no.", 140, "w"), ("name", "Name", 260, "w"),
                                              ("class", "Class", 100, "w"), ("email", "Email", 220, "w"),
                                              ("phone", "Phone", 130, "w")], 12)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        self.tree.bind("<Double-1>", lambda _e: self.edit())

    # -------------------------------------------------------------- helpers
    def _class_filter(self):
        value = self.class_var.get()
        return None if value == ALL else value

    def _visible(self):
        return self.app.db.get_students(self.search.get().strip(), self._class_filter())

    def _selected(self):
        selection = self.tree.selection()
        if not selection:
            self.app.notify("Select a student in the table first.", "warning")
            return None
        return self.app.db.find_student(selection[0])

    def refresh(self):
        db = self.app.db
        classes = db.classes()
        self.class_box.configure(values=[ALL] + classes)
        if self.class_var.get() not in [ALL] + classes:
            self.class_var.set(ALL)
        students = self._visible()
        fill_table(self.tree, [(s.admission_number, (s.admission_number, s.name, s.class_name, s.email, s.phone))
                               for s in students])
        self.count.configure(text=f"{len(students)} shown")

    # -------------------------------------------------------------- actions
    def add(self):
        if StudentDialog(self, self.app.db).show():
            self.refresh()
            self.app.notify("Student registered. Open ID card / QR to print their code.", "success")

    def edit(self):
        student = self._selected()
        if student and StudentDialog(self, self.app.db, student).show():
            self.refresh()
            self.app.notify("Student updated.", "success")

    def show_card(self):
        student = self._selected()
        if student:
            CardDialog(self, self.app.db, student).show()

    def mark(self):
        student = self._selected()
        if student and ManualMarkDialog(self, self.app.db, student.admission_number).show():
            self.app.notify("Attendance saved.", "success")

    def delete(self):
        student = self._selected()
        if not student:
            return
        if messagebox.askyesno("Delete student",
                               f"Delete {student.name} and all of their attendance records?\nThis cannot be undone.",
                               icon="warning", parent=self):
            self.app.db.delete_student(student.admission_number)
            self.refresh()
            self.app.notify("Student deleted.", "info")

    def print_cards(self):
        students = self._visible()
        if not students:
            self.app.notify("There are no students to print.", "warning")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".pdf", initialfile="id-cards.pdf",
                                            initialdir=config.ensure_dir(config.export_dir()),
                                            filetypes=[("PDF document", "*.pdf")])
        if not path:
            return
        try:
            qrcodes.save_card_sheet(self.app.db, students, path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not create PDF", str(error), parent=self)
            return
        self.app.notify(f"Saved {len(students)} ID cards.", "success")
        open_path(path)

    def save_all_qr(self):
        students = self._visible()
        if not students:
            self.app.notify("There are no students.", "warning")
            return
        folder = config.ensure_dir(config.qr_dir())
        for student in students:
            qrcodes.save_student_qr(self.app.db, student, folder)
        self.app.notify(f"Saved {len(students)} QR images to {folder}", "success")
        open_path(folder)

    def import_csv(self):
        path = filedialog.askopenfilename(parent=self, filetypes=[("CSV files", "*.csv"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8-sig") as handle:
                result = self.app.db.import_students(handle.read())
        except (OSError, UnicodeDecodeError, ValidationError) as error:
            messagebox.showerror("Import failed", str(error), parent=self)
            return
        self.refresh()
        text = f"Added {result.added} students."
        if result.skipped:
            lines = "\n".join(f"Line {n}: {why}" for n, why in result.skipped[:8])
            more = f"\n...and {len(result.skipped) - 8} more" if len(result.skipped) > 8 else ""
            text += f"\n\nSkipped {len(result.skipped)}:\n{lines}{more}"
        messagebox.showinfo("Import finished", text, parent=self)

    def export_csv(self):
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile="students.csv",
                                            initialdir=config.ensure_dir(config.export_dir()),
                                            filetypes=[("CSV file", "*.csv")])
        if path:
            reports.export_students(self._visible(), path)
            self.app.notify(f"Exported to {os.path.basename(path)}", "success")
