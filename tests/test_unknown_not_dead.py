"""A refusal or an outage is unknown. It is never "the posting is gone" and
never "a quiet week" (CLAUDE.md 5b). Offline: every answer is made up here."""
import datetime
import json
import pathlib
import re

import pytest
import requests

from hunter import carry, companyintel, company, polite
from hunter import run as R
from hunter.ats import ashby, discover, greenhouse, icims, lever, workday
from hunter.sources import apify_linkedin as ap
from hunter.sources import newsletter, portfolio

SHELL = "<html><script src='https://cdn.ashbyprd.com/x.js'></script>{}</html>"
CHALLENGE = "<html><title>Just a moment...</title><script>window._cf_chl_opt={}</script></html>"


class Resp:
    def __init__(self, status=200, body=None, text="", headers=None, url="https://x.test/"):
        self.status_code, self._body, self.headers, self.url = status, body, headers or {}, url
        self.text = text or (json.dumps(body) if body is not None else "")
        self.ok = status < 400

    def json(self):
        if self._body is None:
            raise requests.exceptions.JSONDecodeError("no json", "", 0)
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(str(self.status_code), response=self)


@pytest.fixture(autouse=True)
def _no_waiting(monkeypatch):
    slept = []
    monkeypatch.setattr(polite.time, "sleep", slept.append)
    monkeypatch.setattr(R.time, "sleep", slept.append)
    monkeypatch.setattr(polite, "_waited", 0.0)
    return slept


def answers(monkeypatch, *responses, verb="get"):
    """requests.<verb> answers these in turn, then the last one for good."""
    left, asked = list(responses), []

    def send(url, **kw):
        asked.append((url, kw))
        r = left.pop(0) if len(left) > 1 else left[0]
        if isinstance(r, Exception):
            raise r
        return r
    monkeypatch.setattr(requests, verb, send)
    return asked


# ---------- 1. the postings ----------

READERS = [ashby.fetch_posting, greenhouse.fetch_posting, lever.fetch_posting,
           icims.fetch_posting,
           lambda s, p: workday.fetch_posting(s, "Site/job/NYC/GM_R1", host="a.wd1.myworkdayjobs.com"),
           lambda s, p: workday.fetch_posting(s, "Site/job/NYC/GM_R1")]


@pytest.mark.parametrize("read", READERS)
@pytest.mark.parametrize("status", [401, 403, 429, 500, 502, 503])
def test_a_refusal_or_an_outage_is_never_a_dead_posting(monkeypatch, read, status):
    answers(monkeypatch, Resp(status, text="no"))
    with pytest.raises(Exception):
        read("acme", "1")


@pytest.mark.parametrize("read", READERS)
@pytest.mark.parametrize("status", [404, 410])
def test_a_real_not_there_is_dead(monkeypatch, read, status):
    answers(monkeypatch, Resp(status, text="Not Found"))
    assert read("acme", "1")[0] is False


@pytest.mark.parametrize("read", READERS)
def test_a_bot_check_served_as_a_page_is_unknown(monkeypatch, read):
    answers(monkeypatch, Resp(200, text=CHALLENGE + "x" * 400))
    with pytest.raises(Exception):
        read("acme", "1")


def test_ashby_tells_its_own_empty_page_from_anybody_elses(monkeypatch):
    dead = [SHELL.format(""),
            SHELL.format('<script>window.__appData = {"posting": null, "maintenanceMode": false};'
                         "</script>")]
    for page in dead:
        answers(monkeypatch, Resp(200, text=page))
        assert ashby.fetch_posting("acme", "1")[0] is False
    unknown = ["<html><body><div id='root'></div></body></html>",
               SHELL.format(CHALLENGE),
               SHELL.format('<script>window.__appData = {"posting": {"id": "1"'),
               SHELL.format('<script>window.__appData = {"posting": null, '
                            '"maintenanceMode": true};</script>')]
    for page in unknown:
        answers(monkeypatch, Resp(200, text=page))
        with pytest.raises(polite.Unread):
            ashby.fetch_posting("acme", "1")


