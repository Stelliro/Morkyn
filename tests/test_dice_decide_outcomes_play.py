"""Through play_turn: a failed climb's success sentences are cut before the turn ships (#129).

The draft writes the climb going smoothly; the roll is a failure. The turn
must carry the athletics check with the engine's held answer (prose_review)
and the shipped prose must not have the player over the top. The outcome asks
are a stand-in (check_outcome.set_outcome_ask); no model runs.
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-dice-decide-play-")))

from app import check_outcome, skill_checks, world  # noqa: E402
from app.db import init_db  # noqa: E402

_PROSE = (
    "You grip the rough stones and start up the wall, your fingers hunting for holds in the old mortar.\n\n"
    "The mortar is old and crumbles under your boots. Halfway up, a gust tugs hard at your cloak. "
    "You haul yourself over the top and drop lightly onto the walkway beyond. "
    "The guards below never look up, and the yard lies open before you.\n\n"
    "Lanterns sway in the wind along the far wall, throwing long shadows over the cobbles. What do you do?"
)
_MARKS = ("over the top", "yard lies open")


def _turn() -> dict:
    return {
        "scene_plan": {"goal": "climb", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": _PROSE}],
        "narration": _PROSE,
        "player": {},
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a climb",
        "scene_focus": "action",
    }


class FailedClimbThroughPlayTurn(unittest.TestCase):
    def setUp(self):
        init_db()
        world.start_playthrough({"player_name": "Ash", "start_location": "Low Gate",
                                 "special_ability_origin": "none", "dice_checks_enabled": True})
        self.asked: list[str] = []

        def ask(phase, prompt, max_tokens):
            self.asked.append(phase)
            if phase == check_outcome.PHASE_SHOWN:
                return "yes"
            if phase == check_outcome.PHASE_SHOWN_CHECK:
                return "no"
            sentence = prompt.split('Does the sentence "', 1)[1].split('" say', 1)[0]
            return "yes" if any(m in sentence for m in _MARKS) else "no"

        self.previous = check_outcome.set_outcome_ask(ask)

    def tearDown(self):
        check_outcome.set_outcome_ask(self.previous)

    def _play(self, outcome: str) -> dict:
        real = skill_checks.resolve_check

        def forced(*args, **kwargs):
            out = real(*args, **kwargs)
            if out.get("natural") is not None:
                out.update({"outcome": outcome, "degree": outcome})
            return out

        with mock.patch.object(skill_checks, "resolve_check", side_effect=forced), \
                mock.patch.object(world, "generate_turn", return_value=_turn()):
            return world.play_turn("I climb the wall to get into the yard.")

    def test_a_failed_climb_ships_without_the_success(self):
        result = self._play("failure")
        checks = result.get("skill_checks") or []
        climb = [c for c in checks if (c.get("skill") or {}).get("code") == "athletics"]
        self.assertTrue(climb, f"the climb must roll athletics, got {checks}")
        self.assertEqual((climb[0].get("prose_review") or {}).get("told"), "success")
        self.assertIn(check_outcome.PHASE_SHOWN, self.asked)
        shipped = world._narration_text_of(result.get("turn") or result)
        self.assertIn("You grip the rough stones", shipped)
        for gone in _MARKS:
            self.assertNotIn(gone, shipped)

    def test_a_successful_climb_is_not_asked_about(self):
        result = self._play("success")
        self.assertEqual(self.asked, [])
        shipped = world._narration_text_of(result.get("turn") or result)
        self.assertIn("over the top", shipped)


if __name__ == "__main__":
    unittest.main()
