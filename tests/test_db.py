"""Client record store (src/practice/db.py). Fixtures are made up."""

import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from practice import db  # noqa: E402


@pytest.fixture
def conn(tmp_path):
    return db.connect(tmp_path / "test.sqlite")


def test_parent_inquiry_links_to_child_sessions(conn):
    """The case the old sheets lost: a parent asks, the child is taught."""
    inq = db.add_inquiry(conn, "Pat Parent", received_on="2026-01-05", source="kijiji",
                         classes=[("Math 20-1", "math"), ("Physics 20", "physics")])
    client = db.add_client(conn, "Pat Parent", students=[{"name": "Kid A"}, {"name": "Kid B"}])
    db.convert_inquiry(conn, inq, client)
    kid_a, kid_b = [s["id"] for s in db.client_record(conn, client)["students"]]
    db.add_session(conn, client, [kid_a], held_on="2026-01-10", hours=1.5, rate_cents=4000,
                   received_cents=6000)
    db.add_session(conn, client, [kid_a, kid_b], held_on="2026-01-17", hours=1, rate_cents=5000)

    rec = db.client_record(conn, client)
    assert rec["inquiries"][0]["status"] == "converted"
    assert rec["inquiries"][0]["classes"] == "Math 20-1, Physics 20"
    assert [s["students"] for s in rec["sessions"]] == ["Kid A", "Kid A, Kid B"]
    assert rec["billed_cents"] == 6000 + 5000
    assert rec["received_cents"] == 6000
    assert rec["owing_cents"] == 5000


def test_session_rejects_student_of_another_client(conn):
    a = db.add_client(conn, "Family A", students=[{"name": "A1"}])
    b = db.add_client(conn, "Family B", students=[{"name": "B1"}])
    b1 = db.client_record(conn, b)["students"][0]["id"]
    with pytest.raises(sqlite3.IntegrityError, match="different client"):
        db.add_session(conn, a, [b1], held_on="2026-02-01", hours=1, rate_cents=3000)
    assert db.client_record(conn, a)["sessions"] == []  # the failed insert rolled back


def test_converted_inquiry_needs_a_client(conn):
    inq = db.add_inquiry(conn, "Someone")
    with pytest.raises(sqlite3.IntegrityError):
        db.convert_inquiry(conn, inq, None)


def test_blank_names_rejected_and_client_not_half_written(conn):
    with pytest.raises(ValueError):
        db.add_client(conn, "   ")
    with pytest.raises(ValueError):
        db.add_client(conn, "Family C", students=[{"name": " "}])
    assert conn.execute("SELECT count(*) FROM client").fetchone()[0] == 0


def test_unknown_client_is_an_error(conn):
    with pytest.raises(LookupError):
        db.client_record(conn, 999)
