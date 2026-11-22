# Full staged run 7 on Hermes 8B, Clerk on (2026-11-23)

Build e49691e (the four fix sets from run 6 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

First run graded by the stage agents under the save-decides rules (CLAUDE.md, "Staged-run
grading"): a stage fails when broken, when its own pass line is not met, or on a save fault in its
own system; other faults are `SAVE:` and `PROSE:` notes. Run 6: hermes-staged-full6-findings-2026-11-23.md.

## Verdicts

| Stage | Result | Run 6 (regraded) | The failure |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | passed | failed | |
| fighting | failed | failed | T21: the model's health die healed the player 13 to 20 mid-fight with no cause |
| items | passed | failed | |
| map | failed | passed | T12: a run west also put the player in an inn the kept prose never reaches |
| skills | failed | passed | T5, T12: a skill op with no gain minted Cooking and Deception at rank 1 |
| factions | passed | failed | |
| magic | passed | passed | |
| persist | passed | passed | |

Seven of ten, three narrow failures. About 54 `SAVE:` notes and 74 `PROSE:` notes, so not clean
(the bar is ten passes and at most five `SAVE:` notes).

## What the run-6 fixes changed (seen live)

- Items passed: the pack changed on 11 turns, each from an item act in the line; a hand-over, a
  buy at the spoken price (2 copper, 2 silver) and gives all settled.
- Relationships passed: an insult lowered trust, an apology raised it, kind lines raised
  affinity 0 to 15; every change had an engine write and a line behind it.
- Factions passed: a job accepted by its code, a honey price quoted, filed and paid.
- A person the ops named and the prose never showed was not filed (people T5).
- A merge no longer orphaned a code; a punch with fighting off cost a plain act.

## `SAVE:` notes by class

### Moves the line did not ask for
- A town walk or town entry on a line with no travel: studying cobbles (skills T1), a climb inside
  a stable (magic T9), a greeting (persist T1, "Travel action with no MOVE op ... (town_walk)").
- A step into bracken became a town street (skills T10, where_ended "repaired").
- One stretch of road walked 4 tiles (factions T14).

### People and places filed wrongly
- A person talking to the player was refiled to another place mid-talk, so later lines found them
  absent: items T16, relationships T13, fighting T47 (a blow not rolled, energy still spent).
- A duplicate place with a code in its name, "Cinderford Market L1" (fighting T27); a place from
  a possessive, "Idony's Stable" (relationships T9).
- People filed from prose that is not here or not now: an inn's staff from a move that was
  dropped (map T20), riders who passed "yesterday" (skills T20), the same five merchants twice
  (skills T1), a passing mention (fighting T32).
- A given name made a new row instead of naming the numbered person (map T2 "Elara"); "Outer 1"
  from "the outer gate" (map T18).
- Roles and attitudes overwritten from one scene: "angry merchant" (fighting T30), scholar to
  shopkeeper (map T20), "tired" (relationships T15), "grateful" for a refused gift (items T44).
- A row gone and revived (fighting T35-T47); a health fill on an unstruck person (map T10).

### Jobs
- A job the player took got no row (magic T5, T7: payout_refused unknown_quest). A real offer was
  refused because its pay was filed as a trade offer, making the giver "trading this turn"
  (persist T3); the wage filed as "buy packages" (factions T3).
- A toll demand filed as a job worth the player's whole purse (skills T15). A duplicate job on
  accepting (factions T3). A job from chatter, accepted by words about something else (items T19,
  T39). A job filed in the opening scene (people).

### Items and the Clerk
- A thing just bought or taken was also filed as the seller's holding with a zero-price gift
  offer (map T6, factions T7, items T39, T41).
- Finds from lines that did not search: "amber gold" honey filed as 8 gold coin (factions T8),
  "milestone", "roadside", the pack look's invented contents (map T9, magic T15, items T50).
- A countered price paid in full but charged at the stated 300 (persist T4); asking to be given
  job letters settled as a purchase (persist T5); a lantern at a stated price refused as stock
  unknown and countered at ten times the bid (magic T8).
- Acts missed: "I drink the cup of water" dropped by the ask (items T6), "put my boots back on"
  (items T26), "use it up" (items T40).

### Checks, skills, standing
- Sleeping on a bench rolled a craft check and granted Craft (fighting T44). A sneak line rolled
  nothing (skills T10). A harmless flame rolled an opposed performance check (magic T2).
- Taking a job was read as rude (magic T7). Trust rose while affinity fell to -87 (persist).
- Setup: a coin-rate ask answered in prose and eight swallowed TypeErrors in currency.clamp_rate.

## `PROSE:` notes (not counted)
Blocked blows and failed checks narrated as successes, pack looks inventing contents, codes
beside names, "SUMMARY: / SCENE: / GOAL:" once (factions T17), "The leather boots is in your
hand" for a wear act, the player given unsaid lines, prose elsewhere after code travel.

## Fixes
Four Opus fix sets (tests/test_staged_full7_*_2026_11_23.py); see CHANGELOG.md. Not checked live
until the next run.
