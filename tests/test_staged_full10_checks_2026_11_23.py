"""Fights and checks, from the tenth full staged 8B run (2026-11-23, build 8ef2339).

Evidence: playtest-runs/2026-11-23-full10/stage_<name>/run1/data*/model_traces (trace file number = turn + 1).

fighting T48 (FAIL): "I turn and run from Master 1 @E to the far side of the market, away from the fight." rolled
                     check:melee (trigger table: the noun "fight"), aimed it at Master 1 (attack_found, source
                     'trigger'), and the keyword fight block resolved a blow on him with the encounter on.
fighting T47:        a health loss stood on "Elric [[F]] lunges to stab you again": a blow aimed, not landed.
persist T3, T4:      "I pay @B $150 for a coil of mooring rope" rolled craft for "mooring" (act family secure).
relationships T5:    a polite question to Godfrey (not yet filed) rolled persuasion against Avice, the last talk
                     partner, whom the quoted words name only as a topic.
settings setup 2, people T5: dice rows kept for an xp amount and an item count the engine then dropped.
relationships T1, T7, T9: TypeError in player_resources._float / quest_parser._int on None, ValueError in
                     turn_dsl._amount on band words; swallowed every turn.
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged10-checks-")))

from app import attack_intent, player_resources, quest_parser, turn_dsl, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.skill_checks import infer_check_from_action  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


class Notes:
    def __init__(self):
        self.calls: list[tuple] = []

    def __call__(self, area, decision, **detail):
        self.calls.append((area, decision, detail))

    def decisions(self):
        return [c[1] for c in self.calls]


def _row(code, name, role, attitude="neutral"):
    return {"id": ord(code[0]), "code": code, "name": name, "role": role, "location_id": 1, "attitude": attitude,
            "health": 21, "max_health": 21, "attack_min": 2, "attack_max": 6, "defense": 3, "dodge": 3,
            "died_turn": 0}


TILDA = _row("A", "Tilda Whitlock", "wet nurse")
MASTER = _row("E", "Master 1", "master", "angry")
ELRIC = _row("F", "Elric", "tanner")


def _fight_context():
    rows = [TILDA, MASTER, ELRIC]
    return {
        "current_location": {"id": 1, "code": "L1", "name": "Cinderford Market", "npcs": []},
        "locations": [{"id": 1, "code": "L1", "name": "Cinderford Market", "npcs": [copy.deepcopy(r) for r in rows]}],
        "conversation_turn": {"addressed": ["E"], "present": ["A", "F", "E"], "listening": ["A", "F"],
                              "names": {r["code"]: r["name"] for r in rows}},
        "active_encounter": {"active": True, "foes": [{"code": "E", "name": "Master 1"}]},
        "last_narration": "Master 1 [[E]] squares up to you, fists raised.",
        "party": [],
    }


# --------------------------------------------------------------- 1. running from a foe is no blow

FIGHT_T48 = "I turn and run from Master 1 @E to the far side of the market, away from the fight."


def _no_ask(*_args, **_kw):
    raise AssertionError("a withdrawal asks no one whether they are attacked")


class RunningFromAFoeIsNoBlow(unittest.TestCase):
    """fighting T48: the verb moves the player away from the coded person, so no one is struck."""

    def test_the_fight_left_rolls_no_melee(self):
        check = infer_check_from_action(FIGHT_T48, _fight_context())
        self.assertFalse(check and check.get("skill_code") in {"melee", "ranged"}, check)

    def test_no_one_is_asked_about_and_no_target_is_found(self):
        check, report = attack_intent.decide(FIGHT_T48, _fight_context(), None, _no_ask)
        self.assertIsNone(check)
        self.assertIsNone(report.get("target"))
        self.assertEqual(report.get("origin_only"), ["E"])

    def test_a_trigger_roll_is_not_aimed_at_the_one_run_from(self):
        # The live turn's inferred melee on E (source 'trigger'): the person run from is not its target.
        inferred = {"skill_code": "melee", "social": False, "opposition": {"name": "Master 1"},
                    "npc_ref": {"code": "E", "name": "Master 1"}}
        check, report = attack_intent.decide(FIGHT_T48, _fight_context(), inferred, _no_ask)
        self.assertIsNone(check)
        self.assertIsNone(report.get("target"))
        self.assertEqual(inferred.get("not_at"), ["E"])

    def test_the_keyword_fight_block_on_them_is_taken_off_with_the_fight_on(self):
        mech = {"combat": {"status": "resolved_player_attack", "target": {"code": "E", "name": "Master 1"},
                           "resolution": {"outcome": "glancing_hit", "damage": 1}}}
        report = {"attack_roll": False, "target": None, "origin_only": ["E"]}
        notes = Notes()
        with mock.patch.object(world, "_encounter_active", lambda: True), mock.patch("app.turn_ledger.note", notes):
            out = world._combat_off_unmade_blow(mech, report, False)
        self.assertEqual(out["combat"]["status"], "not_combat")
        self.assertIn(("check", "combat_off_unmade_blow", {"why": "withdrawal", "code": "E",
                                                          "was": "resolved_player_attack"}), notes.calls)

    def test_a_blow_still_lands_where_the_line_strikes(self):
        ctx = _fight_context()
        for line in ("I wrench the knife from Master 1 @E and stab him.", "I punch Master 1 @E in the jaw.",
                     "I leap from the cart and strike Master 1 @E."):
            inferred = infer_check_from_action(line, ctx)
            _check, report = attack_intent.decide(line, ctx, inferred, _no_ask)
            self.assertEqual((report.get("target") or {}).get("code"), "E", line)
            self.assertFalse(report.get("origin_only"), line)

    def test_a_from_phrase_only_hides_its_own_words(self):
        self.assertEqual(infer_check_from_action("I attack the guard from the shadows.", {})["skill_code"], "melee")


# --------------------------------------------------------------- 2. a blow aimed at the player is no harm yet

FIGHT_T47_PROSE = (
    "It's 17:23 at the Cinderford Market [[L1]]. You're in the middle of a conversation with Elric [[F]], who works "
    "at Velvet Stag Tannery. The market is winding down for the night. A light fog rolls through.\n\n"
    "You punch him in the face.\n\n"
    "Elric [[F]] staggers back, stunned and angry. \"What's this, you insolent wretch?\" he spits out. \"I'll teach "
    "you manners!\" He draws his knife.\n\n"
    "Your punch goes wide as he swings at you with a vicious overhead arc. You barely dodge aside, but the blade "
    "clips your shoulder. It burns and throbs.\n\n"
    "Elric [[F]] lunges to stab you again, foaming at the mouth in rage. This is going poorly..."
)


class ABlowAimedIsNoHarm(unittest.TestCase):
    """fighting T47: the clause the reader took was "lunges to stab you again", an aim, not a landed blow."""

    def setUp(self):
        _start()

    def test_the_recorded_prose_shows_no_landed_blow(self):
        self.assertEqual(world._harm_to_player_in_prose(FIGHT_T47_PROSE), "")

    def test_the_band_loss_is_dropped(self):
        result = {"player": {"health_band": "-trivial"}, "narration": FIGHT_T47_PROSE}
        notes = Notes()
        with connect().closing() as conn, mock.patch("app.turn_ledger.note", notes):
            world.resolve_turn_bands(conn, result, turn=48, options={}, player_input="I punch Master 1 @E in the face.")
            row = conn.execute("SELECT 1 FROM dice_rolls WHERE turn = 48 AND tag = 'player.health_delta'").fetchone()
        self.assertNotIn("health_delta", result["player"])
        self.assertIn("health_loss_dropped_no_cause", notes.decisions())
        self.assertIsNone(row)

    def test_landed_blows_on_the_player_still_count(self):
        for prose in ("Osric's fist slams into your jaw.", "He punches you in the gut.", "The wolf bites your leg.",
                      "He lunges and stabs you in the side."):
            self.assertTrue(world._harm_to_player_in_prose(prose), prose)


# --------------------------------------------------------------- 3. what a line rolls, and against whom

PERSIST_T3 = ('I turn to @B. "Master Tully, I need a coil of mooring rope for the day\'s errands. I will buy one from '
              'you." I pay @B $150 for a coil of mooring rope and take it.')
PERSIST_T4 = '"Your price then, Master Tully," I say. I pay @B $15000 for the coil of mooring rope and take it.'
RELATIONSHIPS_T5 = ('I walk over to Godfrey Bexley the cooper and say, "Good day to you, Godfrey. Avice Upcott speaks '
                    'well of you. Those barrels are tightly made. How did you come to the trade?"')


class WhatTheLineRollsAndAgainstWhom(unittest.TestCase):

    def test_a_purchase_rolls_no_craft(self):
        for line in (PERSIST_T3, PERSIST_T4):
            check = infer_check_from_action(line, {})
            self.assertFalse(check and check.get("skill_code") == "craft", (line, check))

    def test_mooring_a_boat_is_still_work(self):
        self.assertEqual(infer_check_from_action("I moor the boat to the post.", {})["skill_code"], "craft")

    def test_a_partner_named_as_a_topic_is_not_the_other_side(self):
        avice = {"code": "A", "name": "Avice Upcott", "role": "passerby", "attitude": "neutral", "location_id": 1,
                 "died_turn": 0}
        ctx = {
            "current_location": {"id": 1, "code": "L1", "name": "Cinderford Market", "npcs": []},
            "locations": [{"id": 1, "code": "L1", "name": "Cinderford Market", "npcs": [avice]}],
            # The recorded scene record: the partner rule kept Avice as the one addressed.
            "conversation_turn": {"addressed": ["A"], "rule": "partner", "group": False, "present": ["A"],
                                  "listening": [], "speech": True, "second_person": True,
                                  "names": {"A": "Avice Upcott"}},
        }
        check = infer_check_from_action(RELATIONSHIPS_T5, ctx)
        self.assertEqual(check["skill_code"], "persuasion")
        self.assertIsNone(check.get("npc_ref"))
        self.assertIsNone(check.get("opposition"))


# --------------------------------------------------------------- 4. dropped amounts leave no dice row

class DroppedAmountsLeaveNoRoll(unittest.TestCase):

    def setUp(self):
        _start()

    def test_xp_dropped_in_an_opening_takes_its_roll_back(self):
        result = {"player": {"xp_band": "trivial"}, "narration": "Morning fog lies over the market."}
        with connect().closing() as conn:
            report = world.resolve_turn_bands(conn, result, turn=1, options={}, player_input="")
            self.assertTrue(conn.execute("SELECT 1 FROM dice_rolls WHERE turn = 1 AND tag = 'player.xp_delta'").fetchone())
            gate = world._gate_model_rewards(conn, result, player_input="", narration=result["narration"], outcomes=[])
            dropped = gate.pop("_dropped_roll_indexes", None)
            self.assertTrue(dropped)
            world._withdraw_band_rolls(conn, report, [{"_roll_index": i} for i in dropped], 1)
            left = conn.execute("SELECT 1 FROM dice_rolls WHERE turn = 1 AND tag = 'player.xp_delta'").fetchone()
        self.assertIsNone(left)
        self.assertNotIn("xp_delta", result["player"])

    def test_karma_dropped_takes_its_roll_back(self):
        result = {"player": {"karma_band": "small"}, "narration": "You look at the barrels."}
        with connect().closing() as conn:
            world.resolve_turn_bands(conn, result, turn=9, options={}, player_input="I look at the barrels.")
            gate = world._gate_model_rewards(conn, result, player_input="I look at the barrels.",
                                             narration=result["narration"], outcomes=[])
        self.assertTrue(gate.get("_dropped_roll_indexes"))

    def test_the_apply_path_withdraws_both(self):
        # The whole turn: items off, an item count and an xp amount the engine drops; neither roll stays.
        with connect().closing() as conn:
            opts = world._settings(conn).get("playthrough_options") or {}
        if isinstance(opts, str):
            import json

            opts = json.loads(opts or "{}")
        opts = {**(opts or {}), "items_enabled": False}
        with connect().closing() as conn:
            world._set_setting(conn, "playthrough_options", opts)
            conn.commit()
        result = {
            "narration": "The herbalist shows you a basket of rare mushrooms from the woods.",
            "player": {"xp_band": "small"},
            "inventory_changes": [{"name": "mushrooms", "quantity_band": "small"}],
        }
        world.apply_turn(result, player_input="I ask the herbalist what the mushrooms are for.", input_kind="player")
        with connect().closing() as conn:
            turn = int(conn.execute("SELECT value FROM pacing WHERE key = 'turn'").fetchone()[0])
            tags = [r[0] for r in conn.execute("SELECT tag FROM dice_rolls WHERE turn = ? AND source = 'turn_bands'",
                                               (turn,)).fetchall()]
        self.assertFalse([t for t in tags if t.startswith("item:")], tags)
        with connect().closing() as conn:
            xp = int(conn.execute("SELECT xp FROM player WHERE id = 1").fetchone()[0] or 0)
        # The xp roll stays only when the xp stood.
        self.assertEqual("player.xp_delta" in tags, xp > 0, (tags, xp))


# --------------------------------------------------------------- 5. converters raise nothing

class ConvertersRaiseNothing(unittest.TestCase):

    def test_none_is_the_default(self):
        self.assertEqual(player_resources._float(None, 2.5), 2.5)
        self.assertEqual(quest_parser._int(None, 7), 7)

    def test_band_words_are_bands_and_junk_is_dropped_with_a_note(self):
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            self.assertEqual(turn_dsl._amount("moderate"), ("moderate", None))
            self.assertEqual(turn_dsl._amount("-small"), ("-small", None))
            self.assertEqual(turn_dsl._amount("trivial"), ("trivial", None))
            self.assertEqual(turn_dsl._amount("12"), (None, 12))
            self.assertEqual(turn_dsl._amount("-3"), (None, -3))
            self.assertEqual(turn_dsl._amount("20/20 (fine)"), (None, None))
            self.assertEqual(turn_dsl._amount("loss"), (None, None))
        self.assertEqual(notes.decisions().count("amount_not_a_band_or_number"), 2)

    def test_no_exception_is_raised_inside(self):
        raised: list[str] = []

        def tracer(frame, event, arg):
            if event == "exception":
                raised.append(f"{frame.f_code.co_name}: {arg[0].__name__}")
            return tracer

        sys.settrace(tracer)
        try:
            player_resources._float(None)
            quest_parser._int(None)
            turn_dsl._amount("moderate")
            turn_dsl._amount("fine")
        finally:
            sys.settrace(None)
        self.assertEqual([r for r in raised if r.startswith(("_float", "_int", "_amount"))], [])


if __name__ == "__main__":
    unittest.main()
