import os
import tkinter as tk
from datetime import date
from tkinter import filedialog, ttk

from .. import config, reports
from . import theme
from .records import ALL_CLASSES, parse_day
from .widgets import card, fill_table, label, make_table, page_header

LOW_ATTENDANCE = 75.0


class ReportsView(tk.Frame):
    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        self.rows = []
        page_header(self, "Reports", "Attendance percentage for every student over a period.").pack(fill="x", pady=(0, 14))
        panel = card(self)
        panel.pack(fill="both", expand=True)

        bar = tk.Frame(panel, bg=p["card"])
        bar.pack(fill="x", padx=16, pady=(14, 6))
        today = date.today()
        self.from_var = tk.StringVar(value=today.replace(day=1).isoformat())
        self.to_var = tk.StringVar(value=today.isoformat())
        self.class_var = tk.StringVar(value=ALL_CLASSES)
        label(bar, "From", "App.Small", fg="muted").pack(side="left")
        ttk.Entry(bar, textvariable=self.from_var, width=11).pack(side="left", padx=(4, 10))
        label(bar, "To", "App.Small", fg="muted").pack(side="left")
        ttk.Entry(bar, textvariable=self.to_var, width=11).pack(side="left", padx=(4, 10))
        self.class_box = ttk.Combobox(bar, textvariable=self.class_var, values=[ALL_CLASSES], state="readonly", width=14)
        self.class_box.pack(side="left", padx=4)
        ttk.Button(bar, text="Create report", style="Primary.TButton", command=self.refresh).pack(side="left", padx=8)
        ttk.Button(bar, text="Export CSV", command=self.export).pack(side="right")

        self.summary = label(panel, "", "App.Small", fg="muted")
        self.summary.pack(anchor="w", padx=18, pady=(2, 8))

        frame, self.tree = make_table(panel, [("admission", "Admission no.", 120, "w"), ("name", "Student", 220, "w"),
                                              ("class", "Class", 80, "w"), ("days", "Days", 60, "e"),
                                              ("present", "Present", 70, "e"), ("late", "Late", 60, "e"),
                                              ("excused", "Excused", 70, "e"), ("absent", "Absent", 70, "e"),
                                              ("percent", "Attendance", 90, "e")], 12)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    def refresh(self):
        db = self.app.db
        classes = db.classes()
        self.class_box.configure(values=[ALL_CLASSES] + classes)
        if self.class_var.get() not in [ALL_CLASSES] + classes:
            self.class_var.set(ALL_CLASSES)
        try:
            date_from = parse_day(self.from_var.get()) or "0000-01-01"
            date_to = parse_day(self.to_var.get()) or "9999-12-31"
        except ValueError:
            self.app.notify("Dates must look like 2026-03-10.", "warning")
            return
        class_name = None if self.class_var.get() == ALL_CLASSES else self.class_var.get()
        self.rows = db.student_report(date_from, date_to, class_name)

        def fmt(r):
            pct = "-" if r["percent"] is None else f"{r['percent']:g}%"
            return (r["admission_number"], r["name"], r["class_name"], r["days"], r["present"], r["late"],
                    r["excused"], r["absent"], pct)
        fill_table(self.tree, [(r["admission_number"], fmt(r)) for r in self.rows],
                   lambda v: "danger" if v[8] != "-" and float(v[8].rstrip("%")) < LOW_ATTENDANCE else None)
        rated = [r["percent"] for r in self.rows if r["percent"] is not None]
        low = sum(1 for value in rated if value < LOW_ATTENDANCE)
        average = f"{sum(rated) / len(rated):.1f}%" if rated else "-"
        self.summary.configure(text=f"{len(self.rows)} students  |  average attendance {average}  |  "
                                    f"{low} below {LOW_ATTENDANCE:g}% (shown in red)")

    def export(self):
        if not self.rows:
            self.app.notify("Create a report first.", "warning")
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile="attendance_summary.csv",
                                            initialdir=config.ensure_dir(config.export_dir()),
                                            filetypes=[("CSV file", "*.csv")])
        if path:
            reports.export_summary(self.rows, path)
            self.app.notify(f"Exported to {os.path.basename(path)}", "success")
