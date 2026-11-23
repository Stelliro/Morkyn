# Full staged run 9 on Hermes 8B, Clerk on (2026-11-23)

Build ffad0e9 (the four fix sets from run 8 merged). Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384,
`AI_RPG_CLERK=on`, dice on, each stage in its own temp database. Ten stages, 205 turns, report only.
No exception, no fallback and narration on every turn in every stage. Median turn about 10 s.

Graded by the stage agents under the save-decides rules (CLAUDE.md, "Staged-run grading").
Run 8: hermes-staged-full8-findings-2026-11-23.md.

## Verdicts

| Stage | Result | Run 8 | The failure |
|---|---|---|---|
| settings | passed | passed | |
| people | passed | passed | |
| relationships | passed | passed | |
| fighting | passed | failed | |
| items | failed | passed | T14: the spoken words "You sell honest bread, Rosalind" were settled as the player selling her loaf |
| map | failed | passed | T12: a walk west to the town gate went past the town and filed the player in an inn made from a person op |
| skills | passed | passed | |
| factions | passed | passed | |
| magic | passed | passed | |
| persist | passed | passed | |

Eight of ten. 43 `SAVE:` notes (run 8: 61, run 7: about 54), the first fall. Not clean (the bar
is ten passes and at most five `SAVE:` notes).

## What the run-8 fixes changed (seen live)

- Fighting passed: no health change without a cause; every recorded hit matched the stored health;
  a knockout and two stand-downs resolved.
- A rest typed during a fight was refused (magic). No polite line was scored rude in any stage.
- A punch with fighting off cost standing and started no fight (relationships T9).
- No person talking with the player was refiled to the town row.
- "I take the job" with no task named filed nothing, noted `offer_task_not_named` (magic T5).
- "Put boots on" wore them; a gift given stayed given.

## The two failures

- **Items T14.** "You sell honest bread, Rosalind. ... Who in this market do you trust?" is speech
  about her, with "you" as the seller. The line reader settled it as the player's sale: loaf gone,
  2 copper gained.
- **Map T12.** New with round 8: `_person_op_place` filed the player in "The Lame Mermaid", a
  parentless place taken from a person's op, and the map token walked 4 tiles past the town with
  no town position set.

## `SAVE:` notes by class

### Places and moves
- The player moved from prose alone to a new place: "Outside Cinderford Market" on a grab line
  (fighting T41), "Cabin" (skills T18).
- New rows with no parent or from a place only passed: "Stookworth market square" (map T20), "The
  Yard" (map T6), "Mermaid at Stookworth Well" (skills T15), a second "Outside Stookworth, along
  the road" (map T7), "market; Gilchrist's Lodge" as one name from a job step (persist T1).
- The chosen start place "Widow's Walk Roof Edge" was renamed "Locale L1" by the name cleanup
  (settings, setup 2).

### People
- Filed with no person in the narration: "Bertram" (settings setup 2); a lamplighter filed as
  "Payne", freight agent (setup 1); op text as a role, `ROLEstable lad LOCThe Ladle's Rest"`
  (fighting T28).
- Counts from a sentence that shows nobody arriving: "five merchants" on a pack look (items T42),
  "Three bandits are always on alert" (skills T18).
- A named, present person faded out and came back only when spoken to (relationships T5).
- A hooded figure the prose says is Tilda filed as "Figure 1" (factions T11); a named newcomer,
  Orabel Upcott, got no row and the talk bound to Figure 1 (factions T17).
- Attitude angry to friendly on a turn spent with someone else (items T41); role brewer to
  bartender on a boots line (skills T6); a merchant moved to the player's place by prose (fighting
  T46); the bandit who left stays filed (skills T15).
- Talk rows: topic and summary only the word "conversation" (people T5); a clipped name and a code
  in stored text (people T1).

### Jobs
- A job from a compliment (map T2 "Candlemaker").
- The reward filed differs from the pay said: "10 gold coins" filed 74000 (factions T6); "a copper
  piece per trip" filed 30500 (persist T1).
- A job priced at a silver a day and accepted got no row (magic T8-T10).

### Items and the Clerk
- Singular against plural again: "the egg" against "eggs" on the ground (items T38).
- "A copper piece each" for three eggs charged 1 copper (items T29-T30).
- Offers and holdings from talk and scenery: "grateful smile once" (skills T2), "bar" (skills T5),
  "hoofprints", "cart wheels", "faint sounds of activity" (skills T20), a toll as an item named
  "passing" (factions T10), "a penny" filed as a free gift (map T8), the coins the player paid
  filed as "silver x2" lying in the inn (persist T4).
- A quoted price filed no offer, so the buy was refused first (persist T2-T3). A 2 silver bid
  countered at 2 gold (map T5). One good under two price names, "measure" and "measure of beans"
  (factions T7-T8).
- "A handful" ate the whole measure (factions T9). A rope filed as "ragged length of coarse"
  (items T16). Tying a rope on as a belt wore nothing (items T19).

## `PROSE:` notes (not counted)
As run 8: misses and refusals narrated as done, scenes told where the save is not, codes and
engine words in prose, the player given unsaid lines.

## Fixes
Opus fix sets (tests/test_staged_full9_*_2026_11_23.py); see CHANGELOG.md. Not checked live until
the next run.
