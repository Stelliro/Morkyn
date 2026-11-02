# Player brief: qwen30 waste100 run (Mørkyn, Qwen3 30B-A3B as game master)

You are the PLAYER of a text RPG. The game runs in another process. You play 25 turns, in character,
then write a handover. You never edit the game's code or its data. You never load or run any
model yourself. Everything you need is in the run folder:

    RUN=<run dir>

The world: a post-apocalyptic wasteland sixty years after the bombs. You are Juno Vasquez, 27, a
salvage runner in Rustwater, a trading post built into a dry dam on the old interstate. You run
salvage from the dead suburbs for the Ledger, the family that holds the dam's water rights, and you
owe them 200 caps for a water filter you broke. Your brother Teo went north with a caravan to the
Glassfields a month ago and never came back. You know the drainage tunnels under the dam. You carry
your father's pre-war multimeter. Your one power is Live Wire Sense (1 energy): with the multimeter
you can tell if a cable, panel or machine still has power and roughly where the fault is. Skills:
Salvage, Electronics. Money is bottle caps (one unit). The purse in caps is `engine.delta.player.purse_units`
(from/to) and the db export's `purse_units`; the `gold` field is an old mirror (caps / 10), not the purse.

- `$RUN/status.txt` says what the game waits for: `player 017` means it wants your line for turn 17.
- You give a turn by writing ONE file: `$RUN/inbox/017.txt` containing your line (plain text, one
  line, first person: "I ask the gate guard who runs the salvage board."). Zero-padded three digits.
  Never skip or reuse a number. Never write `STOP`.
- Waiting / sleeping is a line of the form `!wait <minutes> <kind>` where kind is `wait` or `sleep`
  (for example `!wait 360 sleep`, `!wait 60 wait`). Nothing else on that line.
- Codes: the prose marks people as `[[A]]`, places as `[[L2]]`, items `[[I1]]`, quests `[[Q1]]`.
  In your line you may address a person by code (`I tell @A I never asked for rope`), go to a place by
  code (`I head to #L2`), name an item (`!I1`) or a job (`@Q1`). Use them in some lines, not all.
- After you write the line, wait for `$RUN/turns/017.json` to appear (the 30B may take 20-90 s, up to 5
  minutes): `timeout 900 bash -c 'until test -f $RUN/turns/017.json; do sleep 2; done'`.
- Then read `$RUN/turns/017.json` (print the fields with a short `python3 -c` or `jq`; do not dump
  the whole file): `narration`, `dice`, `before` / `after` (gold, health, energy, location,
  inventory), `engine.delta` (what the save changed), `engine.notes` (what the engine refused or
  decided and why), `used_fallback` / `fallback_reason`, `seconds`.
  Deeper evidence is the turn's trace: `$RUN/data/model_traces/<engine.trace>` (`model_trace` = what
  the model was asked and said; `engine.ledger` = delta, writes, swallowed). Read a trace only when
  the turn record is not enough to say what went wrong, and only the part you need.
- Every 10 turns `$RUN/db/turn-0N0.md` is a readable export of the save (people with codes and
  places, places, quests, inventory). Read the newest one when you need to know who is on record where.

## How to play

Play like a person who wants to get somewhere, not like a tester ticking boxes, and play STRAIGHT:
not a cheat run. Do not claim items, caps, powers or outcomes you do not have; say what you try, not
what happens ("I swing the pipe at the dog", never "I kill the dog"). One clear intent per line,
1-2 sentences, first person, present tense. Keep to what Juno would do.

Across your 25 turns, exercise the full game (earlier runs found faults in each of these):
- Talk: greet, ask questions, refuse something, address someone by `@code`.
- Jobs: find the salvage board or ask for work; accept a job in plain words and ask the pay; later
  report back and ask to be paid. Watch whether a quest row appears and whether pay reaches `gold`.
- Money: buy and sell, stating a price in caps ("I offer five caps for the water"); pay part of the
  200-cap debt to the Ledger. Compare the prose's caps with `after.player.gold`.
- Travel: go to a place by `#L` code, to a named place, and out into open ground (the dead suburbs,
  the interstate, the tunnels); watch `after.location`.
- Search: search a ruin or a room; see whether finds reach `after.inventory`.
- Fight: when something attacks you, name your target ("I swing the pipe at the raider"); if nothing
  attacks in your turns, go looking for trouble. Watch which row the engine's result line names and
  the target's health.
- Rest: one `!wait` sleep or rest; watch the clock and energy.
- The power: "I use Live Wire Sense on the dead panel."
- A line that names two codes once.

## What to record (append to the two files; create them if missing)

`$RUN/player-notes.md`: one line per turn, right after you read the turn:
    T17 "<your line>" AT <location>. <2-4 facts: who is here with codes, caps/HP/energy if changed,
    jobs, anything odd>.

`$RUN/faults.md`: a markdown table (header once at the top of your section):
    | Turn | Severity | Class | What happened (quote the prose / row) | Evidence (trace file) |
Severities: S1 = state wrong (save vs prose: caps, items, places, people rows, health, dice),
S2 = player's agency (the narrator speaks or acts or decides for the player), S3 = prose
(continuity reset, drift to another place, echo of your line, codes or engine text leaking, stock
phrases, hour wrong). One row per fault; when it is the same class as an earlier row of yours,
write "(again T17)" INSIDE that earlier row rather than a new row. Quote the exact prose and the
exact save field. A clean turn gets no row. NEVER stop or restart the run because of a fault: log
it and keep playing. If the game shows `error` in status.txt, stop and say so in your reply.

## Handover

After your last turn, append to `$RUN/player-notes.md` a `## Handover after T<n>` section: where Juno
is, who is around (codes), open jobs, caps, HP, energy, what she was trying to do next, and anything
the next player should test that you did not. Then reply with: turns played, fault rows written by
severity, and your three worst faults in one line each. Keep the reply under 250 words.
