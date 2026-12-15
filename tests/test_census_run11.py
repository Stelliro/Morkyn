"""
The eleventh census live run (2026-12-06, Hermes 8B, forest_march map seed 4242, Thornhallow, 20 turns): M1-M6.

M1a "I count my coins." (T6, T20): the purse was handed as a fact and the story gave no number. M1b the pick of who
answers was handed and not written (T12 a carter picked for "the next stall", T18 an outsider made for "the patron at
the next table"). M2 the tavern keeper's pronoun flipped from T15 on. M3 the engine's outsider "Wilmot Tolley" was
made a woman while the prose showed a man. M4 people met stayed "at your side" after the walk to the market. M5 the
walk to the Copper Market (it did move the player: the findings quoted T9's prose). M6 a nickname in a self-introduction
cut the sentence. No model runs: the drafts are fakes.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _facts(seen: dict) -> list[str]:
    from app.turn_dsl import facts_to_keep

    return facts_to_keep(seen["context"])


def _units() -> int:
    from app import currency, purse
    from app.db import connect

    with connect().closing() as conn:
        return purse.purse_units(conn, currency.active_set(conn))


def _last_prose() -> str:
    return str(S._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"])


class M2TheKeepersSex(unittest.TestCase):
    """T15 "I wait outside until the tavern opens at eleven, then go in and ask the keeper his name.": the draft had
    "a man in his forties" answer as "I'm Orabel Gilchrist" (a woman's name from cast_options) with NPC_NEW
    "Orabel Gilchrist" ROLE tapster. The op's name was swapped for a drawn "Percival" (bound to the server Fernando
    Lyle), and the prose's "Orabel Gilchrist", now on no op, was filed as a second person of no known sex and bound to
    the keeper Orenge Bouchard, a woman (census sex female); the prose read "I'm Orenge Bouchard [[X]]" beside "He
    gestures", and the pronoun repair pulled he to she for five turns (9 fixes)."""

    T15 = ("You loiter in the shadows beside Fowler and Daughters, awaiting the moment when you can slip inside to warm "
           "yourself by the hearth. At precisely 11:00 AM, the heavy wooden doors creak slowly inward, revealing a "
           "darkened interior lit only by sconces glowing with candlelight. You step up to the bar where a man in his "
           "forties awaits your query.\n\n\"Ah, we were just about to -,\" he begins before catching sight of you and "
           "pausing. His expression is one of mild surprise as he sizes you up. \"Can I help you with something?\"\n\n"
           "You clear your throat. \"My name is Wren Ashcombe, hedge-mage's apprentice. And yours?\"\n\n"
           "The tapster considers this for a moment before replying with an air of cautious respect. \"I'm Orabel "
           "Gilchrist. Welcome to Fowler and Daughters.\" He gestures to the bar behind him.")

    def test_the_speaker_of_a_self_introduction_is_read_after_the_quote(self):
        from app import census_play

        flat = census_play._flat(self.T15)
        self.assertEqual(census_play._prose_sex(flat, ["Orabel Gilchrist", "Orabel"]), "male")

    def test_the_man_who_says_the_name_is_bound_as_a_man_and_no_woman_wears_his_words(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(10 * 60 + 58)
            S._opening()
            S._set_clock(11 * 60)
            S._play("I wait outside until the tavern opens at eleven, then go in and ask the keeper his name.",
                    self.T15, npcs=[{"name": "Orabel Gilchrist", "role": "tapster", "location": "here"}])
        binds = [n[2] for n in notes if n[:2] == ("census", "figure_bound")]
        self.assertTrue(binds, [n for n in notes if n[0] in ("census", "npc")])
        for bind in binds:
            if bind.get("person_sex"):
                self.assertEqual(bind["person_sex"], "male", bind)
        self.assertFalse([n for n in notes if n[:2] == ("npc", "name_fits_the_sex_shown") and n[2].get("drawn")],
                         "the prose's name is kept for the binder, no drawn name beside it")
        # Stell, 2026-12-15 (the narrator is handed what can be seen of a stranger, the name comes out when they
        # give it): the man the binder bound is a stranger, his introduction carries no code and more than one
        # stranger is in view, so the engine cannot tell it is him. His real name is not written in for him; the
        # story's "Orabel" is left as written, nothing is learned, and no one is renamed or made "Orabel".
        text = _last_prose()
        self.assertIn("I'm Orabel Gilchrist.", text)
        self.assertTrue([n for n in notes if n[:2] == ("census", "invented_name_unbound")
                         and n[2].get("was") == "Orabel Gilchrist"], notes)
        self.assertFalse(S._rows("SELECT id FROM npcs WHERE name LIKE '%Orabel%'"))
        for bind in binds:
            row = S._rows("SELECT name, pronouns, cast_id FROM npcs WHERE name = ?", bind.get("person"))
            if row and row[0]["cast_id"]:
                self.assertNotIn(row[0]["name"], text, "a stranger's name the story never wrote is not written in")


T12 = ("At the next stand, a middle-aged woman with graying hair stands behind a display of spices.\n"
       "\"You there!\" she calls out as you approach. \"Need anything this morning?\"\n"
       "The woman smiles. \"You've caught me at an awkward moment. I'm Marjorie Cropper, but most folks call me "
       "Marjorie or just 'Mags' these days.\" She gestures to the spices and other goods around them.")


def _picks(notes: list) -> list[dict]:
    return [n[2] for n in notes if n[:2] == ("census", "addressed_picked")]


class M1bThePickIsWritten(unittest.TestCase):
    """T12 "I go to the next stall and ask its keeper's name.": the pick was Ilbert Grosvenor, a carter, with a pie
    seller in view, and the story told a stall keeper of its own; no naming fact was handed (the line's "its keeper's
    name" was not read as a name asked). T18 "I ask the patron at the next table their name and trade.": the outsider
    Wilmot Tolley was handed as the one talked to, and the story's man never said a name."""

    def test_the_lines_ask_a_name(self):
        from app import world

        for line in ("I go to the next stall and ask its keeper's name.",
                     "I ask the patron at the next table their name and trade.",
                     "I walk to the Copper Market and ask a stall keeper their name.",
                     "I turn to the nearest stall and ask its keeper their name."):
            self.assertTrue(world._CENSUS_ASKS_THEIR_NAME_RE.search(line), line)
        for line in ("I ask Guido if he knows Hild Slatehelm, the water carrier.",
                     "I ask Orenge how much a room for the night costs."):
            self.assertFalse(world._CENSUS_ASKS_THEIR_NAME_RE.search(line), line)

    def test_a_stall_line_falls_to_a_seller_and_the_name_is_handed_not_added(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 17)
            S._opening()
            S._set_clock(9 * 60 + 3)
            seen: dict = {}
            S._play("I turn to the nearest stall and ask its keeper their name.", "The keeper looks up.", seen)
        picks = _picks(notes)
        self.assertTrue(picks, [n for n in notes if n[0] == "census"])
        self.assertEqual(picks[-1]["doing"], "selling", picks[-1])
        contract = seen["context"].get("naming_contract") or {}
        self.assertEqual(contract.get("name"), picks[-1]["person"], contract)
        # The name is handed to the narrator as a fact (above). Stell, 2026-12-15: it comes out when the person gives
        # it, so prose where she does not say it is left as written; the engine no longer adds "The name is X.".
        self.assertNotIn("The name is", _last_prose())
        self.assertTrue([n for n in notes if n[:2] == ("census", "name_offered") and n[2].get("why") == "asked"], notes)
        self.assertTrue([n for n in notes if n[:2] == ("census", "name_not_given")], notes)

    def test_the_outsider_made_for_a_patron_is_handed_as_the_answer_not_added(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(9 * 60 + 20)
            S._opening()
            S._set_clock(9 * 60 + 20)
            S._play("I walk to the tavern and go in. If it is closed I wait until it opens.", "You walk to the tavern.")
            S._set_clock(11 * 60)
            S._play("I wait outside until the tavern opens at eleven, then go in.", "You step inside.")
            S._set_clock(11 * 60 + 16)
            S._play("I ask the patron at the next table their name and trade.", M3TheOutsidersSex.T18)
        picks = [p for p in _picks(notes) if p.get("kind") == "patron"]
        if not picks or not picks[-1].get("outsider"):
            self.skipTest("people are in the tavern at 11:16 on this map: no outsider made")
        row = S._rows("SELECT name FROM npcs WHERE code = ?", picks[-1]["code"])[0]
        # Handed to the narrator as the answer (Stell, 2026-12-15: the name comes out when he gives it); the story's
        # man never says it, so it is not added and stays unknown.
        self.assertNotIn(row["name"], _last_prose())
        self.assertTrue([n for n in notes if n[:2] == ("census", "name_not_given")], notes)


def _registry_sex(given: str) -> str:
    """The sex the census's registry (the run's town: common_medieval) gives a given name."""
    from app import name_registry

    reg = name_registry.registry("common_medieval") or {}
    found = [sex for sex in ("female", "male") if given in (reg.get("given") or {}).get(sex, [])]
    return found[0] if len(found) == 1 else ""


class M3TheOutsidersSex(unittest.TestCase):
    """T18: "Wilmot Tolley", sex female, made for "the patron at the next table" before the draft; the prose's
    answer was "a man finishes his meal ... He looks over at you"; the binder bound the "patron" of "two patrons
    converse" (no sex) to her, and she stayed a woman. Her row's role became "patron"."""

    T18 = ("You sit at a table in the corner of Fowler and Daughters, nursing a mug of ale. The bustling noise of the "
           "crowded taproom surrounds you as two patrons converse and servers weave between tables with trays of drinks "
           "and plates of food.\n\nAt the nearby table, a man finishes his meal and stands up to leave. He looks over at "
           "you and seems to recognize you from somewhere. \"Well, well,\" he says, wiping his mouth with his napkin. "
           "\"If it isn't Wren Ashcombe.\"\n\nYou've never seen him before. What do you do?")

    def test_wilmot_is_a_womans_name_in_the_registry(self):
        """Not an engine fault: the outsider was named for the sex the row got (the registry's Wilmot is a woman's
        name, as in medieval England); the fault is the sex the prose then showed."""
        self.assertEqual(_registry_sex("Wilmot"), "female")

    def test_the_fresh_outsider_takes_the_sex_the_prose_shows_and_stays_a_traveller(self):
        from app import census_play
        from app.db import connect

        S._base_game()
        with S._census_on():
            S._set_clock(9 * 60 + 20)
            S._opening()
            S._set_clock(9 * 60 + 20)
            S._play("I walk to the tavern and go in. If it is closed I wait until it opens.", "You walk to the tavern.")
            S._set_clock(11 * 60)
            S._play("I wait outside until the tavern opens at eleven, then go in.", "You step inside.")
            with connect().closing() as conn, S._notes() as notes:
                here = int(S._here()["id"])
                spot = census_play.spot_of(conn)
                made = census_play.make_outsider(conn, here, spot=spot, sex="female", source="patron")
                self.assertIsNotNone(made)
                census_play._TURN.picked = {"cast": "", "npc": int(made["id"]), "kind": "patron", "outsider": True,
                                            "fresh": True}
                census_play.set_turn_text(self.T18, "I ask the patron at the next table their name and trade.")
                got = census_play.bind_figure(conn, here, role="patron", kind="patron", source="shell")
                conn.commit()
                census_play._reset_turn_binds()
        self.assertEqual((got or {}).get("bound"), int(made["id"]), got)
        row = S._rows("SELECT name, pronouns, role FROM npcs WHERE id = ?", int(made["id"]))[0]
        self.assertEqual(row["pronouns"], "he", row)
        self.assertEqual(_registry_sex(row["name"].split()[0]), "male", row)
        self.assertEqual(row["role"], census_play.OUTSIDER_ROLE, row)
        renamed = [n[2] for n in notes if n[:2] == ("census", "outsider_sex_from_prose")]
        self.assertTrue(renamed and renamed[0]["sex_from"] == "prose_all", notes)


class M4M5TheWalkToTheMarket(unittest.TestCase):
    """T10 "I walk to the Copper Market and ask a stall keeper their name.": the walk was made (the town position went
    from (49,69) to (50,75), Stag Way in the Copper Market ward; the findings quoted T9's prose, "You lean on the rough
    brick wall of Cropper's Bakery", which is trace 000010 = turn 9). But a one-minute walk stayed within the 80 m a
    street hold counts as the same spot, so the sedan bearer met at the bakery was handed "with you" at the market,
    and the rag seller met at the market "with you" at the tavern's door (T13/T14)."""

    def test_a_walk_moves_the_player_and_ends_the_hold_of_the_one_met_before(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 17)
            S._opening()
            S._set_clock(8 * 60 + 40)
            S._play("I walk to Hazelrigg's Forge.", "You walk to the forge.")
            S._set_clock(8 * 60 + 45)
            S._play("I step out onto the street and ask the first person I see their name and trade.", "Someone nods.")
            met = _picks(notes)[-1]
            before = S._position()
            seen: dict = {}
            S._set_clock(9 * 60)
            S._play("I walk to the Copper Market and ask a stall keeper their name.", "You approach the market.", seen)
            after = S._position()
            self.assertNotEqual((before["fx"], before["fy"]), (after["fx"], after["fy"]), "the walk is made")
            handed = {str(p.get("code") or ""): p for p in S._handed(seen)}
            self.assertFalse(met["code"] in handed and handed[met["code"]].get("doing") == "with you", handed.get(
                met["code"]))
            other: dict = {}
            S._set_clock(9 * 60 + 2)
            S._play("I look around.", "You look around.", other)
        for p in S._handed(other):
            if str(p.get("code") or "") == met["code"]:
                self.assertNotEqual(p.get("doing"), "with you", p)
        ended = [n[2] for n in notes if n[:2] == ("census", "hold_ended")]
        self.assertTrue(any(met["person"] in e["people"] for e in ended), ended)


class M6TheNicknameInAnIntroduction(unittest.TestCase):
    """T12: name repair cut '"You've caught me at an awkward moment. I'm Marjorie Cropper, but most folks call me
    Marjorie or just 'Mags' these days."' for "Mags" (reply "0"). The nickname is the speaker's own; the invented full
    name for the picked person is the fault."""

    def test_a_nickname_after_a_self_introduction_is_the_speakers_own(self):
        from app import name_repair

        at = T12.index("Mags")
        self.assertTrue(name_repair._in_self_intro(T12, at))
        other = '"I\'m Hal. Have you seen Garrick?"'
        self.assertFalse(name_repair._in_self_intro(other, other.index("Garrick")))

    def test_the_picked_seller_wears_the_introduction_and_nothing_is_cut(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 17)
            S._opening()
            S._set_clock(9 * 60 + 3)
            S._play("I turn to the nearest stall and ask its keeper their name.", T12)
        picks = _picks(notes)
        self.assertTrue(picks)
        text = _last_prose()
        self.assertFalse([n for n in notes if n[:2] == ("name_repair", "cut")], text)
        self.assertIn("'Mags'", text)
        if picks[-1].get("sex") == "female":
            self.assertIn(f"I'm {picks[-1]['person']}", text)
            self.assertNotIn("Cropper,", text)
            self.assertNotIn("The name is", text)
        else:
            self.assertTrue([n for n in notes if n[:2] == ("name_repair", "picked_intro_left")], notes)


class M1aTheCoinCount(unittest.TestCase):
    """T6 and T20 "I count my coins.": "Your purse holds 11 gold, 99 silver, 98 copper." was handed; the story wrote
    "counting your meager pile of coins" and gave no number."""

    T6 = ("You stand at the end of Cropper's Bakery, counting your meager pile of coins. The sun streams through the "
          "bakery's large windows. \"Good morrow,\" she says. \"What brings you to Thornhallow before noon?\"")

    def test_the_engine_puts_the_purse_in_when_the_story_leaves_it_out(self):
        from app import clerk_line, currency

        cset = currency.current_set()
        fact = "Your purse holds 11 gold, 99 silver, 98 copper."
        with S._notes() as notes:
            out = clerk_line.show_purse(self.T6, fact, 119998, cset)
        self.assertIn(fact, out)
        self.assertTrue(out.startswith("You stand at the end of Cropper's Bakery, counting your meager pile of coins."))
        self.assertTrue(out.rstrip().endswith(fact), out)
        self.assertTrue([n for n in notes if n[:2] == ("money", "purse_line_inserted")], notes)
        told = "You count out eleven gold, ninety-nine silver and ninety-eight copper."
        self.assertEqual(clerk_line.show_purse(told, fact, 119998, cset), told, "the story's own count stands")
        self.assertTrue(clerk_line.is_engine_line(fact))

    def test_a_count_in_play_shows_the_purse_and_moves_no_coin(self):
        S._base_game()
        with S._census_on():
            S._set_clock(8 * 60 + 6)
            S._opening()
            before = _units()
            out = S._play("I count my coins.", "You count your meager pile of coins. The street is quiet.")
        self.assertEqual(_units(), before, "the engine's line is a fact, not a payment")
        text = str(S._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"])
        self.assertIn("Your purse holds", text)
        self.assertTrue(text.startswith("You count your meager pile of coins."), text)
