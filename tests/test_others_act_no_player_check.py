"""Saltmarrow #140: another person's act rolled the player's check.

Run 3 T53: "I wait while Lettice searches" rolled perception for the player. T58: "Read the markings for me"
(an order to Una) rolled investigation for the player and hurt them. A clause whose subject is someone the
engine holds, a sentence said to them with no act of the player's in it, an act done "for me" and "let/have
<name> ..." are their acts; the player's own act in the same line still rolls, and a blow still starts a fight
whoever strikes.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-others-act-"))
_ENV = isolated_data_env(str(_TMP))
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


CTX = {"npcs": [{"code": "B", "name": "Lettice Marr"}, {"code": "C", "name": "Una Pell"}], "locations": []}


def skill_of(line: str):
    from app.skill_checks import infer_check_from_action

    return (infer_check_from_action(line, CTX) or {}).get("skill_code")


class OthersActTests(unittest.TestCase):
    def test_someone_elses_act_rolls_nothing_for_the_player(self):
        for line in (
            "I wait while Lettice searches the wreck.",
            "Una, read the markings for me.",
            "Read the markings for me, Una.",
            "Can you search the hold for me, Lettice?",
            "I let Una climb the mast.",
            "I have Lettice pick the lock.",
        ):
            self.assertIsNone(skill_of(line), line)

    def test_the_players_own_act_still_rolls(self):
        for line, skill in (
            ("I search the wreck while Lettice keeps watch.", "perception"),
            ("I read the markings as the tide rises.", "investigation"),
            ("I sneak past as quietly as I can.", "stealth"),
            ("Hold the lamp for me while I search the hold.", "perception"),
            ("I search the hold for us.", "perception"),
            ("I pick the lock.", "lockpicking"),
        ):
            self.assertEqual(skill_of(line), skill, line)

    def test_a_blow_still_starts_the_fight_whoever_strikes(self):
        self.assertEqual(skill_of("I wait while Lettice strikes the ghoul."), "melee")


if __name__ == "__main__":
    unittest.main()
