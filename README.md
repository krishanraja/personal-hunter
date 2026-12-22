# hunter

Hunter exists to put roles in front of Krish that are literally the mission
with a salary, each with a CV and cover letter good enough to send unedited.
A week that ends with roles staged and none scored has not done its job.

It sources senior roles, gates and judges them against canon, stages the best
on the Pipeline sheet, and builds a CV and cover letter for each one Krish
wants. The system drafts; Krish sends.

- The target and its deadline: [`docs/NORTH_STAR.md`](docs/NORTH_STAR.md).
- Where it stands and the one next step: [`NOW.md`](NOW.md).
- The rules, and the failure behind each: [`CLAUDE.md`](CLAUDE.md).

**To move it today:** score the top of Pipeline 1 to 10 in K Krish Score. A 7
or more builds the package.

## Governing spec

The canon (Supabase `canon_documents`, slug `krish-canon`) governs. Section 9
is the operating spec: 9.1 sourcing universe, 9.2 presentation bar, 9.3 the two
auto-rejects, 9.4 the verification gates (`gates.py`; hunter has since added more), 9.9 artifact registry, 9.12 template
contract, 9.13 Pipeline tab spec including the mandatory two-way
reconciliation. hunter files canon changes to `workflow_proposals` with status
`proposed` and never edits canon, with one exception Krish ruled on:
`canonwrite.py` appends Krish's own reply to a fact question to 9.14.

## Ground rules

- No em dashes anywhere, enforced by `tests/test_repo_guards.py`.
- Never send anything to a company. The only outbound channel is `notify.py`,
  which can only reach Krish: the recipient is checked against a hard coded
  allowlist in code, not promised in a comment.
- Every application is emailed to Krish for approval before anything moves,
  with links to the CV and cover letter (`Profile` row 60, both gates).
- Never commit a secret. Secrets live in Supabase `system_config` and are read
  at runtime. The environment carries exactly two values: `SUPABASE_URL` and
  `SUPABASE_SERVICE_ROLE_KEY`.
- Per-role copies only, one folder per application under Hunter's Drive folder.
  Never a new master, never a version number on a copy.
- Letters, CVs and form answers follow the house style and are written by the
  routine in [`docs/ROUTINE_WRITER.md`](docs/ROUTINE_WRITER.md), then checked by
  hunter before use (`CLAUDE.md` 3g).
- The masters are read live at run time. Cached descriptions of them are never
  trusted; `read_master_facts` refuses to build when the live structure moves.

## The approval gate

`notify.py` sends through Gmail `users.messages.send` on the OAuth plane, and the
reply loop reads through `gmail.readonly`. Both are granted. The steps below are
for granting them again if Google ever revokes the token, on a machine with a
browser.

Use the standalone script at the repo root. It is standard library only: no
`pip install`, no `PYTHONPATH`, no repo import, so it runs on a bare Python on
any machine. Save the one file anywhere and run it:

```
python grant_gmail.py            # writes the new token to system_config
python grant_gmail.py --print    # prints it instead, if the write fails
```

It prompts for the Supabase URL and service role key if they are not already in
the shell (the key is read hidden), and fetches the OAuth client id and secret
from `system_config` itself.

`python -m hunter.oauth_grant` is the same flow as an importable, tested module,
for use inside a checkout where the package is installed (`pip install -e .`).
A test asserts the two request identical scopes, so they cannot drift.

It opens a loopback consent flow, requests all five scopes together
(`documents drive spreadsheets gmail.send gmail.readonly`), and refuses to write
unless all five come back AND a Gmail call and a Sheets read both succeed. A consent that added
`gmail.send` while dropping `spreadsheets` would break the sheet writer with no
visible error until the next scheduled run, so that check is the point of the
module. Without a grant, `notify.send_email` falls back to stdout and says
how to fix it, so everything downstream stays testable.

## Runtime

GitHub Actions, `.github/workflows/hunter.yml`. The two repo secrets are
`SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY`; everything else is read from
Supabase `system_config` at run time.

- Two batches a week are owed: Sunday 13:00 London and Thursday 08:27 UTC
  (`run`, which is process then source). `schedule.py` decides on every drain
  whether one is owed, from the run record, so a late clock delays a batch and
  never loses it.
- Hourly: `python -m hunter.run drain` and the passes around it. The clock is
  Control Center's (`api/hunter/tick.ts`), which sends `hunter-drain`. The
  six-hourly cron in the workflow is only the fallback.
- A Control Center button arrives as a `repository_dispatch` (`hunter-run`,
  `hunter-process`, `hunter-source`, `hunter-packages`) carrying the
  `hunter_commands` id and runs within a minute.
- `workflow_dispatch` runs any command by hand. What you type in the extra box is
  kept out of the public log; only the command and its flags are printed.
- One job at a time (`concurrency: hunter`), so two runs never touch the
  sheet together.

The Claude Routines that ran this before 2026-09-07 are retired.

## The loop

Krish scores a role 1 to 10 in K Krish Score on the Pipeline tab, and says why
in M Krish Reaction when there is something to say. In the hourly drain:

- **7 or more** builds the CV and cover letter (`score-builds`, at most three a
  run, highest score first). The writing routine drafts the letter first.
- **6** stays on Pipeline.
- **1 to 5** leaves for the Applied tab, and hunter learns from it.

When a package is ready, the Hunt lane in Control Center prepares the form and
sends the Apply email. Krish opens the filled form and presses Submit.

