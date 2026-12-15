# Mørkyn for language models

A fast, accurate picture of the project for an LLM (a coding agent, a reviewer, a chat
assistant) before it reads the code. It is a map, not the rules: the standing decisions are in
[CLAUDE.md](../CLAUDE.md) and win over anything here. Kept current with
[CHANGELOG.md](../CHANGELOG.md): the condensed changelog at the end is updated in the same commit
as every changelog entry.

## What Mørkyn is

A local, single-player text RPG. A language model narrates; the game engine decides what is true.
The player types what they do, the model writes the scene, and the engine keeps the facts
(places, people, items, money, dice, quests, health, time) in a SQLite save. It runs on the
player's own computer: a FastAPI server on `127.0.0.1` and a browser page or Mørkyn's own window.
The model is local (a GGUF run in-process through llama-cpp-python, "MLE"), a llama.cpp server, or
a cloud API the player sets up (xAI, OpenAI, OpenAI-compatible). Licence: PolyForm Noncommercial.

Target model today: **Hermes 3 (Llama 3.1 8B, Q4_K_M)**; earlier long runs used Qwen3 8B and
Qwen2.5 7B. Small models are the design constraint: every ask is short and plain, and the engine
does the work a small model gets wrong.

## The one idea to keep in mind

**Narrator, interpreter, engine.** The narrator only describes; it cannot make anything happen.
The interpreter reads the player's line (what was tried) and the finished scene (what happened)
and states the outcome as plain events. The engine checks each event against its records,
applies or refuses it, and owns all math (dice, costs, counts, growth). Prose and state must
agree; when they do not, the fix is, in order: better context for the model, reconcile the state
to reasonable prose, a narrow repair, and only last a gate. Fix by fault class, never by phrasing,
and never by shrinking what the model may write. See CLAUDE.md, "The guiding rule for fixes".

## How a turn runs

1. `static/app.js` posts the player's line to `POST /api/turn` (`app/main.py` `api_turn`).
2. `app/world.py` `play_turn` builds the context (state, the place first, the people here, dead
   people as `dead = 1`, money as `$<units>`), settles what the player's line commits to before the
   draft (attack rolls, payments, hand-overs), and asks for the draft.
3. `app/llm.py` `generate_turn` calls the model. The draft is the NAR+OPS text form
   (`app/turn_dsl.py`): narration plus opcode lines, transcoded to the turn JSON.
4. `app/world.py` `apply_turn` applies the ops, then the readers and checkers reconcile prose and
   state: `app/interpreter.py` (events), `app/prose_state.py` (facts the narration states),
   `app/quest_parser.py` (jobs as offered), `app/unnamed.py` (numbered unnamed people and
   creatures), `app/attack_intent.py` and `app/attack_line.py` (who is attacked; the engine writes
   the result line), `app/skill_checks.py` (dice and checks), `app/narration_pipeline.py`.
5. Everything the engine wrote, refused or swallowed is recorded per turn by `app/turn_ledger.py`
   into `data/model_traces/turn-*.json` (`engine.ledger`), with `timings.jsonl` and
   `requests.jsonl` beside them. Read a turn's trace before reading code when debugging.

## Where things are

