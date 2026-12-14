import os
import sqlite3
from datetime import date, datetime, time, timedelta

import pytest

from qr_attendance.database import (Database, DuplicateError, ValidationError, compute_status)


def at(hour, minute=0, day=None):
    d = day or date(2026, 3, 10)
    return datetime.combine(d, time(hour, minute))


# ---------------------------------------------------------------- students
def test_add_and_find_student(db):
    s = db.add_student(" A-1 ", "  Ayesha   Khan ", "7A", "ayesha@example.com", "0300")
    assert s.admission_number == "A-1" and s.name == "Ayesha Khan"
    assert db.find_student("A-1").class_name == "7A"
    assert db.find_student("nobody") is None


def test_duplicate_admission_number(db):
    db.add_student("A-1", "One")
    with pytest.raises(DuplicateError):
        db.add_student("A-1", "Two")


@pytest.mark.parametrize("admission", ["", "  ", "has space", "a:b", "-leading", "x" * 33, "bad;drop", "../x"])
def test_bad_admission_numbers(db, admission):
    with pytest.raises(ValidationError):
        db.add_student(admission, "Name")


def test_name_and_email_validation(db):
    with pytest.raises(ValidationError):
        db.add_student("A-1", "   ")
    with pytest.raises(ValidationError):
        db.add_student("A-1", "x" * 81)
    with pytest.raises(ValidationError):
        db.add_student("A-1", "Name", email="not-an-email")


def test_sql_injection_is_just_text(db):
    s = db.add_student("A-1", "Robert'); DROP TABLE students;--")
    assert db.find_student("A-1").name == s.name
    assert len(db.get_students()) == 1


def test_search_treats_wildcards_literally(school):
    assert len(school.get_students("%")) == 0
    assert len(school.get_students("_")) == 0
    assert [s.name for s in school.get_students("khan")] == ["Ayesha Khan"]
    assert [s.admission_number for s in school.get_students("B-")] == ["B-1", "B-2"]


def test_filter_by_class_and_class_list(school):
    assert {s.admission_number for s in school.get_students(class_name="7B")} == {"B-1", "B-2"}
    assert school.classes() == ["7A", "7B"]


def test_update_and_delete_student(school):
    school.update_student("A-1", "Ayesha K.", "8A", "", "")
    assert school.find_student("A-1").class_name == "8A"
    with pytest.raises(ValidationError):
        school.update_student("missing", "X")
    school.mark_attendance("A-1", at(8))
    assert school.delete_student("A-1") is True
    assert school.find_student("A-1") is None
    assert school.get_attendance() == []          # records went with the student
    assert school.delete_student("A-1") is False


# --------------------------------------------------------------- attendance
def test_compute_status_boundaries():
    start = time(9, 0)
    assert compute_status(at(8, 59), start, 10) == "present"
    assert compute_status(at(9, 10), start, 10) == "present"      # exactly on the grace limit
    assert compute_status(at(9, 11), start, 10) == "late"
    assert compute_status(at(9, 1), start, 0) == "late"


def test_mark_present_then_late_by_time(school):
    on_time = school.mark_attendance("A-1", at(8, 55))
    late = school.mark_attendance("A-2", at(9, 30))
    assert on_time.ok and on_time.status == "present" and on_time.time == "08:55:00"
    assert late.ok and late.status == "late" and "late" in late.message


def test_settings_change_what_counts_as_late(school):
    school.set_setting("start_time", "08:00")
    school.set_setting("grace_minutes", "0")
    assert school.mark_attendance("A-1", at(8, 5)).status == "late"


def test_duplicate_scan_reports_original_time(school):
    school.mark_attendance("A-1", at(8, 30))
    again = school.mark_attendance("A-1", at(11, 0))
    assert not again.ok and again.code == "duplicate" and again.time == "08:30:00"
    assert len(school.get_attendance()) == 1


def test_same_student_can_attend_on_different_days(school):
    school.mark_attendance("A-1", at(8, day=date(2026, 3, 10)))
    assert school.mark_attendance("A-1", at(8, day=date(2026, 3, 11))).ok


def test_unknown_student(school):
    result = school.mark_attendance("ZZZ", at(8))
    assert not result.ok and result.code == "unknown"


def test_set_status_creates_and_updates(school):
    school.set_status("A-1", "2026-03-10", "excused", "Doctor")
    school.set_status("A-1", "2026-03-10", "present", "Corrected")
    records = school.get_attendance()
    assert len(records) == 1 and records[0].status == "present"
    assert records[0].method == "manual" and records[0].note == "Corrected"
    with pytest.raises(ValidationError):
        school.set_status("A-1", "2026-03-10", "absent")
    with pytest.raises(ValidationError):
        school.set_status("missing", "2026-03-10", "present")


