"""QR image rendering and printable ID cards. Uses `qrcode` only for the module matrix."""
import os
import re

import numpy as np
import qrcode
from qrcode import constants as qr_constants
from PIL import Image, ImageDraw, ImageFont

from . import config

EC_LEVELS = {"L": qr_constants.ERROR_CORRECT_L, "M": qr_constants.ERROR_CORRECT_M,
             "Q": qr_constants.ERROR_CORRECT_Q, "H": qr_constants.ERROR_CORRECT_H}
FONT_CANDIDATES = ["DejaVuSans.ttf", "DejaVuSans-Bold.ttf", "segoeui.ttf", "arial.ttf", "Arial.ttf",
                   "Helvetica.ttc", "NotoSans-Regular.ttf"]
BOLD_CANDIDATES = ["DejaVuSans-Bold.ttf", "segoeuib.ttf", "arialbd.ttf", "Arial Bold.ttf", "NotoSans-Bold.ttf"]


def safe_filename(text):
    """Admission numbers may contain '/', so never use them raw in a path."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", text) or "student"


def make_matrix(data, ec="M", border=4):
    qr = qrcode.QRCode(error_correction=EC_LEVELS[ec], box_size=1, border=border)
    qr.add_data(data)
    qr.make(fit=True)
    return np.array(qr.get_matrix(), dtype=bool)


def render_qr(data, box=10, border=4, fg="#000000", bg="#ffffff", ec="M"):
    """Crisp QR image: each module is exactly `box` pixels square."""
    matrix = make_matrix(data, ec, border)
    scaled = np.kron(matrix, np.ones((box, box), dtype=bool))
    image = Image.new("RGB", scaled.shape[::-1], bg)
    image.paste(Image.new("RGB", image.size, fg), mask=Image.fromarray((scaled * 255).astype(np.uint8)))
    return image


def _font(size, bold=False):
    for name in (BOLD_CANDIDATES if bold else FONT_CANDIDATES):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _fit(draw, text, font_size, max_width, bold=False):
    """Shrink text until it fits, then trim with an ellipsis as a last resort."""
    size = font_size
    while size > 12:
        font = _font(size, bold)
        if draw.textlength(text, font=font) <= max_width:
            return font, text
        size -= 2
    font = _font(12, bold)
    while text and draw.textlength(text + "…", font=font) > max_width:
        text = text[:-1]
    return font, text + "…"


def save_student_qr(db, student, directory=None, box=12):
    directory = config.ensure_dir(directory or config.qr_dir())
    path = os.path.join(directory, safe_filename(student.admission_number) + ".png")
    render_qr(db.token_for(student.admission_number), box=box).save(path)
    return path


def make_card(student, token, school_name, size=(640, 400)):
    """A single ID card with the school name, student details and the signed QR code."""
    w, h = size
    card = Image.new("RGB", size, "#ffffff")
    d = ImageDraw.Draw(card)
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=24, outline="#c7d2e0", width=3, fill="#ffffff")
    d.rounded_rectangle([0, 0, w - 1, 84], radius=24, fill="#17365d")
    d.rectangle([0, 60, w - 1, 84], fill="#17365d")
    font, text = _fit(d, school_name, 34, w - 48, bold=True)
    d.text((24, 42), text, font=font, fill="#ffffff", anchor="lm")

    qr_side = h - 84 - 40
    qr = render_qr(token, box=max(1, qr_side // 29), border=2).resize((qr_side, qr_side), Image.Resampling.NEAREST)
    card.paste(qr, (w - qr_side - 24, 84 + 20))

    left, text_w = 28, w - qr_side - 24 - 28 - 20
    y = 84 + 34
    font, text = _fit(d, student.name, 36, text_w, bold=True)
    d.text((left, y), text, font=font, fill="#0f172a")
    y += 62
    if student.class_name:
        font, text = _fit(d, f"Class {student.class_name}", 26, text_w)
        d.text((left, y), text, font=font, fill="#334155")
        y += 44
    d.text((left, y), "Admission No.", font=_font(20), fill="#64748b")
    font, text = _fit(d, student.admission_number, 32, text_w, bold=True)
    d.text((left, y + 26), text, font=font, fill="#17365d")
    d.text((left, h - 44), "Show this code to the scanner", font=_font(18), fill="#64748b")
    return card


def save_card_sheet(db, students, path, school_name=None, columns=2, rows=4):
    """A4 PDF, several cards per page, ready to print and cut."""
    if not students:
        raise ValueError("There are no students to print.")
    school = school_name or db.get_setting("school_name")
    page_w, page_h, margin, gap = 1240, 1754, 60, 24
    card_w = (page_w - 2 * margin - (columns - 1) * gap) // columns
    card_h = (page_h - 2 * margin - (rows - 1) * gap) // rows
    per_page = columns * rows
    pages = []
    for start in range(0, len(students), per_page):
        page = Image.new("RGB", (page_w, page_h), "#ffffff")
        for i, student in enumerate(students[start:start + per_page]):
            card = make_card(student, db.token_for(student.admission_number), school, (card_w, card_h))
            col, row = i % columns, i // columns
            page.paste(card, (margin + col * (card_w + gap), margin + row * (card_h + gap)))
        pages.append(page)
    config.ensure_dir(os.path.dirname(os.path.abspath(path)))
    pages[0].save(path, "PDF", save_all=True, append_images=pages[1:], resolution=150)
    return path
