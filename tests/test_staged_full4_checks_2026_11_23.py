"""Checks, skills and fights from the fourth full staged 8B run (Hermes 3, build 573f3a7, 2026-11-23).

The lines and rolls below are the run's own (stage_skills_c, stage_items_c, stage_factions_d; brief turn T =
trace file number - 1).

1. skills T16/T17: "I search the undergrowth ..." rolled perception (12, success) and "I sit on a log and mend
   the torn seam ..." rolled craft (7, failure); the model's matching skill gains were dropped as "not used"
   and practice paid only for declared acts, so nine checks in the stage taught nothing. A skill the engine
   rolled this turn was used; its growth is the engine's practice for that roll.
2. skills T15: "creep between the trees, trying to slip past without being seen or heard" rolled nothing.
3. items T22: "I walk up to Merchant 1 @E and punch him hard in the face" ran no attack: E had faded, the
   line brought E back, but the state was read again inside the open write, before the row was committed.
4. factions T16: "blade drawn, ready for a fight" rolled melee and opened a fight with the target "fight".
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

_ENV = isolated_data_env(tempfile.mkdtemp(prefix="morkyn-full4-checks-"))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _fresh_world():
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Maren", "player_public_name": "Maren", "start_location": "Stookworth",
                             "special_ability_origin": "none"})


SEARCH_T16 = "I search the undergrowth beside the path for edible berries and herbs I recognise, and gather a handful."
MEND_T17 = ("I sit on a log and mend the torn seam of my linen shirt, stitching it carefully with a thorn and a "
            "thread pulled from the hem.")
CREEP_T15 = "I move quietly off the path and creep between the trees, trying to slip past without being seen or heard."
READY_T16 = ("I follow the side path into the trees to flush out whatever is lurking there, blade drawn, "
             "ready for a fight.")
PUNCH_T22 = "I walk up to Merchant 1 @E and punch him hard in the face."


def _check(code: str, name: str, category: str, natural: int, outcome: str, **extra) -> dict:
    """A resolved check as the trace has it (the fields practice and the gate read)."""
    return {
        "enabled": True,
        "skill": {"code": code, "name": name, "category": category},
        "dice": "d20",
        "natural": natural,
        "total": natural,
        "dc": 12,
        "outcome": outcome,
        "skill_match": "untrained",
        "skill_source": "",
        **extra,
    }


PERCEPTION_T16 = _check("perception", "Perception", "mental", 12, "success", **{"for": SEARCH_T16})
CRAFT_T17 = _check("craft", "Craft", "craft", 7, "failure", act="mend the torn seam of my linen shirt",
                   act_family="mend")


class ARolledSkillWasUsed(unittest.TestCase):
    """skills T16/T17: the gate dropped the model's gain for the very skill the engine rolled."""

    def test_the_models_gain_for_a_rolled_skill_is_not_dropped_as_unused(self):
        from app import turn_ledger
        from app.world import _gate_model_skill_gains

        for line, check, name in ((SEARCH_T16, PERCEPTION_T16, "perception"), (MEND_T17, CRAFT_T17, "Craft")):
            result = {"skill_checks": [dict(check)], "skill_changes": [{"name": name, "delta": 1}]}
            with mock.patch.object(turn_ledger, "note") as note:
                dropped = _gate_model_skill_gains(result, line)
            self.assertEqual(dropped, [], line)
            decisions = [c.args[1] for c in note.call_args_list]
            self.assertNotIn("skill_gain_dropped_not_used", decisions)
            self.assertIn("skill_gain_left_to_practice", decisions)
            # The engine owns the size: the model's +1 is not applied; practice decides.
            self.assertEqual(result["skill_changes"], [])
            self.assertEqual(result["_reward_gate"]["skill_left_to_practice"], [{"name": name, "delta": 1}])

    def test_engine_practice_beside_it_stands(self):
        from app.world import _gate_model_skill_gains

        practice = {"name": "Perception", "delta": 1, "_engine_practice": True}
        result = {"skill_checks": [dict(PERCEPTION_T16)], "skill_changes": [{"name": "perception", "delta": 1}, practice]}
        _gate_model_skill_gains(result, SEARCH_T16)
        self.assertEqual(result["skill_changes"], [practice])

    def test_a_skill_not_rolled_is_still_gated_by_the_line(self):
        from app.world import _gate_model_skill_gains

        # 7B run 10 T7 stays: holding out a hand paid sleight of hand, nothing rolled it.
        result = {"skill_checks": [dict(PERCEPTION_T16)], "skill_changes": [{"name": "sleight_of_hand", "delta": 2}]}
        self.assertEqual(len(_gate_model_skill_gains(result, "I hold out my open hand and don't move.")), 1)

    def test_a_talk_roll_is_not_practice(self):
        from app.world import _practice_counts

        talk = _check("persuasion", "Persuasion / Speech", "social", 15, "success", social_attitude="friendly")
        blow = _check("melee", "Melee", "combat", 15, "success", attack={"code": "F"})
        self.assertFalse(_practice_counts(talk))
        self.assertFalse(_practice_counts(blow))
        self.assertTrue(_practice_counts(PERCEPTION_T16))
        self.assertTrue(_practice_counts(CRAFT_T17))


