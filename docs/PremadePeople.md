# People made before the game (design, 2026-12-05)

Status: Stell's notes of 2026-12-05 are folded in (marked "Stell:"). Slice A (app/cast.py, app/census.py) is built, not wired. Slice B (app/day_plan.py: day plans, who is where, street meetings) is built behind AI_RPG_CENSUS and not read by the narrator yet. Todo id p0 (docs/TODO_NEXT.md).

Stell: "should we make all npcs before the game starts? that way its literally impossible for the
llm to change someones gender because the llm can never create an npc ... the llm can never
re-gender, re-name or re-occupy somoene, said people are spawned into buildings and such, trade
routes and all, how long it takes them to do things, what time they will likely be where".

## 1. The rule

The engine makes every person. The model never creates, re-genders or re-employs one.
The model picks who is in a scene from a list the engine hands it, and writes what they say and do.

Names. Stell: "this one is a bit difficult to agree on, maybe let the llm name them on first meet and
have a check for first meet, this way the 'never renames' stays true". Open, see section 6: the
engine's generator already gives everyone a name; the other way is that a person has no name until
first met, the model proposes one then, a check accepts it (not already used in this town, fits the
world's naming, a name and not a thing), and from then on it is locked. Either way nobody is renamed.

## 2. Why it is worth it

Runs 7 to 11 of the staged 8B test list about ten person faults each: one person as two rows, a
brewer recast as a male bartender, a job cut to "fencing", people from signposts and crowds. Each
round patched the matching of prose to rows. With no free-text people there is nothing to match.

## 3. What is already there to build on

| Piece | Where | What it gives |
|---|---|---|
| Town plots | app/town_grid.py | Every town cell has streets and plots; shop plots have a kind (bakery, forge) and houses exist as plots. Pure function of the seed. |
| Venues | app/venues.py | A shop is a place row with a keeper role for its kind. |
| Shifts | app/shifts.py | A work window per job from a template and the seed. |
| Paths and minutes | app/town_grid.py, app/town_moves.py | Walking time between two plots. |
| Names and pronouns | app/naming.py, world name pools | Seeded names; `npcs.pronouns` is already pinned once. |
| Cast slots | app/scene_cast.py (built, never wired) | The draft writes `{NPC_1}`; the engine binds the slot to a row. |
| Numbered unnamed | app/unnamed.py | Ghoul 1, Raider 2: engine-made rows for creatures and strangers. |

## 4. The design

### 4.1 Who is made, and when

Stell: "every house should be filled, though im not sure if its possible, im not sure what the cost
would be, i'd love to give it a try", and on when: "i think we should do it on world creation".

Measured 2026-12-05 with app/cast.py on three generated worlds: 41 to 50 settlements, 120 to 201
town cells, **219,000 to 380,000 people**, 13 to 26 seconds to generate, about 360 bytes a person
(roughly 80 to 140 MB if all are stored). So it is possible. What it must not do is put 300,000 rows
in `npcs`, the table every turn reads and matches against.

So two stores:

1. **The census**: everyone in every house and shop of the world, made at world creation into a
   table of their own (`cast`): id, name, sex, pronouns, age band, trade, workplace, home, traits.
   Read by place and hour, never scanned whole.
2. **The met**: a person moves into `npcs` (with stats, attitude, memory) the first time the player
   meets them. Their identity is copied from the census and locked.

There is no faceless crowd. Stell: "the point of the game is supposed to feel like the player is in
another world ... pointing out a crowd is low level enguagement ... if the player is to cause harm
upon these crowds ... they will be getting attacked by 'crowd' ... will both break the immersion".
A crowd is the census people whose day puts them on that street at that hour, so anyone in it can
be spoken to, robbed or fought as a real person with a home and a trade. Where the census has too
few (a road, a fair, a camp) the engine adds numbered throwaways ("we can always make a bunch of
blank slates, crowd npc 1, crowd npc 2"), the way app/unnamed.py numbers Raider 1 and Ghoul 2.

**Outsiders**: travellers, bandits, creatures. The engine spawns them from the road, the region
and the hour. Still never the model.

### 4.2 Identity is locked

Name, sex, pronouns, trade, workplace and home are written once by the engine. No op and no prose
changes them. A change of trade comes only from an engine event (an apprentice finishing, a death
leaving a shop empty). Attitude, trust and notes stay free to change, by the rules already built.

### 4.3 Where each person is

Each person has a day made from their trade's shift template plus personal habits drawn from the
seed: home, work, a meal place, an evening place, sleep. Example: the smith leaves the forge at
16:00 for the tavern, a 7 minute walk. At any minute the engine can say where each cast member
is: in a plot, or on a street between two plots. Nothing is simulated in the background; the
position is computed from the clock when asked.

A meeting on the street is a roll when the player's walk crosses a person's path in the same
minutes. The narrator is told who it is and where they are heading. Stell: "we should factor in
affinity, if high, higher chance, if low, lower chance. an avoidance factor": someone who likes the
player is more likely to cross their path, someone who dislikes them steers away.

### 4.4 What the narrator is given

For the player's place, each turn:
- **Here now**: the cast members present, with code, name, trade and what they are doing.
- **Known and not**: for each, whether the player has met them. Someone not yet met is given as a
  description ("the weaver, not yet met"), so the model does not use a name the player has not
  heard.
- **Nearby**: the plots on this street the player has identified, and those they have not.
- **Passing**: anyone whose path crosses here this turn, and where they are going.

### 4.5 What the model may still do

Write any scene with the people listed. Introduce an unnamed walk-on by slot (`{NEW_1}`): the
engine binds it to a cast member who fits the place and hour, or to an outsider, and fills in the
name. Give a person lines, moods and secrets. Propose stats with the engine, as now.

It may not write a name the engine did not give. A capitalised name in the prose that is on no
row is replaced by the bound person's name, or the sentence is cut (noted in the turn ledger).

### 4.6 Time

Apprentices arrive and finish on the calendar. People age and die, and shops change hands by engine
events. A body stays where the person died; in a city it is gone after a couple of in-game months.
Stell: "the ability to go back to the location that someone had died and select them to interact
with should stay (for instance: ressurection)": the death is kept as a record at that place after
the body is gone. NPC-to-NPC relationships are todo p1, after this.

### 4.7 The whole world runs, in sight or not

Stell (2026-12-05): "the render distance i was talking about was reffering to what the llm can
reference ... still running the whole world even out of sight should be possible with a database if
we structure it the correct way".

Two separate things:

- **Render distance** is only what the narrator is handed: the people here, near and passing
  (4.4), plus anyone a letter, a rumour or a conversation refers to, looked up by id.
- **The world** is everyone, stored, and it moves on whether the player is there or not.

Stell (same day), on how: "not an event queue ... generalized tile events through rng, in a world of
400,000 people, how many people are born a day and how many people die a day? use that to add values
to population based density and danger. as for the births and deaths, isnt it really easy to just
create a single or multiple characters?"

So the world runs by **tile**, not by person:

- Each town tile has a daily birth rate and a daily death rate, from its population, scaled by its
  density and its danger. Once a game day the engine rolls each tile: how many born, how many died.
  A few hundred tiles, so a few hundred rolls a day, whatever the head count.
- A birth is one new person made by the generator into a household of that tile. A death picks one
  person of that tile (the old and the endangered more often) and marks them dead. Both are single
  row writes.
- The rolls are seeded by world seed, tile and day, so a week away is caught up by rolling the seven
  days, and the same world gives the same history.

The numbers, for a world of 400,000 (yearly rates per 1,000 people; the pre-industrial figures are
the usual historical range, to be tuned in play):

| World | Births a year per 1,000 | Deaths a year per 1,000 | Births a day | Deaths a day |
|---|---|---|---|---|
| Pre-industrial | about 38 | about 32 | about 42 | about 35 |
| Modern | about 17 | about 8 | about 19 | about 9 |

By tile, pre-industrial: a dense city tile of 2,700 has about one birth and one death every four
days; a village tile of 300 about one of each a month. Danger raises the death rate (a plague
quarter, a border town, a raided road); density raises both a little.

What is stored: the tile's running numbers (population, born, died), and one row for each person who
differs from what the generator says (born since, dead, moved, met by the player). Everyone else is
still the generator's answer for their plot, so nobody has to be written at world creation.

Other out-of-sight changes (a shop changing hands, an apprentice finishing, a move, later feuds and
marriages) are rolled the same way: a daily chance per tile, then one person picked.

No model call is made for what the player cannot see. The model hears of it later as a fact (news,
a rumour, an empty shop, a new child in a house).

## 5. Build order

| Slice | What | Seen by the player |
|---|---|---|
| A | Generator: cast for a town cell from seed and plots (built: app/cast.py). Then the census table filled at world creation; identity locked at the writer | Everyone exists before you walk in |
| B | Whereabouts from the clock: day plans, "who is here now", street meetings | People are where their day puts them |
| C | Narrator context (4.4) and slot binding (4.5); NPC_NEW from the model refused | No invented people |
| D | Remove the code that guesses people from the story's words (see below), where the census replaces it | Nothing; less code |
| E | Outsiders by engine spawn; apprentices and time | Travellers and change over time |

Stell: "do all five". Each slice gets unit tests, then a staged 8B run. Old saves keep the people
they have; the census is generated around them and a met person is bound to a census seat where one
fits.

Slice D in plain words: today the model writes "a baker named Tom wipes his hands" and the engine
has to work out from those words whether Tom is new, or the baker it already has, or not a person
at all. Most person faults of runs 7 to 11 are that guess going wrong, and each fix round added
more guessing rules. Once the engine hands the model the people, those rules have nothing left to
do and are taken out.

## 6. Decided

Decided by Stell (2026-12-05): every house filled; everyone written at world creation ("try
writing everyone at world creation"); no faceless crowd; affinity moves the chance of a street
meeting; city bodies go after a couple of months but the death stays reachable; all five slices;
the engine names everyone, from large name registries by time period and theme (app/name_registry.py,
app/names/); the world runs by tile rolls (4.7).

### 6.1 A name the narrator writes without its code

Stell: "if the llm inputs a name without @C (can use name databases to check instead of relying on
checkers or chance) it should re-ask specifically pointing out the fault and editing just that part
... instead of re-writing the whole turn, we edit just that part by getting the llm read that part,
parties involved and filling in the text with the prefixed name".

1. **Find it, by lookup.** The engine scans the draft for name words. A word is a name when it is in
   the name registries or the census; no model ask and no guess. A name that carries its person's
   code is fine. A name with no code, or one that belongs to nobody here, is the fault.
2. **Ask about that part only.** One small ask: the one sentence, the people in the scene with their
   codes (name, trade, he or she), and the fault named plainly ("Garrick" is nobody here). The model
   answers with which listed person the sentence is about.
3. **The engine fills it in.** The engine puts that person's name and code into the sentence. The
   rest of the turn is untouched and nothing else is rewritten.
4. When the model's answer is not one of the listed people, the sentence is cut and the turn ledger
   notes it.

The answer is a pick from a list, the task the 8B does best, and the engine does the writing.

## 7. The census in a real new game (2026-12-05)

The first live 8B run with the switch on never used the census: the harness started from a setup
JSON with no world map (ledger `census_no_world_map`). With a rolled map the census was written,
but the player's start place (the setup's name, filed under the map's town) had no spot, so nobody
was seated until the player walked into a plot; a venue the story named got no plot and no census
keeper. Now, all behind `AI_RPG_CENSUS=on` (tests/test_census_start.py):

- **Start.** A new game with no world map rolls one that fits the setup
  (`census.preset_for_options`, seed from the campaign seed; about 0.6 s), made active and pinned.
  After the census is written the player is stood on the street of the map's town where play begins
  (`census_play.place_at_start`: the same placement and start-place filing the first turn's town
  plan makes), so the opening has a spot. The setup's start place stays the place the player is in,
  filed under the town (the existing rule); `spot_of` reads it as the street.
- **Seating** runs on opening and wait turns too. The opening writes one note, `census_start`
  (map, tiles, people, start spot, seated, others).
- **A venue the story names** (any new venue row, `world._upsert_location`) under the player's town
  takes the nearest free plot of its kind in the player's cell, a plot whose name the player has not
  read first; the story's name is kept. None free: `venue_unplotted`, kept as today.
- **Deaths in play** set `cast.died_day`, the tile's numbers and a `cast_history` row (note
  `in play: ...`); a rewind that revives the row takes them back. Seating after a move is added to
  the turn's rewind record, and the seating state is recorded on a turn begun off any tile.
- The harness takes `--world-preset <id>` and `--map-seed <n>` (tools/api_bridge_playtest.py).

The street was often empty: a street spot seated only people walking within 40 m (day_plan's
STREET_RADIUS_METRES), 0 to 2 people at most hours and 0 at the 08:00 start.

### 7.1 Street life (2026-12-05)

The crowd is still only real people, where their day puts them (app/day_plan.py, behind the same switch):

- **In the plan.** A householder's daylight hours at home are partly outdoors: a personal share of each
  period on the doorstep or before the house ("at the door", "hanging washing", children "playing", the
  old "sitting out"), one spell in three at a well a few minutes away. A trade with no workplace plot
  (carter, porter, runner, crier, water carrier, sellers and hawkers, sweeper, the watch) works a seeded
  round of shop fronts near home through its hours ("selling", "working", "on watch"). A stop outdoors is
  `"at": "out"` before a plot's door; `who_is_on_street` lists it beside the walkers.
- **Later evenings.** A share of adults stays out past bedtime on the nights they go (home by a late hour
  of their own, before midnight); a few regulars are at their drinking place every night until a fixed
  hour after midnight, up to closing. The calendar has no rest day, so work nights are not told apart.
- **What a street spot hands the narrator** (`day_plan.street_view`, `census_play.people_at`): people
  the player has met who are in view, then the keeper (else one of the staff) of each open venue whose
  door is within 40 m ("working at the bakery": the kind, not a name the player may not have read), then
  people standing or working in the street within 40 m, then walkers within 40 m. Eight in detail, the
  rest in `others_here`. At night (21:30-05:30) only walkers, the watch and open venues count; in heavy
  rain, storm or snow the householders idling outdoors are not handed.
- Measured on forest_march seed 4242 (people in view, day 1): the start street of Larkby (2,829 people)
  went from 0 / 1 / 2 / 0 / 0 at 08:00 / 12:00 / 17:30 / 22:00 / 03:00 to 15 / 20 / 12 / 2 / 0; a dense
  tile of Collmere (3,320) at its market hall from 0 / 1 / 0 / 0 / 0 to 14 / 17 / 9 / 4 / 0. Drinkers in
  that tile's taverns and inns at 23:00 went from 0 to about 230, at 01:00 from 0 to about 60.

### 7.2 Who a figure becomes (2026-12-05)

Census run 2 (docs/showcase/hermes-census-runs-2026-12-05.md, C2 and C5): every figure the model put in
an empty dawn street was refused, the one bind made a man ("Cuthbert Dale") of a woman, and the pawn shop's
keeper was never handed. Now (app/census_play.py `bind_figure`, tests/test_census_bind.py, behind the same
switch) a figure the prose or an op brings who is none of the handed people becomes a census person, the
first that fits the **sex the prose shows** (the proposal's own, a sex word in its description, else the
he / she after each mention; unknown fits anyone) and the **age word** (child, young, old; "graying" or
"middle-aged" is adult or older):

1. **The same figure as before** at this spot (a plot, or the street within 80 m): the same invented name,
   the same head noun with no describing word against it, or the player's line referring back ("the stocky
   man"). Kept in the settings row `census_figures`, rewound with the turn: six a place, forgotten four
   turns after the player leaves.
2. **A census name** the model wrote, if that person could be here (by the rungs below).
3. a. someone handed this turn of that trade; b. someone in view of that trade (a figure with no trade word:
   anyone in view); c. someone who belongs to this plot (keeper, staff, household), brought to the door
   (first when the player knocks or the prose is at a door); d. someone of that trade whose door is within
   80 m, then anyone of it in the tile, nearest home first; e. an outsider (a traveller or pilgrim, a figure
   the prose has from away, a creature, a hostile; also at inns, gates and markets when nobody fits);
   f. anyone in view of the right sex who is not another figure the story has shown here. Nobody: refused.

The person keeps their own name, sex and trade; a trade the prose gave that differs is noted
(`census/bound_trade_differs`) and left in the prose. A bound person is taken out of their day for an hour
and seated with the player, so the narrator is handed them next turn (name not yet known). Each bind is a
`census/figure_bound` note (rule, words, sex and where it was read, age, candidates); each refusal says why.

The keeper is at hand: inside a venue that is open, its keeper is seated even when their day has them out
for a moment. On a street, a venue the prose names there is in view for three turns whatever the distance
(the run's player was walked to the pawn shop in prose only; its door was 7 tiles off, past the 40 m view,
so only its porter, held with the player, was handed and was called "the pawnbroker").

### 7.3 What the scene already has (2026-12-05, census run 3)

Census run 3 bound four figures wrongly or let the prose drift (tests/test_census_bind.py, behind the same
switch):

- **The scene's own words.** After each turn the words the prose gave each person seated here ("Sabine
  Botfield greets a customer ... from her cart") are kept three turns in the figure memory (`scene`). A
  figure's pointer words (the line's or the prose's clause around its head noun: "the woman selling from
  the cart") and its kind of work decide rung a: same trade word 2, workplace kind 1, each shared scene word
  2; the same kind of work in another word (`TRADE_FAMILIES`: seller, cook, barkeep, watch, smith, healer,
  carrier, cloth, leather, wood, scribe, temple, from the trades app/cast.py gives) only after rung b's same
  word. T2's "Elara, a wandering herb-woman", asked about as "the woman selling from the cart", is the
  tinker at her cart, not the baker.
- **Rung f** takes people in view not yet handed first, and never anyone whose own work the figure's words
  contradict; when only they fit, the figure is refused (`figure_refused`, `contradicted`).
- **Inside a venue** a figure at the counter, behind the bar, at the oven, serving, or greeting the customer
  (or of the venue's kind of work) is its keeper or staff (rung v), also one held with the player. People
  from other plots (rung d) come in only when the prose brings them in (enters, walks in, a customer).
  T4's "Petronel, cook" at the bakery's counter is its baker.
- **Locked pronouns.** A census person's pronoun pin is never flipped to the prose (the lock refused the
  write, but the flipped pin had kept "he" for Orenge Bouchard, she). The existing mend now covers them:
  their own trade beside their name ("Orenge Bouchard, the tavern keeper") and the town grid's place names
  are no second person. Notes `pronoun_pin_kept`, `pronouns_fixed`, `pronouns_left`.
- **One town name.** At Start the map town where play begins takes the setup's start name, stored with the
  save (`census_town_names`) and laid over the map wherever the town is read (tile_world.get_map, the grid's
  plot and street names, day_plan's tiles); the setup's start row becomes the town's settlement row. The map's
  record and everything seeded stay as they were (the town grid still draws its names from the map's name).
  Not done for Start's stand-in name, a name another town has, or one that reads as a building or street.

### 7.4 One venue, many wordings (2026-12-05, census run 5)

Census run 5's first 25 turns (tests/test_census_start.py, tests/test_census_bind.py, tests/test_name_repair.py,
behind the same switch):

- **A venue named again in other words is the same venue.** The story filed "Twice-Blessed Spindle Ironworks"
  (on its own grid plot) and later "Twice-Blessed Spindle Smithy" (a second row on the plot "Thornhallow
  Ironworks"); "Red Thimble Inn" on "The Copper Ladle" and "The Red Thimble" on "The Ox and Mermaid", while
  the grid's own "Red Thimble Tavern" had no row. A venue name's distinctive words are its words less
  articles, the town's name and kind words (inn, tavern, smithy, ironworks, forge, bakery, shop, house and
  the rest of the venue kind words). A new venue name in the town (world._upsert_location) whose distinctive
  words are those of a venue row of the same kind family there, by its row name, its plot's grid name or an
  alias, is that row (`census_play.same_venue`; note `place/venue_same_words`); the new wording is kept as a
  place alias (the `aliases` table the place lookup reads). A name with no words of its own matches nothing.
- **The rule for an invented name and its plot.** A new venue takes, first, a free plot of the same kind
  family whose grid name has its distinctive words ("Red Thimble Inn" is the grid's "Red Thimble Tavern",
  and takes the tavern's kind and hours); else, as before, the nearest free plot of its kind whose name the
  player has not read. The story's name is the row's display name; the plot's grid name is kept as an
  alias of the row, so both find it, and a later invented name with the same words as either is this row.
  Nothing else about what the narrator was handed or where the player is walking picks the plot: a
  different name at a door is taken as a different building. An old save's duplicate rows stay as they are.
- **A role word is no trade.** A census person's role ("keeper", "staff") counts as a shared trade word only
  for a figure named by it alone ("the keeper"): a "familiar keeper" is not the smith whose role is keeper.
  A figure named by a venue role (keeper, innkeeper, barmaid, server, host, landlady, shopkeeper ...) of the
  venue's own work, at its door as inside, is its keeper or staff (rung v). Rung a takes a handed person
  whose own work is of another family than the figure's (a smith for a barmaid), with no trade word or
  workplace kind of theirs in the figure's words, only when two scene words point at them (score 4).
- **An utterance is no address.** '"Hail," she says' is a quote said, not a name called: a word that is a
  whole quote its speaker says, or a greeting or interjection a registry also holds as a name (hail, ho,
  grace, mercy ...), is never a name on a comma alone. A name repair never fills in the person the sentence
  says is speaking the quote as an address to themselves (`name_repair/left_speaker_own_name`).

### 7.5 Holds, children, knocks and whereabouts (2026-12-05, census run 5, F2 to F8)

The rest of census run 5's faults (tests/test_census_bind.py, tests/test_name_repair.py, behind the same switch):

- **A hold stays where it was made.** A bound or spoken-with person is held at the spot (`census_play.spot_key`:
  the plot, or the tile's street and the player's point on it), not the place row: the town's street is one row,
  so the hold had followed the player from the forge to the bakery, the jeweller's and the road. When the player is
  more than 80 m along the street or in another plot, the hold ends (`census/hold_ended`) and the person goes back
  to their day; a member of the player's party (`party_members`) keeps it. Someone spoken with on a turn that walks
  the player off the spot is not held at the new one. An old save's holds run out by their minutes.
- **A child word needs a child.** "boy", "girl", "child", "lad" and the like never bind to a grown person at any
  rung but a census name the model wrote; rung f used to read no age at all (it only kept a child out of a grown
  figure). With no child or young person in view the figure is refused (`figure_refused`, `child_word`). Other age
  words stay soft at rung f.
- **One name is swapped whole.** An alias swap never replaces a word of the alias inside another run of name words
  ("Reinald Colley" no longer turns "Jory Colley" into "Jory Fernando Lyle"). This turn's bound figure takes the
  fuller name the prose wrote ("Bertram" proposed, "Bertram Jessop" written), kept as an alias too.
- **Places and introductions are not cut.** A name before a landmark noun (Guildhall, Abbey, Keep, Ford ...),
  after a preposition of going or being somewhere ("bound for X", "to the X", "in X"), or a one-letter slip of a
  place on record or one the player typed ("Halfpenny Bride") is a place. Someone saying their own name ("I'm X")
  is left for the binder (`left_for_binder`, why "introduced"); the prose readers propose them.
- **A knock at a house is answered by its household.** A line that knocks or calls at a house (a lower-case house
  word) has the one who answers bound to a household of the house plots nearest the player (rung `house_c`), also
  when no op proposed them (`census_play.bind_knock_answer`, before the bound names are swapped).
- **Where the known person is.** A met census person the player's line names who is not at the player's spot is one
  line of `facts_to_keep`: "<name> [[C]] is not here: asleep at home (<place>)." (`world._census_whereabouts`,
  `census_play.whereabouts_facts`, from `day_plan.where`); someone awake at the place the line walks to is left to
  the walk.
- **The towns near.** With a line about towns, villages, travel or the nearest place, the narrator's map view has
  `settlements_near`: the map's three nearest settlements with direction and distance (km, days on foot).
  Walking between settlements is not built: the nearest is hundreds of kilometres away on this map.

### 7.6 Walks, children, bare nouns, named venues and signs (2026-12-05, census run 6)

Census run 6's faults (tests/test_census_start.py, tests/test_census_bind.py, tests/test_name_repair.py):

- **A walk then talk goes in.** "I walk to Cropper's Bakery and ask the person at the counter their name" walked to
  the door only, so the save kept the player on the street while the prose stood at the counter. A town walk whose
  later clause asks, greets, speaks, buys, orders or sees who is there (and not outside) goes in when the place is
  open; closed, it stops at the door as an asked entry does (`town_moves._talks_inside_after`). This is the town
  grid's rule, switch on or off.
- **A short name or a kind is a venue of the grid** (switch on). "the Red Thimble" is the grid's Red Thimble Tavern,
  "Cropper's" is Cropper's Bakery: the words after the going word, less articles, the town's name and kind words,
  are exactly a plot's distinctive words (its grid name, its filed row's name or an alias), one the player knows
  first (`town_moves._plot_by_short_name`). A kind with no plot of its own kind takes its kind family ("the inn" is
  a tavern), known first.
- **An age in years under fourteen is a child, and only a child fits** ("a young lad, about ten years old" had been
  bound to a young bailiff). A person noun (man, lad, child, stranger ...) is never a creature, and an unnamed figure
  of a bare person noun this turn is the figure of that noun already bound or refused this turn.
- **Bare nouns need more than the noun.** Two figures of a bare person noun (man, woman, lad, figure ...) are the same
  figure only by a describing word in common (the prose's words about the person count), the same name, or the
  player's line pointing back ("the man from before"). A knock at a house is answered by its household before anyone
  remembered, unless that one answered a door before.
- **A figure placed at a named venue is that venue's.** A venue-role, door or counter figure whose own sentences (or,
  for a role or door figure, the player's line) name a filed or known venue that is not the plot the player is at
  is bound to the people at that venue now, its staff first; with nobody there it is refused (`figure_refused`,
  "venue closed, nobody there").
- **Written words are no one's name.** A quoted span a sign, board, plaque, label, letter or inscription reads, says,
  has painted or carved, or proclaims is skipped whole; a venue's title after its name and a dash is the venue's;
  and a run whose only name words are plain English words, joined to words no registry holds ("Fine Jewelry"), is
  not sure and never asked.