Column A (Yes, Applied, Declined - reason) still works and is the older record.
Applied or Declined there always wins, and a score wins over an older Yes.
`process` handles it, in order: reconcile the sheet with
`hunter_seen_roles`, record verdict events, build a CV and cover letter for
every Yes without a package (a URL with no ATS key is checked through board
discovery, then the page itself; unknown liveness is built and marked
"Materials staged - liveness unverified", verifiably dead is marked "Posting
dead, cannot build" and the row stays), write the warm path person and
evidence for every Yes, move Applied and Declined rows to the Applied tab,
sort by score, and print the learning report. `run` is `process` followed by
sourcing. Companies Krish declined as business uninteresting or domain
expertise are gate G12 from then on; `hunter_company_allow` in system_config
reverses one.

Sheet layout is `sheet.HEADERS` (33 columns), asserted against canon 9.13 at
every start. K Krish Score and M Krish Reaction are his: hunter never writes
them and gives them no default. The Applied tab is brought to the same layout
by `Sheet.ensure_archive_columns`, which settle and process run before anything
reads or writes it.

## The company question

Before hunter asks whether a seat is his shape, it asks whether the business
is worth his time. `company.py` scores a company out of 10 from five
weighted components and two penalties, on evidence gathered free by
`companyintel.py` from the company's own homepage, its about page, the
opening of its own job postings, its job board, the a16z index and other
firms' portfolio boards. Nothing is stored without a source URL, and a
component with no evidence is recorded as unknown rather than as zero.

G14 applies it at staging: a role reaches the sheet only if its company
clears the floor, unless the role itself is exceptional. A company hunter
could not read is ranked lower, never refused, because refusing on an absent
observation is the one thing this repo will not do.

- `companies [--apply]` scores every company on the Target Companies tab and
  shows its working. With `--apply` it writes the score, the computed tier,
  the board, the roles seen and his own verdict counts into hunter's columns
  beside his, and never into his own.
- `discover [--apply]` scores companies he has never named, found in what
  hunter already discards, and proposes the best of them under his list.
- `portfolios` refreshes the VC portfolio boards behind the backing
  component. It runs itself weekly inside a sourcing run.
- `stats` prints the accept rate per batch, split by source and company
  tier. It is the number that fell from 77 percent to 6 while nothing was
  watching, and the invariants layer now raises it after two batches below
  35 percent.

The Target Companies tab is the live surface. Columns A to H are his;
hunter writes to the right of them and below his content, never over either.
Canon 9.1 is regenerated from the tab through a `workflow_proposals` row,
never edited from code.

## The apply layer

`src/hunter/apply/` reads a posting's real application form and resolves every
field against the answer tabs Krish already maintains in the workbook. It fills;
it never submits and never contacts a company.

- `bank-check` (read only) reports the state of `Application Info Bank`,
  `Profile` and `Interview Answers`: how many answers are stored, which declared
  cells are still empty, which are Krish's alone to give, and any master doc
  pointer that canon 9.9 lists as superseded.
- `audit-forms [--apply] [--limit N]` reads the form for every Yes row and
  derives the six columns that were dead fields until now (`Application Format`,
  `Attachment Style`, `Additional Questions`, `Form Complexity`,
  `Autonomy Score`, `Form Audit Date`). Dry run by default. It never writes
  column A, `Application Status` or `Applied Date`.

Form contracts come from public endpoints, the same ones a candidate sees before
typing anything: Ashby via `jobs.ashbyhq.com/api/non-user-graphql` (where `field`
is a JSON scalar and must be requested bare, and introspection is disabled, so
`apply/ashby_form.QUERY` is a captured contract), Greenhouse via
`boards-api.greenhouse.io/.../jobs/{id}?questions=true`. Workday and iCIMS sit
behind the employer's own sign-in, so the extension fills them a step at a time
in Krish's browser (`CLAUDE.md` 3k). Google Careers and
LinkedIn need a signed in session, so their forms are recorded as unreadable
rather than guessed at.

Two rules the resolver will not bend. An answer to a select must be one of that
select's own option labels, so a stored "No" that matches nothing on the form is
refused rather than forced. And a question that enumerates places is answered by
testing the list, never by assuming: Socure asks whether Krish resides in one of
eleven states that do not include New York, and the answer is No.

Fixtures are written with `json.dump(..., ensure_ascii=True)`. The em dash guard
scans every `.json` in the tree with no exemption, and the live Aptos Labs
response really does contain em dashes.

## Is it actually working

```
python -m hunter.run doctor            # everything, including the live endpoints
python -m hunter.run doctor --offline  # just the git and version checks
```

`pytest` checks this repository against itself. `doctor` asks a different
question: does what is DEPLOYED agree with what is built. It reads only, writes
nothing, and is safe to run while an application is open.

It exists because three drifts that cost most of a day all passed the test suite
clean:

- a fix sat on a branch while `main` was behind it, and `main` is where the
  browser extension Krish downloads comes from
- the scheduled workflow reads `.github/workflows/` from `main`, so a command that
  existed only on a branch never ran and his APPROVE sat unread
- the control-center endpoint the extension POSTs to was written, committed
  locally and never pushed, so the sheet kept saying Not applied on roles he had
  applied to

See `CLAUDE.md` for the rules those failures produced.

## Tests

```
pip install -e ".[dev]"
pytest            # offline suite, no network, no credentials
HUNTER_LIVE=1 pytest -m live   # live checks, needs the two env vars
```

`tests/fixtures/letter_master.json` is a captured Docs API response of the
live letter master used by the bold-run retention tests. Recapture it after
Krish edits the master in place.