class PracticeFromEveryRolledCheck(unittest.TestCase):
    """skills stage: athletics, perception and investigation succeeded and no skill was ever learned."""

    def setUp(self):
        _fresh_world()

    def test_a_trigger_word_success_teaches_the_skill(self):
        from app.db import connect
        from app.world import _practice_skill_change

        with connect().closing() as conn:
            change = _practice_skill_change(conn, dict(PERCEPTION_T16), [], 17)
        self.assertIsNotNone(change)
        self.assertEqual(change["name"], "Perception")
        self.assertTrue(change["_engine_practice"])
        self.assertEqual(change["delta_band"], "trivial")
        self.assertIn("edible berries", change["notes"])

    def test_a_first_failure_waits_for_the_second_try(self):
        from app.db import connect
        from app.world import _practice_skill_change, _record_skill_check_rolls

        search_fail = _check("perception", "Perception", "mental", 4, "failure", **{"for": SEARCH_T16})
        with connect().closing() as conn:
            self.assertIsNone(_practice_skill_change(conn, dict(search_fail), [], 7))
            # The roll is recorded as practice, so the next try counts it.
            _record_skill_check_rolls(conn, {"skill_checks": [dict(search_fail)]}, 7)
            change = _practice_skill_change(conn, dict(search_fail), [], 8)
        self.assertIsNotNone(change)
        self.assertEqual(change["name"], "Perception")

    def test_a_talk_roll_is_recorded_without_the_practice_mark(self):
        from app.db import connect
        from app.world import _record_skill_check_rolls

        talk = _check("persuasion", "Persuasion / Speech", "social", 9, "failure")
        with connect().closing() as conn:
            _record_skill_check_rolls(conn, {"skill_checks": [talk, dict(PERCEPTION_T16)]}, 5)
            rows = {r["tag"]: r["inputs"] for r in conn.execute(
                "SELECT tag, inputs FROM dice_rolls WHERE source = 'skill_check' AND turn = 5").fetchall()}
        self.assertNotIn('"practice"', rows["check:persuasion"])
        self.assertIn('"practice"', rows["check:perception"])
        self.assertNotIn('"act"', rows["check:perception"])


class GoingUnseenIsStealth(unittest.TestCase):
    """skills T15: the sneak line rolled nothing."""

    def test_the_recorded_line_rolls_stealth(self):
        from app.skill_checks import infer_check_from_action

        self.assertEqual((infer_check_from_action(CREEP_T15, {}) or {}).get("skill_code"), "stealth")
        for line in ("I slip past the guards unseen.", "I edge quietly along the wall.",
                     "I cross the yard unnoticed."):
            self.assertEqual((infer_check_from_action(line, {}) or {}).get("skill_code"), "stealth", line)

    def test_the_water_creeping_still_is_not(self):
        from app.skill_checks import infer_check_from_action

        self.assertIsNone(infer_check_from_action("With the water starting to creep back, I wait.", {}))


class ReadyForAFightIsNoBlow(unittest.TestCase):
    """factions T16: readiness opened a fight at the noun "fight"."""

    def test_no_melee_check_and_no_combat_intent(self):
        from app.attack_intent import own_blow_at_someone
        from app.skill_checks import infer_check_from_action
        from app.world import _turn_intent

        self.assertIsNone(infer_check_from_action(READY_T16, {}))
        self.assertNotEqual(_turn_intent(READY_T16)[0], "combat")
        self.assertFalse(own_blow_at_someone(READY_T16))

    def test_a_blow_still_fights(self):
        from app.skill_checks import infer_check_from_action
        from app.world import _turn_intent

        for line in ("I slash at @D again with my fine blade.", "I fight the bandit with my bare hands."):
            self.assertEqual((infer_check_from_action(line, {}) or {}).get("skill_code"), "melee", line)
            self.assertEqual(_turn_intent(line)[0], "combat", line)


class _Stop(Exception):
    pass


class AFadedPersonNamedByCodeIsInTheTurnsState(unittest.TestCase):
    """items T22: the revived Merchant 1 [[E]] was not in the state the attack reader read."""

    def test_the_state_after_the_revive_sees_the_row(self):
        from app import conversation, sketches, world
        from app.db import connect

        _fresh_world()
        with connect().closing() as conn:
            npc_id = world._upsert_npc(conn, {"name": "Merchant 1", "role": "merchant", "location": "L1"})
            row = conn.execute("SELECT * FROM npcs WHERE id = ?", (npc_id,)).fetchone()
            code = str(row["code"])
            sketches._fade(conn, row, 18, {"faded": []})
        seen: list[bool] = []
        real_get_state = world.get_state

        def watching_get_state(*args, **kwargs):
            # What any other connection can see when the state is read.
            with connect().closing() as other:
                seen.append(other.execute("SELECT 1 FROM npcs WHERE id = ?", (npc_id,)).fetchone() is not None)
            return real_get_state(*args, **kwargs)

        with mock.patch.object(world, "get_state", watching_get_state), \
                mock.patch.object(conversation, "resolve", side_effect=_Stop):
            with self.assertRaises(_Stop):
                world.play_turn(PUNCH_T22.replace("@E", f"@{code}"))
        # First read: before the line names them (faded). Second: after the revive, committed.
        self.assertEqual(seen, [False, True])


if __name__ == "__main__":
    unittest.main()
