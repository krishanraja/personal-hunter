"""A month went by with a green run every hour, a dead paid source, an empty
board, no role scored and no package built. Each of these is one of the ways
that is now said."""
import ast
import datetime
import os
import re
import pathlib
import subprocess

import pytest
import requests

from hunter import alerts, dispatch, northstar, preflight
from hunter import run as R
from hunter.apply import confirmations

from test_alerts import FakeDb, _runs, ago, row

ROOT = pathlib.Path(__file__).parent.parent


class Resp:
    def __init__(self, status=200, body=None):
        self.status_code, self._body, self.text = status, body or {}, ""

    def json(self):
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)


class Cfg:
    def __init__(self, **values):
        self.values = values

    def optional(self, key, default=None):
        return self.values.get(key, default)


# ---------- the paid source ----------

def test_preflight_asks_apify_whether_the_token_works(monkeypatch):
    cfg = Cfg(hunter_apify_token="t")
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(401))
    c = preflight.check_sourcing_budget(cfg)
    assert c.state == preflight.WARN and "401" in c.detail
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(200))
    assert preflight.check_sourcing_budget(cfg).state == preflight.OK

    def down(*a, **k):
        raise requests.ConnectionError()
    monkeypatch.setattr(requests, "get", down)
    c = preflight.check_sourcing_budget(cfg)
    assert c.state == preflight.WARN and "not checked" in c.detail


def test_the_watchdog_says_the_token_is_refused_and_forgets_it_when_it_works(monkeypatch):
    fake = FakeDb(tables={"workflow_runs": [_runs()]})
    monkeypatch.setattr(alerts, "db_get", fake.get)
    monkeypatch.setattr(alerts, "canon_problem", lambda cfg: None)
    cfg = Cfg(hunter_apify_token="t")
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(401))
    kinds = [p["kind"] for p in alerts.trouble_checks(cfg, check_canon=True)]
    assert "the paid LinkedIn sweep is refused" in kinds
    monkeypatch.setattr(requests, "get", lambda *a, **k: Resp(200))
    seen: dict = {}
    assert alerts.trouble_checks(cfg, observed=seen, check_canon=True) == []
    assert alerts.APIFY_PREFIX in seen["clean"]


def test_a_source_is_an_alarm_only_when_it_fails_twice_running():
    def batch(*failed):
        return _runs(metadata={"discovered": 9, "staged": 1, "sources_failed": list(failed)})
    process = _runs(metadata={"reconciled": 3})
    assert alerts.failed_sources([batch("a", "b"), process, batch("b")]) == ["b"]
    assert alerts.failed_sources([batch("a"), batch("b")]) == []
    assert alerts.failed_sources([batch("a")]) == []


def test_the_review_email_names_the_source_that_failed():
    counts: dict = {}
    assert R.source_notes(counts) == []
    R.source_failed(counts, R.PAID_SWEEP)
    R.source_failed(counts, R.PAID_SWEEP)
    notes = R.source_notes(counts)
    assert len(notes) == 1 and R.PAID_SWEEP in notes[0] and "it failed" in notes[0]
    _, html, _ = alerts.review_email([row(3)], staged=1, notes=notes)
    assert R.PAID_SWEEP in html


def test_the_empty_sourcing_check_reads_the_record_as_it_is_written(monkeypatch):
    """report_run writes a sentence in outcome and the counts in metadata, so
    a check on outcome alone could never fire."""
    r = _runs(outcome="900 found, 0 staged", metadata={"discovered": 900, "staged": 0})
    fake = FakeDb(tables={"workflow_runs": [r, r]})
    monkeypatch.setattr(alerts, "db_get", fake.get)
    assert "sourcing is finding nothing" in [p["kind"] for p in alerts.trouble_checks(None)]


# ---------- nothing scored, nothing built ----------

class Sheet:
    def __init__(self, rows):
        self.rows = rows

    def read_pipeline(self, headers):
        return self.rows


def _stall(monkeypatch, rows, scored, built):
    fake = FakeDb(tables={
        "hunter_krish_ratings": [{"first_seen_at": ago(scored)}] if scored is not None else [],
        "hunter_seen_roles": [{"package_built_at": ago(built)}] if built is not None else []})
    monkeypatch.setattr(alerts, "db_get", fake.get)
    monkeypatch.setattr(alerts, "passed_over", lambda cfg: set())
    return alerts.stall_problems(None, Sheet(rows))