| Path | What it is |
| --- | --- |
| `app/main.py` | FastAPI app, every `/api/*` route, `APP_VERSION` |
| `app/world.py` | The engine: state, saves, `play_turn`, `apply_turn`, money, people, places (the largest file; read by section) |
| `app/currency.py`, `app/purse.py`, `app/coin_rate.py` | Money: the world's currency set (or a custom coin and its rate, which only translates the engine's legacy-gold scale), the purse in base units |
| `app/clerk.py` | The Clerk (docs/Clerk.md): one form for every item and coin move (`offer_id` names the open offer it answers), `check` (held, present, can pay, on record, quantity: a decision string, no write) and `apply` through the engine's writers; NPC purses (`npcs.purse_units`, moved by every sale, purchase and payment) and `holdings` (what people carry, what places have); stage 4: the `debts` table (`owe`, `debts_to`, `pay_debt`, `debt_for_payment`: a pay to a creditor comes off the debt; `debt_from_backstory` files the setup's debt to the name it finds, bound by the first payment toward it), `answer_offer` (a typed decline or haggle moves the offer's record; the haggle runs `trade.run_haggle` with the engine's check), coin found reaching the purse by a `take` (`clerk_coin_taken`). `get_state` carries `open_trade_offers` (trade.state_view) and a `clerk` block (`debts`, `holdings_here`); tools/export_world_db.py lists `purse_units`, holdings, debts and offers |
| `app/clerk_read.py` | The Clerk, stage 2: the pre-draft read of the player's line (candidates by verb class, held rows, codes, people here and `app.currency` sums; one yes/no per candidate). `world._clerk_requests_for_line` runs it under `AI_RPG_CLERK` = `shadow` (default: checked and logged as `clerk_shadow`, nothing written), `on` (applied; the packet gets `done` / `refused` and `turn_dsl.CLERK_RULE`) or `off` |
| `app/clerk_line.py` | The Clerk, stage 3a: the must-show line after the draft. For every form the clerk settled or refused, the engine's own line (seeded pool, coins through `app.currency`, `[[X]]` codes); `read` says whether the draft shows it, contradicts it (another sum, the other side refusing, a refused hand-over shown) or leaves it out; `show` inserts it after the matching sentence in on mode (`attack_line.insert_after`, never a rewrite; `clerk_beats` beside `attack_beats`, ledger `clerk_line_shown` / `clerk_line_inserted` / `clerk_line_contradicted`) and only notes `clerk_line_shadow` in shadow mode. Runs where `interpreter.show_attacks` runs |
| `app/place_guard.py` | The gate on writing the player's place. apply_turn opens it for a player's own line; an accepted move (world._gate_settled_move, or an asked story walk) lets place writes through; any other write of current_location_id or the town position during that turn is refused and noted `place_write_refused` with the caller. Openings, commands, the map button, undo and rewind are outside it |
| `app/cast.py` | Built, not wired (docs/PremadePeople.md slice A). The engine-made people of one town cell, pure and seeded: `cast_for_cell(world, city, cell, era, ...)` and `cast_for_plot` return person records (id, name, sex, pronouns, age_band, trade, role, workplace, home, traits) from the plots of app/town_grid.py; `identity_fields()` names the fields a later writer locks. No database writes, no prompt text |
| `app/census.py` | Everyone, stored. On per save (`playthrough_options.census_enabled`, the new-game toggle, On by default on the page; `AI_RPG_CENSUS=on\|off` overrides; a save with no flag is off). Tables `cast` (id, tile, home and workplace plot, name / given / family, sex, pronouns, age_band, trade, born_day, died_day, npc_id), `cast_tiles` (population, born, died, danger, density, last_day), `cast_history`, `cast_meta` (not carried by save slots). `write_world` fills them from app/cast.py at a new game (`on_new_game`, called in world.start_playthrough); `roll_days` rolls each tile's births and deaths per game day, seeded by world, tile and day (`on_day_change`, called in world.advance_world_time). Readers: `people_of_tile`, `people_of_plot`, `person`, `tile_numbers`, `history_since`. Nothing reaches the narrator yet |
| `app/name_registry.py`, `app/names/` | Used by app/cast.py (`naming_plan`: registry by culture, era, setup style and the tile's peoples; `family_key` per household) and app/census.py (newborns). Name registries by culture and era: one JSON file each (given names per sex, family names or the culture's second-name rule, name order, `source`, `licence`) plus syllable tables in the module for invented fantasy and far-future peoples. `registry_for(culture, era)`, `given_names`, `family_names`, `render`, `draw_full_name(rand, culture, era, sex, used, family=None)`. The older pools in app/example_pools.py are unchanged |
| `app/day_plan.py` | Where a census person is, from the clock (behind `AI_RPG_CENSUS`; not wired to turns yet). `plan_for(person, tile_plots, seed, day)` (stops with minutes: home, work by app/shifts.py, meal, evening place, walking legs by the town's roads), `where(person, plan, minute, day)`, `who_is_at`, `who_is_on_street`, `meetings_on_walk` (seeded roll, `meet_chance(affinity)`), `mark_elsewhere` / `away_ids` (settings row `census_away`). app/census.py adds `export_slot` / `import_slot` (a slot carries the changes since creation), `rewind_to_day` / `on_rewind` |
| `app/census_play.py` | The census in play (behind `AI_RPG_CENSUS`). `spot_of` maps the player's place row to a tile and plot or street point; seating makes `npcs` rows from census people who are here by app/day_plan.py (`npcs.cast_id`, `cast.npc_id`; eight in detail, `others_here` for the rest), moves seated people by their day unless held, binds a model-proposed person to a census person or a numbered outsider, resolves venue keepers. The trigger `npcs_identity_lock` (app/db.py) restores name, pronouns, role and workplace of a census person and logs to `npc_identity_refusals`; `refusals_to_ledger` notes them. Context keys: `doing`, `passing`, `name_known`, `others_here` |
| `app/shown_as.py` | What the page is shown of a person (census on): `page_view` (the JSON response class set in `app/main.py`) gives every person record `shown_as`, the name once known, else a sight label; an unknown person's real name is swapped out of every response the page reads. |
| `app/unmet_names.py` | The no-turn check (census on): finds in the player's line the name of a person whose name is not known (full name anywhere, a single name for someone in view) and holds the engine's reply text; `world.play_turn` returns it without playing a turn. |
| `app/narrator_view.py` | What the narrator is handed of a person whose name the player does not know (census on): one view over every draft-path model call swaps the name for the page label and keeps the code; the name asked for is left in; replies are read back; the engine's own lines are kept from writing a hidden name. |
| `app/map_people.py` | The people in view of the player for the Settlement streets map (`GET /api/town/people`): code, label or name, known, spot; nothing a stranger's name could leak through. |
| `app/notice_job.py` | The notice roll (census on): after a played turn in which the player talked with a person whose name is not known, an easy perception check (one step easier than the save's setting), shown whether it passes or fails; a success is stored (`census_seating["noticed"]`) and lets `shown_as` keep that person's job fields. `own_check` does the same for a perception check the player made on purpose at one stranger. |
| `app/move_offer.py` | The move the engine held, kept as one offer (`settings.held_move_offer`): `after_turn` reads the movement report's `held_offer`, the state carries `move_offer`, and it ends on an answer, the player's own turn or a change of place. |
| `app/name_repair.py` | After the draft (census on): finds name words by lookup (registries, census) that belong to nobody handed to the narrator, asks once per sentence which listed person it is about (phase `name_repair`), writes that person's name in, or cuts the sentence and notes it. Real people elsewhere are left. At most 3 a turn |
| `app/check_outcome.py` | Holds the prose to a non-attack check's roll. `tells_opposite(draft, check, ask, report)` says whether the draft tells the opposite outcome (two opposite yes/no asks, then one per sentence) and which sentences; `world.hold_prose_to_checks` (called in play_turn) cuts a failed or partial check's success sentences, keeps the first sentence and the player's quotes, and marks the roll `unrepaired` below the floor. Attacks are app/attack_line.py's; social checks are not read |
| `app/kind_acts.py` | Kind acts with no check: thanks, friendship or offered help in the player's line, a help act, or a gift the Clerk applied, to the one person addressed, raise affinity and trust a little through relationships.RELATIONSHIP_EVENTS (kind_word_npc, small_help_npc, gift_npc), capped, one per person per turn; called from world.apply_turn, no model call |
| `app/clerk_scene.py` | The Clerk, stage 3b: the scene reader, proposals only. Candidates by keyword over the narration (a price quoted by someone here, a thing held out, a thing lying here after the player searched or took, the player's own offer from the line with the other side's sum as a counter), one yes/no each (cap 6, "no" or no answer drops); `file_proposals` writes open offers (`trade.open_offer` / `counter_offer`; a gift is a `buy` at 0 noted `gift`) and `holdings` rows, never purse or inventory. `world._clerk_scene_read` runs it in shadow and on modes beside the gold read (ledger `clerk_scene_filed` / `clerk_scene_none`); in on mode a searched find the clerk filed is not also granted from the prose (`clerk_find_filed`), and the packet gets `here_to_take_or_buy` |
| `app/llm.py` | Model calls, prompts in use, MLE / llama.cpp / cloud adapters, context budgeting |
| `app/prompts.py` | Prompt text |
| `app/setup_composer.py`, `app/starter_logic.py` | New-game setup: the Randomize dependency tree, starting gear |
| `app/tile_world.py`, `app/world_scale.py`, `app/town_grid.py`, `app/town_moves.py` | World map, towns, streets, movement |
| `app/runtime_packs.py`, `app/versions.py`, `app/updates.py`, `app/paths.py` | Packaging: runtime packs (llama-cpp per accelerator), the version picker, update checks, the data/runtime roots |
| `app/user_store.py` | Per-user settings and API keys, outside saves |
| `app/model_catalog.py` | One-click local models |
| `static/index.html`, `static/app.js`, `static/styles.css` | The whole UI (app.js is large; read by section) |
| `static/ui/*.js` | UI modules: interact (folds, peeks, menus), failsafe (model failures), death, frame (window title bar), game_tour, game_bookmarks |
| `static/ui/tokens.css`, `static/ui/skin.css` | Theme tokens and the skin; rules in docs/UI_RULEBOOK.md |
| `morkyn_app.py`, `start.sh`, `Morkyn.bat`, `packaging/` | Launchers and the packaged builds (.exe, .deb, .rpm, AppImage, AUR) |
| `tools/` | Harnesses and probes: `run_suite.py`, `controlled_run.py` and `controlled_grade.py` (the scripted run on the local model before a push, and its grader), `api_bridge_playtest.py`, `harness_with_packs.py`, `playtest_setup_presets.py`, `make_debug_save.py`, `timing_report.py`, `clerk_shadow_replay.py` (the clerk's keyword read over a recorded run, no model) |
| `tests/` | ~5000 unittest tests; no `__init__.py` |
| `docs/` | Design docs (NarrationPipeline, TurnDsl, SkillChecks, Packaging, UI_RULEBOOK, ...), the playtest issue log, run findings in `docs/showcase/` |
| `data/` | The live save and traces. Never touched by tests, probes or servers started for testing |

## Working on it

- **Run:** `./start.sh --no-update` (Linux) serves on port 8000 and opens the browser.
- **Test:** `.venv/bin/python tools/run_suite.py --tmp <scratch folder> --out <file>`. There are
  known failures (14 on Linux); the list is kept on the maintainer's machine (a local Claude Code
  skill, not in the repo). Anything else is new.
- **Isolated data:** a server started for a test uses
  `tools/playtest_setup_presets.isolated_data_env(dir)`, never the live `data/`.
- **Line endings are mixed** (some files CRLF, some LF; list in CLAUDE.md). Edit in a way that keeps
  each file's own endings.
- **Database blocks** are `with connect().closing() as conn:`; a bare `with connect()` leaks.
- **Prompts:** prefer no new prompt text; keep every ask short, one question, no fixed examples
  (small models copy them). A fault the model keeps making means the task is too hard: make it
  simpler or move it to the engine.
- **Versions:** the current line is 0.11.x; entries go under `## [Unreleased]` in CHANGELOG.md.
  Push, tag and release only on the owner's explicit ask.
- **Privacy:** no analytics or telemetry. The only automatic outside calls are updates from
  GitHub (version checks and downloads, a packaged build's first engine pack, `start.sh`'s launch
  check). Downloads and cloud services happen only when the player sets them up. Keep it so.

## Condensed changelog

Newest first. One line per release; the full record is CHANGELOG.md.

**Unreleased (next: 0.11.13)**
- Nothing yet.

**0.11.12 (2026-12-15, stable)**
- app/census.py enabled(): AI_RPG_CENSUS exactly on/off overrides; otherwise the open save's
  playthrough_options.census_enabled (absent = off), cached per database file and re-read at Start, restore,
  rewind, init_db and the top of each turn. The new-game page's Rules tab has the toggle, On by default.
  world._clerk_mode(): unset = "on" (was "shadow"). tests/test_census_switch.py.
- app/narrator_view.py: the one view every draft-path model call passes through (census on): a stranger is their
  label and code, not their name (names_held_back); offered_people leaves in the name that is asked for
  (name_offered); read_back turns a copied handle "(D)" into [[D]]; engine_ref and hide_engine_names keep the
  engine's own lines from writing a stranger's name; pointed_at / addressed_code hold the one person the line
  tagged. name_repair.unknown_swap_allowed / _swap_target decide when a made-up name becomes the real one
  (invented_name_repaired: addressed, by_code, only_one_in_view, picked, offered; else invented_name_unbound).
  tests/test_play1_narrator_view.py, test_play1_narrator_view2.py.
- app/map_people.py + GET /api/town/people: the people in view for the Settlement streets map (code, label or
  name, known, spot); app.js draws them and a click calls insertRef. tests/test_play1_map_people.py.
- tools/controlled_run.py + tools/controlled_grade.py: the scripted run on the local model and its grader, run
  before a push that changes play (three map seeds; checks read the engine's records, not the prose).
- app/notice_job.py: OWN_SKILLS (perception, investigation, insight): the player's own passed check of any
  of the three, aimed at one stranger, notices the job (own_check).

**0.11.11 (2026-12-15, work in progress)**
- app/notice_job.py: a failed automatic notice roll is returned for the response too (notice.what "");
  difficulty_for makes the roll one step easier than the save's check_difficulty; own_check: the turn's own
  successful perception check aimed by tag or name at exactly one stranger notices the job past the day's limit
  (by "own_check"; notes job_roll_skipped, own_check_no_target).
- app/local_intel.py: bribe_payable (money on, purse holds the price) decides before the draft whether an ask is a
  bribe; _record_hint charges, then applies the effect, then marks the map (notes bribe_not_taken, bribe_not_paid,
  bribe_refunded); BRIBE_DIFFICULTY None, so the bribe roll takes the save's check_difficulty.
  tests/test_play1_answers4.py.

**0.11.10 (2026-12-15, work in progress)**
- app/unmet_names.py: before a player turn (census on) unmet_name_in_line finds the name of a person not yet
  known; play_turn then plays nothing and answers on the OOC channel (command "unmet_name", Discord link);
  a written name is no longer learned by being written (census_play.name_told takes the player's line).
- app/move_offer.py: shown_line / replay_line (journal shows "I walk to <name>" for a bare place code);
  after_turn ends an offer on any played turn; the card's kicker has new words.
- world._discovery_help / _discovery_teller (DISCOVERY_EVENT_KINDS need a teller on record; map marks keep
  `teller`); local_intel.stand_in_roll / check_step / BRIBE_STEP_EFFECT + world._count_bribed_direction;
  tests/test_play1_answers2.py.
- local_intel.prepare_bribe_roll (the bribe's own persuasion roll, hint["bribe_check"], dice_rolls source
  bribe_direction); census_play.names_written / note_names_written (a name the narration wrote for a person in
  view is known, note name_written_known); tests/test_play1_answers3.py.
- app/notice_job.py: on a talking player turn (conversation.talks + the turn's talk target) an easy perception
  roll per unknown person, once per in-game day, kept in census_seating["noticed"]; a success keeps
  shown_as.SEEN_JOB_FIELDS (role, trade, job, occupation) in the page's responses and joins the response's
  skill_checks (never the narrator's); dice_rolls source notice_job; tests/test_play1_notice_job.py.
- app/shown_as.py: HIDDEN_FIELDS emptied for a person whose name is not known (role, trade, summary, rank,
  workplace and the like; known_facts kept only "To the player:"; trade words out of others_here);
  described_span / link_descriptions send `[[B|woman at the counter]]` when the sentence already describes
  the person, static/app.js linkifyText renders it as the link; tests/test_play1_shown_as2.py.

**0.11.9 (2026-12-15, work in progress)**
- packaging/morkyn.spec drops libstdc++ and libgcc_s from a Linux build (SYSTEM_ONLY_LIBS): the bundled, older
  copy stopped Mesa's Vulkan drivers loading, so the Vulkan pack saw no AMD or Intel card. package.yml fails a
  Linux build that carries either.
- Census run 12 fixes (2026-12-14): a wait to a time is spent before seating (world._spend_after_prewait,
  note time/waited_before_seating), clerk_read.service_after (a venue service at a stated sum is a pay),
  llm._repair_entity_names_in_turn keeps names on record, name_repair.swap_wrong_given + player speech never cut,
  prose_state mends the next quote's pronoun; tests/test_census_run12.py.
- Play1 fixes (Stell's census playtest, 2026-12-14; PLAYTEST_ISSUES rows 170-183): ambush foes made and the fight
  opened before the draft (world._open_event_fight, encounter_board.open_encounter, attack_intent.fight_foe_by_kind);
  silent turns (event, wait, continue, opening) hold a draft's place move (world._hold_silent_turn_move);
  mechanics_context.fight_open; road outsiders named by the engine (census_play.make_outsider key,
  bind_met_outsider, name_known); job clocks post only with the giver at hand (local_intel._giver_at_hand);
  census_play.STREET_HANDED_MAX = 2; beat briefs carry facts, no "Honor state ops" label, no ops_summary field;
  llm place-code repair keeps one reference; llm.player_name_subjects_to_you; naming gives the public name;
  name_registry.second_name_for_sex; narration_pipeline.keep_beat_order / typed_act / act_told_in;
  adjust_area_reputation(player_act=False); turn_ledger._is_game_file (code sites in a frozen build).
  tests/test_play1_road.py, test_play1_prose.py, test_play1_engine.py.
- Play1 answers (Stell, 2026-12-15): world.resolve_turn_naming gives an active alias first;
  narration_pipeline.event_beat_index (an event to one beat), fight_beat_parts / fight_slices (event, attempt,
  reaction), clean_draft_engine_text (#184); a traveller event is not help, local_intel teller +
  world._count_direction_help; tests/test_play1_answers.py.
- app/move_offer.py: a held move kept as settings.held_move_offer (in the rewind snapshot), state.move_offer,
  POST /api/move-offer/dismiss, static/app.js renderHeldMoveOffer (Yes sends a turn); tests/test_play1_move_offer.py.
- app/shown_as.py: census on, every JSON response goes through main's page_view; shown_as per person (name once
  known, else a sight label; a code letter only when two look alike), the real name of an unknown person does not
  leave the server; static/app.js entityLabel reads shown_as; a typed code tag no longer teaches a name;
  tests/test_play1_shown_as.py.

**0.11.8 (2026-12-13, work in progress)**
- The Vulkan engine pack is built by .github/workflows/vulkan-pack.yml (by hand; attach=true uploads) and checked
  by packaging/check_pack.py. model_limits.gpu_memory asks the engine (engine_devices, _query_engine) when
  nvidia-smi has no answer, so layers are split on AMD and Intel cards too.

**0.11.7 (2026-12-13, work in progress)**
- runtime_packs.auto_install_if_needed installs FALLBACK_PACK (the CPU engine) when the hardware's pack is not on
  the release (Vulkan has none yet). llm.api_address_is_local / api_can_connect: the API provider needs no key for
  an address on this machine or a private network (KoboldCpp, LM Studio); docs/ConnectAPIs.md has the steps.
- No model on disk: the model_missing popup and a start-up notice (failsafe.js checkForModel, catalog `any_model`)
  offer "Download a model", which opens LLM settings at the model_catalog list; the first model installed is used.
- model_catalog.download waits out cut connections (state "waiting", WAIT_STEPS) and resumes; Fatal for what waiting
  cannot fix, plain_error for the player's sentence; cancel() keeps the .part; fsync and SHA-256 before the rename.
- mle.models_dir() reads MORKYN_MODELS_DIR (pref mle_models_dir, Settings "Models folder" + Browse); the Settings
  "LLM details…" button is now "LLM Configuration" beside Hard response tokens.
- Default models folder is `<root>/LLM` (Linux install: ~/Morkyn/LLM), mle.default_models_dir; old data/mle-models
  models are moved once (move_legacy_models) and still found by name if left; catalog "Open folder" (open_folder).
- The Linux window also starts Chromium with --disable-gpu-compositing
  (morkyn_app.linux_chromium_flags): with Vulkan off the GPU compositor's frames came back null and the window was
  black (#167). A second native window still balloons, so Pop out still floats on Linux.
- linux_chromium_flags merges Vulkan into a --disable-features list the player already set (Chromium reads only the
  last such switch), instead of adding a second switch that dropped theirs.
- quest_parser.judge_offer: a "You ..." line inside speech marks that the prose does not give to the player is the
  speaker's offer (_spoken_to_player, shared with _players_words_only), not the player's ask retold.
- db.init_db copies a played save to world.db.bak-<date>-<time> the moment a db.py migration prepares its first
  ALTER TABLE (a SQLite authorizer on the init connection; db.backup_save keeps the newest three) (TODO g13).
- user_store._read_secrets asks is_file before reading, so a missing secrets.bin is no longer a swallowed error on
  every settings read (TODO g21).
- Census in play, fixes from live runs 2 to 4 (2026-12-05, docs/showcase/hermes-census-runs-2026-12-05.md):
  day_plan street life and `street_view`; name_repair by class (not-a-name words, place words, player's words,
  `swap_bound`, settings `name_aliases`); census_play.bind_figure rungs memory / name / a-f plus v (venue staff),
  `TRADE_FAMILIES`, scene words kept three turns (`note_scene`), figure memory in settings `census_figures`,
  `_keepers_at_hand` / `note_story_venues`; census rows never pronoun-flipped in world._reconcile_prose_with_state
  (notes pronoun_pin_kept, pronouns_fixed, pronouns_left); census_play._name_start_town (settings
  `census_town_names`, laid over by tile_world.get_map, town_grid.stored_cell, day_plan._load_town);
  tests/test_census_bind.py.
- Census run 4 fixes (2026-12-05): name_repair `sure` flag and note left_not_a_name, contractions and short place
  names never names; prose_state._mend_locked_in_speech; act_clauses.acts_now ("say goodbye to <name>" is not a
  relayed message) and town_moves.plan_town_move (an exit-only line steps out); world._clerk_census_keeper_payee.
- Census run 5 fixes, part 1 (2026-12-05): census_play.venue_name_words / same_venue (called from
  world._upsert_location; location aliases; note place/venue_same_words), plot_for_new_venue takes the plot whose
  grid name has the words; census_play.shares_work and VENUE_ROLE_HEADS; name_repair._UTTERANCES and
  speaks_own_name; clerk_read.candidates / act_phrase leave an unnamed seller out of the ask.
- Census run 5 fixes, part 2 (2026-12-05): census_play.spot_key / same_spot / end_holds_left_behind (note
  census/hold_ended; day_plan.mark_elsewhere `at=`), child words in the figure reader, bind_knock_answer and rung
  house_c, whereabouts / whereabouts_facts (world._census_whereabouts; one facts_to_keep line "<name> is not
  here: ..."); name_repair _swap / _name_run, _LANDMARK_NOUNS, _PLACE_PREP_RE, Lookup.slip_of_place;
  prompts._settlements_near (map view key `settlements_near`).
- Census run 6 fixes (2026-12-05): town_moves.plan_town_move `_talks_inside_after` (a walk that goes on to talk
  enters; switch on or off), `_plot_by_short_name`, `_find_kind_or_family`; census_play `years_of`, person nouns
  never creatures, memory needs name / describing word / pointing back, rung `venue`; name_repair skips sign text
  and venue titles.
- Census run 7 fixes (2026-12-05): world._census_hand_walk_end with census_play.walk_end_spot / walk_end_people
  (people of the walk's end handed before the draft), after_turn `not_carried`, census_play.door_doing,
  world._census_trim_conversation, world._census_naming (naming source "census"), name_repair.swap_invented,
  world._clerk_census_keeper_payee (seated here, staff first), clerk._trade_stocks,
  world._wait_until_open_minutes, census_play.knocks_outside (plan `asked_by: knock`).
- Census run 8 fixes (2026-12-05): clerk_read.price_question (reported asks) and is_count_only,
  world._clerk_quote_asked (phase clerk_ask_price, note clerk_quote, offer on record, done fact with `$`),
  clerk_line._show_quote, buy at the quote settles through clerk.check / apply; census_play.pick_addressed /
  address_kind and rung `picked` (world._census_pick_addressed, _census_hand_addressed); world._town_place_answer;
  name_repair.venue_words guard in _swap; census_play._recall family-name rule; prose_state._mend_locked_runs;
  tests/test_census_run8_prose.py.
- Census run 9 fixes (2026-12-05): census_play.person_row_refused before every INSERT INTO npcs (note
  census/model_person_refused; column npcs.outsider, `minting_outsider`), engine-named outsiders
  (name_registry.draw_full_name_in), address kind `door`, facts "No patrons are here yet", "Nobody answers at the
  door of ..."; conversation._calls_unseen; clerk_read.price_question item after the question word;
  name_repair._answers_a_name; town_moves.town_contract `at` inside; tests/test_census_run9.py.
- Census run 10 fixes (2026-12-05): census_play.out_of_view_ids + world._census_hand_in_view (people out of view
  leave the handed place; `npcs_out_of_view`), asks_someone_else / pick_addressed(exclude_codes=),
  census_play.street_service_payee, world._clerk_take_just_bought, turn_dsl._only_field_labels,
  clerk_scene.is_purse_check (fact "Your purse holds ..."); tests/test_census_run10.py.
- Census run 11 fixes (2026-12-06): clerk_line.show_purse (engine inserts the purse line), stall asks pick
  sellers (`_STALL_RE`), world._CENSUS_ASKS_THEIR_NAME_RE, name_repair.swap_picked_intro / _in_self_intro,
  census_play._after_quote_sex / _prose_all_sex, same_spot(walked=True); tests/test_census_run11.py.
- The census (2026-12-05): app/census.py, everyone written at world creation and daily births and deaths rolled by
  tile, behind AI_RPG_CENSUS (off by default); tests/test_census.py.
- People made before the game, slice A (2026-12-05): app/cast.py, the seeded cast of a town cell (keepers, staff,
  households), built and not wired; design in docs/PremadePeople.md.
- Work ported from eight October branches (2026-12-05; branches deleted): an act at someone not here
  (world._absent_target_outcome, _aimed_at_absent, interpreter.absent_target / absent_outcome / line_people,
  attack_intent pronoun_by_pin and dead_could_be_meant; tests/test_absent_target.py); a failed non-attack check
  not shipped as a success (app/check_outcome.py `tells_opposite`, world.hold_prose_to_checks,
  AI_RPG_CHECK_OUTCOME_TIMEOUT; tests/test_dice_decide_outcomes*.py); the player's agency
  (narration_pipeline.tag_follows, llm._decision_retells_own, interpreter.acts_as_subject, note
  hold_subject_cut; tests/test_agency_round5.py). Deaths, destroyed places, the memory line and the checker
  were already on main.
- Tenth full staged 8B run (docs/showcase/hermes-staged-full10-findings-2026-11-23.md, nine of ten, 49 save
  notes) and its fixes (tests/test_staged_full10_*_2026_11_23.py): attack_intent.origin_only and
  skill_checks._origin_phrases_out (a "from" phrase is left, not struck), _harm_to_player_in_prose skips aimed
  blows, prose_state._act_word_is_verb, band-roll withdrawal for dropped xp / karma / item counts;
  turn_dsl.strip_op_labels, world._known_here_told, _trade_shown_for_name, conversation rule `unknown_name`,
  _workplace_name_for, _note_without_codes, _op_move_allowed (ops through place_guard.allow_person),
  _fill_health_at_creation, _fold_prefix_places; quest_offers.why_not_a_job (the one job condition),
  note offer_retold, quest_parser.pay_said_last_turn, quests._deed_is_the_step, _PAID_FOR_THE_WORK_RE split
  from the wage reader; clerk_read.asks_a_price, clerk.stand_in_name, clerk_scene._sum_not_offered,
  clerk._players_own_bid, world._line_is_a_trip and _line_makes.
- Ninth full staged 8B run (docs/showcase/hermes-staged-full9-findings-2026-11-23.md, eight of ten, 43 save
  notes) and its fixes (tests/test_staged_full9_*_2026_11_23.py): clerk_read.other_doer (another's act commits
  to nothing), clerk_scene._counted (unit prices), shown_loose, priced_by_is, world._token_forms;
  world._move_goes_past_asked_place, _story_leaves_place, _place_only_passed, tile_world._settlement_named_in,
  _town_named_by reads "<town> X", quest_parser._file_step_places splits a place list;
  entity_kinds._check_speaker per quote, unnamed._group_meets_player, _last_mention_leaves,
  turn_dsl._unglue_field_labels, npcs.sketch_named (a named-here sketch does not fade),
  world._known_elsewhere_tagged, _attitude_needs_the_scene, bring_called_here `absent`, _talk_text_named;
  quest_parser._describes_work, quest_offers._speaker_goes_on, parse_check `undecided`.
- Eighth full staged 8B run (docs/showcase/hermes-staged-full8-findings-2026-11-23.md, nine of ten) and its fixes
  (tests/test_staged_full8_*_2026_11_23.py), rule "a save write needs a cause on record":
  world._health_loss_cause and _harm_to_player_in_prose, _checks_without_unprovoked_defense,
  kind_acts.judges_person (tone `may_be_rude`), turn_dsl._attitude_for_player, _apply_unfought_blow_standing,
  _rest_refused_in_fight; world._line_ties_town_walk, map report `place_undone`, place_guard.allow_person,
  world._new_place_has_cause, _town_named_by, _person_op_place, unnamed.next_number skips alias labels, role_kept;
  quest_offers.put_to_player, players_own_deed, task_not_named, quest_parser.bare_accept_not_to_giver,
  line_person_codes and advance_without_sum, list_open_offers carries giver_code;
  clerk_scene._bought_from and _trim_participle, file_proposals `price_asked`, world._clerk_sum_quoted_for_other,
  _clerk_settled_away, _clerk_settle_take_on_find, clerk.number_forms / singular_form, clerk._drunk_from,
  note clerk_counter_unanchored.
- Seventh full staged 8B run (docs/showcase/hermes-staged-full7-findings-2026-11-23.md) and its fixes
  (tests/test_staged_full7_*_2026_11_23.py): world._health_gain_cause in resolve_turn_bands,
  skill_not_minted_without_gain, world._withdraw_band_rolls, player_resources.REST_PURPOSE_RE,
  skill_checks._aims_unperceived, blows lower trust (_BLOW_TRUST_DELTA); app/place_guard.py (gate on writing
  the player's place, opened by apply_turn, accepted by an accepted move), world._destination_untied,
  act_clauses.relative_clauses_blanked, world._stays_with_player, unnamed.told_own_name,
  world._role_change_shown and _stance_not_a_mood; quest_offers.task_in_exchange (in-text decided by the engine),
  quest_parser.pays_for_work and is_a_price_not_a_wage, pay_status "promised" until quests.accept_offered;
  settled transfers skipped by the scene reader (note clerk_scene_settled_transfer_skipped),
  clerk_scene._search_counts and money_noun, file_proposals `decided_offers`, clerk_scene._scaled_echo,
  grammar-settled use/consume/drop (clerk_read form "grammar"), clerk_line.plural_name.
- Sixth full staged 8B run (docs/showcase/hermes-staged-full6-findings-2026-11-23.md) and its fixes
  (tests/test_staged_full6_*_2026_11_23.py): spoken price at buy time (world._clerk_spoken_price,
  clerk_scene.spoken_prices, clerk.propose_price `spoken`), early hand-over ask
  (world._clerk_hand_over_early), finds gated by clerk_scene.searched_or_took; check target order
  (skill_checks._check_with_opposition), merges keep codes (sketches.code_now, merged_codes_in_line),
  kind_acts.tone (kind / rude / plain ask, preset rude_word_npc), world.after_player_leaves,
  turn_dsl._trim_stray_brackets; world._quest_not_givers and not_a_giver, quest_parser.answers_last_ask and
  names_other_work, owed only with named pay (quests.create_quest), world._note_claims_unapplied;
  _apply_story_map_walk needs an accepted move (note map_walk_no_accepted_move),
  act_clauses.others_acts_after_let_blanked, world._line_goes_out_not_in, world._reprice_unmade_blow,
  packet rule echo cut (prose_state.repair_meta_leaks), turn_dsl.cut_code_fence, tile_world.distance_words.
- Staged-run grading (CLAUDE.md, 2026-11-23): a stage fails only when broken, when its own pass line is not met,
  or on a save fault in its own system; other faults are `SAVE:` or `PROSE:` notes.
- Fifth full staged 8B run (docs/showcase/hermes-staged-full5-findings-2026-11-23.md) and its fixes
  (tests/test_staged_full5_*_2026_11_23.py): head nouns must agree (clerk._heads_agree), unnamed hand-overs
  (clerk_scene._HANDED_OVER_RE, world._clerk_take_already_given), pointed-at quotes
  (clerk_scene._presented_thing), clerk_read.pitch_name, part-eaten is a use, quantity 0 hidden, answers shown
  (clerk_line._show_answer); the offer check asks who does the task (quest_offers.build_check_prompt,
  player_does_it), hand-in bound by reference (`_bound: "hand_in"`), quest_parser asks_a_price,
  world._note_against_save; every move rule behind world._hold_unasked_move, slot words no places
  (is_plausible_place_name), whereabouts.leave_behind_on_open_ground (setting open_ground_tiles),
  world.forced_event_replaces_turn, tile_world.town_bearings; damage band dropped with fighting off
  (world.resolve_turn_bands), profile before damage (_apply_deterministic_combat), loose OPS header
  (turn_dsl.split_nar_ops), prose_state._ROLE_LETTER_CODE_RE, unnamed.file_figures `focus`,
  narration_pipeline.player_acts_given_back.
- Fourth full staged 8B run (docs/showcase/hermes-staged-full4-findings-2026-11-23.md) and its fixes
  (tests/test_staged_full4_*_2026_11_23.py): no item move without a Clerk act
  (world._drop_item_moves_no_clerk_act, note clerk_item_not_settled), asked-for hand-overs taken
  (world._clerk_accept_asked_gift), drops of unheld things refused, offers read after people are filed
  (clerk_scene `kinds`), job things are the giver's (world._clerk_job_item_of); others' acts ask no move
  (act_clauses.others_acts_blanked), world.strip_climbs_in_place, town plans face world._hold_unasked_move,
  last-heading step (tile_world reason outdoor_last_heading), turn_dsl._move_value, typed code planned before
  the draft (town_moves._typed_plot_plan); quiet newcomers keep the target (conversation.next_state, note
  quiet_newcomer_not_target), packed NPC args split (turn_dsl._classify_npc_args), unshown names kept as
  aliases, world._role_held_by_other_here, app/kind_acts.py (kind words, help and gifts move standing, engine
  only), prose_state._repair_letter_codes; rolled checks practise (world._practice_counts), stealth words,
  skill_checks.AWAITED_FIGHT_RE, play_turn reads state after the revive commits.
- Third full staged 8B run (docs/showcase/hermes-staged-full3-findings-2026-11-22.md) and its fixes
  (tests/test_staged_full3_*_2026_11_22.py): the attack line replaces contradicting sentences
  (attack_line.replace_units, interpreter._put_line), knocked out is `down=1` (interpreter.is_down, DOWN_RULE sent
  only with the flag), yielding closes a fight (act_clauses.stands_down), pronoun targets
  (attack_intent.pronoun_target), code leaks (prose_state._repair_codes); quotes filed as offers and prices
  (clerk_scene._asked_thing), stock by trade (clerk.stock_plausible), a sumless pay buys at the priced offer
  (clerk_read._priced_offer_of), refusals replace their sentences (clerk_line._replace_spans), wear equips
  (clerk._equip_worn), clerk.clean_item_name; one unasked-move test (world._hold_unasked_move,
  line_asks_to_go), walk on keeps the heading (tile_world.continues_on), town_moves.follow_place and
  outside_side_swap; numbered figures gain the scene's name (unnamed.rename_told, world._bind_new_to_numbered),
  job pay from the offer line (quest_parser.offered_pay_units), hand-in on shown pay
  (quest_offers._hand_in_paid), slot restore makes trade tables first (trade.ensure_schema).
- Second full staged 8B run (docs/showcase/hermes-staged-full2-findings-2026-11-22.md) and its fixes
  (tests/test_staged_full2_*_2026_11_22.py): attacks by grammar before the ask (attack_intent.own_blow_at),
  a tried blow resets quiet_turns, one energy gate (world._attack_spend_gate, interpreter.show_spent_attack),
  cease lines (act_clauses._CEASE_RE); Clerk act `consume`, pay+take is one buy (clerk_read._pay_and_take),
  place stock is the seller's (clerk.seller_stock), no coin lost without a Clerk act (note
  clerk_loss_not_settled), items off silences the Clerk; the marker follows the settled place
  (tile_world.plan_story_walk own_words, world._into_town_of_place, town_moves.outside_distance);
  slots carry every campaign table (world.WORLD_TABLES / SLOT_EXCLUDED_TABLES), accepts bind by code
  (quest_parser.named_quest_codes), faded people come back when named (sketches.revive_named_by_player),
  plain talk keeps standing (world._social_attitude_held), recovery_kind reads meditation.
- tests/test_no_other_games_names_in_shipped_content.py: no other game's names in content/, static/, config/, the
  preset / pool / template modules or the README (TODO g1).
- With httpx installed the full suite is green on Linux (5,572 tests); test_tts isolates the per-user store per
  test (MORKYN_USER_DIR), test_entity_name_auth expects bad place names dropped.
- Fixes from that run (tests/test_staged_full_*_2026_11_18.py): fights read only the player's own line and the
  tagged code wins (world._own_line, attack_intent.blow_codes), fights end (encounter_board quiet_turns); a typed
  plot code walks to the door (town_moves.arrive_at_plot), leaving town moves the place to "Outside <town>";
  with the Clerk on the old gold/item readers stand down for what it decided (world._clerk_applied_summary),
  one line is one transaction (clerk_read._one_transaction), held-out things are filed (clerk_scene._handed_it);
  a from-act deed needs the player shown working (quest_offers), new jobs file their place
  (quest_parser._file_step_places), relationships off holds trust (world._relationships_on).
- Full staged run on the 8B with the Clerk on, 205 turns, findings only:
  docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md.
- People stage (Clerk on): turn_dsl._tokenize_line unglues 'OP:LABEL:value' (op word and capital part labels).
- Factions stage on the 8B (docs/showcase/hermes-factions-stage-findings-2026-11-18.md): NPC_NEW takes no name
  from a part's leftover words (turn_dsl._is_flag_overflow); _loss_shown ignores a loss word inside the item's
  name; _unasked_unshown_move drops a move to a place named only in the player's speech.
- Other games' names scrubbed from comments, recorded-turn tests and showcase docs (rendclaw, New Harrow).
- A typed place code enters a venue through its parent in one turn (_player_code_travel sets _enter_via); a
  closed venue reached that way lands at the parent.
- The suite's known failures are down to the two httpx loader errors (test_tts, test_bare_assert_files); ten stale
  tests now follow the decided behaviour.

**0.11.6 (2026-11-06, work in progress)**
- A job with no stated pay is paid from the giver's purse band (quests.default_pay_units: share per band x steps x
  difficulty, seeded, in units), not 15 gold a step. Haggle counters close by a shrinking share of the gap each round
  (trade.COUNTER_GAP_SHARES). Town names: 40 stems x 25 endings, a shared join letter written once, repeats redrawn
  (world_scale._place_name); a gate square may stand up to 4 tiles from its port (town_grid.GATE_SQUARE_REACH).
- The default MLE model name resolves to the catalog's recommended GGUF when several are installed
  (mle._recommended_model_file); otherwise missing_model_detail names the files and launcher._mle_start_line says
  so at start. The Linux window starts Chromium with --disable-features=Vulkan (morkyn_app.linux_chromium_flags;
  the Wayland-without-GBM fallback leaked ~230 MB/s), warns in launcher.log past 1.5 GB
  (watch_window_memory), and declines native pop-outs (native_popouts_supported -> open_popout False; app.js
  openTabWindow floats the panel when the shell answers false).
- Go in sends its turn (app.js townGoIn -> requestTurn(line, {keepInput: true})). Idle party morale: no drift for a
  member here and named in the prose, floor party.IDLE_MORALE_FLOOR = 20. world._player_takes: "you take" is no loss.
  start.sh / start.bat warn before launch when llama_cpp will not import.
- Checks: a fight's foe opposes only fight checks (skill_checks._foe_opposes: combat/encounter categories, athletics/acrobatics/strength, the contested list). skill_checks._strip_others_acts blanks another person's act (subject clause, said-to-a-name sentence, "for me", let/have <name>) before the trigger table; blows still read the unfiltered line.

**0.11.5 (2026-11-04, work in progress)**
- A custom coin (setup Money "A coin of my own"); bottle caps are one now, out of the built-in sets. Its rate
  is one post-start ask, the bread price (app/coin_rate.py), and only translates the engine's own scale.
  Job pay is read in the world's coins and kept exact (quests.reward_units): no more x10 in a caps world.
- Op lines that are no op file nothing: "None - <aside>" is empty, and the op list's own wording echoed back is
  removed by matching the op list text (app/turn_dsl.py cut_contract_echo), keeping real quoted values.
- Seed parts are length-prefixed (app/rng.py), so they never run together; a seed's dice changed once and
  are pinned by tests/test_rng_stable_seeds.py. mle._generate loads llama-cpp only to mask.
- More local power cards (15) and common names, so no-model rolls repeat less.
- The world map is a thread chart (static/app.js paintTileGrid and the drawChart* helpers): a dark terrain cast
  with line glyphs, dashed roads, towns as shards, line markers, theme colours from tokens. The overlay has a known
  places list and a key; its places read `settlements_nearby` (they were empty before).
- Qwen3 30B-A3B Instruct (2507) in the model catalog; a model larger than the card loads split
  (model_limits.gpu_layers_for: as many layers as fit, the rest in RAM; the auto window holds the full
  contract). Measured: 56.8 s a turn on a 12 GB card against Hermes 8B's 13.0 s, same engine fault families
  (docs/showcase/qwen30-waste100-findings-2026-11-02.md); Hermes stays recommended.
- A checkout run with MORKYN_HOME set puts its code folder on the server's import path (app/launcher.py).
- The Clerk, stage 1 (app/clerk.py, docs/Clerk.md): one request form (who / act / item / other / amount), one
  engine checker (held, present, can pay, on record, quantity: `clerk_*` decisions), one writer through the
  existing inventory and purse paths; `holdings` table and `npcs.purse_units` (rolled once, seeded).
- The Clerk, stage 2 (app/clerk_read.py): the player's line is read before the draft, candidates by keyword
  and one yes/no ask each; `AI_RPG_CLERK` off | shadow (default: ledger `clerk_shadow`, nothing moves) | on
  (applies, packet `done` / `refused` + CLERK_RULE, the old readers skip `clerk_already_applied`).
  tools/clerk_shadow_replay.py replays a run's lines with no model. Not seen live.
- The Clerk, stage 3 (app/clerk_line.py, app/clerk_scene.py): after the draft each done move is read for like
  the attack line (shown / contradicted / unshown -> the engine's line inserted, no rewrite; `clerk_beats`), and
  the scene reader files proposals only (a price quoted -> trade offer, a thing held out -> holding + gift offer,
  a find -> the place's holding); packet `here_to_take_or_buy`. Not seen live.
- The Clerk, stage 4 (app/clerk.py, app/clerk_read.py, world._clerk_requests_for_line, tests/test_clerk_trade.py):
  trading through the clerk end to end. An open offer at the player's place is answered first (trade.answer_from_line
  over the committing clauses: accept -> the offer's form with `offer_id`; decline / haggle -> `clerk.answer_offer`,
  a record change in shadow mode too, the haggle rolled by the engine's check); a stated sum that meets an open
  offer for the item and person is the price on record; `apply` settles the offer at the settled price and moves the
  NPC's purse both ways (`clerk_cannot_pay` names the other side). `debts` table (creditor_kind npc | name,
  creditor_id, creditor_name, amount_units, note, turn; in WORLD_TABLES / RESTORE_ORDER / AUTOINC_TABLES and
  `_clear_playthrough`): the backstory's debt filed at setup, a pay to the creditor reduces it (`clerk_debt_paid`,
  the `done` line says the remainder), packet `debts` beside `here_to_take_or_buy`. Coin found and taken reaches
  the purse (`clerk_coin_taken`), never an inventory row. `trade.expire_stale` once per turn; the `trade_offer`
  packet line is shadow mode's only. State keys: `open_trade_offers`, `clerk.debts`, `clerk.holdings_here`,
  the NPC row's `purse_units`. app/trade.py is "wired through the Clerk" (its leaf tests say so). Not seen live.
- The Clerk live, stage 1 (docs/showcase/clerk-stage1-findings-2026-11-03.md; 15 turns, Hermes 8B, `AI_RPG_CLERK=on`)
  and its fixes, stages 5-6 (tests/test_clerk_stage1_ops.py, _offers.py, _finds.py): on mode drops the draft's
  inventory ops for items the clerk decided (`clerk_op_dropped`) and files a thing shown in another's hands as theirs
  (`clerk_op_held_by_other`); every clerk ask shows roster names for codes (clerk_read.shown_line), code-built
  candidates go unasked, an unknown name builds nothing (`clerk_name_unknown`), a retraction clause cancels the one
  before; a player's stated price with no record is filed and answered by the engine's haggle check
  (clerk.propose_price, `clerk_offer_answered`: accept applied, counter / refuse as done facts); "offer N for it" is a
  buy; search turns get one list ask (clerk_scene.list_finds, `clerk_scene_list`) and a junk guard (is_junk); a take
  of a thing the previous scene showed is filed and applied after one yes/no (world._clerk_reconcile_take,
  `clerk_take_reconciled`); contradicted beats file nothing; `clerk_debt_paid` names `paid_to`. Default still shadow.
- The Clerk live, stage 2 (docs/showcase/clerk-stage2-findings-2026-11-03.md) and its fixes, stage 7
  (tests/test_clerk_stage2.py): draft finds defer to a filed holding (`clerk_find_filed`, any source); a sum under
  the price on the table is a haggle even beside refusal words (trade.answer_from_line reads the sum first);
  "seven more caps" parses (currency `_FILLER_RE`); presence and shop stock reconciled from the previous scene by one
  yes/no each (world._clerk_reconcile_presence `clerk_present_reconciled`, _clerk_reconcile_stock
  `clerk_stock_reconciled`); the ask uses the line's words for a described person (clerk_read.described_person);
  `not_held_buy` pool; the done line lands after the passage's last deal sentence (clerk_line `_unshown_at`); the list
  ask only on search lines (clerk_scene.is_search_line) and "take out <held>" is a use; a refusal with no item is
  shown only by a lack naming the other side or coin (clerk_line.shows_lack). Logged for the movement family: an
  unasked move the prose shows is applied, not offered (`_unasked_unshown_move`).
- The Clerk live, stage 3 (docs/showcase/clerk-stage3-findings-2026-11-03.md) and its fixes, stage 8
  (tests/test_clerk_stage3_line.py, _scene.py, _measure.py). Matching: clerk.name_match_rank / best_named /
  `_pick_match` and clerk_read.held_item_in take the row whose own words the line has, never a row whose head
  the line lacks; world._ITEM_MEASURE_WORDS gained containers (bottle, jar, bag, box, can, tin, vial...) so
  "bottle of X" is X; one form per clause ("offer N to buy back X" = buy); "Deal. Here are N for X" = buy / accept
  (clerk_read `_handed_sum`); nouns stop at relative clauses; `inventory_name_is_a_sum`; use verbs gain "switch on".
  Pricing: the stated sum is the price, the record the asking (clerk.check `facts["price"]` / `propose_price`);
  trade.buying_price (BUYING_FRACTION 0.5) is a sale's asking; `_clerk_applied_summary.coin_acts` keeps the prose coin
  reader off. Scene (clerk_scene): coin_find (a coin holding, count stated or rolled `clerk_coin_find_rolled`), `_held`
  by all words, is_search_line excludes "look for <someone>", is_category, wares_of (a seller's wares file to them),
  quoted_sums + price cues ("it'll cost you twenty"), scene_phrase for the stock / take asks, is_engine_line skipped
  as evidence; clerk.STOCK_UNKNOWN (`clerk_stock_unknown`: a proposal `done` line, no refusal) and world
  `_clerk_rehome_finds` (`clerk_finds_rehomed`); clerk_line.article_free.

**0.11.4 (2026-10-28, stable)**
- New-game settings are tabs (Primary, Identity, Powers, World, People, Rules, Checks & Dice,
  Character art) with Back/Next, and a settings search (labels, field values, dropdown options;
  live after three characters or on Enter, at most every 0.5 s; results editable in place; a
  "Localized tab search" toggle).
- Presets are a window left of the settings window, opened from a bookmark on its edge; locked
  settings are listed and editable under the preset; narrow windows use » / « edge handles and
  return to the same spot.
- Confirm preset fills every tab (Start then skips its expand pass); "Only this tab" fills the
  open tab using the rest as context. "Lock all in tab" locks every setting on the open tab.
- Text boxes grow to fill a tab's empty space; the preset Idea box is five lines and grows with
  its text.
- A short in-game tour; play-screen bookmarks (slide a handle out for the Character window) on
  narrow and touch screens; tours show the steps the device has.
- A "JavaScript is required" screen that states the privacy facts and lists every script.
- Fixes: randomizing powers rolls the count between min and max every time (Lock Count keeps
  it); setup boxes no longer lose spaces or letters while typing; a large character image no
  longer stops setup; section help text keeps a readable width.

**0.11.3 (2026-10-28)** The Windows NVIDIA (CUDA) pack carries the CUDA runtime and cuBLAS and
loads them first, so it works on a PC with only the graphics driver.

**0.11.2 (2026-10-27)** Money is a currency set per world (copper/silver/gold by default) held as
one number the engine owns, moved only by sums the scene states. Jobs filed as said, creatures
shown in prose are filed and take the blow, and the holes an adversarial "cheat" run found are
closed in the engine (declared moves, one-sided trades, declared blows, claimed powers and kills,
codes as items, code travel). Context budgeting follows the model really loaded.

**0.11.1 (2026-10-24)** First 0.11 build on GitHub. Unnamed people and creatures numbered per kind
(Ghoul 1, Ghoul 2), plural groups rolled to a count, the dead as a 0/1 state leaving a body, the
narrator told the player's place first, one roll decides an attack, rewind fixes, Linux window and
terminal fixes.

**0.11.0 (2026-10-23)** People pencilled in until a later turn brings them back, places with
insides, jobs filed as said with an engine pay ledger, acts read from grammar; per-user encrypted
settings; Linux packages and the game's own Linux window.

**0.10.0-dev.15 (2026-10-22)** First packaged build: a small exe, llama-cpp-python split into
runtime packs per accelerator, a version picker; persuasion difficulty follows what is asked.

**0.10.0-dev.12 to dev.14 (2026-10-13 to 10-18)** The Saltmarrow test world replayed on local
models (Qwen2.5 7B, Qwen3 8B), close to 200 runs, each fault fixed by class (540 fixes):
places, people, jobs by reference (`@Q1`), gold and items only on evidence, the player's words kept
theirs, a database connection leak closed.

**0.10.0-dev.1 to dev.11 (2026-08-29 to 10-13)** MLE in-process model, wilderness grid, encounters,
quests, party, NPC psychology, the town grid, Mørkyn's own window, engine-computed ability growth,
a death screen and Ironman, read-aloud narration, and playtest fixes #1-#99.

**0.9.x (2026-07-26 to 08-28)** The 0.9 line: beta, the 0.9.0 release (UI remodel, themes,
responsive layouts) and two hotfixes from the first external playtest.

**0.6.0 to 0.8.0 (2026-05-13 to 07-19)** First public pre-1.0 release, the rebrand to Mørkyn,
long-play memory tools, campaign slots, combat handoff.

**0.1.0 (2026-05-13)** First tracked release of the local AI RPG prototype.
