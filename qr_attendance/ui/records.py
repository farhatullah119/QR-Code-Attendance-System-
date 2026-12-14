import os
import tkinter as tk
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox, ttk

from .. import config, reports
from . import theme
from .dialogs import ManualMarkDialog
from .widgets import card, fill_table, label, make_table, page_header

ALL_CLASSES, ALL_STATUS = "All classes", "Any status"
STATUS_TAG = {"present": "success", "late": "warning", "excused": "info"}


def parse_day(text):
    """'' means no limit. Raises ValueError for anything else that is not YYYY-MM-DD."""
    text = text.strip()
    if not text:
        return None
    return datetime.strptime(text, "%Y-%m-%d").date().isoformat()


class RecordsView(tk.Frame):
    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        self.records = []
        page_header(self, "Attendance records", "Search, correct and export attendance.").pack(fill="x", pady=(0, 14))
        panel = card(self)
        panel.pack(fill="both", expand=True)

        filters = tk.Frame(panel, bg=p["card"])
        filters.pack(fill="x", padx=16, pady=(14, 6))
        today = date.today().isoformat()
        self.from_var, self.to_var = tk.StringVar(value=today), tk.StringVar(value=today)
        self.class_var, self.status_var = tk.StringVar(value=ALL_CLASSES), tk.StringVar(value=ALL_STATUS)
        self.search = tk.StringVar()
        label(filters, "From", "App.Small", fg="muted").pack(side="left")
        ttk.Entry(filters, textvariable=self.from_var, width=11).pack(side="left", padx=(4, 10))
        label(filters, "To", "App.Small", fg="muted").pack(side="left")
        ttk.Entry(filters, textvariable=self.to_var, width=11).pack(side="left", padx=(4, 10))
        self.class_box = ttk.Combobox(filters, textvariable=self.class_var, values=[ALL_CLASSES], state="readonly", width=14)
        self.class_box.pack(side="left", padx=4)
        ttk.Combobox(filters, textvariable=self.status_var, values=[ALL_STATUS, "present", "late", "excused"],
                     state="readonly", width=11).pack(side="left", padx=4)
        ttk.Entry(filters, textvariable=self.search, width=18).pack(side="left", padx=4)
        ttk.Button(filters, text="Apply", style="Primary.TButton", command=self.refresh).pack(side="left", padx=(8, 0))

        quick = tk.Frame(panel, bg=p["card"])
        quick.pack(fill="x", padx=16, pady=(0, 8))
        for text, days in [("Today", 0), ("Last 7 days", 6), ("Last 30 days", 29)]:
            ttk.Button(quick, text=text, command=lambda d=days: self.set_range(d)).pack(side="left", padx=(0, 6))
        ttk.Button(quick, text="All time", command=lambda: self.set_range(None)).pack(side="left", padx=(0, 6))
        self.count = label(quick, "", "App.Small", fg="muted")
        self.count.pack(side="left", padx=10)
        ttk.Button(quick, text="Export CSV", command=self.export).pack(side="right")
        ttk.Button(quick, text="Delete selected", style="Danger.TButton", command=self.delete).pack(side="right", padx=8)
        ttk.Button(quick, text="Mark manually", command=self.mark).pack(side="right")

        frame, self.tree = make_table(panel, [("date", "Date", 100, "w"), ("time", "Time", 80, "w"),
                                              ("admission", "Admission no.", 120, "w"), ("name", "Student", 220, "w"),
                                              ("class", "Class", 80, "w"), ("status", "Status", 90, "w"),
                                              ("method", "How", 80, "w"), ("note", "Note", 200, "w")], 12)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))
        for entry in filters.winfo_children():
            if isinstance(entry, ttk.Entry):
                entry.bind("<Return>", lambda _e: self.refresh())

    def set_range(self, days_back):
        if days_back is None:
            self.from_var.set("")
            self.to_var.set("")
        else:
            end = date.today()
            self.from_var.set((end - timedelta(days=days_back)).isoformat())
            self.to_var.set(end.isoformat())
        self.refresh()

    def refresh(self):
        db = self.app.db
        classes = db.classes()
        self.class_box.configure(values=[ALL_CLASSES] + classes)
        if self.class_var.get() not in [ALL_CLASSES] + classes:
            self.class_var.set(ALL_CLASSES)
        try:
            date_from, date_to = parse_day(self.from_var.get()), parse_day(self.to_var.get())
        except ValueError:
            self.app.notify("Dates must look like 2026-03-10, or be left empty.", "warning")
            return
        class_name = None if self.class_var.get() == ALL_CLASSES else self.class_var.get()
        status = None if self.status_var.get() == ALL_STATUS else self.status_var.get()
        self.records = db.get_attendance(date_from, date_to, class_name, status, self.search.get().strip())
        fill_table(self.tree, [(r.id, (r.date, r.time, r.admission_number, r.name, r.class_name,
                                       r.status.title(), r.method, r.note)) for r in self.records],
                   lambda v: STATUS_TAG.get(v[5].lower()))
        self.count.configure(text=f"{len(self.records)} records")

    def mark(self):
        if ManualMarkDialog(self, self.app.db).show():
            self.refresh()
            self.app.notify("Attendance saved.", "success")

    def delete(self):
        selection = self.tree.selection()
        if not selection:
            self.app.notify("Select a record first.", "warning")
            return
        if messagebox.askyesno("Delete record", "Delete the selected attendance record?", parent=self):
            self.app.db.delete_record(int(selection[0]))
            self.refresh()

    def export(self):
        if not self.records:
            self.app.notify("There are no records to export.", "warning")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile="attendance_records.csv",
                                            initialdir=config.ensure_dir(config.export_dir()),
                                            filetypes=[("CSV file", "*.csv")])
        if path:
            reports.export_records(self.records, path)
            self.app.notify(f"Exported {len(self.records)} records to {os.path.basename(path)}", "success")
