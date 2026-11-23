"""Jobs, from the tenth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full10/stage_<name>/run1/data/model_traces (trace file = turn + 1).

relationships T7: an apology ("You do honest work") read as an ask for work: the address gates were skipped and
                  Avice's remark filed the job "commend Godfrey's honesty".
items T38:        "If you need a pair of mittens ..., come see me" (the player's wish, not a task) passed the address
                  gate and filed "Fur Salesman".
fighting T36/T48: a retelling of Q1 replaced its title and steps.
factions T5-T6:   the check answered who_does_it as JSON true and the stated "Twenty silver for a full cartload" job
                  was refused; the accept a turn later filed it with the engine's 28800.
factions T16:     progress on the one step added a done step "Carrying" and renumbered the step to 2 of 2.
magic T4:         the wage "They'll pay well for its safe delivery. A silver piece ..." was also a buy offer for the
                  sealed letter at 100 (a second _FOR_THE_WORK_RE had replaced the wage reader's).
persist T1:       "we could use an extra pair of hands" read as a suggestion: the errand had no row until the accept.
factions T4/T5:   work asks read as the guild-hall direction question; a repeat of a held mark re-wrote the map.
quest_parser:     _int(None) raised a swallowed TypeError (validate, reward karma).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full10_jobs_2026_11_23
"""
from __future__ import annotations

import contextlib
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged10-jobs-")))

from app import clerk_scene, local_intel, quest_offers as qo, quest_parser as qp, quests, turn_ledger  # noqa: E402


def _ask_with(fill: dict, check: dict):
    calls: list[dict] = []

    def ask(system, user, *, max_tokens, phase):
        calls.append({"phase": phase})
        return dict(fill) if phase == qo.FILL_PHASE else dict(check)

    return ask, calls


@contextlib.contextmanager
def _notes():
    ledger = turn_ledger.Ledger("test")
    token = turn_ledger._CURRENT.set(ledger)
    try:
        yield ledger
    finally:
        turn_ledger._CURRENT.reset(token)


def _decisions(ledger) -> list[str]:
    return [str(n.get("decision") or "") for n in ledger.notes]


def _fresh():
    from app.db import connect, init_db

    init_db()
    conn = connect()
    conn.execute("PRAGMA foreign_keys = OFF")
    for table in ("quest_steps", "quests", "journal", "npcs"):
        conn.execute(f"DELETE FROM {table}")
    return conn


# ---------------------------------------------------------------------------
# Recorded lines (player_input, final_turn.narration) and the 8B's recorded answers
# ---------------------------------------------------------------------------
# relationships, turn-b0df552b-000008
REL_T7_LINE = '"Forgive me, Godfrey. That was unkind and untrue. You do honest work, and I am sorry I spoke so."'
REL_T7_CARD = {"task": "speak well of Godfrey's reliability", "title": "commend Godfrey's honesty",
               "place": "Cinderford Market", "pay": "valuables", "gold": "0"}
REL_T7_AVICE = "He's usually quite reliable. You're safe leaving valuables with him."

# items, turn-5ce247a2-000039
ITEMS_T38_LINE = "I pick the otter pelt back up from the ground and put it in my pack."
ITEMS_T38_SAID = ("You'll find the best prices here, but I can't vouch for the quality of furs at all the stands. If you "
                  "need a pair of mittens while you're out and about in this weather, come see me.")
ITEMS_T38_CARD = {"task": "selling furs, mittens", "title": "Fur Salesman", "place": "Cinderford Market",
                  "pay": "empty", "gold": "0"}

# factions, turn-f47d59c5-000005 / -000006 / -000007 / -000017
FAC_T4_LINE = ('"I am looking for honest work, @A. Is there River Guild work to be had, a message or a sack of salt I could '
               'carry for pay?" I ask.')
