# The Clerk live, stage 3: 15 turns on Hermes 3 8B with `AI_RPG_CLERK=on`, after the stage 2 fixes (2026-11-03)

Same world, model, player model and brief as stage 2 (clerk-stage2-findings-2026-11-03.md), on build 5a1db8f
(stages 5-7 in docs/Clerk.md). Evidence in `docs/showcase/clerk-stage3-2026-11-03/`: `faults.md` (24 rows: 11 S1,
3 S2, 9 S3 by the player), `player-notes.md` (handover), `turn-digest.md`, `timings.jsonl`, `db-final.md`. Run
folder `~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage3-2026-11-03/`.

## Time

| | stage 3 | stage 2 | stage 1 |
|---|---|---|---|
| Turn (n=15) | median 10.4 s, mean 12.0, max 28.4 | median 10.2, max 15.7 | median 9.95, max 73.5 |
| Model calls per turn | 11.9 | 9.7 | 11.5 |
| Fallbacks, stalls, errors | 0, 0, 0 | 0, 0, 0 | 0, 0, 0 |

## What held

- The stage 2 fixes seen live: the search list filed and the pickup taken once and shown (T01-T02, through the
  take reconcile since the engine minted "Market Square" under the player mid-turn); a buy at the player's
  recorded offer (T05, purse -20, Sofia +20); debt payments by code (T06, 200 -> 180) and by name (T13, -> 150);
  the unheld rope refused and the line inserted (T09); the stock reconcile fired on the right sentence (T04); the
  presence reconcile was never needed (nobody drifted away this time).
- No fallback, no stall, no sum from the model's die.

## New classes (fixed from the records the same day, tests/test_clerk_stage3_line.py and _scene.py)

The line side (what the player wrote):

| Class | Sev | Turn | What happened | Fix |
|---|---|---|---|---|
| **F-Z the matcher picks the longest name sharing a word** | S1 | T08, T10 | `sell my rusty multimeter` sold the father's pre-war multimeter; `buy back my father's pre-war multimeter` matched the rusty one. | The row whose own words the line has wins; exact first. |
| **F-AB "offer N caps to buy back X" built a sell and a buy** | S1 | T10 | Both `by: code`, both unasked, both applied: sold and rebought the wrong tool. | One clause, one form: "offer <sum> for / to buy X" is a buy. |
| **F-AI the applied price is the ledger's, not the stated** | S1 | T10, T15 | Bid 100 for the heirloom, charged 30 (the ledger's last). | The stated sum is the price when the seller accepts; the record is the asking. |
| **F-AD the old coin reader wakes at net zero** | S1 | T10 | Sell + rebuy netted 0 units, so `_settle_stated_gold` ran and took the prose's 20. | The guard keys on "the Clerk acted", not the net sum. |
| F-AC a sum as an item | S1 | T10 | The draft's op granted an item named `20`. | A digits-only or coin name is never an item. |
| F-AE "Deal. Here are twenty caps for X" built nothing | S1 | T11 | No request; the counter it accepted was not on record either (F-AF). | "Here are <sum> for X" is a buy / an accept at that sum. |
| F-X the noun swallows a relative clause | S3 -> S1 | T05 | Bought an item named `wiring you mentioned`. | The noun stops before "you mentioned", "that ...", ", @A". |
| F-P2 "switch on <held>" is no use | S3 | T07 | No candidate. | Use verbs gain switch on / turn on / power up. |

The scene side (what the narrator wrote and the engine's records):

| Class | Sev | Turn | What happened | Fix |
|---|---|---|---|---|
| **F-AH every sale accepted at the full reference** | S1 | T08, T14 | A multimeter sold at 30 against an asking of 200 and books at 50 against 800, "not rolled". | A buyer's price sits below the reference; a sum above it rolls. |
| **F-AG unknown stock refused as a fact** | S1 | T12 | "Pavel has no bottle of whiskey on offer." inserted, with no record of Pavel's stock at all. | Unknown stock is a proposal to the narrator, not a refusal; refuse only when the stock is on record and lacks it. |
| **F-W the stock ask uses the line's phrase** | S1 | T04 | "Does Sofia Osei have coil of wiring to sell here?" over her "circuitry, wiring, gadgets": no; the refusal went into a scene that sold it. | The ask uses the scene's matched word, with an article. |
| F-AF a quoted counter not filed | S1 | T10 | "It'll cost you twenty though." filed nothing. | "It'll cost you / that'll be / make it <sum>" are price cues. |
| F-S coin lying in the scene | S1 | T01 | "Some empty bottle caps" dropped as not a thing, then granted as an item by the draft's op. | A coin find is a coin holding (count stated or rolled), never an item. |
| F-T a find sharing a word with a held thing | S1 | T01 | "rusted multimeter" dropped as held (the father's); the op granted a second one. | Held only by all its words. |
| F-V wares and category words as the ground's | S1 | T03 | "look around for a trader" listed the stalls' wares; salvage / trinkets / tech filed as the place's, free to take. | Not a search; wares are the seller's; category words are no thing. |
| F-Y the reconcile reads the engine's own line | S3 | T05 | The T04 refusal line counted as the previous scene's evidence. | Skip the engine's beats. |
| F-U, F-AA | S3 | T01, T08 | A find filed at the place the engine then left; "the father's pre-war multimeter". | File after the move; no article on possessives. |

Prose-only rows (the known families): the narrator deciding for the player (T03, T09 "holding up the rope"
after the refusal, T11 holding up the multimeter, T15), the time-and-place header leaking (T08, T10).

## What this stage says

1. The stage 1 and 2 fixes hold; the Clerk's own chain (form, check, apply, line, scene proposals) is sound.
2. This stage's state faults are in **matching and pricing**: which held row a line means, which sum applies,
   what the other side would pay. All four of the worst rows come from `held_item_in` taking the longest name.
3. Two design gaps closed: unknown stock is not a known lack (F-AG), and a buyer pays less than retail (F-AH).
4. Next: these fixed (two agents), suite, commit, stage 4 on the same brief. Default still `shadow`.
