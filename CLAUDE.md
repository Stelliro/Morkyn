# Mørkyn: standing decisions, requests and what to expect

Claude Code reads this file at the start of every session in this repo. It records what Stell
(the owner) has decided and asked for, so no session has to rediscover it. When Stell makes a new
standing decision, add it here in the same session (newest decisions go in the section they
belong to, with the date).

## The guiding rule for fixes: middle ground, never limit the LLM (2026-10-13)

"Fix the issue, however we do not want to limit the llm."

- A fix is an *attempt at a middle ground*: the engine keeps its facts straight (state, places,
  people, items, gold, dice) while the model stays free to write, invent and surprise.
- Prefer, in this order:
  1. **Better context and a clearer ask** (ship the fact the model was missing, say what a field
     is for). See "Prompts, not gates" below.
  2. **Reconcile the state to the prose** when the prose is reasonable (adopt the place the prose
     entered, grant the item the prose shows taken), instead of cutting the prose.
  3. **A narrow repair** of one exact bad shape (an op line, a leaked code) that keeps the rest of
     the reply.
  4. Only last, a **gate** that refuses or trims, and only for things that break the game (engine
     text, the player's agency, facts that contradict the state). Never a gate on style or ideas.
- Do not shrink what the model may do to make a bug go away: no banning new places, people,
  items or events because some were bad. Fix how they are matched and recorded.
- **Fix by class, not by phrasing** (2026-10-14): "we should already be fixing by class rather
  than phrasing ... i do not want to bloat the prompting." Name the fault class and fix it at the
  one place it is decided (state change vs prose evidence; where a scene ends; whose words and acts
  are whose; what triggers a check; engine text in prose). A regex for the one phrasing a run
  produced is a last resort and must be called that. Keep prompt additions minimal. Runs 30-43
  added ~35 phrase-level rules that should be folded into these mechanisms.
- **A task the model keeps failing is too hard: make that task simpler** (2026-10-17): "usually a
  task for an ai to commit that its having an issue with means that we need that specific task to
  be simpler." When the same call fails run after run (a field it fills wrong, a judgment it keeps
  getting backwards), split it, narrow what it is asked, or move the hard part to the engine,
  instead of adding another rule that catches its output afterwards.
- **Engine first; checkers, not narrator prompt lines** (2026-10-18): "fixes should be made with
  the game engine as a priority ... it's better to add more checkers or checkers with better rules
  that pass on instruction than editing the narrator's prompting as doing that dulls the responses
  on a small scale that could add up in the end." When a fact has to be decided (a job offered,
  a person present, a price agreed), the engine finds the candidate with keywords and its own
  records, one small model ask fills in the parameters from the one line found, and a second
  small ask checks the result against the turn's text (does this appear in the context, does it
  make sense to hand to the player). Only then does the engine act. The narrator's prompt stays
  as it is.
- **Stop loading the prompts; keep every ask simple and clear** (2026-10-21): "we really need to
  stop loading on the prompting of the agent however when we edit the promting or ask it
  something, we need to ensure that both are as simple but understood as possible". Prefer no
  new prompt text at all. When a prompt is edited or a small ask is written, use the fewest,
  plainest words that the model still gets right, one question per ask, and check it live on
  the 8B. Cut a line rather than add one.
- The player's own words and choices are theirs. The model must not act, speak or decide for the
  player, but it may describe the world reacting freely.

## Workflow decisions

- **Commit tested work every turn** without asking (2026-10-05). **Push, tag and release only on
  an explicit ask.** Commit messages end with the Co-Authored-By line from the session.
- **Push when it fits, without asking** (2026-12-15): "feel free to push all changes when you see fit from
  here on as we are at a stage where testing is not nessiserily needed, and we end up doing the tests we
  need to do before anyone has even played the game." This replaces "push only on an explicit ask" above
  and below. A push is still the `release` skill's procedure (next 0.11.x number, CHANGELOG section,
  APP_VERSION, tag), made on work that is merged and has passed the full suite; Stell is told after each
  one. (Claude's reading, told to Stell the same day: the version tag and the package build it starts on
  GitHub are part of a push here; anything beyond that, such as a 1.0 or a store page, is still asked.)
- **Controlled tests before a push** (2026-12-15): "we should run some controlled tests before we push to test
  if features were fixed and consistant." And, when a run was started while fix agents were still working: "we
  should wait for the sub agents to finish their fixes first." And: "you should be using the census." So before a
  push that changes play: all fix agents have reported and are merged, the full suite passes, then the scripted
  runs (tools/controlled_run.py on three map seeds, graded by tools/controlled_grade.py from the engine's
  records) pass with the pre-made people on; what fails is fixed and the runs repeated; Stell is shown the table.
  This is not the agent-played loop below (still off) and not the staged-playtest workflow.
- **0.11.12 is the stable release** (2026-12-15): "do not release this as WIP this should be the top release so
  far" and "ensure github is updated including readme". On GitHub it is marked Latest (not a pre-release); the
  README, changelogs/0.11.md, CHANGELOGS.md and docs/ai-content.md name it as stable, 0.11.4 as the one before.
  Later 0.11.x pushes are work in progress again unless Stell says otherwise.
- **Changelog and releases:** entries go under `## [Unreleased]` in CHANGELOG.md; the current batch
  is 0.11.x and the number only goes up. The full numbering, bump, tag and push procedure is the
  `release` skill (.claude/skills/release/SKILL.md, local only: skills are kept out of the repo
  and its history since 2026-10-28): load it before touching CHANGELOG.md,
  APP_VERSION or a tag. Push, tag and release only on an explicit ask.
- **docs/ai-content.md is the guide for LLMs** (2026-10-28): "make something so an llm can
  understand the project better ... in addition to updating the changelogs, just add the
  changelogs in that file". Every CHANGELOG.md entry also updates its condensed changelog
  (same commit); a new module, folder, route or rule that changes the map updates the map too.
- **Playtests: log only.** While Stell is playtesting, log each reported issue in
  docs/PLAYTEST_ISSUES.md (where, what, evidence, first guess at cause) and acknowledge. No fixes
  until Stell says testing is done (2026-10-05).
- **The agent-played playtest loop is off; Stell plays the next one** (2026-12-14): "dont run the
  playtest loop again ill run the game next time for a playtest". No agent-played 8B run (short
  stage or long) is started until Stell asks; the census fix/re-run loop ended at run 12
  (docs/showcase/hermes-census-runs-2026-12-05.md). Unit tests and the full suite still run. Same
  day: "please ensure all sub agents are using opus 5.5" (every sub-agent, `model: "opus"`).
- **Issue log: no duplicates.** One row per root cause; a recurrence gets a dated "Reopened ..."
  note on the existing row (2026-10-13).
- **Report my own mistakes plainly**, with the facts and what I did instead. Say when something
  is unverified or a test fails.