FAC_T5_LINE = '"Give me the job, @A: what must I carry, where to, and what will the Guild pay me?" I say.'
FAC_T5_PROSE = (
    "“Give me the job, Eadric Vane: what must I carry, where to, and what will the Guild pay me?” you ask. You approach "
    "Eadric Vane [[A]], the friendly salt carrier. Eadric chuckles, wiping sweat from his brow as he surveys the barge. "
    "\"Well, Maren Ostrel, you've got a keen eye for opportunity! We're always in need of strong backs here on the "
    "Stookworth - plenty of salt to haul and goods to ferry across the river. The toll wardens are pressuring us hard "
    "these days. We could use some extra help keeping things running smooth.\"\n\n"
    "He gestures towards a stack of burlap sacks. \"There's always salt to be had down by the docks. If you can carry "
    "those bags up to our stockyard, we'll pay you well. Twenty silver for a full cartload - it'd keep you busy all day. "
    "What do you say?\""
)
FAC_T5_CHECK = {"who_does_it": True, "why": "The player is to do the task, not Eadric Vane."}
FAC_T6_LINE = '"Then it is agreed, @A: I accept the job for that pay," I say.'
FAC_T6_PROSE = (
    "“Then it is agreed, Eadric Vane: I accept the job for that pay,” you say. Eadric Vane [[A]], the friendly salt "
    "carrier, nods approvingly at your agreement. \"Excellent,\" he says with a smile. \"Then we have an accord. I'll "
    "bring you those bags of salt down by the docks, and for carrying them up to our stockyard, you'll receive a fair "
    "wage.\""
)
FAC_T6_CARD = {"task": "carry bags of salt from docks to stockyard", "title": "Salt Carrier",
               "place": "docks to stockyard", "pay": "a fair wage", "gold": 0}
FAC_T2_LINE = ('"Then I stand with the River Guild, @A. Where is the nearest guild hall? I want to find the River Guild," '
               'I ask.')

# magic, turn-367f143b-000005
MAGIC_T4_SAID = ("This is for their eyes only. They'll pay well for its safe delivery. A silver piece and your keep at "
                 "Gilchrist's Lodge on the way.")

# persist, turn-1959b3a7-000002
PERSIST_T1_LINE = ('I walk up to @A and greet her. "Good morning. I am Maren, a river trader\'s daughter. Does the River '
                   'Guild or anyone at this landing need an errand run for honest coin?"')
PERSIST_T1_PROSE = (
    "“Good morning. I am Maren, a river trader's daughter. Does the River Guild or anyone at this landing need an "
    "errand run for honest coin?” you ask. You approach Sarra Cobb [[A]], the village reeve. She looks up from her list "
    "as you greet her. \"Good morning,\" she says with a smile. \"Maren Ostrel - a river trader's daughter, if I heard "
    "correctly? What brings you to Stookworth today?\"\n\n"
    "She pauses for a moment, glancing at the list in her hand, then back at you. \"Truth be told, we could use an "
    "extra pair of hands,\" she admits. \"The River Guild is looking for someone to run some errands around town and "
    "down by the docks - fetch supplies, help with deliveries, that sort of thing. Honest coin paid, if you're "
    "interested.\""
)

EADRIC = [{"code": "A", "name": "Eadric Vane", "role": "salt carrier", "id": 1}]
SARRA = [{"code": "A", "name": "Sarra Cobb", "role": "village reeve", "id": 1}]


class ChatterIsNoJob(unittest.TestCase):
    """Fault 1: the one condition (why_not_a_job) and its two misread inputs."""

    def test_an_apology_that_calls_the_work_honest_is_no_ask_for_work(self):
        self.assertFalse(qp.player_asks_for_work(REL_T7_LINE))
        # The asks of the same run stay asks.
        self.assertTrue(qp.player_asks_for_work(FAC_T4_LINE))
        self.assertTrue(qp.player_asks_for_work(FAC_T5_LINE))

    def test_avices_remark_fails_the_condition_without_an_ask(self):
        with _notes():
            why, _named = qo.why_not_a_job(REL_T7_CARD, {"line": REL_T7_AVICE, "kind": "spoken"},
                                           player_input=REL_T7_LINE)
        self.assertTrue(why, "a remark about Godfrey is no job put to the player")

    def test_the_players_wish_is_not_a_task_put_to_them(self):
        # The speaker as the turn's roster recorded him.
        madoc = {"code": "A", "name": "Madoc Westcott", "role": "expert on all things furred", "id": 1}
        candidate = {"line": ITEMS_T38_SAID, "kind": "spoken", "speaker": madoc}
        self.assertFalse(qo.put_to_player(ITEMS_T38_CARD, candidate))
        with _notes() as ledger:
            why, _named = qo.why_not_a_job(ITEMS_T38_CARD, candidate, player_input=ITEMS_T38_LINE)
        self.assertEqual(why, "not_put_to_player")
        self.assertIn("offer_not_put_to_player", _decisions(ledger))


