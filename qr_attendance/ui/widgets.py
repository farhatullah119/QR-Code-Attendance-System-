"""Small reusable widgets drawn from the active palette."""
import tkinter as tk
from datetime import datetime
from tkinter import ttk

from . import theme

KIND_COLOURS = {"success": ("success", "success_bg"), "warning": ("warning", "warning_bg"),
                "danger": ("danger", "danger_bg"), "info": ("info", "info_bg")}


def card(parent, **kw):
    p = theme.palette()
    return tk.Frame(parent, bg=p["card"], highlightthickness=1, highlightbackground=p["border"],
                    highlightcolor=p["border"], **kw)


def label(parent, text="", font="App.Body", fg="text", bg="card", **kw):
    p = theme.palette()
    return tk.Label(parent, text=text, font=font, fg=p.get(fg, fg), bg=p.get(bg, bg), **kw)


def page_header(parent, title, subtitle=""):
    p = theme.palette()
    frame = tk.Frame(parent, bg=p["bg"])
    tk.Label(frame, text=title, font="App.Title", fg=p["text"], bg=p["bg"]).pack(anchor="w")
    if subtitle:
        tk.Label(frame, text=subtitle, font="App.Body", fg=p["muted"], bg=p["bg"]).pack(anchor="w")
    return frame


class StatCard(tk.Frame):
    """A number with a title and a coloured edge."""

    def __init__(self, parent, title, accent="accent"):
        p = theme.palette()
        super().__init__(parent, bg=p["card"], highlightthickness=1, highlightbackground=p["border"])
        tk.Frame(self, bg=p[accent], width=5).pack(side="left", fill="y")
        body = tk.Frame(self, bg=p["card"])
        body.pack(side="left", fill="both", expand=True, padx=16, pady=14)
        tk.Label(body, text=title, font="App.Small", fg=p["muted"], bg=p["card"]).pack(anchor="w")
        self.value = tk.Label(body, text="0", font="App.Big", fg=p[accent], bg=p["card"])
        self.value.pack(anchor="w")

    def set(self, text):
        self.value.configure(text=str(text))


class BarChart(tk.Canvas):
    """Last-days attendance bars: on time in blue, late stacked in amber. No plotting library needed."""

    def __init__(self, parent, height=220):
        p = theme.palette()
        super().__init__(parent, height=height, bg=p["card"], highlightthickness=0)
        self.data = []
        self.bind("<Configure>", lambda _e: self.redraw())

    def set_data(self, data):
        self.data = list(data)
        self.redraw()

    @staticmethod
    def _nice_max(value):
        for candidate in (4, 8, 12, 20, 40, 60, 100, 200, 400, 600, 1000, 2000, 5000):
            if value <= candidate:
                return candidate
        return int(value) + 1

    def redraw(self):
        p = theme.palette()
        self.delete("all")
        w, h = self.winfo_width(), self.winfo_height()
        if w < 80 or h < 80:
            return
        left, right, top, bottom = 38, 12, 16, 44
        plot_w, plot_h = w - left - right, h - top - bottom
        if not self.data:
            self.create_text(w / 2, h / 2, text="No data yet", fill=p["muted"], font="App.Body")
            return
        top_value = self._nice_max(max(1, max(item[1] for item in self.data)))
        for i in range(5):
            y = top + plot_h - plot_h * i / 4
            self.create_line(left, y, w - right, y, fill=p["border"])
            self.create_text(left - 8, y, text=f"{top_value * i / 4:g}", fill=p["muted"],
                             anchor="e", font="App.Small")
        slot = plot_w / len(self.data)
        bar = min(46, slot * 0.55)
        for i, (day, attended, late) in enumerate(self.data):
            cx = left + slot * (i + 0.5)
            base = top + plot_h
            on_time = attended - late
            h_on = plot_h * on_time / top_value
            h_late = plot_h * late / top_value
            if on_time:
                self.create_rectangle(cx - bar / 2, base - h_on, cx + bar / 2, base,
                                      fill=p["accent"], outline="")
            if late:
                self.create_rectangle(cx - bar / 2, base - h_on - h_late, cx + bar / 2, base - h_on,
                                      fill=p["warning"], outline="")
            if attended:
                self.create_text(cx, base - h_on - h_late - 8, text=str(attended), fill=p["text"],
                                 font="App.Small")
            try:
                d = datetime.strptime(day, "%Y-%m-%d")
                caption = d.strftime("%a\n%d %b")
            except ValueError:
                caption = day
            self.create_text(cx, base + 22, text=caption, fill=p["muted"], font="App.Small", justify="center")
        # legend
        self.create_rectangle(left, 2, left + 9, 11, fill=p["accent"], outline="")
        self.create_text(left + 14, 7, text="On time", anchor="w", fill=p["muted"], font="App.Small")
        self.create_rectangle(left + 80, 2, left + 89, 11, fill=p["warning"], outline="")
        self.create_text(left + 94, 7, text="Late", anchor="w", fill=p["muted"], font="App.Small")


def make_table(parent, columns, height=10):
    """columns: [(id, heading, width, anchor)]. Returns (frame, tree)."""
    frame = tk.Frame(parent, bg=theme.palette()["card"])
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings", height=height,
                        selectmode="browse")
    for ident, heading, width, anchor in columns:
        tree.heading(ident, text=heading)
        tree.column(ident, width=width, anchor=anchor, minwidth=40)  # type: ignore[arg-type]
    bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=bar.set)
    tree.pack(side="left", fill="both", expand=True)
    bar.pack(side="right", fill="y")
    p = theme.palette()
    tree.tag_configure("odd", background=p["row_alt"])
    for kind, (fg, bg) in KIND_COLOURS.items():
        tree.tag_configure(kind, foreground=p[fg])
    return frame, tree


def fill_table(tree, rows, tag_for=None):
    """Replace the table contents. `rows` is a list of (iid, values)."""
    tree.delete(*tree.get_children())
    for index, (iid, values) in enumerate(rows):
        tags = ["odd"] if index % 2 else []
        if tag_for:
            extra = tag_for(values)
            if extra:
                tags.append(extra)
        tree.insert("", "end", iid=str(iid), values=values, tags=tags)


class Dialog(tk.Toplevel):
    """Modal window with the app's look. Subclasses build into self.body and call self.finish(result)."""

    def __init__(self, parent, title):
        p = theme.palette()
        super().__init__(parent, bg=p["card"])
        self.withdraw()
        self.title(title)
        self.transient(parent.winfo_toplevel())
        self.resizable(False, False)
        self.result = None
        self.body = tk.Frame(self, bg=p["card"], padx=26, pady=22)
        self.body.pack(fill="both", expand=True)
        self.bind("<Escape>", lambda _e: self.destroy())

    def show(self):
        self.update_idletasks()
        parent = self.master.winfo_toplevel()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        y = parent.winfo_rooty() + (parent.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry(f"+{max(x, 0)}+{max(y, 0)}")
        self.deiconify()
        try:
            self.wait_visibility()
            self.grab_set()
        except tk.TclError:
            pass
        self.focus_set()
        self.wait_window()
        return self.result

    def finish(self, result=None):
        self.result = result
        self.destroy()


def button_row(parent, buttons, bg=None):
    """buttons: [(text, style, command)] packed left to right."""
    row = tk.Frame(parent, bg=bg or theme.palette()["card"])
    for text, style, command in buttons:
        ttk.Button(row, text=text, style=style, command=command).pack(side="left", padx=(0, 8))
    return row
