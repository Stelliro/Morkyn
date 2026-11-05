"""Saltmarrow #139: a fight's foe was the other side of every check made while it lasted.

With a combat target in the mechanics context, _check_with_opposition took it as the opposition for any skill,
so reading a map or recalling lore mid-fight rolled against the foe's defence. The foe now opposes a fight's own
checks (combat and encounter skills, a dodge, a shove, the contested ones such as stealth); a mental or craft
check made while it lasts rolls against the skill's own mark.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-foe-opposes-"))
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


def _fight_context() -> dict:
    ghoul = {"code": "F", "name": "Ghoul 1", "rank": "E", "stat_profile": {"strength": 12}, "defense": 11, "attack_max": 6}
    return {"mechanics_context": {"combat": {"target": ghoul}}, "locations": [], "npcs": []}


class FoeOpposesFightChecksTests(unittest.TestCase):
    def check(self, skill: str, line: str) -> dict:
        from app.skill_checks import _check_with_opposition

        return _check_with_opposition(skill, line.lower(), _fight_context(), cased=line)

    def test_a_blow_is_against_the_foe(self):
        out = self.check("melee", "I swing my axe at the ghoul.")
        self.assertEqual((out["opposition"] or {}).get("name"), "Ghoul 1")

    def test_sneaking_past_and_dodging_are_against_the_foe(self):
        for skill in ("stealth", "acrobatics", "pursuit"):
            out = self.check(skill, "I slip past the ghoul.")
            self.assertEqual((out["opposition"] or {}).get("name"), "Ghoul 1", skill)

    def test_reading_and_lore_mid_fight_are_not_against_the_foe(self):
        for skill in ("cartography", "symbol_lore", "perception", "medicine"):
            out = self.check(skill, "I read the markings on the wall while the ghoul circles.")
            self.assertIsNone(out["opposition"], skill)
            self.assertIsNone((out.get("npc_ref") or {}).get("code"), skill)

    def test_a_skill_the_catalogue_does_not_hold_keeps_the_foe(self):
        out = self.check("brawl", "I brawl with the ghoul.")
        self.assertEqual((out["opposition"] or {}).get("name"), "Ghoul 1")


if __name__ == "__main__":
    unittest.main()
