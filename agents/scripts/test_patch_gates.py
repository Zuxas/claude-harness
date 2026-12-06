"""#73: the three other paths that run model-written APL code are gated.

- gemma_apl_chunked.validate_apl: AST gate, then out of process (never imported)
- apl_optimizer / apl_grinder: a model patch may not add an import or an
  eval/exec/open that the human-written APL did not already have

Run: python agents/scripts/test_patch_gates.py
"""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="patch_gate_")
(Path(_TMP) / "apl").mkdir(parents=True, exist_ok=True)
os.environ["MTG_SIM_ROOT"] = _TMP
os.environ.setdefault("HARNESS_ROOT", str(Path(__file__).resolve().parents[2]))
atexit.register(lambda: shutil.rmtree(_TMP, ignore_errors=True))

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import apl_sandbox as sbx
import gemma_apl_chunked as chunked

HUMAN = (
    "from __future__ import annotations\n"
    "import re\n"
    "from apl.match_apl import MatchAPL\n"
    "class FooMatchAPL(MatchAPL):\n"
    "    def main_phase_match(self, gs, opp):\n"
    "        return None\n"
)
CLEAN = HUMAN.split("import re\n")[1]


def _raises(fn, *a):
    try:
        fn(*a)
    except ValueError:
        return True
    return False


def test_patch_may_keep_what_the_original_had():
    sbx.reject_new_violations(HUMAN, HUMAN.replace("return None", "return 1"))


def test_patch_may_not_add_an_import_or_a_banned_call():
    assert _raises(sbx.reject_new_violations, HUMAN, "import os\n" + HUMAN)
    assert _raises(sbx.reject_new_violations, HUMAN, HUMAN.replace("return None", "return open('x')"))
    assert _raises(sbx.reject_new_violations, HUMAN, HUMAN.replace("return None", "return __import__('os')"))
    # a second copy of something already present is still new
    assert _raises(sbx.reject_new_violations, HUMAN, HUMAN + "import re\n")


def test_chunked_gates_then_runs_out_of_process():
    calls = []
    orig = chunked.run_apl_subprocess
    chunked.run_apl_subprocess = lambda *a, **k: calls.append(a) or {"status": "ran", "win_rate": 0.5}
    try:
        ok, msg = chunked.validate_apl("import os\n" + CLEAN, "deck.txt")
        assert not ok and "Unsafe" in msg and not calls, (ok, msg, calls)
        ok, msg = chunked.validate_apl(CLEAN, "deck.txt")
        assert ok and len(calls) == 1, (ok, msg)
        assert "apl._temp_chunked" not in sys.modules          # never imported here
        assert not (Path(_TMP) / "apl" / "_temp_chunked.py").exists()
        chunked.run_apl_subprocess = lambda *a, **k: {"status": "timeout", "error": "x"}
        ok, msg = chunked.validate_apl(CLEAN, "deck.txt")
        assert not ok                                           # fails closed
    finally:
        chunked.run_apl_subprocess = orig


def test_optimizer_and_grinder_gate_then_run_out_of_process():
    # #73: gate before the patched APL runs. #39: it runs only via the
    # out-of-process runner -- the only in-process load left is the original.
    for name in ("apl_optimizer.py", "apl_grinder.py"):
        src = (HERE / name).read_text(encoding="utf-8")
        gate = src.index("reject_new_violations(current_source")
        assert gate < src.index("paired_runs_subprocess(", gate), name
        loads = [l.strip() for l in src.splitlines()
                 if "load_apl_from_file(" in l and not l.lstrip().startswith("def ")]
        assert loads and all("(apl_file)" in l for l in loads), (name, loads)
        assert "run_sim_fast(patched" not in src and "_paired_runs(" not in src, name


# A stand-in mtg-sim tree, enough for the real runner to execute end to end:
# run_simulation's result depends only on the APL's `speed` and the seed, so
# baseline vs candidate on the same seeds is a real paired comparison.
_FAKE_ENGINE = (
    "class _R:\n"
    "    def __init__(self, k, w): self.k, self.w = k, w\n"
    "    def avg_kill_turn(self): return self.k\n"
    "    def win_rate(self): return self.w\n"
    "def run_simulation(apl, deck, n, on_play=True, seed=0, **kw):\n"
    "    assert on_play is True and len(deck) == 60\n"
    "    return _R(apl.speed + seed / 1000, 0.5)\n"
)
_FAKE_DECK = "def load_deck_from_file(p):\n    return ['c'] * 60, []\n"


