"""Out-of-process runner for one APL (#2, #65, #73).

Invoked (by apl_sandbox.run_apl_subprocess) as:

    python -I _apl_smoke_runner.py <sim_root> <module-or-path.py> <deck_path> <n> <seed> [mode]

The APL is a dotted module name, or a path to a .py file (apl_sandbox stages
model-written source in a private temp dir and passes the path).

mode is "goldfish" (default, back-compat), "logs", "match" or "paired":
  - goldfish: run_simulation -> win_rate, avg/median kill turn, fastest, kill_dist.
  - logs:     goldfish + per-game summaries (apl_grinder's fast/slow prompts).
  - match:    run_match_set vs GenericMatchAPL (self-play deck) -> win_rate.
  - paired:   <seed> is a comma list; n games per seed -> per_seed list of
              {win_rate, avg_kill_turn} (apl_optimizer's paired runs).

The APL is imported and executed HERE, in a separate interpreter with a scrubbed
environment (no API/OAuth/GH tokens) and a timeout, never inside the
orchestrator. This is NOT an OS sandbox: the child runs as the same user, so it
can still read and write that user's files and reach the network. One JSON
object is printed to stdout; anything else (crash, timeout, nonzero exit) is the
caller's signal that the APL failed.

Run with -I: the module path is set explicitly, so neither the cwd nor this
script's own directory is on sys.path, and planted modules next to the untrusted
code can't be imported ahead of the real engine.
"""
import inspect
import json
import sys


def _find_apl_class(mod):
    """The concrete APL class defined in this module. Skips abstract bases
    (AwareMatchAPL etc. are abstract and can't be instantiated) and prefers a
    class actually defined here over an imported base/helper that also ends in
    'APL'. Without this, dir() order can hand back the abstract base class."""
    candidates = []
    for attr_name in dir(mod):
        obj = getattr(mod, attr_name)
        if (isinstance(obj, type) and attr_name.endswith("APL")
                and attr_name != "BaseAPL" and not inspect.isabstract(obj)):
            candidates.append((obj, attr_name))
    for obj, attr_name in candidates:  # prefer a class defined in THIS module
        if getattr(obj, "__module__", None) == getattr(mod, "__name__", None):
            return obj, attr_name
    return candidates[0] if candidates else (None, None)


def _load(mod_name):
    import importlib
    if not mod_name.endswith(".py"):
        return importlib.import_module(mod_name)
    import importlib.util
    spec = importlib.util.spec_from_file_location("apl_candidate", mod_name)
    mod = importlib.util.module_from_spec(spec)
    # Register before executing, as a normal import does: dataclasses (string
    # annotations), pickle, typing.get_type_hints look the module up by name.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _summary(result):
    kills = result.kill_turns
    return {"win_rate": result.win_rate(), "avg_kill_turn": result.avg_kill_turn(),
            "median_kill": result.median_kill_turn(),
            "fastest": min(kills) if kills else None,
            "kill_dist": result.kill_turn_distribution()}


def _game_logs(result):
    games = []
    for gr in result.game_logs:
        lines = [f"Hand: {gr.opening_hand}", f"Mulls: {gr.mulligans}"]
        for snap in gr.turn_snapshots:
            lines.append(
                f"T{snap.get('turn', '?')}: {snap.get('damage_dealt', 0)}dmg "
                f"{snap.get('lands_in_play', 0)}lands "
                f"{snap.get('creatures_in_play', 0)}creatures(pow={snap.get('total_power', 0)}) "
                f"{snap.get('hand_size', 0)}cards")
        games.append({"kill_turn": gr.kill_turn, "log": "\n".join(lines),
                      "hand": str(gr.opening_hand), "mulls": gr.mulligans})
    return games


def main():
    if len(sys.argv) not in (6, 7):
        print(json.dumps({"status": "bad_args"}))
        return
    sim_root, mod_name, deck_path, n, seed = sys.argv[1:6]
    mode = sys.argv[6] if len(sys.argv) == 7 else "goldfish"
    sys.path.insert(0, sim_root)

    mod = _load(mod_name)
    cls, cls_name = _find_apl_class(mod)
    if cls is None:
        print(json.dumps({"status": "no_apl_class"}))
        return

    from data.deck import load_deck_from_file
    main_deck, _ = load_deck_from_file(deck_path)
    apl = cls()
    if getattr(apl, "name", None) is None:
        apl.name = mod_name

    if mode == "match":
        from engine.match_engine import run_match_set
        from apl.match_apl import GenericMatchAPL
        opp_deck, _sb = load_deck_from_file(deck_path)  # self-play deck vs Generic
        results = run_match_set(apl, main_deck, GenericMatchAPL(), opp_deck,
                                n=int(n), mix_play_draw=True)
        print(json.dumps({
            "status": "ran",
            "mode": "match",
            "win_rate": results.win_rate_a(),
            "class_name": cls_name,
        }))
        return

    from engine.runner import run_simulation
    if mode == "paired":
        # One run of n games per seed (seed is a comma list), for the
        # optimizer's common-random-number comparison (#16, #73).
        per_seed = []
        for s in seed.split(","):
            r = run_simulation(apl, main_deck, n=int(n), seed=int(s))
            per_seed.append({"win_rate": r.win_rate(), "avg_kill_turn": r.avg_kill_turn()})
        print(json.dumps({"status": "ran", "mode": "paired",
                          "per_seed": per_seed, "class_name": cls_name}))
        return

    logs = mode == "logs"
    result = run_simulation(apl, main_deck, n=int(n), verbose_first=0,
                            seed=int(seed), store_logs=logs)
    out = {"status": "ran", "mode": mode, "class_name": cls_name, **_summary(result)}
    if logs:
        out["games"] = _game_logs(result)
    print(json.dumps(out))


if __name__ == "__main__":
    main()
