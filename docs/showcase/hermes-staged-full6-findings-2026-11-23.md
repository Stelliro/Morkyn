# Full staged run 6 on Hermes 8B, Clerk on (2026-11-23)

Build f0ad722 (the four fix sets from run 5 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10.5 s.

Run 5 on build 061aade: hermes-staged-full5-findings-2026-11-23.md.

## Verdicts

The stage agents graded this run the old way (any fault fails). The "regraded" column applies the
grading rules Stell set on 2026-11-23 (CLAUDE.md, "Staged-run grading"): broken, the stage's own
pass line, or a save fault in the stage's own system; the regrade is the lead's own reading of
the agents' reports.

| Stage | Agent | Regraded | Why |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | failed | failed | a line to Edwina moved Millicent's trust; Edwina's never moved |
| fighting | failed | failed | pass line met; a named foe's row was merged away, two blows ran nothing and cost energy |
| items | failed | failed | hand-overs refused, quoted prices not settled, a free whetstone |
| map | failed | passed | the save moved right every turn; prose stayed at the gate once |
| skills | passed | passed | three skills learned by doing |
| factions | failed | failed | the quote filed under a bystander; the loaf bought for no coin |
| magic | failed | passed | mana and casting right; its faults are other systems' |
| persist | passed | passed | |

Six of ten by the new rules, with well over five `SAVE:` notes, so not clean.

## What the run-5 fixes changed (seen live)

- Skills passed for the first time.
- With fighting off no health was lost on a punch (relationships T14).
- People left on open ground stayed behind when the player walked on (magic T14, the move itself
  was a fault).
- An eight-hour sleep "to mend" restored health (fighting T41), though a craft check also rolled.
- The new job question did not stop jobs from chatter (see below).

## Fault families left

### Buying and hand-overs (fails items and factions)
- A thing handed over in the prose is cut or refused: "He tosses a small whetstone into your
  hands" cut as gain_refused, then "Nothing here is a whetstone" (items T4-T5); an apple handed
  over, the take refused (T8-T9).
- A price question settled a gift offer, granting the apple (items T11).
- Quotes filed under the wrong name or person: items "beauty" (items T11) and "own" (magic T6);
  a bystander as the seller (factions T6-T7); or not filed at all (items T26).
- A bid at the quoted price is countered at a reference price a hundred times higher (items T13,
  T34; magic T7; map T5).
- A buy bound to a zero-price gift offer beside the quoted one (factions T9). One line, two buys:
  "simple waterskin" and "waterskin", 4 gold for a 2 gold thing (map T15).
- "Pick the whetstone back up" granted one never held (items T31); "I use the whetstone" used
  the worn boots (items T29).
- Finds: a person filed as the item "drover", "floorboards", "stonework", "thatch roofs"
  (factions T2, T12; magic T8); a place holding left after the thing was bought (magic T9).

### People and who a line is to (fails relationships and fighting)
- A check ran against the wrong person: a line to Edwina moved Millicent's trust (relationships
  T9); a line tagged @A went to row B (items T3). Four turns with Edwina, an insult and an apology
  among them, moved nothing (relationships T9-T12).
- A named person was merged into "Merchant 1" and deleted, so his code belonged to no one and two
  typed blows at it ran nothing (fighting T2, T8, T9).
- A guard followed the player into a shop and answered as its keeper (map T3-T4). The prose named
  B at the gate; a new "Figure 1" was filed (map T6).
- A row filed for someone not in the kept narration (factions T11; relationships T3). A role
  rewritten to "( lamplighter Gage's Shop )" (map T5).

### Jobs and the journal
- Jobs from chatter, a threat or the player's own purchase: fighting T5 (48900 owed), map T5
  ("Sell waterskin"), map T9 (two jobs from a bandit's threats).
- A job went active with no accepting line (factions T3; fighting T33).
- Journal facts nobody narrated or the engine refused: "arrested by a Toll Warden" (factions
  T19), "Find a good carpenter" (relationships T3), "Acquired a waterskin ... for 2 gold" (map
  T5), "You took Theobald's coin purse and knife" (fighting T31), coins taken (magic T11). An
  events row titled "title" (magic T14).

### Moves, energy, engine text
- A stand-down line walked the player 4 tiles (magic T14). "I walk out through the town gate"
  put the player back in the inn (factions T15).
- Blows that ran nothing still cost energy (fighting T8; relationships T14 with fighting off).
- Engine text in prose: rule text "it goes wrong or falls short: the work is not done" (fighting
  T13, T41); "There are still 9 cells of open road" (map T12); "SUMMARY: / SCENE: / GOAL:" (magic
  T12); a code fence and assistant meta text (relationships T10); literal "\n" (relationships
  T8); "@Q1 is done" (factions T3); "handing over -2 gold" (map T15); a made-up health line
  (fighting T45).
- Prose only: blocked blows narrated as landing (fighting T16-T18), a man at 0 health still
  acting (fighting T29-T36), pack looks listing things not held, failed checks narrated as
  successes.

## Not exercised
- The death rule; faction standing.

## Fixes
Four Opus fix sets (tests/test_staged_full6_*_2026_11_23.py); see CHANGELOG.md. Not checked live
until the next run.
