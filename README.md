# QR Code Attendance System

A desktop attendance app for schools, classes and training centres. Register students, print ID cards with signed QR codes, scan them with a webcam, and see who is present, late or absent, with reports and CSV export.

**Stack:** Python · Tkinter · OpenCV · SQLite · qrcode · Pillow

## Features

- **Dashboard** with today's totals (present, late, excused, absent), a 14-day trend chart and recent scans.
- **Live scanner** using the webcam. It reads several codes per frame, shows a green or red overlay, beeps, and ignores repeat scans within a cooldown.
- **Manual marking** for students who forgot their card, with an optional note and an excused status.
- **Students**: add, edit, delete, search, filter by class, bulk import from CSV.
- **ID cards**: one QR PNG per student, or an A4 PDF of cards (8 per page) ready to print.
- **Late detection**: set a start time and grace period; scans after that are marked late.
- **Records**: filter by date range, class, status or student; change a status or delete a record.
- **Reports**: per-student attendance rate and absentee lists; export records, summaries and students to CSV.
- **Settings**: school name, start time, grace period, scan cooldown, camera index, sound, light or dark theme, one-click database backup.

## Security model

Each QR code carries `QRA1:<admission>:<12-hex HMAC-SHA256 tag>`. The secret is generated on first run and stored in the database settings, so a code cannot be forged by typing a student's number into any QR generator. Plain-number codes from the original version are rejected unless you switch on **Accept legacy codes** in Settings.

Limits: a printed code can still be photographed and shared, so this stops forged codes, not lent cards. The secret lives in `database/attendance.db`, so keep that file and its backups private. Regenerating the database means reprinting cards.

## Setup

```bash
git clone https://github.com/farhatullah119/QR-Code-Attendance-System-.git
cd QR-Code-Attendance-System-
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

On Debian/Ubuntu, Tkinter is a separate package: `sudo apt install python3-tk`.

## Upgrading from the original version

Keep your existing `database/attendance.db`. On first start it is migrated in place (schema v2) and no data is lost. Old plain-number QR codes need reprinting, or enable the legacy option.

## CSV import format

```csv
admission_number,name,class
1001,Ayesha Khan,10-A
1002,Bilal Ahmed,10-B
```

Duplicates and invalid rows are skipped and reported. Exports neutralise spreadsheet formulas (cells beginning with `=`, `+`, `-`, `@`).

## Configuration

Folders default to the project directory and can be overridden with `ATTENDANCE_DB`, `ATTENDANCE_QR_DIR`, `ATTENDANCE_EXPORT_DIR` and `ATTENDANCE_BACKUP_DIR`.

## Project structure

```
main.py                  entry point
qr_attendance/
  database.py            SQLite layer, migrations, settings, reports
  security.py            signed QR payloads
  qrcodes.py             QR rendering, ID cards, PDF sheets
  scanning.py            detection, cooldown, camera thread
  reports.py             CSV export
  ui/                    Tkinter views (dashboard, scanner, students, records, reports, settings)
tests/                   pytest suite for all non-GUI logic
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest
```

93 tests cover the database, migration, signing, late rules, reports, QR and card generation, and the scan cooldown.

## Status and honesty notes

- The Tkinter interface was written and type-checked, but I could not launch it in the environment this version was built in (no display or Tk), so it has **not been seen running**. Please run it once and report any layout issue.
- There are no screenshots yet. Add your own under `docs/` and link them here.
- The webcam scanner needs a real camera and was not tested against one.

## License

MIT © Farhat Ullah
