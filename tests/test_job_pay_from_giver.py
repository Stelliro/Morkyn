"""A job whose pay nobody named is paid from the giver's means, not a flat 15 gold a step.

Every job filed with no stated pay paid 15 gold a step whoever offered it: a beggar's errand and a
magnate's commission alike, and 15 gold is a fortune in a copper world (fantasy100 Q1, the notice-board
job, "15 gold by default"). The pay now comes from the band the giver's role rolls a purse from
(app/clerk.py PURSE_BANDS), a share of it per step, scaled by the difficulty, rolled once from the
campaign seed, in the world's base units. A pay the story named still wins, and so does a gold figure a
caller passes.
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

_TMP = tempfile.mkdtemp(prefix="morkyn-job-pay-")
_ENV = isolated_data_env(str(_TMP))
os.environ.update(_ENV)

from app import currency, quests, rng  # noqa: E402
from app.db import connect, init_db  # noqa: E402

TITLE = "cart the barrels"


def _fresh():
    init_db()
    conn = connect()
    conn.execute("PRAGMA foreign_keys = OFF")
    for table in ("quest_steps", "quests", "journal", "npcs"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('campaign_rng_seed', ?)", (json.dumps(7),))
    rng._SEED_CACHE.clear()
    return conn


def _npc(conn, npc_id: int, name: str, role: str) -> int:
    conn.execute("INSERT INTO npcs (id, code, location_id, name, role) VALUES (?, ?, 1, ?, ?)", (npc_id, chr(64 + npc_id), name, role))
    return npc_id


class PayFromTheGiversMeans(unittest.TestCase):
    def setUp(self):
        self.conn = _fresh()
        self.merchant = _npc(self.conn, 1, "Bertram", "merchant")
        self.beggar = _npc(self.conn, 2, "Old Nan", "beggar")
        self.noble = _npc(self.conn, 3, "Lady Orme", "noble")

    def tearDown(self):
        self.conn.close()

    def _pay(self, giver, steps, difficulty):
        return quests.default_pay_units(self.conn, giver_npc_id=giver, n_steps=steps, difficulty=difficulty, title=TITLE)

    def test_the_pay_follows_the_givers_band_the_steps_and_the_difficulty(self):
        expected = {
            ("merchant", 1, "easy"): 32800, ("merchant", 2, "normal"): 87500, ("merchant", 3, "hard"): 197000,
            ("beggar", 1, "easy"): 2530, ("beggar", 2, "normal"): 6740, ("beggar", 3, "hard"): 15200,
            ("noble", 1, "easy"): 275000, ("noble", 2, "normal"): 733000, ("noble", 3, "hard"): 1650000,
            ("none", 1, "easy"): 7760, ("none", 2, "normal"): 20700, ("none", 3, "hard"): 46600,
        }
        givers = {"merchant": self.merchant, "beggar": self.beggar, "noble": self.noble, "none": None}
        for (who, steps, difficulty), units in expected.items():
            with self.subTest(who=who, steps=steps, difficulty=difficulty):
                self.assertEqual(self._pay(givers[who], steps, difficulty), units)

    def test_the_same_job_pays_the_same_on_every_call(self):
        self.assertEqual(self._pay(self.merchant, 2, "normal"), self._pay(self.merchant, 2, "normal"))

    def test_a_beggars_errand_pays_less_than_a_nobles_commission(self):
        self.assertLess(self._pay(self.beggar, 2, "normal"), self._pay(self.merchant, 2, "normal"))
        self.assertLess(self._pay(self.merchant, 2, "normal"), self._pay(self.noble, 2, "normal"))

    def test_a_job_filed_with_no_pay_is_paid_from_the_giver_but_not_owed(self):
        # Pay nobody promised is what finishing pays, not a debt on the ledger (staged full6, fighting T5:
        # market gossip filed as a job stood as 48900 owed).
        qid = quests.create_quest(self.conn, title=TITLE, steps=[{"title": "load"}, {"title": "cart"}], giver_npc_id=self.merchant)
        quest = quests.get_quest(self.conn, qid)
        self.assertEqual((int(quest["reward_units"]), int(quest["reward_gold"])), (87500, 9))
        self.assertEqual(quests.pay_text(quest), "8 gold, 75 silver")
        self.assertNotEqual(int(quest["reward_gold"]), 30)  # the old 15 a step
        self.assertNotEqual(str(quest.get("pay_status") or ""), quests.PAY_OWED)

    def test_a_beggars_job_pays_coppers_not_gold(self):
        qid = quests.create_quest(self.conn, title="sweep the yard", steps=[{"title": "sweep"}], giver_npc_id=self.beggar, difficulty="easy")
        quest = quests.get_quest(self.conn, qid)
        self.assertEqual(int(quest["reward_units"]), 2970)
        self.assertEqual(quests.pay_text(quest), "29 silver, 70 copper")

    def test_a_named_pay_and_a_given_gold_figure_still_win(self):
        named = quests.get_quest(self.conn, quests.create_quest(self.conn, title=TITLE, steps=[{"title": "a"}], reward_units=800, giver_npc_id=self.noble))
        self.assertEqual(int(named["reward_units"]), 800)
        given = quests.get_quest(self.conn, quests.create_quest(self.conn, title=TITLE, steps=[{"title": "a"}], reward_gold=15, giver_npc_id=self.noble))
        self.assertEqual((int(given["reward_gold"]), int(given["reward_units"] or 0)), (15, 0))
        none = quests.get_quest(self.conn, quests.create_quest(self.conn, title=TITLE, steps=[{"title": "a"}], reward_gold=0))
        self.assertEqual((int(none["reward_gold"]), int(none["reward_units"] or 0)), (0, 0))

    def test_the_pay_is_in_the_worlds_coins(self):
        units = self._pay(self.merchant, 2, "normal")
        self.assertEqual(currency.format_amount(units, currency.active_set(self.conn), "long"), "8 gold, 75 silver")


if __name__ == "__main__":
    unittest.main()
