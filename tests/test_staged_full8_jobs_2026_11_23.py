"""Jobs, from the eighth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full8/stage_<name>/run1/data*/model_traces (trace file = turn + 1).

The round-8 rule: a job row is made only when a person other than the player, in their own spoken words, asks the
player to do a task that can be named from that sentence. Decided in quest_offers.run_offer_pass, before the check:

fighting T8:   Edmund's "they'll need help unloading" (said to nobody) filed "Unload Merchant Caravans".
skills T3:     Ambrose's crates, which the player's own line was already heaving, filed "Stabilize Crates".
magic T4:      "I have a task that may interest one of your... capabilities" filed "Task not named".
persist T10:   the player's own persuasion attempt filed as Madoc's job "persuade location of toll gate".
opening (factions): a crowd man's shout at the wardens filed "Refuse the Road Tax" (the Q1 of factions T7, T12).
factions T4/T6/T7: the message job asked for and agreed was never filed; "I accept the job" to @A took Q1, a job
               with no giver; the advance Juetta handed over vanished.
fighting T44:  the player's own offer of deliveries retitled Q1 on the check's "same_job: Q1".

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full8_jobs_2026_11_23
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged8-jobs-")))

from app import local_intel, quest_offers as qo, quest_parser as qp, quests, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Pale Bridge Footing",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _person(conn, name: str, role: str) -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role)
    conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _ask_with(fill: dict, check: dict):
    calls: list[dict] = []

    def ask(system, user, *, max_tokens, phase):
        calls.append({"phase": phase, "user": json.loads(user)})
        return dict(fill) if phase == qo.FILL_PHASE else dict(check)

    return ask, calls


def _dropped(report: dict) -> list[str]:
    return [f.get("dropped") for f in report["fills"] if f.get("dropped")]


# ---------------------------------------------------------------------------
# Recorded lines, prose and the 8B's recorded answers (model_trace quest_fill / quest_check)
# ---------------------------------------------------------------------------
FIGHT_T8_LINE = 'I say to Osric Sallow @B, "Good day, porter. I am Maren. Heavy loads this morning?"'
FIGHT_T8_PROSE = (
    "“Good day, porter. I am Maren. Heavy loads this morning?” you ask. You enter Cinderford Market [[L1]], a bustling "
    "hub of trade and commerce in the frontier. Osric Sallow [[B]], the young porter you spoke to earlier, now "
    "approaches you with a look of curiosity. \"You seem to be asking about the heavy loads this early in the morn,\" "
    "he says. \"If you're interested in work, there's always plenty to go around here. Strong backs are welcome at the "
    "docks and warehouses.\"\n\n"
    "Edmund Haverill [[A]], the alchemist's runner from behind the market stall, calls out to you as well. \"Heavy "
    "loads indeed!\" he remarks with a smile, glancing over his shoulder at the crates stacked nearby. \"I can see why "
    "you'd notice. The merchant caravans are arriving today, and they'll need help unloading.\"")
FIGHT_T8_NPCS = [{"code": "A", "name": "Edmund Haverill", "role": "alchemist's runner"},
                 {"code": "B", "name": "Osric Sallow", "role": "porter"}]
# turn-057e0ae2-000009-player.json
FIGHT_T8_FILL = {"task": "Help unload merchant caravans", "title": "Unload Merchant Caravans",
                 "place": "Cinderford Market", "pay": "not specified", "gold": 0}
FIGHT_T8_CHECK = {"who_does_it": "the player", "why": "Edmund Haverill mentions the merchant caravans arriving and "
                  "needing help unloading, implying the player could assist with this task."}

SKILLS_T3_LINE = ("\"Thank you for stopping, Ambrose. Your load has slipped; let me help.\" I put my shoulder to the "
                  "sagging crates on @A's cart and heave them back into place for him.")
SKILLS_T3_PROSE = (
    "You approach the older man with a smile. \"Thank you for stopping, Ambrose. Your load has slipped; let me "
    "help,\" you say.\n\n"
    "Ambrose [[A]] looks at you, surprised but grateful. \"I suppose I could use an extra hand. Those crates are "
    "getting unruly.\" He nods towards the sagging boxes cluttering one side of his cart. \"If you can give them a "
    "good heave to get them back in line, I'd be much obliged.\"\n\n"
    "You put your shoulder to the task, bracing your feet and gripping the edge of the crate.\n\n"
    "\"Much appreciated,\" he says once they are all secure again. \"I'm supposed to get these delivered before "
    "midday to the Cloth Hall. The guild is not known for its patience.\"")
SKILLS_T3_NPCS = [{"code": "A", "name": "Ambrose", "role": "carter"}]
# turn-23ebe5c3-000004-player.json
SKILLS_T3_FILL = {"task": "give the crates a good heave to get them back in line", "title": "Stabilize Crates",
                  "place": "Ash Road", "pay": "Much appreciated", "gold": "0"}
SKILLS_T3_CHECK = {"who_does_it": "the player", "why": "The player offers to help Ambrose stabilize the crates on his cart."}

MAGIC_T4_LINE = ("\"I am looking for honest work, @A. Is there a job you need done? Name the task and what you would "
                 "pay, and I will hear it.\"")
MAGIC_T4_PROSE = (
    "“I am looking for honest work, Clemence Lacey. Is there a job you need done? Name the task and what you would "
    "pay, and I will hear it,” you ask. You approach Clemence Lacey [[A]], a charm seller standing behind her wares at "
    "the gate into Stookworth [[L2]]. The early morning light casts long shadows as you draw near. \"Ah! A fellow "
    "adventurer seeking work in our fair city,\" she says with a knowing nod and a sly grin. \"I have a task that may "
    "interest one of your... capabilities.\"")
MAGIC_T4_NPCS = [{"code": "A", "name": "Clemence Lacey", "role": "charm seller"}]
# turn-319158f0-000005-player.json
MAGIC_T4_FILL = {"task": "a task that may interest one of your... capabilities", "title": "Task not named",
                 "place": "Sect Outer Court Gate, Stookworth", "pay": "what you would pay", "gold": "0"}
MAGIC_T4_CHECK = {"who_does_it": "the player"}

PERSIST_T10_LINE = ("I step back with my hands open and lowered. \"Forgive me, @F, that was a fool's temper. Take this "
                    "back as amends,\" I say, and I give him my tin lantern !I4. Then I try to persuade him to tell me "
                    "where the toll gate stands.")
PERSIST_T10_PROSE = (
    "You step away from Madoc [[F]], hands open and palms facing him. \"Forgive me, Madoc, that was a fool's temper. "
    "Take this back as amends,\" You pull the lantern from your belt pouch and offer it to him.\n\n"
    "Madoc [[F]] takes the lantern and frowns at its dented side. \"You've got a lot of nerve, thief,\" he says, but "
    "there is less heat in his words now than before. \"I suppose I should thank you for returning my wares. But this "
    "isn't over.\"\n\n"
    "You pause for a long moment, then venture, \"If I might... Where does the toll gate stand? I've been asking "
    "around and no one will say.\"\n\n"
    "Madoc [[F]]'s frown deepens. \"The gate is past the river bridge on the road to Stookworth,\" he says, then more "
    "loudly: \"Now be off! Don't let me see your face again.\"")
PERSIST_T10_NPCS = [{"code": "F", "name": "Madoc", "role": "tinker"}]
# turn-837f9c36-000011-player.json
PERSIST_T10_FILL = {"task": "persuade tinker to reveal toll gate location", "title": "persuade location of toll gate",
                    "place": "Toll Gate", "pay": "empty", "gold": "0"}
PERSIST_T10_CHECK = {"who_does_it": "the player", "why": "Then I try to persuade him to tell me where the toll gate stands.",
                     "same_job": "none"}

OPENING_PROSE = (
    "Outside, a small crowd has gathered at the base of Pale Bridge, which spans the river just beyond the town. A "
    "group of toll wardens in dark blue uniforms are arguing with several men in rough clothing.\n\n"
    "\"Your 'toll' is theft,\" one of the rough-clothed men shouts. \"We pay taxes to the guild, not you!\"")
OPENING_LINE = "__opening_scene_request__: Begin the playthrough before the player acts."
# turn-ad715679-000001-opening.json
OPENING_FILL = {"task": "Your 'toll' is theft, We pay taxes to the guild, not you!", "title": "Refuse the Road Tax",
                "place": "Pale Bridge Footing", "pay": "none", "gold": 0}
OPENING_CHECK = {"who_does_it": "the player"}

FACTIONS_T4_LINE = ("\"@A, is there River Guild work to be had here, a message or a parcel I could carry for them for "
                    "pay?\" I ask.")
FACTIONS_T4_PROSE = (
    "“Juetta, is there River Guild work to be had here, a message or a parcel I could carry for them for pay?” you "
    "ask. You lean against the wall inside Gilchrist's Lodge, nursing a cup of herbal tea. Juetta [[A]] spots you and "
    "approaches, her eel basket over one arm. \"Another traveler looking for work?\" she asks with a wry smile. \"I've "
    "got a small message that needs carrying to the other side of the bridge. Just across the water from here is the "
    "headquarters of the very influential - or notorious depending on who you ask - group known as the 'Rising Tide'.\"")
FACTIONS_T6_LINE = ("\"I will carry your message across the bridge to the Rising Tide, @A. What will you pay me for it?\" "
                    "I ask.")
FACTIONS_T6_PROSE = (
    "“I will carry your message across the bridge to the Rising Tide, Juetta. What will you pay me for it?” you ask. You "
    "approach Juetta [[A]], who is cleaning fish on the wharf. She wipes her hands on her apron and holds out one of "
    "her silver coins, its surface catching the light with a glint. \"I can send a message there for a soft silver "
    "piece,\" Juetta [[A]] says, her voice tinged with an edge of business-like determination. \"Do we have a deal, "
    "then?\" she asks, her calloused fingers still holding out the coin. \"I'll need that message delivered by day's "
    "end.\"")
# turn-ad715679-000007-player.json
FACTIONS_T6_FILL = {"task": "carry a message across the bridge", "title": "message carrier",
                    "place": "Pale Bridge Footing", "pay": "a soft silver piece", "gold": "0"}
FACTIONS_NPCS = [{"code": "A", "name": "Juetta", "role": "eel fisher"}]
FACTIONS_T7_LINE = ("\"Then it is agreed, @A: I accept the job and will carry the message to the Rising Tide for that "
                    "pay,\" I say.")
FACTIONS_T7_PROSE = (
    "You finish the deal with Juetta [[A]]. \"Then it is agreed, Juetta: I accept the job and will carry the message to "
    "the Rising Tide for that pay,\" you tell her.\n\n"
    "Juetta [[A]] nods, a smile spreading across her face. \"Excellent. You have yourself a deal then, Maren Ostrel.\" "
    "She fishes out a soft silver piece from her apron pocket and hands it over. \"Here's your payment in advance. I "
    "trust you'll do right by us.\"")

FIGHT_T44_LINE = ("I say to Edmund Haverill @A, \"I would like to earn your trust back. I will carry your deliveries at "
                  "dawn every day this week, if you will have me.\"")
FIGHT_T44_PROSE = (
    "\"I would like to earn your trust back,\" you say, extending a hand to him. \"I will carry your deliveries at "
    "dawn every day this week, if you will have me.\"\n\n"
    "Edmund looks up from his book with a guarded expression. After a tense moment, he nods curtly.\n\n"
    "\"Very well,\" he says after a moment. \"We'll see how reliable you are. Meet me at the market gate at first light "
    "each morning this week, and I'll give you packages to deliver. If you do it quickly and without loss, there may "
    "be more work in it for you.\"")
# turn-057e0ae2-000045-player.json
FIGHT_T44_FILL = {"task": "Meet me at the market gate at first light each morning this week, and I'll give you "
                          "packages to deliver.", "title": "Deliver packages", "place": "Cinderford Market",
                  "pay": "If you do it quickly and without loss, there may be more work in it for you.", "gold": "0"}
FIGHT_T44_CHECK = {"who_does_it": "the player", "why": "Edmund Haverill tasks the player with delivering packages",
                   "same_job": "Q1"}
FIGHT_T44_JOBS = [{"code": "Q1", "title": "Unload Merchant Caravans", "giver": "Edmund Haverill", "status": "offered"}]


# ---------------------------------------------------------------------------
class NoRowWithoutAnAsk(unittest.TestCase):
    """Fault 1: no job is filed unless someone asks the player to do a task named in their own words."""

    def test_work_said_to_nobody_files_nothing(self):
        ask, _ = _ask_with(FIGHT_T8_FILL, FIGHT_T8_CHECK)
        report = qo.run_offer_pass(FIGHT_T8_PROSE, FIGHT_T8_LINE, npcs=FIGHT_T8_NPCS, ask=ask)
        self.assertNotIn("Unload Merchant Caravans", [p["title"] for p in report["new"]], report)
        self.assertIn("not_put_to_player", _dropped(report))

    def test_the_players_own_deed_files_nothing(self):
        self.assertFalse(qp.player_asks_for_work(SKILLS_T3_LINE))
        ask, _ = _ask_with(SKILLS_T3_FILL, SKILLS_T3_CHECK)
        report = qo.run_offer_pass(SKILLS_T3_PROSE, SKILLS_T3_LINE, npcs=SKILLS_T3_NPCS, ask=ask)
        self.assertEqual(report["new"], [], report)
        self.assertIn("players_own_deed", _dropped(report))

    def test_a_task_that_names_no_work_files_nothing(self):
        card = qo.parse_fill(MAGIC_T4_FILL)
        self.assertNotEqual(card["title"], "Task not named")
        self.assertTrue(qo.task_not_named(card))
        ask, calls = _ask_with(MAGIC_T4_FILL, MAGIC_T4_CHECK)
        report = qo.run_offer_pass(MAGIC_T4_PROSE, MAGIC_T4_LINE, npcs=MAGIC_T4_NPCS, ask=ask, asked_for_work=True)
        self.assertEqual(report["new"], [], report)
        self.assertNotIn(qo.CHECK_PHASE, [c["phase"] for c in calls])

    def test_a_named_task_still_counts(self):
        self.assertFalse(qo.task_not_named({"task": "carry a small message to the other side of the bridge"}))
        self.assertFalse(qo.task_not_named({"task": "a delivery job to the mill"}))
        self.assertFalse(qo.task_not_named({"task": "Help unload merchant caravans"}))

    def test_the_players_persuasion_is_not_a_job_from_the_one_persuaded(self):
        ask, _ = _ask_with(PERSIST_T10_FILL, PERSIST_T10_CHECK)
        report = qo.run_offer_pass(PERSIST_T10_PROSE, PERSIST_T10_LINE, npcs=PERSIST_T10_NPCS, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_a_shout_at_someone_else_is_no_job(self):
        ask, _ = _ask_with(OPENING_FILL, OPENING_CHECK)
        report = qo.run_offer_pass(OPENING_PROSE, OPENING_LINE, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_fill_words_for_none_are_empty(self):
        card = qo.parse_fill(FIGHT_T8_FILL)
        self.assertEqual(card["pay"], "")
        self.assertEqual(qo.parse_fill(PERSIST_T10_FILL)["pay"], "")

    def test_an_ask_put_to_the_player_still_files(self):
        line = 'I say to @A, "Any work going?"'
        prose = ("Ambrose [[A]] scratches his chin. \"Could you haul these sacks of grain up to the mill for me? I pay "
                 "a copper a sack,\" he says.")
        fill = {"task": "haul these sacks of grain up to the mill", "title": "Haul grain to the mill", "place": "",
                "pay": "A copper a sack", "gold": 0}
        ask, _ = _ask_with(fill, {"who_does_it": "the player"})
        report = qo.run_offer_pass(prose, line, npcs=SKILLS_T3_NPCS, ask=ask, asked_for_work=True)
        self.assertEqual([p["title"] for p in report["new"]], ["Haul grain to the mill"], report)
        # Unasked, with no pay named, the address gate decides: put to the player, it files.
        unpaid = prose.replace("I pay a copper a sack", "It is a job I need done")
        report = qo.run_offer_pass(unpaid, "I nod to @A.", npcs=SKILLS_T3_NPCS, ask=ask)
        self.assertEqual([p["title"] for p in report["new"]], ["Haul grain to the mill"], report)
        # The address gate itself: the sentence naming the work, put to the player, passes; said to nobody, not.
        haul = {"line": "Could you haul these sacks of grain up to the mill for me? A copper a sack."}
        self.assertTrue(qo.put_to_player(fill, haul))
        self.assertTrue(qo.put_to_player(fill, {"line": "Haul these sacks of grain up to the mill."}))
        self.assertTrue(qo.put_to_player(fill, {"line": "You'll haul these sacks of grain up to the mill."}))
        self.assertFalse(qo.put_to_player(qo.parse_fill(FIGHT_T8_FILL), {
            "line": "The merchant caravans are arriving today, and they'll need help unloading."}))


class TheDiscussedJobIsFiledAndTaken(unittest.TestCase):
    """Fault 2: the message job asked for (T4) and agreed (T6) gets a row; a bare accept binds to its giver."""

    def test_a_question_naming_work_asks_for_work(self):
        self.assertTrue(qp.player_asks_for_work(FACTIONS_T4_LINE))
        candidates, _ = qo.find_offer_candidates(FACTIONS_T4_PROSE, FACTIONS_T4_LINE, npcs=FACTIONS_NPCS,
                                                 asked_for_work=qp.player_asks_for_work(FACTIONS_T4_LINE))
        self.assertTrue(any("small message" in c["line"] for c in candidates), candidates)

    def test_the_proposal_answered_by_the_giver_is_filed(self):
        jobs = [{"code": "Q1", "title": "Refuse the Road Tax", "giver": "", "giver_code": "", "status": "offered"}]
        ask, _ = _ask_with(FACTIONS_T6_FILL, {"who_does_it": "the player"})
        report = qo.run_offer_pass(FACTIONS_T6_PROSE, FACTIONS_T6_LINE, npcs=FACTIONS_NPCS, ask=ask,
                                   open_jobs=jobs, took_on_work=True)
        self.assertEqual([p["title"] for p in report["new"]], ["message carrier"], report)

    def test_a_bare_accept_to_a_person_takes_no_one_elses_job(self):
        row = {"id": 1, "code": "Q1", "title": "Refuse the Road Tax", "description": "", "giver": "", "giver_code": ""}
        self.assertIsNone(local_intel.typed_offer_choice([row], FACTIONS_T7_LINE))
        self.assertEqual(qo.typed_accepts(FACTIONS_T7_LINE, [dict(row, status="offered")], npcs=FACTIONS_NPCS), [])
        # Her own job, the newest of hers, is what the yes takes.
        mine = {"id": 2, "code": "Q2", "title": "message carrier", "description": "", "giver": "Juetta",
                "giver_code": "A"}
        older = {"id": 3, "code": "Q3", "title": "eel pots", "description": "", "giver": "Juetta", "giver_code": "A"}
        self.assertIs(local_intel.typed_offer_choice([row, mine], FACTIONS_T7_LINE), mine)
        self.assertIs(local_intel.typed_offer_choice([row, mine, older], "@A: I accept the job."), older)
        # A line naming nobody by code keeps the one-offer rule.
        self.assertIs(local_intel.typed_offer_choice([row], "I accept the job."), row)

    def test_the_engine_accept_reads_the_givers_code(self):
        _start()
        with connect().closing() as conn:
            juetta = _person(conn, "Juetta", "eel fisher")
            quests.create_quest(conn, title="Refuse the Road Tax", steps=[{"title": "refuse"}], status="offered")
            line = FACTIONS_T7_LINE.replace("@A", f"@{juetta['code']}")
            self.assertIsNone(local_intel.accept_offered_quest(conn, line, 8))
            status = conn.execute("SELECT status FROM quests WHERE title = 'Refuse the Road Tax'").fetchone()[0]
            self.assertEqual(status, "offered")
            quests.create_quest(conn, title="Carry the message", steps=[{"title": "carry the message"}],
                                status="offered", giver_npc_id=int(juetta["id"]))
            taken = local_intel.accept_offered_quest(conn, line, 8)
            self.assertIsNotNone(taken)
            self.assertEqual(taken["title"], "Carry the message")
        offers = {o["title"]: o for o in local_intel.list_open_offers(limit=8)}
        self.assertEqual(offers["Refuse the Road Tax"]["giver_code"], "")


class TheAdvanceIsNotLost(unittest.TestCase):
    """Fault 3: pay the giver calls "in advance" with no sum read is refused and noted, not dropped silently."""

    def test_the_advance_names_the_givers_job(self):
        _start()
        with connect().closing() as conn:
            juetta = _person(conn, "Juetta", "eel fisher")
            quests.create_quest(conn, title="Carry the message", steps=[{"title": "carry the message"}],
                                status="active", giver_npc_id=int(juetta["id"]))
            prose = FACTIONS_T7_PROSE.replace("[[A]]", f"[[{juetta['code']}]]")
            job = qp.advance_without_sum(conn, narration=prose)
            self.assertIsNotNone(job)
            self.assertEqual(job["title"], "Carry the message")
            # No advance in the giver's words: nothing to note.
            self.assertIsNone(qp.advance_without_sum(conn, narration=FACTIONS_T6_PROSE))


class APlayersOfferIsNotARetelling(unittest.TestCase):
    """Fault 4: the player's own offer of deliveries is new work, never Q1 told again."""

    def test_no_retell_when_the_player_took_on_new_work(self):
        ask, _ = _ask_with(FIGHT_T44_FILL, FIGHT_T44_CHECK)
        report = qo.run_offer_pass(FIGHT_T44_PROSE, FIGHT_T44_LINE, npcs=FIGHT_T8_NPCS, ask=ask,
                                   open_jobs=FIGHT_T44_JOBS, took_on_work=True)
        self.assertTrue(report["new"], report)
        self.assertNotIn("retells", report["new"][0])
        self.assertEqual(report["checks"][0]["same_job"], "")


if __name__ == "__main__":
    unittest.main()
