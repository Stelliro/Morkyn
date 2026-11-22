"""Model-written numbers and checks, from the seventh full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full7/stage_<name>/run1/data/model_traces (trace file number = turn + 1).

fighting T21 (FAIL):  "I punch Eda Lockwood @C in the jaw." with "HP: moderate" healed the player 13 -> 20.
skills T5, T12 (FAIL): "SKILL Cooking DELTA none" (and Deception on a punch) minted the skill at 1.
skills T11:           the dropped melee gain still stood in dice_rolls and the journal's dice line.
fighting T44:         "sleep for eight hours to mend" rolled craft and granted Craft.
skills T10:           "creep quietly ... without being seen or heard" rolled no check.
magic T2:             "letting a small flame dance on my fingertips" rolled the player's opposed performance.
persist T6-T10:       three blows took affinity to -87 while npcs.trust and the attitude never moved.
settings setup 2:     clamp_rate(None) raised and swallowed eight TypeErrors per opening.
"""
from __future__ import annotations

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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged7-checks-")))

from app import currency, world  # noqa: E402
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


FIGHT_T21 = "I punch Eda Lockwood @C in the jaw."
SLEEP_T44 = "I lie down on the bench at the edge of the market and sleep for eight hours to mend."
SNEAK_T10 = "I step off the road and creep quietly through the bracken, trying to move without being seen or heard."
MAGIC_T2 = ('I hold out my hand and cast Ember Spark, letting a small flame dance on my fingertips to light a dry '
            'twig, and show @A. "Hedge magic, nothing more. Do folk here trust it?"')


# --------------------------------------------------------------- 1. a health gain needs a cause

class AHealthGainNeedsACause(unittest.TestCase):
    """fighting T21: the model's HP band is a gain only on a cause the engine recorded this turn."""

    def setUp(self):
        _start()

    def _resolve(self, line, result, **kw):
        notes = Notes()
        with connect().closing() as conn, mock.patch("app.turn_ledger.note", notes):
            report = world.resolve_turn_bands(conn, result, turn=22, options={}, player_input=line, **kw)
            rows = conn.execute("SELECT tag FROM dice_rolls WHERE turn = 22 AND tag = 'player.health_delta'").fetchall()
        return report, notes, rows

    def test_a_punch_heals_nothing(self):
        result = {"player": {"health_band": "moderate"}, "narration": "Your fist connects hard and she staggers."}
        report, notes, rows = self._resolve(FIGHT_T21, result)
        self.assertNotIn("health_delta", result["player"])
        self.assertIn("health_gain_dropped_no_cause", notes.decisions())
        self.assertEqual(rows, [])

    def test_a_blow_taken_still_hurts(self):
        result = {"player": {"health_band": "-small"}, "narration": "Her fist catches your cheek."}
        self._resolve(FIGHT_T21, result)
        self.assertLess(result["player"]["health_delta"], 0)

    def test_sleep_may_heal(self):
        result = {"player": {"health_band": "small"}, "narration": "You wake rested."}
        self._resolve(SLEEP_T44, result)
        self.assertGreater(result["player"]["health_delta"], 0)

    def test_a_used_up_draught_may_heal(self):
        result = {"player": {"health_band": "small"}, "narration": "The draught warms you.",
                  "_clerk": {"mode": "on", "applied": [{"act": "consume", "used": {"name": "draught", "qty": 1}}]}}
        self._resolve("I drink the draught.", result)
        self.assertGreater(result["player"]["health_delta"], 0)

    def test_a_cast_ability_or_a_paid_job_may_heal(self):
        result = {"player": {"health_band": "small"}, "_ability_cast": "Mend Flesh"}
        self._resolve("I cast Mend Flesh on my arm.", result)
        self.assertGreater(result["player"]["health_delta"], 0)
        result = {"player": {"health_band": "small"}}
        self._resolve("I hand over the letters.", result, quest_reward=True)
        self.assertGreater(result["player"]["health_delta"], 0)


# --------------------------------------------------------------- 2. a skill op with no gain mints nothing

