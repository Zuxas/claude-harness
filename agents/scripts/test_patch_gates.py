"""#73: the three other paths that run model-written APL code are gated.

- gemma_apl_chunked.validate_apl: AST gate, then out of process (never imported)
- apl_optimizer / apl_grinder: a model patch may not add an import or an
  eval/exec/open that the APL did not already have, and NO APL (patch or
  baseline) is ever loaded in the harness process -- every run goes through
  apl_sandbox.run_apl_source / run_apl_subprocess
- apl_tuner: a discovered per-deck APL file runs out of process too

Run: python agents/scripts/test_patch_gates.py
"""
import atexit
import os
import shutil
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
    orig = chunked.run_apl_source
    chunked.run_apl_source = lambda *a, **k: calls.append(a) or {"status": "ran", "win_rate": 0.5}
    try:
        ok, msg = chunked.validate_apl("import os\n" + CLEAN, "deck.txt")
        assert not ok and "Unsafe" in msg and not calls, (ok, msg, calls)
        ok, msg = chunked.validate_apl(CLEAN, "deck.txt")
        assert ok and len(calls) == 1 and calls[0][1] == CLEAN, (ok, msg)
        assert not list((Path(_TMP) / "apl").glob("_temp_*"))  # nothing staged in apl/
        chunked.run_apl_source = lambda *a, **k: {"status": "timeout", "error": "x"}
        ok, msg = chunked.validate_apl(CLEAN, "deck.txt")
        assert not ok                                           # fails closed
    finally:
        chunked.run_apl_source = orig


def test_optimizer_and_grinder_gate_before_running():
    for name, run in (("apl_optimizer.py", "patched_source, deck_file, _tune_seeds"),
                      ("apl_grinder.py", "run_apl_source(SIM_ROOT, patched")):
        src = (HERE / name).read_text(encoding="utf-8")
        assert src.index("reject_new_violations(current_source") < src.index(run), name


def test_no_in_process_apl_loader_left():
    # Nothing in apl/ is trusted by filename (#73): these scripts must not load
    # any APL file into the harness process.
    for name in ("apl_optimizer.py", "apl_grinder.py", "apl_tuner.py"):
        src = (HERE / name).read_text(encoding="utf-8")
        for bad in ("exec_module", "spec_from_file_location", "load_apl_from_file",
                    "import_module("):
            assert bad not in src, (name, bad)


def _raises_rt(fn, *a):
    try:
        fn(*a)
    except RuntimeError:
        return True
    return False


def test_optimizer_paired_runs_go_out_of_process_and_fail_closed():
    import apl_optimizer as opt
    calls = []
    orig = opt.run_apl_source
    opt.run_apl_source = lambda *a, **k: calls.append((a, k)) or {
        "status": "ran", "per_seed": [{"win_rate": 0.5, "avg_kill_turn": 6.0},
                                      {"win_rate": 0.7, "avg_kill_turn": None}]}
    try:
        kills, wr, series = opt._paired_runs("SRC", "d.txt", [1001, 1002], 10)
        assert kills == [6.0, None] and series == [0.5, 0.7] and abs(wr - 0.6) < 1e-9
        (a, k), = calls
        assert a[1] == "SRC" and a[4] == "1001,1002" and k["mode"] == "paired"
        for bad in ({"status": "timeout", "error": "x"}, {"status": "bad_output"},
                    {"status": "crashed", "returncode": 1}):
            opt.run_apl_source = lambda *a, _b=bad, **k: _b
            assert _raises_rt(opt._paired_runs, "SRC", "d.txt", [1], 10), bad
    finally:
        opt.run_apl_source = orig


class _NoInProcessLoad:
    """Booby-trap every way the parent could load an APL file in process."""
    def __enter__(self):
        import importlib, importlib.util
        self._saved = (importlib.util.spec_from_file_location, importlib.import_module)
        orig_imp = importlib.import_module

        def no_sffl(name, path=None, *a, **k):
            raise AssertionError(f"in-process load of {path}")

        def no_apl_import(name, *a, **k):
            if name.startswith("apl"):
                raise AssertionError(f"in-process import of {name}")
            return orig_imp(name, *a, **k)
        importlib.util.spec_from_file_location = no_sffl
        importlib.import_module = no_apl_import
        return self

    def __exit__(self, *exc):
        import importlib, importlib.util
        importlib.util.spec_from_file_location, importlib.import_module = self._saved


def _stub_modules(**mods):
    import types
    saved = {}
    for name, attrs in mods.items():
        saved[name] = sys.modules.get(name)
        m = types.ModuleType(name)
        for k, v in attrs.items():
            setattr(m, k, v)
        sys.modules[name] = m
    return saved


