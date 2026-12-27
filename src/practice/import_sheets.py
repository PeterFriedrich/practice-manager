"""One-off import of the old Google Sheets exports into the practice database.

    python -m practice.import_sheets SESSIONS.xlsx INQUIRIES.xlsx ALIASES.json [DB]

The exports and the alias file are private (data/raw/private/). Names never appear here:
the alias file says which session names are one client and which students each row covers.
Every row that is skipped or adjusted is listed in the report; nothing is dropped silently.
"""
import json
import sys
from datetime import datetime

import openpyxl

from practice import db


def _key(name):
    return " ".join(str(name).split()).casefold()


def _cents(value):
    return None if value is None or value == "" else int(round(float(value) * 100))


def _date(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    return None if value in (None, "") else str(value)


def _rows(path, sheet):
    ws = openpyxl.load_workbook(path, data_only=True)[sheet]
    rows = list(ws.iter_rows(values_only=True))
    header = [str(h).strip() if h is not None else "" for h in rows[0]]
    for number, row in enumerate(rows[1:], start=2):
        if any(v not in (None, "") for v in row[:12]):
            yield number, dict(zip(header, row))


def run(sessions_xlsx, inquiries_xlsx, aliases_json, db_path=None):
    conn = db.connect(db_path)
    if conn.execute("SELECT (SELECT count(*) FROM session) + (SELECT count(*) FROM inquiry)").fetchone()[0]:
        raise SystemExit("database already has sessions or inquiries; import into a fresh copy")
    aliases = json.loads(open(aliases_json).read())
    report = {"sessions": 0, "inquiries": 0, "clients": 0, "skipped": [], "adjusted": []}

    by_session_name, inquiry_client = {}, {}
    for spec in aliases["clients"]:
        cid = db.add_client(conn, spec["name"], students=[{"name": s} for s in spec["students"]])
        report["clients"] += 1
        student_ids = {r["name"]: r["id"] for r in db.client_record(conn, cid)["students"]}
        for name, students in spec.get("session_names", {}).items():
            by_session_name[_key(name)] = (cid, [student_ids[s] for s in students])
        for iid in spec.get("inquiry_ids", []):
            inquiry_client[iid] = cid

    for number, r in _rows(sessions_xlsx, "sessions"):
        name = r.get("Names")
        if not name or not r.get("Hours"):
            report["skipped"].append({"sheet": "sessions", "row": number, "why": "no name or no hours (not a lesson)",
                                      "rate": r.get("Rate / h"), "location": r.get("Location")})
            continue
        if _key(name) not in by_session_name:
            cid = db.add_client(conn, " ".join(str(name).split()), students=[{"name": " ".join(str(name).split())}])
            report["clients"] += 1
            by_session_name[_key(name)] = (cid, [db.client_record(conn, cid)["students"][0]["id"]])
        cid, student_ids = by_session_name[_key(name)]
        hours, rate = float(r["Hours"]), _cents(r.get("Rate / h")) or 0
        received = None
        if r.get("Paid?") is True:
            received = _cents(r.get("actual_tot"))
            if received is None:
                received = int(round(hours * rate))
                report["adjusted"].append({"row": number, "why": "marked paid with no amount; received set to hours x rate"})
        db.add_session(conn, cid, student_ids, held_on=_date(r["Date"]), hours=hours, rate_cents=rate,
                       received_cents=received, location=r.get("Location"), class_=r.get("class"),
                       subject=r.get("subject"), topics=r.get("Topics"),
                       travel_cost_cents=_cents(r.get("travel_cost")) or 0)
        report["sessions"] += 1

    inquiries = {}
    for number, r in _rows(inquiries_xlsx, "chats"):
        key = (r.get("user_id"), " ".join(str(r.get("name") or "").split()))
        inquiries.setdefault(key, []).append((number, r))
    for (uid, name), rows in inquiries.items():
        first = rows[0][1]
        classes = list(dict.fromkeys((r.get("class") or r.get("subject") or "unknown", r.get("subject")) for _, r in rows))
        notes = f"sheet user_id {uid}"
        if first.get("converted") is True and int(uid or 0) not in inquiry_client:
            notes += "; sheet marked converted, student not identified"
        iid = db.add_inquiry(conn, name or "unknown", received_on=_date(first.get("date")),
                             classes=classes, notes=notes)
        if int(uid or 0) in inquiry_client:
            db.convert_inquiry(conn, iid, inquiry_client[int(uid)])
        report["inquiries"] += 1
        if not first.get("date"):
            report["adjusted"].append({"inquiry_user_id": uid, "why": "no date in sheet"})
    return report


if __name__ == "__main__":
    print(json.dumps(run(*sys.argv[1:5]), indent=1, default=str))
