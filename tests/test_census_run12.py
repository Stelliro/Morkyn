"""
The twelfth census live run (2026-12-06, Hermes 8B, the run 11 map, Thornhallow, 20 turns): N1-N4.

N1 "I wait until the tavern opens, then go in." (T12) was handed the street's people: the clock moved after the walk's
end was read, so the walk stopped at a closed door and the baker and the rag seller were told inside the tavern. N2
"I'll take the room for two silver." (T14) paid nothing: a room taken at a sum was no act the clerk read. N3 a known
person under another given name: T1 the engine itself renamed "Efa" (a census name in no example pool) to a drawn
"Nesta"; T18 the baker as "Lucette Cropper", and the story's greeting for the player was cut. N4 a met woman's "him"
in the next quote after her name. No model runs: the drafts are fakes.
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _units() -> int:
    from app import currency, purse
    from app.db import connect

    with connect().closing() as conn:
        return purse.purse_units(conn, currency.active_set(conn))


def _last_prose() -> str:
    return str(S._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"])


def _into_the_tavern(notes: list | None = None, seen: dict | None = None) -> None:
    """T11-T12: to the tavern's shut door at nine, then the wait and the entry in one line."""
    S._set_clock(9 * 60)
    S._opening()
    S._set_clock(9 * 60)
    S._play("I walk to the Red Thimble Tavern and ask the keeper's name.", "You walk to the tavern. It is shut.")
    S._play("I wait until the tavern opens, then go in.", "You wait until it opens, then step inside.", seen)


