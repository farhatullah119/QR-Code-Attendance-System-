"""Where files live. Nothing is created at import time."""
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _env_path(name, default):
    return os.environ.get(name) or default


def db_path():
    # Same location as version 1, so existing data keeps working.
    return _env_path("ATTENDANCE_DB", os.path.join(BASE_DIR, "database", "attendance.db"))


def qr_dir():
    return _env_path("ATTENDANCE_QR_DIR", os.path.join(BASE_DIR, "qr_codes"))


def export_dir():
    return _env_path("ATTENDANCE_EXPORT_DIR", os.path.join(BASE_DIR, "exports"))


def backup_dir():
    return _env_path("ATTENDANCE_BACKUP_DIR", os.path.join(BASE_DIR, "backups"))


def ensure_dir(path):
    os.makedirs(path, exist_ok=True)
    return path
