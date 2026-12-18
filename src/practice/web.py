"""Web pages: client list with an add-client form, and one client's record.

Run locally:  PRACTICE_DB=/path/to/practice.sqlite uvicorn practice.web:app --app-dir src
It binds to 127.0.0.1 by default; the data is private, so don't expose it.
"""
from contextlib import closing
from pathlib import Path

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from practice import db

templates = Jinja2Templates(directory=str(Path(__file__).with_name("templates")))
templates.env.filters["money"] = lambda cents: f"${(cents or 0) / 100:,.2f}"


def _clients(conn):
    return conn.execute(
        """SELECT c.id, c.name, c.kind, group_concat(s.name, ', ') AS students
           FROM client c LEFT JOIN student s ON s.client_id = c.id
           GROUP BY c.id ORDER BY c.name COLLATE NOCASE"""
    ).fetchall()


def create_app(db_path=None):
    app = FastAPI(title="Practice manager")

    def conn():
        return closing(db.connect(db_path))

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request):
        with conn() as c:
            return templates.TemplateResponse(request, "index.html", {"clients": _clients(c)})

    @app.post("/clients", response_class=HTMLResponse)
    def add_client(
        request: Request,
        name: str = Form(""),
        email: str = Form(""),
        phone: str = Form(""),
        kind: str = Form("tutoring"),
        students: str = Form(""),
        notes: str = Form(""),
    ):
        # One student per line; a comma also separates, for quick entry.
        student_names = [s.strip() for line in students.splitlines() for s in line.split(",")]
        student_rows = [{"name": s} for s in student_names if s]
        error = None
        with conn() as c:
            try:
                db.add_client(c, name, email=email or None, phone=phone or None,
                              kind=kind, notes=notes or None, students=student_rows)
            except (ValueError, db.sqlite3.IntegrityError) as exc:
                error = str(exc)
            clients = _clients(c)
        if "hx-request" not in request.headers:
            if error:
                raise HTTPException(400, error)
            return RedirectResponse("/", status_code=303)
        # htmx only swaps 2xx responses, so the error is shown in a 200 fragment.
        response = templates.TemplateResponse(
            request, "_clients.html", {"clients": clients, "error": error}
        )
        if not error:
            response.headers["HX-Trigger"] = "client-added"  # the form clears itself on this
        return response

    @app.get("/clients/{client_id}", response_class=HTMLResponse)
    def client_page(request: Request, client_id: int):
        with conn() as c:
            try:
                record = db.client_record(c, client_id)
            except LookupError:
                raise HTTPException(404, "no such client")
        return templates.TemplateResponse(request, "client.html", record)

    return app


app = create_app()
