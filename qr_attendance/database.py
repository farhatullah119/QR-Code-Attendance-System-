"""SQLite storage: students, attendance, settings. No GUI code in here."""
import csv
import io
import os
import re
import sqlite3
import threading
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from . import config, security

SCHEMA_VERSION = 2
STATUSES = ("present", "late", "excused")

DEFAULT_SETTINGS = {
    "school_name": "My School",
    "start_time": "09:00",
    "grace_minutes": "10",
    "cooldown_seconds": "4",
    "camera_index": "0",
    "sound": "1",
    "theme": "light",
    "accept_legacy": "0",
}


class ValidationError(ValueError):
    pass


class DuplicateError(ValueError):
    pass


@dataclass(frozen=True)
class Student:
    admission_number: str
    name: str
    class_name: str = ""
    email: str = ""
    phone: str = ""
    created_at: str = ""


@dataclass(frozen=True)
class Record:
    id: int
    admission_number: str
    name: str
    class_name: str
    date: str
    time: str
    status: str
    method: str
    note: str


@dataclass(frozen=True)
class MarkResult:
    ok: bool
    code: str          # marked | duplicate | unknown
    message: str
    student: "Student | None" = None
    status: str = ""
    time: str = ""


@dataclass
class ImportResult:
    added: int
    skipped: list      # [(line number, reason)]


def clean_admission(value):
    value = (value or "").strip()
    if not security.ADMISSION_RE.match(value):
        raise ValidationError(
            "Admission number must be 1-32 characters: letters, digits, dot, dash, slash or underscore.")
    return value


def clean_text(value, label, required=False, limit=80):
    value = " ".join((value or "").split())
    if required and not value:
        raise ValidationError(f"{label} is required.")
    if len(value) > limit:
        raise ValidationError(f"{label} must be at most {limit} characters.")
    return value


def clean_email(value):
    value = clean_text(value, "Email", limit=120)
    if value and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
        raise ValidationError("Email address looks invalid.")
    return value


def parse_clock(value):
    try:
        return datetime.strptime(value.strip(), "%H:%M").time()
    except (ValueError, AttributeError):
        raise ValidationError("Time must look like 09:00 (24-hour clock).")


def compute_status(now, start_time, grace_minutes):
    """present up to start + grace, late afterwards."""
    start = datetime.combine(now.date(), start_time) + timedelta(minutes=grace_minutes)
    return "late" if now > start else "present"


