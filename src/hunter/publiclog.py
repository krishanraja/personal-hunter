"""What a run may say in a log anyone can read.

The repository is public, so its Actions logs are too, and CLAUDE.md 3f says
counts only. That was a rule each step kept on its own; this is the door they
all go through.

One door, used by run.Summary and by every step that prints on a schedule:

  private(text)   marks a span that names a company, a role or a person
  open_line(text) an indented line that is known to carry only counts
  say(text)       print, through the rules below

hunter.yml sets HUNTER_PUBLIC_LOG. With it set, a marked span is dropped, a
line that starts with a space (the per-role detail) is counted instead of
printed, and a link, a role id or an address in what is left is masked. Not
set, on his own machine or a session's, nothing here changes a word.
"""
from __future__ import annotations

import os
import re
import traceback

ENV = "HUNTER_PUBLIC_LOG"
_START, _END, _OPEN = "\x02", "\x03", "\x05"
_SPAN = re.compile(f"{_START}[^{_END}]*{_END}")
_URL = re.compile(r"(?:https?://|\*\*\*/)\S+")
# A database filter names its row: job_id=eq.<company>%3A<title>.
_FILTER = re.compile(r"\beq\.[^\s,&)\]]+")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
# company-slug:title-slug, which is how hunter names a role. Whatever follows
# one on the line is about that role, so the line ends there.
_ROLE_ID = re.compile(r"(?<![\w/.-])[a-z0-9-]*[a-z][a-z0-9-]*:[a-z0-9-]*[a-z][a-z0-9-]*(?![\w]).*",
                      re.S)
_ROLE_ID_START = re.compile(r"(?<![\w/.-]):[a-z][a-z0-9-]+.*", re.S)


def on() -> bool:
    return os.environ.get(ENV) == "1"


def private(text) -> str:
    return f"{_START}{text}{_END}" if on() else str(text)


def open_line(text) -> str:
    return f"{_OPEN}{text}" if on() else str(text)


def full(text) -> str:
    """The whole line, for an email or a private table."""
    return re.sub(f"[{_START}{_END}{_OPEN}]", "", str(text))


def public(text) -> str | None:
    """One line as a stranger may read it, or None when it is detail."""
    # An error can carry a second line, and it is usually the row it failed on.
    text = str(text).split("\n")[0]
    opened = text.startswith(_OPEN)
    text = text.lstrip(_OPEN)
    if text[:1] in (" ", "\t") and not opened:
        return None
    out = _SPAN.sub("[named in private]", text)
    for pattern, mask in ((_URL, "[link]"), (_FILTER, "eq.[value]"), (_EMAIL, "[address]"),
                          (_ROLE_ID, "[role]"), (_ROLE_ID_START, "[role]")):
        out = pattern.sub(mask, out)
    return out


def say(text="") -> None:
    if not on():
        print(text)
        return
    # Every line on its own: a block joined with newlines is not one line.
    for part in str(text).split("\n"):
        line = public(part)
        if line is not None:
            print(line, flush=True)


def say_open(text) -> None:
    """say(), for an indented line that carries counts and no name."""
    say(open_line(text))


def crash(kind, _error, tb) -> None:
    """What a run that dies prints: where, and the class. The error's own words
    are left out, because they are where a role, a link or a database row is."""
    print("hunter stopped on an error it does not handle:", flush=True)
    for f in traceback.extract_tb(tb):
        print(f"  {os.path.basename(f.filename)}:{f.lineno} in {f.name}", flush=True)
    print(f"{kind.__name__} (its words are kept out of this public log)", flush=True)
