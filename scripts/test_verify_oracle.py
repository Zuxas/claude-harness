import sys
"""Regression: the oracle gate must fail CLOSED when the model is unreachable
OR gives a cut-off / verdict-less answer -- never a silent PASS.

Before 2026-11-21, verify_card() returned True (PASS) on any ask_gemma
exception, so an Ollama outage silently passed every changed APL. These tests
pin the three-state contract (PASS/FAIL/UNAVAILABLE) and the batch precedence.

#74 section 3B: ask_gemma now returns (text, done_reason), and classify_verdict
decides the bucket. A cut-off answer (done_reason == "length") with no verdict
is UNAVAILABLE ("could not verify"), not a false FAIL.

Run: python -m pytest scripts/test_verify_oracle.py
"""
import urllib.error

import pytest

import verify_oracle as v


@pytest.fixture
def stub_card(monkeypatch):
    """Let verify_card reach the ask_gemma call with no DB or APL file present."""
    monkeypatch.setattr(v, "get_oracle_text", lambda name: "Deal 2 damage.")
    monkeypatch.setattr(v, "grep_apl_context", lambda path, name: "  12: cast()")
    monkeypatch.setattr(v, "grep_handler_context", lambda name: "")


def _gemma(monkeypatch, fn):
    monkeypatch.setattr(v, "ask_gemma", fn)


# ---- verify_card three-state contract (ask_gemma now returns a tuple) ------

def test_pass(stub_card, monkeypatch):
    _gemma(monkeypatch, lambda prompt: ("RESULT: PASS", "stop"))
    assert v.verify_card("X", "f.py", verbose=False) == v.PASS


def test_discrepancy_is_fail(stub_card, monkeypatch):
    _gemma(monkeypatch, lambda prompt: ("RESULT: FAIL\n- oracle vs apl", "stop"))
    assert v.verify_card("X", "f.py", verbose=False) == v.FAIL


def test_model_down_is_unavailable_not_pass(stub_card, monkeypatch):
    def boom(prompt):
        raise urllib.error.URLError(ConnectionRefusedError(111, "refused"))
    _gemma(monkeypatch, boom)
    assert v.verify_card("X", "f.py", verbose=False) == v.UNAVAILABLE


def test_empty_response_is_unavailable(stub_card, monkeypatch):
    _gemma(monkeypatch, lambda prompt: ("   ", "stop"))
    assert v.verify_card("X", "f.py", verbose=False) == v.UNAVAILABLE


def test_cutoff_without_verdict_is_unavailable_not_fail(stub_card, monkeypatch):
    # The core #74-3B case: the model rambled and hit the token cap before it
    # wrote a verdict. That is "could not verify", not a discrepancy.
    _gemma(monkeypatch, lambda prompt: ("The card deals damage and the engine", "length"))
    assert v.verify_card("X", "f.py", verbose=False) == v.UNAVAILABLE


# ---- classify_verdict (pure) ----------------------------------------------

def test_classify_clear_pass():
    assert v.classify_verdict("RESULT: PASS\nDISCREPANCIES: None", "stop") == v.PASS


def test_classify_clear_fail():
    assert v.classify_verdict("RESULT: FAIL\n- oracle X vs apl Y", "stop") == v.FAIL


def test_classify_empty_is_unavailable():
    assert v.classify_verdict("", "length") == v.UNAVAILABLE
    assert v.classify_verdict("   ", "stop") == v.UNAVAILABLE


def test_classify_cutoff_no_verdict_is_unavailable():
    assert v.classify_verdict("The APL casts it and the handler deals", "length") == v.UNAVAILABLE


def test_classify_cutoff_after_verdict_keeps_verdict():
    # Verdict comes first; truncation AFTER it does not change a stated FAIL.
    assert v.classify_verdict("RESULT: FAIL\n- oracle says destroy but the APL only ta", "length") == v.FAIL


def test_classify_malformed_but_complete_stays_fail():
    # A finished answer that ignored the format still gets a human's eyes.
    assert v.classify_verdict("I think this looks fine honestly", "stop") == v.FAIL


def test_classify_preamble_before_verdict_is_pass():
    # A verdict past the first 50 chars used to be mis-scored FAIL.
    long = "Okay, let me carefully work through the oracle text and the handler. " * 2
    assert v.classify_verdict(long + "RESULT: PASS", "stop") == v.PASS


