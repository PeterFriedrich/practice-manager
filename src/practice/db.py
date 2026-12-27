"""SQLite store for clients, students, inquiries and sessions.

The database file holds real data, so it lives in the private repo:
set PRACTICE_DB, or it defaults to data/raw/private/practice.sqlite.
"""
import os
import sqlite3
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema.sql")
DEFAULT_DB = Path("data/raw/private/practice.sqlite")


def connect(path=None):
    path = path or os.environ.get("PRACTICE_DB") or DEFAULT_DB
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA.read_text())
    return conn


def add_client(conn, name, *, email=None, phone=None, kind="tutoring", notes=None, students=()):
    """Add a client and, optionally, their students in one transaction. Returns the client id."""
    name = name.strip()
    if not name:
        raise ValueError("client name is required")
    with conn:
        cur = conn.execute(
            "INSERT INTO client (name, email, phone, kind, notes) VALUES (?, ?, ?, ?, ?)",
            (name, email, phone, kind, notes),
        )
        client_id = cur.lastrowid
        for student in students:
            _insert_student(conn, client_id, student)
    return client_id


def add_student(conn, client_id, name, *, grade=None, notes=None):
    with conn:
        return _insert_student(conn, client_id, {"name": name, "grade": grade, "notes": notes})


def _insert_student(conn, client_id, student):
    name = student["name"].strip()
    if not name:
        raise ValueError("student name is required")
    cur = conn.execute(
        "INSERT INTO student (client_id, name, grade, notes) VALUES (?, ?, ?, ?)",
        (client_id, name, student.get("grade"), student.get("notes")),
    )
    return cur.lastrowid


def add_inquiry(conn, contact_name, *, received_on=None, source=None, classes=(), notes=None):
    """classes: iterable of (class, subject) pairs."""
    with conn:
        cur = conn.execute(
            "INSERT INTO inquiry (contact_name, received_on, source, notes) VALUES (?, ?, ?, ?)",
            (contact_name.strip(), received_on, source, notes),
        )
        inquiry_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO inquiry_subject (inquiry_id, class, subject) VALUES (?, ?, ?)",
            [(inquiry_id, c, s) for c, s in classes],
        )
    return inquiry_id


def convert_inquiry(conn, inquiry_id, client_id):
    """Mark an inquiry converted and link it to the client it became [lead conversion]."""
    with conn:
        cur = conn.execute(
            "UPDATE inquiry SET client_id = ?, status = 'converted' WHERE id = ?",
            (client_id, inquiry_id),
        )
        if cur.rowcount != 1:
            raise LookupError(f"no inquiry {inquiry_id}")


def add_session(conn, client_id, student_ids, *, held_on, hours, rate_cents,
                received_cents=None, location=None, class_=None, subject=None,
                topics=None, travel_cost_cents=0):
    if not student_ids:
        raise ValueError("a session needs at least one student")
    with conn:
        cur = conn.execute(
            """INSERT INTO session (client_id, held_on, hours, rate_cents, received_cents,
                   location, class, subject, topics, travel_cost_cents)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (client_id, held_on, hours, rate_cents, received_cents, location,
             class_, subject, topics, travel_cost_cents),
        )
        session_id = cur.lastrowid
        conn.executemany(
            "INSERT INTO session_student (session_id, student_id) VALUES (?, ?)",
            [(session_id, s) for s in student_ids],
        )
    return session_id


def client_record(conn, client_id):
    """One client with their students, inquiries and sessions, plus money totals."""
    client = conn.execute("SELECT * FROM client WHERE id = ?", (client_id,)).fetchone()
    if client is None:
        raise LookupError(f"no client {client_id}")
    students = conn.execute(
        "SELECT * FROM student WHERE client_id = ? ORDER BY name", (client_id,)
    ).fetchall()
    inquiries = conn.execute(
        """SELECT i.*, group_concat(s.class, ', ') AS classes
           FROM inquiry i LEFT JOIN inquiry_subject s ON s.inquiry_id = i.id
           WHERE i.client_id = ? GROUP BY i.id ORDER BY i.received_on""",
        (client_id,),
    ).fetchall()
    sessions = conn.execute(
        """SELECT se.*, CAST(round(se.hours * se.rate_cents) AS INTEGER) AS billed_cents,
                  group_concat(st.name, ', ') AS students
           FROM session se
           JOIN session_student ss ON ss.session_id = se.id
           JOIN student st ON st.id = ss.student_id
           WHERE se.client_id = ? GROUP BY se.id ORDER BY se.held_on""",
        (client_id,),
    ).fetchall()
    billed = sum(s["billed_cents"] for s in sessions)
    received = sum(s["received_cents"] or 0 for s in sessions)
    return {
        "client": dict(client),
        "students": [dict(r) for r in students],
        "inquiries": [dict(r) for r in inquiries],
        "sessions": [dict(r) for r in sessions],
        "billed_cents": billed,
        "received_cents": received,
        "owing_cents": sum(s["billed_cents"] for s in sessions if s["received_cents"] is None),
        "projects": projects(conn, client_id),
    }


def add_project(conn, client_id, name, *, status="talking", agreed_price_cents=None, agreement_note=None):
    with conn:
        return conn.execute(
            "INSERT INTO project (client_id, name, status, agreed_price_cents, agreement_note) VALUES (?, ?, ?, ?, ?)",
            (client_id, name.strip(), status, agreed_price_cents, agreement_note),
        ).lastrowid


def _minutes(start, end):
    (h1, m1), (h2, m2) = (map(int, t.split(":")) for t in (start, end))
    minutes = (h2 * 60 + m2) - (h1 * 60 + m1)
    if minutes <= 0:
        raise ValueError(f"end {end} is not after start {start}")
    return minutes


def add_work_session(conn, project_id, *, worked_on, start_time=None, end_time=None, minutes=None,
                     part=None, notes=None):
    """Log time on a fixed-fee project. Give start and end (HH:MM), or minutes."""
    if start_time and end_time:
        minutes = _minutes(start_time, end_time)
    if not minutes:
        raise ValueError("give start and end times, or minutes")
    with conn:
        return conn.execute(
            """INSERT INTO work_session (project_id, worked_on, start_time, end_time, minutes, part, notes)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (project_id, worked_on, start_time, end_time, minutes, part, notes),
        ).lastrowid


def add_payment(conn, project_id, *, paid_on, amount_cents, notes=None):
    with conn:
        return conn.execute(
            "INSERT INTO payment (project_id, paid_on, amount_cents, notes) VALUES (?, ?, ?, ?)",
            (project_id, paid_on, amount_cents, notes),
        ).lastrowid


def projects(conn, client_id):
    """A client's fixed-fee projects with their work log, payments, and what is owed."""
    out = []
    for p in conn.execute("SELECT * FROM project WHERE client_id = ? ORDER BY created_on, id", (client_id,)):
        p = dict(p)
        p["work"] = [dict(r) for r in conn.execute(
            "SELECT * FROM work_session WHERE project_id = ? ORDER BY worked_on, start_time", (p["id"],))]
        p["payments"] = [dict(r) for r in conn.execute(
            "SELECT * FROM payment WHERE project_id = ? ORDER BY paid_on", (p["id"],))]
        p["minutes"] = sum(w["minutes"] for w in p["work"])
        p["paid_cents"] = sum(x["amount_cents"] for x in p["payments"])
        price = p["agreed_price_cents"]
        p["owing_cents"] = None if price is None else max(price - p["paid_cents"], 0)
        p["per_hour_cents"] = None if price is None or not p["minutes"] else round(price * 60 / p["minutes"])
        out.append(p)
    return out
