"""#73: the three other paths that run model-written APL code are gated.

- gemma_apl_chunked.validate_apl: AST gate, then out of process (never imported)
- apl_optimizer / apl_grinder: a model patch may not add an import or an
  eval/exec/open that the human-written APL did not already have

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


def test_optimizer_and_grinder_call_the_gate_before_loading():
    for name, loader in (("apl_optimizer.py", "load_apl_from_file(temp_apl_file)"),
                         ("apl_grinder.py", "load_apl_from_file(temp_file)")):
        src = (HERE / name).read_text(encoding="utf-8")
        gate = src.index("reject_new_violations(current_source")
        assert gate < src.index(loader), name


def _run_all():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print(f"PASS {name}")


if __name__ == "__main__":
    _run_all()
