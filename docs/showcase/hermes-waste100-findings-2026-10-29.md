# Hermes 3 8B, Sonnet as the player, a caps wasteland: 100 turns in Rustwater (2026-10-29)

Stell: "please run 100 tunr test, see if there is any bugs and how severe they are." A new theme to reach
what the fantasy runs did not: a post-apocalyptic trading post in a dry dam, **bottle caps** as the currency
set (`currency_set: caps`, the first live run on a one-unit set), guns. Juno Vasquez, salvage runner, owes the
Ledger 200 caps; power Live Wire Sense (1 energy). Four Sonnet players, 25 turns each, playing straight from
`player-brief.md`. Build: main at b77b10d plus the working tree of 2026-10-28 (seed parts length-prefixed,
`mle._generate` loads llama-cpp lazily, more names and power cards), so this is also their first live run.

Evidence in `docs/showcase/hermes-waste100-2026-10-29/`: `faults.md` (158 rows by the four players),
`player-notes.md` (every line, the state after each turn, the handovers), `turn-digest.md`
(`tools/run_digest.py`), `timings.jsonl`, `setup.json`, `player-brief.md`.

## Timing

| | |
|---|---|
| Setup to opening shown | 28.1 s (post-start passes 17.2 s, opening 10.9 s) |
| Turn (n=97) | median 13.0 s, mean 13.5 s, p90 17.7 s, max 23.5 s |
| Wait / sleep (n=3) | median 10.7 s |
| Fallbacks, stalls, errors | 0, 0, 0 |

## Faults: 158 rows (68 S1 state, 19 S2 player's agency, 71 S3 prose)

One correction first: the brief told players `gold` was the purse in caps. It is the legacy mirror
(units / 10), so player 1's T7 "paid 10, purse moved 1" row is wrong (purse_units 120 -> 110 was exact).
Players 2-4 judged by `purse_units`.

Confirmed against the turn records and traces (coordinator check):

| Family | Turns | Sev | Finding |
|---|---|---|---|
| **Job pay ×10 in a caps world** (new) | T22, T48 | S1 | A job's `reward_gold` is read and stored as legacy gold, then paid at the set's `per_legacy_gold` (10). T22 "200 caps" paid **+2,000 caps** (`paid.money_units 2000`, `settled 200`, quest_parser.py:2741). T48 the stated "50 bottle-caps" never reached the row; the default reward 15 paid **+150**. Every job pay in a non-coin set is wrong. |
| **Job paid on narration** | T22 | S1 | Q4 paid on "you finish your scouting gig by the mall"; nobody was there and the player never reported back. |
| **Placeholder op minted a place** (new shape) | T61 | S1 | The draft wrote a move to "None - still at L1."; `placeholder_op_dropped` only matches a bare "None", so L6 "None - still at L1." was filed (`new_place_outside_town`) and the player moved into it. |
| **Op instructions filed as rows** (F196 class, new shape) | T88, T91, T93 | S1 | The model echoed the op format text: npc "#18 in quotes.", "#19 in quotes. May add", place "#10 With A Place Code", "#11 dumpster alley SUMMARY:", gm_event "quotes what would trigger it then in quotes a private note for later." |

From the players' rows (not each re-checked):

| Family | Turns | Sev | Finding |
|---|---|---|---|
| Stated payments and job pay not settled | T26-27, T57, T72-73, T77, T96 | S1 | Debt payments and job pay shown handed over in prose, purse unmoved; also the reverse (T50 prose has Juno pay Kurt). What did settle: player 2's hinge sale (3 caps), debt payments T59 and T95, purchases T54 and T95 (purse right). |
| Bought / found items not filed | T11, T19, T22, T53-54, T63, T97 | S1 | Radio, transmitter, scrap, tins, a bought flask never reach inventory; T87 the antique pistol removed (`give_taken_from_line`) with nothing given; T89 an item named "rifle aimed". |
| Jobs filed from chatter, offers and refusals | T1, T3, T43, T57, T60, T81 | S1 | Quests filed before acceptance, from "your next job is at the board", and T81 from a refused offer; T60 a warehouse clear-out titled "Assassination" with a line of speech as its step. No debt is on record (200, 190, 150 in prose). |
| One person, several rows | T20-21, T35-36, T38, T58-59, T64-69, T80-84 | S1 | Whitnie Olsen / Esther; Figure 1 / Kurt Mendes; "Predator 1" from a simile; Man 1 / Darryl; Figure 2 / Lucia Fischer / Hank (codes K and M for one man); Olivia Haddad / Jenna / Daniela. |
| Fights | T40-41, T65, T67, T85-93 | S1 | Named attacks with no roll (`attack_not_found`, `attack_target_unknown_noun`); crit hits with no health change; aiming a pistol read as a melee attack and firing a rifle resolved as unarmed melee (`combat_for_aimed_check`); roll and prose disagree; 1-HP losses with no cause; enemies never hit back. |
| Save and prose in different places | T9, T23, T31, T33, T52 | S1 | Code travel applied while the prose stays; walks not filed; mid-tunnel jump back to the garage. |
| Power cost | T12, T74, T32/54/64 | S1 | Live Wire Sense cost 2, then 0, and 1 energy fell on turns with no power used. |
| Clock | T90 | S1 | A 6-minute turn rolled the clock to midnight. |
| The narrator speaks, acts and decides for the player | 19 rows | S2 | Juno's words rewritten most turns; T57/T59 sign, pay and leave in one turn; T81 refuses a job for her; T97 drinks the flask she bought. |
| Prose | 71 rows | S3 | Continuity and scene resets, line echoes, codes and engine text in prose ("button options below", "are added to your inventory"), fog and rain in a dry world, a family's dam that is the Ledger's. |

## What worked

No fallbacks or stalls in 100 turns; a sale (3 caps, hinge removed); purchases moved the purse exactly; two debt
payments settled; code travel (T51, T70); searching the warehouse filed its finds (T63); sleep restored HP and
energy twice; Live Wire Sense ran; the seed and mle changes caused nothing seen.

## What this run says

The money work holds for coin sales and purchases but not for **jobs in a one-unit currency**: the quest
reward path still thinks in legacy gold, a ×10 error on every payout (fix at the one place: the quest row's
reward in base units, as the purse already is). The op-placeholder and op-format echoes are one class:
text that is the contract's own wording, not story, reaching row names. The open families from fantasy100
(stated payments, people rows, fights without a row, places, agency) all showed again. No fix was started.
