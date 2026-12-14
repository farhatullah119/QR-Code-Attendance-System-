import tkinter as tk
from tkinter import messagebox, ttk

from .. import __version__, config
from ..database import ValidationError
from . import theme
from .system import open_path
from .widgets import card, label, page_header


class SettingsView(tk.Frame):
    FIELDS = [("school_name", "School name", "Printed on ID cards."),
              ("start_time", "Class start time", "24-hour clock, for example 09:00."),
              ("grace_minutes", "Grace period (minutes)", "Students arriving later than start + grace are marked late."),
              ("cooldown_seconds", "Scan cooldown (seconds)", "The camera ignores the same code for this long."),
              ("camera_index", "Camera number", "0 is the first camera. Try 1 for an external webcam.")]

    def __init__(self, parent, app):
        p = theme.palette()
        super().__init__(parent, bg=p["bg"])
        self.app = app
        page_header(self, "Settings", "School details, lateness rules and the camera.").pack(fill="x", pady=(0, 14))
        panel = card(self)
        panel.pack(fill="x")
        form = tk.Frame(panel, bg=p["card"])
        form.pack(fill="x", padx=22, pady=18)
        self.vars = {}
        for row, (key, text, hint) in enumerate(self.FIELDS):
            self.vars[key] = tk.StringVar()
            label(form, text, "App.Bold").grid(row=row, column=0, sticky="w", pady=8, padx=(0, 20))
            ttk.Entry(form, textvariable=self.vars[key], width=28).grid(row=row, column=1, sticky="w")
            label(form, hint, "App.Small", fg="muted").grid(row=row, column=2, sticky="w", padx=16)
        row = len(self.FIELDS)
        self.vars["theme"] = tk.StringVar()
        label(form, "Appearance", "App.Bold").grid(row=row, column=0, sticky="w", pady=8)
        ttk.Combobox(form, textvariable=self.vars["theme"], values=["light", "dark"], state="readonly",
                     width=26).grid(row=row, column=1, sticky="w")
        self.sound = tk.BooleanVar()
        self.legacy = tk.BooleanVar()
        ttk.Checkbutton(form, text="Play a sound after each scan", variable=self.sound).grid(
            row=row + 1, column=1, sticky="w", pady=4)
        ttk.Checkbutton(form, text="Also accept old plain-number QR codes (less secure)", variable=self.legacy).grid(
            row=row + 2, column=1, columnspan=2, sticky="w", pady=4)
        actions = tk.Frame(panel, bg=p["card"])
        actions.pack(fill="x", padx=22, pady=(0, 18))
        ttk.Button(actions, text="Save settings", style="Primary.TButton", command=self.save).pack(side="left")

        data = card(self)
        data.pack(fill="x", pady=(16, 0))
        label(data, "Your data", "App.Heading").pack(anchor="w", padx=22, pady=(16, 4))
        label(data, f"Database: {app.db.path}", "App.Small", fg="muted", wraplength=820, justify="left").pack(anchor="w", padx=22)
        label(data, "QR codes are signed with a secret stored inside the database. Keep backups: if the database is lost, "
                    "existing ID cards stop working and must be printed again.",
              "App.Small", fg="muted", wraplength=820, justify="left").pack(anchor="w", padx=22, pady=(4, 8))
        row = tk.Frame(data, bg=p["card"])
        row.pack(fill="x", padx=22, pady=(0, 16))
        ttk.Button(row, text="Back up database now", command=self.backup).pack(side="left")
        ttk.Button(row, text="Open exports folder", command=lambda: open_path(config.ensure_dir(config.export_dir()))).pack(
            side="left", padx=8)
        label(row, f"Version {__version__}", "App.Small", fg="muted").pack(side="right")

    def refresh(self):
        values = self.app.db.settings()
        for key, var in self.vars.items():
            var.set(values.get(key, ""))
        self.sound.set(values["sound"] == "1")
        self.legacy.set(values["accept_legacy"] == "1")

    def save(self):
        values = {key: var.get().strip() for key, var in self.vars.items()}
        values["sound"] = "1" if self.sound.get() else "0"
        values["accept_legacy"] = "1" if self.legacy.get() else "0"
        old_theme = self.app.db.get_setting("theme")
        try:
            self.app.db.save_settings(values)
        except ValidationError as error:
            messagebox.showerror("Check your settings", str(error), parent=self)
            return
        if values["theme"] != old_theme:
            self.app.set_theme(values["theme"])
        else:
            self.app.notify("Settings saved.", "success")

    def backup(self):
        try:
            path = self.app.db.backup()
        except OSError as error:
            messagebox.showerror("Backup failed", str(error), parent=self)
            return
        self.app.notify(f"Backup saved: {path}", "success")
