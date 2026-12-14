import csv

import pytest

from qr_attendance import reports
from qr_attendance.database import Student
from tests.test_database import at


@pytest.mark.parametrize("raw,safe", [("=1+1", "'=1+1"), ("+cmd", "'+cmd"), ("-5", "'-5"), ("@SUM(A1)", "'@SUM(A1)"),
                                      ("Ayesha", "Ayesha"), ("", ""), (None, "")])
def test_csv_safe(raw, safe):
    assert reports.csv_safe(raw) == safe


def read(path):
    with open(path, newline="", encoding="utf-8-sig") as f:
        return list(csv.reader(f))


def test_export_records(school, tmp_path):
    school.add_student("E-1", "=HYPERLINK(\"http://evil\")", "7A")
    school.mark_attendance("A-1", at(8))
    school.mark_attendance("E-1", at(9, 40))
    rows = read(reports.export_records(school.get_attendance(), str(tmp_path / "r.csv")))
    assert rows[0][:3] == ["Admission Number", "Student Name", "Class"]
    assert len(rows) == 3
    assert all(not cell.startswith("=") for row in rows for cell in row)
    assert {r[5] for r in rows[1:]} == {"present", "late"}


def test_export_summary_and_students(school, tmp_path):
    school.mark_attendance("A-1", at(8))
    rows = read(reports.export_summary(school.student_report("2026-03-01", "2026-03-31"), str(tmp_path / "s.csv")))
    assert rows[0][-1] == "Attendance %" and len(rows) == 5
    rows = read(reports.export_students([Student("1", "N", "C", "e@x.com", "1")], str(tmp_path / "st.csv")))
    assert rows[1] == ["1", "N", "C", "e@x.com", "1"]


def test_exported_students_can_be_imported_again(school, tmp_path):
    from qr_attendance.database import Database
    path = reports.export_students(school.get_students(), str(tmp_path / "st.csv"))
    fresh = Database(":memory:")
    result = fresh.import_students(open(path, encoding="utf-8-sig").read())
    assert result.added == 4 and not result.skipped
