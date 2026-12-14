"""QR Code Attendance System. Start with:  python main.py"""
import sys


def main():
    try:
        import tkinter  # noqa: F401
    except ImportError:
        sys.exit("Tkinter is missing. On Ubuntu/Debian install it with: sudo apt install python3-tk\n"
                 "On Windows and macOS, reinstall Python from python.org with Tcl/Tk included.")
    from qr_attendance.ui.app import run
    run()


if __name__ == "__main__":
    main()
