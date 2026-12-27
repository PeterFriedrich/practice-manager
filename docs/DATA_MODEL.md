# Data model

The tables are in `src/practice/schema.sql` and the code is in `src/practice/db.py`. The real database
is `practice.sqlite` in the private data repo (`data/raw/private/`, or `PRACTICE_DB`).

## Entities, and what a CRM calls them

| Here | CRM term | What it is |
|---|---|---|
| client | account (household) | Who pays and who you talk to. For tutoring this is often a parent. |
| student | contact | Who is taught. Belongs to one client. A client can have several. |
| inquiry | lead | Someone asking about lessons, with the classes they asked about and where they found you. |
| session | activity | One lesson for one or more students of one client: hours, rate, money received. |

**Lead conversion.** An inquiry starts as `new`. When it turns into work it is marked
`converted` and linked to the client it became (`convert_inquiry`). A converted inquiry
must have a client: the schema refuses one without.

## Why a client and students, not one record per person

In the old sheets the person who inquired is often not the person in the session log
(a parent asks, a child is taught), and some session rows are siblings or a group
taught together. With one record per person, that link was lost. With a client and
its students, one inquiry, one bill and many students all hang off the same record.
Test: `test_parent_inquiry_links_to_child_sessions`.

A session's students must belong to the session's client, or a lesson gets billed
to the wrong family. A trigger enforces it. Test: `test_session_rejects_student_of_another_client`.

## Money

Money is stored as integer cents (`rate_cents`, `received_cents`). The amount billed is
`hours × rate`, worked out when it's read, and never stored. `received_cents` is NULL until paid.
Received can differ from billed, as it sometimes does in the old sheet.

## Storage

SQLite: one file, no server, part of Python's standard library, and easy to back up by
committing it to the private repo. The public repo holds the code and made-up test
fixtures only.

## The app

FastAPI serves plain HTML pages (Jinja templates in `src/practice/templates/`), and
htmx swaps parts of a page in place, so adding a client updates the list without a reload.
There's no JavaScript build step. Jinja escapes everything it renders, so a name can't
inject HTML (`test_names_are_escaped`). The forms also work without JavaScript.

Run it on the box, from the repo root:

    PRACTICE_DB=data/raw/private/practice.sqlite .venv/bin/uvicorn practice.web:app --app-dir src

It listens on 127.0.0.1:8000 only. The data is private, so don't bind it to a public address.

## Fixed-fee projects (software work)

| Here | CRM term | What it is |
|---|---|---|
| project | deal / opportunity | A body of work for one client at an agreed (handshake) price, blank until agreed. Status: talking, agreed, done, paid. |
| work_session | time entry | Time spent on a project (date, start and end, which part). For reference only: it never creates a charge. |
| payment | payment | Money received against a project. Owing = agreed price minus payments. |

Tutoring stays hourly (session: hours x rate). Software work is priced by the job, so hours
are logged only to show what the job paid per hour (price divided by hours logged).
Test: `test_fixed_fee_project_hours_never_charge`.

## Payments

A payment is money received from a client (date, amount, who sent it, method). Allocations
say which sessions it paid for and how much went to each. One transfer often covers several
sessions; whatever isn't allocated is credit on the client's account. Balance = owing − credit.

- A session with allocations takes its received amount from them, and the old sheet's
  received amount is ignored, so money is never counted twice
  (`test_recorded_payment_replaces_sheet_amount_not_added`). Older and cash payments with
  no recorded transfer keep the sheet's amount.
- `billed_cents` on a session records what was actually charged when it differs from
  hours × rate, for example a 1.5-hour lesson charged as a 1-hour slot. A gap like that isn't a debt.
- Allocations must belong to the payment's client and can't add up to more than the payment
  (`test_allocation_guards`).
- Fixed-fee project payments are payments with `project_id` set.

Matching payments to sessions is often inferred from amounts and dates, so allocations are
plain rows that are easy to delete and redo.
