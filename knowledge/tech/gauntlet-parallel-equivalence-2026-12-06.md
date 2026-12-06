---
title: matchup_gauntlet --parallel vs sequential equivalence (live validation, #54)
domain: tech
last_updated: 2026-12-06
confidence: high
sources: [live runs on the owner's box, issue #54, PR #53 / #17]
---

# Gauntlet `--parallel` vs sequential equivalence (#54)

**Verdict:** in every configuration measured below, `--parallel N` and sequential
gave the **exact same matrix, cell for cell**, and the same set of failed pairs.
A failure shows as FAIL / N/A and the run exits 1. This is measured equality for
these runs. It is not proven for every pilot or workload. Both paths seed pair `idx`
with `42 + idx`, but they still differ in two ways:
- Sequential **reuses one APL instance per deck across all its pairs**. Parallel
  rebuilds a fresh instance per pair in the worker. An APL that keeps state across
  games without resetting it in `reset_game()` could diverge between the modes. None
  of the measured decks did.
- Only sequential honours the 7200 s time budget (see Caveat).

## Environment

- harness: the #54 branch on top of `42e9687`
- mtg-sim: `e0ae192` **with a dirty working tree** (uncommitted `apl/amulet_titan.py`
  rewrite plus many `decks/*_modern.txt` edits). Re-running on a different mtg-sim
  state can change the numbers and failures below. The equivalence claim does not
  depend on them.
- Outputs redirected (`ZUXAS_PROJECT_ROOT=<tmp>`), so no production CSV/KB was written.

## Runs

| Format | Decks | Games/pair | Pairs | Result |
|---|---|---|---|---|
| Pioneer (pre-fix) | 15 (2 goldfish-wrapped) | 30 | 105 | 210/210 cells identical, 0 failures |
| Modern (pre-fix, in-process) | 33 (6 goldfish-wrapped) | 20 | 528 | 469 ok pairs identical; 59 failed pairs, same set in both modes |
| Modern (post-fix, `main()`, `--parallel 6`, +1 injected broken deck) | 34 (5 goldfish-wrapped, 1 broken) | 10 | 561 | CSV and KB **byte-identical**; both **exit 1**; `# failed_matchups,57` (33 injected + 24 Jeskai Control); injected deck: 33 FAIL cells, Field WR `N/A` |

No `TypeError` from goldfish APL reconstruction (the #17 bug) on any goldfish pair.
The injected failure is a deck entry pointing at a missing file. It was added via a
driver that wraps `discover_decks`, so nothing was written to mtg-sim.

## Harness bugs found and fixed here

1. **`_find_apl_class` picked the wrong class in 55 of 155 `apl/*.py` modules.**
   `inspect.getmembers` sorts by name, and the old code returned the first APL
   subclass, including **imported** ones. So an imported abstract base
   (`AwareMatchAPL`) or an imported goldfish class (`AmuletTitanAPL`,
   `AggroAPL`, `GenericAPL`, ...) beat the deck's own class. Effects:
   - Many `*_match` modules (most of Standard, plus Modern affinity / sultai_midrange
     / uw_control_modern / grixis_midrange / temur_prowess) picked the abstract
     `AwareMatchAPL`. Instantiating it failed, and the deck **silently played as
     GenericMatchAPL**.
   - `amulet_titan_match` and many Standard `*_match` modules picked their imported goldfish class. The loader rejected it
     (not a MatchAPL), so the deck ran **goldfish-wrapped** instead of its match APL.
     For Amulet, this is also why it crashed: the goldfish `AmuletTitanAPL` needs
     `reset_game()`, and `GoldfishAdapter` never forwards it.
   - Goldfish modules like `temur_breach`, `living_end`, `yawgmoth`, `glockulous` and `uw_control`
     picked `GenericAPL`/`AggroAPL`/`ControlAPL` from their base module.

   Fix: filter to the rung's kind (`MatchAPL` for `*_match` modules, `BaseAPL` for
   goldfish modules). Prefer classes defined in the module. Use imported classes only
   when the module declares none of its own (a deliberate re-export), and skip abstract
   classes. If a module imports fine but has no concrete class of the right kind, it
   raises `APLLoadError` instead of falling through. That covers wrong kind, no APL
   at all, and an abstract own class next to an imported concrete one. Across all
   121 mtg-sim decks this flags none (68 match-apl, 7 goldfish-wrapped, 46 generic).
   **Expect gauntlet numbers to move**, especially in Standard: decks now play the
   APLs that were written for them.

2. **`load_apl_for_deck` swallowed every load error** and fell through to the next
   rung, ending at Generic. Now only a module that does not exist falls through. A
   broken one raises `APLLoadError`, `prepare_entries` keeps the deck as `BROKEN`,
   and `run_gauntlet` FAILs its pairs before the sequential/parallel split, so seeds
   for other pairs don't change. Deck-file load failures are handled the same way and no
   longer drop the deck from the matrix (which used to allow exit 0). A run where
   **every** pair failed still writes its FAIL / N/A CSV and KB before exiting 1.
   Before, it exited early and left the previous report in place, looking current.

## mtg-sim follow-ups (out of this repo)

- **Jeskai Control**: `list.remove(x): x not in list` in 24 of 33 pairs.
- **`GoldfishAdapter` does not forward `reset_game`/`reset_turn`** to the inner APL.
  Amulet no longer hits this because it now uses its match APL. Any goldfish APL that
  initialises state in `reset_game()` will still crash when wrapped.

## Caveat

The sequential path stops at `LoopController`'s 7200 s budget, and the parallel path
ignores it. A run long enough to hit the budget would give a partial sequential
matrix. None of the runs above came close.
