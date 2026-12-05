# Census live runs on Hermes 8B (2026-12-05)

Short runs with `AI_RPG_CENSUS=on` (people made by the engine, docs/PremadePeople.md), Clerk on,
context 16384, Sonnet as the player, setup docs/showcase/thornhallow-setup.json. Recordings are in
`~/.claude/projects/-home-stelliro-STELLIROS-WORKSHOP-Morkyn/playtest-runs/2026-12-05-census<N>/`.

## Run 1 (8 turns, build c6271e1): the census never ran

The playtest tool started the game with no world map, so the opening's ledger says
`census_no_world_map`, no person was written, and all seven people were the model's. It is the
"before" picture: one man named twice (Mattias Moorcroft, then Eadric), a wine seller who was "he"
and "she" in one turn, a shopkeeper given the innkeeper's name. No fallbacks; turns 9 to 16 s.

Fixed in f0c0cc0: a new game with the switch on always has a map, the player stands on a real
street before the opening, and the tool can roll a map (`--world-preset`, `--map-seed`).

## Run 2 (10 turns, build 06b6812, forest_march seed 4242): the census in play

Census written at Start: 341,238 people in 189 tiles, 29.4 s. No fallbacks, no exceptions; turns 7
to 27 s, the opening 48 s. The save ended with **two people, both the engine's** (Albreda Butler,
porter, she; Flousan Viallmere, goldsmith, he) and one real building (Larkby Pawn Shop on its plot).
The model made no person row. That part held.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| C1 | A street has nobody | The opening seated 0 people at 08:00 on Stag Way. The model filled the gap with a "stocky man with graying hair", a man in livery, a cellarman, two carters, a stablehand; each was refused (`figure_refused`, "nobody here fits"), so they stayed in the prose as nobodies who never gave a name. |
| C2 | The binder is too strict, then wrong | A figure is refused unless someone of that trade stands at the spot. When it did bind, "Cuthbert Dale" (a man) was bound to Albreda Butler (a woman), and the prose kept calling him Cuthbert for four turns beside her. |
| C3 | Name lookup takes ordinary words for names | "May", "You", "He", "She", "Porter", "Fowler" (in the tavern's name), "Rooke Alley" (a street). Sentences were cut for them, a pronoun was replaced by a full name, and the player's own quoted line was cut. |
| C4 | Cut without asking when nobody is listed | With no person handed to the narrator, every unknown name's sentence was cut, removing an invented stranger's whole introduction. |
| C5 | A keeper not seated | At the pawn shop the narrator called the porter "the pawnbroker": the shop's keeper was not handed. To be traced. |
| C6 | Closed venue entered in prose | The tavern (open 11:00 to 02:00) was "reentered" at about 09:00 with a barman. Prose against a correct save; an older class. |
| C7 | Engine text in prose | "SUMMARY: ... SCENE: conversation GOAL: ..." at the end of turn 4; "FOCUS: NPC" inside a quote. An older class. |
| C8 | The story speaks for the player | Six instances. An older class. |
| C9 | Two town names | "Thornhallow" (the setup's) and "Larkby" (the map's) both appear. |

C1 to C5 are the new work's own faults and are being fixed by class: real residents outdoors in
the day plan (C1), a binder that looks wider and matches the sex the prose shows (C2), a name
detector that knows ordinary words and place names and swaps a bound figure's name without asking
(C3, C4). C6 to C8 are logged, not fixed here.