def test_a_month_with_nothing_scored_or_built_is_said_with_the_best_roles(monkeypatch):
    rows = [row(3, score=5), row(4, score=9), row(5, score=8), row(6, score=7)]
    [p] = _stall(monkeypatch, rows, 32, 31)
    assert "32 days" in p["detail"] and "31 days" in p["detail"]
    assert re.findall(r"Co\d", p["detail"]) == ["Co4", "Co5", "Co6"]
    assert "Co" not in p["public"] and "4 role(s)" in p["public"]


def test_a_week_he_scored_in_or_a_sheet_with_nothing_waiting_is_quiet(monkeypatch):
    assert _stall(monkeypatch, [row(3)], 2, 5) == []
    assert _stall(monkeypatch, [row(3, "Yes")], 40, 40) == []


def test_the_review_email_opens_on_the_three_to_score_first():
    rows = [row(n, score=n) for n in range(3, 9)]
    _, html, text = alerts.review_email(rows, staged=2)
    first = html.split("</p>")[0]
    assert "these 3 first" in first and re.findall(r"Co\d", first) == ["Co8", "Co7", "Co6"]
    assert "Score first: Co8" in text


# ---------- one email a day ----------

def _mailer(monkeypatch, fake):
    sent = []

    def insert(cfg, table, rows, **kw):
        fake.sent += [(r["kind"], r["fingerprint"]) for r in rows]
    monkeypatch.setattr(alerts, "db_get", fake.get)
    monkeypatch.setattr(alerts, "db_insert", insert)
    monkeypatch.setattr(alerts, "db_delete", lambda *a, **k: None)
    monkeypatch.setattr(alerts.notify, "send_email",
                        lambda cfg, subject, *a, **k: sent.append(subject) or {"sent": True})
    return sent


def test_a_reminder_waits_for_a_day_hunter_has_not_written(monkeypatch):
    fake = FakeDb(tables={"workflow_runs": [_runs()], "hunter_application_approvals": [
        {"token": "t", "company": "Acme", "role": "VP", "created_at": ago(5)}]})
    sent = _mailer(monkeypatch, fake)
    monkeypatch.setattr(alerts, "passed_over", lambda cfg: set())
    assert alerts.send_review_ready(None, [row(3)], staged=1)["sent"]
    out = alerts.send_trouble(None)
    assert out["sent"] is False and "tomorrow" in out["reason"] and len(sent) == 1
    fake.sent = [s for s in fake.sent if not s[1].startswith(alerts.DAY_PREFIX)]
    assert alerts.send_trouble(None)["sent"] and len(sent) == 2, "held, never dropped"


def test_a_failing_run_is_told_at_once_and_once(monkeypatch):
    first = _runs(run_at=ago(3), status="error", error_message="boom")
    fake = FakeDb(tables={"workflow_runs": [_runs(run_at=ago(2), status="error"), first,
                                            _runs(run_at=ago(4))]})
    sent = _mailer(monkeypatch, fake)
    alerts.mailed_today(None, mark=True)
    assert alerts.send_trouble(None)["sent"] and len(sent) == 1
    # The next day's run fails the same way: the same failure, no second email.
    fake.tables["workflow_runs"].insert(0, _runs(run_at=ago(1), status="error"))
    assert alerts.send_trouble(None)["sent"] is False and len(sent) == 1


def test_an_email_that_did_not_go_is_not_marked_as_told(monkeypatch):
    """send_email says sent: False, without raising, when the gmail.send grant
    is missing. The condition was marked as told all the same, and a stuck
    approval's fingerprint never changes, so he would never have heard of it."""
    fake = FakeDb(tables={"workflow_runs": [_runs()], "hunter_application_approvals": [
        {"token": "t", "company": "Acme", "role": "VP", "state": "approved",
         "decided_at": ago(5), "created_at": ago(5), "sent_at": ago(6)}]})
    sent = _mailer(monkeypatch, fake)
    monkeypatch.setattr(alerts, "passed_over", lambda cfg: set())
    delivered = alerts.notify.send_email
    monkeypatch.setattr(alerts.notify, "send_email",
                        lambda *a, **k: {"sent": False, "reason": "gmail.send not granted"})
    for _hour in range(2):
        out = alerts.send_trouble(None)
        assert fake.sent == [], "nothing reached him, so nothing is marked"
        assert out["sent"] is False and "tried again" in out["reason"]
    assert alerts.send_review_ready(None, [row(3)], staged=1)["sent"] is False
    assert fake.sent == []
    # The grant is back: both go, the batch today and the reminder the day after.
    monkeypatch.setattr(alerts.notify, "send_email", delivered)
    assert alerts.send_review_ready(None, [row(3)], staged=1)["sent"]
    fake.sent = [s for s in fake.sent if not s[1].startswith(alerts.DAY_PREFIX)]
    assert alerts.send_trouble(None)["sent"] and len(sent) == 2


