import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from qr_attendance.database import Database  # noqa: E402


@pytest.fixture
def db():
    database = Database(":memory:")
    yield database
    database.close()


@pytest.fixture
def school(db):
    """A small school: two classes, a few students."""
    db.add_student("A-1", "Ayesha Khan", "7A")
    db.add_student("A-2", "Bilal Ahmed", "7A")
    db.add_student("B-1", "Chandni Devi", "7B")
    db.add_student("B-2", "Daud Shah", "7B")
    return db
