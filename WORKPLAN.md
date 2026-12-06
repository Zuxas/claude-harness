# Zuxas repos: work plan

Updated 2026-12-05 16:00 PST. One checklist for everything open across the five repos.
Core-War-Reimagined is Colt's and is not in scope.

## Status right now (updated 2026-12-05 20:15 PT)

**No open PRs across the repos.** Everything below the line that was in flight has merged.

**mtg-meta-analyzer #83 and #71 closed (2026-12-05).** #83: the `scraper-api` CI job failed on a Nominatim rate-limit, not a regression (only the live geocode step was red); the step now treats a network/timeout error as a SKIP and keeps the lat/lng assertion only on success (#93, CI-only). #71: MainWindow construction now makes **zero** network calls — a new subprocess guard test (`test_startup_no_network.py`, item 4) caught `CalendarView.__init__` eagerly firing the MTGO-schedule fetch at every launch; deferred to first `showEvent` (GR-4 pattern) (#94, GUI-only). Items 1-2 were #85, item 3 the 2026-11-30 part-3 fix. Both merged on green CI. **#68 item 1** was found already satisfied (`idx_decks_arch` #76 + the `UNIQUE(event_id, source_id)` index); only items 2 (ISO date columns, hot zone/owner) and 3 (`ANALYZE` in nightly maintenance) remain — noted on the issue.

**Next frontier needs Tom or the GPU gate.** The clean non-gated hygiene/CI/perf wins across mtg-sim and mtg-meta-analyzer are cleared. What's left in mtg-sim (#231 next slice, #157 borrowed APLs, #136 slow pilots, #128 SB plans) touches `apl/*_match.py` or the engine, so each needs a Tom MERGE and/or runs the ~1hr GPU gate on PR open — which must be announced before triggering. #231's next slice (expose land-target selection to the Amulet pilot while the engine keeps land movement/mana/triggers) is Tom's ordered next step.

**Hygiene issue #133 closed (2026-12-05).** All four items done: `test_api.py` repaired earlier (#152); `test_anchor_amulet` now skips cleanly when no `ANTHROPIC_API_KEY` (mtg-sim #244, test-only); `jeskai_control_modern.txt`'s legal 14-card sideboard marked `audit:custom_variant` (mtg-sim #245, data-only; the real loader already read it 60/14, only `full_audit.py` flagged it); 18 tag-pinned GitHub Actions pinned to commit SHAs (mtg-sim #246, CI-only supply-chain hardening). All three merged on green CI; #245/#246 also passed the Oracle gate and goldfish baseline (deck/workflow changes trigger them) with no change.

