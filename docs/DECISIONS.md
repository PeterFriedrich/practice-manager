# Decisions Index

Append-only. **One ROW per locked decision** — when, what, why (including what
was rejected), and a pointer to where the argument lives in full. When a decision
locks, add a row; when one is superseded, strike it (`~~...~~`) or mark it
`SUPERSEDED <date>` in place and add the successor — don't delete history.

**What a row owes you:**

1. ⚠️ **EVERY ROW CARRIES A POINTER TO A DOC** — not only to code. Code moves;
   the argument has to live somewhere prose can hold it.
   `scripts/check_doc_citations.py` checks that every pointer resolves.
2. **The row is a self-contained summary** and may paraphrase the argument.
3. **The pointer is the authority.** When a row and its target disagree, the
   target wins and the row gets fixed.
4. **A row names the test that protects it**, or carries `[unverifiable]`.
   `scripts/check_decisions_log.py` enforces this on the merge gate (and that a
   superseded row is marked where it stands).

| When | Decision | Full reasoning |
|------|----------|----------------|
| 2026-12-18 | Records are a client (payer/household) with one or more students; inquiries link to the client on conversion; a session's students must belong to its client. Approved by the owner. Tests: `test_parent_inquiry_links_to_child_sessions`, `test_session_rejects_student_of_another_client` | `docs/DATA_MODEL.md` |
| 2026-12-18 | The store is one SQLite file in the private data repo, loaded once from the old sheets; money is integer cents. Approved by the owner. [unverifiable] | `docs/DATA_MODEL.md` §Storage |
| 2026-12-18 | Frontend is FastAPI with server-rendered Jinja pages and htmx, not Streamlit (owner found it heavy and slow) and not a React/Svelte app (more work before anything is usable). Approved by the owner. Test: `test_add_client_with_students_via_htmx` | `docs/DATA_MODEL.md` §The app |
| 2026-12-27 | Software work is a fixed-fee project (agreed price, blank until set) with a time log that never charges and payments against it; tutoring stays hourly. Approved by the owner. Test: `test_fixed_fee_project_hours_never_charge` | `docs/DATA_MODEL.md` §Fixed-fee projects |
| 2026-12-27 | Payments are recorded per transfer and allocated to sessions; an allocated session ignores the sheet's received amount (no double count); leftover is credit; a session can carry a billed amount that differs from hours × rate. Approved by the owner. Tests: `test_one_transfer_covers_several_sessions_and_leaves_credit`, `test_recorded_payment_replaces_sheet_amount_not_added` | `docs/DATA_MODEL.md` §Payments |