def test_an_unsent_email_does_not_record_a_failed_run_every_hour(monkeypatch):
    from hunter import report
    fake = FakeDb(tables={"workflow_runs": [_runs()]})
    _mailer(monkeypatch, fake)
    monkeypatch.setattr(alerts, "trouble_checks", lambda *a, **k: [
        {"kind": alerts.COLUMNS_CHANGED, "fingerprint": "columns:x", "detail": "d",
         "record_run": True}])
    rows = []
    monkeypatch.setattr(report, "report_run", lambda *a, **k: rows.append(k))
    monkeypatch.setattr(alerts.notify, "send_email", lambda *a, **k: {"sent": False})
    for _hour in range(3):
        assert alerts.send_trouble(None)["sent"] is False
    assert len(rows) == 1
    assert fake.sent == [(alerts.TROUBLE, "columns:x:run-row")]


def test_every_email_hunter_can_send_is_one_the_contract_names():
    """CLAUDE.md 5b says which mail the daily limit holds and which it does not.
    A new way to write to him is added there, and here, or it is not added."""
    src = pathlib.Path(alerts.__file__).parent
    found = set()
    for f in src.rglob("*.py"):
        for fn in ast.walk(ast.parse(f.read_text())):
            if isinstance(fn, ast.FunctionDef) and any(
                    isinstance(c, ast.Call)
                    and ast.unparse(c.func).split(".")[-1] == "send_email"
                    for c in ast.walk(fn)):
                found.add(fn.name)
    assert found == {
        "send_trouble",             # the one a day, and what stops hunter
        "send_review_ready",        # a batch landed; it is that day's email
        "cmd_approvals", "send_apply_by_hand",      # a role he prepares
        "send_applied_receipt", "send_applied_digest",  # what he sent
        "send_send_failed",         # nothing calls it since hunter stopped pressing
        "cmd_simulate",             # by hand only
    }, "facts.py is handed send_email and writes about a line for a letter"


def test_the_drive_sweep_mails_nobody():
    from hunter import drivemap
    assert "send_email" not in pathlib.Path(drivemap.__file__).read_text()


# ---------- every reply is read ----------

def test_every_page_of_replies_is_followed_and_a_cap_is_said(monkeypatch):
    pages = {"": (["a", "b"], "p2"), "p2": (["c"], "p3"), "p3": (["d"], "")}
    asked = []

    def get(url, headers=None, timeout=None, params=None):
        if url.endswith("/messages"):
            token = params.get("pageToken", "")
            asked.append(token)
            ids, nxt = pages[token]
            return Resp(200, {"messages": [{"id": i} for i in ids],
                              **({"nextPageToken": nxt} if nxt else {})})
        return Resp(200, {"id": url.rsplit("/", 1)[1], "payload": {"headers": []}})
    monkeypatch.setattr(confirmations.requests, "get", get)
    monkeypatch.setattr(confirmations, "GoogleOAuth",
                        lambda cfg: type("G", (), {"access_token": lambda self: "t"})())
    capped: list = []
    got = confirmations.fetch(None, limit=100, capped=capped)
    assert [m["message_id"] for m in got] == ["a", "b", "c", "d"] and not capped
    assert asked == ["", "p2", "p3"]
    got = confirmations.fetch(None, limit=3, capped=capped)
    assert len(got) == 3 and capped == [3]


# ---------- one bad date does not stop the rest ----------

def test_one_role_the_database_refuses_does_not_stop_the_others(monkeypatch):
    def cells(company, when):
        r = row(3, "Applied", **{})
        r.company = company
        r.cell = lambda name: {"Verdict": "Applied", "Applied Date": when}.get(name, "")
        return r
    rows = [cells("A", "last week"), cells("B", "46331"), cells("C", "2026-11-05")]
    db = [{"job_id": j, "application_state": ""} for j in "abc"]
    monkeypatch.setattr(R, "db_get", lambda *a, **k: db)
    monkeypatch.setattr(R, "match_rows", lambda g, d: (list(zip(rows, db)), [], [], []))
    wrote = {}

    def patch(cfg, table, match, values):
        if match["job_id"] == "b":
            raise requests.HTTPError("400", response=Resp(400))
        wrote[match["job_id"]] = values
    monkeypatch.setattr(R, "db_patch", patch)

    class S:
        def read_pipeline(self, h):
            return rows

        def read_archive(self):
            return []
    out = R.sync_applied_state(None, S(), type("C", (), {"sheet_headers": []}))
    assert out["written"] == 2 and out["refused"] == 1 and out["undated"] == 1
    assert "applied_at" not in wrote["a"], "words are not a date, and none is made up"
    assert wrote["c"]["applied_at"].startswith("2026-11-05")


