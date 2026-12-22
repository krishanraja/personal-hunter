"""Run reporting: the contract that makes hunter visible in Control Center.
One row per run, alerts that hunter itself can clear, and a reporting layer
that can never take a completed run down with it."""
import datetime

import pytest

import hunter.report as report_mod
from hunter.report import WORKFLOW_ID, report_run

STARTED = datetime.datetime(2026, 9, 1, 8, 27, tzinfo=datetime.timezone.utc)


class FakeDb:
    def __init__(self, open_alerts=None):
        self.inserted = []
        self.patched = []
        self.open_alerts = open_alerts or []

    def install(self, monkeypatch):
        monkeypatch.setattr(report_mod, "db_insert",
                            lambda cfg, table, rows, **kw: self.inserted.append((table, rows)))
        monkeypatch.setattr(report_mod, "db_patch",
                            lambda cfg, table, match, values: self.patched.append((table, match, values)))
        monkeypatch.setattr(report_mod, "db_get",
                            lambda cfg, table, params: list(self.open_alerts))
        return self

    def table(self, name):
        return [rows for t, rows in self.inserted if t == name]


def good_counts(**over):
    c = {"discovered": 1875, "senior": 148, "fresh": 140, "recorded": 140,
         "staged": 32, "unresolved": 0, "built": 2, "spend_usd": 1.0}
    c.update(over)
    return c


def test_healthy_run_writes_one_row_with_the_fields_the_ui_reads(monkeypatch):
    db = FakeDb().install(monkeypatch)
    report_run(None, started_at=STARTED, ok=True, counts=good_counts(),
               spend_usd=1.0, summary_line="140 roles recorded, 32 staged, 2 packages built")
    runs = db.table("workflow_runs")
    assert len(runs) == 1 and len(runs[0]) == 1
    row = runs[0][0]
    assert row["agent_id"] == "hunter"          # the slug every join uses
    assert row["status"] == "success"
    assert row["cost_usd"] == 1.0
    assert row["outcome_count"] == 34           # staged + built
    assert row["error_message"] is None
    assert row["metadata"]["staged"] == 32
    assert row["duration_ms"] > 0
    # the roster stamp so the agent card reads "Last run ..."
    assert ("agents", {"id": "hunter"}) == db.patched[-1][:2]


def test_failed_run_raises_a_tier_three_alert(monkeypatch):
    db = FakeDb().install(monkeypatch)
    report_run(None, started_at=STARTED, ok=False, counts={}, spend_usd=0.0,
               summary_line="run failed", error="ReadTimeout: boards-api timed out")
    alerts = db.table("silent_failures")
    assert len(alerts) == 1
    a = alerts[0][0]
    assert a["tier"] == 3 and a["workflow_id"] == WORKFLOW_ID
    assert a["failure_type"] == "run_error"
    assert "ReadTimeout" in a["detail"]
    assert a["run_count"] == 1


def test_run_that_records_nothing_is_a_failure_even_without_an_exception(monkeypatch):
    db = FakeDb().install(monkeypatch)
    report_run(None, started_at=STARTED, ok=True, counts=good_counts(recorded=0),
               spend_usd=0.0, summary_line="0 roles recorded, 0 staged, 0 packages built")
    a = db.table("silent_failures")[0][0]
    assert a["failure_type"] == "empty_run"
    assert db.table("workflow_runs")[0][0]["status"] == "success"


def test_repeat_failure_increments_instead_of_stacking_rows(monkeypatch):
    db = FakeDb(open_alerts=[{"id": "a-1", "run_count": 2,
                              "detected_at": "2026-08-28T08:27:00Z"}]).install(monkeypatch)
    report_run(None, started_at=STARTED, ok=False, counts={}, spend_usd=0.0,
               summary_line="run failed", error="boom")
    assert db.table("silent_failures") == []
    patch = [p for p in db.patched if p[0] == "silent_failures"][0]
    assert patch[1] == {"id": "a-1"} and patch[2]["run_count"] == 3


