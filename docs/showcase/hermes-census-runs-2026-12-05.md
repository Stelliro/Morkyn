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

## Run 3 (10 turns, build 4c8c0d7, same map): real people in the scene

With street life, name repair by class and the wider binder. Census 341,238 people in 30.1 s; no
fallbacks, no exceptions; turns 9 to 29 s, the opening 50 s. The opening seated 8 people with 7
others and named the real baker and smith ("Amabilia Draper is hard at work in Cropper's Bakery ...
Efa Knight works at Hazelrigg's Forge"); the bailiff and the tinker the narrator showed were bound
to the real bailiff (Lapo Darcy) and tinker (Sabine Botfield). The save ended with **16 people, all
the engine's**, none renamed, re-gendered or re-employed (one pronoun write refused by the lock),
and the bakery on its real plot with its real keeper and oven hand.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| D1 | A figure only talked about, bound to the wrong person | T2: asked about "the woman selling from the cart" (the tinker), the model named her "Elara, a wandering herb-woman"; the binder's last rung took the baker, and the name swap made the bailiff say the baker deals in poisons. |
| D2 | A figure inside a venue bound to someone from another building | T4: the bakery's "older woman in a white apron" (op: "Petronel, cook") became the keeper of a tavern down the street, who then wandered the story for three turns. The baker herself was at hand. |
| D3 | Pronouns against a locked identity | Orenge Bouchard is "she" in the save; the prose wrote "he" in T8 to T10. The save held (`identity_refused`); the prose was not corrected. |
| D4 | Two town names | "Thornhallow [[L1]]" and "Larkby [[L2]]" both in the story. |
| D5 | Engine text in prose | T3 ends with "SabineBotfield = Sabine Botfield [[I]] (@Csabine_botfield, I, NPC), ..."; T4 "You have 20 gold." An older class. |
| D6 | The story acts for the player | T4 buys bread and a pie and leaves the shop for the player; several smaller ones. An older class. |
| D7 | Invented shared past | "hello again", "last night's conversation" on day one. An older class. |

C1 to C5 of run 2 did not come back. D1 to D4 are being fixed by class; D5 to D7 are logged.

## Run 4 (10 turns, build 6533742, same map): the census holds

With the scene-aware binder, venue counters, locked pronouns mended and one town name. Census
341,238 people in 29.3 s; no fallbacks, no exceptions; turns 8 to 18 s, the opening 51 s. The save
ended with **13 people, all the engine's**, one town name ("Thornhallow" throughout), nobody
renamed, re-gendered or re-employed, no figure bound to the wrong person. The bakery's counter
woman was the baker; her oven hand was named when the player went in. D1, D2 and D4 of run 3 did
not come back.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| E1 | Name repair cuts true sentences | Four cuts: "Don't" (a contraction) taken for a name; "Cropper's" and "Hazelrigg's" (the short names of the bakery and the forge) taken for people. The new work's own fault. |
| E2 | Pronouns against a locked identity, the remainder | Efa Knight is "she"; "He sets aside the hammer" was mended, but "he" inside another person's speech about her (T7) and in a sentence with "you" (T8) was left. |
| E3 | Leaving a venue is not applied | T8: "step back out onto the street" in line and prose; the save kept the player in the bakery, so T9 was told inside it. A save fault in movement. |
| E4 | A purchase pays the wrong person and grants nothing | T6: "2 copper pass from your hand to Austin Truelove" (the oven hand, not the keeper being spoken to); no bread roll in the inventory. A save fault in the Clerk. |
| E5 | Unbound figure at a closed door | T10: "a heavyset man with grizzled hair steps outside" the closed tavern; prose only, no row. Logged. |
| E6 | The story speaks for the player | T2, T3 and T6 write the player's lines out and add to them. An older class. |

E1 to E4 are being fixed; E5 and E6 are logged.

## Run 5 (100 turns, build af6f200, same map): the long run

Four Sonnet players in turn (25 turns each), playing straight: two nights slept, a job done, shops,
a tavern, an attempted walk to the next village. Recording: `2026-12-05-census5-100`. Census 341,238
people in 28.9 s. **No fallbacks, no exceptions, no empty turns; median turn 13.1 s, longest 43.5 s,
24.7 minutes of turns in all.**

The census held for 100 turns:

- 66 people in the save: 65 census people, **every one with the name and pronoun the census gave
  them**, and one numbered stand-in ("Clerk 1"). The identity lock refused 3 writes.
- The days rolled out of sight: 37 born and 43 dead across 189 tiles on the first night, 31 and 27
  on the second (`census_days_rolled`).
- Pronouns against the save were mended in 32 sentences and left in 4 (two people in the sentence).
- Name repair acted 4 times in 100 turns (3 cuts, 1 fill), all four wrong (below); run 4 had four
  wrong cuts in 10 turns.
- One town name throughout. Leaving a shop moved the player each time it was asked.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| F1 | One venue filed twice | "Twice-Blessed Spindle Ironworks" / "... Smithy", "Red Thimble Inn" / "The Red Thimble", "Sadler's Scribe Office" / "Sadler's Scribe": two rows, two plots, two codes each; scenes drift between them and each has its own staff, so the inn had three keepers in the telling. A save fault of the new work. |
| F2 | Name repair's four acts were wrong | "Hail," swapped for the speaker's own name (T1); "Northcott Guildhall" and "Halfpenny Bride" (places) cut as people; a stranger's own introduction ("I'm Bertram Jessop") cut. |
| F3 | A figure bound across kinds | "Nell, a keeper" at the inn bound to the smith (T23); "Giles", a boy, bound to the water carrier (T81); "Juliana Brewster, owner" to a resident. |
| F4 | A held person follows the player | After T81's bind, Swein Courtenay (water carrier) stood at the forge, in the bakery and at the jeweller and answered for each of them ("a water carrier with you" pasted into the prose, T88). The hold that keeps a bound person "with you" does not end when the player leaves the place. |
| F5 | Two people's names run together | T95: "I am Aymer Brewster [[AZ]] Lyle [[BF]]": an alias swap wrote one person's name into another's. |
| F6 | The keeper at hand is not the one the player knows | T85: the jeweller's is kept by Moakad Stoarrhand while Edgar Cotton, the jeweller met there on day one, is elsewhere; T83: the bakery at night has nobody (right by the clock) and the prose invents a sister. The save is right; the narrator is not told where the known person is. |
| F7 | A story-only person | "Elias Hobb", an old man who answers a house door (T72), has no row: the knock was not bound to the household. |
| F8 | The journey out of town did not happen | T88 to T93: six turns of "I walk the road to Halfpenny Bridge"; the save shows "Outside Thornhallow" for one turn and the town again. Nobody of another settlement was ever handed. Movement, not the census; the census in a second town is still untested live. |
| F9 | Money does not move | The purse's gold figure reads 12, then 13 from T62, through rooms, meals, a ring (granted), wages and a job's pay. The Clerk; an older class. |
| F10 | Jobs pile up | 21 job rows, 17 never taken, the same title filed three times. An older class. |
| F11 | Prose | The story writes the player's lines (most turns of the last stretch), time of day drifts in the telling, a few cut sentences, "[... continuation...]" once. Older classes. |

F1, F2 (the fill) and F3 were seen by turn 25 and are being fixed; F4 to F7 are next.

## Run 6 (20 turns, build 9a4c572, same map): a check of run 5's fixes

One Sonnet player on a script built to touch each fix. No fallbacks, no exceptions; median turn
11.5 s. 27 people in the save, all census people with their own names and pronouns. The inn was
filed once, as "The Red Thimble" on the grid's Red Thimble Tavern plot (`venue_plotted`, rule
`grid_name`): F1 held. Name repair cut nothing. The narrator was told where an absent person was
twice (`whereabouts_told`).

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| G1 | A walk said with something else is not made | The player's lines joined a walk and a question ("I go to the bakery and ask the person at the counter their name"). The engine read the line as conversation (`walk_inside_another_intent`, destination "(new place)") and made no move: **the save kept the player on the start street for all 20 turns**, so the smith answered at the bakery and the jeweller's and a rag seller on the street was told as the jeweller. Run 5's players mostly walked in a line of its own, which is why it did not show there. Movement; it decides who the census hands, so it is fixed first. |
| G2 | The binder's memory merges different figures | "A man", then a lad "about ten years old", then "Reinald Brooke" at a house door all became Donnchad Coldwell; a lad was bound to a bailiff (the child rule missed "lad ... about ten"), and another lad was filed as a numbered outsider. |
| G3 | Name repair wrote a name into a sign | "Thornhallow Jeweller - Fine Jewelry and Artisanal Goods" on a shop sign had "Fine Jewelry" replaced by a person's name. |
| G4 | A venue role bound by where the player stands | "Finn, the keeper" at the tavern door was bound to the smith, because the save still had the player at the forge (G1). |
| G5 | The journey | "I walk the road to Greyby" arrived in one turn of prose; the save did not move. Not built (QUESTIONS_FOR_STELL.md 20). |