# ---------- the North Star number ----------

def test_the_number_counts_only_a_seven_that_passed_first_time(monkeypatch):
    from hunter import ratings
    marks = [("won", True, "2027-01-05T10:00:00Z"), ("second-try", False, "2027-01-05T10:00:00Z"),
             ("letter-refused", True, "2027-01-06T10:00:00Z"), ("six", True, "2027-01-06T10:00:00Z"),
             ("rebuilt-later", True, "2027-01-07T10:00:00Z"), ("older", True, "2026-12-30T10:00:00Z")]
    tables = {northstar.TABLE: [{"fingerprint": northstar.PREFIX + j, "detail": {"ok": ok, "at": at}}
                                for j, ok, at in marks],
              "hunter_drafts": [{"ref": "letter-refused", "requested_at": "2027-01-04T09:00:00Z"},
                                {"ref": "rebuilt-later", "requested_at": "2027-01-09T09:00:00Z"}]}
    monkeypatch.setattr(northstar, "db_get", lambda cfg, t, p: tables[t])
    monkeypatch.setattr(ratings, "latest", lambda cfg: {
        j: {"kind": "scored", "score": 6 if j == "six" else 8} for j, _, _ in marks})
    lines = northstar.lines(None, datetime.date(2027, 1, 8))
    assert "week of 2027-01-04: 2 role(s)" in lines[0] and "of 4 first built" in lines[0]
    assert lines[1].strip() == "week of 2026-12-28: 1 of 1"


def test_with_nothing_recorded_the_number_is_unmeasured_not_zero(monkeypatch):
    from hunter import ratings
    monkeypatch.setattr(northstar, "db_get", lambda *a: [])
    monkeypatch.setattr(ratings, "latest", lambda cfg: {})
    [line] = northstar.lines(None, datetime.date(2026, 12, 22))
    assert "not measured yet" in line and not re.search(r"\b0 role", line)


def test_only_the_first_build_of_a_role_is_recorded(monkeypatch):
    wrote = []
    monkeypatch.setattr(northstar, "db_insert", lambda cfg, t, rows, **k: wrote.append((rows, k)))
    assert northstar.note_first_build(None, {"job_id": "a"}, False, "now") == []
    northstar.note_first_build(None, {"job_id": "b", "package_built_at": "2026-11-01"}, True, "now")
    assert len(wrote) == 1 and wrote[0][1]["ignore_duplicates"], "the first write stands"

    def down(*a, **k):
        raise RuntimeError
    monkeypatch.setattr(northstar, "db_insert", down)
    assert "not recorded" in northstar.note_first_build(None, {"job_id": "c"}, True, "now")[0]


# ---------- the command the workflow runs ----------

def test_a_link_with_an_ampersand_reaches_hunter_whole(tmp_path):
    yml = (ROOT / ".github/workflows/hunter.yml").read_text()
    step = yml.split("- name: Run hunter\n", 1)[1].split("\n\n", 1)[0]
    assert "${{" not in step and "env:" not in step, "GitHub prints both in public"
    script = "\n".join(line[10:] for line in step.split("run: |\n", 1)[1].splitlines())
    words = dispatch.argv_of("workflow_dispatch", {"inputs": {
        "command": "stage-sent", "extra": "https://x.example/job?a=1&b=$(id) --apply"}})
    (tmp_path / dispatch.ARGV).write_bytes(b"".join(w.encode() + b"\0" for w in words))
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    # python as the step calls it: hunter only echoes argv.
    (bin_ / "python").write_text('#!/bin/bash\nshift 3; printf "[%s]" "$@"\n')
    (bin_ / "python").chmod(0o755)
    out = subprocess.run(
        ["bash", "-e", "-o", "pipefail", "-c", script], capture_output=True, text=True,
        env={"PATH": f"{bin_}:{os.environ['PATH']}", "RUNNER_TEMP": str(tmp_path)})
    assert out.stdout == "[stage-sent][https://x.example/job?a=1&b=$(id)][--apply]", out.stderr