def _restore_modules(saved):
    for k, v in saved.items():
        if v is None:
            sys.modules.pop(k, None)
        else:
            sys.modules[k] = v


_GOLD = {"status": "ran", "mode": "goldfish", "win_rate": 0.5, "avg_kill_turn": 6.0,
         "median_kill": 6, "fastest": 4, "kill_dist": {"6": 50.0}, "class_name": "FooMatchAPL"}


def test_grinder_baseline_and_patch_run_out_of_process():
    # The canonical apl/foo.py here is generated code (a chunked install or a
    # promoted grind result): the baseline must not be loaded in process either.
    import apl_grinder as g
    sim = Path(_TMP)
    harness = sim / "harness"
    (harness / "knowledge" / "mtg").mkdir(parents=True, exist_ok=True)
    apl_file = sim / "apl" / "foo.py"
    apl_file.write_text(HUMAN, encoding="utf-8")
    deck_file = sim / "foo.txt"
    deck_file.write_text("60 Card\n", encoding="utf-8")

    seen = []
    def fake_run(sim_root, source, deck, n, seed, mode="goldfish", **k):
        seen.append((mode, seed, "return 2" in source, source == HUMAN))
        if mode == "logs":
            return dict(_GOLD, mode="logs", avg_kill_turn=7.0, kill_dist={"7": 40.0},
                        games=[{"kill_turn": 4, "log": "fast"}, {"kill_turn": 9, "log": "slow"}])
        return dict(_GOLD, avg_kill_turn=6.0)

    saved = {k: getattr(g, k) for k in ("SIM_ROOT", "HARNESS_ROOT", "find_files",
             "ask_for_rewrite", "find_bottleneck", "run_apl_source")}
    try:
        g.SIM_ROOT, g.HARNESS_ROOT = sim, harness
        g.find_files = lambda name: (apl_file, deck_file)
        g.find_bottleneck = lambda *a, **k: "main_phase_match"
        g.ask_for_rewrite = lambda *a, **k: (
            "def main_phase_match(self, gs, opp):\n    return 2\n")
        g.run_apl_source = fake_run
        with _NoInProcessLoad():
            first = g.run_grinder("foo", target_kill=5.0, max_iters=1, n_games=10)

        assert seen == [("logs", 0, False, True), ("goldfish", 1, True, False)], seen
        assert not list((sim / "apl").glob("_temp_*")), "nothing staged in apl/"
        assert first and first.exists() and "return 2" in first.read_text(), first

        # Same day, second improving run: a NEW file, the first is untouched.
        g.ask_for_rewrite = lambda *a, **k: (
            "def main_phase_match(self, gs, opp):\n    return 3\n")
        second = g.run_grinder("foo", target_kill=5.0, max_iters=1, n_games=10)
        assert second and second != first and "return 3" in second.read_text()
        assert "return 2" in first.read_text(), "earlier artifact overwritten"
        # Same day, no improvement: reports nothing, leaves both artifacts.
        g.run_apl_source = lambda s, src, *a, mode="goldfish", **k: (
            fake_run(s, src, *a, mode=mode) if mode == "logs" else dict(_GOLD, avg_kill_turn=9.0))
        assert g.run_grinder("foo", target_kill=5.0, max_iters=1, n_games=10) is None
        assert sorted((sim / "apl").glob("foo_grind_*.py")) == sorted([first, second])
        g.run_apl_source = fake_run

        # a baseline the sandbox can't run stops the grinder (fails closed)
        seen.clear()
        g.run_apl_source = lambda *a, **k: {"status": "bad_output"}
        g.run_grinder("foo", target_kill=5.0, max_iters=1, n_games=10)

        # a baseline that never killed (engine: null avg) stops cleanly, no
        # patch attempted
        calls = []
        g.run_apl_source = lambda *a, **k: calls.append(k.get("mode")) or dict(
            _GOLD, mode="logs", win_rate=0.0, avg_kill_turn=None, median_kill=None,
            fastest=None, kill_dist={}, games=[{"kill_turn": 0, "log": "lost"}])
        g.run_grinder("foo", target_kill=5.0, max_iters=1, n_games=10)
        assert calls == ["logs"], calls
    finally:
        for k, v in saved.items():
            setattr(g, k, v)
        for f in (sim / "apl").glob("foo_grind_*.py"):
            f.unlink()