G1 to G4 are being fixed.

## Run 7 (20 turns, build 47e43ef, same map): walks joined to questions

One Sonnet player whose lines mostly join a walk and a question. No fallbacks, no exceptions;
median turn 13.6 s. 26 people in the save, all census people with their own names and pronouns;
each venue filed once on its real plot. **G1 held: the joined lines moved the save** into the
forge (T1), the bakery (T3), back to the street (T6), the forge (T10) and the bakery (T19). The
binder acted once and was right ("Baldric Haverill, keeper" at the Red Thimble became the tavern's
own keeper, Arnulf Brereton); holds ended twice when the player left; name repair cut and filled
nothing (three introductions left for the binder).

The save is right; the telling is not. By class:

| # | Class | What the run showed |
|---|---|---|
| H1 | People told where they are not | The smith serves at the bakery counter (T3, T4); the baker is "the first person on the street" outside her own shop (T6), walks up at the jeweller's (T9) and calls out inside the forge (T10). To be traced: what the narrator was handed each turn. |
| H2 | An invented name tacked on | "The name is Jasper." ends T1, T13 and T14 for the smith the same turn tags as Efa Knight; "'Leofric,' you greet her" (T2). |
| H3 | The Clerk's seller is not in the room | T4, in the bakery: the engine's line "Efa wants 50 silver for that one, not 2 copper": the smith chosen as seller of a bread roll. |
| H4 | Waiting for a place to open | T15 "I wait until the tavern opens", T16 "I go into the Red Thimble": the save stayed on the street to T18 and the prose flips between inside and "closed until eleven". |
| H5 | A knock from inside | T12, inside the forge, "I knock on the door of a house nearby": the save stayed in the forge, nobody bound. |
| H6 | Prices | The Clerk now reads a one-sentence purchase and haggles, at the reference price: 50 silver for a bread roll and for a mug of ale against "2 copper" and "3 copper" (QUESTIONS_FOR_STELL.md 19). |
| H7 | Prose | The story writes the player's lines in half the turns; a few cut sentences. Older classes. |

