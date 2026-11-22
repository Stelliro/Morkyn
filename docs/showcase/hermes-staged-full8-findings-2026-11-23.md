# Full staged run 8 on Hermes 8B, Clerk on (2026-11-23)

Build 2273d1d (the four fix sets from run 7 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Graded by the stage agents under the save-decides rules (CLAUDE.md, "Staged-run grading").
Run 7: hermes-staged-full7-findings-2026-11-23.md.

## Verdicts

| Stage | Result | Run 7 | The failure |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | passed | passed | |
| fighting | failed | failed | T12: the model's "HP -2" took the player 20 to 18 with no harm in the prose and no blow on record |
| items | passed | passed | |
| map | passed | failed | |
| skills | passed | failed | |
| factions | passed | passed | |
| magic | passed | passed | |
| persist | passed | passed | |

Nine of ten, the best run so far. 61 `SAVE:` notes and 69 `PROSE:` notes, so not clean (the bar
is ten passes and at most five `SAVE:` notes). The note count did not fall (run 7: about 54).

## What the run-7 fixes changed (seen live)

- Map passed: all 10 travel turns moved the stored position as asked, all 10 others left it.
  A model MOVE on a line with no travel was dropped (map T11).
- Skills passed: ten checks over six skills, no skill made from a zero gain; four attack checks
  that earned nothing granted nothing.
- Fighting: no heal mid-fight. The same reply's "GOLD -3" was voided; the health loss beside it
  was not (the one failure).
- Finds the narrator pocketed for the player were refused (fighting T26, T27; skills T10).
- With energy 0 a blow was not rolled and cost nothing (fighting T31-T33).

## `SAVE:` notes by class

### Health, checks and standing
- The fighting failure: a health loss from the model's die with no cause (fighting T12).
- A plain or polite question scored "rude", affinity -3 (items T17, T33; factions T2; persist T2).
- Standing quietly rolled stealth (relationships T10); "I keep my guard up" granted Defense
  (persist T7); a bystander went helpful to opposed when someone else was struck (magic T11).
- A punch with fighting off moved no relationship value (relationships T9); trust written with no
  relationship row (relationships T5); eight hours' sleep beside a hostile foe, fight still on
  (fighting T17).

### Moves and places
- A line with no travel walked the token 4 tiles toward town after a place change was undone
  (skills T9; magic T14, which also ended the fight and filed a place).
- A person refiled to the town row while talking to the player (factions T13 Juetta, persist T4
  Crider, who then gave a job from there); a shopkeeper followed the player out by code travel
  (map T17).
- Places from talk or prose the player never stood in, with no parent: "Cinderford" beside
  "Cinderford Market" (people T1), "The Bridge" (factions T4), "Outside Stookworth, along the
  road", "The Old Oak", "the gates of Stookworth" (map T12, T13, T19), a duplicate gate
  (magic T4).
- The journal said "server moved the player" for a walk that was refused (skills T19).

### People
- Filed from the model's ops, not the prose: Madoc the tinker (persist T3); the op's "Hubert
  Thatcher" where the prose said "Simon Dimmock", and an alias on the wrong person
  (relationships T2).
- A child playing a dragon filed as "Dragon 1" (relationships T13); one pair of travellers given
  a third row (skills T17); a second bandit row for the same bandit, who had left in the prose
  (skills T14, T19).
- Role rewritten: "eel fisher here" (factions T1), "porter" to "Porter" and back (fighting T20).
- People met on a road the player's walk did not reach were filed at the old place (factions T13).
- The talk target stayed on another person when the line addressed someone by name (persist T7).

### Jobs
- A job filed with pay when none was offered or named: unloading (fighting T8), helping with
  crates (skills T3), "Task not named" (magic T4), the player's own persuasion attempt filed as a
  job from the person persuaded (persist T10).
- "I accept the job" took a different job than the one being discussed; the discussed one never
  got a row (factions T7). A player's offer of work retitled an existing job (fighting T44).
- Pay handed over "in advance" in the prose moved no coin and filed nothing owed (factions T7).
- A job the player did to a person's face stayed open (factions T12).

### Items and the Clerk
- Take-back refused on singular against plural: "the wooden peg" against "wooden pegs" (items T43).
- "Put my boots back on" filed as a plain use, again (items T14). One drink used up the whole
  waterskin (map T9).
- Offers filed from talk that was not an offer: a price just paid restated (items T9), "pegs cost
  me five copper" (items T34), a toll (factions T20, item "river guild pay a"), a price question
  filed as a free gift (magic T6), "a taste" as a thing held by the wrong person (items T44), an
  unasked cup (items T16).
- A blanket bought for 6 silver sold back for 20 at the model's quote (items T41-T42). A 5 silver
  bid countered at 60 gold (magic T7).
- The find reader filed "based" as an item from the model's "Based on the given text, there are
  no explicit items" (magic T4).
- A searched-for branch refused, then filed as the place's holding in the same turn, so the take
  only worked when repeated (skills T15; magic T10, where the journal said it was kept).
- A gift given was handed straight back by the scene's take read (persist T10).
- A price filed under the wrong item (map T5); one quote counted twice (factions T8).

## `PROSE:` notes (not counted)
Blocked blows, misses and failed checks narrated as successes; refused takes and buys shown as
done; pack looks inventing contents; scenes told somewhere the save is not; codes and engine
lines in prose ("SUMMARY: / SCENE: / GOAL:", "[[ATTACK|]] [[CONCEAL|]]", "NPCs"); the player
given unsaid lines; one person given another's role or surname.

## Fixes
Opus fix sets (tests/test_staged_full8_*_2026_11_23.py); see CHANGELOG.md. Not checked live until
the next run.
