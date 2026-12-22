"""Which command a workflow run was asked for, said without saying its words.

GitHub prints every step's environment and script in a log anyone can read, so
a role id or a job link typed into the dispatch box was public before hunter
started. This reads the event from the file GitHub leaves on the machine,
writes the arguments to a file for the next step, and tells the log the command
and its flags only. The values are also registered as masks, which is what
hides one that something later prints.

  python -m hunter.dispatch      called by .github/workflows/hunter.yml
"""
from __future__ import annotations

import json
import os
import pathlib
import re
import shlex
from urllib.parse import quote

ARGV = "argv"
_WORD = re.compile(r"[a-z][a-z-]*")
_FLAG = re.compile(r"--[a-z][a-z-]*")


def argv_of(event_name: str, event: dict) -> list[str]:
    """The words hunter is run with. Every scheduled tick is a drain: the drain
    decides for itself whether a full run is owed (schedule.py)."""
    if event_name == "schedule":
        return ["drain"]
    if event_name == "repository_dispatch":
        cid = (event.get("client_payload") or {}).get("command_id")
        if cid:
            return ["drain", "--id", str(cid)]
        return [str(event.get("action") or "").removeprefix("hunter-")]
    if event_name != "workflow_dispatch":
        return [""]
    inputs = event.get("inputs") or {}
    # Split as a shell would split words. Nothing typed leaves nothing behind:
    # the hourly steps are gated on the arguments being exactly "drain".
    return [str(inputs.get("command") or "process"),
            *shlex.split(str(inputs.get("extra") or ""))]


def shown(argv: list[str]) -> str:
    """The command as a stranger may read it. "drain" and nothing else means
    the plain hourly drain, which is what the later steps are gated on."""
    flags = [a for a in argv[1:] if _FLAG.fullmatch(a)]
    held = len(argv) - 1 - len(flags)
    return " ".join([argv[0], *flags]
                    + ([f"(+{held} value(s) kept out of this public log)"] if held else []))


def masks(argv: list[str]) -> list[str]:
    """Every value typed, whole, in its parts, and as a link carries it."""
    out: list[str] = []
    for a in argv[1:]:
        if _FLAG.fullmatch(a):
            continue
        for part in [a, *a.split(",")]:
            for form in (part.strip(), quote(part.strip(), safe="")):
                if len(form) > 2 and re.search("[A-Za-z]", form) and form not in out:
                    out.append(form)
    return out


def main() -> int:
    event = json.loads(pathlib.Path(os.environ["GITHUB_EVENT_PATH"]).read_text("utf-8"))
    try:
        argv = argv_of(os.environ["GITHUB_EVENT_NAME"], event)
    except ValueError:
        # shlex's own complaint, and never the words it was about.
        print("the extra arguments have a quote that is never closed; nothing was run")
        return 2
    if not _WORD.fullmatch(argv[0]):
        print("no hunter command in this event; nothing was run")
        return 2
    for m in masks(argv):
        # The runner's own escapes. This line is a command to it, not a print.
        safe = m.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
        print(f"::add-mask::{safe}", flush=True)
    path = pathlib.Path(os.environ["RUNNER_TEMP"]) / ARGV
    path.write_bytes(b"".join(a.encode("utf-8") + b"\0" for a in argv))
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
        f.write(f"args={shown(argv)}\n")
    print(f"running: hunter {shown(argv)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