def _fake_sim(root):
    for pkg, files in (("engine", {"runner.py": _FAKE_ENGINE}),
                       ("data", {"deck.py": _FAKE_DECK}),
                       ("apl", {"base.py": "class BaseAPL:\n    speed = 6.0\n"})):
        (root / pkg).mkdir(parents=True, exist_ok=True)
        (root / pkg / "__init__.py").write_text("")
        for fn, body in files.items():
            (root / pkg / fn).write_text(body)


def test_paired_runs_subprocess_runs_a_patched_file_out_of_process():
    sim = Path(tempfile.mkdtemp(prefix="paired_sim_"))
    try:
        _fake_sim(sim)
        cand = sim.parent / (sim.name + "_cand.py")   # outside the sim tree, like agents/temp
        cand.write_text("from apl.base import BaseAPL\n"
                        "class FastAPL(BaseAPL):\n    speed = 5.0\n")
        os.environ.pop("MTG_SMOKE_PYTHON", None)
        kills, wr, series = sbx.paired_runs_subprocess(sim, cand, "deck.txt", [1, 2, 3], 10)
        assert kills == [5.001, 5.002, 5.003], kills
        assert series == [0.5, 0.5, 0.5] and wr == 0.5
        assert "temp_apl" not in sys.modules                   # never imported here

        # Fails closed: a candidate that crashes on import is never scored.
        cand.write_text("raise RuntimeError('boom')\n")
        assert _raises_runtime(sbx.paired_runs_subprocess, sim, cand, "deck.txt", [1], 10)
        # ...and one with no APL class.
        cand.write_text("x = 1\n")
        assert _raises_runtime(sbx.paired_runs_subprocess, sim, cand, "deck.txt", [1], 10)
        cand.unlink()
    finally:
        shutil.rmtree(sim, ignore_errors=True)


def _raises_runtime(fn, *a):
    try:
        fn(*a)
    except RuntimeError:
        return True
    return False


def test_paired_runner_scores_current_source_not_cached_bytecode():
    # Codex #39 review: a same-size rewrite with the same mtime at the same
    # path returned the OLD scores, because the file loader trusted a .pyc.
    sim = Path(tempfile.mkdtemp(prefix="paired_sim_"))
    try:
        _fake_sim(sim)
        cand = sim / "outside_cand.py"
        os.environ.pop("MTG_SMOKE_PYTHON", None)
        cand.write_text("from apl.base import BaseAPL\nclass FastAPL(BaseAPL):\n    speed = 6.0\n")
        st = cand.stat()
        assert sbx.paired_runs_subprocess(sim, cand, "d", [1, 2, 3], 10)[0] == [6.001, 6.002, 6.003]
        cand.write_text("from apl.base import BaseAPL\nclass FastAPL(BaseAPL):\n    speed = 5.0\n")
        os.utime(cand, ns=(st.st_atime_ns, st.st_mtime_ns))
        assert cand.stat().st_size == st.st_size
        assert sbx.paired_runs_subprocess(sim, cand, "d", [1, 2, 3], 10)[0] == [5.001, 5.002, 5.003]
        # Identical source on identical seeds still pairs exactly (CRN).
        twin = sbx.write_temp_apl(cand.read_text(), sim / "tmp", "twin_")
        other = sbx.write_temp_apl(cand.read_text(), sim / "tmp", "twin_")
        assert twin != other   # unique paths: concurrent runs can't collide
        assert (sbx.paired_runs_subprocess(sim, twin, "d", [7, 8], 10)
                == sbx.paired_runs_subprocess(sim, cand, "d", [7, 8], 10))
    finally:
        shutil.rmtree(sim, ignore_errors=True)


def test_parent_and_child_pick_the_same_apl_class():
    # Codex #39 review 3: the parent loaders took the first alphabetical *APL
    # (an imported AImportedAPL); the child prefers the class defined in the
    # file (ZLocalAPL). Baseline vs candidate then compared different classes.
    import apl_optimizer as opt
    import apl_grinder as grind
    sim = Path(tempfile.mkdtemp(prefix="paired_sim_"))
    saved_apl = {k: v for k, v in sys.modules.items() if k == "apl" or k.startswith("apl.")}
    try:
        _fake_sim(sim)
        (sim / "apl" / "imported.py").write_text(
            "from apl.base import BaseAPL\nclass AImportedAPL(BaseAPL):\n    speed = 7.0\n")
        cand = sim / "outside_cand.py"
        cand.write_text("from apl.imported import AImportedAPL\nfrom apl.base import BaseAPL\n"
                        "class ZLocalAPL(BaseAPL):\n    speed = 5.0\n")
        os.environ.pop("MTG_SMOKE_PYTHON", None)
        assert sbx.paired_runs_subprocess(sim, cand, "d", [1], 10)[0] == [5.001]
        for k in saved_apl:
            del sys.modules[k]
        sys.path.insert(0, str(sim))
        for mod in (opt, grind):
            apl = mod.load_apl_from_file(cand)
            assert type(apl).__name__ == "ZLocalAPL" and apl.speed == 5.0, (mod.__name__, apl)
    finally:
        if str(sim) in sys.path:
            sys.path.remove(str(sim))
        for k in [k for k in sys.modules if k == "apl" or k.startswith("apl.")]:
            del sys.modules[k]
        sys.modules.update(saved_apl)
        shutil.rmtree(sim, ignore_errors=True)


