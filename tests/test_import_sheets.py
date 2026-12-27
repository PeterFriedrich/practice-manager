"""Sheet importer (src/practice/import_sheets.py). Workbooks here are made up."""

import json
import sys
from datetime import datetime
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from practice import db, import_sheets  # noqa: E402

S_HEAD = ["client_id", "Names", "Date", "Day", "2024_count", "Hours", "Rate / h", "Location", "nom_total",
          "Paid?", "actual_tot", "class", "subject", "cumulative_earn", "travel_cost", "Topics"]
I_HEAD = ["user_id", "name", "date", "day", "time", "hour", "class", "subject", "converted"]


def _book(path, sheet, header, rows):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for r in rows:
        ws.append(r)
    wb.save(path)
    return path


def _s(name, day, hours, rate, paid, actual, cls="Math 20-1"):
    return [None, name, datetime(2026, 1, day), "", 0, hours, rate, "Online", None, paid, actual, cls, "math", None, 0, ""]


@pytest.fixture
def files(tmp_path):
    sessions = _book(tmp_path / "s.xlsx", "sessions", S_HEAD, [
        _s("Kid A", 1, 1, 40, True, 40),
        _s("kid a ", 2, 1.5, 40, True, None),           # same student after trim/casefold; paid, no amount
        _s("A/B", 3, 2, 40, False, None),               # shared session, both kids, unpaid
        _s("Walk In", 4, 1, 30, True, 25),              # not in aliases: own client
        [None, "Fix", datetime(2026, 1, 5), "", 0, None, -40, "WRONG pay", 0, True, None, None, None, None, 0, None],
    ])
    inquiries = _book(tmp_path / "i.xlsx", "chats", I_HEAD, [
        [1, "Pat Parent", datetime(2025, 12, 20), "", "", 0, "math_20", "math", True],
        [1, "Pat Parent", datetime(2025, 12, 20), "", "", 0, "chem_20", "chem", True],
        [2, "Same Id", None, "", "", 0, "physics_20", "physics", None],
        [2, "Other Person", datetime(2026, 1, 9), "", "", 0, "math_31", "math", True],  # id reused by mistake
    ])
    aliases = tmp_path / "aliases.json"
    aliases.write_text(json.dumps({"clients": [{
        "name": "Pat Parent", "students": ["A", "B"], "inquiry_ids": [1],
        "session_names": {"Kid A": ["A"], "A/B": ["A", "B"]}}]}))
    return sessions, inquiries, aliases


def test_import_links_and_reports(files, tmp_path):
    dbfile = tmp_path / "p.sqlite"
    report = import_sheets.run(*files, dbfile)
    assert report["sessions"] == 4 and report["clients"] == 2 and report["inquiries"] == 3
    assert [s["row"] for s in report["skipped"]] == [6]  # the correction row is listed, not dropped silently
    conn = db.connect(dbfile)
    rec = db.client_record(conn, 1)
    assert [s["students"] for s in rec["sessions"]] == ["A", "A", "A, B"]
    assert rec["billed_cents"] == 4000 + 6000 + 8000
    assert rec["received_cents"] == 4000 + 6000      # paid-with-no-amount counts as hours x rate
    assert rec["owing_cents"] == 8000
    assert set(rec["inquiries"][0]["classes"].split(", ")) == {"math_20", "chem_20"} and rec["inquiries"][0]["status"] == "converted"
    notes = [r[0] for r in conn.execute("SELECT notes FROM inquiry WHERE client_id IS NULL ORDER BY id")]
    assert notes == ["sheet user_id 2", "sheet user_id 2; sheet marked converted, student not identified"]


def test_refuses_to_import_twice(files, tmp_path):
    dbfile = tmp_path / "p.sqlite"
    import_sheets.run(*files, dbfile)
    with pytest.raises(SystemExit):
        import_sheets.run(*files, dbfile)
