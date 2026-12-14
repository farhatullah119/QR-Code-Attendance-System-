"""Operating-system helpers: opening files and playing feedback sounds."""
import os
import subprocess
import sys
import threading


def open_path(path):
    try:
        if sys.platform.startswith("win"):
            os.startfile(path)  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
        return True
    except Exception:
        return False


def beep(root, good=True):
    """A short high tone for success, a lower one for a problem."""
    if sys.platform.startswith("win"):
        try:
            import winsound
            tone = (1200, 110) if good else (400, 260)
            threading.Thread(target=winsound.Beep  # type: ignore[attr-defined]
                             , args=tone, daemon=True).start()
            return
        except Exception:
            pass
    try:
        root.bell()
    except Exception:
        pass