def test_delete_record(school):
    school.mark_attendance("A-1", at(8))
    record = school.get_attendance()[0]
    assert school.delete_record(record.id) is True
    assert school.delete_record(record.id) is False


def test_attendance_filters(school):
    school.mark_attendance("A-1", at(8, day=date(2026, 3, 10)))
    school.mark_attendance("B-1", at(9, 40, day=date(2026, 3, 10)))
    school.mark_attendance("A-1", at(8, day=date(2026, 3, 12)))
    assert len(school.get_attendance()) == 3
    assert len(school.get_attendance(date_from="2026-03-11")) == 1
    assert len(school.get_attendance(date_to="2026-03-10")) == 2
    assert [r.admission_number for r in school.get_attendance(class_name="7B")] == ["B-1"]
    assert [r.admission_number for r in school.get_attendance(status="late")] == ["B-1"]
    assert len(school.get_attendance(search="ayesha")) == 2
    assert len(school.get_attendance(limit=1)) == 1
    assert school.get_attendance()[0].date == "2026-03-12"     # newest first


# ------------------------------------------------------------------ reports
def test_today_summary(school):
    day = date(2026, 3, 10)
    school.mark_attendance("A-1", at(8, day=day))
    school.mark_attendance("A-2", at(9, 45, day=day))
    school.set_status("B-1", day.isoformat(), "excused")
    s = school.today_summary(day.isoformat())
    assert (s["total"], s["present"], s["late"], s["excused"], s["absent"]) == (4, 1, 1, 1, 1)
    assert s["rate"] == 50.0


def test_summary_with_no_students(db):
    assert db.today_summary()["rate"] == 0.0


def test_daily_counts_fill_gaps_in_order(school):
    end = date(2026, 3, 10)
    school.mark_attendance("A-1", at(8, day=end))
    school.mark_attendance("A-2", at(9, 45, day=end))
    school.mark_attendance("A-1", at(8, day=end - timedelta(days=2)))
    counts = school.daily_counts(5, end=end)
    assert [c[0] for c in counts] == [(end - timedelta(days=i)).isoformat() for i in (4, 3, 2, 1, 0)]
    assert [c[1] for c in counts] == [0, 0, 1, 0, 2]
    assert counts[-1][2] == 1                                # one late on the last day


def test_absentees(school):
    day = date(2026, 3, 10)
    school.mark_attendance("A-1", at(8, day=day))
    names = [s.admission_number for s in school.absentees(day.isoformat())]
    assert names == ["A-2", "B-1", "B-2"] or sorted(names) == ["A-2", "B-1", "B-2"]
    assert [s.admission_number for s in school.absentees(day.isoformat(), "7A")] == ["A-2"]


def test_student_report_counts_and_percent(school):
    for d in (10, 11, 12):
        day = date(2026, 3, d)
        school.mark_attendance("A-1", at(8, day=day))                       # always there
    school.mark_attendance("A-2", at(8, day=date(2026, 3, 10)))
    school.mark_attendance("A-2", at(9, 50, day=date(2026, 3, 11)))         # late
    school.set_status("A-2", "2026-03-12", "excused")
    # backdate registration so every day counts
    school.conn.execute("UPDATE students SET created_at = '2026-01-01'")
    rows = {r["admission_number"]: r for r in school.student_report("2026-03-01", "2026-03-31", "7A")}
    assert set(rows) == {"A-1", "A-2"}
    assert (rows["A-1"]["days"], rows["A-1"]["present"], rows["A-1"]["absent"], rows["A-1"]["percent"]) == (3, 3, 0, 100.0)
    a2 = rows["A-2"]
    assert (a2["present"], a2["late"], a2["excused"], a2["absent"], a2["percent"]) == (1, 1, 1, 0, 66.7)


def test_report_does_not_blame_students_for_days_before_they_joined(db):
    db.add_student("OLD", "Old Student", "9A")
    db.mark_attendance("OLD", at(8, day=date(2026, 3, 10)))
    db.mark_attendance("OLD", at(8, day=date(2026, 3, 11)))
    db.add_student("NEW", "New Student", "9A")
    db.conn.execute("UPDATE students SET created_at = '2026-03-11' WHERE admission_number = 'NEW'")
    db.conn.execute("UPDATE students SET created_at = '2026-01-01' WHERE admission_number = 'OLD'")
    rows = {r["admission_number"]: r for r in db.student_report("2026-03-01", "2026-03-31")}
    assert rows["NEW"]["days"] == 1 and rows["NEW"]["absent"] == 1
    assert rows["OLD"]["days"] == 2 and rows["OLD"]["absent"] == 0


def test_report_percent_is_none_without_session_days(school):
    assert all(r["percent"] is None for r in school.student_report("2026-03-01", "2026-03-31"))


