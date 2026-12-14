"""Signed QR payloads.

A plain admission number in a QR code can be forged by anyone who can make a QR
code. Version 2 codes carry a short HMAC signature that only this installation can
produce:   QRA1:<admission number>:<signature>

Limits: a signature stops people inventing codes. It cannot stop a student from
sharing a photo of their own valid code, so use supervised scanning for high stakes.
"""
import hashlib
import hmac
import re
import secrets
from dataclasses import dataclass

PREFIX = "QRA1"
SIG_LENGTH = 12
ADMISSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/\-]{0,31}$")


class InvalidCode(ValueError):
    """Raised for unreadable or forged codes. `reason` is "format" or "forged"."""

    def __init__(self, reason, message):
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class ParsedCode:
    admission_number: str
    signed: bool


def new_secret():
    return secrets.token_hex(16)


def sign(secret, admission_number):
    digest = hmac.new(secret.encode(), admission_number.encode(), hashlib.sha256).hexdigest()
    return digest[:SIG_LENGTH]


def make_token(secret, admission_number):
    return f"{PREFIX}:{admission_number}:{sign(secret, admission_number)}"


def parse(raw, secret, accept_legacy=False):
    """Return ParsedCode, or raise InvalidCode."""
    text = (raw or "").strip()
    if not text:
        raise InvalidCode("format", "Empty code.")
    if text.startswith(PREFIX + ":"):
        parts = text.split(":")
        if len(parts) != 3 or not ADMISSION_RE.match(parts[1]):
            raise InvalidCode("format", "This QR code is damaged or not an attendance code.")
        if not hmac.compare_digest(parts[2], sign(secret, parts[1])):
            raise InvalidCode("forged", "This QR code is not valid for this system.")
        return ParsedCode(parts[1], True)
    if accept_legacy and ADMISSION_RE.match(text):
        return ParsedCode(text, False)
    raise InvalidCode("format", "This is not an attendance QR code.")
