"""Jobs and the journal, from the fifth full staged 8B run (build 061aade, 2026-11-23).

Evidence: playtest-runs/2026-11-23-full5/stage_<name>/run1/data/model_traces (trace file = turn + 1).

items T9:    Yolande's "In need of some work done on your gear?" (a smith's sales pitch) filed Q1 "Repair gear".
factions T6: the innkeeper's welcome after a thank-you handshake filed Q2 "Welcomes Guest".
map T16:     Eda's thanks for a gift filed a job "Hospitality".
             The check's "does the giver offer or assign this task" said yes to all three.
items T13:   Q1 completed and paid 29,900 off "It will come in handy for the repairs ahead." ("repairs" a noun).
factions T5: coin counted into the player's palm for @Q1, reported done, refused as evidence_not_about_this_job;
             the Clerk read "take my pay" as a take of an item "pay" and inserted "There is no pay here to take."
factions T8: a belt knife's "I'm asking 8 gold pieces for it" was written onto Q2 as agreed terms.
magic T12/T13/T15: model journal notes against the save: a blow "knocking him into a well" on a miss, "Drowned toll
             warden" while he stood at 18/21, "You are now at 15/20 mana".
magic T5:    a job step's place filed as a location "These Marshes".

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full5_jobs_2026_11_23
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged5-jobs-")))

from app import quest_offers as qo, quest_parser as qp, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _person(conn, name: str, role: str) -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role)
    conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _job(conn, title: str, giver: dict, **kw) -> dict:
    from app import quests

    qid = quests.create_quest(conn, title=title, steps=[{"title": title, "description": title}],
                              giver_npc_id=int(giver["id"]), **kw)
    return dict(conn.execute("SELECT * FROM quests WHERE id = ?", (qid,)).fetchone())


# ---------------------------------------------------------------------------
# Recorded lines
# ---------------------------------------------------------------------------
ITEMS_T9_LINE = "I pick the small leather pouch back up from the ground and put it in my pack."
ITEMS_T9_PROSE = (
    "You bend and pick up a tiny brass tag from the ground. It looks like it fell off something - perhaps a horse's "
    "tack or harness. After a moment's consideration, you slip it into your pouch. With nothing more to see, you head "
    "deeper into the market.\n\nThe sun is rising higher now. A few stalls have opened and merchants are setting up "
    "their goods. You pass a baker whose bread smells amazing, and a blacksmith with barrels of horseshoes and iron "
    "nails.\n\nYolande [[A]] catches sight of you as you pass her smithy. \"Good morrow, traveler,\" she calls out "
    "with a nod and a smile. \"In need of some work done on your gear?\"\n\nYou continue on past the bustling stalls "
    "and shops, taking in the sights and smells of the early morning market."
)
YOLANDE = [{"code": "A", "name": "Yolande", "role": "striker at her smithy [[L1]]"}]
# The recorded fill (trace 000010, model_trace 21).
ITEMS_T9_FILL = {"task": "In need of some work done on your gear?", "title": "Repair gear",
                 "place": "Yolande's smithy [[L1]]",
                 "pay": "I'll have your gear looking shiny and new for a fair price.", "gold": "0"}

FACTIONS_T6_LINE = ("\"Thank you, @A. You've been kind to a stranger, and I'd be glad to call you a friend,\" I say, "
                    "and offer him my hand.")
FACTIONS_T6_PROSE = (
    "You thank the innkeeper for his kindness, and offer him your hand. You say warmly, \"Thank you, Man 1. You've "
    "been kind to a stranger, and I'd be glad to call you a friend,\"\n\nThe innkeeper smiles and clasps your hand "
    "firmly. \"Why, that's mighty nice of you,\" he says with a chuckle. \"I'm always happy to welcome good folk like "
    "yourself into my home. You're a friendly sort - it's no wonder folks take to you so well.\"\n\nYou chat amicably "
    "for a bit longer before heading over to help with the meal prep, eager to repay Giles' hospitality in kind."
)
INNKEEPER = [{"code": "A", "name": "Man 1", "role": "innkeeper"}]
FACTIONS_T6_FILL = {"task": "clasp hand and welcome guest", "title": "Welcomes Guest", "place": "Gilchrist's Lodge",
                    "pay": "always happy", "gold": "0"}

MAP_T16_LINE = ("I turn to @A and say, \"It's me again, Eda. The east road was rough, a bandit tried to rob me. Thank "
                "you for your directions this morning. Here, a gift for your kindness.\" I give @A the waterskin.")
MAP_T16_PROSE = (
    "She wipes the dirt from her fingers on her apron. \"But I'm glad you made it home safe. And this is a fine gift!\" "
    "She takes the waterskin you offer, examining it closely. \"You must have collected quite a bounty. Mayhaps "
    "there's still treasure to be found for those who look.\"\n\nEda hands the waterskin over, her smile warm. \"I "
    "hope you'll stop by again if you pass this way. Stookworth can be a harsh mistress, but we all need friends in "
    "our pockets.\" She tilts her head, studying you. \"You're welcome here any time.\""
)
EDA = [{"code": "A", "name": "Eda Rooke", "role": "hedge witch"}]
MAP_T16_FILL = {"task": "Eda hands the waterskin over, her smile warm. \"I hope you'll stop by again if you pass this "
                        "way.\"", "title": "Hospitality", "place": "Outside Stookworth", "pay": "empty", "gold": "0"}

ITEMS_T13_LINE = "I take the apple Margery Heddle @G hands me and put it in my pack."
ITEMS_T13_PROSE = (
    "You enter Cinderford Market [[L1]], a bustling hub of activity. Stalls line the cobblestone streets, overflowing "
    "with fresh produce and goods from surrounding farms and villages. The early morning sun casts long shadows as the "
    "day gets underway.\n\nMargery Heddle [[G]], a merchant with graying hair, stands behind a table laden with red "
    "apples. She greets you warmly as you approach.\n\nYou take the apple she hands you and tuck it into your leather "
    "pouch. It will come in handy for the repairs ahead."
)

FACTIONS_T5_LINE = ("\"Whatever you promised for @Q1 is fair, @A. The work is finished; I'll take my pay for the "
                    "morning now,\" I say, and hold out my hand for the coin.")
FACTIONS_T5_PROSE = (
    "You step up to the innkeeper, an amiable looking middle-aged man with graying hair.\n\nThe man nods and smiles as "
    "he counts out a small pile of coins from his till. \"Right then, here you go.\" He places the money in your palm."
)

FACTIONS_T8_LINE = "\"I need a belt knife, @A. Show me one and name your price for it,\" I say."
FACTIONS_T8_PROSE = (
    "The scent of bacon and fresh bread wafts through the air. At the bar, Arnulf Gilchrist [[A]] greets you with a "
    "warm, kind expression. \"May I help you?\" he asks.\n\n\"I need a belt knife, Arnulf Gilchrist. Show me one and "
    "name your price for it,\" you say.\n\nThe innkeeper nods, reaching beneath the bar to produce a worn leather "
    "sheath containing an ornate hunting knife. \"This blade has seen many hunts,\" Arnulf says. \"It'll serve you "
    "well on yours. I'm asking 8 gold pieces for it.\""
)


def _ask(fill: dict, check: dict):
    calls: list[dict] = []

    def ask(system, user, *, max_tokens, phase):
        calls.append({"phase": phase, "user": json.loads(user)})
        if phase == qo.FILL_PHASE:
            return dict(fill)
        if phase == qo.CHECK_PHASE:
            return dict(check)
        return {"finished": "no", "why": ""}

    return ask, calls


class ACourtesyOrAPitchIsNoJob(unittest.TestCase):
    """items T9, factions T6, map T16: the check asks who is to do the work; the giver doing it is no job."""

    def test_the_check_asks_who_does_it(self):
        ask, calls = _ask(ITEMS_T9_FILL, {"who_does_it": "Yolande", "in_text": "yes", "why": "she offers repairs"})
        # Unasked, her pitch is not put to the player and never reaches the check (staged full8); asked for work,
        # the check is what decides, and it asks who does it.
        report = qo.run_offer_pass(ITEMS_T9_PROSE, ITEMS_T9_LINE, npcs=YOLANDE, ask=ask)
        self.assertEqual(report["new"], [])
        self.assertNotIn(qo.CHECK_PHASE, [c["phase"] for c in calls])
        qo.run_offer_pass(ITEMS_T9_PROSE, ITEMS_T9_LINE, npcs=YOLANDE, ask=ask, asked_for_work=True)
        check = next(c for c in calls if c["phase"] == qo.CHECK_PHASE)
        self.assertIn("who_does_it", check["user"]["questions"])
        self.assertNotIn("offered", check["user"]["questions"])
        self.assertIn("the player", check["user"]["questions"]["who_does_it"])

    def test_sales_pitch_is_not_filed(self):
        ask, _ = _ask(ITEMS_T9_FILL, {"who_does_it": "Yolande", "in_text": "yes", "why": "she would repair it"})
        report = qo.run_offer_pass(ITEMS_T9_PROSE, ITEMS_T9_LINE, npcs=YOLANDE, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_welcome_is_not_filed(self):
        ask, _ = _ask(FACTIONS_T6_FILL, {"who_does_it": "Man 1", "in_text": "yes", "why": "he welcomes the guest"})
        report = qo.run_offer_pass(FACTIONS_T6_PROSE, FACTIONS_T6_LINE, npcs=INNKEEPER, asked_for_work=True, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_thanks_for_a_gift_is_not_filed(self):
        ask, _ = _ask(MAP_T16_FILL, {"who_does_it": "Eda Rooke", "in_text": "yes", "why": "Eda hands it over"})
        report = qo.run_offer_pass(MAP_T16_PROSE, MAP_T16_LINE, npcs=EDA, ask=ask)
        self.assertEqual(report["new"], [], report)

    def test_work_the_player_is_to_do_is_still_filed(self):
        prose = ("Rafe [[B]] points at the stacks by the water. \"There's a job for you: load the Hesperian's crates "
                 "before the tide. Thirty gold when it's done.\"")
        fill = {"task": "load the Hesperian's crates before the tide", "title": "Load the Hesperian's crates",
                "place": "", "pay": "Thirty gold when it's done", "gold": "30"}
        ask, _ = _ask(fill, {"who_does_it": "the player", "in_text": "yes", "why": "Rafe asks the player"})
        report = qo.run_offer_pass(prose, "I ask @B for work.", npcs=[{"code": "B", "name": "Rafe", "role": "foreman"}],
                                   asked_for_work=True, ask=ask)
        self.assertEqual([p["title"] for p in report["new"]], ["Load the Hesperian's crates"], report)

    def test_the_question_pasted_back_decides_nothing(self):
        self.assertFalse(qo.player_does_it("the player, or Yolande"))
        self.assertTrue(qo.player_does_it("The player"))
        self.assertTrue(qo.player_does_it("both, together"))
        self.assertFalse(qo.player_does_it("Yolande"))
        self.assertFalse(qo.parse_check({"who_does_it": "Man 1", "in_text": "yes"})["ok"])
        self.assertTrue(qo.parse_check({"who_does_it": "the player", "in_text": "yes"})["ok"])


class ANounIsNoDeed(unittest.TestCase):
    """items T13: "It will come in handy for the repairs ahead" finished and paid "Repair gear"."""

    def test_done_word_as_a_noun_shows_no_result(self):
        self.assertFalse(qp._shows_result("It will come in handy for the repairs ahead."))
        self.assertTrue(qp._shows_result("You repair the strap and hand the gear back."))
        self.assertTrue(qp._shows_result("The delivery is complete."))

    def test_no_progress_candidate(self):
        active = [{"code": "Q1", "title": "Repair gear", "status": "active",
                   "current_objective": "In need of some work done on your gear?"}]
        self.assertEqual(qo.find_progress_candidates(ITEMS_T13_PROSE, ITEMS_T13_LINE, active=active), [])

    def test_done_check_refuses_the_sentence(self):
        quest = {"title": "Repair gear", "current_step_text": "In need of some work done on your gear?"}
        self.assertTrue(qp.done_check("It will come in handy for the repairs ahead.", quest))


class PayForTheJobReportedDone(unittest.TestCase):
    """factions T5: coin counted into the palm for @Q1, reported done, was refused as not about this job."""

    def test_hand_in_is_bound_and_completes_and_pays(self):
        _start()
        with connect().closing() as conn:
            man = _person(conn, "Man 1", "innkeeper")
            job = _job(conn, "Morning Helper", man, reward_units=300)
            before = int(conn.execute("SELECT purse_units FROM player WHERE id = 1").fetchone()[0])
            active = [{"code": str(job["code"]), "title": "Morning Helper", "status": "active",
                       "current_objective": "Morning Helper"}]
            report = qo.run_progress_pass(FACTIONS_T5_PROSE, FACTIONS_T5_LINE, active=active,
                                          ask=lambda *a, **k: (_ for _ in ()).throw(AssertionError("no ask")))
            self.assertEqual([u["action"] for u in report["updates"]], ["complete"], report)
            self.assertEqual(report["updates"][0].get("_bound"), "hand_in")
            qp.apply_quest_changes(conn, {"updates": report["updates"]}, narration=FACTIONS_T5_PROSE,
                                   player_input=FACTIONS_T5_LINE, turn=6)
            status = conn.execute("SELECT status FROM quests WHERE id = ?", (job["id"],)).fetchone()[0]
            after = int(conn.execute("SELECT purse_units FROM player WHERE id = 1").fetchone()[0])
        self.assertEqual(status, "completed")
        self.assertEqual(after - before, 300)

    def test_an_unbound_sentence_still_needs_the_job(self):
        quest = {"title": "Morning Helper", "current_step_text": "Morning Helper"}
        self.assertEqual(qp.done_check("The man nods and smiles as he counts out a small pile of coins.", quest),
                         ["evidence_not_about_this_job"])

    def test_my_pay_is_no_item_to_take(self):
        from app import clerk_read, currency

        found = clerk_read.candidates(FACTIONS_T5_LINE, inventory_rows=[], people_here=INNKEEPER,
                                      cset=currency.current_set())
        self.assertFalse(any((c.get("item") or {}).get("name") == "pay" for c in found), found)


class AGoodsPriceIsNoJobPay(unittest.TestCase):
    """factions T8: "I'm asking 8 gold pieces for it" for a belt knife became Q2's agreed terms."""

    def test_asking_price_is_not_giver_terms(self):
        self.assertEqual(qp.agreed_job_units(FACTIONS_T8_PROSE, FACTIONS_T8_LINE), (None, ""))

    def test_pay_offered_for_work_still_reads(self):
        prose = "Arnulf wipes the bar. \"Help in the kitchen till noon and I'll pay you three gold for it.\""
        units, how = qp.agreed_job_units(prose, "\"What does the kitchen work pay, @A?\"")
        self.assertEqual(how, "giver_terms")
        self.assertGreater(units or 0, 0)

    def test_the_job_keeps_its_pay(self):
        _start()
        with connect().closing() as conn:
            arnulf = _person(conn, "Arnulf Gilchrist", "innkeeper")
            job = _job(conn, "Welcomes Guest", arnulf, reward_units=76800, status="offered")
            changed = qp.settle_agreed_price(conn, narration=FACTIONS_T8_PROSE, player_input=FACTIONS_T8_LINE, turn=9)
            units = conn.execute("SELECT reward_units FROM quests WHERE id = ?", (job["id"],)).fetchone()[0]
        self.assertIsNone(changed)
        self.assertEqual(units, 76800)