def test_healthy_run_clears_hunters_own_open_alerts(monkeypatch):
    """Nothing in the Control Center UI ever writes resolved_at, so an alert
    hunter raises and never clears would sit on the banner forever."""
    db = FakeDb(open_alerts=[{"id": "a-1", "run_count": 1,
                              "detected_at": "2026-08-28T08:27:00Z"}]).install(monkeypatch)
    report_run(None, started_at=STARTED, ok=True, counts=good_counts(),
               spend_usd=0.5, summary_line="fine")
    resolved = [p for p in db.patched if p[0] == "silent_failures"][0]
    assert resolved[1] == {"id": "a-1"}
    assert resolved[2]["resolved_at"] and resolved[2]["resolution_note"]


def test_reporting_never_raises_into_a_completed_run(monkeypatch, capsys):
    def boom(*a, **kw):
        raise RuntimeError("supabase down")
    monkeypatch.setattr(report_mod, "db_insert", boom)
    monkeypatch.setattr(report_mod, "db_get", boom)
    monkeypatch.setattr(report_mod, "db_patch", boom)
    report_run(None, started_at=STARTED, ok=True, counts=good_counts(),
               spend_usd=0.0, summary_line="fine")   # must not raise
    assert "run reporting failed" in capsys.readouterr().out


def test_the_workflow_only_offers_commands_main_can_run():
    """source and packages sat on the dispatch menu from the day it was written
    and run.main handled neither, so choosing either exited 2 with a usage line.
    A menu that offers a dead option is a bug report waiting to be filed."""
    import pathlib
    import re
    import yaml
    from hunter import run as run_mod

    wf = yaml.safe_load(
        (pathlib.Path(__file__).parent.parent / ".github/workflows/hunter.yml").read_text())
    # PyYAML parses the `on:` key as the boolean True.
    options = wf[True]["workflow_dispatch"]["inputs"]["command"]["options"]
    src = pathlib.Path(run_mod.__file__).read_text()
    handled = set(re.findall(r'cmd == "([a-z-]+)"', src))
    handled |= set(re.findall(r'cmd in \(([^)]+)\)', src)[0].replace('"', '').split(", ")
                   ) if re.findall(r'cmd in \(([^)]+)\)', src) else set()
    missing = [o for o in options if o not in handled]
    assert not missing, f"dispatch offers commands main cannot run: {missing}"


def test_the_hourly_job_reads_approval_replies():
    """approvals-drain existed and was scheduled nowhere, so an APPROVE waited in
    the inbox until someone ran it by hand."""
    import pathlib
    import yaml
    wf = yaml.safe_load(
        (pathlib.Path(__file__).parent.parent / ".github/workflows/hunter.yml").read_text())
    steps = wf["jobs"]["hunter"]["steps"]
    drain = [s for s in steps if "approvals-drain" in str(s.get("run", ""))]
    assert drain, "nothing in the workflow reads his replies"
    # Only on the hourly tick, and only after the main command succeeded, so a
    # broken run never reaches the step that can submit an application.
    assert "drain" in drain[0].get("if", "")


def _picked(event_name, **event):
    """Run the workflow's own 'Pick the command' script on an event file and read
    back the args output it writes, the words hunter gets, and what it printed,
    rather than trusting a copy of the logic written here."""
    import json
    import os
    import pathlib
    import subprocess
    import sys
    import tempfile

    import yaml
    wf = yaml.safe_load(
        (pathlib.Path(__file__).parent.parent / ".github/workflows/hunter.yml").read_text())
    step = [s for s in wf["jobs"]["hunter"]["steps"]
            if s.get("name") == "Pick the command"][0]
    assert "env" not in step, "GitHub prints a step's environment in the public log"
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        (t / "event.json").write_text(json.dumps(event))
        got = subprocess.run(
            ["bash", "-e", "-c", step["run"].replace("python ", f"{sys.executable} ")],
            capture_output=True, text=True,
            env={**os.environ, "GITHUB_OUTPUT": str(t / "out"), "RUNNER_TEMP": tmp,
                 "GITHUB_EVENT_NAME": event_name,
                 "GITHUB_EVENT_PATH": str(t / "event.json")})
        if got.returncode:
            return None, None, got.stdout + got.stderr
        [line] = (t / "out").read_text().splitlines()
        words = (t / "argv").read_bytes().decode().split("\0")[:-1]
        return line.removeprefix("args="), words, got.stdout + got.stderr


