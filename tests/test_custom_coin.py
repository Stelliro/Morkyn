"""A coin of the player's own, and its rate (Stell, 2026-10-30).

"we need to give the ai a tool to determine the 'coinrate' lets say a user inputs a custom coin, this should
go to the llm to determine the 'coinrate' and we should remove bottlecaps from the in built coins", and "it
should just scale what we already have and get transferred to different currencies, use the same system then
the coinrate on top of it to translate it." The engine prices in its own scale; the rate only translates it.

Also the waste100 run (2026-10-29, T19/T22): "200 caps" was filed as 200 gold and paid 2,000 caps.

Run:  cd tests && ../.venv/bin/python -m unittest test_custom_coin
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-custom-coin-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)
    from app.db import init_db

    init_db()


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


class TheCustomSet(unittest.TestCase):
    def test_a_named_coin_is_a_one_coin_set_at_the_default_rate(self):
        from app import currency

        cset = currency.custom_set("Shard")
        self.assertEqual(cset["id"], "custom")
        self.assertEqual(cset["denominations"][0]["plural"], "shards")
        self.assertEqual((cset["per_legacy_gold"], cset["starting_purse"]), (10, 120))
        self.assertFalse(cset["rate_set"])
        self.assertEqual(currency.format_amount(120, cset), "120 shards")

    def test_a_coin_of_two_words_reads_by_its_last_word_too(self):
        from app import currency

        cset = currency.custom_set("bottle cap")
        self.assertEqual(currency.parse_amount("fifty caps", cset)["units"], 50)
        self.assertEqual(currency.parse_amount("3 bottle caps", cset)["units"], 3)

    def test_bottle_caps_left_the_built_in_sets_but_old_saves_load(self):
        from app import currency

        self.assertNotIn("caps", currency.CURRENCY_SETS)
        self.assertEqual(currency.theme_set("caps")["per_legacy_gold"], 10)
        # A setup that still says caps, or a fallout world, plays in bottle caps as a custom coin.
        for options in ({"currency_set": "caps"}, {"world_style": "a fallout rpg"}):
            with self.subTest(options=options):
                cset = currency.set_for_options(options)
                self.assertEqual((cset["id"], cset["denominations"][0]["plural"]), ("custom", "bottle caps"))
        cset = currency.set_for_options({"currency_set": "custom", "currency_coin": "shard"})
        self.assertEqual(cset["denominations"][0]["singular"], "shard")


class TheRateAsk(unittest.TestCase):
    def test_the_answer_becomes_a_bounded_rate(self):
        from app import coin_rate, currency

        for reply, rate in (("5", 10), ("About 3 caps.", 6), ("five", 10), ("2.5", 5),
                            ("0.01", currency.CUSTOM_RATE_MIN), ("999999999", currency.CUSTOM_RATE_MAX),
                            ("", None), ("no idea", None), ("0", None)):
            with self.subTest(reply=reply):
                self.assertEqual(coin_rate.rate_from_bread(coin_rate.read_count(reply)), rate)

    def test_the_ask_is_one_plain_question(self):
        from app import coin_rate, currency

        prompt = coin_rate.rate_prompt(currency.custom_set("shard"), {"world_style": "sky islands"})
        self.assertIn("sky islands", prompt)
        self.assertTrue(prompt.endswith("How many shards does one loaf of bread cost? Answer with one number."))

    def _custom_world(self, coin="shard"):
        from app import world

        world.start_playthrough({"player_name": "Wren", "start_location": "Low Gate",
                                 "currency_set": "custom", "currency_coin": coin})

    def test_settle_sets_the_rate_and_rescales_the_untouched_purse(self):
        from app import coin_rate, currency
        from app.db import connect

        self._custom_world()
        with connect().closing() as conn:
            self.assertEqual(currency.get_currency_config(conn)["rate"], None)
            self.assertEqual(conn.execute("SELECT purse_units FROM player").fetchone()[0], 120)
            report = coin_rate.settle(conn, "3")
            self.assertEqual((report["rate"], report["default"]), (6, False))
            cset = currency.active_set(conn)
            row = conn.execute("SELECT purse_units, gold FROM player").fetchone()
        # Twelve gold is still twelve gold: 72 shards at six a gold.
        self.assertEqual((cset["per_legacy_gold"], row["purse_units"], row["gold"]), (6, 72, 12))

    def test_a_junk_answer_keeps_the_default(self):
        from app import coin_rate, currency
        from app.db import connect

        self._custom_world()
        with connect().closing() as conn:
            report = coin_rate.settle(conn, "I cannot say.")
            self.assertTrue(report["default"])
            self.assertEqual(currency.get_currency_config(conn)["rate"], currency.DEFAULT_CUSTOM_RATE)
            self.assertEqual(conn.execute("SELECT purse_units FROM player").fetchone()[0], 120)

    def test_the_pass_asks_only_for_an_unset_custom_coin(self):
        from unittest import mock

        from app import coin_rate, world
        from app.db import connect

        world.start_playthrough({"player_name": "Wren", "start_location": "Low Gate"})
        with mock.patch("app.llm._chat_content") as chat:
            self.assertFalse(coin_rate.settle_from_model({})["called"])
        chat.assert_not_called()
        self._custom_world()
        with mock.patch("app.llm._chat_content", return_value="4") as chat:
            report = coin_rate.settle_from_model({"world_style": "sky islands"})
        self.assertEqual(report["rate"], 8)
        chat.assert_called_once()
        with mock.patch("app.llm._chat_content") as chat:
            self.assertFalse(coin_rate.settle_from_model({})["called"])
        chat.assert_not_called()
        with connect().closing() as conn:
            self.assertEqual(conn.execute("SELECT purse_units FROM player").fetchone()[0], 96)

    def test_the_narrator_is_told_the_loaf_in_the_world_coin(self):
        from app import coin_rate, currency, world
        from app.db import connect

        self._custom_world()
        with connect().closing() as conn:
            coin_rate.settle(conn, "3")
            cset = currency.active_set(conn)
        token = currency.use_set(cset)
        try:
            line = world.money_line({"set": "custom"})
        finally:
            currency.reset_set(token)
        self.assertIn("count in shards", line)
        self.assertTrue(line.endswith("A loaf of bread is $3."), line)


class TheReadersKnowTheCoin(unittest.TestCase):
    def test_a_custom_coin_is_money_in_its_world_only(self):
        from app import currency, prose_state

        token = currency.use_set(currency.custom_set("shard", rate=10))
        try:
            paid = prose_state.stated_coin_amounts("You pay 20 shards for the lamp.")["paid"]
        finally:
            currency.reset_set(token)
        self.assertEqual(paid, [2])
        token = currency.use_set(currency.theme_set("coin_medieval"))
        try:
            paid = prose_state.stated_coin_amounts("You pay 20 shards for the lamp.")["paid"]
        finally:
            currency.reset_set(token)
        self.assertEqual(paid, [])


class JobPayIsTheStorysSum(unittest.TestCase):
    def test_waste100_two_hundred_caps_is_two_hundred_caps(self):
        from app import currency
        from app.quest_parser import story_pay_units

        token = currency.use_set(currency.custom_set("bottle cap", rate=10))
        try:
            self.assertEqual(story_pay_units(200, "200 caps"), 200)
            # The model's bare number is the world's coin, not gold (T61: "150 caps" had gold 150).
            self.assertEqual(story_pay_units(150, ""), 150)
        finally:
            currency.reset_set(token)
        token = currency.use_set(currency.theme_set("coin_medieval"))
        try:
            self.assertEqual(story_pay_units(40, "Forty silver when it arrives whole"), 4000)
            self.assertEqual(story_pay_units(5, ""), 50000)
        finally:
            currency.reset_set(token)

    def test_the_job_pays_exactly_what_was_promised(self):
        from app import coin_rate, currency, world
        from app.db import connect
        from app.quests import create_quest, pay_quest_reward, pay_text

        world.start_playthrough({"player_name": "Juno", "start_location": "Rustwater",
                                 "world_style": "a fallout rpg"})
        with connect().closing() as conn:
            coin_rate.settle(conn, "5")
            cset = currency.active_set(conn)
            token = currency.use_set(cset)
            try:
                qid = create_quest(conn, title="Scout the mall", steps=[{"title": "Scout it"}],
                                   reward_units=25, status="active")
                quest = dict(conn.execute("SELECT * FROM quests WHERE id = ?", (qid,)).fetchone())
                self.assertEqual((quest["reward_units"], quest["reward_gold"]), (25, 3))
                self.assertEqual(pay_text(quest), "25 bottle caps")
                before = conn.execute("SELECT purse_units FROM player").fetchone()[0]
                paid = pay_quest_reward(conn, qid, turn=3)
                after = conn.execute("SELECT purse_units FROM player").fetchone()[0]
            finally:
                currency.reset_set(token)
        self.assertEqual((paid["money_units"], after - before), (25, 25))
        self.assertIn("+25 bottle caps", paid["text"])


if __name__ == "__main__":
    unittest.main()
