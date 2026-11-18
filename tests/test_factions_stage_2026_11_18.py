"""Faults from the factions stage on the 8B (Hermes 3, 20 turns, 2026-11-18), from its recorded turns.

T2:  'NPC_NEW: ROLE porter, LOC "...", ATTITUDE businesslike but not unfriendly' filed a
     person named "but", and the name repair wrote the new name over every "but" in the scene.
T11: holding "the broken knife blade" emptied the pack: "broken" read as what happened to it.
T16: a place named only in the player's speech ("the gate wardens at Mosswake") kept the
     model's MOVE "Mosswake Gate" on a line that only left a rabbit.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-factions-stage-")))

from app import turn_dsl, world  # noqa: E402
from app.llm import _repair_entity_names_in_turn  # noqa: E402

T2_OP = 'NPC_NEW: ROLE porter, LOC "The Key at Mosswake", ATTITUDE businesslike but not unfriendly'
T16_LINE = (
    'I leave the rabbit, raise my open hands and answer, "Neither. I scout for the gate wardens at Mosswake. '
    'A merchant named Thorgar vanished on this road. Whose colours do you wear, wardens or guild, and what have '
    'you seen of him?"'
)
T16_PROSE = (
    'The rabbit speaks up at last. "I wear no colours but my own fur," they say, hunching slightly as if bracing '
    "for a blow.\n\nYou press on, hoping for more information. The rabbit does not seem inclined to give it."
)
PLACES = [
    {"id": 1, "code": "L1", "name": "Mosswake Gate", "parent_id": 0},
    {"id": 2, "code": "L2", "name": "Gravewake", "parent_id": 0},
    {"id": 3, "code": "L3", "name": "Outside Gravewake", "parent_id": 0},
]


class FlagOverflowIsNotAName(unittest.TestCase):
    def test_the_words_left_after_a_one_word_part_file_nobody(self):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nYou pay, but she nods.\n===OPS===\n" + T2_OP + "\n", "x")
        self.assertEqual(turn.get("npcs") or [], [])

    def test_a_name_before_the_parts_still_files_the_person(self):
        turn = turn_dsl.parse_dsl_turn(
            "===NAR===\nUmar nods.\n===OPS===\nNPC_NEW: Umar Mendes ROLE porter LOC L1\n", "x"
        )
        self.assertEqual([n["name"] for n in turn["npcs"]], ["Umar Mendes"])

    def test_a_capitalised_name_after_the_parts_still_files_the_person(self):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nEmery nods.\n===OPS===\nNPC_NEW: ROLE guard LOC L1 Emery\n", "x")
        self.assertEqual([n["name"] for n in turn["npcs"]], ["Emery"])

    def test_a_short_plain_word_is_not_rewritten_through_the_prose(self):
        fixed = _repair_entity_names_in_turn(
            {
                "npcs": [{"code": "", "name": "but", "role": "porter"}],
                "locations": [],
                "narration": "Her tone is businesslike but not unfriendly. You nod, but the road is clear.",
            },
            {"current_location": {"name": "Mosswake Gate", "code": "L1"}},
        )
        self.assertNotEqual(fixed["npcs"][0]["name"], "but")
        self.assertIn("businesslike but not unfriendly", fixed["narration"])
        self.assertIn("but the road is clear", fixed["narration"])


class GluedColonsAreStillTheOp(unittest.TestCase):
    """People stage T1 (same day, Clerk on): 'NPC_NEW:ROLE:warden NAME:Brida Orme' was no op at all, so the
    two guards who gave their names were filed as Guard 1 and Guard 2 and the name bound to nobody."""

    OPS = "NPC_NEW:ROLE:warden NAME:Brida Orme\nNPC_NEW:ROLE:guard NAME:Kit Tolley\nFOCUS:event\n"

    def test_both_guards_are_filed_under_the_names_they_gave(self):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nYou meet the guards.\n===OPS===\n" + self.OPS, "x")
        self.assertEqual([(n["name"], n["role"]) for n in turn["npcs"]], [("Brida Orme", "warden"), ("Kit Tolley", "guard")])

    def test_a_colon_inside_a_value_is_left_alone(self):
        op, args, flags = turn_dsl._tokenize_line('NPC_NOTE: A "keeps the ledger: every page"')
        self.assertEqual((op, args, flags), ("NPC_NOTE:", ["A", "keeps the ledger: every page"], {}))
        op, args, flags = turn_dsl._tokenize_line("NPC_NEW: Brida ROLE warden note:scribe")
        self.assertEqual(flags.get("ROLE", "").split()[0], "warden")


class AWordOfTheNameIsNotALoss(unittest.TestCase):
    def test_holding_the_broken_knife_blade_does_not_lose_it(self):
        self.assertFalse(world._loss_shown(
            "broken knife blade",
            "The broken knife blade in your hand is ready if you meet whoever might be lurking near.",
        ))

    def test_a_loss_beside_the_name_still_counts(self):
        self.assertTrue(world._loss_shown("broken knife blade", "You drop the broken knife blade in the ditch."))
        self.assertTrue(world._loss_shown("lantern", "The lantern is broken on the stones."))


class APlaceOnlySpokenIsNotWalkedTo(unittest.TestCase):
    def _dropped(self, line: str, prose: str, dest: str) -> str:
        patch = {"move_to_location": dest, "move_to_location_code": None}
        return world._unasked_unshown_move(
            {"map_walk": None}, patch, PLACES, line, intent="conversation", narration=prose,
            current_name="Outside Gravewake",
        )

    def test_the_stage_line_keeps_the_player_where_they_are(self):
        self.assertEqual(self._dropped(T16_LINE, T16_PROSE, "Mosswake Gate"), "Mosswake Gate")

    def test_a_place_the_line_walks_to_still_stands(self):
        self.assertEqual(self._dropped("I leave the rabbit and walk back to Mosswake Gate.", T16_PROSE, "Mosswake Gate"), "")

    def test_a_spoken_place_the_prose_reaches_still_stands(self):
        prose = "You leave the rabbit behind and walk the coast road until you reach Mosswake Gate."
        self.assertEqual(self._dropped(T16_LINE, prose, "Mosswake Gate"), "")


if __name__ == "__main__":
    unittest.main()
