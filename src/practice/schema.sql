-- Practice manager data model (CRM terms in brackets).
-- client  [account/household]: who pays and who you talk to.
-- student [contact]: who is taught; belongs to one client.
-- inquiry [lead]: someone asking about lessons; links to a client once converted.
-- session [activity]: one lesson, for one or more students of a client.
-- Money is integer cents so totals never drift from float rounding.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS client (
    id          INTEGER PRIMARY KEY,
    name        TEXT NOT NULL,
    email       TEXT,
    phone       TEXT,
    kind        TEXT NOT NULL DEFAULT 'tutoring' CHECK (kind IN ('tutoring', 'software')),
    notes       TEXT,
    created_on  TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS student (
    id          INTEGER PRIMARY KEY,
    client_id   INTEGER NOT NULL REFERENCES client(id),
    name        TEXT NOT NULL,
    grade       TEXT,
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS inquiry (
    id            INTEGER PRIMARY KEY,
    client_id     INTEGER REFERENCES client(id),  -- NULL until converted
    contact_name  TEXT NOT NULL,
    received_on   TEXT,                            -- ISO date; NULL when the source had none
    source        TEXT,                            -- kijiji, referral, website ...
    status        TEXT NOT NULL DEFAULT 'new'
                  CHECK (status IN ('new', 'contacted', 'converted', 'lost')),
    notes         TEXT,
    CHECK (status != 'converted' OR client_id IS NOT NULL)
);

CREATE TABLE IF NOT EXISTS inquiry_subject (
    inquiry_id  INTEGER NOT NULL REFERENCES inquiry(id) ON DELETE CASCADE,
    class       TEXT NOT NULL,  -- e.g. Math 30-1
    subject     TEXT,           -- e.g. math
    PRIMARY KEY (inquiry_id, class)
);

CREATE TABLE IF NOT EXISTS session (
    id                  INTEGER PRIMARY KEY,
    client_id           INTEGER NOT NULL REFERENCES client(id),
    held_on             TEXT NOT NULL,
    hours               REAL NOT NULL CHECK (hours > 0),
    rate_cents          INTEGER NOT NULL CHECK (rate_cents >= 0),
    received_cents      INTEGER,          -- from the old sheet; NULL = not paid. Ignored once a payment is allocated
    billed_cents        INTEGER,          -- what was charged, when it differs from hours x rate
    location            TEXT,
    class               TEXT,
    subject             TEXT,
    topics              TEXT,
    travel_cost_cents   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS session_student (
    session_id  INTEGER NOT NULL REFERENCES session(id) ON DELETE CASCADE,
    student_id  INTEGER NOT NULL REFERENCES student(id),
    PRIMARY KEY (session_id, student_id)
);

-- A session's students must belong to the session's client, or billing goes to the wrong family.
CREATE TRIGGER IF NOT EXISTS session_student_same_client
BEFORE INSERT ON session_student
WHEN (SELECT client_id FROM student WHERE id = NEW.student_id)
  IS NOT (SELECT client_id FROM session WHERE id = NEW.session_id)
BEGIN
    SELECT RAISE(ABORT, 'student belongs to a different client than the session');
END;

-- Fixed-fee work [deal / opportunity]: a price agreed for a body of work, not per hour.
-- Hours are logged as work sessions for reference only; they never create a charge.
CREATE TABLE IF NOT EXISTS project (
    id                  INTEGER PRIMARY KEY,
    client_id           INTEGER NOT NULL REFERENCES client(id),
    name                TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'talking'
                        CHECK (status IN ('talking', 'agreed', 'done', 'paid')),
    agreed_price_cents  INTEGER CHECK (agreed_price_cents >= 0),  -- NULL until agreed
    agreement_note      TEXT,                                     -- what was agreed, and when
    created_on          TEXT NOT NULL DEFAULT (date('now'))
);

CREATE TABLE IF NOT EXISTS work_session (
    id          INTEGER PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES project(id) ON DELETE CASCADE,
    worked_on   TEXT NOT NULL,
    start_time  TEXT,                       -- HH:MM
    end_time    TEXT,
    minutes     INTEGER NOT NULL CHECK (minutes > 0),
    part        TEXT,                       -- which piece of the project
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS payment (
    id            INTEGER PRIMARY KEY,
    client_id     INTEGER NOT NULL REFERENCES client(id),
    project_id    INTEGER REFERENCES project(id),  -- set for fixed-fee work; NULL for lessons
    paid_on       TEXT NOT NULL,
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    payer         TEXT,                             -- who sent it, e.g. a parent
    method        TEXT,                             -- e-transfer, cash ...
    notes         TEXT
);

-- Which sessions a payment paid for. One transfer often covers several sessions;
-- whatever is not allocated is credit on the client's account.
CREATE TABLE IF NOT EXISTS payment_allocation (
    payment_id    INTEGER NOT NULL REFERENCES payment(id) ON DELETE CASCADE,
    session_id    INTEGER NOT NULL REFERENCES session(id),
    amount_cents  INTEGER NOT NULL CHECK (amount_cents > 0),
    PRIMARY KEY (payment_id, session_id)
);

CREATE TRIGGER IF NOT EXISTS allocation_same_client
BEFORE INSERT ON payment_allocation
WHEN (SELECT client_id FROM payment WHERE id = NEW.payment_id)
  IS NOT (SELECT client_id FROM session WHERE id = NEW.session_id)
BEGIN
    SELECT RAISE(ABORT, 'payment and session belong to different clients');
END;

CREATE TRIGGER IF NOT EXISTS allocation_within_payment
BEFORE INSERT ON payment_allocation
WHEN (SELECT coalesce(sum(amount_cents), 0) FROM payment_allocation WHERE payment_id = NEW.payment_id)
     + NEW.amount_cents > (SELECT amount_cents FROM payment WHERE id = NEW.payment_id)
BEGIN
    SELECT RAISE(ABORT, 'allocations exceed the payment');
END;
