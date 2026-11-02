# Qwen3 30B-A3B, Sonnet as the player, the caps wasteland again: 100 turns in Rustwater (2026-11-02)

Stell: "please begin testing with new model, get general metrics, speed, time, token limits, and how well it
does in morkyn, do a 100 turn test." The model: **Qwen3-30B-A3B-Instruct-2507, unsloth UD-Q3_K_XL (13.8 GB)**,
a mixture-of-experts model (30B weights, ~3B active per token, no thinking mode), new in the catalog. It is
larger than the RTX 4070 Ti's 12 GB, so it loads split (8c6b723): 22 of 48 layers on the GPU, the rest in
system RAM (14 GB machine, the VM closed). Same world, setup and brief as the Hermes waste100 run
(hermes-waste100-findings-2026-10-29.md) so the two compare: Juno Vasquez in Rustwater, bottle caps, four Sonnet
players with 25 turns each, playing straight. Build: main at 3137074 plus the working tree of 2026-11-02 (the
uncommitted currency / quest parser / rng work), so the build is not the Hermes run's either.

Evidence in `docs/showcase/qwen30-waste100-2026-11-02/`: `faults.md` (234 rows by the four players),
`player-notes.md`, `turn-digest.md`, `timings.jsonl`, `setup.json`, `player-brief.md`.

## Speed, time, token limits

| | Qwen3 30B-A3B (split) | Hermes 3 8B (waste100) |
|---|---|---|
| Setup to opening shown | 100.6 s (post-start passes 46.3 s, opening 54.2 s) | 28.1 s |
| Turn (n=95) | **median 56.8 s**, mean 56.8, p90 68.8, max 82.6, min 34.6 | median 13.0 s, p90 17.7, max 23.5 |
| Wait / sleep (n=4) | median 53.4 s | median 10.7 s |
| Model calls per turn | 11.4 | ~11-13 |
| Fallbacks, stalls, errors | 0, 0, 0 | 0, 0, 0 |
| Wall clock, 100 turns | 6,576 s (1 h 50 min) | - |
| Context window (auto) | 14,336 tokens = the full contract | - |
| Narrator prompt | 30.9k-35.7k chars (~7.7-8.9k tokens), flat across the run | - |
| Generation / prompt read (bench) | ~28 tok/s out; 7,745-token prompt read + 50 out in 14.7 s | - |

Where the time goes: the narrator call is 75-80% of a turn (T2: 42.4 of 55.4 s). The ~10 small asks take
0.3-2 s each, as on the 8B. Turn time follows the reply length (median 1,953 chars), not the world's size;
the narrator prompt did not grow. The split costs RAM: ~4-5 GB of system memory held while loaded.

Turn-time idea for later (Stell: issues first, turn time later): the narrator re-reads ~8k tokens of
contract every turn and the small asks in between evict llama.cpp's prefix cache; keeping the contract's
KV state (a saved state or a second context for the small asks) could save ~10 s a turn. Not tried.

## Faults: 234 rows (92 S1 state, 44 S2 player's agency, 98 S3 prose)

Per player: P1 40 (9/6/25), P2 68 (25/16/27), P3 73 (38/11/24), P4 53 (20/11/22). Hermes waste100: 158
(68/19/71). Row counts depend on the player and the build changed, so they are not a clean comparison; the
families are, and they are the same families.

Checked against the turn records (coordinator): T11 purse 288 -> 648 is a **job paid on narration**: Q2
`step_done` paid +360 caps (`settled 15`, `source parser`) from the line "Or I could tell Maren it's cleaned
up", a hypothetical; T17 Q1 paid +12 the same way; T24's 30-cap payment settled exactly (660 -> 630). T98
`attack_found` on Raj Kelly (L) with the engine's own result line, no npc health in the delta.

| Family | Sev | Finding (players' rows; turns in faults.md) |
|---|---|---|
| Jobs paid on narration, filed from chatter | S1 | Pay from hypotheticals and board postings; a dozen job rows from debt talk and refusals ("calculating remaining debt", "Debt Check Discussion"); pay reported done got nothing (Q2, Teresa). Engine side (quest parser), as on Hermes. |
| Stated sales and pay not settled | S1 | Rosa's 5-cap sale (T42-45), the board sale at 10 (P4), Teresa's pay ("360 capsules", "six discs") moved nothing; a knife bought was taken *from* the inventory (T52-55). What settled: debt payments 30, 20, 40 and two purchases. |
| No debt on record | S1 | The 200-cap debt exists only in prose: 175, 3,600, 180, 360. |
| Prose-only creatures and people, so fights hit nothing | S1 | The masked stranger, a rag figure, Mira, the dogs had no rows: `attack_target_unknown_noun`, no attack line, no health. The only strike that ran was on a filed person (T98). |
| Moves to open ground not filed | S1 | Suburbs, tunnels, the old school and the gas towers named in prose, `after.location` unchanged (T56, T60, T66, T70, P4); places minted from name drift (Comet -> Compass). T80 `#L` and T82/T92 walks did move. |
| Finds not filed | S1 | Valve, pipe, Neuro-Regen tube, a dropped packet never reached the inventory. |
| One person, several names | S1 | Lena -> Rosa, Chiara -> Quinn, the wounded woman Ana -> "Paula"; town people appear in every scene wherever it is. |
| Dice rolled, not applied | S1 | XP and karma band rolls (T47, T48 and later) never applied; failed persuasion (d20 2, 2, 5) still got what was asked. |
| The narrator speaks and acts for Juno | S2 | 44 rows: her lines written out, a refusal and moves decided for her. |
| Prose | S3 | Snow and sleet in a dry-dam world, `[[E2]]` codes and "not on the list" roster wording leaked, "unskilled with Melee: you injured your own eye" (T62), sleep never narrated. |

## What worked

No fallbacks, stalls or errors in 100 turns on a split load; the full contract fit every turn; debt payments
and purchases moved the purse exactly; `!wait` sleep and wait (clock, HP, energy); `#L` code travel; `!I5`
and two codes in one line; Live Wire Sense cost 1 energy; the engine's attack line on a filed target. The
prose reads richer and stays in the scene (T40, T82 in turn-digest.md).

## What this run says

1. **The bigger model did not move the fault families.** Money, jobs, people, places and fights fail the
   same ways as on Hermes, because they are decided by the engine's readers (quest parser, transaction
   settle, roster, movement), not by how well the narrator writes. Swapping the model is not the fix for them.
2. **It is 4.4x slower on this machine** (56.8 s vs 13.0 s median) because 26 of 48 layers run from RAM.
   On a card that holds it all it would be near 8B speed; here it is not.
3. **Prose is better, agency is not.** The scenes read better; S2 rows went up (44 vs 19, different players).
4. Recommendation: keep Hermes as the default; keep the 30B in the catalog as an option for bigger cards;
   spend the next work on the engine families above (job pay on narration and from chatter first).