H1 to H5 are being fixed.

## Run 8 (20 turns, build 9e0db20, same map): the people of the place

Same shape of player as run 7. No fallbacks, no exceptions; median turn 13.3 s. 22 people in the
save, all census people with their own names and pronouns. H1, H4 and most of H2 and H3 held:
the walk's end was handed six times (`walk_end_handed`) and the smith stayed at the forge and the
baker in the bakery when the player walked between them; "I wait until the tavern opens" moved the
clock to 11:00 and the next line went in; "Magda" and "Annora" at the bakery counter became the
baker, a "scribe" on the street became a real scrivener and stayed her; name repair cut nothing.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| I1 | A price asked is invented, then refused | T4: asked the price of a roll, the narrator (handed no price) said "one silver coin"; T5: "I buy a bread roll for one silver coin" was countered at the engine's 50 silver and settled nothing, while the prose sold the roll. The scene's price reader filed the offer under the item "two". T16: asked the price of ale, no price told; T17: two copper refused, "50 silver". No purchase has settled in eight runs. |
| I2 | Whoever answers is whoever the narrator knows | T11: a knock on a house is answered by the baker; T18: "a patron" is the tavern keeper again, as a man. The narrator was handed nobody for the role. |
| I3 | An alias swap rewrote a shop's name | "Brida Hazelrigg" bound to the scrivener; the forge then read "Leofgyth Lindley's smithy" (T13 to T15). |
| I4 | Pronouns against the save, the misses | The scrivener (she) is "he" in T8 and T10, the tavern keeper (she) "he" in T15. |
| I5 | Prose | The story writes the player's lines; a question unanswered (T2); the name line tacked on though the name was already given (T1). |

I1 to I4 are being fixed: the engine answers a price asked and settles a buy at that price, and
picks who answers before the draft.

## Run 9 (21 turns, build 58318dc, same map): the first purchases

