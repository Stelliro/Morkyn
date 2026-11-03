# The Clerk live, stage 1: 15 turns on Hermes 3 8B with `AI_RPG_CLERK=on` (2026-11-03)

Stell: "alright stick with the 8b model, continue working on it." The first live run of the Clerk
(docs/Clerk.md, stages 1-4) after four stages built from recorded turns. Hermes 3 8B (Q4_K_M, context
24,576), the Rustwater world (bottle caps, one unit each; the Ledger debt of 200 caps filed from the
backstory at setup), one Sonnet player with a trade-heavy brief, build 36f3ff1 plus the working tree
(the uncommitted currency / quest parser work). Evidence in `docs/showcase/clerk-stage1-2026-11-03/`:
`faults.md` (28 rows), `player-notes.md` (with the handover), `turn-digest.md`, `timings.jsonl`,
`db-final.md`, `setup.json`, `player-brief.md`. Run folder:
`~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage1-2026-11-03/` (turn records and traces).

## Time

| | |
|---|---|
| Start to opening shown | 22.8 s |
| Turn (n=15) | median 9.95 s, mean 17.4, max 73.5 (two turns of 60.9 and 73.5 s: narration-depth retries, not the Clerk's) |
| Model calls per turn | 11.5 |
| Fallbacks, stalls, errors | 0, 0, 0 |
| The Clerk's asks | 1 per turn with a candidate, 0.3-1 s each |

## What the Clerk got right (checked against the turn records)

- T04 `Deal. I hand over twenty caps and take the knife, if @A agrees.`: the T03 offer on record was
  accepted; purse 1200 -> 1180, the knife granted by the Clerk, the Keeper's purse +20, the offer settled,
  and the engine's line inserted when the draft left it out.
- T12 `I draw the knife and check its edge.`: `use` applied, the draft showed it (`clerk_line_shown`).
- T13 `I pay @B twenty caps toward my debt to the Ledger`: 20 caps paid, the debt 200 -> 180 on record,
  the line inserted.
- T11 `I hand @A my rope.`: nothing moved (though for the wrong reason, F-G below).
- No sum was ever read from the model's die; every purse move matched the player's stated caps.

## Fault classes (what to fix, in order; the player's 28 rows fold into these)

The player counted `[[A]]` / `[[I6]]` in prose as code leaks (T04, T12, T13, T14): they are the wire
format the page collapses into buttons (static/app.js), not faults, and are not counted below.

| Class | Sev | Turns | What happened | Cause (from the traces) | Fix |
|---|---|---|---|---|---|
| **F-A narrator inventory ops bypass the verdict** | S1 | T03, T04, T08, T10 | The Clerk refused the knife (no offer) and the radio (not on record); both still reached the inventory. T04 the Clerk granted one knife and the narrator's op granted another (x1 -> x3). T10 a device the Keeper "holds up" was granted to the player. | The draft's `inventory_changes` are applied at `apply_turn` (`_apply_inventory`, world.py:27554) after `_filter_inventory_changes`; nothing there knows the Clerk's forms. | On mode: an inventory change naming an item the Clerk decided this turn (done or refused) is dropped before `_apply_inventory` (`clerk_op_dropped`); a gain the scene shows in someone else's hands ("he holds up", "she holds out", no "to you") is filed as that person's holding, not granted. |
| **F-G the ask names the person, the line shows the code** | S1 | T05, T06, T10, T11, T15 | "Does the player pay Tomas Lambert 40 bottle caps in this line?" over `I pay @B forty caps toward my debt.`: the 8B says no; 5 clear acts dropped (`the model says no`), two of them debt payments and a sale at the recorded price. | `clerk_read.ask_text` shows the raw line; the question uses the roster name. The model cannot connect `@B` to Tomas. T06 `Bisi` (not on the roster) was bound to Keeper 1 and the ask rightly said no. | The line shown to every Clerk ask has its codes replaced by the roster names (engine-side, no new prompt text). A candidate built `by: code` whose verb and sum the engine found is not asked at all (the code is the player's own choice). A name not on the roster builds no candidate against a different person. |
| **F-F a player-first offer is refused, never answered** | S1 | T03, T09, T10 | `I offer @A twenty caps for the knife` and `I sell him the radio for fifteen caps` with no record: `clerk_no_offer`, the refusal inserted into the prose ("Nothing is settled on the knife's price."), and the Keeper never answers; T10 "Deal at fifteen?" found only the player's own offer. | Stage 4 built the player answering an NPC's offer; the mirror (the NPC answering the player's stated price) was not built. The scene reader files the player's offer after the draft, a turn late. | Pre-draft: a buy or sell with a stated sum and no record files the player's offer and the engine answers for the NPC with the existing haggle check (`trade.run_haggle`): accept -> applied now, a done line; counter -> the counter on record and a done fact ("Keeper 1 wants 25 caps for the knife"); refuse -> a done fact. `clerk_no_offer` stays only for a sale with no sum at all. |
| **F-H "offer N caps for it" read as a payment** | S1 | T14 | `offer her thirty caps for it` became `pay` 30 to Keeper 1: 30 caps gone, nothing received. | The candidate builder treats a sum with no item as a pay; "offer ... for it" has an item (the device on the shelf) the builder did not resolve. | "offer <sum> for <X/it>" is a buy; "it" resolves to the line's earlier noun or a holding / offer on record; with nothing to bind there is no request. `pay` needs pay / hand / give; "offer" never becomes a payment. |
| **F-B the scene reader misses listed finds, files junk** | S1 | T07 | After a search the scene listed an old radio, rusted tools, frayed wire and a vial; the reader filed one holding, `items are`. | `_find_candidates` is regex-led (find cues); "There's an old radio with a broken antenna, some rusted tools..." has no cue, and "The items are scattered" matched the before-pattern. | After a search line, one list ask over the narration ("what lies here that the player could pick up, one per line, none if nothing"), filtered by `_is_thing`; a noun ending in a verb or auxiliary is never a thing. |
| **F-C a take the scene showed is refused** | S3 -> S1 | T08 | `I pick up the old radio from the blanket.` after T07 showed it: `clerk_not_held`, "There is no old radio here to take." inserted between "You pick up the radio" and "You stuff it into your pack". | `check` reads the place's holdings only; F-B had not filed the radio. The refusal was inserted although the previous scene plainly had the thing. | A `take` of a thing not on record looks at the previous scene's text (`last_narration`) first: mentioned there (or in this line's "from the X") -> one yes/no over that passage ("Is there an old radio here?") -> yes files the holding and applies the take (CLAUDE.md rule 2, reconcile). Refusal only when no scene showed it. |
| F-D a contradicted beat files a holding | S3 | T03 | The must-show marked "hand over the sheathed knife" contradicted; the scene reader then filed a `sheathed knife` holding from that beat. | The scene reader runs after the must-show but does not read its verdicts. | Beats the must-show marked contradicted are skipped by the scene reader. |
| F-I the debt note names the go-between as creditor | S3 | T13 | `clerk_debt_paid creditor "Tomas Lambert"`; the row's creditor is still "Ledger". | The note's field is the person paid. | Note field `paid_to`; the creditor stays the row's. |
| Narrator speaks or acts for the player | S2 | T02, T07, T15 | "The knife is yours now", the vial pocketed, the player's payment line quoted. | The player_words family, unchanged by the Clerk. | Logged; not this stage's. |
| Slow turns | S3 | T12, T15 | 60.9 s and 73.5 s: 12 `narration_depth_retry` calls. | Known retry family. | Logged (issues first, turn time later). |

## What this stage says

1. The chain works end to end when the ask says yes and the records exist (T04, T12, T13): purse,
   inventory, offer, debt and the narrator's line all agree.
2. The two biggest holes are not the Clerk's checks but its edges: the narrator's own ops still write
   the inventory around the verdict (F-A), and the yes/no ask is asked a question the line cannot
   answer (F-G). Both are engine-side and small.
3. The design's step 3 ("the other side is settled by the engine") is half built: NPC offers get the
   player's answer, player offers get nothing (F-F). That and F-H are the next build on the same form.
4. The find path needs the simpler ask (F-B) and the reconcile rule for takes (F-C) before refusals of
   takes are trusted enough to insert into prose.

Next: fix F-A, F-G, F-F, F-H (two Fable agents, no 8B), then F-B, F-C, F-D, F-I, suite, commit, and the
same 15-turn stage again. The default stays `shadow` until a stage comes back clean; then it flips to
`on` so Stell's own play gets it.
