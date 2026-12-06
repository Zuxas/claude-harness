"""#74: no executable code hardcodes the owner's workspace path.

#97 fixed the last two (lint-mtg-sim.py, the pre-commit template) without a
test; this pins that fix and catches the next one. Comments and docstrings may
still mention the owner's path as an example -- only live code is checked.
"""
import ast
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BAD = re.compile(r"vscode ai project", re.IGNORECASE)
CODE_DIRS = [ROOT / "scripts", ROOT / "agents"]
# The two resolvers keep the owner's legacy paths on purpose, to report drift
# from them in -ShowRoots / `python roots.py`.
EXEMPT = {ROOT / "agents" / "scripts" / "roots.py", ROOT / "scripts" / "_roots.ps1"}


def _code_files(*suffixes):
    for d in CODE_DIRS:
        for p in d.rglob("*"):
            if (p.suffix in suffixes and p not in EXEMPT and not p.name.startswith("test_")
                    and "tests" not in p.relative_to(ROOT).parts):
                yield p


def _py_live_strings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = {id(n.value) for n in ast.walk(tree)
                  if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)}
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings:
            yield n.lineno, n.value


def test_python_has_no_hardcoded_workspace_path():
    hits = [f"{p.relative_to(ROOT)}:{ln}: {s!r}"
            for p in _code_files(".py") for ln, s in _py_live_strings(p) if BAD.search(s)]
    assert not hits, "hardcoded machine path in live code:\n" + "\n".join(hits)


def test_shell_has_no_hardcoded_workspace_path():
    hits = []
    for p in _code_files(".ps1", ".sh"):
        in_block = False  # PowerShell <# ... #> block comments
        for ln, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            s = line.strip()
            if s.startswith("<#"):
                in_block = True
            if in_block:
                in_block = "#>" not in s
                continue
            if not s.startswith("#") and BAD.search(line):
                hits.append(f"{p.relative_to(ROOT)}:{ln}: {s}")
    assert not hits, "hardcoded machine path in live code:\n" + "\n".join(hits)


def _load_lint(monkeypatch, **env):
    monkeypatch.delenv("ZUXAS_PROJECT_ROOT", raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    spec = importlib.util.spec_from_file_location("lint_mtg_sim", ROOT / "scripts" / "lint-mtg-sim.py")
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, mod)  # @dataclass needs it registered
    spec.loader.exec_module(mod)
    return mod


def test_lint_mtg_sim_root_follows_checkout(monkeypatch):
    assert _load_lint(monkeypatch).MTG_SIM_ROOT == ROOT.parent / "mtg-sim"


def test_lint_mtg_sim_root_honours_env(monkeypatch, tmp_path):
    assert _load_lint(monkeypatch, ZUXAS_PROJECT_ROOT=str(tmp_path)).MTG_SIM_ROOT == tmp_path / "mtg-sim"