def test_optimizer_on_saved_generated_file_never_loads_it():
    # find_apl_file's fuzzy match can return a saved foo_opt_<date>.py -- model
    # output. Every run of it, baseline included, must go out of process.
    import apl_optimizer as opt
    sim = Path(_TMP)
    (sim / "harness" / "knowledge" / "mtg").mkdir(parents=True, exist_ok=True)
    apl_file = sim / "apl" / "foo_opt_2026-12-01.py"
    apl_file.write_text(HUMAN, encoding="utf-8")
    deck_file = sim / "foo.txt"
    deck_file.write_text("1 Card\n", encoding="utf-8")

    seen = []
    def fake_run(sim_root, source, deck, n, seed, mode="goldfish", **k):
        seen.append((mode, source == HUMAN))
        if mode == "paired":
            rows = [{"win_rate": 0.5, "avg_kill_turn": 6.0}] * len(str(seed).split(","))
            return {"status": "ran", "mode": "paired", "per_seed": rows}
        return dict(_GOLD)

    saved = {k: getattr(opt, k) for k in ("SIM_ROOT", "HARNESS_ROOT", "find_apl_file",
             "find_deck_file", "run_apl_source", "analyze_apl", "parse_patches")}
    mods = _stub_modules(**{"data": {}, "data.deck": {
        "load_deck_from_file": lambda p: (["card"] * 60, [])}})
    try:
        opt.SIM_ROOT, opt.HARNESS_ROOT = sim, sim / "harness"
        opt.find_apl_file = lambda d, f="modern": apl_file
        opt.find_deck_file = lambda d: deck_file
        opt.run_apl_source = fake_run
        opt.analyze_apl = lambda *a, **k: "A"
        opt.parse_patches = lambda a: [{"issue": "i", "impact": "h", "type": "replace",
                                        "after": "return None", "code": "return 3"}]
        with _NoInProcessLoad():
            opt.run_optimizer("foo", n_games=20, iterations=1)
        assert seen[:2] == [("goldfish", True), ("paired", True)], seen
        assert ("paired", False) in seen, "candidate did not run in the sandbox"

        # a display baseline that never killed stops cleanly
        seen.clear()
        opt.run_apl_source = lambda *a, **k: seen.append(k.get("mode")) or dict(
            _GOLD, win_rate=0.0, avg_kill_turn=None, median_kill=None,
            fastest=None, kill_dist={})
        opt.run_optimizer("foo", n_games=20, iterations=1)
        assert seen == ["goldfish"], seen
    finally:
        for k, v in saved.items():
            setattr(opt, k, v)
        _restore_modules(mods)


def test_tuner_runs_discovered_apl_out_of_process():
    import apl_tuner as t
    sim = Path(_TMP)
    (sim / "decks").mkdir(exist_ok=True)
    (sim / "decks" / "bar.txt").write_text("1 Card\n", encoding="utf-8")
    apl_file = sim / "apl" / "bar_grind_2026-12-01.py"   # saved grinder output
    apl_file.write_text(HUMAN, encoding="utf-8")

    seen = []
    def fake(sim_root, module, deck, n, seed, mode="goldfish", **k):
        seen.append((module, mode))
        return dict(_GOLD)

    def no_factory():
        raise AssertionError("AutoAPLFactory execs cached/generated Python in process")
    mods = _stub_modules(**{"data": {}, "data.deck": {"load_deck_from_file": lambda p: ([], [])},
                            "engine": {}, "engine.runner": {"run_simulation": None},
                            "apl": {}, "apl.auto_apl": {"AutoAPLFactory": no_factory}})
    saved = (t.SIM_ROOT, t.run_apl_subprocess)
    try:
        t.SIM_ROOT, t.run_apl_subprocess = sim, fake
        with _NoInProcessLoad():
            out = t.run_goldfish("bar", 10)
            # no per-deck file: the engine's GenericAPL, still out of process,
            # never the factory (which runs Claude-written Python in process)
            (sim / "decks" / "nofile.txt").write_text("1 Card\n", encoding="utf-8")
            out2 = t.run_goldfish("nofile", 10)
            out3 = t.run_gauntlet("nofile", "modern", 10)   # goldfish-only, same boundary
        assert seen == [(str(apl_file), "goldfish"), ("apl.generic_apl", "goldfish"),
                        ("apl.generic_apl", "goldfish")], seen
        assert out["apl"] == "FooMatchAPL" and out["avg_kill"] == 6.0, out
        assert "error" not in out2 and "error" not in out3, (out2, out3)
        t.run_apl_subprocess = lambda *a, **k: {"status": "crashed", "returncode": 1}
        assert "error" in t.run_goldfish("bar", 10)            # fails closed
        assert "error" in t.run_goldfish("nofile", 10)
        src = (HERE / "apl_tuner.py").read_text(encoding="utf-8")
        assert "AutoAPLFactory()" not in src and "import MetaSolver" not in src
    finally:
        t.SIM_ROOT, t.run_apl_subprocess = saved
        _restore_modules(mods)


def _run_all():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")


if __name__ == "__main__":
    _run_all()
