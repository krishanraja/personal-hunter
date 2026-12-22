"""The Actions log is public. Nothing that names a company, a role or his
reasons may reach it, and the private copies must still say it all."""
import ast
import pathlib
import re

import pytest

from hunter import publiclog as P
from hunter import run as R

SRC = pathlib.Path(R.__file__).parent
ROOT = pathlib.Path(__file__).parent.parent
NAMES = ("Quillfield", "Head of Widgets", "quillfield", "head-of-widgets", "too corporate")


@pytest.fixture
def public(monkeypatch):
    monkeypatch.setenv(P.ENV, "1")


def test_the_workflow_that_runs_hunter_turns_it_on():
    assert 'HUNTER_PUBLIC_LOG: "1"' in (ROOT / ".github/workflows/hunter.yml").read_text()


def test_detail_is_counted_masked_and_still_kept_whole(public, capsys):
    s = R.Summary(["start"])
    s.append("reconciled: 3 matched")
    s.append("  skipped: quillfield:head-of-widgets already decided")
    s.append("  G12: Quillfield / Head of Widgets: too corporate")
    s.append("BLOCKED quillfield:head-of-widgets at verification: Quillfield is not named")
    s.append(f"still unreadable: 1 ({P.private('Quillfield')})")
    s.append("fetch failed: 404 for url: https://jobs.example.com/quillfield/1")
    s.append("ERROR writing: 400\nDETAIL: row (Quillfield, Head of Widgets)")
    s.append(P.open_line("  ok   database: answers"))
    s.append("resolve failed: 400 Client Error for job_id=eq.quillfield%3Ahead-of-widgets, "
             "at https://x.supabase.co/rest/v1/hunter_seen_roles?job_id=eq.quillfield%3Ax")
    print(s.closing())
    log = capsys.readouterr().out
    assert "reconciled: 3 matched" in log and "  ok   database: answers" in log
    assert "(2 line(s) of detail kept out of this public log)" in log
    assert "BLOCKED [role]" in log and "[link]" in log
    for name in NAMES[:4]:
        assert name not in log, name
    assert "Quillfield / Head of Widgets: too corporate" in "\n".join(s)
    assert not re.search("[\x02\x03\x05]", "\n".join(s)), "no mark leaves with the text"


def test_an_encoded_role_id_is_masked_too(public):
    assert P.public("sync skipped: job_id=eq.quillfield%3Ahead-of-widgets") \
        == "sync skipped: job_id=eq.[value]"


def test_a_time_or_a_count_is_not_a_role():
    for line in ("hunter run 2026-12-20 at 13:13:19", "speed: 4 of 9", "ratio 3:1",
                 "bank_key: 5 words", "sheet invariants:"):
        assert P.public(line) == line


def test_off_the_public_log_not_a_word_changes(monkeypatch, capsys):
    monkeypatch.delenv(P.ENV, raising=False)
    s = R.Summary()
    s.append(f"  skipped: {P.private('Quillfield')}")
    P.say(P.open_line("  x: https://a.b/c"))
    assert capsys.readouterr().out == "  skipped: Quillfield\n  x: https://a.b/c\n"


def test_his_declines_and_reasons_stay_out(public, capsys):
    e = {"company": "Quillfield", "title": "Head of Widgets", "reason_text": "too corporate"}
    out = {"recorded": 1, "findings": [], "fixed": [], "unexplained": [e],
           "allow": ["Quillfield"],
           "company_declines": {"quillfield": {"company": "Quillfield", "code": "SECTOR",
                                               "date": "2026-12-01"}}}
    s = R.Summary()
    s.extend(R.learning_lines(out))
    s.extend(R.learning_report_lines(out, g12_hits=["Quillfield / Head of Widgets"]))
    log = capsys.readouterr().out
    assert "company-level declines on record: 1" in log
    assert "G12 applied this run: 1 posting(s)" in log
    for name in NAMES:
        assert name not in log
    assert "too corporate" in "\n".join(s)


def test_the_watchdog_names_nobody_in_the_log(public, capsys, monkeypatch):
    monkeypatch.setattr(R, "load", lambda: object())
    monkeypatch.setattr(R, "GoogleServiceAccount", lambda cfg: type("G", (), {"access_token": ""}))
    monkeypatch.setattr(R, "Sheet", lambda tok: object())
    monkeypatch.setattr(R.alerts, "trouble_checks", lambda *a, **k: [
        {"kind": "did you send these?", "fingerprint": "x",
         "detail": "You opened the filled form for Quillfield Head of Widgets",
         "public": "1 form(s) opened and not reported sent"}])
    R.main(["watchdog"])
    log = capsys.readouterr().out
    assert "did you send these?: 1 form(s) opened" in log
    for name in NAMES:
        assert name not in log


def _calls():
    for f in sorted(SRC.glob("*.py")):
        for n in ast.walk(ast.parse(f.read_text())):
            if isinstance(n, ast.Call):
                fn = ast.unparse(n.func)
                if fn in ("say", "say_open", "summary.append"):
                    yield f.name, n, fn


# What is a name when it is printed. A count or a mask of one is not.
NAMED = re.compile(r"\.(company|title|role|opener)\b|\['(company|title|role)'\]|"
                   r"get\('(company|title|role)'")
SAFE = re.compile(r"^(private|len|sum)\(|job_id")


def test_no_line_the_log_shows_carries_a_bare_name():
    """Every print in run.py goes through say, and one that is not indented
    detail marks each name private."""
    bad = []
    for name, n, fn in _calls():
        for a in n.args:
            joined = [x for x in ast.walk(a) if isinstance(x, ast.JoinedStr)
                      and not any(isinstance(p, ast.Call) and ast.unparse(p.func) == "private"
                                  and x in ast.walk(p) for p in ast.walk(a))]
            for js in joined[:1]:
                head = js.values[0] if js.values else None
                if (fn != "say_open" and isinstance(head, ast.Constant)
                        and re.match(r"\n*[ \t]", str(head.value))):
                    continue
                bad += [f"{name}:{n.lineno} {ast.unparse(v.value)[:60]}" for v in js.values
                        if isinstance(v, ast.FormattedValue)
                        and NAMED.search(ast.unparse(v.value))
                        and not SAFE.search(ast.unparse(v.value))]
    assert not bad, "\n".join(bad)


def test_run_py_has_no_other_way_to_print():
    body = (SRC / "run.py").read_text().split("\nTODAY = lambda", 1)[1]
    assert not re.search(r"(?<![\w.])print\(", body)


def test_a_run_that_dies_says_where_and_never_what(capsys):
    try:
        raise ValueError("no row for Quillfield Head of Widgets")
    except ValueError as e:
        P.crash(type(e), e, e.__traceback__)
    log = capsys.readouterr().out
    assert "ValueError" in log and "test_public_log.py:" in log
    for name in NAMES:
        assert name not in log
    assert "sys.excepthook = publiclog.crash" in (SRC / "run.py").read_text()
