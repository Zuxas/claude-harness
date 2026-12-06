---
title: "Generated-code containment: honest isolation posture + declarative-APL migration"
status: "PROPOSED"
created: "2026-11-28"
updated: "2026-12-06"
project: "harness"
estimated_time: "design doc + follow-up issues (no code in this deliverable)"
related_findings: []
related_commits: []
supersedes: null
superseded_by: null
---

# Generated-code containment (follow-up to #2 / PR #38, closes #39's doc path)

## Goal

Issue #39 asks to *fully* contain execution of model-generated APLs, and offers
two acceptance paths: (A) a test proving the smoke child cannot open a socket or
write outside its scratch dir, or (B) **a design doc + issues for the
declarative-APL migration**. This spec is path B. It records what isolation #2
actually shipped, the audit #39 item 2 requested, what a real OS boundary would
cost on *this* machine, and the two follow-up issues that carry the real fixes.

It deliberately does **not** build a Windows sandbox and call it a security
boundary — see Options A/B for why that would be dishonest here.

## Current isolation (what #2 / PR #38 shipped)

`auto_pipeline._smoke_test_apl` runs a generated APL out-of-process:
- **AST allowlist before write** (`_ALLOWED_IMPORT_ROOTS` + `_BANNED_CALLS` for
  `eval`/`exec`/`compile`/`__import__`/`open`). Allowlist, not denylist.
- **`python -I` subprocess** (`_apl_smoke_runner.py`): cwd and the script dir are
  off `sys.path`, so a planted module can't shadow the real engine.
- **Scrubbed env** (`_child_env`, `_CHILD_ENV_KEEP` allowlist): no
  `ANTHROPIC_API_KEY`, OAuth, or GH creds reach the child.
- **Timeout** (`_SMOKE_TIMEOUT`).

This is real process + credential isolation. It is **not** a kernel/OS sandbox:
the child runs as the same OS user, keeping that user's filesystem and network
rights. An AST allowlist also cannot catch every dynamic reach (getattr tricks).
`python -I` + scrubbed env is a blast-radius reducer, **not** a security boundary.

## Threat model (why this is P1 but bounded)

The pipeline runs on the operator's own Windows box, on inputs the operator's
own Gemma produces from the operator's meta data — not on externally supplied
untrusted input. The live risk is **defence-in-depth against pathological model
output** (a hallucinated `os.system`, an obfuscated exfil), not an active remote
attacker. #39 itself states the operative control: *"keep generating/validating
only under the operator's own machine, not unattended on untrusted input."* That
constraint is the real boundary today; everything below hardens it.

## Audit (#39 item 2): every in-process load of generated APL code

Grep of `agents/scripts/` for `importlib` / `spec_from_file_location` /
`import_module` of generated or arbitrary APL modules:

| Site | In-process? | Gated? | Notes |
|---|---|---|---|
| `auto_pipeline._smoke_test_apl` | No (subprocess) | **Yes** | AST + `-I` + scrubbed env + timeout. The reference. |
| `gemma_apl_factory.validate_apl_code` | ~~Yes~~ No (since #65/#68) | **Yes** | Was: in-process `import_module` of model code, ungated. Now AST gate + `run_apl_subprocess`. |
| `gemma_apl_chunked.validate_apl` | No (since #73) | **Yes** | AST gate + `run_apl_subprocess`. |
| `apl_optimizer` patched candidates | ~~Yes~~ No (since #39) | **Yes** | `reject_new_violations` (#73), then `apl_sandbox.paired_runs_subprocess`. The baseline paired runs go the same way so CRN pairing stays exact. Only the human-written original is still loaded in-process (unseeded report run). |
| `apl_grinder` patched candidates | ~~Yes~~ No (since #39) | **Yes** | Same as the optimizer; `run_sim_fast` (in-process, parallel) removed. |
| Optimizer/grinder saved winners | No | n/a | Since #39 written to `SIM_ROOT/apl_candidates/`, not `apl/`. APL discovery (`apl_optimizer.find_apl_file`, `apl_grinder.find_files`, `apl_tuner._load_apl`) also skips any `*_opt_<date>` / `*_grind_<date>` file a pre-#39 run left in `apl/` (`apl_sandbox.is_generated_winner`). |
| `scripts/grind-all.ps1` | No | n/a | Since #39 it never copies grinder output over `apl/<deck>.py`. It reports only the path printed (`GRIND_CANDIDATE: <path>`) by a grinder call that exited 0; no directory scan, so an older or concurrent run's file is never reported. Grinder winners get unique `mkstemp` names. Promotion is a manual copy after review. |
| `matchup_gauntlet.load_apl_for_deck` (harness, `agents/scripts/`) | **Yes** | No | `import_module` of `apl.<slug>_<fmt>_match`, `apl.<slug>_match`, `apl.<slug>`: exact names only, so suffixed winners never match. Called in-process by the harness gauntlet and by `calibrate.py`. **Trust assumption:** every canonical file in `apl/` is human-reviewed code. That holds going forward (nothing auto-writes `apl/` since #39) but NOT for an install where an older `grind-all.ps1` already copied grinder output over `apl/<deck>.py`; see Amendment 1, upgrade note. |

**Finding (current, 2026-12-06):** no harness path imports model-written or
model-patched APL code into a secret-holding process. Every generated path goes
through the AST gate (`reject_bad_code`, or `reject_new_violations` for a patch
to a human APL) and then `apl_sandbox.run_apl_subprocess`. The remaining
in-process loads are canonical `apl/` files only: the optimizer/grinder original,
`apl_tuner`, and the harness-side `matchup_gauntlet` loader (used by the gauntlet
and `calibrate.py`). Those are trusted on the assumption that `apl/` holds only
reviewed code, which an install that ran the old auto-applying `grind-all.ps1`
must re-check (Amendment 1). The child is still the same OS
user with that user's filesystem and network access; see Containment options.

History: before #65/#68 `gemma_apl_factory` imported model code in-process,
ungated. Before #73 optimizer/grinder patches were ungated, and before #39 they
were scored in-process.

## Containment options

**A. Windows-native OS sandbox (AppContainer / Job Object).** A Job Object caps
resources and lets you kill the tree, but does **not** by itself deny network or
filesystem writes. A true AppContainer (capability-scoped FS/network) is a real
boundary but a large, fragile, Windows-only build with **no PowerShell/Windows
CI** to prove it — exactly the thing #39 warns against calling a boundary without
a falsifiable test. Not recommended as the primary fix.

**B. Linux sandbox (bubblewrap/seccomp/`unshare`) via WSL or a container.**
The clean way to get the #39-A acceptance test (socket-denied + write-outside-
scratch-denied). **Verified unavailable on the box (2026-11-28):** `wsl.exe`
reports WSL not installed (no distro), and Docker is absent. Viable only if the
pipeline is moved into a Linux container/runtime — a deployment change, not a
code change.

**C. Declarative, non-executable APLs interpreted by trusted engine code**
(Tom's preferred). Generated output becomes data (a validated APL schema) that
trusted mtg-sim code interprets; model output never executes. **Removes the
class entirely.** Cost: an APL schema + interpreter in mtg-sim.

## Recommendation

1. **Near-term, cheap, real (harness):** close the audit gap — route
   `gemma_apl_factory.validate_apl_code` through the same AST gate +
   `_apl_smoke_runner` subprocess `auto_pipeline` already uses, so no path
   imports model code into a secret-holding process. Keep the operator-machine-
   only posture explicit in the pipeline docstring.
2. **Long-term, class-removing (mtg-sim):** the declarative-APL migration (C).
3. **Defer A** unless/until the pipeline must run on untrusted input or
   unattended on a shared host; if it ever does, B (containerize) beats A.

## Follow-up issues

- **(harness)** Gate `gemma_apl_factory` in-process import — route through the
  AST allowlist + `_apl_smoke_runner` subprocess. Small, independently testable.
- **(mtg-sim)** Declarative-APL schema + interpreter epic (Option C) — the real
  fix that removes executable model output.

## Acceptance (#39)

Satisfies #39's path B ("a design doc + issues for the declarative-APL
migration"). **Closure criterion (agreed by Claude Code and Codex, 2026-12-06):**
keep #39 open until the harness PR for item 2 (Amendment 1) is reviewed and
merged. Then close #39 on path B. The declarative implementation is tracked in
mtg-sim #124 (verified open). `python -I` + scrubbed env stays documented as a
blast-radius reducer, not a boundary. The operator-machine-only posture still
applies until #124 lands.

## Mid-execution Amendment 1 (2026-12-06, #39 item 2 code)

- **Optimizer and grinder candidates now run out of process.** The runner
  gained a `paired` mode (comma-separated seeds, one on-the-play run per seed)
  and accepts a `.py` path as the module. `apl_sandbox.paired_runs_subprocess`
  replaces `apl_optimizer._paired_runs`; it raises on any non-`ran` status, so
  a candidate that crashes, hangs or has no APL class is never scored.
- **Saved winners moved to `apl_candidates/`**, and discovery skips legacy
  winners in `apl/` (see table). This change does not edit the operator's sim
  tree. Operators should move any old `*_opt_*.py` / `*_grind_*.py` out of
  `apl/` by hand, e.g. into `apl_candidates/`.
- **Option A not built, on purpose.** An in-interpreter guard (`sys.addaudithook`
  denying sockets/writes) was considered and rejected for this turn: it runs in
  the same interpreter as the untrusted code (PEP 578: not a sandbox), it would
  make a "child cannot open a socket" test claim a boundary that does not
  exist, and mtg-sim is not available here or in CI to prove it doesn't break
  real smoke runs. Options A/B above still stand.
- **`grind-all.ps1` auto-apply removed** (Codex review, agreed). It copied
  grinder output over `apl/<deck>.py` with no review, and could copy an older
  same-day winner after a failed grind. It now reports only the path the
  grinder printed (`GRIND_CANDIDATE: <path>`) on a call that exited 0, so a
  concurrent run's file or a fuzzy-named winner can't be misattributed. The
  operator reviews it and copies it by hand.
- **Upgrade note (manual, operator).** Before running the optimizer, grinder,
  tuner, gauntlet or `calibrate.py` on an existing install: (1) move any
  `*_opt_*.py` / `*_grind_*.py` out of `apl/`; (2) for every deck the old
  `grind-all.ps1` ran on, check `apl/<deck>.py` against git history in mtg-sim
  (`git log -p -- apl/<deck>.py`) and restore or review any version it
  overwrote. Those copies carry no suffix, so discovery cannot filter them.
  This PR edits nothing in the sim tree.
- **Paired scoring hardened** (Codex review). The runner compiles the current
  source of a `.py` candidate rather than using a file loader that trusts a
  cached `.pyc` on mtime + size. Codex reproduced old scores after a same-size
  rewrite. Candidates get unique `mkstemp` names (`write_temp_apl`), so
  concurrent runs can't collide. `run_apl_subprocess` rejects a nonzero exit
  before reading any verdict and only accepts a JSON object.
  `paired_runs_subprocess` rejects a result whose series are missing,
  non-numeric, non-finite (inf/NaN), out of range or don't match the seed
  count, and materializes the seeds once so a one-shot iterable works.
- **Known cost:** the grinder's candidate runs lost `run_simulation_parallel`
  (single process now), and the optimizer needs the smoke interpreter (#67:
  `MTG_SMOKE_PYTHON` or `<sim>/.venv`) to have mtg-sim's deps. If it doesn't,
  the optimizer logs `[FAIL] Paired baseline did not run out of process` and stops.