def test_child_result_contract_is_enforced():
    # A score is only read from a child that exited 0 with a well-formed result.
    sim = Path(tempfile.mkdtemp(prefix="paired_sim_"))
    forged = '{"status": "ran", "kills": [1.0], "wr_series": [0.5]}'
    try:
        _fake_sim(sim)
        cand = sim / "outside_cand.py"
        os.environ.pop("MTG_SMOKE_PYTHON", None)
        # Prints a passing verdict, then exits nonzero -> not a score.
        cand.write_text(f"import sys\nprint({forged!r}, flush=True)\nsys.exit(3)\n")
        r = sbx.run_apl_subprocess(sim, str(cand), "d", 10, [1], mode="paired")
        assert r["status"] == "nonzero_exit", r
        assert _raises_runtime(sbx.paired_runs_subprocess, sim, cand, "d", [1], 10)
        # Exits 0 with a "ran" verdict whose series doesn't match the seeds.
        cand.write_text(f"import os\nprint({forged!r}, flush=True)\nos._exit(0)\n")
        assert _raises_runtime(sbx.paired_runs_subprocess, sim, cand, "d", [1, 2], 10)
        for bad in ('{"status": "ran"}',
                    '{"status": "ran", "kills": ["x"], "wr_series": [0.5]}',
                    '{"status": "ran", "kills": [5.0], "wr_series": [1.5]}',
                    '{"status": "ran", "kills": [Infinity], "wr_series": [0.5]}',
                    '{"status": "ran", "kills": [-Infinity], "wr_series": [0.5]}',
                    '{"status": "ran", "kills": [NaN], "wr_series": [0.5]}',
                    '{"status": "ran", "kills": [5.0], "wr_series": [NaN]}',
                    # ints beyond float range: math.isfinite would raise OverflowError
                    '{"status": "ran", "kills": [' + "9" * 401 + '], "wr_series": [0.5]}',
                    '{"status": "ran", "kills": [5.0], "wr_series": [' + "9" * 401 + ']}'):
            cand.write_text(f"import os\nprint({bad!r}, flush=True)\nos._exit(0)\n")
            assert _raises_runtime(sbx.paired_runs_subprocess, sim, cand, "d", [1], 10), bad
        # A well-formed result is accepted even when the seeds are a one-shot iterable.
        cand.write_text(f"import os\nprint({forged!r}, flush=True)\nos._exit(0)\n")
        assert sbx.paired_runs_subprocess(sim, cand, "d", iter([1]), 10) == ([1.0], 0.5, [0.5])
        # A non-object JSON line is never taken as the verdict.
        cand.write_text("import os\nprint('[1, 2]', flush=True)\nos._exit(0)\n")
        assert sbx.run_apl_subprocess(sim, str(cand), "d", 10, [1], mode="paired")["status"] == "no_output"
    finally:
        shutil.rmtree(sim, ignore_errors=True)


def test_discovery_skips_legacy_generated_winners():
    # Pre-#39 runs saved *_opt_<date>.py / *_grind_<date>.py into apl/. They are
    # unreviewed model code; no discovery path may select (and import) them.
    import apl_optimizer as opt
    import apl_grinder as grind
    import apl_tuner as tuner
    sim = Path(tempfile.mkdtemp(prefix="legacy_sim_"))
    saved = (opt.SIM_ROOT, grind.SIM_ROOT, tuner.SIM_ROOT)
    try:
        (sim / "apl").mkdir()
        (sim / "decks").mkdir()
        boom = "raise SystemExit('legacy winner was imported')\n"  # not caught by except Exception
        for f in ("boros_energy_opt_2026-11-01.py", "boros_energy_grind_2026-11-02.py",
                  "boros_energy_modern_match_opt_2026-11-03.py"):
            (sim / "apl" / f).write_text(boom)
        opt.SIM_ROOT = grind.SIM_ROOT = tuner.SIM_ROOT = sim
        assert opt.find_apl_file("Boros Energy") is None
        assert grind.find_files("Boros Energy")[0] is None
        assert tuner._load_apl("Boros Energy") is None
        assert tuner._load_apl("boros_energy_opt_2026-11-01") is None   # direct name too
        (sim / "apl" / "boros_energy.py").write_text("x = 1\n")
        assert opt.find_apl_file("Boros Energy") == sim / "apl" / "boros_energy.py"
        assert grind.find_files("Boros Energy")[0] == sim / "apl" / "boros_energy.py"
        assert sbx.is_generated_winner("x_opt_2026-01-01.py")
        assert not sbx.is_generated_winner("boros_energy_match.py")
    finally:
        opt.SIM_ROOT, grind.SIM_ROOT, tuner.SIM_ROOT = saved
        shutil.rmtree(sim, ignore_errors=True)


