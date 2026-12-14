"""Colours, fonts and ttk styles. Switching theme rebuilds the windows with a new palette."""
from typing import Any
import tkinter as tk
from tkinter import font as tkfont
from tkinter import ttk

LIGHT = {
    "bg": "#f1f5f9", "card": "#ffffff", "border": "#e2e8f0", "text": "#0f172a", "muted": "#64748b",
    "sidebar": "#0f2a4a", "sidebar_text": "#c7d6ea", "sidebar_hover": "#173a63",
    "accent": "#2563eb", "accent_hover": "#1d4ed8", "on_accent": "#ffffff",
    "success": "#16a34a", "warning": "#d97706", "danger": "#dc2626", "info": "#0284c7",
    "success_bg": "#dcfce7", "warning_bg": "#fef3c7", "danger_bg": "#fee2e2", "info_bg": "#e0f2fe",
    "row_alt": "#f8fafc", "select": "#dbeafe", "input": "#ffffff", "button": "#f1f5f9", "button_hover": "#e2e8f0",
}
DARK = {
    "bg": "#0b1220", "card": "#111c33", "border": "#22304f", "text": "#e5edf9", "muted": "#8fa3c4",
    "sidebar": "#070d19", "sidebar_text": "#9fb4d3", "sidebar_hover": "#12203a",
    "accent": "#3b82f6", "accent_hover": "#2563eb", "on_accent": "#ffffff",
    "success": "#4ade80", "warning": "#fbbf24", "danger": "#f87171", "info": "#38bdf8",
    "success_bg": "#12351f", "warning_bg": "#3b2c0a", "danger_bg": "#4a1717", "info_bg": "#0c3047",
    "row_alt": "#0e1830", "select": "#1e3a6e", "input": "#0d1730", "button": "#17233f", "button_hover": "#22304f",
}
PALETTES = {"light": LIGHT, "dark": DARK}
_state = {"name": "light"}


def palette():
    return PALETTES[_state["name"]]


def current_name():
    return _state["name"]


def init_fonts(root):
    family = tkfont.nametofont("TkDefaultFont").actual("family")
    specs = {"App.Body": (10, False), "App.Small": (9, False), "App.Bold": (10, True),
             "App.Heading": (13, True), "App.Title": (20, True), "App.Big": (26, True),
             "App.Banner": (20, True), "App.Brand": (15, True)}
    for name, (size, bold) in specs.items():
        weight = "bold" if bold else "normal"
        try:
            tkfont.nametofont(name).configure(family=family, size=size, weight=weight)
        except tk.TclError:
            tkfont.Font(root=root, name=name, family=family, size=size, weight=weight)


def apply(root, name):
    """Configure every ttk style for the chosen palette."""
    _state["name"] = name if name in PALETTES else "light"
    p = palette()
    init_fonts(root)
    style = ttk.Style(root)
    style.theme_use("clam")
    root.configure(bg=p["bg"])

    style.configure(".", background=p["bg"], foreground=p["text"], font="App.Body", borderwidth=0,
                    focuscolor=p["accent"], troughcolor=p["bg"])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])

    for name_, bg, fg, hover in [
        ("TButton", p["button"], p["text"], p["button_hover"]),
        ("Primary.TButton", p["accent"], p["on_accent"], p["accent_hover"]),
        ("Danger.TButton", p["danger_bg"], p["danger"], p["danger_bg"]),
        ("Success.TButton", p["success"], "#ffffff", p["success"]),
    ]:
        style.configure(name_, background=bg, foreground=fg, padding=(14, 8), relief="flat",
                        bordercolor=p["border"], lightcolor=bg, darkcolor=bg, font="App.Bold")
        style.map(name_, background=[("disabled", p["bg"]), ("active", hover)],
                  foreground=[("disabled", p["muted"])])

    style.configure("Nav.TButton", background=p["sidebar"], foreground=p["sidebar_text"], anchor="w",
                    padding=(18, 11), relief="flat", lightcolor=p["sidebar"], darkcolor=p["sidebar"],
                    bordercolor=p["sidebar"], font="App.Bold")
    style.map("Nav.TButton", background=[("active", p["sidebar_hover"])])
    style.configure("NavActive.TButton", background=p["accent"], foreground="#ffffff", anchor="w",
                    padding=(18, 11), relief="flat", lightcolor=p["accent"], darkcolor=p["accent"],
                    bordercolor=p["accent"], font="App.Bold")
    style.map("NavActive.TButton", background=[("active", p["accent"])])

    field: dict[str, Any] = dict(fieldbackground=p["input"], background=p["input"], foreground=p["text"],
                 bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
                 insertcolor=p["text"], padding=6)
    style.configure("TEntry", **field)
    style.configure("TCombobox", arrowcolor=p["muted"], **field)
    style.map("TCombobox", fieldbackground=[("readonly", p["input"])],
              foreground=[("readonly", p["text"])], selectbackground=[("readonly", p["input"])],
              selectforeground=[("readonly", p["text"])])
    style.map("TEntry", bordercolor=[("focus", p["accent"])], lightcolor=[("focus", p["accent"])])
    root.option_add("*TCombobox*Listbox.background", p["input"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["select"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["text"])
    style.configure("TCheckbutton", background=p["card"], foreground=p["text"])
    style.map("TCheckbutton", background=[("active", p["card"])])

    style.configure("Treeview", background=p["card"], fieldbackground=p["card"], foreground=p["text"],
                    rowheight=32, borderwidth=0, font="App.Body")
    style.map("Treeview", background=[("selected", p["select"])], foreground=[("selected", p["text"])])
    style.configure("Treeview.Heading", background=p["bg"], foreground=p["muted"], relief="flat",
                    padding=(10, 8), font="App.Bold")
    style.map("Treeview.Heading", background=[("active", p["border"])])

    style.configure("Vertical.TScrollbar", background=p["border"], troughcolor=p["card"],
                    bordercolor=p["card"], arrowcolor=p["muted"], lightcolor=p["border"], darkcolor=p["border"])