# ------------------------------------------------------------------- import
def test_csv_import_adds_and_reports_problems(db):
    db.add_student("EXIST", "Already Here")
    text = ("Admission Number,Name,Class,Email,Phone\n"
            "S1,Sana Malik,6A,sana@example.com,0300\n"
            "S2,Tariq,6A,,\n"
            "EXIST,Duplicate,6A,,\n"
            ",No Number,6A,,\n"
            "S3,Bad Mail,6A,nope,\n")
    result = db.import_students(text)
    assert result.added == 2
    assert [line for line, _ in result.skipped] == [4, 5, 6]
    assert db.find_student("S1").email == "sana@example.com"


def test_csv_import_needs_the_right_columns(db):
    with pytest.raises(ValidationError):
        db.import_students("foo,bar\n1,2\n")
    with pytest.raises(ValidationError):
        db.import_students("")


# ----------------------------------------------------------------- settings
def test_settings_defaults_and_save(db):
    assert db.get_setting("start_time") == "09:00"
    db.save_settings({"school_name": "Green School", "start_time": "08:30", "grace_minutes": "5",
                      "cooldown_seconds": "3", "camera_index": "1"})
    assert db.settings()["school_name"] == "Green School" and db.get_setting("grace_minutes") == "5"


@pytest.mark.parametrize("bad", [{"start_time": "25:00"}, {"start_time": "nine"}, {"grace_minutes": "-1"},
                                 {"grace_minutes": "abc"}, {"cooldown_seconds": "0"}, {"camera_index": "99"},
                                 {"school_name": "  "}])
def test_invalid_settings_are_rejected_and_nothing_is_saved(db, bad):
    values = {"school_name": "S", "start_time": "09:00", "grace_minutes": "10",
              "cooldown_seconds": "4", "camera_index": "0"}
    values.update(bad)
    with pytest.raises(ValidationError):
        db.save_settings(values)
    assert db.get_setting("school_name") == "My School"


def test_secret_is_created_once_and_persists(tmp_path):
    path = str(tmp_path / "a.db")
    first = Database(path)
    secret = first.secret()
    assert secret == first.secret()
    first.close()
    assert Database(path).secret() == secret


def test_token_for_verifies_with_the_same_database(school):
    from qr_attendance import security
    token = school.token_for("A-1")
    assert security.parse(token, school.secret()).admission_number == "A-1"


# -------------------------------------------------------- backup & migration
def test_backup_is_a_usable_copy(tmp_path):
    db = Database(str(tmp_path / "live.db"))
    db.add_student("A-1", "Ayesha")
    copy = db.backup(str(tmp_path / "backups"))
    assert os.path.exists(copy)
    assert Database(copy).find_student("A-1").name == "Ayesha"


V1_SCHEMA = """
CREATE TABLE students (id INTEGER PRIMARY KEY AUTOINCREMENT, admission_number TEXT UNIQUE NOT NULL, name TEXT NOT NULL);
CREATE TABLE attendance (id INTEGER PRIMARY KEY AUTOINCREMENT, admission_number TEXT NOT NULL,
    attendance_date TEXT NOT NULL, attendance_time TEXT NOT NULL, UNIQUE(admission_number, attendance_date));
"""


def test_database_from_version_1_is_upgraded_without_losing_data(tmp_path):
    path = str(tmp_path / "old.db")
    old = sqlite3.connect(path)
    old.executescript(V1_SCHEMA)
    old.execute("INSERT INTO students (admission_number, name) VALUES ('1001', 'Old Student')")
    old.execute("INSERT INTO attendance (admission_number, attendance_date, attendance_time) "
                "VALUES ('1001', '2025-01-05', '08:15:00')")
    old.commit(); old.close()

    db = Database(path)
    assert db.conn.execute("PRAGMA user_version").fetchone()[0] == 2
    student = db.find_student("1001")
    assert student.name == "Old Student" and student.class_name == ""
    record = db.get_attendance()[0]
    assert (record.date, record.time, record.status, record.method) == ("2025-01-05", "08:15:00", "present", "qr")
    # and the upgraded database is fully usable
    db.add_student("1002", "New Student", "5A")
    assert db.mark_attendance("1002", at(8)).ok
    assert db.mark_attendance("1001", at(8)).ok
    assert not db.mark_attendance("1001", at(10)).ok
    db.set_status("1001", "2025-01-05", "late")
    assert db.get_attendance(date_to="2025-01-05")[0].status == "late"
    db.close()
    Database(path).close()          # opening again must not try to migrate again


def test_status_check_constraint_rejects_junk_on_new_databases(db):
    db.add_student("A-1", "A")
    with pytest.raises(sqlite3.IntegrityError):
        db.conn.execute("INSERT INTO attendance (admission_number, attendance_date, attendance_time, status) "
                        "VALUES ('A-1', '2026-01-01', '08:00:00', 'weird')")
