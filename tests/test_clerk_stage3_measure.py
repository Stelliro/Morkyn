"""Clerk stage 3 (2026-11-03), seen while fixing T12: a container before "of" names the measure, not the thing.

Pavel holding a "bottle of beer" turned "I offer @B fifteen caps for a bottle of whiskey" into a purchase of
beer: "bottle" was the head noun of both. Now the thing after "of" is the head, the container is no modifier,
and a lone row whose head the line never names is no match at all. A flask is still a thing in itself.

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage3_measure
"""
from __future__ import annotations

import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app import clerk  # noqa: E402
from app.world import _item_name_tokens, _sentence_mentions_item  # noqa: E402

LINE = "i offer @b fifteen caps for a bottle of whiskey"


class ContainersAreMeasures(unittest.TestCase):
    def test_the_thing_after_of_is_the_head_and_the_container_no_modifier(self):
        self.assertEqual(_item_name_tokens("bottle of beer"), ["beer"])
        self.assertEqual(_item_name_tokens("bottle of whiskey"), ["whiskey"])
        self.assertEqual(_item_name_tokens("coil of wiring"), ["wiring"])
        self.assertEqual(_item_name_tokens("set of tools"), ["tool"])

    def test_a_flask_is_still_a_thing(self):
        # hermes-waste100 T54's "half-full flask of water" is a flask: test_clerk's ledger buy keeps working.
        self.assertIn("flask", _item_name_tokens("half-full flask of water"))

    def test_a_bottle_of_whiskey_does_not_mention_a_bottle_of_beer(self):
        self.assertFalse(_sentence_mentions_item(LINE, "bottle of beer", _item_name_tokens("bottle of beer")))
        self.assertTrue(_sentence_mentions_item(LINE, "bottle of whiskey", _item_name_tokens("bottle of whiskey")))
        self.assertFalse(clerk._name_matches("bottle of whiskey", "bottle of beer"))


class ALoneRowNeedsItsHeadNamed(unittest.TestCase):
    def test_only_beer_on_record_is_no_match_for_whiskey(self):
        best, tied = clerk.best_named(LINE, [{"n": "bottle of beer"}], lambda r: r["n"])
        self.assertIsNone(best)
        self.assertEqual(tied, [])

    def test_beer_and_whiskey_on_record_picks_the_whiskey(self):
        rows = [{"n": "bottle of beer"}, {"n": "bottle of whiskey"}]
        best, _tied = clerk.best_named(LINE, rows, lambda r: r["n"])
        self.assertEqual(best, {"n": "bottle of whiskey"})

    def test_the_rusty_multimeter_still_wins_over_the_heirloom(self):
        rows = [{"n": "father's pre-war multimeter"}, {"n": "rusty multimeter"}]
        best, _tied = clerk.best_named("i offer to sell @a my rusty multimeter for thirty caps", rows, lambda r: r["n"])
        self.assertEqual(best, {"n": "rusty multimeter"})


if __name__ == "__main__":
    unittest.main()
