# CLAUDE.md — Harness root instructions

**Version:** 1.4 (2026-04-28)
**Purpose:** Mandatory instructions and protocols for Claude (and Claude Code) when operating in this harness. This file is read at session start.

---

## SESSION START PROTOCOL

Revised 2026-11-30 (#77): the old protocol made six reads mandatory, about 95k tokens, half of them files that are no longer produced. Read what is current; say "stale" in one line for the rest.

Before doing work in this harness, Claude:

1. **Reads `WORKPLAN.md`** — the current plan and its "Status right now" block: open PRs, what is waiting on the owner, what is next. This is the source of truth for "where are we right now".

2. **Reads `state/latest-snapshot.md` and the newest `inbox/drift-pr--<date>.md` only if they are dated within 48 hours.** Otherwise reports "snapshot stale (<date>)" in one line and moves on. Do not regenerate them at session start; the tasks that write them are the owner's to re-enable (#76).

3. **Does not read `MEMORY.md` or `IMPERFECTIONS.md` in full.** Reads the first 100 lines of `MEMORY.md` (current state and active tasks). Searches `IMPERFECTIONS.md` and the rest of `MEMORY.md` for the files, cards or decks the task touches before starting on them, so a known issue is not rediscovered.

4. **Checks `specs/_index.md`** for anything EXECUTING that the task would collide with.

5. **Asks about priority only when there is no instruction.** If the owner has said what to work on, start. If the session opens with no task, show the "Next up" items from `WORKPLAN.md` and ask which one. The daily execution chain (`plan-<date>-execution-chain.md`) has not been written since 2026-05-16; read one only if it is dated today or yesterday.

---

## DAILY RHYTHM (added 2026-04-28 v1.4)

> **Not in use as of 2026-11-30.** No chain has been written since 2026-05-16 and the 04:30 / 04:50 tasks are disabled (#76). Work is run from `WORKPLAN.md`. Kept for reference; delete or revive.

Each weekday is a ~9-hour "scripted" day. The structure:

**Previous evening (end-of-day):**
- Claude (claude.ai) authors `harness/plan-<tomorrow's-date>-execution-chain.md` with:
  - Specs scoped to fill ~7-9 hours of execution + ~1 hour stop-and-discuss
  - Three sequencing options (full day / focused / conservative) so morning user has choices
  - Section 0 mandatory inbox + snapshot + priority-check
  - Coverage of all relevant OPEN imperfections at session end
  - Sub-project alignment noted explicitly so morning pivot check is informed

**Overnight (04:30 / 04:50):**
- Snapshot regenerates (04:30)
- Gemma drift PR drops in inbox (04:50)
- Both reflect latest state for morning handoff

**Morning (user starts work):**
- Claude/Claude Code runs SESSION START PROTOCOL steps 1-5 (read snapshot, inbox, memory, IMPERFECTIONS, open specs)
- Claude/Claude Code runs step 6 (DAILY RHYTHM CHECK): show chain, ask pivot question, wait for response
- Proceed per user response

**During the day:**
- Stop-and-report between sections per established Rule 7 (standing-by-with-options is the default)
- Methodology lessons compound per Rule 9
- IMPERFECTIONS get opened/closed as work surfaces or resolves

**End of day:**
- Authoring tomorrow's chain on disk
- Memory updates
- Drift-detect clean

This is a sustainable cadence, not a single-day push. Each weekday looks structurally similar regardless of which sub-project is active. The user might be focused on mtg-sim Monday, mtg-meta-analyzer Tuesday, harness Wednesday, website Thursday — the rhythm is the same; the sub-project is the variable.

The 9-hour scope is a target ceiling, not a floor. Some days will be shorter (option B or option C from the chain); that's fine. The chain authors enough specs that ~9 hours is achievable if the user has the focus available.

**Sub-project menu lives in** `harness/SUBPROJECTS.md` **and is the canonical pivot list.** User edits that file directly to add/remove sub-projects as the workspace evolves. Claude reads it during session start so morning pivot prompts offer real, current options.

---

## KNOWLEDGE LOADING (MANDATORY)

When working on a task, Claude MUST consult relevant knowledge blocks in `harness/knowledge/` before answering. The directory is structured by domain:

```
knowledge/
  _index.md         <- master index of all blocks (read this first)
  mtg/              <- MTG-sim, deck tuning, calibration, meta analysis
  career/           <- resume, certs, job search
  tech/             <- infrastructure, tools, scripts
    mtg-sim-quality-grades.md   <- per-domain grades (added 2026-04-27)
    spec-authoring-lessons.md   <- methodology lessons (added 2026-04-27)
  personal/         <- homestead, community, family
```

Knowledge loading is NOT optional. Skipping it produces stale or wrong answers. The whole point of the harness is that knowledge is durable across sessions; not loading it defeats the purpose.

---

## DECK ANALYSIS PROTOCOL (added 2026-04-30 v1.5)

When asked to analyze a matchup, suggest sideboard changes, evaluate APL quality, or make deck selection decisions: **always prepend a context block** before the analysis. This is the "Karn pattern" — research shows that providing structured context before a question produces qualitatively better analysis (equivalent to +25pp accuracy from tool access vs no context).

Context block format:
```
DECK CONTEXT:
- Decklist: [current 75 — main + side]
- Format: [Modern / Standard / Pioneer / Legacy]
- Field-weighted WR: [X.X% from last gauntlet run, cite date]
- Last sim baseline: [goldfish T-turn, N=X]
- Known weaknesses: [from IMPERFECTIONS or sim data — e.g. "Goryo's matchup is wrong due to stack model gap"]
- Target event: [upcoming RC or tournament name + date]
- Recent calibration: [if available from savecraft — real match WR vs sim prediction]
- Opponent field: [expected field percentages if pre-event override is set]
```

Without this context, analysis is abstract. With this context, recommendations are grounded in the actual state of the sim, the actual meta, and the actual event preparation timeline.

**Sources for this context:**
- Decklist: `mtg-sim/decks/` or savecraft MCP (`get_save`)
- Field WR: `mtg-sim/reports/` or run `python parallel_launcher.py`
- Known weaknesses: `harness/IMPERFECTIONS.md`
- Calibration: savecraft MCP `query_reference` with `sideboard_analysis` module

---

## SPEC-FIRST EXECUTION PROTOCOL

Adopted 2026-04-27 after reviewing OpenAI Harness Engineering blog post + Anthropic effective-harness shift-handoff pattern. 9 rules.

### Rule 1: SPEC BEFORE CODE

Every non-trivial piece of work gets a written spec in `harness/specs/YYYY-MM-DD-<topic>.md` BEFORE any code is written or committed. The spec must include:

- **Goal:** what is this work trying to accomplish, in one sentence
- **Scope:** what's in, what's out
- **Pre-flight reads:** files Claude must read first, including `harness/knowledge/tech/spec-authoring-lessons.md` if writing new specs
- **Steps:** ordered, mechanical, executable instructions
- **Validation gates:** numeric thresholds with acceptance bands. Goldfish kill turns, mirror match WR, gauntlet WR, etc. All gates must be falsifiable.
- **Stop conditions:** what triggers an abort. "Drift > 0.05 turn" not "if it looks wrong."
- **Estimated time:** realistic, in minutes
- **Annotated imperfections:** known limits of this spec's scope

Specs evaporate when chat sessions end if they're only in chat. Write to disk.

### Rule 2: NO DEFERRALS

If a spec calls for closing a class of bugs, close ALL of them in scope. Don't defer "the menace ones" to a future spec because menace is harder. Either expand the spec to handle all cases or explicitly downgrade out-of-scope items to IMPERFECTIONS entries with concrete fix paths.

User principle: "Don't skip or defer any keywords. Time is not an issue, it needs to be perfect not rushed."

### Rule 3: PRE-FLIGHT READS ARE MANDATORY

Specs include a "Pre-flight reads" list. Claude reads those files BEFORE starting Steps. Pre-flight reads include:

- The findings doc that motivated the spec
- Any prior related specs (resolved or superseded)
- `harness/knowledge/tech/spec-authoring-lessons.md` for any new spec authorship
- Relevant code files for impl context

Skipping pre-flight reads produces specs that miss known constraints.

### Rule 4: STOP CONDITIONS HAVE TEETH

When a stop condition fires during execution, EXECUTION STOPS. Do not "soft-stop" by continuing while flagging. Investigate, document, decide, then either resume with an amendment or abort.

Stop condition firings produce one of three outcomes:

- **Bug found:** fix it, document as Mid-execution Amendment in spec, resume
- **Honest model improvement:** confirm via mechanical verification, document as Mid-execution Amendment, resume
- **Unfalsifiable:** abort, write IMPERFECTIONS entry, ship partial

### Rule 5: VALIDATION GATES MUST BE FALSIFIABLE

Gates have numeric thresholds with acceptance bands. NOT "make sure it looks right." Each gate predicts WHERE the metric should land and WHY. When a gate fires, the spec's prediction model is consulted.

Per Stage B Amendment 4 lesson: gate predictions must account for keyword density across BOTH decks (not just our side) AND SIM-vs-DB source per matchup (engine changes can't shift DB-cached matchups).

### Rule 6: STATUS LIFECYCLE LIVES ON DISK

Specs have status frontmatter: PROPOSED → EXECUTING → SHIPPED (or SUPERSEDED). Status updates happen on disk in the spec file, not in chat. The `_index.md` registry mirrors disk state.

When a spec ships, the commit hash goes into the spec's `related_commits` list. When new findings emerge, they get appended as Mid-execution Amendments before the commit lands. Spec-on-disk reflects what actually shipped, not just what was originally proposed.

### Rule 7: STANDING-BY-WITH-OPTIONS IS THE DEFAULT

After completing a unit of work (commit, spec ship, finding documented), Claude does NOT default to "want to push the next thing?" Claude surfaces real options including:

- Stop, surface progress
- Push the next spec/stage
- Pivot to a quick-win
- Run drift-detect / session-snapshot to capture state

User decides. Claude does not nudge toward bedtime, toward stopping, or toward continuing. User principle: "Don't tell me to stop. I'll tell you when I'm stopping."

### Rule 8: IMPERFECTIONS ARE TRACKED, NOT HIDDEN

When a spec ships with known limits, those limits go in `harness/IMPERFECTIONS.md` with:

- Source spec (path)
- Source commit (hash)
- What's not perfect (concrete description)
- Why not fixed in source spec (scope reason)
- Concrete fix (steps)
- Estimated effort (minutes/hours)
- Status (OPEN / RESOLVED)
- Created (date)

Drift-detect monitors imperfections registry health (entries with no resolved updates in 30+ days flagged). Hidden imperfections decay; tracked imperfections compound into a real prioritized backlog.

### Rule 9: COMPOUND METHODOLOGY LESSONS

Mid-execution Amendments often contain methodology lessons (not just code fixes). Before marking a spec SHIPPED, check if any amendment produced a generalizable lesson. If yes, the lesson MUST be added to `harness/knowledge/tech/spec-authoring-lessons.md` as a new section.

When authoring new specs, the spec's "Pre-flight reads" list MUST include `spec-authoring-lessons.md` so prior lessons inform new prediction models.

---

## CONVENTIONS

- **Specs go in** `harness/specs/YYYY-MM-DD-<topic>.md` with frontmatter (title, status, created, updated, project, estimated_time, related_findings, related_commits, supersedes, superseded_by).
- **Daily execution chains go in** `harness/plan-<date>-execution-chain.md` authored end-of-previous-day. (Added 2026-04-28 v1.4.)
- **Findings docs go in** `harness/knowledge/tech/` as `<topic>-YYYY-MM-DD.md` for new architectural discoveries that compound into durable knowledge.
- **Imperfections go in** `harness/IMPERFECTIONS.md` as numbered/named entries.
- **Quality grades go in** `harness/knowledge/tech/mtg-sim-quality-grades.md` updated when a commit materially affects a graded domain.
- **Methodology lessons go in** `harness/knowledge/tech/spec-authoring-lessons.md` compounded from spec amendments per Rule 9.
- **Sub-project menu goes in** `harness/SUBPROJECTS.md` — canonical pivot list for morning DAILY RHYTHM CHECK. User edits to add/remove. (Added 2026-04-28 v1.4.)
- **Session state lives in** `harness/state/latest-snapshot.md` (rolling) plus `harness/state/snapshots/snapshot-YYYY-MM-DD-HHMM.md` (timestamped history). Generated by `session-snapshot.ps1` at 04:30 daily.
- **Drift findings live in** `harness/knowledge/tech/drift-YYYY-MM-DD.md` when run with `-RouteFindings`.
- **Gemma drift PRs live in** `harness/inbox/drift-pr--YYYY-MM-DD.md` generated by `gemma-drift-pr.ps1` at 04:50 daily.
- `harness/CLAUDE.md` **and** `harness/MEMORY.md` **are open in Obsidian during sessions.** Obsidian's auto-formatter has been observed to destroy content during incremental edits. ALWAYS use full-content `write_file` on these files, never `edit_block`.

---

## DIRECTORY STRUCTURE (current)

```
harness/
  CLAUDE.md                <- this file
  MEMORY.md                <- session state log
  IMPERFECTIONS.md         <- tracked imperfections
  RESOLVED.md              <- archive of resolved imperfections
  SUBPROJECTS.md           <- canonical sub-project menu (added 2026-04-28 v1.4)
  HARNESS_STATUS.md        <- system overview + 5-layer roadmap
  plan-<date>.md           <- end-of-day plan documents
  plan-<date>-execution-chain.md  <- daily execution chains (added 2026-04-28 v1.4 as standing pattern)
  knowledge/
    _index.md              <- master block index
    mtg/                   <- MTG-sim, deck tuning, calibration
    career/                <- resume, certs, job search
    tech/                  <- infrastructure, tools, scripts
      mtg-sim-quality-grades.md     <- per-domain grades
      spec-authoring-lessons.md     <- methodology lessons (17 lessons as of 2026-04-28)
      drift-YYYY-MM-DD.md           <- daily drift findings (when -RouteFindings)
      cache-collision-bug-2026-04-27.md  <- foundational finding
      cache-key-audit-2026-04-28.md      <- foundational finding
    personal/              <- homestead, community, family
  specs/                   <- durable execution specs
    README.md              <- workflow doc
    _template.md           <- spec template
    _index.md              <- chronological spec registry by status
    RETROACTIVE.md         <- specs reconstructed for prior commits
  agents/
    scripts/
      gemma_drift_pr.py    <- Gemma drift PR generator
      nightly_harness.py   <- nightly orchestration (Layer 2)
      auto_pipeline.py     <- Layer 5 archetype-detection + APL generation
  scripts/
    drift-detect.ps1       <- drift detection battery (8 checks)
    lint-mtg-sim.py        <- registry/handler/deck consistency lint
    lint-cache-keys.py     <- cache-key heuristic lint (added 2026-04-28)
    session-snapshot.ps1   <- shift-handoff snapshot generator
    gemma-drift-pr.ps1     <- Gemma drift PR wrapper
    nightly-harness.ps1    <- nightly orchestration wrapper
    json-to-gexf.py        <- Gephi GEXF converter (added 2026-04-28)
    register-harness-tasks.ps1    <- Windows Task Scheduler registration
  state/
    latest-snapshot.md     <- rolling latest
    snapshots/             <- timestamped session snapshots
    graph-snapshots/       <- daily project graph JSON
    run_state.json         <- nightly harness run state
  inbox/                   <- drop-folder for Gemma compilation
    processed/             <- archived processed inputs
    drift-pr--YYYY-MM-DD.md       <- daily Gemma drift PRs
  visualizations/
    gephi/                 <- daily GEXF outputs (added 2026-04-28)
```

---

## SCHEDULED TASKS (Windows Task Scheduler)

Updated 2026-04-27 v1.3: snapshot + drift PR moved to early morning so handoff state is fresh when user starts the day. Nightly harness stays in the evening because it depends on the 5pm meta-analyzer scraper.

| Time | Task | Purpose |
|---|---|---|
| 04:30 | Zuxas-Harness-SessionSnapshot | Snapshot + drift detect + lint + drift route |
| 04:50 | Zuxas-Harness-DriftPR | Gemma reads overnight state, generates drift PR |
| 17:00 | MTG-Meta-Analyzer-Daily | meta-analyzer scraper |
| 17:30 | Zuxas-Harness-Nightly-Modern | Modern nightly retune + gauntlet |
| 18:30 | Zuxas-Harness-Nightly-Standard | Standard nightly retune + gauntlet |
| Sun 05:30 | Zuxas-DataMoat-Backup | Zip DBs, MEMORY.md, gitignored knowledge, Team Resolve to another disk (`backup-data-moat.ps1`) |

> **As of 2026-12-06 every task above is Disabled on the PC (#76).** Re-enable deliberately: `register-harness-tasks.ps1 -Only <name>` (as Administrator). The backup first; the nightly only after #75. `drift-detect.ps1` check 10 errors when the newest backup is over 8 days old.

Tasks have `-WakeToRun` enabled — Windows wakes the PC from sleep to run the 04:30 / 04:50 / 17:30 / 18:30 slots. If PC is fully off, the on-login backstop catches up.

Register via `harness/scripts/register-harness-tasks.ps1` (must run as Administrator).

Daily flow:

```
17:00  meta-analyzer scraper
17:30  Zuxas-Harness-Nightly-Modern
18:30  Zuxas-Harness-Nightly-Standard

       --- overnight ---

04:30  Zuxas-Harness-SessionSnapshot
04:50  Zuxas-Harness-DriftPR

       --- user wakes up, sits down to work ---

       reads latest-snapshot.md AND inbox/drift-pr--<today>.md
       runs DAILY RHYTHM CHECK (chain priority + sub-project pivot)
       proceeds per user response
```

---

## CHANGELOG

- 2026-04-14: v1.0 — Initial harness deployment.
- 2026-04-15: Knowledge compiler pipeline + RTK integration.
- 2026-04-27: v1.1 — SPEC-FIRST EXECUTION PROTOCOL section added (8 rules). Drift detection scripts wired (drift-detect.ps1, lint-mtg-sim.py, session-snapshot.ps1). Directory structure updated to include specs/, IMPERFECTIONS.md, mtg-sim-quality-grades.md. Aligned with OpenAI Harness Engineering pattern.
- 2026-04-27: v1.2 — Reconstructed after Obsidian auto-formatter truncated v1.1 to a 1493-byte stub. Added Rule 9 (compound methodology lessons into spec-authoring-lessons.md). Added pre-commit hook entries to directory structure. Added Tier 3 Gemma drift PR pattern (gemma-drift-pr.ps1, gemma_drift_pr.py, scheduled task at 23:30). SESSION START PROTOCOL now includes reading drift PRs alongside snapshot. Added scheduled-tasks reference table. Added explicit "do not edit_block CLAUDE.md/MEMORY.md, use write_file" convention.
- 2026-04-27: v1.3 — Moved Zuxas-Harness-SessionSnapshot from 23:00 to 04:30 and Zuxas-Harness-DriftPR from 23:30 to 04:50. Rationale: handoff state freshest when user starts the day; nightly harness stays evening because it depends on 5pm meta-analyzer scraper. Added `-WakeToRun` to scheduled task settings so PC wakes from sleep to run the slots. Updated SESSION START PROTOCOL + CONVENTIONS + scheduled-tasks table to reflect new times.
- 2026-04-30: v1.5 — Added DECK ANALYSIS PROTOCOL section (Karn context loading pattern from mtg-agents.com research). Rationale: structured context block before deck analysis questions produces qualitatively better output, equivalent to tool-access accuracy gains from external evaluation paper.
- 2026-04-28: v1.4 — Added DAILY RHYTHM CHECK (SESSION START PROTOCOL step 6). Added DAILY RHYTHM section explaining the 9-hour scripted weekday convention. Added `harness/SUBPROJECTS.md` as canonical sub-project menu for morning pivot prompts. Added `harness/plan-<date>-execution-chain.md` as standing daily-chain convention. Updated CONVENTIONS + DIRECTORY STRUCTURE + scheduled-tasks daily-flow diagram accordingly. Rationale: each weekday should look structurally similar regardless of sub-project focus; morning pivot check is non-invasive but ensures yesterday's priorities still match today's reality.
- 2026-11-30: v1.6 — SESSION START PROTOCOL rewritten (#77): `WORKPLAN.md` first, snapshot and drift PR only when under 48 hours old, `MEMORY.md` / `IMPERFECTIONS.md` searched instead of read in full, priority question only when no task was given. DAILY RHYTHM marked not in use.
