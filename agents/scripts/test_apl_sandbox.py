"""Tests for apl_sandbox -- the shared containment gate (#2, #65).

Pure: no mtg-sim, no network, no secrets. Runnable in CI and via
`python agents/scripts/test_apl_sandbox.py`.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import apl_sandbox as s


def test_reject_blocks_disallowed_imports():
    for payload in [
        "import os\n", "import subprocess as sp\n", "from socket import socket\n",
        "from os.path import join\n", "import shutil\n", "import requests\n",
        "import numpy as np\n", "from ..base import Thing\n", "import ctypes\n",
    ]:
        try:
            s.reject_bad_code(payload)
        except (ValueError, SyntaxError):
            continue
        raise AssertionError(f"disallowed import not rejected: {payload!r}")


def test_reject_blocks_eval_exec_open():
    for payload in [
        "x = eval('1+1')\n", "exec('import os')\n", "open('/etc/passwd')\n",
        "__import__('os')\n", "compile('1', '<s>', 'eval')\n",
    ]:
        try:
            s.reject_bad_code(payload)
        except (ValueError, SyntaxError):
            continue
        raise AssertionError(f"banned call not rejected: {payload!r}")


def test_reject_accepts_clean_first_party_code():
    good = (
        "from apl.match_apl import MatchAPL\n"
        "from data.card import Card\n"
        "import random\n"
        "class FooMatchAPL(MatchAPL):\n"
        "    def main_phase_match(self, gs, opp):\n"
        "        return None\n"
    )
    s.reject_bad_code(good)  # must not raise


def test_reject_rejects_syntax_error():
    try:
        s.reject_bad_code("def broken(:\n    pass\n")
    except SyntaxError:
        return
    raise AssertionError("syntax error not raised")


def test_child_env_drops_secrets_keeps_path():
    os.environ["ANTHROPIC_API_KEY"] = "sk-secret"
    os.environ["GH_TOKEN"] = "ghp_secret"
    try:
        env = s.child_env()
        assert "ANTHROPIC_API_KEY" not in env, "secret leaked into child env"
        assert "GH_TOKEN" not in env, "secret leaked into child env"
        if "PATH" in os.environ:
            assert "PATH" in env, "PATH should pass through"
    finally:
        os.environ.pop("ANTHROPIC_API_KEY", None)
        os.environ.pop("GH_TOKEN", None)


def test_run_apl_subprocess_fails_closed_on_bad_module():
    # A module that can't import makes the -I child exit without a verdict.
    # run_apl_subprocess must return a non-"ran" status, never raise, so a
    # caller gating on status=="ran" can't be fooled into passing it.
    out = s.run_apl_subprocess("C:/nonexistent_sim", "definitely_not_a_module",
                               "C:/nope.txt", 1, 1, mode="goldfish", timeout=30)
    assert isinstance(out, dict)
    assert out.get("status") != "ran", f"bad module should not report ran: {out}"


def test_smoke_python_prefers_existing_override():
    os.environ["MTG_SMOKE_PYTHON"] = sys.executable  # exists
    try:
        assert s._smoke_python("C:/whatever/no/venv") == sys.executable
    finally:
        os.environ.pop("MTG_SMOKE_PYTHON", None)


def test_smoke_python_fails_closed_on_invalid_override():
    # A set-but-missing override is trusted operator config gone wrong: raise,
    # never silently fall back to a different interpreter.
    os.environ["MTG_SMOKE_PYTHON"] = "C:/definitely/not/here/python.exe"
    try:
        try:
            s._smoke_python("C:/no/venv/here")
        except FileNotFoundError:
            pass
        else:
            raise AssertionError("invalid override should raise, not fall back")
    finally:
        os.environ.pop("MTG_SMOKE_PYTHON", None)


def test_run_apl_subprocess_fails_closed_on_invalid_override():
    # The raise from _smoke_python must surface as a non-"ran" status, not an
    # exception out of run_apl_subprocess.
    os.environ["MTG_SMOKE_PYTHON"] = "C:/definitely/not/here/python.exe"
    try:
        out = s.run_apl_subprocess("C:/sim", "m", "C:/d.txt", 1, 1, timeout=10)
        assert out.get("status") != "ran", out
    finally:
        os.environ.pop("MTG_SMOKE_PYTHON", None)


def test_smoke_python_finds_sibling_venv():
    import shutil
    import tempfile
    os.environ.pop("MTG_SMOKE_PYTHON", None)
    d = tempfile.mkdtemp()
    try:
        # create both conventional venv-python locations so this passes on any OS
        for rel in ("Scripts/python.exe", "bin/python"):
            p = Path(d) / ".venv" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("")
        got = s._smoke_python(d)
        assert ".venv" in got and got != sys.executable, got
    finally:
        shutil.rmtree(d, ignore_errors=True)


# --- #73: child exit code + verdict shape, and per-call staging --------------

def _fake_proc(stdout, returncode=0):
    import json, subprocess, types
    out = stdout if isinstance(stdout, str) else json.dumps(stdout)
    orig = subprocess.run
    subprocess.run = lambda *a, **k: types.SimpleNamespace(
        stdout=out, stderr="boom", returncode=returncode)
    return lambda: setattr(subprocess, "run", orig)


def _call(stdout, mode="goldfish", seed=1, returncode=0):
    restore = _fake_proc(stdout, returncode)
    os.environ.pop("MTG_SMOKE_PYTHON", None)
    try:
        return s.run_apl_subprocess("C:/sim", "m", "C:/d.txt", 1, seed, mode=mode)
    finally:
        restore()


GOLD = {"status": "ran", "mode": "goldfish", "win_rate": 0.5, "avg_kill_turn": 5.0,
        "median_kill": 5, "fastest": 3, "kill_dist": {"5": 50.0}}


def test_nonzero_exit_is_not_ran_even_with_a_ran_line():
    out = _call(GOLD, returncode=1)
    assert out["status"] == "crashed" and out["returncode"] == 1, out


def test_well_formed_verdicts_pass_through():
    assert _call(GOLD)["status"] == "ran"
    logs = dict(GOLD, mode="logs", games=[{"kill_turn": 5, "log": "T1"}])
    assert _call(logs, mode="logs")["status"] == "ran"
    paired = {"status": "ran", "mode": "paired", "per_seed": [
        {"win_rate": 0.5, "avg_kill_turn": 5.0}, {"win_rate": 0.0, "avg_kill_turn": None}]}
    assert _call(paired, mode="paired", seed="1,2")["status"] == "ran"
    # explicit nulls = a genuine no-kill sample (engine returns None), allowed
    nokill = dict(GOLD, win_rate=0.0, avg_kill_turn=None, median_kill=None,
                  fastest=None, kill_dist={})
    assert _call(nokill)["status"] == "ran"
    # a non-"ran" verdict is passed through untouched
    assert _call({"status": "no_apl_class"})["status"] == "no_apl_class"


def test_malformed_verdicts_fail_closed():
    paired_row = {"win_rate": 0.5, "avg_kill_turn": 5.0}
    bad = [
        ({"status": "ran", "mode": "paired", "per_seed": [paired_row]}, "paired", "1,2"),  # short
        ({"status": "ran", "mode": "paired", "per_seed": [paired_row, {"win_rate": "x"}]}, "paired", "1,2"),
        ({"status": "ran", "mode": "paired", "per_seed": "nope"}, "paired", "1"),
        (dict(GOLD, mode="match"), "goldfish", 1),          # wrong mode
        (dict(GOLD, win_rate=None), "goldfish", 1),
        (dict(GOLD, win_rate=1.5), "goldfish", 1),
        ({k: v for k, v in GOLD.items() if k != "kill_dist"}, "goldfish", 1),
        (dict(GOLD, mode="logs"), "logs", 1),               # no games
        (dict(GOLD, mode="logs", games=[{"kill_turn": 5}]), "logs", 1),
        ({"status": "ran", "mode": "match"}, "match", 1),   # no win_rate
        # round 3: omitted nullable metrics, nonfinite values, nested types
        ({"status": "ran", "mode": "paired", "per_seed": [{"win_rate": 0.5}]}, "paired", "1"),
        ({k: v for k, v in GOLD.items() if k != "avg_kill_turn"}, "goldfish", 1),
        ({k: v for k, v in GOLD.items() if k != "fastest"}, "goldfish", 1),
        (dict(GOLD, kill_dist={"five": 50.0}), "goldfish", 1),
        (dict(GOLD, kill_dist={"5": "lots"}), "goldfish", 1),
        ('{"status": "ran", "mode": "goldfish", "win_rate": 0.5, "avg_kill_turn": NaN, '
         '"median_kill": 5, "fastest": 3, "kill_dist": {}}', "goldfish", 1),
        ('{"status": "ran", "mode": "paired", "per_seed": '
         '[{"win_rate": 0.5, "avg_kill_turn": Infinity}]}', "paired", "1"),
        (dict(GOLD, mode="logs", games=[{"kill_turn": "5", "log": "T1"}]), "logs", 1),
        (dict(GOLD, mode="logs", games=[{"kill_turn": None, "log": "T1"}]), "logs", 1),
        # round 4: a JSON int past float range (isfinite raises OverflowError)
        (dict(GOLD, avg_kill_turn=10 ** 400), "goldfish", 1),
        ({"status": "ran", "mode": "paired", "per_seed":
          [{"win_rate": 0.5, "avg_kill_turn": 10 ** 400}]}, "paired", "1"),
        (dict(GOLD, kill_dist={"5": 10 ** 400}), "goldfish", 1),
    ]
    for verdict, mode, seed in bad:
        out = _call(verdict, mode=mode, seed=seed)
        assert out["status"] == "bad_output", (verdict, out)
    assert _call("not json")["status"] == "no_output"
    assert _call("[1, 2]")["status"] == "no_output"


def test_run_apl_source_stages_privately_and_cleans_up():
    import threading, time
    sim = Path(s.tempfile.mkdtemp(prefix="sim_"))
    seen = {}
    orig = s.run_apl_subprocess

    def fake(sim_root, module, deck, n, seed, mode="goldfish", timeout=None):
        p = Path(module)
        time.sleep(0.05)  # overlap the two owners
        seen[seed] = (p, p.read_text(encoding="utf-8"))
        return {"status": "ran"}

    s.run_apl_subprocess = fake
    try:
        ts = [threading.Thread(target=s.run_apl_source,
                               args=(sim, f"SRC{i}", "d.txt", 1, i)) for i in (1, 2)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        (p1, src1), (p2, src2) = seen[1], seen[2]
        assert (src1, src2) == ("SRC1", "SRC2"), seen   # each saw its own source
        assert p1.parent != p2.parent, seen              # unique per call
        for p in (p1, p2):
            assert sim not in p.parents, p               # never inside the sim
            assert not p.parent.exists(), p              # removed afterwards

        def explode(*a, **k):
            raise KeyboardInterrupt  # run fails in a way nothing catches
        s.run_apl_subprocess = explode
        before = set(Path(s.tempfile.gettempdir()).glob("apl_stage_*"))
        try:
            s.run_apl_source(sim, "X", "d.txt", 1, 1)
        except KeyboardInterrupt:
            pass
        assert set(Path(s.tempfile.gettempdir()).glob("apl_stage_*")) <= before

        orig_mk = s.tempfile.mkdtemp
        s.tempfile.mkdtemp = lambda **k: (_ for _ in ()).throw(OSError("disk full"))
        try:
            assert s.run_apl_source(sim, "X", "d.txt", 1, 1)["status"] == "stage_error"
        finally:
            s.tempfile.mkdtemp = orig_mk
    finally:
        s.run_apl_subprocess = orig
        import shutil
        shutil.rmtree(sim, ignore_errors=True)


def test_path_loader_registers_module_like_a_normal_import():
    # A gate-approved dataclass with a string annotation needs its module in
    # sys.modules while executing; the real path loader must provide that.
    import importlib.util
    spec = importlib.util.spec_from_file_location("_smoke_runner_t", s.SMOKE_RUNNER)
    runner = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runner)
    src = ("from __future__ import annotations\n"
           "from dataclasses import dataclass\n"
           "from typing import ClassVar\n"
           # dataclasses resolves the string 'ClassVar' via sys.modules[__module__]
           "@dataclass\nclass Plan:\n    LIMIT: ClassVar[int] = 3\n    turn: int = 1\n"
           "class FooAPL:\n    plan: Plan = None\n")
    d = Path(s.tempfile.mkdtemp(prefix="loader_t_"))
    try:
        p = d / "candidate.py"
        p.write_text(src, encoding="utf-8")
        mod = runner._load(str(p))
        assert mod.Plan().turn == 1
        assert runner._find_apl_class(mod)[1] == "FooAPL"
    finally:
        sys.modules.pop("apl_candidate", None)
        import shutil
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"  {name}: OK")
    print("test_apl_sandbox: OK")
