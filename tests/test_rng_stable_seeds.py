"""A seed rolls the same dice in every process and every build, and different parts never share one.

A rewind regenerates a turn from its stored seed; the seed derivation must not
drift between releases, or a reloaded save rolls different dice than it did.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.rng import rng_for, seed_from  # noqa: E402


class SeedsDoNotDrift(unittest.TestCase):
    def test_seed_from_is_fixed(self):
        self.assertEqual(seed_from(7, 0, "attack", ""), 1837820509234197225)

    def test_a_turn_rolls_the_same_dice(self):
        rng = rng_for("attack", turn=3, seed=7)
        self.assertEqual([rng.randint(1, 20) for _ in range(6)], [15, 4, 17, 20, 10, 12])


class PartsNeverRunTogether(unittest.TestCase):
    def test_a_bar_inside_a_part_is_not_a_split(self):
        # Joined plainly, both of these were the text "a|b|c" and one seed.
        self.assertNotEqual(seed_from("a|b", "c"), seed_from("a", "b|c"))
        self.assertNotEqual(seed_from("a", "b"), seed_from("a|b"))

    def test_an_empty_part_still_counts(self):
        self.assertNotEqual(seed_from("a", ""), seed_from("a"))


if __name__ == "__main__":
    unittest.main()