def test_workday_believes_the_data_centre_that_holds_the_tenant(monkeypatch):
    """Read live on 2026-12-28: the others answer 422, the home one a JSON 404."""
    def get(url, **kw):
        if ".wd2." in url:
            raise requests.ConnectionError("no such host")
        if ".wd5." in url:
            return Resp(404, {"errorCode": "S21", "httpStatus": 404})
        return Resp(422, {"errorCode": "HTTP_422", "httpStatus": 422})
    monkeypatch.setattr(requests, "get", get)
    assert workday.fetch_posting("acme", "Site/job/NYC/GM_R1")[0] is False
    # None of them knows the tenant: nothing has been learned.
    answers(monkeypatch, Resp(422, {"errorCode": "HTTP_422", "httpStatus": 422}))
    with pytest.raises(polite.Unread):
        workday.fetch_posting("acme", "Site/job/NYC/GM_R1")


def test_a_refusal_is_not_asked_again_and_a_dropped_connection_is(monkeypatch):
    asked = answers(monkeypatch, Resp(403))
    with pytest.raises(requests.HTTPError):
        R.fetch_with_retry(ashby.fetch_posting, "acme", "1")
    assert len(asked) == 1
    asked = answers(monkeypatch, requests.ConnectionError(), Resp(404))
    assert R.fetch_with_retry(ashby.fetch_posting, "acme", "1")[0] is False
    assert len(asked) == 2


# ---------- 2. the carry-over ----------

def _pending(link):
    return {"job_id": "acme:vp", "company": "Acme", "title": "VP", "url": link, "job_url": None,
            "employer_url": None, "jd_text": "x" * 400}


@pytest.mark.parametrize("link, fetchers", [
    ("https://jobs.ashbyhq.com/acme/0f8b2c3e-1111-2222-3333-444455556666",
     {"ashby": ashby.fetch_posting}),
    ("https://www.linkedin.com/jobs/view/vp-at-acme-4400000001", {}),
])
def test_carry_leaves_an_unread_posting_pending(monkeypatch, link, fetchers):
    patched = []
    monkeypatch.setattr(carry, "db_get", lambda *a: [_pending(link)])
    monkeypatch.setattr(carry, "db_patch", lambda *a: patched.append(a))

    def get(url):
        r = requests.get(url)
        return r.status_code, r.text

    def go():
        return carry.carry(None, limit=5, exclude=set(), board_key=R.board_key,
                           fetchers=fetchers, get=get, today="2026-12-28")[1]
    for r in (Resp(403), Resp(429), Resp(503), Resp(200, text=CHALLENGE), requests.Timeout()):
        answers(monkeypatch, r)
        assert go()[carry.UNKNOWN] == 1
    assert patched == []
    answers(monkeypatch, Resp(404))
    assert go()[carry.CLOSED] == 1 and patched[0][3]["status"] == "dead"


def test_a_sent_posting_whose_board_refuses_is_not_called_gone(monkeypatch):
    answers(monkeypatch, Resp(403))

    class Canon:
        sheet_headers = []

    class Sheet:
        def read_pipeline(self, headers):
            return []
    [out] = R.stage_sent(None, Canon(), Sheet(), [{
        "company": "Acme", "title": "VP", "url": "https://jobs.ashbyhq.com/acme/1",
        "ats": "ashby", "slug": "acme", "posting_id": "1"}], [], apply=False)
    assert "could not be read" in out["outcome"] and "gone" not in out["outcome"]


# ---------- 3. probing for a board ----------

@pytest.mark.parametrize("bad", [Resp(429), Resp(500), Resp(403), requests.Timeout()])
def test_a_board_that_did_not_answer_is_not_a_miss_for_a_week(monkeypatch, bad):
    answers(monkeypatch, bad)
    cache = {}
    assert discover.discover(None, "Quillfield", cache) is None
    assert cache == {}
    answers(monkeypatch, Resp(404))
    assert discover.discover(None, "Quillfield", cache) is None
    assert cache["quillfield"]["missed_at"]


def test_a_careers_page_that_is_down_is_not_a_miss_and_a_refusal_is_an_answer(monkeypatch):
    def site(status):
        asked = []

        def get(url, **kw):
            if "quillfield.test" in url:
                asked.append(url)
                return Resp(status)
            return Resp(404)
        monkeypatch.setattr(requests, "get", get)
        cache = {}
        discover.discover(None, "Quillfield", cache, careers_url="https://quillfield.test/jobs")
        return cache, asked
    cache, asked = site(500)
    assert cache == {} and len(asked) == 1, "a site that is down is not asked for four more pages"
    assert site(403)[0]["quillfield"]["missed_at"]