def test_grind_all_never_promotes_into_apl():
    # #39 review: grind-all.ps1 used to Copy-Item the grinder's winner over
    # apl\<deck>.py, promoting unreviewed model code to the in-process tree, and
    # could pick up an older same-day winner after a failed grind.
    src = (HERE.parents[1] / "scripts" / "grind-all.ps1").read_text(encoding="utf-8")
    code = "\n".join(l for l in src.splitlines() if not l.lstrip().startswith("#"))
    assert "Copy-Item" not in code and "Move-Item" not in code
    assert "$SimRoot\\apl\\" not in code
    assert "Get-ChildItem" not in code  # ownership comes from the grinder's own output


_STUB_GRINDER = r'''
import os, sys
from pathlib import Path
cands = Path(os.environ["ZUXAS_PROJECT_ROOT"]) / "mtg-sim" / "apl_candidates"
mode = os.environ["STUB_MODE"]
if mode == "ok":   # stem deliberately not the deck name (fuzzy-selected APL)
    p = cands / ("fuzzy_" + sys.argv[1].replace(" ", "") + "_grind_2026-12-06_x.py")
    p.write_text("x = 1\n")
    print("GRIND_CANDIDATE: " + str(p), flush=True)
elif mode == "fail":   # a concurrent run writes a deck-named winner mid-call; this one crashes
    other = cands / "boros_energy_grind_2026-12-06.py"
    other.write_text("y = 3\n")
    print("GRIND_CANDIDATE: " + str(other), flush=True)
    sys.exit(1)
'''


def test_grind_all_reports_only_this_runs_winner():
    # Behavioural: run the real grind-all.ps1 against a stub grinder.
    sh = shutil.which("pwsh") or shutil.which("powershell")
    if not sh:
        print("SKIP test_grind_all_reports_only_this_runs_winner: no PowerShell")
        return
    tmp = Path(tempfile.mkdtemp(prefix="grind_all_"))
    try:
        (tmp / "h" / "agents" / "scripts").mkdir(parents=True)
        (tmp / "h" / "agents" / "scripts" / "apl_grinder.py").write_text(_STUB_GRINDER)
        sim = tmp / "p" / "mtg-sim"
        (sim / "apl").mkdir(parents=True)
        (sim / "apl_candidates").mkdir()
        canon = sim / "apl" / "boros_energy.py"
        canon.write_text("canonical = True\n")
        # A fresh, deck-named candidate from some other (concurrent) run.
        (sim / "apl_candidates" / "boros_energy_grind_2026-12-06.py").write_text("y = 2\n")
        env = dict(os.environ, HARNESS_ROOT=str(tmp / "h"), ZUXAS_PROJECT_ROOT=str(tmp / "p"),
                   PATH=os.path.dirname(sys.executable) + os.pathsep + os.environ.get("PATH", ""))

        def run(mode):
            r = subprocess.run([sh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                                str(HERE.parents[1] / "scripts" / "grind-all.ps1"), "-MaxIter", "1"],
                               env=dict(env, STUB_MODE=mode), capture_output=True, text=True,
                               timeout=300)
            assert r.returncode == 0, r.stdout + r.stderr
            return r.stdout

        out = run("ok")
        assert "Candidates for review: 9" in out, out
        assert out.count("CANDIDATE (review before copying into apl\\): ") == 9, out
        assert "boros_energy_grind_2026-12-06.py" not in out, out
        for mode in ("fail", "none"):
            out = run(mode)
            assert "Candidates for review: 0" in out, (mode, out)
            assert "CANDIDATE (review" not in out, (mode, out)
        assert canon.read_text() == "canonical = True\n"
        assert sorted(f.name for f in (sim / "apl").iterdir()) == ["boros_energy.py"]
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def _run_all():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")


if __name__ == "__main__":
    _run_all()
