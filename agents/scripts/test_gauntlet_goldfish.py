"""Tests for #17: parallel gauntlet reconstructs goldfish-wrapped APLs, and
failed matchups are surfaced instead of silently becoming 50.0.

Run: python agents/scripts/test_gauntlet_goldfish.py   (from repo root)

Needs the sibling mtg-sim checkout for GoldfishAdapter; skips cleanly (exit 0)
where it isn't present, e.g. CI.
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import roots  # noqa: E402

_SIM = roots.sim_root()
if not (_SIM / "apl" / "match_apl.py").exists():
    print(f"  skip test_gauntlet_goldfish (mtg-sim not found at {_SIM})")
    print("test_gauntlet_goldfish: OK (skipped)")
    sys.exit(0)

sys.path.insert(0, str(_SIM))
import matchup_gauntlet as mg  # noqa: E402
from apl.base_apl import BaseAPL  # noqa: E402
from apl.match_apl import GoldfishAdapter  # noqa: E402


class _InnerGoldfish(BaseAPL):
    """A minimal concrete goldfish APL to wrap."""
    name = "Inner Test Deck"

    def keep(self, hand, mulligans, on_play):
        return True

    def bottom(self, hand, n):
        return hand[:n]

    def main_phase(self, gs):
        pass


def test_get_apl_info_encodes_inner_not_adapter():
    ga = GoldfishAdapter(_InnerGoldfish())
    info = mg._get_apl_info(ga)
    # Must encode the INNER class, not ("...", "GoldfishAdapter") which the worker
    # would call with no args -> TypeError.
    assert info[0] == "__goldfish__", info
    assert info[1].endswith(":_InnerGoldfish"), info
    assert "GoldfishAdapter" not in info[1], info


def test_rebuild_roundtrips_goldfish():
    ga = GoldfishAdapter(_InnerGoldfish())
    rebuilt = mg._rebuild_apl(mg._get_apl_info(ga))
    assert isinstance(rebuilt, GoldfishAdapter), type(rebuilt)
    assert type(rebuilt.inner).__name__ == "_InnerGoldfish"
    assert rebuilt.name == ga.name


def test_field_wr_none_not_fifty_for_no_data():
    entries = [{"name": "A", "slug": "a"}, {"name": "B", "slug": "b"},
               {"name": "Ghost", "slug": "ghost"}]
    # A and B played each other; Ghost has no completed matchups.
    matrix = {("A", "B"): 60.0, ("B", "A"): 40.0}
    fw = mg.compute_field_wr(matrix, entries, "modern")
    assert fw["Ghost"] is None, fw          # NOT 50.0
    assert fw["A"] is not None and fw["B"] is not None, fw


def test_failed_set_and_csv_render():
    assert mg._failed_set([("A", "B")]) == {("A", "B"), ("B", "A")}
    import tempfile
    entries = [{"name": "A", "slug": "a"}, {"name": "Ghost", "slug": "ghost"}]
    matrix = {}  # every pair failed
    fw = {"A": None, "Ghost": None}
    orig = mg.TEAM_DATA_DIR
    try:
        mg.TEAM_DATA_DIR = Path(tempfile.mkdtemp())
        path = Path(mg.write_csv(entries, matrix, fw, "modern", failed_pairs=[("A", "Ghost")]))
        text = path.read_text()
        assert "FAIL" in text, text                 # failed cell, not 0.0
        assert "# failed_matchups,1" in text, text   # explicit count
        assert "N/A" in text, text                   # no-data field WR
    finally:
        mg.TEAM_DATA_DIR = orig


def _with_fake_import(fake, fn):
    orig = mg.importlib.import_module
    mg.importlib.import_module = fake
    try:
        return fn()
    finally:
        mg.importlib.import_module = orig


def _missing(name):
    raise ModuleNotFoundError(f"No module named '{name}'", name=name)


def test_missing_apl_module_falls_through_to_generic():
    apl, src = mg.load_apl_for_deck("zz_no_such_deck_54", "modern")
    assert src == "generic", src


def test_missing_match_module_falls_through_to_goldfish():
    import types
    gold = types.ModuleType("apl.zz")
    gold._InnerGoldfish = _InnerGoldfish
    fake = lambda n: gold if n == "apl.zz" else _missing(n)
    apl, src = _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", "modern"))
    assert src == "goldfish-wrapped" and isinstance(apl, GoldfishAdapter), src


def test_broken_apl_module_raises_not_generic():
    # #54: a match APL whose own import fails used to play silently as Generic.
    def fake(n):
        if n == "apl.zz_match":
            raise ModuleNotFoundError("No module named 'apl.gone'", name="apl.gone")
        _missing(n)
    try:
        _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", ""))
    except mg.APLLoadError as e:
        assert "apl.zz_match" in str(e), e
    else:
        raise AssertionError("broken APL module must raise APLLoadError")


def test_uninstantiable_apl_raises_not_generic():
    # The live case: AwareMatchAPL subclasses missing abstract bottom().
    import types
    from apl.match_apl import MatchAPL

    class _Abstract(MatchAPL):
        pass   # keep/bottom left abstract

    mod = types.ModuleType("apl.zz_match")
    _Abstract.__module__ = mod.__name__   # defined in the deck's own module
    mod._Abstract = _Abstract
    fake = lambda n: mod if n == "apl.zz_match" else _missing(n)
    try:
        _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", ""))
    except mg.APLLoadError as e:
        assert "_Abstract" in str(e), e
    else:
        raise AssertionError("uninstantiable APL must raise APLLoadError")


def test_find_apl_class_picks_own_concrete_over_imported():
    # #54 root cause: getmembers() is name-sorted, so an imported abstract base
    # (AwareMatchAPL) or an imported goldfish class (AmuletTitanAPL) beat the
    # deck's own match class, e.g. amulet_titan_match / sultai_midrange_match.
    import types
    from apl.match_apl import MatchAPL

    class AAbstractBase(MatchAPL):       # imported, abstract, sorts first
        pass

    class ZDeckMatchAPL(AAbstractBase):  # the deck's own class, sorts last
        def keep(self, hand, mulligans, on_play): return True
        def bottom(self, hand, n): return hand[:n]
        def main_phase(self, gs): pass

    mod = types.ModuleType("apl.zz_match")
    ZDeckMatchAPL.__module__ = mod.__name__
    mod.AAbstractBase, mod.AGoldfish, mod.ZDeckMatchAPL = AAbstractBase, _InnerGoldfish, ZDeckMatchAPL
    assert mg._find_apl_class(mod) is ZDeckMatchAPL
    fake = lambda n: mod if n == "apl.zz_match" else _missing(n)
    apl, src = _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", ""))
    assert src == "match-apl" and type(apl) is ZDeckMatchAPL, (src, type(apl))


def _concrete_match(name="ConcreteMatch", init=None):
    from apl.match_apl import MatchAPL
    body = {"keep": lambda s, h, m, p: True, "bottom": lambda s, h, n: h[:n],
            "main_phase": lambda s, gs: None}
    if init:
        body["__init__"] = init
    return type(name, (MatchAPL,), body)


def _mod(name, own=(), imported=()):
    import types
    m = types.ModuleType(name)
    for c in own:
        c.__module__ = name
        setattr(m, c.__name__, c)
    for c in imported:
        setattr(m, c.__name__, c)
    return m


def _expect_load_error(mod, needle):
    fake = lambda n: mod if n == mod.__name__ else _missing(n)
    try:
        _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", ""))
    except mg.APLLoadError as e:
        assert needle in str(e), e
    else:
        raise AssertionError(f"{mod.__name__} must raise APLLoadError")


def test_present_match_module_without_matchapl_raises():
    # Wrong class kind: a *_match module whose only APL is a goldfish class.
    _expect_load_error(_mod("apl.zz_match", own=[type("OnlyGold", (_InnerGoldfish,), {})]),
                       "no concrete MatchAPL")


def test_present_goldfish_module_without_any_apl_raises():
    # Imported fine, but no eligible pilot at all: present-but-unusable, not generic.
    _expect_load_error(_mod("apl.zz"), "no concrete BaseAPL")


def test_own_abstract_plus_imported_concrete_raises():
    # The deck's own class is abstract; an imported concrete pilot must NOT stand in.
    from apl.match_apl import MatchAPL
    own_abs = type("ZOwnAbstract", (MatchAPL,), {})
    _expect_load_error(_mod("apl.zz_match", own=[own_abs], imported=[_concrete_match("AImported")]),
                       "ZOwnAbstract")


def test_reexport_without_local_declaration_is_used():
    # A module that only delegates (no APL classes of its own) keeps working.
    imp = _concrete_match("Delegated")
    mod = _mod("apl.zz_match", imported=[imp])
    fake = lambda n: mod if n == "apl.zz_match" else _missing(n)
    apl, src = _with_fake_import(fake, lambda: mg.load_apl_for_deck("zz", ""))
    assert src == "match-apl" and type(apl) is imp, (src, type(apl))


def test_constructor_that_raises_is_load_error():
    def boom(self):
        raise KeyError("missing_card")
    _expect_load_error(_mod("apl.zz_match", own=[_concrete_match("Boom", init=boom)]),
                       "Boom()")


def test_prepare_entries_keeps_broken_deck():
    orig = mg.load_deck_from_file
    mg.load_deck_from_file = lambda f: (_ for _ in ()).throw(IOError("no file"))
    try:
        entries = mg.prepare_entries([{"name": "X", "file": "x.txt", "slug": "x"}])
    finally:
        mg.load_deck_from_file = orig
    assert len(entries) == 1 and entries[0]["apl"] is None, entries
    assert entries[0]["apl_source"] == mg.BROKEN


class _FakeResults:
    avg_turns = 5.0

    def win_pct_a(self):
        return 60.0


def test_broken_deck_fails_its_pairs_and_keeps_seeds():
    seen = {}

    def fake_run(apl_a, da, apl_b, db, n, mix_play_draw, seed):
        seen[(apl_a, apl_b)] = seed
        return _FakeResults()

    ok = lambda n: {"name": n, "apl": n, "mainboard": []}
    entries = [ok("A"), {"name": "C", "apl": None, "mainboard": []}, ok("B")]
    orig = mg.run_match_set
    mg.run_match_set = fake_run
    try:
        matrix, failed = mg.run_gauntlet(entries, games=1)
    finally:
        mg.run_match_set = orig
    assert sorted(failed) == [("A", "C"), ("C", "B")], failed
    assert matrix == {("A", "B"): 60.0, ("B", "A"): 40.0}, matrix
    # (A,B) is pair index 1 of the full list -> seed 43, not reseeded to 42.
    assert seen == {("A", "B"): 43}, seen


def test_broken_deck_parallel_path_does_not_crash():
    entries = [{"name": n, "apl": None, "mainboard": []} for n in "XYZ"]
    matrix, failed = mg.run_gauntlet(entries, games=1, parallel_matchups=2)
    assert matrix == {} and len(failed) == 3, (matrix, failed)


def test_parallel_mixed_broken_sends_only_runnable_pairs_with_full_index_seeds():
    import multiprocessing
    sent = []

    class FakePool:
        def __init__(self, processes): pass
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def map(self, fn, args):
            sent.extend(args)
            return [(a[0], a[3], 60.0, 5.0, None) for a in args]

    ok = lambda n: {"name": n, "apl": _InnerGoldfish(), "mainboard": []}
    # pairs: 0 A-C, 1 A-B, 2 A-D, 3 C-B, 4 C-D, 5 B-D
    entries = [ok("A"), {"name": "C", "apl": None, "mainboard": []}, ok("B"), ok("D")]
    orig = multiprocessing.Pool
    multiprocessing.Pool = FakePool
    try:
        matrix, failed = mg.run_gauntlet(entries, games=1, parallel_matchups=2)
    finally:
        multiprocessing.Pool = orig
    assert [(a[0], a[3], a[7]) for a in sent] == [("A", "B", 43), ("A", "D", 44), ("B", "D", 47)], sent
    assert sorted(failed) == [("A", "C"), ("C", "B"), ("C", "D")], failed
    assert len(matrix) == 6, matrix


def test_main_all_broken_publishes_fail_reports_and_exits_1():
    # Every deck file missing: the CLI must still write FAIL / N/A CSV + KB (no
    # stale prior report left looking current) and exit 1.
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    decks = [{"name": n, "file": str(tmp / f"{n}.txt"), "slug": n.lower(), "format": "modern"}
             for n in ("Gone1", "Gone2")]
    saved = (mg.discover_decks, mg.TEAM_DATA_DIR, mg.KNOWLEDGE_DIR, sys.argv)
    mg.discover_decks = lambda fmt, top_n=None: [dict(d) for d in decks]
    mg.TEAM_DATA_DIR, mg.KNOWLEDGE_DIR = tmp / "data", tmp / "kb"
    sys.argv = ["matchup_gauntlet.py", "--format", "modern", "--games", "1"]
    try:
        mg.main()
    except SystemExit as e:
        code = e.code
    else:
        code = 0
    finally:
        mg.discover_decks, mg.TEAM_DATA_DIR, mg.KNOWLEDGE_DIR, sys.argv = saved
    assert code == 1, code
    csv_text = (tmp / "data" / "gauntlet_matrix_modern.csv").read_text(encoding="utf-8")
    assert "FAIL" in csv_text and "N/A" in csv_text and "# failed_matchups,1" in csv_text, csv_text
    kbs = list((tmp / "kb").glob("gauntlet-modern-*.md"))
    assert len(kbs) == 1 and "FAIL" in kbs[0].read_text(encoding="utf-8"), kbs


def _run_all():
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"  ok  {fn.__name__}")
    print(f"test_gauntlet_goldfish: OK ({len(fns)} tests)")


if __name__ == "__main__":
    _run_all()