def test_a_board_found_beside_one_that_failed_is_kept(monkeypatch):
    def get(url, **kw):
        return Resp(200, {"jobs": [{"id": 1}]}) if "ashby" in url else Resp(503)
    monkeypatch.setattr(requests, "get", get)
    cache = {}
    assert discover.discover(None, "Quillfield", cache) == ("ashby", "quillfield")
    assert cache["quillfield"] == {"ats": "ashby", "slug": "quillfield"}


# ---------- 4. the learned boards ----------

def _http(status):
    return requests.HTTPError(str(status), response=Resp(status))


def test_a_system_that_refuses_most_boards_is_a_failed_source(monkeypatch):
    def refuse(slug):
        raise _http(403)

    def mostly(slug):
        if slug == "a":
            raise _http(500)
        return [slug]

    def removed(slug):
        raise _http(404)
    fns = {"ashby": refuse, "greenhouse": mostly, "lever": removed}
    boards = [(ats, s) for ats in fns for s in ("a", "b", "c", "d")]
    counts, summary = {}, R.Summary()
    got = R.sweep_boards(boards, fns, counts, summary)
    assert got == ["b", "c", "d"]
    assert counts["sources_failed"] == ["the Ashby job boards"]
    text = "\n".join(summary)
    assert "swept in full: 3; 4 gone" in text
    assert "ashby 4 of 4, greenhouse 1 of 4" in text
    counts = {}
    R.sweep_boards([("ashby", "a"), ("ashby", "b")], fns, counts, [])
    assert counts == {}, "two boards say nothing about a system"


def test_the_board_counts_reach_the_public_log_whole_and_name_no_board(monkeypatch, capsys):
    from hunter import publiclog
    monkeypatch.setenv(publiclog.ENV, "1")

    def refuse(slug):
        raise _http(403)
    lines = []
    R.sweep_boards([("ashby", f"quillfield{n}") for n in range(4)], {"ashby": refuse}, {}, lines)
    for line in lines:
        publiclog.say(line)
    out = capsys.readouterr().out
    assert "ashby 4 of 4" in out and "FAILED SOURCE" in out and "quillfield" not in out


# ---------- 5. the newsletter ----------

def _drain(monkeypatch, step):
    monkeypatch.setattr(R, "load", lambda: None)
    monkeypatch.setattr(R, "newsletter_step", step)
    monkeypatch.setattr(R, "db_get", lambda *a: [])
    seen = []
    monkeypatch.setattr(R, "scheduled_full_run", lambda cfg: seen.append(list(R.LOST)))
    R.cmd_drain()
    return seen[0]


def test_a_refused_newsletter_is_on_the_record_of_the_batch_the_drain_runs(monkeypatch):
    monkeypatch.setattr(R, "LOST", [])

    def refused(cfg, apply):
        raise _http(403)
    assert _drain(monkeypatch, refused) == [R.NEWSLETTER]
    assert _drain(monkeypatch, refused) == [R.NEWSLETTER]

    # The batch starts from what the drain lost: its first act.
    class Stop(Exception):
        pass
    told = []
    monkeypatch.setattr(R, "source_failed", lambda counts, name: told.append(name))

    def stop(cfg):
        raise Stop
    monkeypatch.setattr(discover, "load_cache", stop)
    with pytest.raises(Stop):
        R.source_and_stage(None, None, None, [])
    assert told == [R.NEWSLETTER]
    assert _drain(monkeypatch, lambda cfg, apply: {"new": 0}) == []


def test_a_feed_with_no_post_in_it_is_a_break(monkeypatch):
    asked = answers(monkeypatch, Resp(200, text=CHALLENGE))
    with pytest.raises(RuntimeError):
        newsletter.fetch_feed()
    assert "hunter" in asked[0][1]["headers"]["User-Agent"]


# ---------- 6. the portfolio boards ----------

def _companies(a, b):
    return [{"name": f"C{i}", "slug": f"c{i}"} for i in range(a, b)]


def _portfolio(monkeypatch, *pages):
    answers(monkeypatch, Resp(200, text='{"network":{"id":"7"}}'))
    left = list(pages)
    monkeypatch.setattr(requests, "post", lambda url, **kw: left.pop(0))


