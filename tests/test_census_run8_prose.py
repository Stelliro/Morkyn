"""Census run 8 (2026-12-05, Hermes 8B): the prose-side faults, from the recorded turns.

S3: an alias swap rewrote a shop's name. S4: a locked person's pronouns were missed across a paragraph break and in
speech beside an "I'll". Pure functions; no game, no model.
"""
from __future__ import annotations

import unittest

from app import census_play, name_repair, prose_state


class VenueWordsAreNeverSwapped(unittest.TestCase):
    def test_s3_the_forge_keeps_its_name_when_an_alias_shares_its_word(self):
        """T12-T13: "Brida Hazelrigg" (the model's name for a figure) was bound to Leofgyth Lindley and the alias
        swapped its family form inside "You glance over at Hazelrigg's smithy a minute's walk southwest.", the forge the
        census names "Hazelrigg's Forge". A word of a place's name on record is not swapped on its own."""
        text = "You glance over at Hazelrigg's smithy a minute's walk southwest. Brida Hazelrigg waves."
        person = {"name": "Leofgyth Lindley", "code": "J"}
        words = name_repair.venue_words(["Hazelrigg's Forge", "Cropper's Bakery"])
        self.assertIn("hazelrigg", words)
        out, count = name_repair._swap(text, "Brida Hazelrigg", person, [], [], place_words=words)
        self.assertIn("Hazelrigg's smithy", out)
        self.assertIn("Leofgyth Lindley [[J]] waves", out, "the full alias is still swapped")
        self.assertEqual(count, 1)
        bare, _ = name_repair._swap("Later Hazelrigg nods.", "Brida Hazelrigg", person, [], [], place_words=words)
        self.assertIn("Leofgyth Lindley", bare, "the bare word used as a person is still the alias's")
        before, _ = name_repair._swap(text, "Brida Hazelrigg", person, [], [])
        self.assertNotIn("Hazelrigg's smithy", before, "without the guard the shop's word went (the fault)")

    def test_s3_a_bare_full_name_with_another_family_is_another_person(self):
        """T12: "Brida Hazelrigg", named and nothing more, was recalled by the first name alone as the Brida remembered
        here with another family name (rule memory, score 4)."""
        self.assertTrue(census_play._family_differs("Brida Hazelrigg", "Brida Radley"))
        self.assertFalse(census_play._family_differs("Brida Hazelrigg", "Brida"))
        self.assertFalse(census_play._family_differs("Brida Radley", "brida radley"))


def _locked(name: str, key: str, role: str = "") -> dict:
    return {"names": [name, name.split()[0]], "key": key, "census": True, "role": role}


class LockedPronounRuns(unittest.TestCase):
    def test_s4_a_paragraph_naming_nobody_carries_the_one_locked_person(self):
        """T8: Leofgyth Lindley (census: she) talks of the baker; the next paragraph, naming nobody, has
        '"Let's see... Five years this past spring," he muses.' The sentence pass dropped its focus at the break."""
        text = ('"Ah, the baker Amabilia," Leofgyth says. "She makes the best loaves in Thornhallow."\n\n'
                '"How long has she been at it?" you ask.\n\n'
                '"Let\'s see... Five years this past spring," he muses. "She started just after the Great Frost."\n\n'
                'Leofgyth falls silent, lost in his own thoughts for a moment.')
        out, fixes = prose_state.repair_pinned_pronouns(
            text, [_locked("Leofgyth Lindley", "she", "scrivener"), _locked("Amabilia Draper", "she", "baker")],
            not_people=["Thornhallow", "Cropper's Bakery"])
        self.assertIn('she muses', out)
        self.assertIn("lost in her own thoughts", out)
        self.assertIn('"How long has she been at it?" you ask.', out)
        self.assertTrue(any(f.get("where") == "run" for f in fixes), fixes)

    def test_s4_the_keeper_greets_in_the_next_paragraph(self):
        """T15: "... behind which Orenge Bouchard stands wiping a tankard. He looks up as you approach." then a new
        paragraph '"Evening," he greets, not quite meeting your eyes.' (Orenge, census: she)."""
        text = ("You enter the dim interior of the tavern. A large wooden bar stretches across one end, behind which "
                "Orenge Bouchard stands wiping a tankard. He looks up as you approach.\n\n"
                '"Evening," he greets, not quite meeting your eyes. "What can I do for you?"')
        out, _ = prose_state.repair_pinned_pronouns(text, [_locked("Orenge Bouchard", "she", "innkeeper")])
        self.assertIn("She looks up", out)
        self.assertIn('"Evening," she greets', out)

    def test_s4_speech_about_the_person_beside_an_i_contraction(self):
        """T10: Efa on Leofgyth (census: she): "Leofgyth's no friend to me or mine, I'll tell you that much. He's a
        scrivener from Sadler's Scribe but he owes money all over town." The "I'll" counted as a stranger's name."""
        text = ('Efa narrows her eyes. "Leofgyth\'s no friend to me or mine, I\'ll tell you that much. He\'s a '
                'scrivener from Sadler\'s Scribe but he owes money all over town." She shakes her head.')
        out, _ = prose_state.repair_pinned_pronouns(
            text, [_locked("Efa Knight", "she", "smith"), _locked("Leofgyth Lindley", "she", "scrivener")],
            not_people=["Sadler's Scribe"])
        self.assertIn("She's a scrivener", out)
        self.assertIn("but she owes money", out)

    def test_s4_a_second_person_in_the_run_stops_it(self):
        """A paragraph naming another person, or a person noun, is not carried: the he may be theirs."""
        text = ("Orenge Bouchard wipes a tankard.\n\n"
                "A man at the bar coughs and he orders another.")
        out, _ = prose_state.repair_pinned_pronouns(text, [_locked("Orenge Bouchard", "she", "innkeeper")])
        self.assertIn("he orders another", out)


if __name__ == "__main__":
    unittest.main()
