"""
Stell's own playtest of 2026-12-14 (play1: installed 0.11.8 build, census and clerk on, Hermes 8B, campaign 73037763):
the text the player was shown. Rows 173-176 and 178 of docs/PLAYTEST_ISSUES.md. No model runs; the sentences are the
trace's own.

173  T3 "i introduce myself to the traveler and ask where she is heading." The story spoke as the player under her
     public name ('Hildr Skyforge, enchantress, introduces herself ...'), and the engine added her real one ('You give
     your name: Hild Sigrunarson.').
174  Setup named a woman "Hild Sigrunarson" in a Norse world.
175  T5: 'Oddny Steinarsdottir, an agent of the Honor state ops': the beat brief's must_cover held
     "Honor state ops: npc:Oddny Steinarsdottir".
176  T4: "Cyberforge Landing [[L1]] Outside Cyberforge Landing [[L3]]" from the expand pass's "Cyberforge Landing [[L3]]".
178  T7 told "i punch the bandit" in two beats; T6's consolidator put the beats out of order.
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

from app import llm, naming, narration_pipeline as np_  # noqa: E402
from app import name_registry as nr  # noqa: E402

PLAYER = {
    "name": "Hild Sigrunarson",
    "public_name": "Hildr Skyforge",
    "title": "Skyforge Enchantress",
    "sex": "female",
}
OUTSIDE = {"name": "Outside Cyberforge Landing", "code": "L3"}
PLACES = {"L1": "Cyberforge Landing", "L3": "Outside Cyberforge Landing", "I": "a traveler"}


def _census(on: bool):
    return mock.patch.dict(os.environ, {"AI_RPG_CENSUS": "on" if on else "off"})


# --- 175: an engine label reaches the story --------------------------------------------------------------------

T5_DRAFT_TEXT = (
    "The sky over the plains is a grey canvas dotted with spots of rain. You stand just outside Cyberforge Landing, "
    "a short walk from the town's gates and the hustle of its markets.\n\n"
    "The fields around you are empty, save for a single traveler who appears to be taking shelter under an awning "
    "of some sort. They seem to have caught sight of you and is now making their way over.\n\n"
    "\"Good morrow,\" they say as they approach. \"I couldn't help but notice the look of purpose on your face. "
    "Is there perhaps something I can assist with?\""
)
T5_DRAFT = {
    "narration": T5_DRAFT_TEXT,
    "npcs": [{"name": "Oddny Steinarsdottir", "role": "traveler", "attitude": "friendly",
              "location": "Outside Cyberforge Landing"}],
    "turn_summary": "You stand outside Cyberforge Landing, greeted by a traveler who offers to help.",
}
T4_DRAFT = {
    "narration": (
        "The steady fog swallows the path ahead as you walk alone, testing this world as Overlord Hild Sigrunarson. "
        "A traveler approaches from behind and passes without a word.\n\nYou hear the distant hum of Cyberforge "
        "Landing to your west, but no sign of others on this empty stretch of road."
    ),
    "npcs": [{"name": "Helga Ragnarsdottir", "role": "dock hand"}],
    "turn_summary": "The player walks alone in steady fog; a traveler passes without speaking.",
}
CONTEXT = {
    "player": PLAYER,
    "current_location": dict(OUTSIDE),
    "locations": [{"name": "Cyberforge Landing", "code": "L1"}, dict(OUTSIDE)],
}


def _briefs(draft: dict, player_input: str = "__wait_request__: kind=wait minutes=1012") -> list[dict]:
    budget = {"paragraphs": 4}
    ledger = np_.NarrationLedger(5, player_input, budget)
    return np_.build_paragraph_briefs(budget, CONTEXT, player_input, ledger, np_.ops_summary_from_turn(draft),
                                      draft=draft)


class Row175TheBeatGetsFactsNotLabels(unittest.TestCase):
    def test_t5_no_instruction_label_no_op_syntax_and_no_unfiled_person(self):
        with _census(True):
            briefs = _briefs(T5_DRAFT)
        for brief in briefs:
            for item in brief["must_cover"]:
                self.assertNotIn("Honor state ops", item)
                self.assertNotIn("npc:", item)
                self.assertNotIn("Oddny", item)
            self.assertNotIn("ops_summary", brief)
            cast = [row["name"] for row in (brief["scene_facts"].get("cast") or [])]
            self.assertNotIn("Oddny Steinarsdottir", cast, "with the census on the model never makes a person")

    def test_t4_the_summary_tail_and_an_unshown_person_are_not_beats(self):
        """'Honor state ops: npc:Helga Ragnarsdottir; a traveler passes without speaking.'"""
        with _census(False):
            briefs = _briefs(T4_DRAFT, "just testing this world as the overlord")
        for brief in briefs:
            for item in brief["must_cover"]:
                self.assertNotIn("passes without speaking", item)
                self.assertNotIn("Helga", item, "the prose never shows her: unshown_person_not_filed")

    def test_without_the_census_a_person_the_draft_shows_is_a_presence_beat(self):
        draft = dict(T5_DRAFT, narration=T5_DRAFT_TEXT + " Oddny Steinarsdottir smiles.")
        with _census(False):
            pool = [item for brief in _briefs(draft) for item in brief["must_cover"]]
        self.assertIn("NPC presence: Oddny Steinarsdottir", pool)

    def test_a_draft_event_is_handed_as_event_pressure(self):
        draft = dict(T5_DRAFT, npcs=[], events=[{"title": "Traveler's Warning"}])
        with _census(True):
            pool = [item for brief in _briefs(draft) for item in brief["must_cover"]]
        self.assertIn("Event pressure: Traveler's Warning", pool)
        self.assertFalse([item for item in pool if "event:" in item], pool)


# --- 176: a wrong place code mended into two names --------------------------------------------------------------

class Row176OneReferenceForOnePlace(unittest.TestCase):
    def test_t4_the_towns_name_with_the_roads_code_keeps_the_towns_code(self):
        text = ("The distant hum of Cyberforge Landing [[L3]] drifts to you from the west like a distant melody, "
                "but no other signs of life break through the fog's veil on this empty stretch of road.")
        out = llm._repair_prose_entity_labels(text, PLACES)
        self.assertIn("The distant hum of Cyberforge Landing [[L1]] drifts to you", out)
        self.assertNotIn("Outside", out)
        self.assertNotIn("[[L3]]", out)

    def test_the_roads_own_name_and_code_stay(self):
        text = "You stand in Outside Cyberforge Landing [[L3]] as the fog thins."
        self.assertEqual(llm._repair_prose_entity_labels(text, PLACES), text)

    def test_the_roads_name_with_the_towns_code_keeps_one_reference(self):
        text = "You stand in Outside Cyberforge Landing [[L1]] as the fog thins."
        out = llm._repair_prose_entity_labels(text, PLACES)
        self.assertEqual(out, "You stand in Outside Cyberforge Landing [[L3]] as the fog thins.")


# --- 173: the player under her public name ----------------------------------------------------------------------

T3_INPUT = (
    "i introduce myself to the traveler and ask where she is heading.\n\nResolved player references: Conversation "
    "(engine decided) - the player is talking to a traveler [[I]] (named in the player's line). Only a traveler [[I]] "
    "answers the player.; traveler = a traveler (@Ctraveler_1, I, NPC)"
)
T3_PROSE = (
    "You approach a traveler, a tall woman with windswept hair and an air of purpose. She has the look of someone "
    "who knows where they're going. \"Good morning,\" she greets you, her voice rich and strong. \"I'm Embla. "
    "Heading for Cyberforge Landing.\"\n\n"
    "As you step up beside her, the early morning sun casts a warm glow on your faces. The gentle breeze carries the "
    "distant sound of machinery from the nearby cyberforge. You exchange nods of acknowledgment before Hildr "
    "Skyforge, enchantress, introduces herself with a warm smile. \"I'm Hildr Skyforge, enchantress,\" she says.\n\n"
    "Embla turns to you with an inquisitive tilt of her head, her eyes narrowing slightly as she studies you. \"An "
    "enchantress? That's quite a title. What brings an enchantress like yourself out here so early in the morning?\" "
    "Hildr takes a moment to consider her response, glancing around at the surrounding landscape before replying "
    "with a soft chuckle."
)
T3_CONTEXT = {
    "player": PLAYER,
    "current_location": dict(OUTSIDE, npcs=[{"name": "a traveler", "code": "I", "role": "traveler"}]),
    "locations": [{"name": "Cyberforge Landing", "code": "L1"}, dict(OUTSIDE)],
}


def _turn(text: str) -> dict:
    return {"narration": text, "narration_segments": [{"text": p} for p in text.split("\n\n")]}


class Row173WhoseWordsAndActs(unittest.TestCase):
    def test_t3_sentences_with_the_public_name_as_subject_become_you(self):
        out = llm._player_name_tags_to_you(_turn(T3_PROSE), T3_INPUT, T3_CONTEXT, "test", [])
        text = out["narration"]
        self.assertIn("You exchange nods of acknowledgment before you introduce yourself with a warm smile.", text)
        self.assertIn("\"I'm Hildr Skyforge, enchantress,\" you say.", text)
        self.assertIn("You take a moment to consider your response", text)
        self.assertNotIn("Hildr takes", text)
        self.assertNotIn("introduces herself", text)
        # Embla's own lines are hers.
        self.assertIn("\"Good morning,\" she greets you", text)

    def test_t3_the_invented_introduction_line_goes_like_any_unasked_you_say(self):
        out = llm._drop_player_overreach(_turn(T3_PROSE), T3_INPUT, "test", [], T3_CONTEXT)
        text = out["narration"]
        self.assertNotIn("I'm Hildr Skyforge", text)
        self.assertIn("\"I'm Embla.", text)

    def test_the_title_and_real_name_are_the_player_too(self):
        names = llm._player_tag_names(T3_CONTEXT)
        for name in ("Hild Sigrunarson", "Hild", "Hildr Skyforge", "Hildr", "Skyforge Enchantress"):
            self.assertIn(name, names)
        text, changed = np_.player_name_subjects_to_you(
            "The Skyforge Enchantress lifts her lantern. Hild Sigrunarson steps closer.", names, "she")
        self.assertEqual(text, "You lift your lantern. You step closer.")
        self.assertEqual(len(changed), 2)

    def test_someone_elses_name_and_speech_are_left(self):
        names = llm._player_tag_names(T3_CONTEXT)
        text = "Embla takes a moment to consider her response. \"I'm Embla,\" she says."
        self.assertEqual(np_.player_name_subjects_to_you(text, names, "she")[0], text)


T3_SELF = {"asked": True, "kind": "self", "subject": "self", "name": "Hildr Skyforge", "source": "player",
           "also": ["Hild Sigrunarson", "Hildr Skyforge"], "player_line": "i introduce myself to the traveler"}


class Row173TheNameTheEngineGives(unittest.TestCase):
    def test_a_name_the_player_goes_by_in_the_prose_gets_no_second_name(self):
        for prose in ('You nod. "I\'m Hildr Skyforge, enchantress," you say.', '"I\'m Hild," you say.',
                      "You introduce yourself in turn - Hildr Skyforge, enchantress."):
            self.assertEqual(naming.enforce_named_answer(prose, T3_SELF), (prose, False))
        real = dict(T3_SELF, name="Hild Sigrunarson")
        prose = 'You nod. "I\'m Hildr Skyforge," you say.'
        self.assertEqual(naming.enforce_named_answer(prose, real), (prose, False),
                         "the public name in the prose is not answered with the real one beside it")

    def test_another_name_given_by_you_is_mended_in_its_sentence(self):
        fixed, repaired = naming.enforce_named_answer('You nod. "I\'m Brenna Vale," you say.', T3_SELF)
        self.assertTrue(repaired)
        self.assertEqual(fixed, 'You nod. "I\'m Hildr Skyforge," you say.')
        self.assertNotIn("You give your name", fixed)

    def test_a_name_the_player_typed_is_theirs(self):
        resolved = dict(T3_SELF, player_line='i introduce myself as Brenna Vale')
        fixed, _ = naming.enforce_named_answer('"I\'m Brenna Vale," you say.', resolved)
        self.assertIn("Brenna Vale", fixed)

    def test_no_name_in_the_prose_gets_the_engines_line(self):
        prose = "You exchange nods of acknowledgment before you introduce yourself with a warm smile."
        fixed, repaired = naming.enforce_named_answer(prose, T3_SELF)
        self.assertTrue(repaired)
        self.assertTrue(fixed.endswith("You give your name: Hildr Skyforge."))

    def test_the_name_resolved_for_an_introduction_is_the_public_name(self):
        from tools.playtest_setup_presets import isolated_data_env

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.dict(os.environ, {**isolated_data_env(tmp), "AI_RPG_CENSUS": "off"}):
                from app import world

                resolved = world.resolve_turn_naming({"player": PLAYER, "pacing": {"turn": 3}}, T3_INPUT)
        self.assertEqual(resolved["kind"], "self")
        self.assertEqual(resolved["name"], "Hildr Skyforge")
        self.assertIn("Hild Sigrunarson", resolved["also"])


# --- 174: the setup's name and the registry's sex-marked second name --------------------------------------------

class Row174SecondNameBySex(unittest.TestCase):
    def test_norse_registry_marks_the_second_name(self):
        reg = nr.registry("norse")
        self.assertEqual(nr.second_name_for_sex(reg, "Hild Sigrunarson", "female"), "Hild Sigrunardottir")
        self.assertEqual(nr.second_name_for_sex(reg, "Gudfinna Saemundsdottir", "female"), "Gudfinna Saemundsdottir")
        self.assertEqual(nr.second_name_for_sex(reg, "Asbjorn Thorgrimsson", "male"), "Asbjorn Thorgrimsson")
        self.assertEqual(nr.second_name_for_sex(reg, "Unn Gunnarsdottir", "male"), "Unn Gunnarsson")

    def test_a_family_name_culture_is_left_alone(self):
        reg = nr.registry("english_early_modern")
        self.assertEqual(nr.second_name_for_sex(reg, "Mara Ellison", "female"), "Mara Ellison")

    def test_the_setup_roll_follows_the_worlds_registry(self):
        setup = {
            "world_style": "medieval fantasy with cyberpunk elements",
            "custom_style": ("In the land of Midgard, technology and magic are entwined. Vikings and warriors clad in "
                             "cybernetic enhancements dominate the battlefield."),
            "world_races": "human",
            "player_sex": "female",
        }
        with mock.patch.object(llm, "recent_player_names", return_value=[]):
            out = llm._cohere_identity_fields(setup, {"player_name": "Hild Sigrunarson"}, set())
        self.assertEqual(out["player_name"], "Hild Sigrunardottir")
        with mock.patch.object(llm, "recent_player_names", return_value=[]):
            locked = llm._cohere_identity_fields(setup, {"player_name": "Hild Sigrunarson"}, {"player_name"})
        self.assertEqual(locked["player_name"], "Hild Sigrunarson", "a locked (typed) name is the player's")


# --- 178: one moment told twice, or out of order ----------------------------------------------------------------

T6_BEATS = [
    "As you ponder the traveler's warning, the sound of hoofbeats once again fills your ears. This time, however, the "
    "rhythm is erratic and there are multiple horses - too many for a lone traveler.",
    "As you continue down the path, your ears perk up at the sound of hoofbeats. A traveler in worn leather armor "
    "comes into view, leading a weary horse. \"Bandits have been bold today,\" they call out as they approach.",
    "The traveler shifts, clearly uncomfortable with the delay. \"Thank you for your warning,\" you say, \"I will be "
    "careful on this path.\" The traveler nods, urges their horse onward, and soon disappears down the road.",
    "Leaving the worn path behind, you stride determinedly towards the crumbling ruins that loom in the distance. "
    "The traveler's warning weighs heavily on your mind.",
]
T7_PUNCH_1 = ("You punch the bandit square in the jaw, sending them staggering backwards into a heap on the ground. "
              "But for now, the robber is down, out cold and no longer a threat.")
T7_ROAD = ("The sun beats down on the empty road ahead, stretching towards Cyberforge Landing in the north. You've made "
           "good time so far, but the remaining journey looks long - about 8 km or two hours on foot.")
T7_PUNCH_2 = ("You throw a powerful punch towards the bandit's face, catching them off guard. Your fist connects "
              "solidly with their jaw, sending them stumbling backwards into the overgrown brush near the ruined tower.")
T7_FRESH = ("The two travelers keep their distance by the tower wall, watching the fallen man and the sword lying in "
            "the grass beside him.")

# Three beats ("rich" detail), the consolidator off: what the beats write is what is kept.
T7_CONTEXT = {"current_location": {"name": "Ruined Tower", "code": "L4"}, "narration_detail": "rich"}


class Row178BeatOrderAndTheActTold(unittest.TestCase):
    def test_t6_the_consolidators_reorder_is_put_back(self):
        returned = [T6_BEATS[0], T6_BEATS[3], T6_BEATS[1], T6_BEATS[2]]
        kept, moved = np_.keep_beat_order(T6_BEATS, returned)
        self.assertTrue(moved)
        self.assertEqual(kept, T6_BEATS)
        same, moved = np_.keep_beat_order(T6_BEATS, list(T6_BEATS))
        self.assertFalse(moved)

    def test_t7_the_turns_act_is_read_and_found_in_both_tellings(self):
        act = np_.typed_act("i punch the bandit")
        self.assertEqual(act["verb"], "punch")
        self.assertTrue(np_.act_told_in(T7_PUNCH_1, act))
        self.assertTrue(np_.act_told_in(T7_PUNCH_2, act))
        self.assertFalse(np_.act_told_in(T7_ROAD, act))
        self.assertFalse(np_.act_told_in("The bandit reels from your punch.", act))
        self.assertIsNone(np_.typed_act("i walk to the ruins"), "going is told beat after beat")

    def test_t7_a_later_beat_is_told_the_act_is_done_and_a_retelling_beat_is_rewritten(self):
        seen: list[dict] = []
        writes = iter([T7_PUNCH_1, T7_ROAD, T7_PUNCH_2, T7_FRESH, T7_FRESH])

        def writer(brief, previous, ledger):
            seen.append(dict(brief))
            return next(writes)

        with tempfile.TemporaryDirectory() as tmp:
            out = np_.run_narration_pipeline(
                T7_CONTEXT, "i punch the bandit", writer=writer, ledger_path=Path(tmp) / "ledger.json",
            )
        text = out["narration"]
        self.assertEqual(text.count("punch"), 1, text)
        self.assertIn(T7_FRESH, text)
        later = [b for b in seen if b["beat_index"] > 1]
        self.assertTrue(later)
        for brief in later:
            self.assertIn("reply_status", brief)
            self.assertFalse([c for c in brief["must_cover"] if c.startswith("Respond to player intent")])

    def test_t7_a_beat_that_keeps_retelling_is_dropped(self):
        writes = iter([T7_PUNCH_1, T7_PUNCH_2, T7_PUNCH_2, T7_ROAD])

        def writer(brief, previous, ledger):
            return next(writes, T7_ROAD)

        with tempfile.TemporaryDirectory() as tmp:
            out = np_.run_narration_pipeline(
                T7_CONTEXT, "i punch the bandit", writer=writer, ledger_path=Path(tmp) / "ledger.json",
            )
        self.assertNotIn("powerful punch", out["narration"])
        self.assertIn("You punch the bandit", out["narration"])


if __name__ == "__main__":
    unittest.main()
