"""Jobs, from the ninth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full9/stage_<name>/run1/data*/model_traces (trace file = turn + 1).

map T2:       a compliment ("lighting people's homes is good, honest work") read as an ask for work, which skipped
              the address gate, so Dora's small talk was filed as the job "Candlemaker".
factions T5:  Tilda's answer naming the work and "10 gold coins" had no "you" in it, so it was no candidate; T6's
              accept then filed "Delicate task" with the engine's 74000.
persist T1:   the lodge keeper's task and, in a paragraph of its own, her pay ("a copper piece per trip") were two
              candidates; the job was filed from the first with the engine's 30500.
magic T8:     the check pasted its own choices back ("the player, or Benedict"); the stable job asked for and priced
              at a silver a day was dropped with no note, so the T10 accept had nothing to take.
magic T5:     "I take the job" with no task named files nothing (offer_task_not_named): correct, kept.

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full9_jobs_2026_11_23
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged9-jobs-")))

from app import quest_offers as qo, quest_parser as qp, turn_ledger  # noqa: E402
from app.conversation import spoken_lines  # noqa: E402


def _ask_with(fill: dict, check: dict):
    calls: list[dict] = []

    def ask(system, user, *, max_tokens, phase):
        calls.append({"phase": phase, "user": json.loads(user)})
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


def _dropped(report: dict) -> list[str]:
    return [f.get("dropped") for f in report["fills"] if f.get("dropped")]


def _pay_units(proposal: dict) -> int:
    """The pay the parser would file for a proposal: the card's words first, else the offer line's one sum."""
    reward = proposal.get("reward") or {}
    units = qp.story_pay_units(reward.get("gold"), reward.get("text"))
    if not units:
        offered = qp.offered_pay_units(str(proposal.get("offer_line") or ""))
        units = offered[0] if len(offered) == 1 else 0
    return units


# ---------------------------------------------------------------------------
# Recorded lines, prose and the 8B's recorded answers (model_trace quest_fill / quest_check)
# ---------------------------------------------------------------------------
# turn-bfec5f8f-000003-player.json
MAP_T2_LINE = ("\"Thank you, you have been kind to a stranger. What is your name? Your candles are fine work, and I think "
               "lighting people's homes is good, honest work.\" I smile at @A warmly.")
MAP_T2_PROSE = (
    "“Thank you, you have been kind to a stranger. What is your name? Your candles are fine work, and I think lighting "
    "people's homes is good, honest work,” you ask. You, Maren Ostrel, stands in the Outer Compound Yard [[L1]] of "
    "Stookworth [[L2]] talking to Dora [[A]]. The Chandler woman is finishing up her work at Gage's Shop a minute "
    "northeast. \"You have kind eyes,\" Dora [[A]] says, wiping sweat from her brow as she rolls a finished candle and "
    "sets it with others. \"And you seem like someone who appreciates honest work.\"\n\n"
    "\"Thank you,\" you replies warmly, smiling.\n\n"
    "Dora [[A]] nods in agreement. \"It keeps them safe at night. And provides a bit of warmth too on these chilly "
    "mornings.\"\n\n"
    "\"I'm Maren Ostrel, by the way,\" you says, extending her hand. \"Pleased to meet you, Maren,\" Dora [[A]] "
    "responds, shaking it firmly. \"I'm Dora. You're quite a ways from home, aren't you?\"\n\n"
    "You nods. \"Yes, I am. Traveling is my life these days.\"\n\n"
    "Dora [[A]]'s eyes take on a knowing look. \"A traveler with good sense and kindness to spare,\" she says. "
    "\"Stookworth will be glad to have you for as long as you stay.\"")
MAP_T2_NPCS = [{"code": "A", "name": "Dora", "role": "chandler"}]
MAP_T2_FILL = {"task": "keeping people's homes safe and warm with candles", "title": "Candlemaker",
               "place": "Stookworth", "pay": "empty", "gold": "0"}
MAP_T2_CHECK = {"who_does_it": "the player", "why": "The player takes on the task of thanking Dora for her kind work as "
                "a candlemaker, and smiles warmly at her."}

# turn-be5d9ac0-000006-player.json (no fill was asked on the live turn; the fill below is a stand-in reply)
FACTIONS_T5_LINE = ("\"I want honest work and a chance to hurt the wardens' purse, @A. Give me the job: what must I "
                    "carry, where to, and what will the Guild pay me?\" I say.")
FACTIONS_T5_PROSE = (
    "The air is thick with the scent of spices and the chatter of traders and customers.\n\n"
    "Tilda [[A]] greets you warmly as you approach her stall. \"Ah, hello there,\" she says with a smile.\n\n"
    "\"Not just any goods,\" Tilda [[A]] replies with a knowing look.\n\n"
    "\"I want honest work and a chance to hurt the wardens' purse, Tilda. Give me the job: what must I carry, where "
    "to, and what will the Guild pay me?\" you ask, getting right to the point.\n\n"
    "Tilda [[A]] considers your words for a moment before responding, \"A package of sensitive information to "
    "Yarrowcrown, delivered discreetly. The payment will be 10 gold coins on successful delivery.\"")
FACTIONS_NPCS = [{"code": "A", "name": "Tilda", "role": "trader"}]
FACTIONS_T5_FILL = {"task": "A package of sensitive information to Yarrowcrown, delivered discreetly",
                    "title": "Deliver a package to Yarrowcrown", "place": "Yarrowcrown",
                    "pay": "10 gold coins on successful delivery", "gold": 10}

# turn-299e3ccd-000002-player.json
PERSIST_T1_LINE = ("I walk in through the open door of Gilchrist's Lodge and greet whoever keeps it. \"Good morning. I am "
                   "Maren, a river trader's daughter. What is your name? Does the River Guild or anyone here need an "
                   "errand run for honest coin?\"")
PERSIST_T1_PROSE = (
    "You step into the dimly lit foyer of Gilchrist's Lodge. A fire crackles in the hearth to your left, casting "
    "flickering light on the weathered wooden walls. The scent of woodsmoke and stew fills the air.\n\n"
    "Behind the counter stands a middle-aged woman with graying hair pulled back in a bun. She looks up from her ledger "
    "as you approach, her eyes sharp and assessing beneath bushy brows.\n\n"
    "\"Good morning,\" she says, her voice low but steady. \"You must be new to town.\"\n\n"
    "\"I am,\" you reply with a smile. \"Good morning. I am Maren, a river trader's daughter. What is your name? Does "
    "the River Guild or anyone here need an errand run for honest coin?\" you ask.\n\n"
    "The woman raises an eyebrow at your offer. \"Honesty is welcome here. We've been needing someone to fetch "
    "supplies from the market and help out with guests.\" She pauses, considering you.\n\n"
    "\"Market deliveries can be made early tomorrow, before dawn. I could use an extra hand if you're up for it. Pay is "
    "a copper piece per trip, plus any tips from grateful patrons.\"")
# The second recorded fill, the one that read the pay paragraph.
PERSIST_T1_FILL = {"task": "make market deliveries early tomorrow, before dawn, for a copper piece per trip, plus tips",
                   "title": "market deliveries", "place": "the market", "pay": "a copper piece per trip, plus tips",
                   "gold": 0}
PERSIST_T1_CHECK = {"who_does_it": "the player", "why": "The woman offers the player the jobs of fetching supplies and "
                    "helping out with guests."}

# turn-2c688466-000009-player.json
MAGIC_T8_LINE = ("\"@C, what do you make of the River Guild and the toll wardens? And is there work at your stable for me "
                 "today? Tell me the task and the pay.\"")
MAGIC_T8_PROSE = (
    "“Benedict, what do you make of the River Guild and the toll wardens? And is there work at your stable for me "
    "today? Tell me the task and the pay,” you ask. Benedict [[C]] wipes sweat from his brow and glances your way as "
    "he tends to a saddled horse. \"The River Guild's been a thorn in the toll wardens' side for years now,\" he says. "
    "\"They overthrew the old regime through clever use of magic and riverfolk alliances.\"\n\n"
    "He ties off the girth strap and turns to you, wiping his hands on his breeches. \"As for work, we've always need "
    "of help here at Tully's Stables. Mostly tending horses, mucking stalls, that sort of thing. Pays a silver piece "
    "per day plus room and board. What do you say?\"\n\n"
    "You could use this for tying down gear on your saddle. Are you heading out soon?")
MAGIC_NPCS = [{"code": "A", "name": "Ned Tully", "role": "passerby"}, {"code": "C", "name": "Benedict", "role": "stable lad"}]
MAGIC_T8_FILL = {"task": "tending horses, mucking stalls", "title": "Tending Horses, Mucking Stalls",
                 "place": "Tully's Stables", "pay": "a silver piece per day plus room and board", "gold": 0}
MAGIC_T8_CHECK = {"who_does_it": "the player, or Benedict"}

# turn-2c688466-000011-player.json
MAGIC_T10_LINE = ("I climb back down to @C. \"I take the stable job, @C: mucking the stalls for a silver a day. I will "
                  "start on it now,\" I say, and shake his hand on it.")

# turn-2c688466-000006-player.json
MAGIC_T5_LINE = "\"I take the job, @A. I will do it,\" I say, and shake his hand on it."
MAGIC_T5_PROSE = ("“I take the job, Ned Tully. I will do it,” you say. You shake hands with Ned Tully [[A]], sealing the "
                  "deal. \"I appreciate your trust,\" he says.")


# ---------------------------------------------------------------------------
class PraiseIsNoAskForWork(unittest.TestCase):
    """Fault 1 (map T2): work named as what something is asks for nothing, so the address gate holds."""

    def test_the_compliment_is_not_an_ask(self):
        self.assertFalse(qp.player_asks_for_work(MAP_T2_LINE))

    def test_real_asks_still_ask(self):
        for line in (FACTIONS_T5_LINE, "\"Any honest work going?\"", "I ask @Z whether he has any honest work.",
                     "\"Is there any work for me here?\"", "\"All I want is honest work.\"",
                     "\"What I'm after is some work, if you have it.\"", "\"I am looking for honest work, @A.\""):
            self.assertTrue(qp.player_asks_for_work(line), line)

    def test_the_candlemaker_is_not_filed(self):
        ask, _ = _ask_with(MAP_T2_FILL, MAP_T2_CHECK)
        report = qo.run_offer_pass(MAP_T2_PROSE, MAP_T2_LINE, npcs=MAP_T2_NPCS, ask=ask,
                                   asked_for_work=qp.player_asks_for_work(MAP_T2_LINE))
        self.assertEqual(report["new"], [], report)
        self.assertIn("not_put_to_player", _dropped(report))


class TheStatedPayIsTheReward(unittest.TestCase):
    """Fault 2: the pay the giver names is the job's reward; the engine's own sizing only when none is named."""

    def test_an_answer_naming_the_pay_is_a_candidate(self):
        asked = qp.player_asks_for_work(FACTIONS_T5_LINE)
        self.assertTrue(asked)
        candidates, _ = qo.find_offer_candidates(FACTIONS_T5_PROSE, FACTIONS_T5_LINE, npcs=FACTIONS_NPCS,
                                                 asked_for_work=asked)
        self.assertTrue(any("Yarrowcrown" in c["line"] for c in candidates), candidates)

    def test_ten_gold_is_filed_as_ten_gold(self):
        ask, _ = _ask_with(FACTIONS_T5_FILL, {"who_does_it": "the player"})
        report = qo.run_offer_pass(FACTIONS_T5_PROSE, FACTIONS_T5_LINE, npcs=FACTIONS_NPCS, ask=ask,
                                   asked_for_work=qp.player_asks_for_work(FACTIONS_T5_LINE))
        self.assertEqual(len(report["new"]), 1, report)
        self.assertIn("Yarrowcrown", report["new"][0]["title"])
        self.assertEqual(_pay_units(report["new"][0]), 100000)

    def test_her_answer_to_your_words_is_hers(self):
        lines = spoken_lines(FACTIONS_T5_PROSE, FACTIONS_NPCS, FACTIONS_T5_LINE)
        mine = [e for e in lines if "Yarrowcrown" in e["line"]]
        self.assertEqual([e["code"] for e in mine], ["A"], lines)
        # The player's own line, tagged "you ask", is still skipped.
        self.assertFalse(any("honest work" in e["line"] for e in lines), lines)
        # "Your words" with nobody named as who acts is still the player's tag.
        alone = '"I will carry it," your voice rings out over the stalls.'
        self.assertEqual(spoken_lines(alone, FACTIONS_NPCS, ""), [])

    def test_the_t6_accept_takes_the_filed_job(self):
        line = "\"Then it is agreed, @A: I accept the job for that pay,\" I say."
        offers = [{"id": 1, "code": "Q1", "title": "Deliver a package to Yarrowcrown", "status": "offered",
                   "giver": "Tilda", "giver_code": "A", "description": FACTIONS_T5_FILL["task"]}]
        self.assertFalse(qo.accepts_unrecorded_work(line, offers, npcs=FACTIONS_NPCS))
        self.assertEqual([u["quest"] for u in qo.typed_accepts(line, offers, npcs=FACTIONS_NPCS)], ["Q1"])

    def test_a_quote_standing_alone_is_the_same_speaker(self):
        asked = qp.player_asks_for_work(PERSIST_T1_LINE)
        self.assertTrue(asked)
        candidates, _ = qo.find_offer_candidates(PERSIST_T1_PROSE, PERSIST_T1_LINE, npcs=[], asked_for_work=asked)
        offers = [c for c in candidates if "fetch supplies" in c["line"] or "copper piece" in c["line"]]
        self.assertEqual(len(offers), 1, candidates)
        self.assertIn("fetch supplies", offers[0]["line"])
        self.assertIn("a copper piece per trip", offers[0]["line"])

    def test_a_copper_per_trip_is_filed_as_one_copper(self):
        ask, _ = _ask_with(PERSIST_T1_FILL, PERSIST_T1_CHECK)
        report = qo.run_offer_pass(PERSIST_T1_PROSE, PERSIST_T1_LINE, npcs=[], ask=ask,
                                   asked_for_work=qp.player_asks_for_work(PERSIST_T1_LINE))
        self.assertEqual(len(report["new"]), 1, report)
        # The schema holds one sum, no rate: the stated sum per trip is the pay filed.
        self.assertEqual(_pay_units(report["new"][0]), 1)

    def test_two_voices_in_two_paragraphs_stay_apart(self):
        prose = ("The woman raises an eyebrow. \"We've been needing someone to fetch supplies from the market.\"\n\n"
                 "A man by the fire grunts. \"Pay is a copper piece per trip.\"")
        candidates, _ = qo.find_offer_candidates(prose, PERSIST_T1_LINE, npcs=[], asked_for_work=True)
        self.assertFalse(any("fetch supplies" in c["line"] and "copper" in c["line"] for c in candidates), candidates)


class TheAskedAndPricedJobGetsARow(unittest.TestCase):
    """Fault 3 (magic T8-T10): a check that decides nothing does not lose a job asked for and priced."""

    def test_pasted_choices_decide_nothing(self):
        self.assertTrue(qo.parse_check(MAGIC_T8_CHECK).get("undecided"))
        self.assertTrue(qo.parse_check({"who_does_it": False, "why": "x"}).get("undecided"))
        self.assertFalse(qo.parse_check({"who_does_it": "Benedict"}).get("undecided"))

    def test_the_stable_job_is_filed_at_a_silver(self):
        ask, _ = _ask_with(MAGIC_T8_FILL, MAGIC_T8_CHECK)
        with _notes() as ledger:
            report = qo.run_offer_pass(MAGIC_T8_PROSE, MAGIC_T8_LINE, npcs=MAGIC_NPCS, ask=ask,
                                       asked_for_work=qp.player_asks_for_work(MAGIC_T8_LINE))
        self.assertEqual([p["title"] for p in report["new"]], ["Tending Horses, Mucking Stalls"], report)
        self.assertEqual(_pay_units(report["new"][0]), 100)
        self.assertIn("offer_check_undecided_asked_and_paid", [n["decision"] for n in ledger.notes])

    def test_the_accept_takes_the_filed_job(self):
        offers = [{"id": 1, "code": "Q1", "title": "Tending Horses, Mucking Stalls", "status": "offered",
                   "giver": "Benedict", "giver_code": "C", "description": "tending horses, mucking stalls"}]
        self.assertTrue(qp.quest_parse_gate("", MAGIC_T10_LINE, open_offers=offers))
        updates = qo.typed_accepts(MAGIC_T10_LINE, offers, npcs=MAGIC_NPCS)
        self.assertEqual([u.get("action") for u in updates], ["accept"], updates)

    def test_undecided_without_an_ask_or_pay_still_files_nothing(self):
        ask, _ = _ask_with(MAGIC_T8_FILL, MAGIC_T8_CHECK)
        unpaid = MAGIC_T8_PROSE.replace(" Pays a silver piece per day plus room and board.", "")
        report = qo.run_offer_pass(unpaid, MAGIC_T8_LINE, npcs=MAGIC_NPCS, ask=ask, asked_for_work=True)
        self.assertEqual(report["new"], [], report)
        ask, _ = _ask_with(MAGIC_T8_FILL, MAGIC_T8_CHECK)
        report = qo.run_offer_pass(MAGIC_T8_PROSE, "I nod to @C.", npcs=MAGIC_NPCS, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_a_refused_check_is_noted(self):
        ask, _ = _ask_with(MAGIC_T8_FILL, {"who_does_it": "Benedict"})
        with _notes() as ledger:
            report = qo.run_offer_pass(MAGIC_T8_PROSE, MAGIC_T8_LINE, npcs=MAGIC_NPCS, ask=ask, asked_for_work=True)
        self.assertEqual(report["new"], [])
        self.assertIn("offer_check_refused", [n["decision"] for n in ledger.notes])


class AnAcceptWithNoTaskFilesNothing(unittest.TestCase):
    """Fault 4 (magic T5): kept as it was."""

    def test_i_take_the_job_names_no_task(self):
        self.assertTrue(qo.task_not_named({"task": "the job", "title": "the job"}))
        fill = {"task": "the job", "title": "the job", "place": "", "pay": "", "gold": 0}
        ask, calls = _ask_with(fill, {"who_does_it": "the player"})
        report = qo.run_offer_pass(MAGIC_T5_PROSE, MAGIC_T5_LINE, npcs=MAGIC_NPCS, ask=ask, took_on_work=True)
        self.assertEqual(report["new"], [], report)


if __name__ == "__main__":
    unittest.main()
