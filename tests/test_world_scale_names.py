"""Town names on the world chart: a larger pool, a shared letter written once, a repeat drawn again.

Twenty stems and fifteen endings gave 300 names, so a chart of a dozen cities repeated within a few
worlds and the repeat was numbered ("Ashford 2"). The pool is twice the stems and more endings, a
letter the stem and ending share at the join is written once, and a name already on the chart is
drawn again before it is numbered.
"""
from __future__ import annotations

import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import world_scale as ws  # noqa: E402


class TownNames(unittest.TestCase):
    def test_the_pools_are_larger_and_hold_no_repeats(self):
        self.assertEqual((len(ws._NAME_LEFT), len(ws._NAME_RIGHT)), (40, 25))
        self.assertEqual(len(set(ws._NAME_LEFT)), 40)
        self.assertEqual(len(set(ws._NAME_RIGHT)), 25)
        self.assertTrue(all(stem[0].isupper() and stem[1:].islower() for stem in ws._NAME_LEFT))
        self.assertTrue(all(end.islower() for end in ws._NAME_RIGHT))

    def test_a_letter_shared_at_the_join_is_written_once(self):
        self.assertEqual(ws._join_name("Caddow", "wick"), "Caddowick")
        self.assertEqual(ws._join_name("Ash", "ford"), "Ashford")
        self.assertEqual(ws._join_name("Ravel", "ley"), "Raveley")

    def test_the_draw_is_the_seeds(self):
        used: set[str] = set()
        names = [ws._place_name(random.Random(7 + i), "town", used) for i in range(0)]
        draw = random.Random(7)
        names = [ws._place_name(draw, "town", used) for _ in range(6)]
        self.assertEqual(names, ["Nethebarrow", "Pelltor", "Caddowick", "Varrickgate", "Osseryhithe", "Caddowby"])

    def test_a_repeat_is_drawn_again_before_it_is_numbered(self):
        first = ws._place_name(random.Random(7), "town", set())
        again = ws._place_name(random.Random(7), "town", {first.lower()})
        self.assertNotEqual(again, first)
        self.assertFalse(again[-1].isdigit())

    def test_a_pool_run_dry_still_numbers(self):
        used = {ws._join_name(a, b).lower() for a in ws._NAME_LEFT for b in ws._NAME_RIGHT}
        name = ws._place_name(random.Random(7), "town", used)
        self.assertTrue(name.endswith(" 2"), name)

    def test_a_metropolis_wears_its_crown(self):
        self.assertTrue(ws._place_name(random.Random(7), "metropolis", set()).endswith(" Crown"))


if __name__ == "__main__":
    unittest.main()
