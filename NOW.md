---
repo: krishanraja/personal-hunter
product: Hunter
as_of: 2026-12-22
head: see git log
lifecycle: live
production_url: none
state_doc: README.md
history_log: docs/history/LOG.md
truth_files: [docs/NORTH_STAR.md]
authority_order: [docs/NORTH_STAR.md, README.md]
steward: https://github.com/krishanraja/ai-harness/blob/main/docs/steward/RUNBOOK.md
---

# Hunter: where it is right now

## What it is

Krish's job search engine: it sources senior roles, scores them against his canon and builds the CV and cover letter for each. Krish sends.

## Who it is for and why it matters for Mindmake

Krish himself. It only surfaces roles that are literally the mission with a salary.

## Where it is right now (as of 2026-12-22)

<!-- north-star-state {"week_of": "2026-12-21", "week_target": 2, "current": null, "current_as_of": null, "current_source": null, "urgency": 4, "urgency_reason": "not measured yet"} --> **North Star number: U4, far behind.** Roles a week that are literally the mission with a salary, each packaged to pass the presentation bar first time: not measured. The 16 November 2026 deadline was missed. New ladder: 2 in the week of 4 January 2027, 10 by 15 February 2027. `python -m hunter.run stats` counts it from 2026-12-22 (`northstar.py`); it stays unmeasured until a role is first built after that date, because how earlier first builds ended was never kept.

- Lifecycle: live. Hunter is finding roles and nothing is being built from them: 88 roles staged in the nine batches from 22 November to 20 December, none scored, and no package since 20 November (counts from `hunter_seen_roles` and `hunter_krish_ratings`, read 21 December).
- The gap is one step wide. A package builds when a role scores 7 or more in K Krish Score, and the last score was on 19 November.
- The machinery runs: hourly drains and the 17 and 20 December batches succeeded, the judge decides in gate mode, and the Drive sweep finds 0 stray files.
- The paid LinkedIn sweep has been refused (401) in every batch since 12 November, so no LinkedIn role has reached Pipeline since. It needs a new token; the free sources still run.
- One part is off: the writing routine's Sunday and daily tasks have been switched off since 20 November. Only Thursday still runs (last on 17 December), so a letter waits for Thursday.
- The detail is in `README.md`; the rules are in `CLAUDE.md`.

## What changed recently

- 2026-12-22 **A month of silence is now an alarm.** A dead paid source, an unreadable board, two weeks with no package and a week with no score each reach Krish by name, inside one email a day for what hunter raises itself. The a16z board reads again (it had moved to new ids and read 0 jobs since 26 November), every reply in the last 120 days is read rather than the newest 200, one bad Applied date no longer stops the applied sync, and every line of the Actions log now goes through one counts-only door (`publiclog.py`), and what is typed at a hand dispatch no longer reaches it (`dispatch.py`).
- 2026-12-22 **An alarm counts as told only when its email went.** If Gmail refuses hunter permission to send, `notify.send_email` says so without raising, and the watchdog and the review email marked the news as told anyway, so a stuck approval would never have been raised again. Both now try again on the next run, and the failed run row is still written once. Not a live case: the permission works today
- 2026-12-21 **The documents match the running system again.** The README described a schedule, a loop and a company list of gates that changed in October; it now leads with the score that builds a package. Older entries moved to `docs/history/LOG.md`.

## What is next and what is waiting on Krish

- Next (2026-12-21): Krish opens Pipeline and puts a 1 to 10 in K Krish Score on the top ten rows. Each 7 or more queues a letter; scored before Thursday 24 December 10:17 UTC, it is written in that run and the CV and letter build after it. Proof: `python -m hunter.run stats` shows a scored batch, and at least one package is dated after 21 December.
- North Star check (2026-12-21): holds.

Holds, each with its way out:

- The LinkedIn sweep. Way out: Krish makes a new Apify token and puts it in system_config as `hunter_apify_token`. Proof: preflight says "Apify answers to the token" in the next batch.
- One email per role he prepares (issue 70). The stray file report is gone, and every problem or reminder hunter raises itself is held to one email a day. Mail about a step of his still goes when it happens: the review email, the Submitted receipt, a letter line it needs, and the Apply email per role, because that one carries the documents and the note to a person. Way out: Krish says whether those should move into a daily digest too.
- The writing routine's Sunday and daily tasks are off, so letters and form answers wait up to a week, and Sunday's cases go to the API, where 8 of the 15 asked for on 6 and 13 December failed their check. Way out: Krish switches "hunter writer, daily letters" and "hunter writer, Sunday" back on in Claude's scheduled tasks, or says Thursday alone is enough.
- Nine case requests from 20 December are queued. Way out: none needed before 22 December, when they are 48 hours old and the API writes them.
- A live Workday or iCIMS fill is unproved. Way out: Krish opens one from its Apply email on extension 1.7.0 and says what stayed blank.
- Page reading (Firecrawl) and web search (Parallel) keys exist and nothing uses them. Way out: Krish picks the route, an edge function or a copy in `system_config`; the first trial is the 43 companies in `docs/evals/BROWSER_EVAL.md`. The map is in `docs/history/notes/2026-11-20-firecrawl-parallel-keys.md`.
- One role marked applied on 5 November was not in the Apply emails. Way out: Krish confirms or corrects its row on the Applied tab (`docs/history/notes/2026-11-05-judge-carry.md`).

## Read next

- `docs/NORTH_STAR.md`: the North Star, its number and its weekly ladder.
- `README.md`: what this repository is and how it runs.
- `CLAUDE.md`: the operating contract, and the failure behind each rule.
- `docs/history/LOG.md`: what was rolled off this page.

## Do not trust

- `docs/HANDOVER_LETTERS.md` and the dated entries in `docs/ONE_SYSTEM.md` as current state. They are records; `CLAUDE.md` decides.
- A green test suite as proof that the roles are good. The scores in K are the proof.