class JournalNotesHoldToTheSave(unittest.TestCase):
    """magic T12, T13, T15: notes that state an engine number, an unrecorded death or a blow on a miss."""

    def setUp(self):
        _start()
        with connect().closing() as conn:
            warden = _person(conn, "Stunned", "toll warden")
            conn.execute("UPDATE npcs SET health = 18, max_health = 21 WHERE id = ?", (warden["id"],))
            conn.commit()
        self.code = warden["code"]

    def _against(self, content: str, result: dict | None = None) -> str:
        with connect().closing() as conn:
            return world._note_against_save(conn, content, result or {})

    def _miss(self) -> dict:
        return {"_deterministic_combat": {"status": "resolved_player_attack", "target": {"code": self.code},
                                          "resolution": {"outcome": "miss", "damage": 0}}}

    def test_pool_number_dropped(self):
        self.assertEqual(self._against("You are now at 15/20 mana."), "engine_number")

    def test_unrecorded_death_dropped(self):
        self.assertEqual(self._against("Drowned toll warden during escape attempt"), "death_not_recorded")

    def test_blow_on_a_miss_dropped(self):
        self.assertEqual(self._against("You attacked toll warden Stunned, knocking him into a well by the side of the "
                                       "road.", self._miss()), "blow_on_a_miss")

    def test_ordinary_notes_kept(self):
        self.assertEqual(self._against("The well keeper may have information on safe routes through the swamp."), "")
        self.assertEqual(self._against("The scars from your injuries will remain though they fade over time."), "")
        # On a hit the same note is the engine's own outcome told again.
        hit = {"_deterministic_combat": {"status": "resolved_player_attack", "target": {"code": self.code},
                                         "resolution": {"outcome": "hit", "damage": 3}}}
        self.assertEqual(self._against("You attacked toll warden Stunned, knocking him back.", hit), "")
        # The name holds a blow word; a miss note that says it missed is kept.
        self.assertEqual(self._against("You swung at Stunned and missed.", self._miss()), "")

    def test_a_recorded_death_is_kept(self):
        with connect().closing() as conn:
            conn.execute("UPDATE npcs SET dead = 1, died_turn = 13 WHERE code = ?", (self.code,))
            conn.commit()
        self.assertEqual(self._against("Drowned toll warden during escape attempt"), "")


class ADemonstrativeIsNoPlace(unittest.TestCase):
    """magic T5: "through these marshes" filed a location "These Marshes" for a job step."""

    def test_pointer_is_not_a_place_name(self):
        self.assertFalse(world.is_plausible_place_name("These Marshes"))
        self.assertFalse(world.is_plausible_place_name("this town"))
        self.assertTrue(world.is_plausible_place_name("The Marshlands"))

    def test_step_place_not_filed(self):
        _start()
        with connect().closing() as conn:
            before = int(conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0])
            item = {"title": "Navigate Hidden Marsh Paths",
                    "steps": [{"title": "navigate the hidden paths through these marshes",
                               "location_name": "these marshes", "location_code": ""}]}
            qp._file_step_places(conn, item)
            after = int(conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0])
        self.assertEqual(after, before)
        self.assertEqual(item["steps"][0]["location_code"], "")


if __name__ == "__main__":
    unittest.main()
