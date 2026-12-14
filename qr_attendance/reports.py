"""CSV export. Text cells that could be run as spreadsheet formulas are neutralised."""
import csv

DANGEROUS = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value):
    text = "" if value is None else str(value)
    return "'" + text if text.startswith(DANGEROUS) else text


def export_records(records, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["Admission Number", "Student Name", "Class", "Date", "Time", "Status", "Method", "Note"])
        for r in records:
            writer.writerow([csv_safe(r.admission_number), csv_safe(r.name), csv_safe(r.class_name),
                             r.date, r.time, r.status, r.method, csv_safe(r.note)])
    return path


def export_summary(rows, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["Admission Number", "Student Name", "Class", "Session Days",
                         "Present", "Late", "Excused", "Absent", "Attendance %"])
        for r in rows:
            writer.writerow([csv_safe(r["admission_number"]), csv_safe(r["name"]), csv_safe(r["class_name"]),
                             r["days"], r["present"], r["late"], r["excused"], r["absent"],
                             "" if r["percent"] is None else r["percent"]])
    return path


def export_students(students, path):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["admission_number", "name", "class", "email", "phone"])
        for s in students:
            writer.writerow([csv_safe(s.admission_number), csv_safe(s.name), csv_safe(s.class_name),
                             csv_safe(s.email), csv_safe(s.phone)])
    return path