class CheckAnsweredWithABool(unittest.TestCase):
    """Fault 3, first half: who_does_it: true is undecided, not a refusal; the stated pay files the job."""

    def test_a_bool_answer_is_undecided(self):
        parsed = qo.parse_check(FAC_T5_CHECK)
        # Not "True" read as a name that is not the player (a refusal): undecided, which the pass settles on the
        # giver's named pay.
        self.assertTrue(parsed.get("undecided"), parsed)

    def test_the_stated_job_is_filed_on_the_offer_turn_at_twenty_silver(self):
        fill = {"task": "carry salt from docks to stockyard", "title": "Salt Hauler", "place": "Stookworth",
                "pay": "twenty silver for a full cartload"}
        ask, _calls = _ask_with(fill, FAC_T5_CHECK)
        with _notes():
            report = qo.run_offer_pass(FAC_T5_PROSE, FAC_T5_LINE, npcs=EADRIC, asked_for_work=True, ask=ask)
        self.assertEqual(len(report["new"]), 1, report)
        reward = report["new"][0].get("reward") or {}
        self.assertEqual(qp.story_pay_units(reward.get("gold"), reward.get("text")), 2000)


class PayFromTheOfferTurn(unittest.TestCase):
    """Fault 3, second half: a job filed on the accept takes the sum the giver said the turn before."""

    def setUp(self):
        self.conn = _fresh()
        self.addCleanup(self.conn.close)
        self.conn.execute("INSERT INTO npcs (id, code, location_id, name, role) VALUES (1, 'A', 1, 'Eadric Vane', 'salt carrier')")
        self.conn.execute("INSERT INTO journal (turn, kind, content) VALUES (6, 'narration', ?)", (FAC_T5_PROSE,))

    def test_the_giver_said_twenty_silver(self):
        self.assertEqual(qp.pay_said_last_turn(self.conn, 7, 1), 2000)

    def test_no_sum_last_turn_is_nothing(self):
        self.assertEqual(qp.pay_said_last_turn(self.conn, 8, 1), 0)

    def test_the_accept_files_the_said_pay_not_the_default(self):
        ask, _calls = _ask_with(FAC_T6_CARD, {"who_does_it": "the player", "why": "You have agreed"})
        with _notes() as ledger:
            report = qo.run_offer_pass(FAC_T6_PROSE, FAC_T6_LINE, npcs=EADRIC, took_on_work=True, ask=ask)
            self.assertEqual(len(report["new"]), 1, report)
            out = qp.apply_quest_changes(self.conn, {"new": report["new"], "updates": [], "source": "checked"},
                                         narration=FAC_T6_PROSE, player_input=FAC_T6_LINE, turn=7)
        self.assertTrue(out.get("created"), out)
        row = self.conn.execute("SELECT reward_units, status FROM quests ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual(int(row["reward_units"]), 2000)
        self.assertIn("pay_from_last_turn_offer", _decisions(ledger))


class RetellingKeepsTheJob(unittest.TestCase):
    """Fault 2: a retelling bound to Q1 keeps its stored title and steps."""

    def test_title_and_steps_stay(self):
        conn = _fresh()
        self.addCleanup(conn.close)
        conn.execute("INSERT INTO npcs (id, code, location_id, name, role) VALUES (1, 'A', 1, 'Tilda Whitlock', 'local')")
        qid = quests.create_quest(conn, title="Mind the children", status="offered", giver_npc_id=1,
                                  steps=[{"title": "Watch Tilda's children at the market"}])
        # fighting T36: the recorded fill and check (same_job Q1) on Tilda's line.
        narration = ("“I am back, Tilda. Thank you for not turning me away. Is there anything I can do for you today?” "
                     "you ask. You return to Tilda Whitlock [[A]]'s familiar face in the market. She greets you warmly, "
                     "\"I'm glad you came back, Maren. You can help with my children again today.\"")
        reply = {"new": [{"title": "nursemaid", "giver": "A", "difficulty": "normal", "summary": "help with her children",
                          "steps": [{"title": "help with her children"}],
                          "reward": {"gold": 0, "xp": 0, "items": [], "text": ""},
                          "offer_line": "You can help with my children again today.",
                          "evidence": "You can help with my children again today.", "retells": f"Q{qid}",
                          "_from_mark": True}],
                 "updates": [], "source": "checked"}
        line = 'I say to Tilda Whitlock @A, "I am back, Tilda. Is there anything I can do for you today?"'
        with _notes() as ledger:
            qp.apply_quest_changes(conn, reply, narration=narration, player_input=line, turn=37)
        quest = quests.get_quest(conn, qid)
        self.assertEqual(quest["title"], "Mind the children")
        self.assertEqual([s["title"] for s in quest["steps"]], ["Watch Tilda's children at the market"])
        self.assertEqual(int(conn.execute("SELECT COUNT(*) AS n FROM quests").fetchone()["n"]), 1)
        self.assertIn("offer_retold", _decisions(ledger))


class ProgressCompletesTheStep(unittest.TestCase):
    """Fault 4: progress on the one step completes it in place."""

    def test_carrying_completes_the_carry_step(self):
        conn = _fresh()
        self.addCleanup(conn.close)
        qid = quests.create_quest(conn, title="Salt Carrier", status="active", notes=quests.STEPS_FROM_PLAY_NOTE,
                                  reward_gold=0, reward_units=2000,
                                  steps=[{"title": "carry bags of salt from docks to stockyard"}])
        self.assertTrue(quests.steps_from_play(quests.get_quest(conn, qid)))
        with _notes():
            logged = quests.log_job_progress(conn, qid, "carrying", turn=17, source="prose")
        self.assertTrue(logged and logged.get("in_place"), logged)
        quest = quests.get_quest(conn, qid)
        self.assertEqual(int(quest["total_steps"]), 1)
        self.assertEqual([(s["title"], s["status"]) for s in quest["steps"]],
                         [("carry bags of salt from docks to stockyard", "completed")])
        self.assertEqual(quest["status"], "active")
        done = quests.complete_quest_step(conn, qid, turn=19, source="engine")
        self.assertTrue(done["completed"])


class AWageIsNoPrice(unittest.TestCase):
    """Fault 5: the wage reader reads "for its safe delivery"; the Clerk files no buy offer from it."""

    def test_pay_for_the_delivery_is_a_wage(self):
        self.assertTrue(qp.pays_for_work(MAGIC_T4_SAID))
        self.assertTrue(clerk_scene._is_wage(MAGIC_T4_SAID))

    def test_the_two_readers_have_their_own_names(self):
        self.assertIsNot(qp._FOR_THE_WORK_RE, qp._PAID_FOR_THE_WORK_RE)
        self.assertTrue(qp._FOR_THE_WORK_RE.search("Two silver for the delivery."))
        self.assertTrue(qp._PAID_FOR_THE_WORK_RE.search("Here, you've earned this."))


class AnOfferedErrandIsACandidate(unittest.TestCase):
    """Fault 6: "we could use an extra pair of hands" is a need stated, not a suggestion."""

    def test_the_reeves_errand_is_a_candidate(self):
        candidates, dropped = qo.find_offer_candidates(PERSIST_T1_PROSE, PERSIST_T1_LINE, npcs=SARRA, asked_for_work=True)
        self.assertTrue(candidates, dropped)
        self.assertFalse([d for d in dropped if "suggestion" in json.dumps(d)])

    def test_a_suggestion_still_is_one(self):
        self.assertTrue(qo._SUGGESTION_RE.search("we could try the north road instead"))


class AWorkAskIsNoDirectionAsk(unittest.TestCase):
    """Fault 7: the work asks are not the guild-hall question; a held mark told again writes nothing."""

    def test_work_asks_are_not_direction_questions(self):
        self.assertIsNone(local_intel.parse_direction_question(FAC_T4_LINE))
        self.assertIsNone(local_intel.parse_direction_question(FAC_T5_LINE))
        self.assertIsNotNone(local_intel.parse_direction_question(FAC_T2_LINE))
        self.assertIsNotNone(local_intel.parse_direction_question("I'm looking for the guild."))

    def test_a_held_mark_told_again_saves_nothing(self):
        from unittest import mock

        chart = {"scale": "world", "width": 20, "height": 20, "revealed": [],
                 "knowledge": {"settlements": [], "notes": []}}
        hint = {"told": True, "x": 5, "y": 6, "label": "Guild hall"}
        with mock.patch("app.tile_world._save_map_payload") as save, mock.patch.object(local_intel, "_plot_told", create=True):
            with _notes():
                try:
                    local_intel._record_hint(None, hint, 4, chart=chart)
                except Exception:
                    pass
            first = save.call_count
            with _notes() as ledger:
                notes = local_intel._record_hint(None, hint, 5, chart=chart)
        self.assertEqual(first, 1)
        self.assertEqual(save.call_count, 1)
        self.assertEqual(notes, [])
        self.assertIn("direction_already_marked", _decisions(ledger))


class NoneIsTheDefault(unittest.TestCase):
    """Fault 8: _int(None) is the default, not a swallowed TypeError."""

    def test_int_of_none(self):
        self.assertEqual(qp._int(None), 0)
        self.assertEqual(qp._int(None, 3), 3)
        self.assertEqual(qp._int("12 gold"), 12)


if __name__ == "__main__":
    unittest.main()
