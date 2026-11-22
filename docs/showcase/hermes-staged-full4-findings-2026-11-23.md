# Full staged run 4 on Hermes 8B, Clerk on (2026-11-23)

Build 573f3a7 (the four fix sets from run 3 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Run 3 on build e35dfa4: hermes-staged-full3-findings-2026-11-22.md.

## Verdicts

| Stage | Result | Run 3 | What is left |
|---|---|---|---|
| settings | passed | passed | |
| people | failed | passed | the target left the person addressed for a newcomer (T5) |
| relationships | passed | passed | engine text in prose once (T6) |
| fighting | passed | failed | first pass: a foe beaten, a yield ended a fight |
| items | failed | failed | model item ops outside the Clerk; a hand-over not granted |
| map | failed | failed | an unasked walk on a punch line; walking west re-entered the town |
| skills | failed | failed | no skill was learned in 9 checks; a mend line deleted the shirt |
| factions | failed | failed | job and price beats worked; a job paid for a package never held |
| magic | failed | failed | casting fine; a buy at the quoted price refused, then granted free |
| persist | passed | failed | first pass: every carried table matched after the reload |

The people stage passed in runs 2 and 3; the players' lines differ each run, so one failure is not
proof of a regression. It was not compared turn by turn.

## What the run-3 fixes changed (seen live)

- Fighting passed: fight 1 ended with the foe at 0 health (T25), fight 2 ended on a yield (T39).
- Persist passed: trade_offers and every other carried table came back row for row; the open fight
  continued after the reload and closed.
- A quoted price was filed and bought at (factions: the 12-silver blade). A job was filed, done
  and paid.
- Take, eat, drop, pick up, give, wear, buy and pay each matched prose and state at least once in
  the items stage.

## Fault families left

### Item ops outside the Clerk
- The model's own inventory op was applied with no Clerk request: a price question added birdseed
  (items T9), a haggle added a second (T34), a mend line took the shirt to quantity 0 (skills T17),
  keys the narrator picked up for the player were filed (magic T12), a countered offer still
  granted the tankard with no coin (magic T11).
- A hand-over shown in the prose was not granted (items T28). Dropping things never held was
  narrated as done with no refusal (items T31, T43).
- A quote not filed (map T5, so T6 was countered at 2 gold beside prose that paid six silver), or
  filed under the wrong seller (factions T9). A buy refused although the seller had just offered
  it (magic T6, T10).
- One purchase granted two waterskins: a take from a duplicate place holding and the buy (map T15).
- Wearing was ignored (factions T11, skills T20).
- A job step completed and the job paid for a package the Clerk had refused to hand over
  (factions T6, T8).
- Junk names: an item "find", holdings "solid", "hooded rider", "sharp angles", "gift", an offer
  for "fair" (skills T6, T12; map T17; items T34).
- Loose scenery (pebbles, berries) refused or filed as place holdings (skills T8, T16). Held for
  Stell's answer.

### Map and movement
- A punch line walked the marker 4 tiles toward town because the prose said "You stand outside
  Stookworth" (map T10, `_into_town_of_place`); the same on a line with no direction (factions T16).
- "I keep walking west along the road" from outside the west gate put the player back in the town
  (map T19).
- A climb moved the player into the town (skills T1, magic T7).
- A place row named "MOVE to L2 Hungry Fiddle Chandlery", made from op text, and the player moved
  into it (items T42).
- Code travel stored the right place while the prose was elsewhere (map T14, T20). Prose only.

### People and talk
- The conversation target switched to a newcomer nobody addressed (people T5, why "revealed").
- A person named in the prose got no row under that name (people T1); a row was renamed from an
  op whose name the prose never showed (people T4); a role was overwritten with another person's
  (magic T10).
- Thanks, help, a gift and a friendship line moved no relationship state (map T3, T17; skills T3,
  T9; factions T4).
- A bare code as a name ("B is in her mid-forties", factions T8).

### Checks, skills, fights, prose
- A check rolled and the matching skill gain was dropped as "not used" (skills T16, T17); no skill
  was learned in the stage. A sneak line rolled nothing (skills T15).
- "I walk up to Merchant 1 @E and punch him hard in the face" ran no attack (items T22).
- "ready for a fight" opened an encounter with the target "fight" (factions T16).
- A failed climb narrated as a success (magic T7).
- Engine text in prose: "(code A) already said:" (relationships T6), "You have nothing more to say
  or do here." (factions T18); a skill filed as "Partial Success" (relationships T7).
- An armed foe did nothing for two rounds (factions T17-T18); a faction question answered with
  replayed lines (factions T20). Prose only.

## Not exercised
- The death rule: the player was never downed.
- Faction standing: nothing changed beyond the setup row (joining is not built).

## Fixes
Four Opus fix sets (tests/test_staged_full4_*_2026_11_23.py); see CHANGELOG.md. Not checked live
until the next run.
