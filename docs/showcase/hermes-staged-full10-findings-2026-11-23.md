# Full staged run 10 on Hermes 8B, Clerk on (2026-11-23)

Build 8ef2339 (the four fix sets from run 9 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Graded by the stage agents under the save-decides rules (CLAUDE.md, "Staged-run grading").
Run 9: hermes-staged-full9-findings-2026-11-23.md.

## Verdicts

| Stage | Result | Run 9 | The failure |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | passed | passed | |
| fighting | failed | passed | T48: "I turn and run from Master 1 ... away from the fight" was resolved as an attack |
| items | passed | failed | |
| map | passed | failed | |
| skills | passed | passed | |
| factions | passed | passed | |
| magic | passed | passed | |
| persist | passed | passed | |

Nine of ten. 49 `SAVE:` notes and 86 `PROSE:` notes. The note count is not falling: about 54, 61,
43, 49 over the last four runs. Each round's classes mostly do not come back; new ones of the same
size take their place. The bar (ten passes, at most five `SAVE:` notes) is not in reach by this
loop alone.

## What the run-9 fixes changed (seen live)

- Items passed: all 14 pack changes followed an item act in the player's line.
- Map passed: all 10 travel turns moved as asked, no overshoot, no place from a person's op.
- No crowd rows from background plurals; no named person faded while present.
- A job offered and priced was filed and paid at the said sum on hand-in (factions T19).

## `SAVE:` notes by class

### Fights and checks
- The failure: a line that runs from a foe named by code read as an attack (fighting T48).
- A health loss from the model's die for a cut the prose gave to someone else (fighting T47).
- A buy line ran a craft check and granted Craft, twice (persist T3, T4). A polite question rolled
  persuasion and named the wrong person (relationships T5). A harmless flame read as a blow first
  (magic T2).
- Dice rows for things the engine dropped: xp in an opening, an item count with items off
  (settings, people T5).
- Swallowed errors: player_resources.py:88 and quest_parser.py:1266 (TypeError), turn_dsl `_amount`
  on band words.

### Places and people
- A punch inside the market moved the player to a new "Outside Cinderford Market" from the prose
  (fighting T20), open since run 9.
- A person followed the player's move with no cause (map T19 Rolf; persist T10 Sarra through
  `_move_cast_here`).
- One person as two rows: a told name made "Elric" beside Master 1 (fighting T37); a second
  description made "Fellow 1" (fighting T22); "Figure 1" and "Man 1" (map T17); "Randolph" beside
  two bandits (skills T18); "Quentin Heddle NPC" (items T23); Aldric filed as "Stranger 1"
  (fighting T5).
- Roles: a scribe and a cooper filed as "passerby" (relationships T1, T5); role "with" (skills T6);
  "expert on all things furred" from a line to someone else, which also raised his affinity
  (items T16); stablehand and carter for an old woman weighing produce and an old man (settings).
- Codes in a stored description, "L2 [[R2]]" (settings); a talk row starting "QUOTE" (people T1);
  an event row "GM note" (people T5); new people at health 0 for a turn (magic T9).
- An absent person's attitude rewritten (persist T10); a person filed whom the prose did not show
  (magic T9); places "Velvet" beside "Velvet Stag Tannery" and "Fellow 1's General Store"
  (fighting).

### Jobs
- From a remark or sales chatter: "commend Godfrey's honesty" (relationships T7), "Fur Salesman"
  (items T38).
- A job retitled by retellings, "nursemaid" then "extra hand" (fighting T36, T48); a finished step
  added as a new step and the old one renumbered (factions T16).
- The reward filed (28800) differs from the pay said (twenty silver), though the said sum was paid
  (factions T6). A job's pay also filed as a trade offer (magic T4). An offered job with no row
  until accepted (persist T1). Lines asking for work read as the guild-hall direction question
  (factions T4, T5).

### Items and the Clerk
- A buy refused as stock unknown while the same line's take was applied: the pouch came free
  (factions T10).
- Asking what a merchant would pay sold the pelt at once (items T43); his refusal "3 gold? I can't
  afford that" filed as a buy offer at 3 gold (items T44).
- Names: mittens stored as "fine set" and then not wearable, a gift stored as "pair" and
  journalled "Bought pair x1 for no copper" (items T7, T14, T21); a price filed under "strong
  traveler such" (factions T7); a holding "drawstring bag filled" for an absent person
  (factions T15).
- Lighting a lantern on a post put it in the pack (persist T5).

## `PROSE:` notes (not counted)
As before: misses, refusals and failed checks narrated as done, scenes told where the save is not,
codes and engine words in prose, the player given unsaid lines.

## Fixes
Opus fix sets (tests/test_staged_full10_*_2026_11_23.py); see CHANGELOG.md. Not checked live until
the next run.