**Gate is now trustworthy (2026-12-04/05).** The Oracle AI gate was noisy and ran off a stale local harness checkout; that is fixed. It now: checks out claude-harness at a **pinned SHA** and verifies against the **pull request's own engine** (mtg-sim #232, #240; `SIM_ROOT` in claude-harness #134); follows a match pilot into the pilot it **delegates to** (mtg-sim #230); separates a **strategic choice** from a rules violation or missing mechanic in the prompt (claude-harness #130); **fits** each card's context to the model window (claude-harness #132); re-checks a flagged card **three times** and reports FAIL only if it regresses every pass, a flip is **INCONCLUSIVE** which blocks for a human and never auto-passes (claude-harness #136 `--cards`, mtg-sim #237); and **omits engine handlers for a pilot's `RESOLVED_HERE` cards** (claude-harness #137). To take a newer verifier, bump the SHA in `ci.yml`.

**Landfall / Spellementals / discounts fidelity (2026-12-04, all merged).** Mono-Green Landfall sequences creatures before lands, plays every land the turn allows, and models Escape Tunnel's unblockable ability (mtg-sim #227); Selesnya's invented landfall effects are gone (#223); Izzet Spellementals casts its Elementals (#228); pilots no longer hand-set cost discounts, the engine owns them (#229, closes #178). Calibration mean gap 42.7 -> 35.1. Both Landfall decks and Spellementals stay **UNVALIDATED** in `mismodeled_matchups.py`.

**Amulet Titan rebuilt (mtg-sim #241, merged 2026-12-05, closes #197).** One pilot (the match runner drives the goldfish pilot), cards resolve once (`resolved_by_pilot`), the Pact is paid for, fetches/Grazer/Titan/Scapeshift put lands in tapped, zone lists change in place. Goldfish ~97% at T7.0; vs a passive opponent 199/200 at T7.3 (was 11.3). Merged by the owner on the gate result (0 reproducible discrepancies over three runs; the red was INCONCLUSIVE noise from the file's ~23 standing simplifications, triaged in #239). Deck stays **UNVALIDATED**. Follow-up: #231 (move the pilot's resolution into the engine; the ramp-as-flex-mana approximation lives there).

**Also merged this arc:** Solitude hardcast pays its cost (mtg-sim #233, the last of 20 free-cast sites, closes #221/#195); the earlier Waves 2-5 fixes (#11/#13/#14/#16/#17/#18/#19/#24/#25/#34/#54); mtg-meta-analyzer #91/#92; TeamResolve #39; Zuxas #2; claude-harness #99 and WORKPLAN PRs.

**Carried rules (unchanged):** never write the live DB; never switch the PC's checkouts or re-enable scheduled tasks; mtg-meta-analyzer hot zones (schema, write paths, scrapers, MTGA log parser) get a PR with blast radius stated and left for owner review; mtg-sim engine/APL changes merge only when Claude and Tom both say MERGE (test/doc/data-only may bypass Tom); never merge past a red gate on my own (the owner merged #241 explicitly); `.env` off-limits; no private paths in public issues.

**Still open, not owner-blocked (gate now unblocks the pilot work):**
- mtg-sim #231 - move the Amulet pilot's card effects into the engine (retire `resolved_by_pilot`). **First slice merged (#242):** the engine's Primeval Titan and Scapeshift put real lands onto the battlefield tapped (Amulet-aware), not `flex += N`. Next (Tom's order): expose land-target selection to the pilot while the engine keeps land movement/mana/triggers, so Titan/Scapeshift can leave the pilot's `RESOLVED_HERE` without losing combo intelligence (that slice touches `apl/amulet_titan.py`, so it runs the gate ~1hr). Tracked too: multiple-Amulet stacking, Scapeshift's no-Amulet heuristic, Titan's attack trigger.
- mtg-sim C4/#157 - re-point the 11 archetypes running another deck's APL, most-played first (Modern Dimir Midrange, then `dimirexcruciator`).
- mtg-sim S9/#136 - the 23 match pilots over a turn slower than their goldfish; Goryo's.
- mtg-sim #134/C2 - Standard sim still above PT results; keep finding causes.
- mtg-sim #239 - baseline the standing Amulet failures if the gate should go green.
- mtg-sim #128 - real sideboard plans deck by deck (engine already applies the possible part).

**Owner-only (unchanged):** post-ban Modern lists (C6b); move the scheduled mtg-meta-analyzer checkout to main + DB backup (#67); `modern-postban-arc` fate (#135); ML deps `pip install -r requirements-ml.txt` on the PC (P2); the `git rm --cached` in My-Website (T6); which `keep` in the Dimir pilot (S8).

## How to work this file

- Work top to bottom inside each phase. One pull request per item, with a test.
- Before starting an item, check for an open PR on the same issue.
- Tick the box and add the PR number when it merges, and refresh the status block at the top, after every merge. Add new findings at the bottom.
- Commits are signed from the PC (wip branch, then `signpush.ps1`), so GitHub shows "Verified".

**Rules that do not change**

- Never write to the live database (`E:\mtg-data\mtg_meta.db`). Test on a scratch copy.
- Never switch the PC's checkouts or re-enable scheduled tasks. Those are owner items.
- mtg-meta-analyzer hot zones (schema, write paths, scrapers, MTGA log parser): open the PR, state the blast radius, leave it for owner review.
- Do not merge past a red check. Say why it is red and leave it.
- `.env` files are off-limits. No private paths in public issues.

**Legend:** `[x]` done, `[ ]` to do, `[~]` part done, `[!]` needs the owner.

---

## Done on 2026-11-30

- [x] mtg-sim #141: CI hardening (fork guard, file names via environment)
- [x] mtg-sim #143: mulligan `bottom()` shortfall (#127, closed)
- [x] mtg-sim #144: follow playbook redirect stubs (#128, part)
- [x] mtg-sim #145: per-game card copy without deepcopy (#137, part)
- [x] mtg-sim #148: new tests run in CI
- [x] claude-harness #78: nightly reports a failed night (#75, closed)
- [x] claude-harness #79: gate chunked factory, optimizer, grinder (#73, part)
- [x] mtg-meta-analyzer #75: scrapes store the canonical label (#73, part 1)
- [x] mtg-meta-analyzer #76: standings default to most-played, `idx_decks_arch` (#70, #68, part 1)
- [x] mtg-meta-analyzer #78: Event Optimizer real matchups and cut record (#74, closed)
- [x] mtg-sim #149: Oracle gate baseline (#147, part)
- [x] mtg-sim #150: sim_bridge APL path, split-card handlers (#129 closed, #131 part)
- [x] mtg-sim #151: banned-card check on deck files (#138, part)
- [x] claude-harness #80: this file
- [x] mtg-meta-analyzer #80: ML status (#72, part)
- [x] mtg-sim #152: tests/test_api.py repaired (#133, part)
- [x] mtg-meta-analyzer #77: predictions scored on ended weeks, scheduled (#69, part)
- [x] mtg-meta-analyzer #81: label gap measured, crosswalk proposed (#70 part 2)
- [x] mtg-meta-analyzer #82: CLAUDE.md history moved to docs/CHANGELOG.md (#66)
- [x] mtg-meta-analyzer #84: Modern label crosswalk applied (#70 part 2)
- [x] mtg-meta-analyzer #85: startup, no log parse or scipy import during construction (#71, part)
- [x] mtg-sim #194: Aven Heartstabber gets +2/+2 and deathtouch only with five mana values in the graveyard (#140; Tom: MERGE).
- [x] mtg-sim #193: Treasures are spendable mana in a match: own pool bucket drawn on last, sacrificed as the mana is spent, counts for revolt (closes #185; Tom: HOLD on the end-of-turn version, MERGE after the rework). Calibration mean gap 42.2 -> 42.3.
- [x] mtg-sim #192: Wildfire Wickerfolk, Warden of the Inner Sky and Bloodghast get their conditional keyword only while the condition holds (#140; Tom: HOLD twice, then MERGE). Numbers unchanged. Limits in #191 (keywords have no source; nothing runs when a permanent leaves the battlefield).
- [x] mtg-sim #188: two lookups added this week were hot in the match profile; cached / skipped, 6-20% faster match sets, same results (#137; Tom: MERGE)
- [x] mtg-sim #187: delirium is two-way, card types counted properly, Dragon's Rage Channeler no longer flies from turn 1 (#185, #140; Tom: MERGE). Grixis Midrange vs Boros Energy 53.0 -> 52.0.
- [x] mtg-sim #186: the match loop runs the start-of-turn step: Sagas, Aether Vial, Delver, Dragon's Rage Channeler delirium (closes #184; Tom: HOLD, then MERGE). Numbers unchanged. Open: Treasures in a match and delirium switching off (#185).
- [x] mtg-sim #183: Fatal Push checks revolt, a per-player flag for the turn (closes #118; Tom: HOLD, then MERGE). No baseline moved.
- [x] TeamResolve #34: matchup rows, checklists and card names work from the keyboard and on touch (closes #15; one change in card-tooltips.js; also repairs checklists that were dead and invisible on 32 playbooks). Checked on the live Boros Energy page.
- [x] TeamResolve #33: meta page says so when its newest event is over 14 days old (#4 stays open: nothing regenerates the file on a schedule)
- [x] TeamResolve #32: robots.txt (closes #18; ignored by crawlers until the site has its own domain)
- [x] TeamResolve issues closed as already done, each checked on main: #2, #3, #6, #10, #17
- [x] TeamResolve #31: low-opacity label and footer text raised to WCAG AA (closes #19; 42 files, colour values only; computed, not run through axe or Lighthouse)
- [x] mtg-meta-analyzer #90: Dashboard freshness chip tooltip lists guides, scraped matrix and predictions age (#69 part 2, read-only)
- [x] mtg-sim #182: an impending card that is bounced and recast is a creature again (Tom: MERGE; blink and reanimation not covered)
- [x] mtg-sim #180: Mightform Harmonizer may double itself (#134; Tom: MERGE)
- [x] mtg-sim #179: a spell's own "costs X less" is applied when it is cast (Hearth Elemental, Eddymurk Crab, affinity) (#176; Tom: HOLD, then MERGE)
- [x] mtg-sim #177: Earthbender Ascension finds a tapped basic, counts as a landfall, pays out on every land from four counters (#134; Tom: MERGE)
- [x] mtg-sim #175: lands can be played from the graveyard (Icetill Explorer, Crucible of Worlds) (#134; Tom: MERGE)
- [x] mtg-sim #174: land plays counted per turn; Icetill Explorer, Azusa and the like grant more (#134; Tom: HOLD, then MERGE)
- [x] mtg-sim #173: Escape Tunnel is a fetch, not a mana land; Fabled Passage's basic is tapped under four lands (#134; Tom: MERGE). Replaces #172, which failed a test.
- [x] mtg-sim #170: Fabled Passage costs no life (#134; Tom: MERGE)
- [x] mtg-sim #169: Mightform Harmonizer's doubling ends at end of turn (#134; Tom: MERGE)
- [x] mtg-sim #168: match loop does end-of-turn bookkeeping (#167; Tom: MERGE)
- [x] mtg-sim #166: impending permanents do not fight until they are creatures (Tom: MERGE)
- [x] mtg-sim #164: kill-turn ratchet (#136)
- [x] mtg-sim #163: three made-up handlers removed (#131)
- [x] TeamResolve #30: README, CONTRIBUTING, link check, CI workflow; ships `tools/add_head_tags.py`, which #28 had left out (#10, #3)
- [x] claude-harness #101: CI fixed after #97 broke it
- [x] TeamResolve #29: Modern meta table regenerated, ban note (#4)
- [x] mtg-meta-analyzer #88: site export pools deck names (#70)
- [x] mtg-meta-analyzer #87: crosswalk in lookups by name, per-deck win rates, conversion; replay viewer images off the UI thread (#70, #71)
- [x] claude-harness #97: no hardcoded machine paths (#74, part)
- [x] mtg-meta-analyzer #86: puzzle card images off the UI thread (#71)
- [x] mtg-sim #162: calibration ratchet against Pro Tour results in CI (#134, part)
- [x] TeamResolve #28: description, Open Graph, canonical tags (#17)
- [x] TeamResolve #26, #27: 404 page, sitemap, card-name fixes (#18, #14)
- [x] mtg-sim #161: passive-opponent win check in CI (#136, part)
- [x] mtg-sim #160: only creatures attack and block in match_runner combat (#134, part)
- [x] mtg-sim #158: Bo3 matrix worker repaired; handler-key check in CI (#130, #131)
- [x] mtg-sim #157: borrowed-APL archetypes flagged in gauntlet output (#139, part)
- [x] mtg-sim #156: APL/deck drift check in CI (#139, part)
- [x] mtg-sim #155: 2026-11-30 Banned and Restricted announcement applied (#138, part)
- [x] claude-harness #86: verify_oracle gives the thinking model room (mtg-sim #147)
- [x] TeamResolve #25: one tooltip, dead loader removed, Font Awesome pinned (#13, #16, #20)

---

## Phase 0: owner decisions (blocks other work)

- [!] **O1.** Merge or reject mtg-sim PR #142 (three gate runs, three different results; see the PR comments) (Amulet Pact auto-loss, 20 free casts, repeated dict keys). Only the Oracle AI gate is red, on code already on `main` (#147).
- [x] **O2c.** TeamResolve #25 merged on the owner's go-ahead; live site serves Font Awesome 6.5.2. Owner: hover a card on a playbook to confirm one tooltip.
- [x] **O1b.** Gate re-run after the gemma4 update: failed again (35 empty replies, 5 different "new" cards). The gate is the problem, not the PR: see S1b.
- [x] **O2b.** CLAUDE.md trim merged as mtg-meta-analyzer #82 (replaced #79).
- [x] **O2.** (merged on the owner's go-ahead) mtg-meta-analyzer PR #77 (predictions validator and schedule). Adds a scheduled write to `predictions`.
- [!] **O3.** Say whether hot-zone PRs may be merged once green, or always wait for review. #75 and #76 were merged without waiting.
- [!] **O4.** GitHub setting on mtg-sim: require approval for fork PR workflow runs.
- [!] **O5.** Move the scheduled mtg-meta-analyzer checkout from the October branch to `main` (#67). Back up the database first. #75 is already merged, which was the precondition.
- [!] **O6.** claude-harness: replay or drop the 188 local commits, 70 never pushed (#76).
- [!] **O7.** mtg-sim: merge or retire `modern-postban-arc` (#135).
- [!] **O8.** Fix and re-enable the backup task; decide which harness scheduled tasks come back (#76).
- [!] **O9.** Commit or discard the uncommitted Team Resolve and website files on the PC.
- [!] **O10.** Decide the fate of unused meta-analyzer surfaces (#69) and whether `scipy` goes in `requirements.txt`.

---

## Phase 1: correctness that changes results

### mtg-sim

- [~] **S1.** Oracle AI gate baseline (#147, #146). Done in mtg-sim #149: baseline of the 65 known discrepancies, fail only on new ones, `timeout-minutes: 120`. Open: retry empty model replies; limit the check to cards the diff touches.
- [~] **S1b.** Oracle gate (#147). Empty replies: root cause found (gemma4 is a thinking model; a ~3,500-token prompt in a 4,096-token context leaves no room to answer). Fixed by giving it room: claude-harness #86 and the PC's local copy. Diff scoping: built in #153, now part of #154. claude-harness #86 merged. Replaying the three failed runs through #153: 0, 3 and 1 in-scope "new" cards instead of 0, 7 and 5.
- [!] **S1c.** Built as mtg-sim #154, owner to merge: the gate is relative. Verify base and PR versions of the touched cards in the same run and fail only on PASS -> FAIL. The absolute verdict is not stable: the same file gave 5/6, 3/8 and 5/6 pass/fail across three runs with different cards failing, and turning thinking off fails every card.
- [x] **S2.** Triaged 2026-12-03 (mtg-sim #199, `docs/oracle-gate-triage-2026-12-03.md`): 26 of the 65 are names with no effect in the pilot, 9 are engine-cast, 30 are resolved inside the pilot. 14 real gaps, grouped: mtg-sim #195 (spells cast free when the mana is not there, 20 places in 8 Modern pilots), #196 (wrong target or effect: World Breaker, Devourer, Ugin, Expedition Map, Galvanic Discharge, Orim's Chant, Fatal Push, Thoughtseize, Spelunking), #197 (Amulet Titan match pilot mana; Titan and Scapeshift unpaid), #198 (removal that skips hexproof, ward, revolt, dies triggers). Fixes are pilot changes: GPU gate, after #154.
- [~] **S3.** Spec (mtg-sim #200), step 1 (#201: `run_bo3` asks the pilots, both list shapes read, moves skipped reported and marked `[!UNVALIDATED]`) and step 2 (#202: `tests/test_sb_plans.py` in CI with a baseline that can only shrink) done; Tom: MERGE on both. Baseline: 193 broken plans in 39 decks, 1,564 card moves that fail. Most failing moves: izzetlootingmcnamara 113, fourcolorcontrol 74, jeskailute 68, jeskaioculus / jeskaicontrol / dimiroculus / dimirexcruciator 66 each. Left: step 3, fix the plans deck by deck (pilot files: GPU gate, after #154).
- [x] **S4.** `sim_bridge.get_kill_distribution` dead APL path (#129). mtg-sim #150.
- [~] **S5.** Split-card handlers found; two made-up handlers removed (#131, mtg-sim #150); handler keys checked against real card names in CI (#158); three more made-up handlers removed (#163: Bloodline Cultivator, Postmaster Pell, Grief (extra)). 14 unknown keys left: 5 are Arena names with aliases, 9 could not be checked offline.
- [~] **S6.** Conditional keywords (#140): Dragon's Rage Channeler, Wildfire Wickerfolk, Warden of the Inner Sky, Bloodghast, Aven Heartstabber done (mtg-sim #186, #187, #192, #194). Kaito no longer blocks (mtg-sim #207, Tom: MERGE; no measurable change, his other planeswalker rules still unmodelled). Dead tokens leave the graveyard at upkeep, combat and cleanup in both engines (mtg-sim #206, Tom: MERGE; 8% of combat deaths in a Standard sample were tokens; #191 stays open for the timing gap). Checked and left: runner upkeep runs after the draw (only Delver's reveal differs, statistically the same); Vehicles attack uncrewed (3 decks). 3 cards still always-on: Keen-Eyed Curator (needs cards-exiled-with tracking), Kaito (a creature only on your turn), Stoic Sphinx (always-on is right on the opponent's turn).
- [x] **S7.** Fatal Push revolt (#118): done in mtg-sim #183. Revolt is set by a sacrificed fetch or a combat death; tokens, exile, bounce and hand-written removals do not set it.
- [ ] **S8.** `dimir_midrange_jermey_match.py` defines `keep` twice. The one that runs is the second (line 300, short: 2-5 lands plus a threat or removal); the first (line 188, the documented rules with manlands and Kaito) is dead. Owner to say which is intended; the change is a pilot file (GPU gate).
- [~] **S9.** (#136) Checked 2026-12-03: the core engine's 15-turn cap is already gone (default 40, pinned by `test_games_play_out`); the only 15 left is the combo-sampler path, where every game ends by turn 6. What remains is pilot work: Goryo's and the 23 decks whose match pilot is over a turn slower than their goldfish (each fix runs the GPU gate).
- [x] **S10.** Passive-opponent checks in CI: no deck may lose to an opponent that does nothing (mtg-sim #161; seven do, recorded), and a deck's match kill turn may not drift from its goldfish kill turn (mtg-sim #164; 44 of 84 are within half a turn, 23 are over a turn slower, 9 over a turn faster). Both are ratchets.

### mtg-meta-analyzer

- [~] **M1.** Label crosswalk (#70 part 2). Measured and proposed in #81 (Modern: 47.7% of deck appearances had a name that exists in the results); owner approved all 15 pairs; applied at the join in #84 (merged). Re-measured on a scratch copy: deck appearances with a name that exists in the results 47.7% -> 89.8%, match seats 74.8% -> 84.5%, and all 12 most-played Modern decks now have real matchup rows. Open: extend to trends, conversion, placement matchups; Standard pairs. **Part 3 (mtg-meta-analyzer #87):** trends, archetype stats, head-to-head, per-deck win rates and conversion use it too. On the real data the trend chart for Broodscale was drawn from 6 of its 1,124 appearances; now 1,120. Standard candidates measured and written up (mtg-meta-analyzer #89): four pairs look safe, the Dimir Aggro / Midrange / Deceit names need your call. **Standard (mtg-meta-analyzer #91, merged):** the four safe pairs are applied; the Dimir names and Mono Green Aggro / Landfall are left unmapped.
- [ ] **M2.** Per-event label instability and the guess share in EV vs Field (#70, remaining).
- [ ] **M3.** Spicerack source fails 70 of 70 attempts (#73, remaining). Scraper: hot zone.
- [ ] **M4.** `source_archetype` column to keep the raw label (#73). Schema: hot zone.
- [ ] **M5.** MTGMelee recency gap live probes (#18). Needs the owner's melee.gg access.
- [~] **M6.** Freshness for guides, scraped matrix and predictions is in the Dashboard chip tooltip (mtg-meta-analyzer #90). Guides sync now runs in the Monday block of the scheduled pipeline as a best-effort step (mtg-meta-analyzer #92, owner-approved; first real run is the next Monday job on the PC, not yet seen). Open: Untapped cookie age (#69).

### claude-harness

- [ ] **H1.** Move optimizer and grinder paired runs out of process (#73, remaining).
- [ ] **H2.** `--parallel` vs sequential gauntlet equivalence on a live run (#54).

---

## Phase 2: calibration and coverage (mtg-sim)

- [~] **C1.** Calibration check in CI (mtg-sim #162): six Pro Tour pairs, mean gap 39.8 points; too far for a band, so it is a ratchet (a gap may shrink, not grow by more than 6). Open: live-results pairs, Modern pairs.
- [~] **C2.** One cause found and fixed (mtg-sim #160): noncreature permanents attacked and blocked as 2/2s, about a third of all attack declarations. Prowess loses 5-6 points per cell. Open: it is still above its real results; re-measure the #134 tables and keep looking. **Second finding (#134 comments):** in Prowess vs Mono-Green Landfall the Landfall deck is what is wrong. It makes one land drop a turn, so its landfall creatures see under one trigger a game (Chocobo 0.9, Harmonizer 0.3) and it plays as sixteen small creatures. Next: Icetill Explorer's extra land drop, fetch lands counting twice, land sequencing, in the Landfall match APL (runs the GPU gate). **Third finding, fixed (mtg-sim #166, #168):** the match loop never ran end-of-turn bookkeeping. Impending permanents (Overlords) kept their time counters forever and never became creatures, and until-end-of-turn pumps never wore off. Now the end step runs in rules order: triggers, the opponent's window, cleanup on both sides. **Landfall plan (order agreed with Tom):** (1) Mightform Harmonizer's doubling must end at end of turn; (2) then the APL change (prototype on branch `wip/landfall-apl-sequencing`: creatures before the land, Escape Tunnel's second landfall, Icetill Explorer's extra land); (3) re-measure. Step 2 alone made one cell better and two worse, so it is not proposed. **Engine half done (2026-11-30, mtg-sim #169, #170, #173, #174, #175):** Harmonizer's doubling ends at cleanup; Fabled Passage costs no life and its basic is tapped under four lands; Escape Tunnel no longer taps for mana; the engine counts land plays per turn (Icetill +1, Azusa +2) and lets lands be played from the graveyard. **The numbers got worse, on purpose:** the Landfall decks were getting mana from Escape Tunnel and Fabled Passage that the cards do not give. Paired seeds, Izzet Prowess game win %: vs Selesnya Landfall 65.8 -> 76.5, vs Mono-Green Landfall 79.2 -> 86.0 (Pro Tour: 37% of matches each). Calibration baseline rewritten; both Landfall decks flagged UNVALIDATED in `mismodeled_matchups.py`. **Left:** the Landfall match APLs do not yet use the second land play, graveyard lands, or play creatures before the land. That change touches `apl/*_match.py`, so it runs the GPU gate; waiting on mtg-sim #154. Also open: holding a fetch instead of cracking it on entry (mtg-sim issue #171). **Update 2026-12-03:** after #177 and #180 the paired numbers are Prowess 72.8% vs Selesnya Landfall and 81.5% vs Mono-Green Landfall. **Izzet Spellementals** was found to lose to every creature deck (mtg-sim issue #176): the engine never applied the graveyard discount on Hearth Elemental and Eddymurk Crab (fixed, #179), and its match pilot inherits the Prowess plan and never casts them. It is flagged UNVALIDATED. **Three pilot changes are written and parked as unsigned branches, waiting on mtg-sim #154 because each runs the GPU gate:** `wip/landfall-seq` (Mono-Green: creatures before lands, every land play, graveyard fetches), `wip/spellementals-apl2` (casts its Elementals in goldfish and match; goldfish kill turn 8.0 -> 6.8, so the goldfish baseline will need rewriting), `wip/selesnya-apl` (removes the pilot's invented landfall effects: a per-land +1/+1 for Badgermole Cub and a second, permanent Harmonizer doubling). With all three applied locally the mean gap to the Pro Tour results goes 42.4 -> 36.0 and Prowess vs Mono-Green 82% -> 72% of games. New issues: #171 (hold a fetch), #176 (Spellementals), #178 (remove three hand-set discounts from pilots so the engine's exception list can go).
- [x] **C3.** Drift check in CI (mtg-sim #156): 35 registry keys whose match APL never names half or more of the deck's core cards are recorded in a baseline that can only shrink; a new one fails CI. `python tests/test_apl_deck_drift.py --report` prints them.
- [~] **C4.** Labelled (mtg-sim #157): eleven archetypes run by another archetype's APL now print `[!MISMODEL BORROWED APL]` in gauntlet output. Open: actually rewrite or re-point them, most-played first (Modern Dimir Midrange, then `dimirexcruciator`, whose own APL never names Doomsday Excruciator). Each rewrite touches `apl/*_match.py`, so it runs the GPU gate.
- [~] **C5.** Banned-card check in CI with a baseline that can only shrink (mtg-sim #151). It found 40 files: 28 Standard, 8 Modern, 4 Pioneer. Also removed Mox Opal and Faithless Looting from the stale Modern override. Open: replace the banned cards with real post-ban lists (needs lists).
- [x] **C6.** 2026-11-30 Banned and Restricted announcement applied (mtg-sim #155): override list updated, nine newly illegal deck files recorded, comments on mtg-sim #138 and TeamResolve #24.
- [!] **C6b.** Owner/team: post-ban lists for `amulet_titan_modern`, `eldrazi_ramp_modern`, `yawgmoth_modern` (Malevolent Rumble), `gruul_broodscale_modern` (deck is gone), and the five Pioneer files; then the Amulet APLs need the Rumble lines replaced. Modern field weights are stale: Broodscale was the most-played deck.
- [ ] **C7.** APLs for the 5 played archetypes with none; replace Modern DB-only stubs for top decks (#138).
- [~] **C8.** Standard field (#138). Measured current shares added as `standard_current` (mtg-sim #208; match seats 2026-09-27 to 11-22): Dimir Midrange 10.4, Mono Green Landfall 8.5, Azorius Control 5.1, Jund Sacrifice 4.9, Orzhov Lifegain 4.8; the Rhythm decks are at zero. `scripts/field_coverage.py` (in CI, report only): dedicated pilot 26.1% of seats, shared pilot 16.6%, no pilot 19.7%, banned cards in the list 10.7%. The default stays the May Pro Tour field on purpose (Tom agreed): too little of the current field can be played to trust a number. Open: pilots and lists for Jund Sacrifice, Orzhov Lifegain, Dimir Uldaros (C7).
- [ ] **C9.** 159 Standard reprints with no auto-handler (#112). Checked 2026-12-03: the only two used in a deck with no handler are Think Twice (one auto-generated list) and Zimone, All-Questioning; low value, left.

---

## Phase 3: architecture

- [~] **A1.** Unify the two engines (#62; owner's decision: `match_engine` is the core). Plan and steps 1-3 are on the issue (engine switch, comparison report, postcombat phase, default blocker). **2026-12-03, mtg-sim #203 (Tom: MERGE):** the core had no upkeep, end or cleanup step, so pumps lasted all game, Mobilize tokens stayed, impending/Vial/Sagas never advanced, revolt never ended, conditional keywords and Treasures did nothing; it now calls the same GameState steps as the runner. Core numbers moved 0-4 points; runner unchanged. **mtg-sim #204 (Tom: MERGE):** on the core 11.5% of attackers and 15% of blockers were noncreature permanents fighting as 2/2s; the engine now drops them and the base pilot uses the runner's rule. Prowess loses 5-6 points per cell on the core (vs Selesnya Landfall 57.0 -> 51.0, Pro Tour 37.1). Also checked and already right on the core: summoning sickness, tapped blockers, 40-turn cap, first/double strike, mana. **Comparison re-run (mtg-sim #205):** same winner in the same seeded game 74.7% -> 81.2%, mean gap per pair 13.9 -> 6.0 points, pairs over 15 points apart 34 -> 8. The largest gaps left are pilot combat hooks only the core calls: Selesnya Landfall's own landfall doubling (65-272 combat damage per game on the core, so its Bo3 numbers are inflated until the parked `wip/selesnya-apl` lands after #154) and Bant Airbending holding attackers back. Left: move the reactive code and the combo sampler onto the core, a goldfish-APL adapter of its own, then flip the drivers one at a time (step 5). New engine fixes go in GameState or in both loops.
- [ ] **A2.** Declarative, non-executable APL schema and interpreter (#124, harness #39).
- [~] **A3.** Session-start protocol rewritten in #99 (merged). #77 PR (owner to merge): `MEMORY.md` and `IMPERFECTIONS.md` are search-only, so they are not split (the snapshot and stress-test scripts parse their layout); DAILY RHYTHM deleted; `load-context.ps1` no longer prints `MEMORY.md`. Open: triage the ~82 OPEN entries in the PC's working copy of `IMPERFECTIONS.md` (close, merge, or convert to issues).
- [x] **A4.** mtg-meta-analyzer `CLAUDE.md` 146 KB -> 46 KB, history in `docs/CHANGELOG.md` (#66 closed). Merged as #82.
- [ ] **A5.** ISO date columns and `ANALYZE` in maintenance (#68 part 2). Schema: hot zone.

---

## Phase 4: performance, hygiene, content

### Performance

- [x] **P1.** Startup (#71): the MTGA log parse (2.2 s) and the scipy import (1.3 s) no longer run while the window is built (mtg-meta-analyzer #85); puzzle boards draw cached card images and download the rest in the background (#86). The replay viewer and board panel do the same (#87).
- [~] **P2.** ML features report unavailable instead of raising; `requirements-ml.txt` added (mtg-meta-analyzer #80). Owner: `python -m pip install --user -r requirements-ml.txt` on the PC. Open: retrain the models after M1.
- [~] **P3.** (#137) mtg-sim #188 removed two hot lookups. **2026-12-03:** a cheaper per-game card copy and a cached mana-cost parse were tried and not shipped: 2x faster in isolation, no measurable difference end to end (CPU time, best of 9, three alternating rounds). No single hot spot is left; timings under about 10% are noise on this machine, so the 6-20% recorded for #188 (wall clock) should be read as unconfirmed. A further gain would be structural (fewer view rebuilds per turn).

### Hygiene

- [x] **Y1.** `tests/test_api.py` repaired (mtg-sim #152); `test_anchor_amulet` now skips when no API key (mtg-sim #244); `jeskai_control_modern.txt` 14-card SB marked `audit:custom_variant` (mtg-sim #245); 18 GitHub Actions pinned to commit SHAs (mtg-sim #246). **#133 closed 2026-12-05.**
- [x] **Y2.** `api/sim_api.py` Bo3 matrix worker repaired and tested (mtg-sim #158): it had been split into two functions and crashed on its first pair.
- [~] **Y3.** The two hardcoded machine paths are gone (claude-harness #97). Open, owner: delete the stale `master` and about 39 merged branches (#74).
- [x] **Y4.** mtg-sim #74: status comment added 2026-12-03 pointing at this file; left open as the home of the merge rule (owner may close).

### TeamResolve site

- [ ] **T1.** Current playbooks for the 9 most-played decks with no guide (#24). Content: needs the team.
- [x] **T2.** `data/modern-meta.json` regenerated and live (TeamResolve #29): 2026-11-01 to 11-29, with a note that these events predate today's bans. The exporter now pools a deck's different stored names (mtg-meta-analyzer #88). Open in #4: nothing regenerates it on a schedule. Design posted on #4 (2026-12-03): the weekly pipeline writes the file into the site checkout, a signed push publishes it; not built. To settle first: the generator drops the hand-written `note`.
- [x] **T3.** Wrong relative JS paths (#2) and the audit tools (#3): both confirmed fixed on main and closed 2026-12-03 (link check runs in CI since TeamResolve #30).
- [~] **T4.** Card names (#14): TeamResolve #27 fixes the Lathiel spelling, gives 55 nickname spans the full card name for the tooltip, and unwraps deck names. Open, needs the team: `Duress, God of the Worthy` and `Dragonheart Escort` are not cards; decklists that do not add up to 60/15 (#12), including the made-up `Bloodline Cultivator` and `Postmaster Pell` in the Yawgmoth list.
- [x] **T5.** Duplicate tooltip removed from 44 playbooks (#13), dead loader removed (#16), Font Awesome pinned with SRI (#20): TeamResolve #25 merged and live.
- [~] **T6.** Owner approved 2026-12-03. Images (#7) done in TeamResolve #37: 40 MB of unused images deleted, background and hero logo as WebP (`images/` 43 MB -> 2.5 MB). Internal files (#8), TeamResolve #38: font demo pages removed, local paths out of `tools/` and `PALETTE_GUIDE.md`. Left for the owner to run locally (a merge would delete his local copies on pull): `git rm -r --cached deck-guide-intake.md graphify-out` and ignore `graphify-out/`. `CLAUDE.md` stays in the root.
- [~] **T7.** Missing image (#6): confirmed present, closed. Navigation (#11) done in TeamResolve #35: playbooks link Home and their format's guides, player pages link Strategies and Playbooks, Team links the journey. Stale content (#9): guide counts fixed and the spring events labelled as played (TeamResolve #36). Current target added (TeamResolve #38): RC LA, Modern, linking the Esper Blink guide on Metafy. Open, needs the team: April 2026 meta shares inside each playbook.
- [x] **T8.** 404 page and generated sitemap are live (TeamResolve #26, #27; `python tools/build_sitemap.py`). Description, Open Graph and canonical tags on all 59 public pages (TeamResolve #28; `python tools/add_head_tags.py`). No robots.txt: it is only read at the host root, and the site is under `/TeamResolve/`. Open: per-deck preview image; accessibility (#15, #19). **2026-12-03:** robots.txt added (#32), contrast (#31, closes #19) and keyboard/touch access (#34, closes #15) done; issues #17, #18, #10 closed.
- [x] **T9.** README, CONTRIBUTING, a link checker and the site's first CI workflow (TeamResolve #30): links, sitemap and head tags are checked on every push. Please read CONTRIBUTING's playbook steps; I wrote them from the files.

### Profile

- [~] **Z1.** Profile README corrected in Zuxas #2 (tests 1,600+, 45 playbooks, "live" removed, bob and council added). **Owner to merge.**

---

## Suggested order

1. S1 (unblocks O1 and all APL work), then S3, S4, S5, S8.
2. C5 and C6 (the ban announcement is today).
3. M1, then C1 and C2.
4. A4 and A3 (cheap, cut every session's cost).
5. P1, P2, Y1, Y2.
6. T2 to T9.
7. A1 and A2 last, each with a written spec.

## New findings

Add here: date, repo, one line, issue number.

- 2026-11-30, mtg-sim: Oracle AI gate fails on existing code, 65 of 99 checks, 68 minutes (#147).
- 2026-11-30, mtg-sim: banned cards are in 40 deck files, not 27: Modern (Phlage, Lotus Field, Grief) and Pioneer (Cori-Steel Cutter) too (#138).
- 2026-11-30, mtg-sim engine, still open: uncrewed Vehicles attack; animated lands are excluded from combat by `is_land()`; Escape Tunnel is an ordinary mana land in the engine; Fabled Passage is charged 1 life per fetch; there is no additional land play anywhere (`land_played` is one boolean); Mightform Harmonizer's doubling is permanent counters.
- 2026-11-30, process: three slips of mine today, all fixed. (1) claude-harness #97 broke that repo's CI and I merged it and two more PRs without looking at the check; fixed in #101. (2) TeamResolve #28 said it shipped a tool that `.gitignore` had silently excluded; shipped in #30. (3) mtg-sim issue #74 says a PR there is merged only when Claude and Tom both say MERGE; I merged today's mtg-sim PRs without Tom. Merges now go through a script that waits for every check, and the engine change (#160) is with Tom for review.
- 2026-11-30, TeamResolve: `.gitignore` hides any file named `add_*.py`, `check_*.py`, `fix_*.py`, `patch_*.py` anywhere in the repo, including `tools/`.
- 2026-11-30, mtg-meta-analyzer: in Standard, the same player on the same day carries the same deck label in `decks` and `matches` only 86 times out of 289. The most-played deck is "Dimir Aggro" in one table and "Dimir Midrange" in the other.
- 2026-11-30, mtg-sim: the default engine (`match_runner`) never calls an APL's `declare_attackers` or `declare_blockers`; it attacks with everything. Only `match_engine` calls them. Part of A1 (#62).
- 2026-11-30, mtg-sim: the passive opponent used for the #136 table was not passive (the default `main_phase2` casts everything castable), so that table's win counts are off.
- 2026-11-30, all repos: the B&R announcement banned the most-played Modern deck (Broodscale). The crosswalk's "Broodscale Combo" row, the Modern field shares and four Modern deck files describe a format that ended today.
- 2026-11-30, harness: the box's `verify_oracle.py` and `ollama_client.py` differ from `main`'s (the diverged line, #76); a gate fix has to be made in both places until that is resolved.
- 2026-11-30, mtg-sim: the Oracle gate gives different verdicts run to run on unchanged code (Amulet of Vigor, Cultivator Colossus passed, then failed). The baseline removes known noise, not variance; the durable fix is checking only cards the diff touches (#147).
- 2026-11-30, rule: say so before triggering anything that runs on the owner's PC (the Oracle gate uses the GPU for about an hour). PRs that touch `apl/*_match.py` trigger it.
- 2026-11-30, mtg-sim: `gen/ban_list.py` listed two cards that were unbanned in 2024 (fixed in #151).

### 2026-12-04 (morning)

- mtg-sim #210 (Tom: MERGE): undefined names fixed (`math` in `attack_ev`; `{T}` in three card specs crashed when Llanowar Elves, Vivi Ornitier or Gene Pollinator resolved); 26 dead duplicate dict keys removed with every dict byte-identical before and after; CI lint now runs ruff F821/F601/F811. #130 closed. Left for the owner in #132: `sultaicontrol` threat model (two different values), `keep` defined twice in his Dimir pilot.
- mtg-sim #209 filed: `sim_bridge` clocks are keyed by name only, so Modern Izzet Prowess and Mono Green Landfall race on their Standard clocks. Not fixed: the Modern clocks need re-measuring first.
- mtg-sim #138 corrected: the three Modern "stub" decks are committed team gauntlet lists in `data/stub_decks.py`, not database-only; they have no sideboard and differ from the April deck files. Which list each key runs is the owner's call.
- mtg-sim #181 (auto-filed test failure) closed: `main` has been green since.
- TeamResolve #39: the Modern tab called RC Los Angeles the "current target"; the event was in October. Card reworded to "latest guide" (my error from #38).

### 2026-12-04 10:38 PT (owner: "approve and continue all; ask Tom when unsure")

Merge of mtg-sim #154, #142, claude-harness #99, Zuxas #2 was tried again after the owner's message and refused again by the permission system. They need the owner's own click. Pilot files stay parked behind #154.

Tom set the order: one leave-the-battlefield path, fetch lands, clocks by format, cost discounts (all pilot files, parked), engine comparison, sideboard plans (parked). Done, each with Tom's MERGE:

- mtg-sim #211: Sultai Control threat model counted from the list (no change in results).
- mtg-sim #212, #215 (#191): `leave_battlefield` replaces 416 hand-written remove/append pairs in `engine/`; tokens cease to exist at once, revolt set on every leave; 11 control-change sites left on purpose.
- mtg-sim #213 (#171): a fetch can be held and cracked later (`play_land(hold_fetch=True)`, `crack_fetch`); fetches never make mana. Exposed and fixed: a fetch that found nothing stayed in play and tapped for any colour every turn (1,085 times in the passive test). Ruby Storm passive baseline 26 -> 25, by hand, Tom approved. No pilot uses the hold yet.
- mtg-sim #214 (#209 closed): `clock_for(name, fmt)`; Modern Izzet Prowess has its own clock (average T5.1, was racing on Standard's T7.0). Marked STALE (pre-ban list). The five drivers that use it were not run end to end (they need the database).
- mtg-sim #216, #217: Enduring Curiosity returns as an enchantment when it dies, and the core now draws for it (each copy triggers, on both engines). Three Dimir lists vs 10 Standard decks: runner 48.1% -> 50.9%, core 43.7% -> 46.8%.
- Engine comparison re-run before #216/#217: unchanged (mean gap 6.0, same winner 81.2%, 8 pairs over 15 points). Not committed; noted on #62. The remaining gap is the Bant Airbending and Selesnya Landfall pilots.

Tom's calls on the open questions: keep the Modern stub lists until post-ban 75s exist (do not swap one stale list for another); keep the live `keep()` in the Dimir pilot until both are compared on real hands.

### 2026-12-04 13:49 PT (owner: "you do it")

The merges went through this time: mtg-sim #154 (relative Oracle gate), Zuxas #2, claude-harness #99. Pilot work is open again. #142 conflicted with main and is closed; its content was rebuilt.

Merged, each with Tom's MERGE and a green Oracle gate:
- mtg-sim #218: Amulet Titan no longer loses to its own Summoner's Pact (cast only when the lands in play pay {2}{G}{G} next upkeep; real colours; tutors Primeval Titan). Modern round robin: Amulet 23.9% -> 35.0%.
- mtg-sim #219: flickering a token raised an error since #212 (my regression); fixed.
- mtg-sim #222 (#195): 19 of 20 free-cast sites in 8 Modern pilots now require the real cost. The Solitude hardcast in the Jeskai Blink pilot is left on purpose: the gate's model returns an empty answer for Solitude in that file every run (mtg-sim #221).
- mtg-sim #223: Selesnya Landfall pilot no longer applies its own landfall (permanent power doubling, a landfall for Badgermole Cub). Engine gap for its pairs: 28.5 -> 2.0 vs Bant Airbending, 18.0 -> 3.0 vs Mono Green Landfall.

Open:
- mtg-sim #227 (replaces #224, #225, #226), merged 2026-12-04: Mono Green Landfall casts creatures before its lands and plays every land the turn allows. Escape Tunnel's second ability is modelled (`GameState.escape_tunnel_unblockable`, ends at cleanup); the pilot uses it only when lethal, otherwise fetches. The core engine no longer lets an unblockable attacker be blocked.
- mtg-sim #228, merged 2026-12-04: Izzet Spellementals casts Hearth Elemental and Eddymurk Crab. Calibration mean gap 42.7 -> 35.6; Spellementals vs Mono-Green Landfall 1.6% -> 33.1% (Pro Tour 39.5%). Both decks stay UNVALIDATED; Prowess vs Spellementals is still 86.8% against 44.6%.
- claude-harness #130 and #132, merged 2026-12-04: the Oracle verifier prompt separates a pilot's strategic choice from a rules violation or missing mechanic (the gate failed mtg-sim #225 and #226 on "only when lethal"), and the APL context now shrinks to fit the model's window (Solitude in the Jeskai Blink pilot sent 36,000 characters and got an empty answer every run, mtg-sim #221). **Owner step, blocks two things below:** pull the harness checkout the gate runner uses, then run `python scripts/verify_oracle.py --selfcheck` once with Ollama up.
- mtg-sim #229, merged 2026-12-04 (closes #178): pilots no longer write cost discounts onto the mana pool; the engine's exception list is gone. Calibration mean gap 35.6 -> 35.1.
- mtg-sim #230, merged 2026-12-04: the Oracle gate also verifies any changed pilot file that a match pilot imports from, so a thin delegate cannot carry its card logic past the gate.
- 2026-12-05: the owner step is no longer needed. mtg-sim #232 makes the gate check out claude-harness at a pinned commit and verify against the pull request's own engine (base side in a worktree of the base commit); it no longer reads the working harness checkout on the PC, which is on an old branch with local edits. To take a newer verifier, change the SHA in `ci.yml`. claude-harness #134 added `SIM_ROOT`.
- mtg-sim #233, merged 2026-12-05 (closes #221, #195): Solitude hardcast pays its cost; the last free-cast site. Solitude got a verifier verdict for the first time.
- 2026-12-05 (gate repeatability, Tom's B then option 2): the Oracle gate flagged a different Amulet card each run because the verifier's per-card verdict flips. Fixed in order: claude-harness #136 (`--cards` filter), mtg-sim #237 (re-check a flagged card three times; FAIL only if it regresses every pass; a flip is INCONCLUSIVE, which blocks for a human and never auto-passes), claude-harness #137 + mtg-sim #240 (judge a pilot's `RESOLVED_HERE` cards against the pilot, not the engine handler). mtg-sim #239 is the triage of the ~23 standing Amulet verifier failures (fixed / real defect / false positive / deck-scoped simplification); the one real defect is the Titan/Scapeshift ramp proxied as flex mana, which folds into #231.
- mtg-sim #241, **merged 2026-12-05** (closes #197): Amulet Titan is one pilot (the match runner drives the goldfish pilot), cards resolve once (`resolved_by_pilot`), the Pact is paid for, zone lists change in place, and `SAGA` joins `RESOLVED_HERE`. Merged by the owner on the gate result: three full runs showed 0 reproducible discrepancies; the red was INCONCLUSIVE noise from the file's ~23 standing simplifications (#239), which each verifier fix only shifts. Deck stays UNVALIDATED.
- Amulet numbers: goldfish ~97% at turn 7.0; vs a passive opponent 199/200, kill turn 7.3 (old pilot 11.3). Round robin n=60: 48% vs Boros Energy, 47% Eldrazi Tron, 67% Jeskai Blink, 90% Dimir Midrange. Flagged UNVALIDATED. Follow-ups: #231 (engine-owned resolution), #239 (standing-failure triage).
- Closed 2026-12-04: mtg-sim #171 (hold a fetch), #132 (duplicate keys), #176 (Spellementals), #178.
- Not started, and why: the 193 broken sideboard plans (mtg-sim #128). The engine already applies the part of a plan that is possible and reports the rest, so trimming the plans changes no result; writing real plans is deck strategy for 39 decks and each file runs the gate.
- The gate is noisy: three of four pilot PRs needed their one re-run because the model answered differently on code the PR did not change. Each run is about 25 minutes of the owner's GPU for a multi-file PR.
- Not started: the 193 broken sideboard plans, #196 (wrong targets), #197 (Amulet mana), #198 (hand-resolved removal), #178 (hand-set discounts), pilots using `hold_fetch`.