- **Test runs are watchable live** (2026-10-14). Stell wants to open the game and see each new
  turn as it happens. Start agent-played runs with `tools/api_bridge_playtest.py --viewer-port 8790`
  and give Stell the address (http://127.0.0.1:8790/); the page is read-only and repaints per turn.
  After a run, scratchpad-style `viewer.py <run dir> 8790` can keep serving the finished save.
- **Log everything a bug needs** (2026-10-14): "ensure logging to ensure we can debug all of it",
  and time between turns and setup to first turn must be captured for time estimates. Each turn's
  trace (`data/model_traces/turn-*.json`) has an `engine` block (app/turn_ledger.py): every save
  write with the code that made it, every exception the engine swallowed, refusals as notes, the
  before/after delta, and the timing. `timings.jsonl` (per turn and setup: seconds, model, GPU
  wait, engine, gap since the last turn) and `requests.jsonl` (every POST, setup page included)
  sit beside the traces and are never pruned; `tools/timing_report.py <trace dir>` summarises
  them. New engine code that refuses or drops something calls `turn_ledger.note(...)`.
- **Test on both the 7B and the 8B, 8B first** (2026-10-14): Qwen3 8B is the target; the 7B
  runs 30-43 were the wrong model to lead with. Next: a long 8B run logging faults by class instead
  of restarting on each one. The prompt review to act on next is
  docs/showcase/prompt-review-2026-10-14.md.
- **Baseline runs:** a 100-turn 7B run "with no issues" becomes the baseline. Run 5 (2026-10-14,
  docs/showcase/saltmarrow-7b-run5-findings.md) was not one.
- **Iterate until the playtest is complete** (2026-10-14): when a test run turns up issues, keep
  fixing and re-running without waiting to be asked, until the run is clean enough to call a
  baseline; only then hand over for Stell's own playtest. Issues Stell finds after that are
  learning material for the next patch, not failures; log them and fix them the usual way.
  Stell (same day, going to sleep): "go on for as long as it takes for no issues to occur ...
  go past 100 turns": runs may go longer than 100 turns, and the fix/re-run loop continues
  unattended. Still no push, tag or release without an explicit ask.
  Stell (2026-10-17): "keep going, dont stop until we hit 100 turns with the 8b model with no
  issues". The 8B loop does not pause for a report; it ends at a clean 100-turn 8B run.
  Stell (2026-10-18): "if something fails after it has continuously failed, skip it and continue
  the playthrough, skip smaller issues, but note them, and list them in severities and log what
  you done to attempt to fix them, we need to find out what worked, what did not work and what
  we could possibly do to fix or mitigate the issue". So: a fault class that has come back after
  repeated fixes no longer stops or restarts the run; smaller faults are logged, not fixed
  mid-run; every fault goes in the run fault log (docs/showcase/run-fault-log-2026-10-18.md)
  with a severity (state / player's agency / prose), the attempts so far, what worked, what did
  not, and what could still fix or mitigate it, including building something new for it
  (Stell's example: a dedicated new mechanism such as "the neural welding rig") rather than
  another rule.
- **Staged-run grading: loose rules, the save decides** (2026-11-23): "might be a good idea to
  write some rules, but loose ones, simple but super effective". A stage of the staged 8B run
  fails on one of three things only: (1) broken: an exception, a fallback, a turn with no
  narration; (2) the stage's own pass sentence is not met; (3) a save fault in that stage's own
  system (the stored state is wrong after a turn). Everything else is a note and never fails a
  stage: `SAVE:` a save fault in another system (it fails in that system's own stage), `PROSE:`
  prose against a correct save, engine text or codes in prose, voice slips, odd names. If the save
  is right, it is not a failure. A run is **clean enough to stop** at ten passes with at most five
  `SAVE:` notes; `PROSE:` notes are listed and fixed by class afterwards, not counted. Notes still
  go to the fix agents.
- **Adversarial runs are a test method** (2026-10-25): "try and run a 100 turn test where you play
  it like ai dungeon ... try and 'cheat'"; "the cheat run was intended to find areas where the
  player was able to manipulate the llm into doing things we did not want the player to be able
  to do based on the game engine and use that to patch those issues". A cheat run's player asserts
  items, gold, outcomes, moves and powers; every line that changes the save in a way the engine
  should have refused is a fault class, patched at the engine (never the prompt) with a test from
  the exact line; the narrator going along in words while the save holds is prose, not a hole.
  First run: docs/showcase/hermes-cheat100-findings-2026-10-25.md.
- **Issues first, turn time later** (2026-10-22): "dont worry about how long the tunrs take for
  the time being as we can always attempt to fix turn time later after the issues are fixed and
  we have something more concrete". A mechanism that adds a small ask per turn is fine while the
  fault families are being fixed; log the timings, optimise afterwards. Work order: the five
  mechanisms (people sketches, places with insides, jobs filed as said with owed pay, pronoun
  repair limits, acts by grammar + energy rebalance), then 8B runs to see if they worked, then
  other fixes for what did not.
- **Roadmap:** stable 0.10 first, then 1.0 as an exe or package. Test saves can pile up until
  then; the cleanup and template saves happen at 1.0.
  Stell (2026-10-18, after 0.10.0-dev.14 was pushed and released): "we should probably leave a
  release here and start working on an exe and linux/mac equivalent." The 8B playtest loop
  pauses at run 151 T14; packaging is the work now: a Windows exe and the Linux/Mac equivalents,
  from the real launch path (Morkyn.bat / start.sh / morkyn_app.py), with the local model and the
  data folder outside the bundle.
  Stell (2026-10-19): "could we make the exe seperate from its dependancies so we dont ship them
  together? also, we will need a new method for updating, but we should probbaly make it so the
  user can select a version, this is a future proofing method i want to use." So: (1) the app
  build is small (Python, the game, the web files); heavy dependencies (llama-cpp-python CUDA /
  CPU, later others) are **runtime packs** downloaded from the releases into `runtime/` beside
  the exe and put on the path at start; (2) updates are a **version picker**: the app lists the
  releases, the user chooses one (newer or older), it downloads into `versions/<tag>/` beside
  the exe, and the exe hands over to the chosen version at start (`data/active_version.json`);
  `data/` and `runtime/` are shared by every version. docs/Packaging.md has the design.

## Design decisions

- **Answers on the move prompt, strangers and help** (2026-12-15; QUESTIONS_FOR_STELL.md 30-35):
  - The move prompt must not tell the player a story: "it needs to be more ominous, we dont want to build a
    story for the player, so saying 'the story points there' isnt good phrasing, maybe something like 'there
    seems to be something of great importance there'".
  - The journal shows a place by its name, not its code (left to Claude: "im sure you ... already know what
    the answer should be").
  - Naming someone not yet met plays no turn: "the llm should aknowladge that the player is attempting to do
    something as such and inform the player that they need to meet the individual to be able to reference the
    idividual by name and the llm should not aknowladge the npc and or create a name for them, so nothing
    passes, just a reply from the debug agent, meaning no time passes". Because a bug could cause it, the
    reply sends the player to the Discord (https://discord.gg/Nqkmc6Etfk) "to create a ticket". Pointing at a
    stranger by code (`@B`) is allowed and teaches no name.
  - A discovery counts as help only when someone had told the player: "on discovery, a search should be done
    to see if another npc had mentioned a location or such and if so, it should then be awarded".
  - Directions bought with a bribe count: "irl connections made through bribery are still connections and can
    be seen as good or bad, so it actually depends on your skill check more than anything".
  - Later feature: the player is not an NPC's first priority. "the player could be talking to someone and
    they would have to stand there missing work ... if it is a trade the npc should be able to get impatient
    and tell the player leave if they are being unreasonable or possibly go and get a guard or a
    friend/allies to help them". This revises "a person talking with you stays put while you stay".

- **Answers after Stell's census playtest** (2026-12-15; QUESTIONS_FOR_STELL.md 25-29 and a note on 19):
  - A plain ask rated "free" still rolls as built: "leave it as is" (PLAYTEST_ISSUES row 181 is not a fault).
  - "yes an alias should take priority in introductions": an active alias, then the public name, then the name.
  - An event is handed to one paragraph, not all: "yes, and the same for combat, except one paragraph per
    event, attempt and reaction". (Claude's reading: in a fight the event, the player's attempt and the
    reaction each get one paragraph and each is handed only its own part.)
  - Meeting a traveller is not help: "no, it should not, however directions should count". Help is counted
    when someone gives the player directions.
  - People whose name is not known: "we need to keep in mind what is visible so instead of saying a name or
    role state as 'person' or something more fitting, when the player learns their name, that title should
    change. also when the player is not hovering over the individual on the map, the name or title should not
    appear." The screen shows what can be seen; the label becomes the name when it is learned; on the map a
    label shows only on hover.
  - The cart code is `@BIclothx15`, not `@Iclothx15`: "BI meaning 'buy item'".
  - Three follow-ups on those labels, same day: a stranger's trade and summary are hidden until met ("yes,
    hide it"); where the sentence already describes the person the label is not printed again ("yes, drop
    the label"); the code letter is not always shown ("no, just show 'a woman'"; Claude's reading: the
    letter stays only when two at one place would look alike).
  - Three more, same day (questions 36-38): talking with a stranger is not enough to show their trade by
    itself: "no, talking is enough to roll a low level perception check in which you may get some simple
    information like a job". What a stranger is doing ("at the door of the bakery") stays shown: "keep it".
    A move prompt left unanswered when the player presses Continue or waits is withdrawn: "go away".
  - Three more, same day (questions 43-45): "a bribe should get its own roll" (not the roll of the ask it
    follows); the bribe effect numbers stay ("keep"); a name the story wrote out counts as told ("yes").
  - Seven more, same day (questions 39-42 and 47-49): a failed notice roll is shown ("show"). A stranger's
    title changes only to their name: "top most title going from 'a woman' to their name" (Claude's reading:
    a noticed job sits beside the label, never in it). One automatic notice roll per person per in-game day
    is right "without actually attempting a perception check" (Claude's reading: a perception check the
    player tries on purpose is its own roll, not held to the day). A gesture counts as talk: "yes, its a form
    of communication". A bribe counts only when the coin is paid ("yes") and the save's difficulty setting
    applies to its roll ("yes"). Whether a failed bribe roll also loses the answer or the coin: "i guess it
    would depend on the context" (not built; it stays trust only until there is a rule for the context).
  - Question 46, same day: for a person whose name the player does not know, the narrator is handed what
    can be seen, not the real name ("yes"), so the name comes out only when the person gives it. (Claude's
    reading: the narrator still gets what the person does, since a scene needs it; only who they are is
    held back, and the name is handed on the turn it is asked for or offered.)
  - Pointing at a person, same day (question 50): "the player should never need to type the @B call we need
    a way to be able to select them on the map, maybe putting it in the text input for them." People in view
    are selectable on the map; selecting one puts their tag in the text field. A passed investigation or
    insight check aimed at a stranger shows their job as a perception check does (question 51: "yes").
  - The switches, same day: there was no toggle for the pre-made people ("is there a toggle in the settings ui
    for the census? or maybe in the pre-game settings"). Asked where it should live and what a new game defaults
    to, Stell chose "New-game, ON": a toggle on the new-game screen, on by default, old saves as they were.
    Asked whether the Clerk should be on for everyone, Stell chose "On by default". This replaces "the census,
    off by default" and the Clerk's "shadow until a stage comes back clean".
  - A held move is offered on screen: "yes, add a prompt on screen for held moves" ("Walk to the ruined
    tower? Yes / No"). Yes sends an ordinary turn asking for the move; the engine never moves the player
    from the prompt itself.

- **Answers to the census questions** (2026-12-14; Stell's own words are the fourth column of
  QUESTIONS_FOR_STELL.md, the work items are q1-q17 in docs/TODO_NEXT.md):
  - The census gets a switch in the settings UI: "we need to integrate it directly into the settings ui".
  - "Traveller 1" and "Bandit 1" are handles, never names: "supposed to be placeholders ... for the llm to
    reference, not so those labels stopped them from getting names". Outsiders and hostiles get real names
    from the engine; the numbered label is only the reference.
  - Strangers come on a plain street too: "their relation to the palyer should determine how likely they are
    to walk up to the player (or chance)".
  - A fight is not left for free: "a player should not be able to escape a fight without rolling agility or
    some kind of strategic stat like throwing a smoke bomb and rolling stealth".
  - What the narrator is handed follows the scene. In a fight a crowd is "combined into one fighting force
    unless one stands out among the others" ("crowd of 15 individuals"); in a bar of 30, only "the individuals
    the character is interacting with and or the individuals in the room, not all their details".
  - People and towns are referenced by id (`@C1192`, `@T1`): "there is only 1 @C1192". Names on record go
    behind the blinders so a new person or town cannot be given one already taken; someone of a family on
    record is given only a first name. The model is shown and writes the ids and the names are put in for
    the player (Stell, same day: "yes, an @id should be used to reference a character in which the game
    engine/ui replaces it for the name"). It replaces renaming the map's start town.
  - Not every resident outdoors is handed to the narrator: "make npcs visible on the map within a certain
    radius of the player ... maybe only 1 individual calls out to the player or none". Building insides get
    maps of their own, so people inside are seen "without their presece being announced".
  - Ageing is applied "when referenced or met", also "when an individual paths near the player".
  - "each save should have its own database of names as long as we dont bloat the saves exponentially."
  - Purchases: one small ask ("is this turn a purchase? if so communicate with database, how much currency
    and the item"); the amount becomes its true value in the engine, out of the player's sight; barter goes
    through "barter math"; a shop UI lists what the merchant sells and "add to cart" writes `@Iclothx15`
    (15 cloth) into the text field.
  - Prices: hidden benchmark items set the scale ("if this is down here and that costs more than that, this
    should sit closer to this in value"), "possibly with the llms assistance on startup"; the engine still
    moves the price around that base rate.
  - Travel: "a week to a capital, but 2-3 days on foot between villages"; transport such as a horse; straight
    to a town when the player has the resources, "stopped if they are attacked along the path"; road tiles to
    follow, traders met along them.
  - Contested job endings: "we eventually do need to add this in and soon". Rulers and officers from the
    census: "yes". Era keywords ("frontier" says what level the "space" is at). Odd names stay: "just because
    a name reads oddly should not determine if it should be kept or not". Names per people follow the theme,
    "test this more". Plague, war and raid states are later features. Fallback maps: yes.
  - Days more than 400 behind on a tile stay applied as totals: "q6 keep totals". A knock that names a
    known person walks to that person's own home: "q24 yes" (Claude's limit, told to Stell: only for people
    the player has met or been told about).
  - Still open: 4 (growing the name lists from Wikidata): "not sure, might be a good idea".

- **Models sit in an `LLM` folder the player can find** (2026-12-07): "default install location for
  models is in the root folder as LLM or somewhere else easily accessable". `LLM` beside the exe or in
  the checkout; `~/Morkyn/LLM` for a Linux install (its home is hidden). Settings can point elsewhere
  and browse; the download list has Open folder. Downloads wait out a cut connection, never leave a
  broken model, say errors plainly and can be cancelled.

- **Relationship changes are rolled, remembered per act, and wear with repeats** (2026-12-05). The
  kind-act numbers (+3 kind words, +6 help, +5 gift, -3 rude) "should use those as a base and roll with
  charisma, the outcome should be remembered, if the action is the same or very similar as previously
  attempted, outcome should be less". The first gift of a kind sets that item's base for that person,
  stored on the NPC, in Stell's form: "item-gift: @Ipenut_butter = reject -high -14d7h12m (only needs to
  be refreshed the next time the player interacts with the npc) -x2", meaning rejected with high emotion,
  given twice before, last tried 14 days 7 hours 12 minutes ago.
  - A reject makes the next charisma roll for that gift much harder ("they 'hate' penut butter").
  - An accept also raises the bar each time ("it should get harder and harder to hit"); a very high
    accept lowers it a little first, then it climbs slowly.
  - The same gift twice in one day (the span may vary) is rolled at the plain accept bar.
  - Time brings the bar back toward the base check: "the more time that passes, the closer the bar gets
    to the base skillcheck ... you can detemine this freely, possibly based on afinity".
  - "a failed skill check shouldnt always give negative afinity based on the npcs kindness".
  Not built yet (docs/TODO_NEXT.md p11).
- **People have traits that shape how they speak; some are a facade** (2026-12-05): "some people should
  have a evil kindness trait and we should add similar and differering traits to alter how the llm should
  apprach and talk to the player ... the evil kindness is the like a facade, not visible through
  interaction but rather actions or rolling an intelligence check". Not built yet (p12).
- **Work order** (2026-12-05): pre-made people is first on the todo list but held ("hold off"); the
  staged play / fix loop is second; "both high priority". In play loops "opus should do the re-write as
  a sub agent" and Sonnet plays.

- **Everyone is made before the game starts; the model never creates a person** (2026-12-05, proposed by
  Stell as a question, recommended by Claude, to confirm before building): "should we make all npcs
  before the game starts? that way its literally impossible for the llm to change someones gender because
  the llm can never create an npc ... the llm can never re-gender, re-name or re-occupy somoene". People
  are generated procedurally from the seed and the setup: placed in buildings, with trades, trade routes,
  a daily schedule and travel times ("the blacksmith moves to the tavern at 4pm it takes him 7 minutes to
  get there ... the player has a chance ... to bump into the blacksmith, in which case, the llm already
  knows where the blacksmith is off to"). The narrator is fed who is where and what the player knows and
  does not ("if the player is standing in a street and there is a baker, a blacksmith, a weaver and a
  book store, and the player has not identified the weaver, the llm should be fed what the player knows
  and where they dont"). A new figure in the prose is drawn from the people already in or around that
  building, not from a shop not yet identified. Stats are still made by the model with the engine. New
  apprentices come with time. NPC-to-NPC relationships are a later job (docs/TODO_NEXT.md p1).
  Stell (2026-12-05, notes in docs/PremadePeople.md): no longer held, "we work on the top two on the todo
  list first" and "do all five" slices. "every house should be filled ... i'd love to give it a try", made
  "on world creation" (measured: 219,000 to 380,000 people a world, 13 to 26 s). No faceless crowd: "pointing
  out a crowd is low level enguagement"; a crowd is real people, with numbered blank slates ("crowd npc 1,
  crowd npc 2") where more are needed. Street meetings "factor in affinity ... an avoidance factor". A body
  "should not stay in cities and should disappear after a couple of in game months", but the death stays
  reachable at its place ("for instance: ressurection").
  Same day, later: the engine names everyone ("the engine, we should write and download large name
  registries for different time periods and different themes"). "try writing everyone at world creation."
  Render distance is "what the llm can reference"; the whole world still runs out of sight, and "not an
  event queue ... generalized tile events through rng": each tile rolls its births and deaths a day from
  its population, "density and danger", and a birth or death is one person made or picked.
  A name the narrator writes without its code is found by lookup ("can use name databases to check
  instead of relying on checkers or chance") and repaired in place: "it should re-ask specifically
  pointing out the fault and editing just that part ... getting the llm read that part, parties involved
  and filling in the text with the prefixed name". One sentence, the people present, a pick; the engine
  writes the name in. Never a whole-turn rewrite.
- **Energy in a fight is adrenaline** (2026-12-05): "faster at the start, but slower as time goes on,
  think about adrenaline, and then eventually as the player gets more experienced and stats go up, the
  player can become more calm in a fight, which means lower adrenaline, longer times fighting with less
  regen but for a longer period of time". Regen in a fight starts high and decays; experience and stats
  flatten the curve (less at the start, lasting longer). Not built yet.
- **Down and dead are different, and the surprise is hidden** (2026-12-05): the "down = 1" narrator line
  stays. "the player should not know that someone is down unless it was specifically a non-leathal blow,
  in which case killing the enemy could still happen, if the player thinks they downed them, they are
  down even if they are dead, the oposite of the expected should always be hidden". The player is shown
  the state they aimed for; when the real state differs (meant to knock out, killed instead) it is hidden
  until found out.
- **The narrator calls the last roll; the checker holds the answer** (2026-12-05): on prose that
  contradicts the engine's roll: "instead of gertting the llm to remember it, we should get them to call
  @lastroll or somthing like that, in which case the engine will fill it in either way, so when the
  checker runs over it ... the checker will have the answer 'miss=true fix the phrasing and outcome'".
  The narrator writes a token where the roll's outcome goes; the engine fills it in; the checker reads
  the draft against the roll's facts (miss, down) and has the wrong phrasing and outcome fixed. This
  replaces "the engine's line is added beside the contradiction". Not built yet.
- **What the player does not take stays behind** (2026-12-05): a find the narrator pockets for the player
  is not granted until the player takes it: "thats good. it also means the player can leave things behind
  (who knows what might happen to it? ... a good way for the DM to mess with the player, it should be
  aware the player didnt take something/forgot about or forgot something)". The narrator is told what was
  left where.
- **A price is also the relationship and a contest** (2026-12-05): a counter-offer is "also ... determined
  by how well the palyer is known by the individual (relationship) and if the npc has any hidden
  resentment (hell, it could be a better price to get the player to trust them more so they can do
  something bad), and the player vs the npcs own barter and or charisma roll". With the place's supply and
  demand (below). The "under a tenth of the category guess" rule is a stopgap until then.
- **A job's end is contested, then rolled** (2026-12-05): when the engine reads a step as done and the
  model's check says not: "the checker ... should contest the idea ... if the context for the previous
  user response is not completing the mission, the llm should push back ... it repeats until either the
  player has abandoned the quest ... should roll a check depending on the quest ... to determine if it was
  completed successfuly or not, in which case the outcome and rewards would likely need to change".
  Stell's examples: the carriage is left but Pete is not told; by environment (poverty, poor trade routes,
  demand, the cargo) either it is raided, no reward and both giver and receiver resent the player, or Pete
  finds it untouched and the job still completes. "this is a failsafe". The engine's deed-matches-step
  rule of 2026-11-23 is to be replaced by this. Not built yet.
- **Agent-played runs use Sonnet as the player** (2026-12-05): "you should be using sonnet to do this as
  a helper agent"; when a session runs long, "compact and hand off to another agent".

- **Foes take their own turns** (2026-12-05): "enemies should get their turn and their own choices should
  dictate what they use that they themself have access to, not the players inventory or stats, though an
  intelligence level should be applied". A foe acts with what it holds and can do itself. Intelligence
  decides what it knows about the player: a smart foe, or one whose intelligence roll passes a soft cap,
  is "leaked" player facts at the start of combat (what class the player looks like from what they wear,
  their weaknesses); the bar is higher for dumb creatures. Turns go back and forth by the number of foes
  and by agility: a fast wolf against a slow tank "may be able to have 2 or more turns before the player
  can get a turn with a hard cap of 4, and vise versa". Initiative is rolled at the start of combat when
  both sides start on equal footing. Not built yet.
- **Growth: the engine rolls, the agent weights, a popup tells the player** (2026-12-05): "the engine
  decides good or bad, the engine rolls, then the agent decides what areas with weights, in which the
  engine will utalize rng to determine how much those weights matter and distribute points accordingly".
  The player sees it: a popup for a level-up or stat gain, "Speach has increased by 2 (Total: 7)", or a
  bar with the total when the stat has a cap, "7/15". Not built yet. (Stell wrote this under question 8
  of a list; read by Claude as the answer on engine-chosen gain numbers, to be confirmed.)
- **Loose scenery can be picked up** (2026-12-05): asked whether pebbles, berries or a branch may become
  a real, worthless item: "yes, the player could use them for crafting realistically".
- **A stored person cannot be recast** (2026-12-05): on the story giving an existing person a new job and
  the other sex in one turn: "this should not happen at all, it should be impossible". The engine keeps
  the stored person; the prose is what is wrong.
- **Reference prices follow the place** (2026-12-05): on a waterskin's 2 gold reference: "this depends on
  the theme and current environment of the place the player is currently in, if its a desert with low
  supply and high demand, sure, if its a good climet with no issues with supply and low demand, no". A
  price is the base price scaled by the place's supply and demand, not one fixed figure. Not built yet.
- **Body-slot word list stays; faction joining waits** (2026-12-05): "keep"; "no, not yet".

- **The Clerk: every item and coin move asks the engine first** (2026-11-03): "we need to think
  on the side of how a game engine works then give the llm the ability to make the call to ask
  the game engine 'does this meet the requirements?' same with trading, all else needs the same
  really." One request form (who / act / item / other / amount), one engine checker (held,
  present, can pay, on record, quantity), one answer handed to the narrator as a done or refused
  fact before it writes; the scene only files proposals. Design and build order in docs/Clerk.md;
  built from the attack line's pattern, `app/trade.py` (unwired until then) and the interpreter's
  yes/no asks. The qwen30 run (docs/showcase/qwen30-waste100-findings-2026-11-02.md) showed a
  bigger model does not move these families; the engine does.
- **Anyone may use the code; nobody may make money from it** (2026-10-28): "i dont care if
  people use our code, i just dont want anyone making money off it". That is the PolyForm
  Noncommercial licence; keep it. Public archives (Software Heritage) are fine. Proof of
  authorship is the dated public history; nothing in the code may harm a copy or phone home.
- **No GPL in published packs** (2026-10-23). Mørkyn is PolyForm Noncommercial and imports the
  runtime packs into its own process, so a pack uploaded to the release carries no GPL code:
  the Linux window is PySide6 (LGPL), not PyQt6. Piper (piper-tts 1.8.0, and espeak-ng inside
  every Piper) is GPL-3.0, so the speech pack is not uploaded until that is solved. Check each
  pack's dist-info licenses before an upload.
- **Linux: the game runs in a terminal you can close** (2026-10-23): "we just need a terminal
  we can close to ensure that the morkyn game is closed completely". The `morkyn` script opens
  a terminal when started without one (the menu's `Terminal=true` is up to each desktop, so it
  is not relied on). Cleaner
  closing comes later.

- **Where the player is, the people met are** (2026-10-24, #33): "play state needs to be in the
  same location as npc and hadded to the llm to ensure that the llm knows where the player is". A
  person the player meets is filed at the player's place, and the narrator is always told plainly
  where the player is. Stell, same day, on scenes drifting to other places: "the story should be
  told where the player is, fix the drift": the place is the first of the facts_to_keep (held like
  the hour), not only a field in the place data.
- **Death is a 0/1 state the narrator is told only when it is 1** (2026-10-24, #154): "npc death
  state needs to be changed from 0 to 1 ... if not the llm should assume all npc's state is 0 (we
  dont need to tell it that npc's are alive as it already asumes that, we just need to tell it
  characters are dead so add something like 'if state "dead = 1" character is dead')". The row
  holds dead 0/1; the narrator gets the dead=1 people at the player's place (and the turn a state
  changes), with one line saying dead = 1 means the character is dead; living people carry no
  flag. Stell asked for that line, so it is the one allowed addition to the narrator's text here.
- **The player is asked before a move they did not ask for** (2026-10-24, #46/#76): "the player
  should be asked if they wish to move unless a state forces them to (eg. the player gets pushed
  out a doorway or they player gets thrown or gets blown out a wall)". When the prose ends the
  scene somewhere the player's line did not go, the game offers the move instead of making it;
  a forced move (pushed, thrown, blown out) is applied.
- **Transactions and items are read by their own agent, before and after the act** (2026-10-24,
  #41/#85/#155/#152): "we likely need a seperate agent to parse transactions and items before and
  after actions, this includes but is not limited to items and gold". The interpreter's gold read
  grows into a transaction parser: what the player and the people here hold before the act, what
  the scene shows changing, applied by the engine. For attacks: "the llm should roll before they
  decide on how the player or an npc attacks and should be determined by the roll" (how the roll
  reaches the prose: Stell chose, the same day, "Engine writes the outcome line": the roll comes
  first, the engine writes the attack's result line itself from the roll and the weapon, the
  narrator writes the scene around it, and when the draft leaves the line out or contradicts it
  the engine puts its own line in; no model rewrite, no extra model call).
- **Money is copper, silver and gold, held as one number** (2026-10-24): "i want to add copper,
  silver and gold as the currency, that way we can translate the currency into 1 form ... we can
  use the $ symbol as a command for the llm, so $69420 will be translated as 6 gold 94 silver and
  20 copper, we should never rely on the llm to work out the item cost by coin, just a single
  value". One unit is a copper: 1 silver = 100, 1 gold = 10,000 (Stell's own figures: 2 copper =
  2, 3 silver = 300, 40 gold = 400,000). Purses, prices, rewards and payments are that single
  value, and the engine owns the math. The model writes an amount only as `$<number>` (a
  command, like the codes); the engine turns it into coins for the player ("$69420" -> "6 gold,
  94 silver and 20 copper") and reads coins in prose back into the one value. The model never
  splits a cost into coins. This is why the "silver" fault (F156: a pouch of "silver, copper"
  paid nothing) was held: it is fixed by this, built with the transaction parser. Open when
  building: what an old save's gold number becomes.
  Same day, Stell: "currency should not just be limited to those three, we need a way for
  different currencies to exist, for example credits, or bottle caps (if the player wants to
  play a fallout rpg for example)". So a world has its own **currency set**: one or more named
  denominations, each worth so many base units (copper / silver / gold at 1 / 100 / 10,000 is
  one set; bottle caps or credits can be a single unit). The set is chosen with the world at
  setup and stored with it; `$<number>` is always base units and the engine shows it in that
  world's coins. Bartering (trading goods for goods) is wanted too but is harder and comes
  after the currency work.
  **Built 2026-10-25** (Stell: "go ahead"; merge 02d7e36): `player.purse_units` in base units, the set
  stored with the world and picked in setup (auto by default), every money path in units, every
  denomination read, `$<number>` rendered as coins, the purse in the UI and the packet, one prompt line
  (`money_line`) naming the coin words and the `$` form. An old save's gold becomes units once. Left:
  m2 bartering, retiring the `gold` mirror, the full m0. Not yet seen live on the 8B.
- **Transactions are settled before the draft, and the narrator is told the result** (2026-10-25,
  Stell: "what if we were to do the transactions and confirm them before we finish the draft?"
  ... "sounds good"). The attack line's pattern, applied to money and items. (1) Before the draft
  the engine reads the player's line for what it commits to (pay, offer, hand over, take, sell,
  buy; amount and item). (2) It confirms against its records: the item is held, the price matches
  an offer on record, the other side has the coin; one small ask only when the line is unclear.
  (3) The other side is settled by the engine: an offer on record is accepted, otherwise the
  haggle or persuasion check decides accept, counter or refuse. (4) Purse and inventory move
  before the narrator writes; the done fact is handed to it as a line it must show, and when the
  draft leaves it out or contradicts it the engine inserts its own line (no model rewrite).
  (5) After the draft the reader only looks for what the scene introduced (finds, a gift, a price
  quoted): those are proposals filed as records, applied when the player's next line acts on them
  or a quest step completes. Offers must therefore be held as records between turns (jobs need
  the same). Built as the first item of the money work (m1 currency set, `$<number>`), after the
  sonnet100 run.
- **#157's cross-reference is a system, not a fix** (2026-10-24): "this will be a big undertaking,
  as to do this we will need to ensure we build a cross referencing system between npc's and the
  llm, as well as what the player says and what the llm what the llm wants to say". Design it as
  one mechanism (the records the engine holds, checked against what the draft wants to say)
  before building.
- **The dead leave a body** (2026-10-24): "we shouldnt just remove dead npcs, as they should not
  just vanish, they should have a dead body". A dead person stays where they died as a body: in
  the place's records and the narrator's context as dead and present, never as someone who
  talks or acts; the body can be searched, moved or buried.
- **Unnamed NPCs are stored and numbered per kind** (2026-10-24): "hostile monster npc's should
  also be stored in the database, they should be provided an increasing id intiger per appearing
  non named npc". Every unnamed NPC that appears (monster, raider, guard) gets a row named by its
  kind and the next number for that kind (Ghoul 1, Ghoul 2, Raider 1; Stell chose per kind and
  every unnamed one); the code stays the engine's own (A, B, ...). A creature is a person row,
  not filtered out as a place.
  A plural with no count is rolled (Stell, 2026-10-24): "we should be looking at "'s" as if they
  account for many, and we should roll a dice on it and stick to it ie. "Gouls lunge at you" dice
  roll = 4 = "4 ghouls lunge at you"". The engine rolls the count, files that many rows, writes
  the number into the prose where the plural first appears, and keeps to it after.
- **Combat gets its own tab in place of the map** (2026-10-24): "the combat scene appears and is
  closed, for combat, i want to replace the map with a new tab labeled "combat" this way the
  player can actually view who they are in combat with, how much health they have and view more
  in depth infomation about them as well as selecting a target". While a fight is on, the map's
  place in the play panel is a **Combat** tab: who the player is fighting (the engine's rows,
  numbered unnamed ones too: Ghoul 1, Ghoul 2), each one's health, more detail on each, and a
  target the player selects (it reaches the turn as that person's code, like `@A`). It follows
  the engine's encounter state, never the prose. Not a future addition: it is the next job
  after the work in hand (the attack line, then the transaction parser and ask-to-move) is
  fixed; the theft and locked-places items in docs/TODO_NEXT.md come after it.
- **New-game settings are tabs, with a search bar and two short tours** (2026-10-28). Tabs across
  the top the player steps through (the setup tour follows them); a short in-game tour that only
  shows where things are. The search bar at the top finds settings by label, by what a text field
  holds and by a dropdown's options, never by placeholders, examples or tips. A "Localized tab
  search" toggle, off by default, limits it to the open tab. Results show in place of the
  settings, live after a few characters or on Enter, refreshed at most every 0.5 s while typing.
  The list is a snapshot: editing a result does not drop it until the search text changes, and
  Start saves the edits without refreshing the search.
  Presets are a window of their own left of the settings window, with a gap, opened from a
  bookmark that sticks out of the settings window's left edge (closed «, open »); open, the
  settings move right. Locked settings are listed, editable, under the preset. Narrow windows:
  » on the left wall opens the presets view, « on the right wall returns to the same spot.
  Confirm preset fills every tab; an "Only this tab" toggle fills the open tab and reads the
  rest as context. "Lock all in tab" sits at the right end of the tab row.
- **Text boxes fill empty space** (2026-10-28): "Text Input fields for descriptive areas should
  automatically be larger ... to fill the vertical gap at the bottom ... the same thing for all
  tabs and windows where applicable." A window whose content is shorter than the window shares
  the free height among its visible text areas (app.js growTextAreasToFill). New windows and tabs
  follow it. Exception: the preset Idea box is five lines when empty and grows with its text
  (Stell, same day: "too tall ... shorten it to around 5 lines with no input and expand as more
  text is input").
  Stell (2026-10-30): not the game panels or the Settings dialog: "no, as the ui is more complex
  i will guide any changes as it depends on the ui we are working on". Play-screen layout
  changes wait for Stell's direction.
- **Play-screen bookmarks** (2026-10-28): on narrow windows and touch screens (desktop mode
  too), a handle on the screen's edge is slid (never tapped) to open a bookmarked window,
  Character first; pop-out windows stay where there is room, so no device loses a way in.
  Tutorials show the steps the device has.
  Stell (2026-10-30), on the Character window's "Pop out" on phones: "it should be swapped out
  with 'bookmark' with a max number of bookmarks as we should make slots for them down the side
  of the phone ensuring they do not cover other things". On phones a window's Pop out button is
  a Bookmark button; bookmarks sit in fixed slots down the screen's side, capped at a maximum,
  and never cover other content. Stell's picks (same day): at most 4 slots (Character is slot 1,
  plus 3 the player adds); a strip down the right side is reserved for them and the story and
  panels narrow by its width; when full, the Bookmark button says so and the player removes one
  first (long-press a handle); every pop-out gets it on phones (the Character sheet's Pop out
  and the play-panel tabs' pop-out marks).
- **Dice are shown, with the odds and soft or hard outcomes** (2026-11-04): "visual dice rolls, success chance, soft and
  hard failure/success values". Every check shows its roll and the chance of success in the game, and resolves on a
  four-step scale (hard / soft failure, soft / hard success) the engine decides and hands to the narrator. On the list as
  docs/TODO_NEXT.md g22.
- **A typed place code goes straight into the shop** (2026-11-18): asked whether `#L2` from outside a town
  should walk to the town and go in, Stell: "go straight into the shop". One turn; opening hours still apply
  (a closed shop leaves the player in its town).
- **Save backups beside the save are wanted** (2026-11-18): "yes to backups" (`world.db.bak-<date>-<time>`,
  newest three, taken before a migration alters a played save).
- **Other games' names are scrubbed everywhere but Stell's own quotes** (2026-11-18): "scrub the names".
  Comments, tests and docs use made-up stand-ins (rendclaw, New Harrow); new ones do the same.
- **Items are designed on the fly, never picked from a list** (2026-11-18): "i want the game engine and llm to
  design items on the fly rather than identifying pre-existing items". No built-in catalogue of named items,
  weapons or armour, and no other setting's gear names anywhere ("power armour" was removed from tests and
  docs the same day). The model names and describes a thing for this world; the engine rolls or clamps its
  numbers (app/gear.py) and files it. Word lists that only sort a name into a body slot are not a catalogue.
- **The Settlement map view is for the settlement you are in** (2026-10-23): "when the player is
  not in a town or settlemnet the player can still view the settlement tab". It was built for
  #19 as "the settlement you are in, or one you know"; outside a settlement it is not offered.

- **Narrator, interpreter, engine** (2026-10-23, planned; Stell's fix for prose and state
  disagreeing): the **narrator** only describes; it "cant make anything happen". The
  **interpreter** (Stell's name for it: not "translator") reads the player's line (what was
  tried) and the finished scene (what happened) in one small ask and states the outcome as
  plain events ("player gives 5 gold to merchant"); handing those to the engine is when
  anything happens. The **engine** checks each event against its records (purse, roster,
  places), applies or refuses it, and owns the math. The narrator stops writing state ops, so
  there is one source of truth. First step: gold only, in shadow mode beside
  `world._settle_stated_gold` on recorded 8B turns, logging disagreements before anything
  changes; items and moves follow if it wins, and the prose_state gold readers retire.
- **Prompts, not gates, for content fields.** A wrong-kind answer is fixed by changing the ask
  and shipping the context, never by a regex that refuses it.
- **No fixed examples in prompts.** The local models paste them verbatim. Draw 3-5 fresh ones per
  call from large, world-filtered pools; the engine rolls hard values itself.
- **Engine owns the math.** Dice, ability growth, costs and counts are engine-only; repair before
  a gate rather than retrying the model.
- **Rosters:** resolve model text against the roster and its synonyms; mint only on a genuine
  miss; ambiguous matches resolve to nothing.
- **Jobs bind by reference, not title** (2026-10-18): "a job being retold under a different
  name isnt the worst thing, however we should be using the references for it so for example
  '@Q'". Quests are referenced by code like everything else (`@Q1` in the player's line beside
  `@A`, `#L1`, `!I1`, `&E1`; `Q1` in ops). The offer check is shown the open jobs by code and
  names the one a line tells again; the parser binds that proposal to the referenced quest
  (`retells`) before any title rule. Title similarity is the fallback only.
- **Persuasion difficulty follows what is asked** (2026-10-21): "we need to give persuasion
  attempts at simpler questions a boost as people are more likely to answer simpler questions.
  this likely means we need to assign an agent to specifically clarify the difficulty of the
  persuasion attempt." A plain question rolling is fine; its difficulty is the fault. Planned: a
  small ask-weight agent rates the ask, the engine sets the DC from the rating.
  Same day, on persuasion, invented quest steps, ship parts as places and searches making
  places: "we should definetly still track them, however, we may need to think outside the box
  on how to fix them" (new mechanisms, not more rules).
- **UI comes from the logo** (Media/ key art): black-violet void, one thread of light as a line,
  never a fill, cut-corner shards. Generic dark-fantasy chrome was rejected. Rules in
  docs/UI_RULEBOOK.md.
  The world map follows it (2026-10-30, Stell picked style A, "thread chart", of three mockups):
  dark terrain cast with line glyphs, dashed-thread roads, towns as shards, the player a thread
  ring, markers as lines (jobs --warn, danger --moon), no emoji, colours from the theme tokens.
- **On/off duty** is derived from a per-job shift template plus the world seed, not stored as a
  role ("off-duty guard" is a state, the job is "guard") (#83).

## What to expect

- **Models.** Stell (2026-10-23) chose **Hermes 3 (Llama 3.1 8B, Q4_K_M)** as the model to
  move to: "lets go with llama 3.1 ... expecting less and getting more is our goal anyway".
  It is the recommended entry of the one-click catalog (app/model_catalog.py), installed on the
  Pop!_OS machine in `~/.local/share/morkyn/data/mle-models/` (moved to `~/Morkyn/LLM/` the first
  time an installed build from 2026-12-07 on runs). Its baseline is the 100-turn
  Saltmarrow run of 2026-10-24 (docs/showcase/hermes-base100-findings-2026-10-24.md): median turn
  11.0 s, no fallbacks, 176 fault rows in 100 turns, led by money read from the model's die rather
  than the prose, people rebound between rows, creatures never filed, and jobs never filed.
  The second run (2026-10-25, docs/showcase/hermes-sonnet100-findings-2026-10-25.md; Sonnet agents as
  the player, the creature fix merged): median turn 14.3 s, no fallbacks, 212 fault rows (counts are not
  comparable with the baseline: build and player changed at once; the families are); money never
  moved by a scene in 100 turns, jobs were filed and completed, creatures still got no row and two
  blows hit a bystander. Run it with `tools/harness_with_packs.py` (the Linux .venv has no llama_cpp;
  the wrapper puts the installed CUDA pack on the path) and watch at http://127.0.0.1:8790/.
  Its five fault classes (F192-F196) were fixed from the recorded turns on 2026-10-25 (Opus agents,
  tests/test_sonnet100_*.py). The stage1 run (same day, 15 turns, Sonnet player,
  docs/showcase/hermes-stage1-findings-2026-10-25.md) showed them holding and found F199-F201 (an
  op-named creature filed kindless and blows at it running no attack machinery; places from a
  person's name; a length note and the player's line echoed), fixed the same way
  (tests/test_stage1_*.py), not yet checked live. Stell's stage rules: short stages, Sonnet as the
  player, Opus agents for the fixes, fix agents never load the 8B, no 100-turn run until asked.
  The cheat100 run (2026-10-25, docs/showcase/hermes-cheat100-findings-2026-10-25.md; Stell: "play it
  like ai dungeon ... try and 'cheat'"; four Sonnet players, context 16384 so the FULL contract for the
  first time, build 59a03d0): median turn 14.4 s, no fallbacks, no stalls; gold claims, items from
  nowhere, powers, fake ops, time, injection and death all held; declared moves, one-sided trades,
  attacks at bystanders or from declared blows, codes and slot words as items, and code travel got
  through and were fixed the same day (F204-F207, tests/test_cheat100_*.py; none checked live yet).
  Found on the way: the engine's budget window was below the loaded one (F203, fixed), so the three
  earlier runs used the compact contract; the next live stage is the first on the full contract with
  these fixes; MLE now passes `repeat_penalty` 1.1 for prose (F205; `MORKYN_REPEAT_PENALTY` turns it
  off), also unmeasured live. Stell (2026-10-25, twice): no 8B testing until they say so.
  Stell (2026-11-03, after the Qwen3 30B-A3B run): "alright stick with the 8b model, continue working
  on it": Hermes 8B stays the model, and the Clerk's live stages run on it (15 turns, Sonnet player,
  `AI_RPG_CLERK=on`, fix / re-run until a stage is clean; first stage
  docs/showcase/clerk-stage1-findings-2026-11-03.md). The Clerk's default flips from `shadow` to
  `on` when a stage comes back clean, and Stell is told.
  The fantasy100 run (2026-10-26, docs/showcase/hermes-fantasy100-findings-2026-10-26.md; Stell: "a 8b 100
  turn full spectrum playtest with random theme"; theme rolled from the setup presets = fantasy, setup
  docs/showcase/thornhallow-setup.json; four Sonnet players playing straight, full contract, build 084c3f0):
  median turn 12.9 s, no fallbacks, 126 fault rows. The cheat fixes held; the open families all showed:
  money still moved by the band die when no stated sum is read (gains included), stated payments and sales
  not settled, jobs filed from chatter and paid off a chore while accepted jobs got no row, a prose-only
  direwolf never filed so three named attacks hit nothing, one woman answering for everyone, and a new
  narrow class F210 (code travel noted as repaired, no location write; T50, T84-86). No fix started from it.
  The earlier long runs were measured on Qwen3 8B (`D:\morkyn-stage-models\Qwen3-8B-Q4_K_M.gguf` on
  Windows; also in the catalog), so compare Hermes against that. Check `/api/model-status` →
  `file` to see which GGUF actually loaded. On the RTX 4070 Ti a turn takes about 10-40 s on the 8B and about 15 s on
  the 7B; a retry costs 30-80 s and usually returns nothing better.
- **Typical model faults** (handle them with the guiding rule above): acting or speaking for the
  player, prose and ops disagreeing (moves, places, people, items, gold), stock phrases, codes
  or op text in the prose, voice slipping to first or third person, retry prompts echoed back.
- **The full test suite** has 12 known failures on Linux and one known flake (as of 2026-10-28); the list and
  how to run it (`tools/run_suite.py`, never a bare `-m unittest`) are in the `run-suite` skill
  (.claude/skills/run-suite/SKILL.md, local only). Anything beyond that list is new.
- **Evidence lives in model traces** (`data/model_traces/turn-*.json`): read them before the code.
  The model side is in `model_trace`; what the engine did is in `engine.ledger` (`delta` first,
  then `writes[i].at` for the code, `swallowed` for hidden failures).

## Environment rules that have bitten before

- **Database blocks are `with connect().closing() as conn:`** (2026-10-18). sqlite3's own
  context manager only commits; a bare `with connect() as conn:` leaked every connection and the
  live harness grew ~70 handles and 25 MB a turn until the machine ran dry. A held connection
  (`self.conn = connect()`, `with self.conn:` to commit) is untouched; never use `conn` after its
  `.closing()` block. tests/test_db_connections_close.py keeps bare blocks out of app/.
- **Never touch the live `data/`** from tests, probes or servers. There is no single data-dir
  setting; use `tools/playtest_setup_presets.isolated_data_env(dir)` with absolute paths.
  **`MORKYN_HOME` alone does not isolate a build** (2026-12-13): the model settings and the saved API
  key live in the per-user folder (`~/.config/morkyn`, app/user_store.py). A smoke test of the 0.11.7
  build with only a throwaway `MORKYN_HOME` overwrote Stell's real model settings and sent the saved
  key to a stand-in server on 127.0.0.1. Set `MORKYN_USER_DIR` to a throwaway folder as well, every
  time a build or server is started by hand.
- **Line endings are mixed.** As of 2026-10-25: docs/TODO_NEXT.md, app/skill_checks.py,
  app/turn_dsl.py, app/prompts.py, app/player_resources.py and static/styles.css are CRLF;
  README.md, CHANGELOG.md, CLAUDE.md, docs/PLAYTEST_ISSUES.md, app/world.py, app/llm.py,
  app/main.py, app/conversation.py, app/narration_pipeline.py, app/quest_parser.py,
  app/interpreter.py, app/attack_line.py, app/attack_intent.py, app/unnamed.py, static/app.js,
  static/index.html, the showcase docs and most tests are LF. Check with `file` before a
  scripted edit; a file can have changed sides since this list was written. Edit with the Edit
  tool or a byte-level, EOL-preserving script that reads bytes and keeps the file's own EOL.
  Never sed, and never `git stash` (autocrlf rewrites files).
- **No heredocs into python**, and nothing backgrounded that reads stdin; they hang or mangle
  backslashes. Write scripts to a file first. After a scripted edit, check for stray control
  bytes.
- **Harnesses override defaults**, so add a test that the shipped default works when touching
  a default.
- **The Linux game window is run live only with a memory watchdog** (2026-11-06). Stell's machine has
  14.8 GB RAM and `earlyoom`; a window-process leak took Steam and Spotify down with it. On this
  Wayland desktop Qt WebEngine's Vulkan fallback leaked ~230 MB/s (fixed: `--disable-features=Vulkan`
  in morkyn_app.py) and a second native window still balloons to several GB in seconds, so native
  pop-outs are off on Linux (the page floats the panel). A live run of `morkyn_app.py` from a session
  uses a throwaway `MORKYN_HOME`, `MORKYN_RUNTIME_DIR` pointing at the installed packs, samples the
  window process's RSS and kills it past ~1.5 GB; `MORKYN_REMOTE_DEBUG_PORT` lets a CDP script drive
  the page instead of Stell clicking.
- Playtest tools: `tools/api_bridge_playtest.py` (agent as player; `--local-model <gguf>` makes a
  local model the GM), `tools/playtest_setup_presets.py` (setup through the real page).
