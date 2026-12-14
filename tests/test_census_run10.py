"""
The tenth census live run (2026-12-05, Hermes 8B, forest_march map seed 4242, Thornhallow, 100 turns): L1-L4, L7.

L1 people the player had met, filed at the town's one street row, were handed as people here (T76, T79); "the patron
at the next table" fell to the keeper (T26); "the next stall" fell to the rag seller just spoken with (T70). L2 the
clerk's edges: a room's "rate" sold into the pack (T71/T73), a loaf bought then taken again (T54/T55), (a price the
story said kept as the price on record, T6/T53: not changed, see the report), a room paid to two passers-by (T73). L3 the outsider's trade "loc"
from 'NPC_NEW: NAME, role, loc' (T96). L4 "I count my coins." got no number (T49/T74/T75). L7 the player's sex.
No model runs: the drafts are fakes.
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


def _handed_codes(seen: dict) -> set[str]:
    return {str(p.get("code") or "").upper() for p in S._handed(seen)}


def _someone_out_of_view() -> dict:
    """A grown census person of the player's tile, alive, not in view of the player's street spot now, seated at the
    street row as the run's met people were (their day put them out in town, so plan_place gave the town's row)."""
    from app import census, census_play
    from app.db import connect

    with connect().closing() as conn:
        spot = census_play.spot_of(conn)
        assert spot is not None and spot.get("point") is not None, spot
        in_view = {str(p["id"]) for p in census_play.people_at(conn, spot)}
        for person in census.people_of_tile(conn, spot["city_id"], spot["cx"], spot["cy"]):
            if str(person["id"]) in in_view or str(person.get("age_band") or "") == "child" or person.get("npc_id"):
                continue
            npc_id = census_play.seat(conn, person, int(spot["location_id"]))
            if npc_id:
                conn.commit()
                return S._rows("SELECT * FROM npcs WHERE id = ?", int(npc_id))[0]
    raise AssertionError("nobody out of view")


class L1PeopleElsewhereAreNotHere(unittest.TestCase):
    """T76 'I walk to Cropper's Bakery and say, "Good morning, Amabilia, good morning, Austin."' was handed Peregrine
    Warrener, Ughtred Marlow, Orenge Bouchard and Benedicta Brereton as people here and as listeners (all filed at the
    town's street row, none in view), and the prose sat them outside the bakery; T79 at the jeweller's the same five
    were "nearby, listening intently"."""

    def setUp(self):
        S._base_game()

    def test_a_met_person_filed_at_the_street_row_but_out_of_view_is_not_handed(self):
        from app import conversation

        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 17)
            S._opening()
            row = _someone_out_of_view()
            seen: dict = {}
            S._set_clock(8 * 60 + 17)
            S._play("I look along the street.", "You look along the street.", seen)
        code = str(row["code"]).upper()
        self.assertNotIn(code, _handed_codes(seen), "out of view: not one of the people here")
        conv = seen["context"].get("conversation_turn") or {}
        self.assertNotIn(code, [str(c).upper() for c in conv.get("listening") or []])
        here = [r["code"] for r in conversation.roster(seen["context"])]
        self.assertNotIn(code, here)
        known = [r["code"] for r in conversation.known_elsewhere(seen["context"], set(here))]
        self.assertIn(code, known, "still known: a line can name them")
        moved = [n for n in notes if n[:2] == ("census", "out_of_view_not_handed")]
        # The opening's own note lists the street's counted people (row 182); this person is in the turn's note.
        self.assertTrue(moved and row["name"] in moved[-1][2]["people"], [n for n in notes if n[0] == "census"])
        # The save is not changed: the row stays filed where it was.
        self.assertEqual(S._rows("SELECT location_id FROM npcs WHERE id = ?", row["id"])[0]["location_id"],
                         S._here()["id"])

    def test_a_greeting_by_name_is_handed_where_they_are_not_as_a_listener(self):
        with S._census_on():
            S._set_clock(8 * 60 + 17)
            S._opening()
            row = _someone_out_of_view()
            given = str(row["name"]).split()[0]
            seen: dict = {}
            S._set_clock(8 * 60 + 17)
            S._play(f'I say, "Good morning, {given}."', "You call out a greeting.", seen)
        code = str(row["code"]).upper()
        self.assertNotIn(code, _handed_codes(seen))
        conv = seen["context"].get("conversation_turn") or {}
        self.assertNotIn(code, [str(c).upper() for c in conv.get("listening") or []])
        where = [f for f in _facts(seen) if f.startswith(f"{row['name']} [[{row['code']}]] is not here")]
        said = [f for f in _facts(seen) if row["name"] in f]
        self.assertTrue(where or not said, _facts(seen))

    def test_inside_a_venue_nothing_is_moved(self):
        from app import census_play
        from app.db import connect

        with S._census_on():
            S._set_clock(11 * 60 + 15)
            S._opening()
            S._set_clock(11 * 60 + 15)
            S._play("I go into the Red Thimble tavern.", "You step into the tavern.")
            with connect().closing() as conn:
                self.assertEqual(census_play.out_of_view_ids(conn, int(S._here()["id"])), set())


class L1SomeoneElse(unittest.TestCase):
    """T70 "I turn to the next stall and ask, "Excuse me, what is your name and what do you trade?"" went to Marjorie
    Stafford, who had just answered the same question (rule "spoke to the player last"); T26 "I turn to the patron at
    the next table and ask, ..." in the Red Thimble went to the keeper (rule "the one the player was talking to")."""

    T70 = 'I turn to the next stall and ask, "Excuse me, what is your name and what do you trade?"'
    T26 = 'I turn to the patron at the next table and ask, "Excuse me, what is your name, and what do you do?"'

    def test_the_lines_are_addresses(self):
        from app import census_play

        street = {"point": [3, 4], "plot": None}
        inside = {"point": None, "plot": 7}
        self.assertTrue(census_play.asks_someone_else(self.T70))
        self.assertEqual(census_play.address_kind(self.T70, street), "street")
        self.assertEqual(census_play.address_kind(self.T26, inside), "patron")
        self.assertTrue(census_play.asks_someone_else("I ask someone else the way."))
        self.assertTrue(census_play.asks_someone_else("I turn to another stall-keeper and ask the price."))
        self.assertFalse(census_play.asks_someone_else("I ask her for another loaf."))
        self.assertFalse(census_play.asks_someone_else("I ask the smith what she trades."))

    def test_the_next_stall_is_never_the_one_just_spoken_with(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(10 * 60 + 20)
            S._opening()
            S._set_clock(10 * 60 + 22)
            S._play("I ask the first person I see their name and trade.", "Someone looks up.")
            first = [n for n in notes if n[:2] == ("census", "addressed_picked")]
            self.assertTrue(first, [n for n in notes if n[0] == "census"])
            partner = first[-1][2]["code"]
            seen: dict = {}
            S._set_clock(10 * 60 + 27)
            S._play(self.T70, "You turn to the next stall.", seen)
        conv = seen["context"]["conversation_turn"]
        self.assertNotIn(partner, conv.get("addressed") or [], conv)
        picks = [n for n in notes if n[:2] == ("census", "addressed_picked")][len(first):]
        none = [n for n in notes if n[:2] == ("census", "addressed_none_here")]
        if picks:
            self.assertNotEqual(picks[0][2]["code"], partner)
            self.assertEqual(conv.get("addressed"), [picks[0][2]["code"]])
        else:
            self.assertTrue(none, [n for n in notes if n[0] == "census"])
            self.assertIn(none[-1][2]["fact"], _facts(seen))

    def test_the_patron_at_the_next_table_is_picked_not_the_keeper(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(11 * 60 + 15)
            S._opening()
            S._set_clock(11 * 60 + 15)
            S._play("I go into the Red Thimble tavern.", "You step into the tavern.")
            self.assertEqual(S._here()["plot_id"], S.RED_THIMBLE)
            S._set_clock(11 * 60 + 25)
            S._play("I greet the keeper.", "The keeper nods.")
            seen: dict = {}
            S._set_clock(11 * 60 + 31)
            S._play(self.T26, "You turn to the next table.", seen)
        picks = [n for n in notes if n[:2] == ("census", "addressed_picked") and n[2].get("kind") == "patron"]
        none = [n for n in notes if n[:2] == ("census", "addressed_none_here") and n[2].get("kind") == "patron"]
        self.assertTrue(picks or none, [n for n in notes if n[0] == "census"])
        staff = {str(p["name"]) for p in S._seated_staff(S.RED_THIMBLE)}
        if picks:
            self.assertNotIn(picks[-1][2]["person"], staff)
            self.assertEqual(seen["context"]["conversation_turn"].get("addressed"), [picks[-1][2]["code"]])


class L2ClerkEdges(unittest.TestCase):
    def test_a_rate_is_no_thing(self):
        """T71 '"The rate is two silver pieces for a bed in the common room," he says.' filed an offer of "rate" at 2
        silver; T73 "I follow him up, hand him the three silver for the room, ..." bought "rate x1" into the pack."""
        from app import clerk_read, clerk_scene, currency

        cset = currency.current_set()
        sentence = '"The rate is two silver pieces for a bed in the common room," he says.'
        noun = clerk_scene.priced_by_is(sentence, cset)
        self.assertEqual(noun, "rate")
        for word in ("rate", "the rate", "going rate", "fare", "price", "room", "bed", "night's lodging"):
            self.assertFalse(clerk_read._is_thing(word, cset), word)
        self.assertTrue(clerk_read._is_thing("plain loaf of bread", cset))

    def test_a_take_of_the_loaf_just_bought_moves_nothing(self):
        """T54 bought "plain loaf of bread" from Amabilia Draper; T55 "I thank her, take the loaf and walk to
        Hazelrigg's Forge." filed the scene's loaf as the bakery's and granted "loaf" too."""
        from app import world
        from app.db import connect

        S._base_game()
        with connect().closing() as conn:
            turn = world._turn_value(conn)
            conn.execute("INSERT INTO inventory (name, quantity) VALUES ('plain loaf of bread', 1)")
            conn.execute("INSERT INTO journal (turn, kind, content) VALUES (?, 'trade', ?)",
                         (turn, "Bought plain loaf of bread x1 from Amabilia Draper for 2 silver."))
            conn.commit()
            req = {"who": "player", "act": "take", "item": {"name": "loaf", "code": None, "qty": 1}, "other": None,
                   "evidence": "I thank her, take the loaf and walk to Hazelrigg's Forge."}
            with S._notes() as notes:
                held = world._clerk_take_just_bought(conn, req, turn + 1, int(S._here()["id"]))
            self.assertEqual(held, "plain loaf of bread")
            self.assertTrue([n for n in notes if n[:2] == ("clerk", "clerk_take_already_bought")])
            again = {**req, "evidence": "I take another loaf from the basket."}
            self.assertEqual(world._clerk_take_just_bought(conn, again, turn + 1, int(S._here()["id"])), "")
            later = world._clerk_take_just_bought(conn, req, turn + 5, int(S._here()["id"]))
            self.assertEqual(later, "", "only the last two turns")

    def test_a_room_at_a_shut_taverns_door_is_paid_to_its_people_or_to_nobody(self):
        """T73 "I follow him up, hand him the three silver for the room, lie down and sleep until morning." outside the
        shut Red Thimble paid Peregrine Warrener (a charm seller) and Benedicta Brereton (a street sweeper)."""
        from app import census, census_play
        from app.db import connect

        S._base_game()
        with S._census_on():
            S._set_clock(10 * 60 + 30)
            S._opening()
            S._set_clock(10 * 60 + 35)
            S._play("I walk to the Red Thimble.", "You walk to the tavern's door.")
            line = "I follow him up, hand him the three silver for the room, lie down and sleep until morning."
            with connect().closing() as conn:
                here = int(S._here()["id"])
                codes = [str(r["code"]) for r in conn.execute("SELECT code FROM npcs WHERE location_id = ?", (here,))]
                got = census_play.street_service_payee(conn, line, codes)
                self.assertIsNotNone(got, "at a tavern's door, a room is the tavern's to sell")
                if got["code"]:
                    row = conn.execute("SELECT cast_id FROM npcs WHERE code = ?", (got["code"],)).fetchone()
                    person = census.person(conn, str(row["cast_id"]))
                    self.assertIn(person.get("role"), ("keeper", "staff"))
                self.assertIsNone(census_play.street_service_payee(conn, "I hand him three silver.", codes),
                                  "no service named: the line's own payee stands")

    def test_the_refusals_were_handed_before_the_draft(self):
        """T72 "There is no one here to hand it to." and T91 "You do not have 60 gold to pay." reached the draft as
        the packet's refused lines with the clerk's rule (turn_dsl.clerk_of); the save held (no charm, no coin)."""
        from app import turn_dsl

        context = {"mechanics_context": {"clerk": {"mode": "on", "done": [], "refused": ["Wren cannot pay 60 gold"]}}}
        self.assertEqual(turn_dsl.clerk_of(context), {"done": [], "refused": ["Wren cannot pay 60 gold"]})


class L3TheOutsidersTrade(unittest.TestCase):
    """T96: the draft's op line 'NPC_NEW: NAME, role, loc' (the op list's field words, no values) was read as a person
    called "role" with the trade "loc", bound to the engine's outsider Avis Reeve, whose row became role "loc"."""

    def test_an_op_of_field_words_only_is_no_op(self):
        from app import turn_dsl

        text = ('===NAR===\nAvis Reeve looks up from her meal.\n\n===OPS===\n'
                'SUMMARY: "You talk with a traveler named Avis Reeve."\nNPC_NEW: NAME, role, loc \nFOCUS: npc\n')
        with S._notes() as notes:
            out = turn_dsl.parse_dsl_turn(text, "")
        self.assertEqual(out.get("npcs") or [], [])
        self.assertTrue([n for n in notes if n[:2] == ("ops", "placeholder_op_dropped")
                         and any("NPC_NEW" in l for l in n[2]["lines"])], notes)
        kept = turn_dsl.parse_dsl_turn('===NAR===\nHi.\n\n===OPS===\nNPC_NEW: NAME "Avis Reeve" ROLE traveller LOC L5\n', "")
        self.assertEqual([n["name"] for n in kept.get("npcs") or []], ["Avis Reeve"])


class L4CountingCoins(unittest.TestCase):
    """T49 "I count my coins.", T74 "I count my coins. Then I greet Arnulf Brereton by name, "Good morning,
    Arnulf."", T75 'I count my coins aloud: "I count my coins."': the prose counted coins with no number."""

    def test_the_lines_are_purse_checks(self):
        from app import currency
        from app.clerk_scene import is_purse_check

        cset = currency.current_set()
        for line in ("I count my coins.",
                     'I count my coins. Then I greet Arnulf Brereton by name, "Good morning, Arnulf."',
                     'I count my coins aloud: "I count my coins."', "I check my purse.",
                     "How much gold do I have?", "I look in my coin purse."):
            self.assertTrue(is_purse_check(line, cset), line)
        for line in ("I count the guards at the gate.", "I check my pack.", "I pay him two silver.",
                     "I ask how much the bread costs."):
            self.assertFalse(is_purse_check(line, cset), line)

    def test_the_purse_is_handed_as_a_fact(self):
        from app import currency
        from app.db import connect

        S._base_game()
        with S._census_on():
            S._set_clock(8 * 60 + 6)
            S._opening()
            seen: dict = {}
            S._play("I count my coins.", "You count your coins.", seen)
        with connect().closing() as conn:
            cset = currency.active_set(conn)
            from app import purse

            units = purse.purse_units(conn, cset)
        want = (f"Your purse holds {currency.format_amount(units, cset, 'long')}." if units > 0
                else "Your purse is empty.")
        self.assertIn(want, _facts(seen))
        other: dict = {}
        S._play("I look along the street.", "You look along the street.", other)
        self.assertFalse([f for f in _facts(other) if f.startswith("Your purse")])


class L7ThePlayersSex(unittest.TestCase):
    """T20 "Mr Ashcombe", T58 "the lad": the setup the run played (docs/showcase/thornhallow-setup.json) has
    player_sex "male" and a backstory in he/him; the packet hands narrative_voice.player_pronouns he. Not a fault."""

    def test_the_setup_is_a_man_and_the_packet_says_he(self):
        self.assertEqual(S._setup()["player_sex"], "male")
        S._base_game()
        seen: dict = {}
        with S._census_on():
            S._set_clock(8 * 60)
            S._opening()
            S._play("I look along the street.", "You look along the street.", seen)
        voice = seen["context"].get("narrative_voice") or {}
        self.assertEqual((voice.get("player_pronouns") or {}).get("subject"), "he", voice)


if __name__ == "__main__":
    unittest.main()