def page(a, b, total=30):
    return Resp(200, {"results": {"count": total, "companies": _companies(a, b)}})


def test_a_portfolio_cut_short_says_so(monkeypatch):
    _portfolio(monkeypatch, page(0, 12), Resp(500))
    rows, partial = portfolio.read_firm("Accel")
    assert len(rows) == 12 and "12 of 30" in partial and "500" in partial
    _portfolio(monkeypatch, page(0, 12), page(12, 12))
    assert "was empty" in portfolio.read_firm("Accel")[1]
    _portfolio(monkeypatch, page(0, 12), page(12, 30))
    rows, partial = portfolio.read_firm("Accel")
    assert len(rows) == 30 and partial == ""


def test_an_unfinished_firm_is_asked_again_before_the_week_is_out(monkeypatch):
    from hunter import config
    store, asked = {}, []

    class Cfg:
        def optional(self, key, default=""):
            return store.get(key) or default
    now = datetime.datetime.now(datetime.timezone.utc).isoformat()

    def insert(cfg, table, rows, **kw):
        if table == "system_config":
            store[rows[0]["key"]] = rows[0]["value"]
    monkeypatch.setattr(config, "db_get", lambda *a: [{"last_seen": now}])
    monkeypatch.setattr(config, "db_insert", insert)
    monkeypatch.setattr(portfolio, "FIRMS", {"Accel": "https://a.test", "Thrive Capital": "https://t.test"})
    from hunter.sources import consider
    monkeypatch.setattr(consider, "fetch_companies", lambda f: [{"name": "S"}])
    cut = {"Accel": "12 of 30, page 2 answered 500"}

    def read(firm, timeout=25):
        asked.append(firm)
        return [{"name": firm + " Co"}], cut.get(firm, "")
    monkeypatch.setattr(portfolio, "read_firm", read)
    assert portfolio.refresh_if_stale(Cfg()) == [], "fresh and finished is left alone"
    notes = portfolio.refresh(Cfg())[1]
    assert any("PARTIAL (12 of 30" in n for n in notes)
    asked.clear()
    cut.clear()
    portfolio.refresh_if_stale(Cfg())
    assert asked == ["Accel"]
    asked.clear()
    assert portfolio.refresh_if_stale(Cfg()) == [] and asked == []


# ---------- 7. a company's own site ----------

def test_a_site_that_refuses_hunter_is_asked_once_and_left_unread(monkeypatch):
    asked = answers(monkeypatch, Resp(403))
    facts, notes = companyintel.site_facts("https://quillfield.test")
    assert facts == {} and notes == [companyintel.UNREAD + "site answered 403"]
    assert len(asked) == 1 and "hunter" in asked[0][1]["headers"]["User-Agent"]
    s = company.score_company(company.Facts(slug="q", name="Quillfield"))
    s.unread = notes[0]
    assert "403" in s.why()
    back = companyintel.restore({"slug": "q", "status": s.status, "why": s.why()})
    assert back.unread == notes[0]


def test_no_new_reader_calls_itself_a_browser():
    """Two LinkedIn and posting-page readers still do (docs/EDGE-CASES.md).
    The list may only get shorter."""
    src = pathlib.Path(R.__file__).parent
    found = {str(p.relative_to(src)) for p in src.rglob("*.py")
             if re.search(r"Chrome/\d|Safari/\d|Gecko/\d", p.read_text())}
    assert found <= {"run.py", "ats/linkedin.py"}, found


# ---------- 8 and 9. the paid source ----------

class Cfg:
    def __init__(self, **opts):
        self.opts = opts

    def require(self, k):
        return "t"

    def optional(self, k, d=""):
        return self.opts.get(k) or d


def _apify(monkeypatch, *, ledger, runs):
    """Apify and the ledger; returns the starts that were asked for."""
    def db_get(*a):
        if ledger is None:
            raise RuntimeError("down")
        return ledger
    monkeypatch.setattr(ap, "_db", lambda cfg: (db_get, lambda *a, **k: None, lambda *a: None))
    started = []

    def post(url, **kw):
        started.append(kw["params"])
        return Resp(201, {"data": {"id": "r", "status": "SUCCEEDED", "buildNumber": "1.2.3",
                                   "options": {"maxTotalChargeUsd": 1.0}}})

    def get(url, **kw):
        return runs
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests, "get", get)
    return started