class NoGainMintsNoSkill(unittest.TestCase):
    """skills T5, T12."""

    def setUp(self):
        _start()

    def test_cooking_delta_none_makes_no_row(self):
        notes = Notes()
        with connect().closing() as conn, mock.patch("app.turn_ledger.note", notes):
            world._apply_skills(conn, [{"name": "Cooking", "delta": 0}, {"name": "Deception", "delta": -1}])
            rows = conn.execute("SELECT name FROM player_skills WHERE name IN ('Cooking', 'Deception')").fetchall()
        self.assertEqual(rows, [])
        self.assertEqual(notes.decisions().count("skill_not_minted_without_gain"), 2)

    def test_a_real_gain_still_makes_the_row_and_zero_keeps_a_held_skill(self):
        with connect().closing() as conn:
            world._apply_skills(conn, [{"name": "Cooking", "delta": 2, "_growth_applied": True}])
            world._apply_skills(conn, [{"name": "Cooking", "delta": 0}])
            value = conn.execute("SELECT value FROM player_skills WHERE name = 'Cooking'").fetchone()[0]
        self.assertEqual(value, 2)


# --------------------------------------------------------------- 3. a dropped gain leaves no dice record

class ADroppedGainLeavesNoRoll(unittest.TestCase):
    """skills T11: the record shows what was applied."""

    def setUp(self):
        _start()

    def test_the_roll_of_a_gain_the_gate_drops_is_taken_back(self):
        result = {"skill_changes": [{"name": "Sleight of Hand", "delta_band": "small"}],
                  "narration": "You hold out your hand."}
        line = "I hold out my open hand to the merchant."
        with connect().closing() as conn:
            report = world.resolve_turn_bands(conn, result, turn=12, options={}, player_input=line)
            self.assertTrue(conn.execute("SELECT 1 FROM dice_rolls WHERE turn = 12 AND tag LIKE 'skill:%'").fetchone())
            before = [c for c in result["skill_changes"]]
            world._gate_model_skill_gains(result, line)
            kept = {id(c) for c in result.get("skill_changes") or []}
            taken = world._withdraw_band_rolls(conn, report, [c for c in before if id(c) not in kept], 12)
            left = conn.execute("SELECT 1 FROM dice_rolls WHERE turn = 12 AND tag LIKE 'skill:%'").fetchone()
        self.assertEqual(taken, 1)
        self.assertIsNone(left)
        self.assertFalse(any("skill_gain" in line for line in report["lines"]))


# --------------------------------------------------------------- 4-6. what a line rolls

class WhatTheLineRolls(unittest.TestCase):

    def test_sleep_to_mend_rolls_nothing(self):
        """fighting T44: the rest reading decides, the purpose is no act."""
        self.assertIsNone(infer_check_from_action(SLEEP_T44, {}))

    def test_a_rest_with_its_own_second_act_still_rolls(self):
        check = infer_check_from_action("I rest by the fire and search the room.", {})
        self.assertEqual(check["skill_code"], "perception")
        # "to her" before the rest verb is no purpose: "bow" stays a bow to someone, not a weapon.
        self.assertNotEqual((infer_check_from_action("I bow to her and wait.", {}) or {}).get("skill_code"), "ranged")

    def test_creeping_unseen_rolls_stealth(self):
        """skills T10: the aim of going unperceived decides it, whatever the verb."""
        self.assertEqual(infer_check_from_action(SNEAK_T10, {})["skill_code"], "stealth")
        self.assertEqual(infer_check_from_action("I edge along the wall so as to pass unnoticed.", {})["skill_code"],
                         "stealth")

    def test_quiet_talk_waiting_and_others_are_no_sneak(self):
        for line in ("I wait quietly by the door.", "He crosses the yard without being seen."):
            check = infer_check_from_action(line, {})
            self.assertNotEqual((check or {}).get("skill_code"), "stealth", line)
        ctx = {"npcs": [{"code": "A", "name": "Eldridge Moss"}]}
        check = infer_check_from_action('I quietly ask @A, "What does the bread cost?"', ctx)
        self.assertNotEqual((check or {}).get("skill_code"), "stealth")

    def test_a_flame_dancing_is_no_performance_of_the_players(self):
        """magic T2: what a thing the player lets go does is the thing's act."""
        ctx = {"npcs": [{"code": "A", "name": "Eldridge Moss", "attitude": "neutral"}]}
        check = infer_check_from_action(MAGIC_T2, ctx)
        self.assertNotEqual((check or {}).get("skill_code"), "performance")

    def test_the_players_own_act_after_letting_a_thing_go_still_rolls(self):
        check = infer_check_from_action("I let the rope down the well and climb after it.", {})
        self.assertEqual(check["skill_code"], "athletics")


