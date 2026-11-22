# Full staged run 5 on Hermes 8B, Clerk on (2026-11-23)

Build 061aade (the four fix sets from run 4 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10.5 s.

Run 4 on build 573f3a7: hermes-staged-full4-findings-2026-11-23.md.

## Verdicts

| Stage | Result | Run 4 | What is left |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | failed | the target followed the person addressed, twice |
| relationships | failed | passed | fighting off: the punch turn's band die took 2 health |
| fighting | passed | passed | one beaten down, two stood down |
| items | failed | failed | from T10 on every act matched; before it, a wrong item moved |
| map | failed | failed | the save moved right; prose was elsewhere on four turns |
| skills | failed | failed | two skills learned; an OPS block in prose, a punch line moved the player |
| factions | failed | failed | pay shown, not paid; chatter filed as a job |
| magic | failed | failed | magic and lasting injuries worked; small filing faults |
| persist | passed | passed | |

Stages fail on any state fault a player finds, and the players' lines differ each run.

## What the run-4 fixes changed (seen live)

- People passed again: the target held on the person addressed.
- Skills were learned from rolled checks (two rows; none in run 4).
- No model item op changed the pack outside the Clerk (notes `clerk_item_not_settled`); a price
  question no longer grants the thing (map T4).
- Unasked moves were held on several turns (relationships T10, T12, T15); the map stage's save
  position was right on every travel turn.
- Lasting injuries were filed for the first time (magic).
- Kind acts wrote relationship rows (relationships T7, T9, T15).

## Fault families left

### Items and the Clerk
- A thing not held matched another held thing by a shared word: dropping, then picking up, "the
  small leather pouch" moved the leather boots (items T8, T9).
- A thing the prose handed over the turn before could not be taken (items T5); a seller's shown
  stock was refused, then settled on the retry (magic T7).
- Price and offer names from speech: "apple is a fair", "finest fruit", "fine treat"; the 2-copper
  quote was lost against a 10000 asking price (items T17); a buy settled as a bare payment matched
  to another thing's offer (items T43).
- Eating half a loaf consumed it all (factions T13). A zero-quantity row stays (map T16).
- Junk holdings: "marsh is fulla" (magic T9), "sun" (map T2); plates handed over for a chore
  filed as a buy at 0 (factions T2).
- The Clerk's decided refusal was not shown in the narration (factions T9); "500 silver" kept
  beside the engine's "5 silver" (magic T8).

### Jobs and the journal
- A job filed from a sales pitch was completed and paid 29,900 off an unrelated sentence
  (items T9, T13). A handshake and a thank-you were filed as jobs (factions T6, map T16).
- A knife's price was written onto a job as its agreed terms (factions T8).
- Pay counted into the player's hand was refused (`payout_refused`,
  evidence_not_about_this_job) and "There is no pay here to take." inserted (factions T5).
- Model-written journal facts against the save: a man "knocked into a well" and "drowned" who is
  alive at 18/21; "15/20 mana" beside 16/18 (magic T12, T13, T15).
- A job's step place filed as "These Marshes" (magic T5).

### Map and movement
- A placeholder place "NAME" was filed and the player moved into it on a talk line
  (relationships T1; "NAME Shop" at T12).
- A punch line moved the player through "Travel action with no MOVE op ... (new_location)",
  leaving the foe behind, so the next blows found no target (skills T12-T14).
- Paying and taking in a shop moved the player out of it (map T5).
- Prose arrived or stayed elsewhere while the save was right (map T7, T11, T12, T15; magic T10).
- People stay listed after the player flees, because outside a town is one place row (map T9-T12).
- A typed line to leave by the gate was replaced by a weather event turn (factions T15).

### Fights, people, prose
- With fighting off, the punch turn's band die still took 2 health from the player
  (relationships T10).
- A glancing hit's 2 damage was not applied (factions T18). An eight-hour sleep restored no health
  or energy (fighting T42).
- Engine text in prose: an OPS block with WALK, LOC_NEW, GOAL lines (skills T10); "You see: a
  woman (H) - H: 19/20" (factions T19); a markdown link with an outside address (factions T13);
  a bare code "The weaver C watches" (relationships T7); a role holding "[[L2]]" (map T6).
- A skill named "Band" (relationships T1); a person renamed "Stunned" (magic T11); the opening's
  woman filed twice (relationships T1); a duplicate "Cutpurse 1" (skills T13).
- Third person: "She walks down the main avenue" (map T7, T12, T15; skills T13).
- A failed check narrated as a success (skills T4, T16); a blocked blow narrated as landing
  (skills T18, items T46). Open since run 4.

## Not exercised
- Faction standing: joining is not built.

## Fixes
Four Opus fix sets (tests/test_staged_full5_*_2026_11_23.py); see CHANGELOG.md. Not checked live
until the next run.