class N1TheWaitThenTheDoor(unittest.TestCase):
    def test_the_wait_is_spent_before_the_people_are_read_and_the_taverns_own_are_handed(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            seen: dict = {}
            _into_the_tavern(notes, seen)
        self.assertEqual(S._here()["name"], "Red Thimble Tavern")
        handed = S._handed(seen)
        self.assertTrue(handed, "the tavern's people are handed")
        for p in handed:
            self.assertTrue(p.get("works_at") == "Red Thimble Tavern" or p.get("works_here") or p.get("doing") == "with you",
                            p)
        names = [p["name"] for p in handed]
        for street in ("Amabilia Draper", "Marjorie Stafford", "Efa Knight"):
            self.assertNotIn(street, names)
        self.assertTrue([n for n in notes if n[:2] == ("time", "waited_before_seating")], notes)
        ends = [n[2] for n in notes if n[:2] == ("census", "walk_end_handed")]
        self.assertTrue(ends and ends[-1]["spot"].endswith("p" + S._here()["plot_id"].rsplit(".", 1)[-1]), ends)
        minute = int(S._scalar("SELECT value FROM pacing WHERE key = 'world_minute'"))
        self.assertTrue(660 <= minute <= 670, f"the wait is spent once: {minute}")


class N2TheRoomAtTheKeepersPrice(unittest.TestCase):
    def test_a_room_taken_at_a_sum_is_a_payment_to_the_one_spoken_to(self):
        from app import clerk_read, currency

        cset = currency.theme_set(currency.DEFAULT_SET)
        keeper = [{"code": "R", "name": "Arnulf Brereton", "role": "tavern keeper"}]
        for line in ("I'll take the room for two silver.", "I buy a bed for the night for 2 silver.",
                     "I take a room for the night at two silver."):
            report: dict = {}
            got = clerk_read.requests_from_line(line, inventory_rows=[], people_here=keeper, purse_units=115000,
                                                cset=cset, ask=lambda *a: "Yes.", report=report, addressed="R")
            self.assertEqual([(r["act"], r["other"], r["amount"], r["item"]) for r in got], [("pay", "R", 200, None)],
                             (line, report))
        report = {}
        self.assertEqual(clerk_read.requests_from_line(
            "I'll take the room.", inventory_rows=[], people_here=keeper, purse_units=115000, cset=cset,
            ask=lambda *a: "Yes.", report=report, addressed="R"), [], "no sum stated: nothing is paid")

    def test_the_room_is_paid_to_the_keeper_and_nothing_is_filed_as_an_item(self):
        from app import clerk_read

        S._base_game()
        with S._census_on(), S._notes() as notes:
            _into_the_tavern()
            S._play("I ask the keeper how much a room for the night costs.",
                    "The keeper raises an eyebrow. \"Two silver coins,\" he says.")
            before = _units()
            previous = clerk_read.ASK_OVERRIDE[0]
            clerk_read.ASK_OVERRIDE[0] = lambda *a: "Yes."
            try:
                with mock.patch.dict(os.environ, {"AI_RPG_CLERK": "on"}):
                    S._play("I'll take the room for two silver.",
                            "The keeper nods. \"Two silver gets you a room.\" He slides a key across the bar.")
            finally:
                clerk_read.ASK_OVERRIDE[0] = previous
        self.assertEqual(_units(), before - 200)
        keeper = S._rows("SELECT name FROM npcs WHERE id = (SELECT keeper_npc_id FROM locations WHERE id = ?)",
                         int(S._here()["id"]))
        applied = [n[2] for n in notes if n[:2] == ("clerk", "clerk_applied")]
        self.assertTrue(applied and applied[-1]["request"]["act"] == "pay", applied)
        trade = S._rows("SELECT content FROM journal WHERE kind = 'trade' ORDER BY id DESC LIMIT 1")
        self.assertTrue(trade and trade[0]["content"].startswith("Paid 2 silver to "), trade)
        if keeper:
            self.assertIn(keeper[0]["name"], trade[0]["content"])
        self.assertFalse(S._rows("SELECT name FROM inventory WHERE name LIKE '%room%'"))


T1_DRAFT = ("At the anvil stands Efa Knight, a woman in her forties with calloused hands and a sweat-stained apron.\n\n"
            "\"Efa,\" you greet her politely. \"I'm Wren Ashcombe. May I ask your name?\"\n\n"
            "Efa turns from her work and gives you a nod. \"That's Efa Knight to you, traveler.\"")

T18_DRAFT = ("You enter Cropper's Bakery, the scent of freshly baked bread and pastries hitting you. Lucette Cropper looks "
             "up from her work, a pleasant expression on her round, flour-dusted visage.\n\n"
             "\"Ah, good morning,\" she greets warmly. \"Come in, come in. Can I interest you in one of my famous "
             "loaves?\"\n\n"
             "You smile. \"Morning, Lucette. Just passing through but thought I'd say hello.\"\n\n"
             "Lucette's smile widens. \"Always a pleasure to see a familiar visage in Thornhallow. How have you been?\"")


class N3AKnownPersonsOwnName(unittest.TestCase):
    def test_a_persons_own_given_name_is_never_renamed_as_a_non_person_label(self):
        """T1: NPC_NEW "Efa" for the smith Efa Knight [[B]]; the name check read the three letters as a code, drew
        "Nesta" and rewrote every "Efa" in the prose."""
        from app import llm

        context = {"npcs": [{"code": "B", "name": "Efa Knight"}]}
        result = {"narration": T1_DRAFT, "narration_segments": [{"label": "scene", "text": T1_DRAFT}],
                  "npcs": [{"name": "Efa", "role": "smith", "code": ""}], "self_check": {"corrections_made": []}}
        out = llm._repair_entity_names_in_turn(result, context)
        self.assertEqual(out["npcs"][0]["name"], "Efa")
        self.assertIn("\"That's Efa Knight to you, traveler.\"", out["narration"])
        self.assertIn("\"Efa,\" you greet her politely.", out["narration"])
        self.assertNotIn("Replaced non-person labels", " ".join(out["self_check"]["corrections_made"]))
        self.assertTrue(llm._person_on_record("Efa", {"B": "Efa Knight"}))
        self.assertFalse(llm._person_on_record("Efa", {"L2": "Efa's Forge"}))

    def test_another_given_name_on_the_bakery_name_is_the_baker_and_nothing_is_cut(self):
        """T18 "I walk back to the bakery and greet the people there by name.": "Lucette Cropper" in Cropper's
        Bakery, two sentences cut on the 8B's "0", one of them the greeting the story wrote for the player."""
        from app import name_repair

        S._base_game()
        previous = name_repair.set_pick_ask(lambda *a: "0")
        try:
            with S._census_on(), S._notes() as notes:
                S._set_clock(11 * 60 + 30)
                S._opening()
                S._set_clock(11 * 60 + 30)
                with mock.patch.object(name_repair, "model_wrote", return_value=True):
                    S._play("I walk back to the bakery and greet the people there by name.", T18_DRAFT)
        finally:
            name_repair.set_pick_ask(previous)
        self.assertEqual(S._here()["name"], "Cropper's Bakery")
        text = _last_prose()
        # Stell, 2026-12-15 (the narrator is handed what can be seen of a stranger; the name comes out when she
        # gives it): the baker is a stranger here, so the engine no longer writes her real name over the story's
        # "Lucette Cropper" (that would tell it for her). It is left as written, nothing is learned, and still
        # nothing is cut.
        self.assertIn("Lucette Cropper looks up", text)
        self.assertNotIn("Amabilia Draper", text)
        self.assertIn("Just passing through but thought I'd say hello.", text)
        self.assertIn("smile widens", text)
        self.assertFalse([n for n in notes if n[:2] == ("name_repair", "cut")], notes)
        self.assertFalse([n for n in notes if n[:2] == ("name_repair", "wrong_given_swapped")], notes)
        unbound = [n[2] for n in notes if n[:2] == ("census", "invented_name_unbound")]
        self.assertTrue(unbound and unbound[0]["path"] == "wrong_given_swapped", unbound)
        baker = S._rows("SELECT cast_id FROM npcs WHERE name = 'Amabilia Draper'")[0]
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            self.assertNotIn(baker["cast_id"], census_play.load_state(conn).get("known") or [])

    def test_another_given_name_on_her_own_family_name_is_hers(self):
        """T1 as the run's prose had it: "That's Nesta Knight to you" from Efa Knight, the one the player spoke to."""
        from app import name_repair

        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 5)
            S._opening()
            S._set_clock(8 * 60 + 5)
            with mock.patch.object(name_repair, "model_wrote", return_value=True), \
                    mock.patch.object(name_repair, "_ASK_OVERRIDE", [lambda *a: "0"]):
                S._play("I walk to Hazelrigg's Forge, greet the smith and ask her name.",
                        T1_DRAFT.replace("stands Efa Knight", "stands Nesta Knight").replace(
                            "\"That's Efa Knight", "\"That's Nesta Knight"))
        text = _last_prose()
        self.assertNotIn("Nesta", text)
        self.assertIn("That's Efa", text)
        self.assertTrue([n for n in notes if n[:2] == ("name_repair", "wrong_given_swapped")], notes)

    def test_kin_of_that_family_is_someone_else(self):
        from app import name_repair

        self.assertTrue(name_repair._KIN_RE.search("\"My father, Hywel Knight, founded this forge.\""))

    def test_the_players_words_the_story_wrote_lose_a_strange_address_and_are_never_cut(self):
        from app import name_repair
        from app.interpreter import units

        text = ("Lucette's smile widens.\n\nYou smile. \"Morning, Lucette. Just passing through but thought I'd say "
                "hello.\"\n\n\"Lucette, how are you?\" you ask.")
        spans = units(text)
        at = [i for i, (_a, _b, s) in enumerate(spans) if s.lstrip().startswith("\"Morning")][0]
        self.assertTrue(name_repair.narrated_player_speech(spans, at, text))
        self.assertFalse(name_repair.narrated_player_speech(spans, 0, text))
        asked = [i for i, (_a, _b, s) in enumerate(spans) if "how are you" in s][0]
        self.assertTrue(name_repair.narrated_player_speech(spans, asked, text))
        self.assertEqual(name_repair.drop_address(spans[at][2], "Lucette"),
                         "\"Morning. Just passing through but thought I'd say hello.\"")
        self.assertEqual(name_repair.drop_address("\"Lucette, how are you?\" you ask.", "Lucette"),
                         "\"How are you?\" you ask.")
        self.assertIsNone(name_repair.drop_address("\"I saw Lucette at the well,\" you say.", "Lucette"))