class Database:
    def __init__(self, path=None):
        self.path = path or config.db_path()
        if self.path != ":memory:":
            config.ensure_dir(os.path.dirname(os.path.abspath(self.path)))
        self._lock = threading.RLock()
        self.conn = sqlite3.connect(self.path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode = WAL")
        self._migrate()

    def close(self):
        with self._lock:
            self.conn.close()

    # ------------------------------------------------------------- schema
    def _tables(self):
        rows = self.conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
        return {r["name"] for r in rows}

    def _migrate(self):
        with self._lock, self.conn:
            version = self.conn.execute("PRAGMA user_version").fetchone()[0]
            if version >= SCHEMA_VERSION:
                return
            tables = self._tables()
            if "students" not in tables:
                self._create_schema()
            else:
                self._upgrade_from_v1()
            self.conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")

    def _create_schema(self):
        self.conn.executescript("""
            CREATE TABLE students (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admission_number TEXT UNIQUE NOT NULL,
                name TEXT NOT NULL,
                class_name TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                phone TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT ''
            );
            CREATE TABLE attendance (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                admission_number TEXT NOT NULL REFERENCES students(admission_number)
                    ON UPDATE CASCADE ON DELETE CASCADE,
                attendance_date TEXT NOT NULL,
                attendance_time TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'present' CHECK (status IN ('present','late','excused')),
                method TEXT NOT NULL DEFAULT 'qr',
                note TEXT NOT NULL DEFAULT '',
                UNIQUE (admission_number, attendance_date)
            );
            CREATE INDEX idx_attendance_date ON attendance(attendance_date);
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        """)

    def _upgrade_from_v1(self):
        """Keep every student and record from the original version."""
        def add(table, column, ddl):
            cols = {r["name"] for r in self.conn.execute(f"PRAGMA table_info({table})")}
            if column not in cols:
                self.conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {ddl}")
        add("students", "class_name", "TEXT NOT NULL DEFAULT ''")
        add("students", "email", "TEXT NOT NULL DEFAULT ''")
        add("students", "phone", "TEXT NOT NULL DEFAULT ''")
        add("students", "created_at", "TEXT NOT NULL DEFAULT ''")
        add("attendance", "status", "TEXT NOT NULL DEFAULT 'present'")
        add("attendance", "method", "TEXT NOT NULL DEFAULT 'qr'")
        add("attendance", "note", "TEXT NOT NULL DEFAULT ''")
        self.conn.execute("CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(attendance_date)")

    def _start_time(self):
        try:
            return parse_clock(str(self.get_setting("start_time")))
        except ValidationError:
            return parse_clock(DEFAULT_SETTINGS["start_time"])

    # ----------------------------------------------------------- settings
    def get_setting(self, key, default=None):
        with self._lock:
            row = self.conn.execute("SELECT value FROM settings WHERE key = ?", (key,)).fetchone()
        if row:
            return row["value"]
        return DEFAULT_SETTINGS.get(key, default)

    def get_int(self, key):
        """A numeric setting; falls back to the default if the stored text is damaged."""
        try:
            return int(str(self.get_setting(key)))
        except ValueError:
            return int(DEFAULT_SETTINGS[key])

    def set_setting(self, key, value):
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO settings (key, value) VALUES (?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (key, str(value)))

    def settings(self):
        return {k: self.get_setting(k) for k in DEFAULT_SETTINGS}

    def save_settings(self, values):
        """Validate then store several settings at once."""
        parse_clock(values.get("start_time", DEFAULT_SETTINGS["start_time"]))
        try:
            grace = int(values.get("grace_minutes", 10))
            cooldown = int(values.get("cooldown_seconds", 4))
            camera = int(values.get("camera_index", 0))
        except (TypeError, ValueError):
            raise ValidationError("Grace period, cooldown and camera number must be whole numbers.")
        if not 0 <= grace <= 240 or not 1 <= cooldown <= 60 or not 0 <= camera <= 9:
            raise ValidationError("Grace 0-240 minutes, cooldown 1-60 seconds, camera 0-9.")
        if values.get("theme", "light") not in ("light", "dark"):
            raise ValidationError("Appearance must be light or dark.")
        school = clean_text(values.get("school_name", ""), "School name", required=True, limit=60)
        for key, value in values.items():
            if key in DEFAULT_SETTINGS:
                self.set_setting(key, school if key == "school_name" else value)

    def secret(self):
        """Signing secret, created on first use. Back up the database to keep QR codes valid."""
        value = self.get_setting("qr_secret")
        if not value:
            value = security.new_secret()
            self.set_setting("qr_secret", value)
        return value

    def token_for(self, admission_number):
        return security.make_token(self.secret(), admission_number)

    # ------------------------------------------------------------ students
    @staticmethod
    def _student(row):
        return Student(row["admission_number"], row["name"], row["class_name"],
                       row["email"], row["phone"], row["created_at"])

    def add_student(self, admission_number, name, class_name="", email="", phone=""):
        admission = clean_admission(admission_number)
        name = clean_text(name, "Name", required=True)
        class_name = clean_text(class_name, "Class", limit=40)
        email = clean_email(email)
        phone = clean_text(phone, "Phone", limit=30)
        created = date.today().isoformat()
        try:
            with self._lock, self.conn:
                self.conn.execute(
                    "INSERT INTO students (admission_number, name, class_name, email, phone, created_at) "
                    "VALUES (?, ?, ?, ?, ?, ?)", (admission, name, class_name, email, phone, created))
        except sqlite3.IntegrityError:
            raise DuplicateError(f"Admission number {admission} is already registered.")
        return Student(admission, name, class_name, email, phone, created)

    def update_student(self, admission_number, name, class_name="", email="", phone=""):
        name = clean_text(name, "Name", required=True)
        class_name = clean_text(class_name, "Class", limit=40)
        email = clean_email(email)
        phone = clean_text(phone, "Phone", limit=30)
        with self._lock, self.conn:
            cur = self.conn.execute(
                "UPDATE students SET name=?, class_name=?, email=?, phone=? WHERE admission_number=?",
                (name, class_name, email, phone, admission_number))
        if cur.rowcount == 0:
            raise ValidationError("Student not found.")

    def delete_student(self, admission_number):
        with self._lock, self.conn:
            self.conn.execute("DELETE FROM attendance WHERE admission_number = ?", (admission_number,))
            cur = self.conn.execute("DELETE FROM students WHERE admission_number = ?", (admission_number,))
        return cur.rowcount > 0

    def find_student(self, admission_number):
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM students WHERE admission_number = ?", (admission_number,)).fetchone()
        return self._student(row) if row else None

    def get_students(self, search="", class_name=None):
        sql, args = "SELECT * FROM students WHERE 1=1", []
        if search:
            sql += " AND (name LIKE ? ESCAPE '\\' OR admission_number LIKE ? ESCAPE '\\')"
            like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            args += [like, like]
        if class_name:
            sql += " AND class_name = ?"
            args.append(class_name)
        with self._lock:
            rows = self.conn.execute(sql + " ORDER BY name COLLATE NOCASE", args).fetchall()
        return [self._student(r) for r in rows]

    def classes(self):
        with self._lock:
            rows = self.conn.execute(
                "SELECT DISTINCT class_name FROM students WHERE class_name != '' "
                "ORDER BY class_name COLLATE NOCASE").fetchall()
        return [r["class_name"] for r in rows]

    def import_students(self, text):
        """CSV with a header row: admission_number,name,class,email,phone (class, email, phone optional)."""
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValidationError("The file is empty.")
        fields = {f.strip().lower().replace(" ", "_"): f for f in reader.fieldnames if f}
        admission_key = fields.get("admission_number") or fields.get("admission")
        name_key = fields.get("name") or fields.get("student_name")
        if not admission_key or not name_key:
            raise ValidationError("The file needs 'admission_number' and 'name' columns.")

        def get(row, *names):
            for n in names:
                if n in fields:
                    return row.get(fields[n]) or ""
            return ""
        added, skipped = 0, []
        for line, row in enumerate(reader, start=2):
            try:
                self.add_student(row.get(admission_key), row.get(name_key),
                                 get(row, "class", "class_name"), get(row, "email"), get(row, "phone"))
                added += 1
            except (ValidationError, DuplicateError) as error:
                skipped.append((line, str(error)))
        return ImportResult(added, skipped)

    # ---------------------------------------------------------- attendance
    @staticmethod
    def _record(row):
        return Record(row["id"], row["admission_number"], row["name"], row["class_name"],
                      row["attendance_date"], row["attendance_time"], row["status"],
                      row["method"], row["note"])

    def mark_attendance(self, admission_number, when=None, method="qr", status=None, note=""):
        """Record a student as present or late for the day. One record per student per day."""
        student = self.find_student(admission_number)
        if student is None:
            return MarkResult(False, "unknown", "Student not registered.")
        when = when or datetime.now()
        if status is None:
            status = compute_status(when, self._start_time(),
                                    self.get_int("grace_minutes"))
        if status not in STATUSES:
            raise ValidationError("Unknown status.")
        day, clock = when.strftime("%Y-%m-%d"), when.strftime("%H:%M:%S")
        try:
            with self._lock, self.conn:
                self.conn.execute(
                    "INSERT INTO attendance (admission_number, attendance_date, attendance_time, "
                    "status, method, note) VALUES (?, ?, ?, ?, ?, ?)",
                    (student.admission_number, day, clock, status, method, note))
        except sqlite3.IntegrityError:
            with self._lock:
                row = self.conn.execute(
                    "SELECT attendance_time, status FROM attendance "
                    "WHERE admission_number = ? AND attendance_date = ?",
                    (student.admission_number, day)).fetchone()
            return MarkResult(False, "duplicate",
                              f"{student.name} was already marked at {row['attendance_time']}.",
                              student, row["status"], row["attendance_time"])
        label = "late" if status == "late" else status
        return MarkResult(True, "marked", f"{student.name} marked {label}.", student, status, clock)

    def set_status(self, admission_number, day, status, note=""):
        """Create or change a day's record by hand (for example, excused)."""
        if status not in STATUSES:
            raise ValidationError("Unknown status.")
        if self.find_student(admission_number) is None:
            raise ValidationError("Student not found.")
        clock = datetime.now().strftime("%H:%M:%S")
        with self._lock, self.conn:
            self.conn.execute(
                "INSERT INTO attendance (admission_number, attendance_date, attendance_time, status, method, note) "
                "VALUES (?, ?, ?, ?, 'manual', ?) "
                "ON CONFLICT(admission_number, attendance_date) DO UPDATE SET "
                "status = excluded.status, method = 'manual', note = excluded.note",
                (admission_number, day, clock, status, note))

    def delete_record(self, record_id):
        with self._lock, self.conn:
            cur = self.conn.execute("DELETE FROM attendance WHERE id = ?", (record_id,))
        return cur.rowcount > 0

    def get_attendance(self, date_from=None, date_to=None, class_name=None, status=None,
                       search="", limit=None):
        sql = ("SELECT a.id, a.admission_number, s.name, s.class_name, a.attendance_date, "
               "a.attendance_time, a.status, a.method, a.note "
               "FROM attendance a JOIN students s ON s.admission_number = a.admission_number WHERE 1=1")
        args = []
        if date_from:
            sql += " AND a.attendance_date >= ?"; args.append(date_from)
        if date_to:
            sql += " AND a.attendance_date <= ?"; args.append(date_to)
        if class_name:
            sql += " AND s.class_name = ?"; args.append(class_name)
        if status:
            sql += " AND a.status = ?"; args.append(status)
        if search:
            like = "%" + search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            sql += " AND (s.name LIKE ? ESCAPE '\\' OR a.admission_number LIKE ? ESCAPE '\\')"
            args += [like, like]
        sql += " ORDER BY a.attendance_date DESC, a.attendance_time DESC, a.id DESC"
        if limit:
            sql += " LIMIT ?"; args.append(int(limit))
        with self._lock:
            rows = self.conn.execute(sql, args).fetchall()
        return [self._record(r) for r in rows]

    # ------------------------------------------------------------- reports
    def today_summary(self, day=None):
        day = day or date.today().isoformat()
        with self._lock:
            total = self.conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
            counts = dict(self.conn.execute(
                "SELECT a.status, COUNT(*) FROM attendance a JOIN students s "
                "ON s.admission_number = a.admission_number WHERE a.attendance_date = ? GROUP BY a.status",
                (day,)).fetchall())
        present, late, excused = (counts.get(k, 0) for k in STATUSES)
        absent = max(0, total - present - late - excused)
        rate = round((present + late) / total * 100, 1) if total else 0.0
        return {"total": total, "present": present, "late": late, "excused": excused,
                "absent": absent, "rate": rate}

    def daily_counts(self, days=7, end=None):
        """[(date, attended, late)] for the last `days` days, oldest first, with zeros filled in."""
        end = end or date.today()
        start = end - timedelta(days=days - 1)
        with self._lock:
            rows = self.conn.execute(
                "SELECT a.attendance_date, SUM(a.status IN ('present','late')), SUM(a.status = 'late') "
                "FROM attendance a JOIN students s ON s.admission_number = a.admission_number "
                "WHERE a.attendance_date BETWEEN ? AND ? GROUP BY a.attendance_date",
                (start.isoformat(), end.isoformat())).fetchall()
        found = {r[0]: (int(r[1] or 0), int(r[2] or 0)) for r in rows}
        out = []
        for i in range(days):
            d = (start + timedelta(days=i)).isoformat()
            attended, late = found.get(d, (0, 0))
            out.append((d, attended, late))
        return out

    def absentees(self, day=None, class_name=None):
        day = day or date.today().isoformat()
        sql = ("SELECT * FROM students WHERE admission_number NOT IN "
               "(SELECT admission_number FROM attendance WHERE attendance_date = ?)")
        args = [day]
        if class_name:
            sql += " AND class_name = ?"; args.append(class_name)
        with self._lock:
            rows = self.conn.execute(sql + " ORDER BY name COLLATE NOCASE", args).fetchall()
        return [self._student(r) for r in rows]

    def student_report(self, date_from, date_to, class_name=None):
        """Per-student totals. A 'session day' is a day on which anyone in the class was recorded.
        Days before a student was registered are not counted against them."""
        students = self.get_students(class_name=class_name)
        with self._lock:
            session_rows = self.conn.execute(
                "SELECT s.class_name, a.attendance_date FROM attendance a JOIN students s "
                "ON s.admission_number = a.admission_number "
                "WHERE a.attendance_date BETWEEN ? AND ? GROUP BY s.class_name, a.attendance_date",
                (date_from, date_to)).fetchall()
            stat_rows = self.conn.execute(
                "SELECT admission_number, status, COUNT(*) FROM attendance "
                "WHERE attendance_date BETWEEN ? AND ? GROUP BY admission_number, status",
                (date_from, date_to)).fetchall()
        class_days = {}
        for r in session_rows:
            class_days.setdefault(r[0], []).append(r[1])
        stats = {}
        for r in stat_rows:
            stats.setdefault(r[0], {})[r[1]] = r[2]
        report = []
        for s in students:
            days = [d for d in class_days.get(s.class_name, []) if not s.created_at or d >= s.created_at]
            counts = stats.get(s.admission_number, {})
            present, late, excused = (counts.get(k, 0) for k in STATUSES)
            total_days = len(days)
            absent = max(0, total_days - present - late - excused)
            percent = round((present + late) / total_days * 100, 1) if total_days else None
            report.append({"admission_number": s.admission_number, "name": s.name,
                           "class_name": s.class_name, "days": total_days, "present": present,
                           "late": late, "excused": excused, "absent": absent, "percent": percent})
        return report

    # -------------------------------------------------------------- backup
    def backup(self, directory=None):
        directory = config.ensure_dir(directory or config.backup_dir())
        target = os.path.join(directory, f"attendance-{datetime.now():%Y%m%d-%H%M%S}.db")
        dest = sqlite3.connect(target)
        try:
            with self._lock:
                self.conn.backup(dest)
        finally:
            dest.close()
        return target