No fallbacks, no exceptions; median turn 12.4 s. **Purchases settled for the first time in nine
runs**: a bread roll (coin out, "bread roll" in the inventory), and ale the designed way: the
price asked by name ("Arnulf, how much is a mug of ale?"), the engine's fact told ("He asks 50
silver for a mug of ale."), the buy at that price settled ("mug of ale" in the inventory). Walks,
the wait until the tavern opened and the entry applied; the walk's end was handed five times; an
invented "tapster" became the tavern's own keeper.

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| J1 | **The model made a person** | The save has "Quentin Fowler, alchemist's runner" with no census link. T19: "I turn to a patron": the tavern, just opened, had nobody who is not staff (`addressed_none_here`), the narrator invented one, and a filing path put him in the save. The census's one guarantee; fixed first, at the insert. |
| J2 | The street pick chose nobody | T7: "the first person I see" was the smith already met, though a drover and a rag seller stood in the street. |
| J3 | A closed door answered by whoever is known | T13: the smith's face peers out of the closed tavern. |
| J4 | A price asked of someone described | "I ask the young woman how much a bread roll costs" was read as the item "young woman how much": no price handed, the narrator said "two coppers" and the roll sold at that. Same with "the tapster". |
| J5 | Name repair cut an introduction | "Tilda, dearie. Tilda Glover. And who might you be?" |
| J6 | Prose | The place told wrong twice (a bench outside while the save is inside); the story writes the player's lines in most turns; the keeper's looks change turn to turn. |

J1 to J5 are being fixed.

## Run 10 (100 turns, build 13f0411, same map): the second long run

Four Sonnet players in turn (25 turns each), playing straight with lines that join a walk and a
question: three days in town, shops, two jobs, the tavern, two nights. Recording:
`2026-12-05-census10-100`. **No fallbacks, no exceptions, no empty turns; median turn 13.6 s,
longest 46.5 s, 26.5 minutes of turns.**

Against run 5 (the first long run, build af6f200):

| | Run 5 | Run 10 |
|---|---|---|
| People in the save | 66: 65 census, 1 numbered stand-in | 72: 71 census, 1 engine-made outsider |
| Census people with their own name and pronoun | all | all |
| Rows the model made | 0 (one story-only person) | 0 |
| Venues filed twice | 3 | 0 |
| Name repair's acts | 4, all wrong | 0 cuts, 0 fills; 7 aliases, 2 swaps |
| The player's place follows the line | walk alone: yes; walk joined to talk: no | yes |
| Purchases settled | 0 (one item granted unpaid) | 10 Clerk settlements; 3 quotes |
| Jobs | 1 filed and completed, not paid | 1 filed, completed and paid |
| Who answers picked by the engine | none | 6 |
| Where an absent person is, told | none | 16 |
| A walk's end people handed before the draft | none | 18 |

What went wrong, by class:

| # | Class | What the run showed |
|---|---|---|
| L1 | Known people told as standing by | T76, T79: four or five people the player has met are "sitting outside" the bakery or "nearby, listening intently" inside the jeweller's; T26: the keeper answers as the patron asked for; T69, T70: the rag seller is both stalls at the market. To be traced: what was handed. |
| L2 | The Clerk's edges | "rate x1" in the inventory (a room's rate taken as a thing); one loaf granted as "plain loaf of bread" and "loaf x2"; a price the narrator made up kept as the seller's standing offer and quoted back ("Two silver, friend" beside the engine's "asks 1 copper"); a room paid to two people who were not the keeper (T73); "There is no one here to hand it to." and "You do not have 60 gold to pay." told inside scenes that then sell anyway. |
| L3 | The engine-made outsider's trade is "loc" | A field word of the model's line taken as the trade. |
| L4 | "I count my coins" gets no number | T49, T74, T75. The purse is not handed as a fact for the line. |
| L5 | A job paid without the work | T79 to T84: a box to fetch from the guildhall; "There is no box here to take"; the jeweller pays 5 gold all the same. The contested-end design is not built (QUESTIONS_FOR_STELL.md 21). |
| L6 | Jobs pile up | 21 rows, 18 never taken, titles repeated. An older class. |
| L7 | Not a fault | "Mr Ashcombe", "young man", "lad": the setup file has the player as male and the narrator was right. The players were briefed that Wren is a woman; that was the brief's error. |
| L8 | Prose | The story writes the player's lines in most turns; time of day drifts against the clock; looks and side trades of people change in the telling (the tavern keeper's wife "a baker"). Older classes. |

