"""Asking somebody else's site, and knowing when it did not answer.

Two rules every sweep and every liveness check shares:

  A refusal, a rate limit or an outage is UNKNOWN. It is never "the posting
  is gone" and never "there is nothing here". Only a real not-there (404 or
  410), or a page that loaded properly and says so, is an answer. Whatever
  could not be read raises, and the caller records it as unread.

  A site that says "slow down" is asked once more, after the wait it named,
  and only when that wait is short. The waits of one run are capped together,
  so an outage costs a run two minutes and not an hour.
"""
from __future__ import annotations

import datetime
import threading
import time
from email.utils import parsedate_to_datetime

ASK_AGAIN = (429, 503)
GONE = (404, 410)
DEFAULT_WAIT = 2.0
MAX_WAIT = 20.0        # one wait; a longer Retry-After is not worth holding a run for
RUN_WAIT = 120.0       # every wait in this process, added up

_lock = threading.Lock()
_waited = 0.0


class Unread(RuntimeError):
    """The page was not read, so nothing is known. Never "gone"."""


def retry_after(value, now: datetime.datetime | None = None) -> float | None:
    """Seconds a Retry-After header asks for: a number or an HTTP date."""
    text = str(value or "").strip()
    if not text:
        return None
    if text.isdigit():
        return float(text)
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=datetime.timezone.utc)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    return max(0.0, (when - now).total_seconds())


def _may_wait(seconds: float) -> bool:
    global _waited
    with _lock:
        if seconds > MAX_WAIT or _waited + seconds > RUN_WAIT:
            return False
        _waited += seconds
        return True


def ask(send, *args, **kwargs):
    """send(...) once, and once more after a 429 or 503. Returns the last
    response as it stands: a second refusal is the caller's to read as
    unknown. `send` is requests.get, requests.post or a session's own."""
    r = send(*args, **kwargs)
    if getattr(r, "status_code", 200) not in ASK_AGAIN:
        return r
    wait = retry_after((getattr(r, "headers", None) or {}).get("Retry-After"))
    if not _may_wait(DEFAULT_WAIT if wait is None else wait):
        return r
    time.sleep(DEFAULT_WAIT if wait is None else wait)
    return send(*args, **kwargs)


# What a bot check or a block page carries, served with any status. Not
# "challenge-platform": Cloudflare puts that script on ordinary pages too.
_CHALLENGE = ("<title>just a moment", "_cf_chl_opt", "cf-chl-", "attention required! | cloudflare",
              "captcha-delivery.com", "px-captcha", "incapsula incident id",
              "verify you are human", "verifying you are human")


def is_challenge(page: str) -> bool:
    low = (page or "").lower()
    return any(mark in low for mark in _CHALLENGE)
