# The Clerk live, stage 2: 15 turns on Hermes 3 8B with `AI_RPG_CLERK=on`, after the stage 1 fixes (2026-11-03)

Same world, model, player model and brief shape as stage 1 (clerk-stage1-findings-2026-11-03.md), on build
a8c467b (the stage 1 fixes F-A to F-I, stages 5-6 in docs/Clerk.md). Evidence in
`docs/showcase/clerk-stage2-2026-11-03/`: `faults.md` (16 rows), `player-notes.md` (handover), `turn-digest.md`,
`timings.jsonl`, `db-final.md`. Run folder `~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage2-2026-11-03/`.

## Time

| | stage 2 | stage 1 |
|---|---|---|
| Start to opening shown | 14.5 s | 22.8 s |
| Turn (n=15) | median 10.2 s, mean 10.6, max 15.7 | median 9.95, max 73.5 |
| Model calls per turn | 9.7 | 11.5 |
| Fallbacks, stalls, errors | 0, 0, 0 | 0, 0, 0 |

## What held (the stage 1 fixes, seen live)

- **F-B / F-C** T01 search: the list ask answered "multi-tool, rusted pipes, old tools, scrap metal, junk" and the
  engine filed them as the place's holdings; T02 `I pick up the scrap metal` was applied once, the holding spent,
  the draft showed it (`clerk_line_shown`). No junk noun filed.
- **F-G** every code-addressed line built its request unasked: T04, T08, T09, T12, T13, T15's names resolved.
- **F-F** T07 `I want to sell my multi-tool to @A for eight caps`: the engine answered the player's own price
  (accepted, under the asking), purse 1200 -> 1208, Maya's purse -8, the multi-tool into her holdings, the offer
  settled, the line inserted.
- **F-A** no refused item reached the inventory; no double grant.
- Debt: T10 by name (-10, 190 left) and T12 by code (-7, 183 left); T13 the unheld rope refused and the line inserted.

Two player rows are not faults: `gold` in the turn record is the purse mirror at units/100 (the brief said to
read it as caps: my error), and `[[A]]` marks are the page's link format.

## New classes (fixed from the records the same day, tests/test_clerk_stage2.py)

| Class | Sev | Turn | What happened | Fix |
|---|---|---|---|---|
| F-J draft find duplicates the filed holding | S1 | T01 | The list filed the multi-tool as the place's; the draft's own op granted it too. | On mode: a draft gain naming a find the clerk filed this turn is dropped (`clerk_find_filed`), any source. |
| F-L buy refusal reads as the player's lack | S3 | T04 | `clerk_not_held` on a buy (right: Maya had no such stock on record) inserted "You carry no pieces of junk metal." | `not_held_buy` pool naming the seller. |
| F-M a refusal with a bid is a decline | S1 | T06 | "Twenty is too much. I offer ten caps" closed the offer; the bid never ran. | A sum under the price is a haggle even beside refusal words. |
| F-N the done line lands before the deal's dialogue | S3 | T07 | Inserted after "holding up the multi-tool", before the offer and the weighing of it. | Insert after the passage's last deal sentence. |
| F-O presence not reconciled | S1 | T08, T09 | T07's scene drifted to the street; the engine filed `The street outside` and moved the player unasked; Maya's row stayed in the store: `clerk_not_here` twice with "Maya is not here." inserted while the prose had her stepping out. | Mirror of the take reconcile: the previous scene shows the person with the player -> one yes/no -> filed here and the move goes through (`clerk_present_reconciled`). The unasked drift move itself is the movement family (CLAUDE.md #46/#76), logged, not fixed here: the draft's MOVE op is applied by `_apply_player`, and `_unasked_unshown_move` (world.py ~11024) drops a move only when it is unasked *and* unshown; T07's prose showed "You follow her lead", so it stood. No hook offers the move instead. |
| F-P the list ask on handling lines | S1 | T14 | "take out my multimeter and sweep it" ran the list ask and filed a bystander's cigarette as the street's. | The list ask only on search-class lines; "take out / draw / pull out <held>" is a `use`. |
| F-Q a refusal shown by an unrelated sentence | S3 | T09 | "The street is empty but for a few early risers" counted as showing the refused pay. | A refusal with no item is shown only by a lack naming the other side or coin; "empty" only of hands / pockets / purse. |
| F-G2 the ask names the row, the line described the man | S1 | T15 | "buy a cigarette from Man 1" over "the man in the doorway": no. | The ask uses the line's own words for a person matched by description. |
| F-R "seven more caps" is no sum | S1 | T11 | `I pay @A seven more caps toward my debt.` built nothing. | "more / extra / another / further" between the number and the coin word. |

Prose-only rows (logged, the known families): the narrator deciding for the player (T05 "Alright then, I'll take
it", T07 "You follow her lead"), prose contradicting a done fact after the inserted line (T07 "six bottle caps",
T12 "176 more to go", T13 "a nod towards your rope"), the time-and-place header leaking (T15), Wanda vanishing and
the store filed twice (L2 and "inside" L3).

## What this stage says

1. The stage 1 fixes held: no state fault from the narrator's ops, every code-addressed act read, a player's
   price answered and settled by the engine, finds filed and taken once.
2. The new rows are the edges again: the reader's order (decline before bid), a missing pool line, a sum
   shape, a presence that the prose moved a turn later than the Clerk needed it. All engine-side and small.
3. The one family outside the Clerk that cost it two turns is the unasked scene-drift move (T07), the
   movement family's open item.
4. Next: these nine fixed (one agent), suite, commit, stage 3 on the same brief. The default still `shadow`.