L1 to L4 were fixed the same day (26b5ae1's cherry-pick), all but the story's price kept as the seller's price (L2), which waits on the reference prices (QUESTIONS_FOR_STELL.md 19).

## Run 11 (20 turns, build 2c34a03, same map, 2026-12-06)

One Sonnet player, lines aimed at run 10's fixes. Recording: `2026-12-06-census11`. No fallbacks,
median turn 12.7 s. 26 people: 25 census (names and pronouns their own), 1 engine-made outsider.

Held: the loaf was quoted, bought at the price told and not granted again on "I take the loaf"
(`clerk_take_already_bought`); the room was paid to the keeper (3 silver, purse 119,998 to 119,698
units); people out of view were kept out of the handed place 8 times; "someone else" excluded the
partner and picked a carter; both coin counts were handed as a fact ("Your purse holds 11 gold,
99 silver, 98 copper.").

| # | Class | What the run showed |
|---|---|---|
| M1 | A handed fact the narrator leaves out | Both coin counts (T6, T20): the fact was handed, the story gave no number. The pick of who answers was handed and not written at T12 (a carter picked, an unnamed spice seller told) and T18 (an outsider made, a nameless man told). |
| M2 | The keeper's pronoun flips | Orenge Bouchard is "he", "she", "he" from T15 to T20, a bearded man in one turn; the pronoun repair acted 9 times. To be traced against the census sex. |
| M3 | The engine-made outsider's name and sex disagree | "Wilmot Tolley", sex female, made for "the patron at the next table". |
| M4 | People met stay beside the player | T10 to T14: the sedan bearer "at your side" at the market and the tavern door, the rag seller "across the way" at the tavern. To be traced: a hold that follows, or prose. |
| M5 | Not a fault | The walk to the market was made (the player's street point moved); the sentence quoted was the turn before. |
| M6 | A nickname cut with the sentence | T12: "I'm Marjorie Cropper, but most folks call me Marjorie or just 'Mags' these days." cut for "Mags". |
| M7 | Prose | The story speaks the player's lines (T2, T17, T19); a closed tavern opened by a wine seller (T13); "Evening" at 11:00. Older classes. |

## Run 12 (20 turns, build 27e3a65, same map, 2026-12-06)

One Sonnet player, lines aimed at run 11's fixes. Recording: `2026-12-06-census12`. No fallbacks,
median turn 14.0 s. 23 people: 22 census (names and pronouns their own), 1 engine-made outsider
(a traveller, made for "the patron at the next table", who gave her name).

Held: both coin counts showed the sum (the engine added "Your purse holds 11 gold, 50 silver."
both times); the five picks were five different fitting people (a water carrier, a drover for
"someone else", a rag seller and a pie seller for the two stalls, the outsider); the loaf was
quoted at the engine's 50 silver and bought at it; holds ended 4 times on walks.

| # | Class | What the run showed |
|---|---|---|
| N1 | People from elsewhere told inside the tavern | T12: the baker "looks up from her baking ... 'What brings a mage to my bakery?'" and the rag seller "sidles over", in the Red Thimble. To be traced: handed, or prose. |
| N2 | A room at the price told did not settle | T13 "two silver coins", T14 "I'll take the room for two silver.": nothing paid; purse 115,000 units before and after. |
| N3 | A known person introduces themselves under another given name | T1: "That's Nesta Knight to you" from Efa Knight (left for the binder as an introduction). T18: the baker told as "Lucette Cropper"; two sentences cut for "Lucette", one of them the player's greeting. |
| N4 | A met person's pronoun in someone else's mouth | T8: the drover on the water carrier (she): "I've seen him around". |
| N5 | The engine's quote beside the story's own price | T3: "A loaf ranges from 500 to 1000 silver pieces" then the engine's "asks 50 silver". The save follows the engine. |
| N6 | Prose | The story speaks the player's lines in half the turns; the keeper's looks change turn to turn; "You have a copper in your pocket, and not even that." against a purse of 11 gold. Older classes. |

N1 to N4 were fixed on 2026-12-14 (tests/test_census_run12.py); N5 and N6 are open. None of the run 12
fixes has run on the 8B: Stell stopped the agent-played loop here ("dont run the playtest loop again
ill run the game next time for a playtest"), so the next live check is Stell's own playtest.
