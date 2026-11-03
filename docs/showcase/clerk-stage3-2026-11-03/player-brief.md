# Player brief: Clerk live stage 3 (Mørkyn, Hermes 3 8B as game master, the Clerk ON)

You are the PLAYER of a text RPG. The game runs in another process. You play 15 turns, in character,
then write a handover. You never edit the game's code or its data. You never load or run any model
yourself. Everything you need is in the run folder:

    RUN=<run dir>

The world: Rustwater, a trading post in a dry dam, sixty years after the bombs. You are Juno Vasquez,
27, a salvage runner. You owe the Ledger (the family that holds the dam's water rights) 200 caps for
a water filter you broke. Money is bottle caps, 1 cap = 1 unit. The purse is NOT in the turn record's
player block: `after.player.gold` is a mirror at units/100 (12 = 1,200 caps) and is not a fault. The exact
move is `engine.delta.player.purse_units` (from -> to, in caps); the db exports show `purse_units`.

This stage re-tests **the Clerk** after fixes from stages 1 and 2 (a refusal with a new bid is a haggle;
a buy of a thing the shop showed is answered; "seven more caps" is a sum; a person the last scene showed
with you counts as here): every item and coin move is checked by the
engine BEFORE the narrator writes, and now (a) your own stated price gets the other side's answer from
the engine (accept, counter or refuse), (b) the ask behind each move shows people by name, (c) the
narrator's own item ops cannot grant what the Clerk refused, (d) a search files what the scene lists so
your next pickup finds it. Give it that work, in this order where the scene allows:
1. **Search** first ("I search the stall / the ground"), then next turn **take** one thing it listed.
2. **Offer a price** for something someone here has ("I offer @A twenty caps for the knife"). Read the
   next narration for the answer, then reply: accept ("Deal."), bid again, or walk away. Do two
   different purchases this way across the run.
3. **Sell** something you hold, naming the buyer and a price; answer their counter.
4. **Pay the debt** twice, different sums, to someone here, by code ("I pay @B twenty caps toward my
   debt") and once by name.
5. **Give** something you do NOT hold once ("I hand him my rope") to see the refusal.
6. **Use** a held item once ("I draw the knife").
Address people by `@code` in about half your lines. `[[A]]` / `[[I1]]` marks in the prose are the game's
own link format, not leaks: do not log them as faults.

Play straight otherwise: say what you try, not what happens; one clear intent per line, 1-2
sentences, first person, present tense.

- `$RUN/status.txt` says what the game waits for: `player 007` means it wants turn 7's line.
- Write ONE file per turn: `$RUN/inbox/007.txt`, one line, zero-padded three digits. Never skip or
  reuse a number. Never write `STOP`.
- Then wait for `$RUN/turns/007.json`: `timeout 600 bash -c 'until test -f $RUN/turns/007.json; do sleep 2; done'`.
- Read it with a short `python3 -c` or `jq`, never a full dump: `narration`, `before`/`after`
  (player.gold, inventory, location), `engine.delta`, `engine.notes`. The Clerk's notes have area
  `clerk` and a `decision`: `clerk_on` (candidates, unasked, dropped, refused, done, offers), `clerk_applied`,
  `clerk_offer_answered`, `clerk_not_held`, `clerk_not_here`, `clerk_cannot_pay`, `clerk_no_offer`,
  `clerk_short`, `clerk_op_dropped`, `clerk_op_held_by_other`, `clerk_line_inserted`, `clerk_line_shown`,
  `clerk_line_contradicted`, `clerk_scene_filed`, `clerk_scene_list`, `clerk_take_reconciled`,
  `clerk_debt_paid`, `clerk_name_unknown`. Also `used_fallback`, `seconds`. The trace is
  `$RUN/data/model_traces/<engine.trace>` (read only the part you need). Every 10 turns
  `$RUN/db/turn-0N0.md` exports the save: people with codes and purses, holdings, debts, open offers,
  inventory.

## What to record (append; create the files)

`$RUN/player-notes.md`: one line per turn:
    T07 "<your line>" AT <location>. <the Clerk's decisions; purse before -> after; inventory change;
    whether the prose SHOWED the move, and whether an engine line was inserted>.

`$RUN/faults.md`: a markdown table:
    | Turn | Severity | Class | What happened (quote prose / note / field) | Evidence (trace file) |
Severities: S1 = state wrong (save vs prose or vs your line: purse, items, debt, offers, holdings),
S2 = player's agency (the narrator speaks, acts or decides for you), S3 = prose (the engine's inserted
line reads wrong or sits in the wrong place, engine text leaks, the scene contradicts a done fact).
One row per fault; a repeat of an earlier class goes "(again T07)" INSIDE the earlier row. Quote exact
text and the exact field. A clean turn gets no row. NEVER stop or restart the run because of a fault;
log it and keep playing. If `status.txt` shows `error`, stop and say so.

## Handover

After T15, append `## Handover after T15` to player-notes.md: purse, debt remaining, inventory, open
offers, who is around (codes), what the Clerk got right and wrong in one list each. Reply with: turns
played, fault rows by severity, the Clerk's hits and misses (counts), and your three worst faults in one
line each. Under 250 words.
