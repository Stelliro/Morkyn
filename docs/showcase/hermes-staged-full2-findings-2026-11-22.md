# Full staged run 2 on Hermes 8B, Clerk on (2026-11-22)

Build 700e7e6. Hermes 3 (Llama 3.1 8B, Q4_K_M), context 16384, `AI_RPG_CLERK=on`, dice on, each stage
in its own temp database. Ten stages, 205 turns, report only (no code changed while it played).
No exception, no fallback and narration on every turn in every stage.

This is the second full run; the first (build d4144ce) is
hermes-staged-full-clerk-on-findings-2026-11-18.md. Four fix sets landed between them.

## Verdicts

| Stage | Turns | Result | Why |
|---|---|---|---|
| settings | 0 | passed | three random setups opened |
| people | 5 | passed | the person addressed stayed the target |
| relationships | 15 | passed | trust and attitude moved after talk |
| fighting | 50 | failed | 15 of 30 attack lines ran; no foe beaten |
| items | 50 | failed | the pack did not follow the prose |
| map | 20 | failed | marker and stored place split four times |
| skills | 20 | failed | own beats worked; a paid purchase gave nothing, a quoted remark walked the marker |
| factions | 20 | failed | own beats worked; a blow at a bandit hit a friendly drover |
| magic | 15 | failed | casting worked; a purchase charged 3 silver against a 4 gold counter |
| persist | 10 | failed | named state survived a reload; the slot drops five tables |

Skills and persist passed in the first run. The players probed different things this time, so the
change is not evidence of a regression; it was not checked turn by turn.

## What held from the first run's fixes

- People: the addressed person stayed the conversation target (failed in run 1).
- A typed place code went straight in (map T-code travel, skills, factions).
- Take, drop, give and sell went through the Clerk, one transaction a line.
- Jobs: offered, accepted, completed and paid (factions Q1, purse 120000 to 155400).

## Fault families

### Fights
- The attack ask answered "No." to plain attack lines ("I punch Elsabet @A in the stomach"); the
  engine unmade the blow (fighting T10, T11, T39).
- Unmade or blocked attack lines counted as quiet turns, so the fight closed while the player
  attacked every turn (fighting T11, T30, T42). No fight ended with a foe beaten.
- Energy ran 16 to 0 by T26 and never recovered; 12 attack lines were blocked while the prose
  showed blows landing, and three attacks still resolved at energy 0 (T38, T40, T45).
- A blow at an unfiled foe: "slash at the bandit" hit Margery, a friendly bystander (factions T15);
  the first punch at "the bandit" locked no target (skills T14).
- A held knife resolved as unarmed (factions T15, magic T11-T12).
- A stop-fighting line rolled an attack (factions T16); a peaceful spell opened an encounter
  (magic T2); the player's health fell 20 to 9 with no injury in the prose (map T11).

### Clerk, items and money
- Eating never removed the item (items T8, T14, T33, T37, T39, T49).
- Pay applied, take refused: the whole purse for no billhook (skills T11). Goods granted with no
  coin taken (factions T7, T20; map T5-T6). A stated payment filed nothing (items T10).
- Quoted prices were not filed; an offer was filed from the player's own lowball and charged
  (magic T9-T10). price_index and price_ledger stayed empty in the factions stage.
- A made-up debt emptied the purse on a turn whose line was a punch (items T23).
- Speech and grips read as takes: "Let me take the heavy end" (skills T2), "I grab Alditha
  Oldfield @D by the collar" (fighting T38); a price question read as a buy (skills T10). The
  refusal lines went into the prose.
- With items off the Clerk still inserted refusal lines and item_count dice rows were written
  (fighting T14, T17, T21, T35, T41).
- "Take off and drop" read as a take (items T15); double records for one pick-up (items T46,
  skills T4, factions T11); junk holdings from prose fragments, then leaked as engine text
  (items T1, T8, T10, T48; map T8).
- A sale settled while the prose showed a refusal (items T44). A fallen branch refused while the
  prose handed over the staff (magic T6). Pack looks listed invented contents.

### Map and movement
- The marker walked from the model's map_walk op with no direction in the player's line (map T10,
  T20; skills T20 from quoted speech; factions T15 from a fight line).
- A place set inside a town did not pull the marker in (map T13, T19; factions T17).
- Leaving town moved the marker and left the stored place (factions T13, magic T13).
- A rest line entered a place that was only mentioned (skills T18).
- The energy gate stopped the map button but not a typed line (map T13).

### Save slots, jobs, people, checks
- A slot does not carry trade_offers, price_index, price_ledger, dice_rolls or
  player_name_history (persist, after T6).
- Accepting @Q2 also activated Q1 (magic T5); a second job became a world fact (factions T18).
- A person minted from a possessive ("Leofric Goodwin's"), a second row for the same man, and
  shown codes deleted under the player (items T12, T16, T40).
- "the unnamed man" in prose (map T9, T12); an attitude stored with a stray quote (factions T6).
- A greeting or plain question rolled persuasion and lowered standing (skills T1; factions T2, T8).
- "Meditate for an hour" recovered nothing and moved the clock 6 minutes (magic T15).
- Four exceptions swallowed on every turn of the fighting stage (world.py `_json`,
  model_limits.py:288, world.py:2172 and 2179).

## Not exercised
- The death rule: stored and sent to the narrator, but nobody died and the player stayed at 20/20
  in the magic stage.

## Fixes
Four Opus fix sets, one per family, with tests from the recorded lines
(tests/test_staged_full2_*_2026_11_22.py). See CHANGELOG.md for what landed. None is checked live
until the next run.
