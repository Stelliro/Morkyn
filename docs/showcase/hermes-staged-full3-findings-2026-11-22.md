# Full staged run 3 on Hermes 8B, Clerk on (2026-11-22)

Build e35dfa4 (the four fix sets from run 2 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Run 2 on build 700e7e6: hermes-staged-full2-findings-2026-11-22.md.

## Verdicts

| Stage | Result | Run 2 | What is left |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | passed | passed | with fighting off a punch still rolled a check and cost energy |
| fighting | failed | failed | its four pass conditions were met; prose contradicts the engine |
| items | failed | failed | buying, wearing, setting down |
| map | failed | failed | prose and position disagree on five turns |
| skills | failed | failed | skills themselves fine; two item faults, one unasked walk |
| factions | failed | failed | job filed, done and paid; quoted price never filed |
| magic | failed | failed | casting and meditation fine; job sum, buying, unasked moves |
| persist | failed | failed | one table (trade_offers) lost on a fresh data folder |

## What the run-2 fixes changed (seen live)

- Attack lines ran as attacks; a fight ended with a foe beaten (fighting T30) for the first time in
  these runs. Witnesses recorded "beat down", not "killed".
- The energy gate was even; sleep restored energy. The "too spent" line was inserted.
- Items off: the pack and purse held through four take attempts and the Clerk said nothing.
- No bystander was hit. No made-up debt took coin. Meditation restored mana.
- A job was filed, completed and paid by code (factions Q1).
- Dice rolls, people, the live fight, items, map position, quest and mana survived a reload.
- The typed walk no longer follows the model's walk op alone (map T10 noted `map_walk_unasked`).

## Fault families left

### Engine line beside contradicting prose
- A blocked blow: the model's landed punch stayed beside "You are too spent to land a blow"
  (fighting T16, T17, T18, T25). A miss beside a landed blow (map T11; fighting T10, T15).
- A man at health 0 kept glaring and shouting, and blows at him still resolved (fighting T31-T37).
- A yield did not end the fight (fighting T43, magic T13).
- A hook rolled as ranged, an elbow added a vehicles check, a road watch rolled persuasion
  (fighting T11, T12; factions T12).
- "punch him ... in the face" found no target (items T24).
- Codes in prose: "[[H]] @H", an echoed "@A", "[[I1]]!a worn item"; a clock line (magic T14).

### Buying from a seller
- A stated price is not filed as an offer (factions T8, magic T5, items T10), so the buy is refused
  (factions T9, magic T6; skills T6, magic T9, persist T2) while the prose shows the purchase.
- Or it settles wrong: "Bought weapon x1 ... for no copper" (factions T10); a paid take with no
  coin (map T6); a price question granted a knife (items T37).
- Eating from the pack still granted a second loaf (items T8). Putting boots or a shirt back on,
  and setting a knife down, did not follow (items T16, T17, T41; skills T17).
- Junk in item names ("small loaf elias lacey", "item's name small belt knife").

### Map and movement
- Unasked moves through other paths: prose direction (skills T10), town walk (magic T7), venue
  shown (items T11, T32), a street walk leaving town (magic T14).
- "Walk on" moved nothing while the prose walked (map T10).
- The pull into town over-reached from 7 tiles out (map T13).
- Code travel inside a town left the town position on the old plot (map T16, T20).
- One "Outside <town>" row for every side: people left east were present on the west road (T18).
- Junk places "Gage's Shop kind: general store", "Not".

### People, jobs, save
- One person, many rows: Gravedigger 1 answered as four named gravediggers; Merchant 3 became
  Hugh; Man 1 became Abner Gage; "- Elias Lacey" beside Elias Lacey. A faded person's code reused.
- A job's reward filed as 94300 units against "a copper each way" (magic T4); meditation filed as
  a job step (magic T15); pay shown before hand-in (factions T16).
- trade_offers is not created on a fresh data folder, so the slot's row is skipped on restore.
- The narrator wrote the player in third person and paid for them (fighting T44, T49).

## Fixes
Four Opus fix sets (tests/test_staged_full3_*_2026_11_22.py); see CHANGELOG.md. Not checked live
until the next run.