# ---- batch precedence (unchanged) -----------------------------------------

def test_batch_exit_precedence():
    assert v.batch_exit_code([v.PASS, v.PASS]) == 0           # all pass
    assert v.batch_exit_code([v.PASS, v.UNAVAILABLE]) == 2    # unavailable only
    assert v.batch_exit_code([v.PASS, v.FAIL]) == 1           # discrepancy only
    # A real FAIL seen before the model went down must still exit 1.
    assert v.batch_exit_code([v.FAIL, v.UNAVAILABLE]) == 1


def test_request_leaves_room_for_thinking_and_the_answer(monkeypatch):
    """mtg-sim #147: a 4,096-token context left no room after a long prompt,
    so the same cards came back empty on every run."""
    import io
    import json
    sent = {}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def fake_urlopen(req, timeout=None):
        sent.update(json.loads(req.data))
        return Resp(json.dumps({"response": "RESULT: PASS", "done_reason": "stop"}).encode())

    monkeypatch.setattr(v.urllib.request, "urlopen", fake_urlopen)
    assert v.ask_gemma("prompt") == ("RESULT: PASS", "stop")
    assert sent["options"]["num_ctx"] >= 12288 and sent["options"]["num_predict"] >= 4096
    assert sent.get("think") is not False          # thinking off fails every card


# ---- strategy is not a discrepancy (mtg-sim #225/#226) ---------------------

def test_prompt_separates_strategic_choice_from_rules(stub_card, monkeypatch):
    """The gate failed a pilot twice for using a legal ability only when
    lethal. The prompt must tell the model that a narrower condition is the
    pilot's choice, while a rules violation and a missing mechanic still fail."""
    seen = {}
    def fake(prompt):
        seen["p"] = prompt
        return "RESULT: PASS", "stop"
    _gemma(monkeypatch, fake)
    v.verify_card("X", "f.py", verbose=False)
    p = seen["p"]
    for needle in ("RULES VIOLATION", "MISSING MECHANIC", "STRATEGIC CHOICE",
                   "NARROWER", "NOT a discrepancy", "BROADER"):
        assert needle in p, needle


def test_selfcheck_scores_the_three_categories(monkeypatch):
    """--selfcheck passes only when the model passes the strategic choice and
    fails the two real discrepancies."""
    monkeypatch.setattr(v, "warm_up", lambda: None)
    def honest(prompt):
        return ("RESULT: PASS" if "pilot's choice" in prompt else "RESULT: FAIL"), "stop"
    _gemma(monkeypatch, honest)
    assert v.selfcheck() == 0
    _gemma(monkeypatch, lambda prompt: ("RESULT: FAIL", "stop"))   # the old behaviour
    assert v.selfcheck() == 1


# ---- a card mentioned everywhere must still fit (mtg-sim #221) -------------

def test_apl_context_shrinks_to_fit_and_keeps_every_mention(tmp_path):
    apl = tmp_path / "pilot.py"
    filler = "".join(f"    x{i} = {i}  # padding padding padding padding\n" for i in range(40))
    apl.write_text("".join(f"{filler}    cast(SOLITUDE)  # mention {k}\n" for k in range(30)))
    wide = v.grep_apl_context(str(apl), "Solitude")
    fit = v.fit_apl_context(str(apl), "Solitude", budget=8000)
    assert len(wide) > 8000 >= len(fit)
    assert all(f"mention {k}\n" in fit for k in range(30))


def test_apl_context_is_untouched_when_it_already_fits(tmp_path):
    apl = tmp_path / "pilot.py"
    apl.write_text("a = 1\ncast(SOLITUDE)\nb = 2\n")
    assert v.fit_apl_context(str(apl), "Solitude") == v.grep_apl_context(str(apl), "Solitude")


def test_sim_root_comes_from_the_environment(monkeypatch, tmp_path):
    import importlib
    monkeypatch.setenv("SIM_ROOT", str(tmp_path))
    try:
        assert importlib.reload(v).SIM_ROOT == str(tmp_path)
    finally:
        monkeypatch.delenv("SIM_ROOT")
        importlib.reload(v)
    assert v.SIM_ROOT.endswith("mtg-sim")


