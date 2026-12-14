import re

import cv2
import numpy as np
import pytest
from PIL import Image

from qr_attendance import qrcodes, scanning
from qr_attendance import security
from tests.test_database import at


class FakeClock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def frame_with(*tokens, box=8):
    """A webcam-like frame with QR codes placed on a grey background."""
    frame = np.full((720, 1280, 3), 110, np.uint8)
    x = 80
    for token in tokens:
        img = np.asarray(qrcodes.render_qr(token, box=box))[:, :, ::-1]
        frame[150:150 + img.shape[0], x:x + img.shape[1]] = img
        x += img.shape[1] + 120
    return frame


# ------------------------------------------------------------------ decoding
def test_decode_signed_token_from_a_frame(school):
    token = school.token_for("A-1")
    assert [d.text for d in scanning.decode_frame(frame_with(token))] == [token]


def test_decode_two_codes_in_one_frame(school):
    t1, t2 = school.token_for("A-1"), school.token_for("B-2")
    texts = {d.text for d in scanning.decode_frame(frame_with(t1, t2))}
    assert texts == {t1, t2}


def test_decode_blank_frame_finds_nothing():
    assert scanning.decode_frame(np.full((480, 640, 3), 120, np.uint8)) == []


def test_annotate_draws_on_the_frame(school):
    frame = frame_with(school.token_for("A-1"))
    dets = scanning.decode_frame(frame)
    before = frame.copy()
    scanning.annotate(frame, dets)
    assert not np.array_equal(before, frame)


# ---------------------------------------------------------- scan processing
def test_signed_scan_marks_attendance(school):
    p = scanning.ScanProcessor(school, FakeClock())
    event = p.handle(school.token_for("A-1"), at(8, 30))
    assert event.ok and event.kind == "marked" and event.student.name == "Ayesha Khan"
    assert school.get_attendance()[0].method == "qr"


def test_same_code_is_ignored_during_cooldown_then_reports_duplicate(school):
    clock = FakeClock()
    p = scanning.ScanProcessor(school, clock)
    token = school.token_for("A-1")
    assert p.handle(token, at(8)).ok
    clock.now += 1
    assert p.handle(token, at(8)) is None                  # camera sees the same card again
    clock.now += 10
    again = p.handle(token, at(8, 5))
    assert again.kind == "duplicate" and not again.ok


def test_cooldown_is_per_code(school):
    p = scanning.ScanProcessor(school, FakeClock())
    assert p.handle(school.token_for("A-1"), at(8)).ok
    assert p.handle(school.token_for("A-2"), at(8)).ok


def test_forged_and_foreign_codes_never_mark_anyone(school):
    p = scanning.ScanProcessor(school, FakeClock())
    fake = security.make_token("attacker-secret", "A-1")
    assert p.handle(fake, at(8)).kind == "forged"
    assert p.handle("A-1", at(8)).kind == "format"          # plain number: legacy mode is off
    assert p.handle("https://example.com", at(8)).kind == "format"
    assert school.get_attendance() == []


def test_legacy_plain_codes_work_only_when_enabled(school):
    school.set_setting("accept_legacy", "1")
    p = scanning.ScanProcessor(school, FakeClock())
    assert p.handle("A-1", at(8)).ok


def test_signed_code_for_a_deleted_student_is_unknown(school):
    token = school.token_for("A-1")
    school.delete_student("A-1")
    event = scanning.ScanProcessor(school, FakeClock()).handle(token, at(8))
    assert event.kind == "unknown" and not event.ok


def test_manual_entry_accepts_admission_numbers_and_tokens(school):
    p = scanning.ScanProcessor(school, FakeClock())
    assert p.handle_manual("  A-1 ", at(8)).ok
    assert p.handle_manual(school.token_for("A-2"), at(8)).ok
    assert p.handle_manual("NOPE", at(8)).kind == "unknown"
    assert p.handle_manual("   ") is None
    methods = {r.admission_number: r.method for r in school.get_attendance()}
    assert methods == {"A-1": "manual", "A-2": "qr"}


def test_camera_worker_reports_a_missing_camera():
    worker = scanning.CameraWorker(index=97)
    worker.start()
    worker.join(timeout=10)
    assert worker.error and "camera" in worker.error.lower()
    assert worker.latest() == (None, [])


# --------------------------------------------------------------- QR images
def test_render_qr_uses_whole_pixels_per_module():
    img = qrcodes.render_qr("hello", box=7, border=3)
    assert img.width == img.height and img.width % 7 == 0
    colours = {c for _, c in img.getcolors()}
    assert colours == {(0, 0, 0), (255, 255, 255)}


def test_rendered_qr_decodes_back():
    for ec in "LMQH":
        img = np.asarray(qrcodes.render_qr("QRA1:S-42:0123456789ab", box=6, ec=ec))[:, :, ::-1]
        text, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
        assert text == "QRA1:S-42:0123456789ab", ec


@pytest.mark.parametrize("raw,expected", [("A-1", "A-1"), ("12/34", "12_34"), ("../x", ".._x"), ("", "student")])
def test_safe_filename(raw, expected):
    assert qrcodes.safe_filename(raw) == expected


def test_saved_qr_stays_inside_the_folder_and_decodes(school, tmp_path):
    student = school.add_student("X/1", "Slash Student")
    path = qrcodes.save_student_qr(school, student, str(tmp_path))
    assert path.startswith(str(tmp_path)) and path.endswith("X_1.png")
    img = cv2.imread(path)
    assert cv2.QRCodeDetector().detectAndDecode(img)[0] == school.token_for("X/1")


def test_id_card_qr_is_scannable(school):
    student = school.find_student("A-1")
    card = qrcodes.make_card(student, school.token_for("A-1"), "Green Valley High School")
    assert card.size == (640, 400)
    arr = np.asarray(card)[:, :, ::-1]
    arr = cv2.resize(arr, None, fx=2, fy=2, interpolation=cv2.INTER_NEAREST)
    assert cv2.QRCodeDetector().detectAndDecode(arr)[0] == school.token_for("A-1")


def test_card_handles_very_long_names():
    from qr_attendance.database import Student
    student = Student("A-1", "Muhammad " * 12, "10-Science-Morning-Section")
    card = qrcodes.make_card(student, "QRA1:A-1:abc", "An Extremely Long School Name " * 3)
    assert card.size == (640, 400)


def test_card_sheet_pdf_paginates(school, tmp_path):
    for i in range(10):
        school.add_student(f"P-{i}", f"Pupil {i}", "6A")
    students = school.get_students()                      # 14 students, 8 per page -> 2 pages
    path = qrcodes.save_card_sheet(school, students, str(tmp_path / "cards.pdf"))
    data = open(path, "rb").read()
    assert data.startswith(b"%PDF") and len(re.findall(rb"/Type\s*/Page(?!s)", data)) == 2


def test_card_sheet_needs_students(db, tmp_path):
    with pytest.raises(ValueError):
        qrcodes.save_card_sheet(db, [], str(tmp_path / "x.pdf"))
