# Factions stage on the 8B: findings (2026-11-18)

One stage of the staged playtest (jobs, factions, prices; every earlier system on), 20 turns, Hermes 3
(Llama 3.1 8B, Q4_K_M), context 16384, a Fable agent as the player, temp save, Clerk at its default
(`shadow`), dice checks switched on in the setup. Build: main at 8471843. Median turn 11.8 s (7.0-14.8),
opening 22.1 s, no fallbacks, no exception. The run folder was in the session scratchpad and is not kept;
the lines that matter are in tests/test_factions_stage_2026_11_18.py.

## What held

- A job was offered (T3), accepted by `@Q1` (T4), completed and paid (T17: purse 130000 -> 142900, xp 4 -> 29).
- A stated payment settled from the prose (T18: "I hand him 3 silver", purse -300, the rations filed).
- A payment the draft did not show moved nothing (T10).
- The faction dispute is a stored world fact and reached the narrator; talk, relationship, attack, item,
  map and skill checks all responded.

## Fixed the same day (engine, from the recorded turns; not yet re-run live)

| Turn | Fault | Class | Fix |
|---|---|---|---|
| T2 | Every "but" in the scene became "Wulfstan", and a porter of that name was filed | The words left after a one-word op part (`ATTITUDE businesslike but not unfriendly`) read as NPC_NEW's name; the name repair then rewrote the prose | turn_dsl: a lower-case bare word after the first part label is no name; llm: a short plain word is never rewritten through the prose |
| T11 | "broken knife blade" went from 1 to 0 while held in hand | A word of the item's own name ("broken") read as the loss | world._loss_shown skips a loss word that is part of the name |
| T16 | Player moved two places away on a line that left a rabbit and spoke | A place named only in the player's speech kept the model's MOVE | world._unasked_unshown_move drops it unless the prose names or reaches the place or the speech invites someone there |

## People stage of the full staged run (same day, Clerk on, 5 turns)

Stopped the full run at its second stage. T1 `NPC_NEW:ROLE:warden NAME:Brida Orme` (no space after the colons)
was no op, so the guards who named themselves were filed as Guard 1 / Guard 2; "Brida Orme, ..." then minted a
second row (T2), the talk target pointed at a merged-away code (T3) that was reused for a new person (T4). Fixed
at the parser (glued colons). Still open from it: T1 moved the player to Greenwell, a town the guard only
pointed toward; a talk target can outlive the row it names when two rows are merged.

## Open (logged, not fixed)

- Money: T2 the toll asked and paid in one line cost nothing (`price_question_no_payment`); T7 one "tarnished
  coin" from a ditch added one whole gold while the place held "coin x4". Both are the open money families.
- People: T15-T16 two armed strangers never filed, and Rabbit 1 answered in speech; T13 a person "Yolande"
  filed from an op with no prose; the merchants of T7 filed twice (Traveler 1-3, then Merchant 1-2).
- Items: T8 the picked-up knife blade stayed in the place's holdings too.
- Places: T6 a walk along the road filed the player inside a new "Gravewake".
- Roles: Guard 1 carries the role "stablehand" and a workplace "Guard 1's Stable".
- Prose: T9 a bare code "(E)"; T14 an HTML comment with a place code; T20 third person; T19 a reply repeated.
- Swallowed: IndexError at unnamed.py `_creature_kinds` (T12); ValueError in turn_dsl `_amount` on
  ('coin', 'critical_success').
- Not exercised: price_ledger, price_index and trade_offers stayed empty; the Clerk in `on` mode.
