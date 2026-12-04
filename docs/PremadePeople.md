# People made before the game (design, 2026-12-05)

Status: design for Stell to check. Nothing is built. Todo id p0 (docs/TODO_NEXT.md).

Stell: "should we make all npcs before the game starts? that way its literally impossible for the
llm to change someones gender because the llm can never create an npc ... the llm can never
re-gender, re-name or re-occupy somoene, said people are spawned into buildings and such, trade
routes and all, how long it takes them to do things, what time they will likely be where".

## 1. The rule

The engine makes every person. The model never creates, renames, re-genders or re-employs one.
The model picks who is in a scene from a list the engine hands it, and writes what they say and do.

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

A town can hold 80,000 people, so not every head gets a row. Three tiers:

1. **The cast**: every shop, inn, temple, guard post and guild plot gets its keeper and staff
   (1 to 4 by kind); every house plot near a street the player can reach gets a household (1 to 4).
   Each has a name, sex and pronouns, age band, trade, workplace plot, home plot, and traits.
2. **The crowd**: everyone else. Never rows. The narrator may describe a crowd; nobody in it can be
   spoken to by name. Speaking to "a woman in the crowd" makes the engine draw a cast member who
   could be on that street at that hour.
3. **Outsiders**: travellers, bandits, creatures. The engine spawns them from the road, the region
   and the hour (as app/unnamed.py numbers them today). Still never the model.

A person is a pure function of the seed and their plot, the way plots are. So they "exist" from
the first turn; their row is written when the player's town cell is first entered (the start town
at setup). That keeps the save small and the rule true.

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
minutes. The narrator is told who it is and where they are heading.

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

Apprentices arrive and finish on the calendar. People age, die (a body stays), and shops change
hands by engine events. NPC-to-NPC relationships are todo p1, after this.

## 5. Build order

| Slice | What | Seen by the player |
|---|---|---|
| A | Generator: cast for a town cell from seed and plots; rows written on entry; identity locked at the writer | Shopkeepers exist before you walk in |
| B | Whereabouts from the clock: day plans, "who is here now", street meetings | People are where their day puts them |
| C | Narrator context (4.4) and slot binding (4.5); NPC_NEW from the model refused | No invented people |
| D | Remove the prose-to-person matching the fix rounds added, where the roster replaces it | Nothing; less code |
| E | Outsiders by engine spawn; apprentices and time | Travellers and change over time |

Each slice gets unit tests, then a staged 8B run. Old saves keep the people they have; the cast
is generated around them and a met person is bound to a cast seat where one fits.

## 6. For Stell to decide

1. **Three tiers** (cast, crowd, outsiders): right, or should every house on the map be filled?
2. **Rows on entry to a town cell**, not all at world creation: fine?
3. **A name the model invents is replaced or cut**: right, or should the turn be re-asked once?
4. **Start small**: slice A and B for the start town only, test, then the rest?
