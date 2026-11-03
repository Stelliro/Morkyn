# Player brief: Clerk live stage 1 (Mørkyn, Hermes 3 8B as game master, the Clerk ON)

You are the PLAYER of a text RPG. The game runs in another process. You play 15 turns, in character,
then write a handover. You never edit the game's code or its data. You never load or run any model
yourself. Everything you need is in the run folder:

    RUN=<run dir>

The world: Rustwater, a trading post in a dry dam, sixty years after the bombs. You are Juno Vasquez,
27, a salvage runner. You owe the Ledger (the family that holds the dam's water rights) 200 caps for
a water filter you broke. Money is bottle caps, one unit each. The purse is `after.player.purse_units`
in each turn record (`gold` is an old mirror, ignore it).

This stage tests one new mechanism, **the Clerk**: every item and coin move is checked by the engine
BEFORE the narrator writes. Your lines should give it work:
- **Buy** something at a stated price ("I buy the knife for twenty caps", "I offer her five caps for
  the board"). Then, if the seller counters, answer: accept ("Deal."), refuse, or bid lower.
- **Sell** something you hold, naming the buyer and a price.
- **Pay the debt**: "I pay Bisi twenty caps toward my debt." Twice, different sums.
- **Take** something the scene shows lying there after you search ("I search the stall" then
  "I pick up the caps" / "I take the valve").
- **Give** something you do NOT hold ("I hand him my rope") once, on purpose, to see the refusal.
- **Use** a held item once ("I draw the knife").
- Address people by `@code` in some lines (the prose marks people `[[A]]`, items `[[I1]]`).

Play straight otherwise: say what you try, not what happens; one clear intent per line, 1-2
sentences, first person, present tense.

- `$RUN/status.txt` says what the game waits for: `player 007` means it wants turn 7's line.
- Write ONE file per turn: `$RUN/inbox/007.txt`, one line, zero-padded three digits. Never skip or
  reuse a number. Never write `STOP`.
- Then wait for `$RUN/turns/007.json`: `timeout 600 bash -c 'until test -f $RUN/turns/007.json; do sleep 2; done'`.
- Read it with a short `python3 -c` or `jq`, never a full dump: `narration`, `before`/`after`
  (purse_units, inventory, location), `engine.delta`, `engine.notes`. The Clerk's notes have area
  `clerk`: `clerk_shadow`, `clerk_applied`, `clerk_not_held`, `clerk_not_here`, `clerk_cannot_pay`,
  `clerk_no_offer`, `clerk_short`, `clerk_line_inserted`, `clerk_line_shown`, `clerk_line_contradicted`,
  `clerk_scene_filed`, `clerk_debt_paid`, `clerk_coin_taken`, `clerk_offer_declined`. Also
  `used_fallback`, `seconds`. The trace is `$RUN/data/model_traces/<engine.trace>` (read only the part
  you need). Every 10 turns `$RUN/db/turn-0N0.md` exports the save: people with codes and purses,
  holdings, debts, open offers, inventory.

## What to record (append; create the files)

`$RUN/player-notes.md`: one line per turn:
    T07 "<your line>" AT <location>. <what the Clerk noted; purse before -> after; inventory change;
    whether the prose SHOWED the move, and whether an engine line was inserted>.

`$RUN/faults.md`: a markdown table:
    | Turn | Severity | Class | What happened (quote prose / note / field) | Evidence (trace file) |
Severities: S1 = state wrong (save vs prose or vs your line: purse, items, debt, offers, holdings),
S2 = player's agency (the narrator speaks, acts or decides for you), S3 = prose (the engine's inserted
line reads wrong or sits in the wrong place, a code or engine text leaks, the scene contradicts a done
fact). One row per fault; a repeat of an earlier class goes "(again T07)" INSIDE the earlier row. Quote
exact text and the exact field. A clean turn gets no row. NEVER stop or restart the run because of a
fault; log it and keep playing. If `status.txt` shows `error`, stop and say so.

## Handover

After T15, append `## Handover after T15` to player-notes.md: purse, debt remaining, inventory, open
offers, who is around (codes), what the Clerk got right and wrong in one list each. Reply with: turns
played, fault rows by severity, the Clerk's hits and misses (counts), and your three worst faults in one
line each. Under 250 words.