def test_a_month_nobody_can_read_starts_no_paid_run(monkeypatch):
    for runs in (Resp(401), Resp(200, text="<html>")):
        started = _apify(monkeypatch, ledger=None, runs=runs)
        assert ap.month_to_date_usd(Cfg(), "t", actor_id=ap.PRIMARY_LINKEDIN) is None
        with pytest.raises(ap.ApifySpendUnknown):
            ap.run_actor(Cfg(), ap.PRIMARY_LINKEDIN, {}, max_charge_usd=1.0)
        assert started == []
    # Another actor has only the ledger to go by.
    _apify(monkeypatch, ledger=None, runs=Resp(200, {"data": {"items": []}}))
    assert ap.month_to_date_usd(Cfg(), "t", actor_id="other") is None
    # Either one is enough, and an empty month that was read is a real 0.
    assert ap.month_to_date_usd(Cfg(), "t", actor_id=ap.PRIMARY_LINKEDIN) == 0.0
    _apify(monkeypatch, ledger=[], runs=Resp(500))
    assert ap.month_to_date_usd(Cfg(), "t", actor_id=ap.PRIMARY_LINKEDIN) == 0.0


def test_an_actor_runs_its_default_build_unless_one_is_pinned(monkeypatch, capsys):
    started = _apify(monkeypatch, ledger=[], runs=Resp(500))

    def go(**opts):
        ap.run_actor(Cfg(**opts), "actor-a", {}, max_charge_usd=1.0)
        return started[-1]
    assert "build" not in go()
    assert "1.2.3, the actor's default" in capsys.readouterr().out
    assert "build" not in go(hunter_apify_builds='{"actor-b": "9.9.9"}')
    assert go(hunter_apify_builds='{"actor-a": "1.2.3"}')["build"] == "1.2.3"
    assert "pinned to 1.2.3" in capsys.readouterr().out
    n = len(started)
    with pytest.raises(ap.ApifyBuildSetting):
        go(hunter_apify_builds="1.2.3")
    assert len(started) == n


# ---------- 10. asking politely ----------

def test_a_rate_limit_is_waited_out_once_as_long_as_it_asks(monkeypatch, _no_waiting):
    asked = answers(monkeypatch, Resp(429, headers={"Retry-After": "7"}), Resp(200))
    assert polite.ask(requests.get, "u").status_code == 200
    assert _no_waiting == [7.0] and len(asked) == 2
    asked = answers(monkeypatch, Resp(503))
    assert polite.ask(requests.get, "u").status_code == 503
    assert len(asked) == 2 and _no_waiting[-1] == polite.DEFAULT_WAIT


def test_a_long_wait_or_a_spent_budget_is_not_waited_for(monkeypatch, _no_waiting):
    asked = answers(monkeypatch, Resp(429, headers={"Retry-After": "3600"}))
    assert polite.ask(requests.get, "u").status_code == 429
    assert len(asked) == 1 and _no_waiting == []
    answers(monkeypatch, Resp(429, headers={"Retry-After": "20"}))
    for _ in range(50):
        polite.ask(requests.get, "u")
    assert sum(_no_waiting) == polite.RUN_WAIT
    answers(monkeypatch, Resp(403))
    polite.ask(requests.get, "u")
    assert sum(_no_waiting) == polite.RUN_WAIT


def test_retry_after_reads_seconds_and_dates():
    now = datetime.datetime(2026, 12, 28, 12, 0, tzinfo=datetime.timezone.utc)
    assert polite.retry_after("5") == 5.0
    assert polite.retry_after("Mon, 28 Dec 2026 12:00:09 GMT", now) == 9.0
    assert polite.retry_after("Mon, 28 Dec 2026 11:00:00 GMT", now) == 0.0
    assert polite.retry_after("soon") is None and polite.retry_after(None) is None


@pytest.mark.parametrize("board", [ashby.board, greenhouse.board, lever.board])
def test_every_board_sweep_waits_out_one_rate_limit(monkeypatch, board):
    asked = answers(monkeypatch, Resp(429), Resp(200, [] if board is lever.board else {"jobs": []}))
    assert board("acme") == [] and len(asked) == 2
    answers(monkeypatch, Resp(429))
    with pytest.raises(requests.HTTPError):
        board("acme")
