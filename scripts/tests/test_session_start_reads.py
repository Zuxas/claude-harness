"""Keeps the session-start read set small (#77).

The old protocol made each session read ~95k tokens: all of MEMORY.md and
IMPERFECTIONS.md, plus a snapshot, drift PR and daily chain that stopped being
produced. If a later edit re-adds one of those reads, a test fails here.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CLAUDE = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
_start = CLAUDE.index("## SESSION START PROTOCOL")
PROTOCOL = CLAUDE[_start:CLAUDE.index("\n---", _start)]
BODY = CLAUDE[:CLAUDE.index("## CHANGELOG")]  # changelog may name removed things
# Whole list item: the numbered line plus every continuation line up to the
# next item, whitespace-collapsed so a phrase split across lines still matches.
STEPS = [" ".join(s.split()) for s in re.findall(r"^\d+\. .*(?:\n(?!\d+\. ).*)*", PROTOCOL, re.M)]
LOADER = ROOT / "scripts" / "load-context.ps1"
HISTORY = ("MEMORY.md", "IMPERFECTIONS.md")


def _steps_naming(name):
    found = [s for s in STEPS if name in s]
    assert found, f"no protocol step names {name}"
    return found


def test_history_logs_are_search_only():
    # "first 100 lines" of MEMORY.md was the old partial read; its top block
    # is from 2026-10-01, so even that returned stale state.
    for name in HISTORY:
        for step in _steps_naming(name):
            assert step.startswith(re.match(r"\d+\. ", step).group() + "**Searches"), step
            rest = step.replace("does not preload either", "")
            assert not re.search(r"\b(read|reads|load|loads|preload|in full|first \d+ lines)\b", rest, re.I), step


def test_snapshot_and_drift_pr_are_freshness_gated():
    for name in ("latest-snapshot.md", "drift-pr--"):
        for step in _steps_naming(name):
            assert "only if" in step and "within 48 hours" in step, step


def test_daily_rhythm_is_gone():
    assert "DAILY RHYTHM" not in BODY, "deleted in #77; only the changelog may mention it"


def test_loader_static_guard():
    # CI has no PowerShell, so also scan the source: the history files may only
    # be named in a console reminder, never in a path, variable or read.
    code = [l.split("#", 1)[0] for l in LOADER.read_text(encoding="utf-8").splitlines()]
    for line in code:
        if any(n in line for n in HISTORY):
            assert line.strip().startswith("Write-Host"), line


@pytest.mark.skipif(not (shutil.which("pwsh") or shutil.which("powershell")), reason="no PowerShell")
def test_loader_does_not_print_history(tmp_path):
    (tmp_path / "knowledge" / "tech").mkdir(parents=True)
    (tmp_path / "knowledge" / "_index.md").write_text("INDEX_SENTINEL")
    (tmp_path / "knowledge" / "tech" / "block.md").write_text("BLOCK_SENTINEL")
    for name in HISTORY:
        (tmp_path / name).write_text(f"HISTORY_SENTINEL_{name}")
    exe = shutil.which("pwsh") or shutil.which("powershell")
    for domain in ("tech", "all"):
        out = subprocess.run(
            [exe, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(LOADER), "-Domain", domain],
            capture_output=True, text=True, timeout=60,
            env={**os.environ, "HARNESS_ROOT": str(tmp_path)},
        ).stdout
        assert "INDEX_SENTINEL" in out and "BLOCK_SENTINEL" in out, out
        assert "HISTORY_SENTINEL" not in out, out
