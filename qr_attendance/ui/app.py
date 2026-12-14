"""Main window: sidebar navigation, views and the status bar."""
import sys
import tkinter as tk
from tkinter import ttk

from PIL import ImageTk

from .. import APP_NAME, __version__, qrcodes
from ..database import Database
from . import theme
from .dashboard import DashboardView
from .records import RecordsView
from .reports_view import ReportsView
from .scanner_view import ScannerView
from .settings_view import SettingsView
from .students import StudentsView

NAV = [("dashboard", "Dashboard", DashboardView), ("scanner", "Scan attendance", ScannerView),
       ("students", "Students", StudentsView), ("records", "Records", RecordsView),
       ("reports", "Reports", ReportsView), ("settings", "Settings", SettingsView)]


class App:
    def __init__(self, root, db):
        self.root = root
        self.db = db
        self.current = "dashboard"
        self.views = {}
        self.nav_buttons = {}
        self._notice_job = None
        self._icons = []
        root.title(APP_NAME)
        root.geometry("1240x780")
        root.minsize(1060, 660)
        try:
            icon = ImageTk.PhotoImage(qrcodes.render_qr("attendance", box=4, border=1))
            root.iconphoto(True, icon)           # type: ignore[arg-type]
            self._icons.append(icon)
        except Exception:
            pass
        theme.apply(root, db.get_setting("theme"))
        self.build()
        root.protocol("WM_DELETE_WINDOW", self.close)

    # ---------------------------------------------------------------- layout
    def build(self):
        for child in self.root.winfo_children():
            child.destroy()
        p = theme.palette()
        self.nav_buttons, self.views = {}, {}

        sidebar = tk.Frame(self.root, bg=p["sidebar"], width=232)
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)
        brand = tk.Frame(sidebar, bg=p["sidebar"])
        brand.pack(fill="x", padx=18, pady=(22, 22))
        logo = ImageTk.PhotoImage(qrcodes.render_qr("QR", box=3, border=1, fg="#ffffff", bg=p["sidebar"]))
        self._icons.append(logo)
        tk.Label(brand, image=logo, bg=p["sidebar"]).pack(side="left")     # type: ignore[arg-type]
        tk.Label(brand, text=APP_NAME, font="App.Brand", fg="#ffffff", bg=p["sidebar"]).pack(side="left", padx=10)
        for key, text, _cls in NAV:
            button = ttk.Button(sidebar, text=text, style="Nav.TButton", command=lambda k=key: self.show(k))
            button.pack(fill="x", padx=10, pady=2)
            self.nav_buttons[key] = button
        tk.Label(sidebar, text=self.db.get_setting("school_name"), font="App.Small", fg=p["sidebar_text"],
                 bg=p["sidebar"], wraplength=200, justify="left").pack(side="bottom", anchor="w", padx=20, pady=(0, 6))
        tk.Label(sidebar, text=f"Version {__version__}", font="App.Small", fg=p["sidebar_text"],
                 bg=p["sidebar"]).pack(side="bottom", anchor="w", padx=20)

        main = tk.Frame(self.root, bg=p["bg"])
        main.pack(side="left", fill="both", expand=True)
        self.status = tk.Label(main, text="", font="App.Small", anchor="w", bg=p["bg"], fg=p["muted"], padx=28, pady=8)
        self.status.pack(side="bottom", fill="x")
        content = tk.Frame(main, bg=p["bg"])
        content.pack(fill="both", expand=True, padx=28, pady=(22, 0))
        content.rowconfigure(0, weight=1)
        content.columnconfigure(0, weight=1)
        for key, _text, cls in NAV:
            view = cls(content, self)
            view.grid(row=0, column=0, sticky="nsew")
            self.views[key] = view
        self.show(self.current)

    def show(self, key):
        previous = self.views.get(self.current)
        if previous is not None and key != self.current and hasattr(previous, "on_hide"):
            previous.on_hide()
        self.current = key
        for name, button in self.nav_buttons.items():
            button.configure(style="NavActive.TButton" if name == key else "Nav.TButton")
        view = self.views[key]
        view.tkraise()
        view.refresh()

    # -------------------------------------------------------------- services
    def notify(self, message, kind="info"):
        p = theme.palette()
        colour = {"success": p["success"], "warning": p["warning"], "danger": p["danger"]}.get(kind, p["muted"])
        self.status.configure(text=message, fg=colour)
        if self._notice_job is not None:
            self.root.after_cancel(self._notice_job)
        self._notice_job = self.root.after(6000, lambda: self.status.configure(text=""))

    def data_changed(self):
        """Called after a scan so the dashboard is current when the user returns to it."""
        self.root.after_idle(lambda: self.current == "dashboard" and self.views["dashboard"].refresh())

    def set_theme(self, name):
        self.db.set_setting("theme", name)
        scanner = self.views.get("scanner")
        if scanner is not None:
            scanner.on_hide()
        theme.apply(self.root, name)
        self.build()
        self.notify("Appearance updated.", "success")

    def close(self):
        scanner = self.views.get("scanner")
        if scanner is not None:
            scanner.on_hide()
        self.db.close()
        self.root.destroy()


def run():
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # type: ignore[attr-defined]
        except Exception:
            pass
    root = tk.Tk()
    App(root, Database())
    root.mainloop()