def test_batch_cards_filter_limits_which_cards_are_checked(monkeypatch, tmp_path):
    """--cards restricts a --batch run to the named card constants, so the gate
    can re-check just the disputed cards (mtg-sim gate repeatability)."""
    apl = tmp_path / "pilot.py"
    apl.write_text('AAA = "Lightning Bolt"\nBBB = "Giant Growth"\nCCC = "Dark Ritual"\n')
    checked = []
    def fake(prompt):
        return "RESULT: PASS", "stop"
    _gemma(monkeypatch, fake)
    orig = v.verify_card
    def spy(name, path, **kw):
        checked.append(name); return v.PASS
    monkeypatch.setattr(v, "verify_card", spy)
    monkeypatch.setattr(v, "warm_up", lambda: None)
    monkeypatch.setattr(sys, "argv", ["verify_oracle.py", "--batch", str(apl),
                                      "--cards", "Giant Growth, Dark Ritual"])
    try:
        v.main()
    except SystemExit:
        pass
    assert checked == ["Giant Growth", "Dark Ritual"]


# ---- a pilot's RESOLVED_HERE cards are judged against the APL, not a handler ----

def _apl_with_resolved_here(tmp_path):
    apl = tmp_path / "pilot.py"
    apl.write_text(
        'AMULET = "Amulet of Vigor"\n'
        'GRAZER = "Arboreal Grazer"\n'
        'OTHER = "Lightning Bolt"\n'
        'RESOLVED_HERE = frozenset({AMULET, GRAZER})\n'
        '    # cast(AMULET); cast(GRAZER); cast(OTHER)\n'
    )
    return apl


def test_resolved_here_cards_resolves_constants_to_card_names(tmp_path):
    apl = _apl_with_resolved_here(tmp_path)
    assert v.resolved_here_cards(str(apl)) == {"Amulet of Vigor", "Arboreal Grazer"}


def test_resolved_here_handles_literals_and_missing_and_bad_syntax(tmp_path):
    lit = tmp_path / "a.py"
    lit.write_text('RESOLVED_HERE = {"Amulet of Vigor"}\n')
    assert v.resolved_here_cards(str(lit)) == {"Amulet of Vigor"}
    none = tmp_path / "b.py"
    none.write_text('X = 1\n')
    assert v.resolved_here_cards(str(none)) == set()
    bad = tmp_path / "c.py"
    bad.write_text('def (\n')
    assert v.resolved_here_cards(str(bad)) == set()


def test_prompt_omits_handler_for_a_pilot_owned_card(tmp_path, monkeypatch):
    apl = _apl_with_resolved_here(tmp_path)
    seen = {}
    _gemma(monkeypatch, lambda prompt: (seen.setdefault("p", prompt), ("RESULT: PASS", "stop"))[1])
    monkeypatch.setattr(v, "get_oracle_text", lambda n: "Whenever a permanent you control enters tapped, untap it.")
    monkeypatch.setattr(v, "fit_apl_context", lambda path, card, **k: "  cast(AMULET)")
    # a handler exists, but it must NOT appear for a RESOLVED_HERE card
    monkeypatch.setattr(v, "grep_handler_context", lambda *a, **k: "def _amulet(): gs.mana_pool.flex += 1")
    v.verify_card("Amulet of Vigor", str(apl), verbose=False)
    assert "RESOLVED_HERE" in seen["p"] and "resolves this card ITSELF" in seen["p"]
    assert "gs.mana_pool.flex" not in seen["p"]


def test_prompt_keeps_handler_for_a_normal_card(tmp_path, monkeypatch):
    apl = _apl_with_resolved_here(tmp_path)
    seen = {}
    _gemma(monkeypatch, lambda prompt: (seen.setdefault("p", prompt), ("RESULT: PASS", "stop"))[1])
    monkeypatch.setattr(v, "get_oracle_text", lambda n: "Deal 3 damage.")
    monkeypatch.setattr(v, "fit_apl_context", lambda path, card, **k: "  cast(OTHER)")
    monkeypatch.setattr(v, "grep_handler_context", lambda *a, **k: "def _bolt(): deal(3)")
    v.verify_card("Lightning Bolt", str(apl), verbose=False)
    assert "def _bolt(): deal(3)" in seen["p"] and "resolves this card ITSELF" not in seen["p"]