T8 = ("You are speaking with Ernest Trinder [[E]], who is standing beside you at the door of Cropper's Bakery [[L3]]. "
      "He looks up from his water barrel to greet you.\n"
      "\"I'm not sure what I could tell you about Hild Slatehelm,\" he says. \"I've seen him around, but we're not close "
      "acquaintances. Just passing through Thornhallow myself.\"\n"
      "He pauses for a moment, considering your question further.")


class N4HerPronounInTheNextQuote(unittest.TestCase):
    CAST = [{"names": ["Hild Slatehelm", "Hild"], "key": "she", "census": True, "role": "water carrier"},
            {"names": ["Ernest Trinder", "Ernest"], "key": "he", "census": True, "role": "drover"}]

    def test_the_next_quote_after_a_bare_tag_is_still_about_her(self):
        from app import prose_state

        fixed, fixes = prose_state.repair_pinned_pronouns(T8, self.CAST)
        self.assertIn("\"I've seen her around, but we're not close acquaintances.", fixed)
        self.assertIn("\" he says.", fixed, "the speaker's own tag is his")
        self.assertIn("He looks up from his water barrel", fixed)
        self.assertEqual([f["where"] for f in fixes], ["speech_next"], fixes)

    def test_a_tag_of_the_player_or_another_person_named_is_left(self):
        from app import prose_state

        other = T8.replace("\"I've seen him around", "\"Ernest has seen him around")
        fixed, _fixes = prose_state.repair_pinned_pronouns(other, self.CAST)
        self.assertIn("seen him around", fixed)
        yours = T8.replace("\" he says. \"", "\" you say. \"")
        fixed, _fixes = prose_state.repair_pinned_pronouns(yours, self.CAST)
        self.assertIn("seen him around", fixed)


if __name__ == "__main__":
    unittest.main()
