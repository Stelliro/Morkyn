"""A take by the player is not a loss of the player's item (playtest #138, 7B run 3 T34)."""
from __future__ import annotations

import unittest

from app.world import _loss_shown


class PlayerTakesTests(unittest.TestCase):
    def test_the_player_taking_is_no_loss(self):
        self.assertFalse(_loss_shown("brass tide-reckoner", "You take the brass tide-reckoner from Hargrave."))
        self.assertFalse(_loss_shown("lantern", "You carefully take the lantern off its hook."))
        self.assertFalse(_loss_shown("map", "I took the map from the table."))

    def test_someone_else_taking_is_still_a_loss(self):
        self.assertTrue(_loss_shown("brass tide-reckoner", "Hargrave takes the brass tide-reckoner from your hand."))
        self.assertTrue(_loss_shown("lantern", "The guard took your lantern."))

    def test_other_losses_in_the_same_sentence_still_count(self):
        self.assertTrue(_loss_shown("lantern", "You take the coin and give the lantern to Mira."))


if __name__ == "__main__":
    unittest.main()
