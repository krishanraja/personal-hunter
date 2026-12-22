"""The North Star number, counted (docs/NORTH_STAR.md).

Roles a week that are literally the mission with a salary, each packaged to
pass the presentation bar first time. By the definition of 2026-12-21 a role
counts when Krish scores it 7 or more, and as packaged first time when its CV
and letter pass every gate on the first build.

The score was recorded already. How a FIRST build ended was not: a build that
passes writes over the refusal before it, so by the time anybody counts, every
package looks as if it passed at once. `note_first_build` writes the first
outcome beside the other marks in hunter_alerts, where the first write stands.
A letter the check refused before the build counts against it too: that is a
gate failing, one step earlier.

A role first built before the record existed is unknown, said as unknown, and
never counted as a pass. Counts only: this reaches the public log.
"""
from __future__ import annotations

import datetime
from dataclasses import dataclass

from .config import ALL_ROWS, Config, db_get, db_insert

TABLE = "hunter_alerts"
KIND = "trouble"
PREFIX = "first-build:"
GOOD_SCORE = 7


def note_first_build(cfg: Config, row: dict, ok: bool, now: str) -> list[str]:
    """Lines for the summary: none when it was recorded or is not a first
    build, one when the record failed. Never stops a build."""
    if row.get("package_built_at"):
        return []
    try:
        db_insert(cfg, TABLE, [{"kind": KIND, "fingerprint": PREFIX + str(row["job_id"]),
                                "detail": {"ok": bool(ok), "at": now}}],
                  on_conflict="kind,fingerprint", ignore_duplicates=True)
    except Exception as e:
        return [f"first build outcome not recorded ({e.__class__.__name__}), so the "
                f"North Star count will miss this role"]
    return []


@dataclass
class Week:
    monday: datetime.date
    first_time: int = 0      # the number: 7 or more, and passed first time
    built: int = 0           # 7 or more, first built this week, either way


def _monday(stamp: str) -> datetime.date | None:
    try:
        day = datetime.datetime.fromisoformat(str(stamp).replace("Z", "+00:00")).date()
    except ValueError:
        return None
    return day - datetime.timedelta(days=day.weekday())


def count(cfg: Config) -> tuple[list[Week], bool]:
    """(one Week per week with a first build, oldest first; whether any first
    build has been recorded at all)."""
    from . import ratings
    marks = db_get(cfg, TABLE, {"select": "fingerprint,detail", "kind": f"eq.{KIND}",
                                "fingerprint": f"like.{PREFIX}*", "limit": ALL_ROWS})
    good = {jid for jid, r in ratings.latest(cfg).items()
            if r.get("kind") == ratings.SCORED and int(r.get("score") or 0) >= GOOD_SCORE}
    refused: dict[str, str] = {}     # role -> its earliest refused letter
    for d in db_get(cfg, "hunter_drafts", {
            "select": "ref,requested_at", "kind": "eq.letter", "status": "eq.failed",
            "order": "requested_at.asc", "limit": ALL_ROWS}):
        refused.setdefault(str(d.get("ref")), str(d.get("requested_at") or ""))
    weeks: dict[datetime.date, Week] = {}
    for m in marks:
        jid = str(m.get("fingerprint") or "")[len(PREFIX):]
        detail = m.get("detail") or {}
        monday = _monday(detail.get("at") or "")
        if jid not in good or monday is None:
            continue
        w = weeks.setdefault(monday, Week(monday))
        w.built += 1
        # A letter refused after the first build belongs to a later rebuild.
        w.first_time += bool(detail.get("ok")) and not (
            jid in refused and refused[jid][:19] <= str(detail.get("at"))[:19])
    return [weeks[k] for k in sorted(weeks)], bool(marks)


def lines(cfg: Config, today: datetime.date) -> list[str]:
    this = today - datetime.timedelta(days=today.weekday())
    try:
        weeks, recorded = count(cfg)
    except Exception as e:
        return [f"North Star number: not measured, the record could not be read "
                f"({e.__class__.__name__})"]
    if not recorded:
        return ["North Star number: not measured yet. No first build has been recorded "
                "since the count began on 2026-12-22"]
    by = {w.monday: w for w in weeks}
    now = by.get(this, Week(this))
    out = [f"North Star number, week of {this}: {now.first_time} role(s) scored "
           f"{GOOD_SCORE} or more and packaged first time, of {now.built} first built"]
    out += [f"  week of {w.monday}: {w.first_time} of {w.built}"
            for w in weeks[-6:] if w.monday != this]
    return out
