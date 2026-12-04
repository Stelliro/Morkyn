# Full staged run 11 on Hermes 8B, Clerk on (2026-11-23)

Build b3188c3 (the four fix sets from run 10 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Graded by the stage agents under the save-decides rules (CLAUDE.md, "Staged-run grading").
Run 10: hermes-staged-full10-findings-2026-11-23.md. Written up on 2026-12-05; no fixes started.

## Verdicts

| Stage | Result | Run 10 | The failure |
|---|---|---|---|
| settings | passed | passed | |
| people | failed | passed | T2: a stored role cut from "fencing teacher" to "fencing"; T1: "neutral attitude" filed as a known fact |
| relationships | passed | passed | |
| fighting | passed | failed | |
| items | failed | passed | T4: one hand-over of one stick of sealing wax wrote two pack rows |
| map | passed | passed | |
| skills | passed | passed | |
| factions | passed | passed | |
| magic | passed | passed | |
| persist | passed | passed | |

Eight of ten. 41 `SAVE:` notes and 80 `PROSE:` notes. Five runs: about 54, 61, 43, 49, 41 notes.

## What the run-10 fixes changed (seen live)

- Fighting passed: five fights, four kinds of ending, a flight that ended the fight by quiet
  timeout and rolled no blow.
- Chatter jobs in the relationships stage were all refused (`offer_not_put_to_player`).
- No person filed as two rows from a told name or a second description.

## `SAVE:` notes by class

### People
- The two failures above. A role cut at a hyphen, "lock-" (factions opening). A summary that glues
  a placeholder to a fragment (people T2).
- Counts from words that are not people: "five scowls" (fighting T24), "three catches sight of
  you" (items T14), "Four patrons glance at you" (items T28). A second row "Alditha 1" for a named
  person (fighting T17). An innkeeper the prose does not show (map T11).
- Rows that leave the roster and return only when addressed (fighting T5). A person named in the
  opening with no row (people). A bandit who left still filed (skills T16).
- Two people who speak not listed as present; a talk row on the wrong person (people T1).

### Jobs
- Still filed from the player's own offer of help, a scolding, advice and a shouted aside
  (fighting T4, T40, T46; items T34). A second job filed on accepting the first (magic T5).
- A thank-you set a job to declined (skills T8); done work left it offered (skills T5); a pack
  look completed a step (items T50). A reward filed with no pay named, then not corrected when "a
  silver piece" was said (persist T2, T7).

### Items and the Clerk
- The failure above. A gift in the prose not granted (skills T6). "inn", "crates" and "snort of
  derision" filed as things (skills T18, factions T15, persist T8). A quoted price filed as a gift
  (map T3). A knife stored as clothing (persist T4).

### Checks, places and dice
- Picking wax off the ground rolled lockpicking (items T48); a walk rolled arcana and granted it
  (persist T10); a skill granted in an opening (settings). Dice rows for refused gains (magic).
- Energy spent on a blow with fighting off on one turn and not another (relationships T8, T14).
- Places from prose the player did not enter: "The Market" inside the market, a scribe's office, a
  second outside row (fighting T35, items T24, skills T10). A map marker from a tavern's name
  (persist T7).

## Fixes
None started.