# --------------------------------------------------------------- 7. a blow lowers trust and attitude

class ABlowLowersTrust(unittest.TestCase):
    """persist T6-T10."""

    def setUp(self):
        _start()
        with connect().closing() as conn:
            conn.execute("DELETE FROM npcs WHERE code = 'A'")
            conn.execute(
                "INSERT INTO npcs (code, location_id, name, role, attitude, trust, health, max_health, attack_min,"
                " attack_max, defense, dodge) VALUES ('A', 1, 'Wulfstan Trask', 'trader', 'neutral', 4, 21, 21,"
                " 2, 6, 3, 3)"
            )
            conn.commit()

    def _combat(self):
        return {"status": "resolved_player_attack", "target": {"code": "A", "name": "Wulfstan Trask"},
                "resolution": {"outcome": "hit", "damage": 3}, "player_attack": {"weapon": "unarmed"}}

    def test_three_blows_take_trust_down_and_attitude_cold(self):
        with connect().closing() as conn, mock.patch("app.party.party_combat_bonus", return_value=0):
            for turn in (7, 8, 9):
                world._apply_deterministic_combat(conn, self._combat(), turn)
            row = conn.execute("SELECT trust, attitude FROM npcs WHERE code = 'A'").fetchone()
        self.assertEqual(int(row["trust"]), 4 + 3 * world._BLOW_TRUST_DELTA)
        self.assertEqual(row["attitude"], "angry")

    def test_a_blow_moved_off_the_row_puts_trust_back(self):
        with connect().closing() as conn, mock.patch("app.party.party_combat_bonus", return_value=0):
            combat = self._combat()
            world._apply_deterministic_combat(conn, combat, 7)
            world._undo_applied_combat(conn, {**combat, "moved_from": "A", "target": {"code": "B"}}, 7)
            row = conn.execute("SELECT trust, attitude FROM npcs WHERE code = 'A'").fetchone()
        self.assertEqual((int(row["trust"]), row["attitude"]), (4, "neutral"))


# --------------------------------------------------------------- 8. a rate that is no number

class ARateThatIsNoNumber(unittest.TestCase):
    """settings setup 2."""

    def _raised_inside(self, fn, *args):
        raised: list[str] = []

        def tracer(frame, event, arg):
            if event == "exception" and frame.f_code is currency.clamp_rate.__code__:
                raised.append(arg[0].__name__)
            return tracer

        sys.settrace(tracer)
        try:
            out = fn(*args)
        finally:
            sys.settrace(None)
        return out, raised

    def test_no_rate_raises_nothing(self):
        out, raised = self._raised_inside(currency.clamp_rate, None)
        self.assertIsNone(out)
        self.assertEqual(raised, [])

    def test_prose_falls_back_to_the_default(self):
        out, raised = self._raised_inside(currency.clamp_rate, "I don't have enough information to determine")
        coin = currency.custom_set("cap", "caps", "I don't have enough information")
        self.assertIsNone(out)
        self.assertEqual(raised, [])
        self.assertFalse(coin["rate_set"])

    def test_a_number_still_reads(self):
        self.assertEqual(currency.clamp_rate("12"), 12)
        self.assertEqual(currency.clamp_rate(7.6), 8)
        self.assertIsNone(currency.clamp_rate("-3"))


if __name__ == "__main__":
    unittest.main()
