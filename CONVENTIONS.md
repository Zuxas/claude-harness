# Conventions

These are the rules every script in this repo follows, and that forks should follow if they want to stay compatible with updates. They exist because each one solved a specific problem during the build — they are not aesthetic preferences.

## 1. ASCII-only terminal output

Terminal-facing text must contain only ASCII characters. This is narrower than "no Unicode anywhere" — three categories of text exist in these scripts, and only one is affected:

| Category | Example | Audience | Unicode allowed? |
|---|---|---|---|
| Terminal output | `Write-Host "foo - bar"`, `printf "[OK] %s"` | `cmd.exe`, `powershell.exe`, `bash` | **No** |
| File-template content | Strings inside `@'...'@` heredocs written to `.md` files | VS Code, Obsidian, other editors | Yes (UTF-8) |
| Code comments / banners | `# ── section ──`, `.SYNOPSIS` blocks | Developers reading source | Yes |

The rule exists because Windows terminals with legacy code pages (CP1252, OEM 437/850) render non-ASCII output as mojibake (`�?`). Modern terminals handle UTF-8 fine, but the scaffold runs on whatever the user has.

**Replacements to use in terminal output:**
- `—` (em-dash) → `-` or ` - `
- `→` (arrow) → `->`
- `…` (ellipsis) → `...`
- `•` (bullet) → `*`
- Status markers are already ASCII: `[OK]`, `[WARN]`, `[ERROR]`, `[x]`

To check a script before committing:
```bash
grep -nP '[^\x00-\x7F]' scripts/your-script.sh
```
Every hit should be in a heredoc (file-template) or a `#` comment — never inside a `Write-Host`, `Info`, `Err`, `Warn`, `printf`, or `echo` call.

## 2. Idempotent scripts

Every script that creates files or state must be safe to re-run without clobbering existing content or throwing. Concretely:

- `init.ps1` / `init.sh` use a `Write-IfMissing` helper that reports `[+] path` on create and `( )  path (exists, skipping)` on re-run. New templates never overwrite edits made after the initial scaffold.
- `kb-status` reads state but never mutates, so re-running it is trivially idempotent.
- `compile-knowledge` writes to a target path; re-running against the same source overwrites the previous block (this is by design — it's a compilation step, not accumulation).
- `process-inbox` moves compiled files to `inbox/processed/` so re-runs only process new drops.

The pattern for forks: a script should either be pure read, or should detect "already done" state and become a no-op. If a user re-runs your script by accident, nothing should break and nothing already-correct should change.

## 3. Line endings

`.gitattributes` enforces this at the repo level so forks inherit the rule automatically:

- `.ps1`, `.psm1`, `.psd1` → **CRLF** (PowerShell-native; some older PS hosts choke on bare LF)
- `.sh`, `.bash` → **LF** (bash silently tolerates CR but it breaks shebangs and heredoc terminators in edge cases)
- `.md` → **LF** (cross-platform readability)
- Git hooks (`pre-push`, etc.) → **LF** (always run under `bash`, even on Windows)

If you edit a file and git shows a line-ending diff you didn't make, that's `.gitattributes` normalizing — safe to commit.

## 4. Dual-platform parity

Every operational script exists in both `.ps1` and `.sh` form with identical behavior:

- Same arguments, same defaults, same exit codes
- Same environment variables (`HARNESS_MODEL`, `OLLAMA_URL`, etc.)
- Same console output shape (only the language differs, not the meaning)
- Same error paths

If you add a new script, ship both versions. If you change one, update the other in the same commit. Forks that drop one platform fork away from upstream.

## 5. Exit codes

- `0` — everything healthy / operation succeeded
- `1` — any warning or error (including "nothing to do" when the caller expected work)
- Non-zero codes propagate: if a script calls another, a non-zero return bubbles up unless explicitly caught.

This keeps scripts composable in CI and `&&`-chains without per-script glue.

## 6. Configuration via environment variables

Defaults live in env vars, not hardcoded constants, so users can override without editing scripts:

| Variable | Consumer | Default |
|---|---|---|
| `HARNESS_MODEL` | `compile-knowledge` | `gemma2:9b` |
| `OLLAMA_URL` | `compile-knowledge` | `http://localhost:11434` |

Setting once (`[Environment]::SetEnvironmentVariable('HARNESS_MODEL', 'gemma3', 'User')`) persists across sessions. Per-call flags (`--model`, `--url`) override env vars for one-off changes.

## 7. Knowledge block frontmatter

Every `.md` file in `harness/knowledge/` (except `_index.md` and `_template.md`) must have YAML frontmatter with these five fields:

```yaml
---
title: "Human-readable title"
domain: "mtg | career | tech | personal | ops | ..."
last_updated: "YYYY-MM-DD"
confidence: "high | medium | low"
sources: ["source1", "source2"]
---
```

`kb-status` validates these and flags missing or malformed entries. The `last_updated` field must match `YYYY-MM-DD` exactly — not an ISO timestamp, not a relative date like "yesterday."

## 8. After every push: inbox check

Run `gh api notifications --jq '.[] | "\(.updated_at[:16]) [\(.reason)] \(.repository.full_name) — \(.subject.title)"'` after every push. Five-second command. Surfaces silent failure classes: CI red, Pages/deploy broken, review comments on PRs, security alerts, mentions.

The thing you don't look at is the thing that bites you later. A repo's public-facing health signal (green check vs red X next to commits) is something you won't notice on your own repo because you don't visit your own repo pages the way strangers do. Recruiters and reviewers pattern-match on those icons within seconds of landing on a repo. A red CI on your latest commit tells them "this code doesn't work" regardless of why it's red.

For cross-repo CI checkouts: use unauthenticated `git clone` for public repos. Never rely on the workflow's `GITHUB_TOKEN` — it's scoped to the workflow's own repo and cross-repo access fails with a misleading "Not Found" error that masks the permission denial.

For smoke tests with heavy bootstrap requirements (DB population, large downloads, model training): CI runs the cheap honest check (`py_compile`, import tests); the human smoke test before push stays load-bearing. CI that claims to run a smoke test while actually failing at the setup stage is worse than CI that honestly reports what it verifies.

---

## Why these specifically

These conventions were chosen because each one has been load-bearing at least once during the build:

- **ASCII terminal output** — missed the `—` characters, shipped scripts that mojibaked on `powershell.exe`, had to patch post-push.
- **Idempotency** — re-ran `init.ps1` during testing expecting "already set up" behavior; if it clobbered, it would have wiped session state.
- **Line endings** — `.sh` hooks with CRLF endings silently fail to execute on some `git` versions; spent time chasing phantom "permission denied" issues.
- **Dual-platform parity** — half-ported scripts confused users who didn't notice the version drift.
- **Exit codes** — needed `kb-status` usable in a CI gate; non-zero-on-warning unlocked that.
- **Env-var config** — hardcoded model names meant every user of a different model had to edit scripts, which breaks clean upstream pulls.
- **Frontmatter discipline** — without it, `kb-status` can't validate, `_index.md` auto-update regexes break, and cross-references rot silently.