def _hand(command, extra=""):
    return _picked("workflow_dispatch", inputs={"command": command, "extra": extra})


def test_a_hand_dispatched_drain_still_writes_his_submissions_to_the_sheet():
    """The four steps that close the loop are gated on args being exactly
    "drain". With no extra arguments the picker built "drain " with a trailing
    space, which is not that string, so a dispatch by hand ran the command and
    skipped every one of them: his pressed applications stayed "Not applied"
    unless a scheduled tick happened to come along."""
    import pathlib
    import yaml

    for extra in ("", " "):
        args, words, _ = _hand("drain", extra)
        assert args == "drain" and words == ["drain"], f"dispatching drain produced {args!r}"

    wf = yaml.safe_load(
        (pathlib.Path(__file__).parent.parent / ".github/workflows/hunter.yml").read_text())
    gated = [s for s in wf["jobs"]["hunter"]["steps"]
             if "== 'drain'" in str(s.get("if", ""))]
    assert len(gated) >= 4, "the loop-closing steps are no longer gated on drain"
    assert any("close-submitted" in str(s.get("run", "")) for s in gated)


def test_an_extra_argument_still_reaches_the_command():
    """And a drain of one command is not the hourly drain."""
    args, words, _ = _hand("drain", "--id 42")
    assert words == ["drain", "--id", "42"] and args != "drain"


def test_the_clock_and_the_buttons_still_pick_what_they_did():
    assert _picked("schedule", schedule="13 */6 * * *")[:2] == ("drain", ["drain"])
    assert _picked("repository_dispatch", action="hunter-drain",
                   client_payload={})[:2] == ("drain", ["drain"])
    assert _picked("repository_dispatch", action="hunter-source")[1] == ["source"]
    args, words, _ = _picked("repository_dispatch", action="hunter-process",
                             client_payload={"command_id": "7f3a"})
    assert words == ["drain", "--id", "7f3a"] and args != "drain"
    assert _picked("push")[1] is None, "an event with no command runs nothing"


def test_what_is_typed_at_dispatch_never_reaches_the_public_log():
    """Three runs before 2026-12-22 print a role id or a job link: the step's
    environment and its own 'running:' line both carried the words."""
    for command, extra, secret in (
            ("retire", "--job-id quillfield:head-of-widgets,quillfield:vp --apply", "quillfield"),
            ("stage-sent", "https://jobs.example.com/q?a=1&b=2 --company 'Quill Field'", "Quill"),
            ("stage-sent", "https://jobs.example.com/q?a=1&b=2", "example.com"),
            ("retire", "--job-id 'quillfield:never closed", "quillfield")):
        args, words, log = _hand(command, extra)
        open_ = "\n".join(x for x in log.splitlines() if not x.startswith("::add-mask::"))
        assert secret not in open_ and secret not in (args or ""), open_
        if words:
            assert secret in " ".join(words), "hunter itself still gets it whole"
            assert secret in log, "and it is registered as a mask"
    args, _, log = _hand("retire", "--job-id a:b,c:d --apply")
    assert args == "retire --job-id --apply (+1 value(s) kept out of this public log)"
    assert "::add-mask::a:b\n" in log and "::add-mask::a%253Ab\n" in log


def test_no_workflow_prints_what_was_typed():
    """An expression or an environment variable is printed by GitHub itself."""
    import pathlib
    for f in (pathlib.Path(__file__).parent.parent / ".github/workflows").glob("*.yml"):
        body = "\n".join(x for x in f.read_text().splitlines() if not x.lstrip().startswith("#"))
        for word in ("inputs.", "client_payload", "github.event", "outputs.args }}"):
            assert "${{ " + word not in body and word + " }}" not in body, f"{f.name}: {word}"
