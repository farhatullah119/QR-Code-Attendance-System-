import tkinter as tk
from datetime import datetime

from . import theme
from .widgets import BarChart, StatCard, card, fill_table, label, make_table, page_header

STATUS_TAG = {"present": "success", "late": "warning", "excused": "info"}


class DashboardView(tk.Frame):
    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        page_header(self, "Dashboard", datetime.now().strftime("%A, %d %B %Y")).pack(fill="x", pady=(0, 16))

        stats = tk.Frame(self, bg=p["bg"])
        stats.pack(fill="x")
        self.cards = {}
        for i, (key, title, accent) in enumerate([("total", "Students", "accent"), ("present", "Present today", "success"),
                                                  ("late", "Late today", "warning"), ("absent", "Not marked yet", "danger"),
                                                  ("rate", "Attendance rate", "info")]):
            self.cards[key] = StatCard(stats, title, accent)
            self.cards[key].grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 12, 0))
            stats.columnconfigure(i, weight=1, uniform="stat")

        middle = tk.Frame(self, bg=p["bg"])
        middle.pack(fill="both", expand=True, pady=(16, 0))
        middle.columnconfigure(0, weight=3, uniform="mid")
        middle.columnconfigure(1, weight=2, uniform="mid")
        middle.rowconfigure(0, weight=1)

        chart_card = card(middle)
        chart_card.grid(row=0, column=0, sticky="nsew", padx=(0, 12))
        label(chart_card, "Last 7 days", "App.Heading").pack(anchor="w", padx=18, pady=(14, 0))
        self.chart = BarChart(chart_card)
        self.chart.pack(fill="both", expand=True, padx=10, pady=10)

        pending_card = card(middle)
        pending_card.grid(row=0, column=1, sticky="nsew")
        self.pending_title = label(pending_card, "Not marked yet today", "App.Heading")
        self.pending_title.pack(anchor="w", padx=18, pady=(14, 6))
        frame, self.pending = make_table(pending_card, [("name", "Student", 170, "w"), ("class", "Class", 70, "w")], 6)
        frame.pack(fill="both", expand=True, padx=10, pady=(0, 10))

        recent_card = card(self)
        recent_card.pack(fill="x", pady=(16, 0))
        label(recent_card, "Recent activity", "App.Heading").pack(anchor="w", padx=18, pady=(14, 6))
        frame, self.recent = make_table(recent_card, [("date", "Date", 110, "w"), ("time", "Time", 90, "w"),
                                                      ("name", "Student", 240, "w"), ("class", "Class", 90, "w"),
                                                      ("status", "Status", 100, "w"), ("method", "How", 90, "w")], 5)
        frame.pack(fill="x", padx=10, pady=(0, 10))

    def refresh(self):
        db = self.app.db
        s = db.today_summary()
        self.cards["total"].set(s["total"])
        self.cards["present"].set(s["present"])
        self.cards["late"].set(s["late"])
        self.cards["absent"].set(s["absent"])
        self.cards["rate"].set(f"{s['rate']:g}%")
        self.chart.set_data(db.daily_counts(7))

        missing = db.absentees()
        self.pending_title.configure(text=f"Not marked yet today ({len(missing)})")
        fill_table(self.pending, [(m.admission_number, (m.name, m.class_name)) for m in missing[:50]])

        records = db.get_attendance(limit=5)
        fill_table(self.recent, [(r.id, (r.date, r.time, r.name, r.class_name, r.status.title(), r.method))
                                 for r in records], lambda v: STATUS_TAG.get(v[4].lower()))
