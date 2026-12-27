"""Web pages (src/practice/web.py). Fixtures are made up."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from practice import db, web  # noqa: E402

HX = {"HX-Request": "true"}


@pytest.fixture
def setup(tmp_path):
    path = tmp_path / "web.sqlite"
    return TestClient(web.create_app(path)), path


def test_add_client_with_students_via_htmx(setup):
    client, path = setup
    r = client.post("/clients", headers=HX,
                    data={"name": "Pat Parent", "students": "Kid A\nKid B, Kid C"})
    assert r.status_code == 200
    assert r.headers["HX-Trigger"] == "client-added"
    assert "Pat Parent" in r.text and "Kid A, Kid B, Kid C" in r.text
    rec = db.client_record(db.connect(path), 1)
    assert [s["name"] for s in rec["students"]] == ["Kid A", "Kid B", "Kid C"]


def test_blank_name_shows_error_and_keeps_form(setup):
    client, path = setup
    r = client.post("/clients", headers=HX, data={"name": "  "})
    assert "client name is required" in r.text
    assert "HX-Trigger" not in r.headers  # the form must not clear on an error
    assert db.connect(path).execute("SELECT count(*) FROM client").fetchone()[0] == 0


def test_plain_form_post_redirects(setup):
    client, _ = setup
    r = client.post("/clients", data={"name": "No JS"}, follow_redirects=False)
    assert r.status_code == 303
    assert "No JS" in client.get("/").text


def test_names_are_escaped(setup):
    client, _ = setup
    client.post("/clients", headers=HX, data={"name": "<script>x</script>"})
    page = client.get("/").text
    assert "<script>x</script>" not in page and "&lt;script&gt;" in page


def test_client_page_shows_linked_record(setup):
    client, path = setup
    conn = db.connect(path)
    cid = db.add_client(conn, "Fam", students=[{"name": "Kid"}])
    kid = db.client_record(conn, cid)["students"][0]["id"]
    inq = db.add_inquiry(conn, "Fam", received_on="2026-01-02", classes=[("Chem 20", "chem")])
    db.convert_inquiry(conn, inq, cid)
    db.add_session(conn, cid, [kid], held_on="2026-01-09", hours=2, rate_cents=3500)
    page = client.get(f"/clients/{cid}").text
    assert "Chem 20" in page and "2026-01-09" in page
    assert "owing $70.00" in page and "owes $70.00" in page and "they owe $70.00" in page
    assert client.get("/clients/999").status_code == 404


def test_client_page_shows_project(setup):
    client, path = setup
    conn = db.connect(path)
    cid = db.add_client(conn, "Software Co", kind="software")
    pid = db.add_project(conn, cid, "Website")
    db.add_work_session(conn, pid, worked_on="2026-03-01", start_time="12:30", end_time="16:40", part="backend")
    page = client.get(f"/clients/{cid}").text
    assert "Website" in page and "not agreed yet" in page and "4 h 10 min" in page and "backend" in page
