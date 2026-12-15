"""
A name the narrator writes for nobody here (docs/PremadePeople.md 6.1; app/name_repair.py).

Stell (2026-12-05): "if the llm inputs a name without @C (can use name
databases to check instead of relying on checkers or chance) it should re-ask
specifically pointing out the fault and editing just that part"; on a wrong
answer: "yes, cut it and log it". The player stands in a census tavern with
its people seated (tests/test_census_play.py's world); the pick is a stand-in
(name_repair.set_pick_ask); no model runs.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_play as play  # noqa: E402


def setUpModule():
    play.setUpModule()


def tearDownModule():
    play.tearDownModule()


def _all_met() -> None:
    """Every seated person's name is known, as for people the player has already met.

    Stell, 2026-12-15 (app/narrator_view.py): a stranger's real name is written over a name the story made up only
    for their own introduction the engine can tie to them; anything else is left and nothing is learned
    (tests/test_play1_narrator_view.py). These classes test the repair itself (a wrong name, a bound figure, a
    possessive, a fill) for someone known, so their people are known."""
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        state = census_play.load_state(conn)
        cast_ids = {str(r[0]) for r in conn.execute("SELECT cast_id FROM npcs WHERE COALESCE(cast_id, '') != ''")}
        state["known"] = sorted({str(c) for c in state.get("known") or []} | cast_ids)
        census_play.save_state(conn, state)
        conn.commit()


def _unused_names(count: int) -> list[str]:
    """Given names from the registries that nobody in this save wears and that are a name and nothing else."""
    from app import census_play, name_registry, name_repair
    from app.db import connect

    with connect().closing() as conn:
        taken = set()
        for (name,) in conn.execute("SELECT name FROM npcs"):
            taken |= {w.lower() for w in str(name).split()}
        for (name,) in conn.execute("SELECT name FROM cast"):
            taken |= {w.lower() for w in str(name).split()}
        for (name,) in conn.execute("SELECT name FROM locations"):
            taken |= {w.lower() for w in str(name).split()}
        look = name_repair.Lookup(conn, [], "", census_play.spot_of(conn))
    out: list[str] = []
    for given in name_registry.given_names("common", "medieval", "male"):
        low = given.lower()
        if low in taken or look.kind(given) != "strong" or not look.is_name_word(given) \
                or not given.isalpha() or len(given) < 4:
            continue
        out.append(given)
        if len(out) >= count:
            break
    return out


class NameRepair(unittest.TestCase):
    def setUp(self):
        self.info = play._fresh()
        with play._census_on():
            play._seat()
        _all_met()
        self.people = play._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        self.asked: list[str] = []
        self.reply = "1"

        def ask(phase, prompt, max_tokens):
            self.asked.append(prompt)
            return self.reply

        from app import name_repair

        self.previous = name_repair.set_pick_ask(ask)

    def tearDown(self):
        from app import name_repair

        name_repair.set_pick_ask(self.previous)

    def _context(self) -> dict:
        npcs = [dict(r) for r in self.people]
        return {"current_location": {"id": int(self.info["venue"]), "npcs": npcs}}

    def _repair(self, text: str, player_input: str = "I look around.", traced: bool = True,
                context: dict | None = None) -> tuple[str, list, list]:
        from app import name_repair, world

        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        if traced:
            result["_model_trace"] = [{"event": "request"}]
        with play._census_on(), play._notes() as notes:
            repairs = name_repair.repair_turn(result, player_input, self._context() if context is None else context)
        return world._narration_text_of(result), repairs, notes

    def _asked_names(self) -> list[str]:
        import re

        return [re.search(r'"([^"]+)" is nobody here', p).group(1) for p in self.asked]

    # -- What is a name word (run census2, 2026-12-05) ----------------------

    def test_word_class_a_common_word_opening_a_quote_is_no_name(self):
        """census2 T3: "May" in "... near Thornhallow. May I come in and explain further?" was a name; the quote was cut."""
        self.reply = "0"
        text = ("The door opens a crack and an eye looks you over. "
                "\"I was hoping to speak with you about some odd occurrences I've been tracking near the river. "
                "May I come in and explain further?\" The eye blinks, and the door opens wider.")
        shipped, repairs, _notes = self._repair(text, player_input="I knock again and wait.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_word_class_pronouns_and_their_contractions_are_no_names(self):
        """census2 T5 "You wouldn't happen ...", T6 "He's polishing a pair of saddles ...", T10 "She's no nonsense"."""
        keeper = self.people[0]
        given = keeper["name"].split()[0]
        self.reply = "0"
        text = ("The street is quiet at this early hour. "
                "\"The place is shut for now. You wouldn't happen to be looking for anyone?\" "
                "He's polishing a pair of saddles on a stool outside the general store across the way. "
                f"\"{given}? She's no nonsense, keeps things tidy and runs a tight ship.\"")
        shipped, repairs, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_word_class_a_trade_word_said_as_an_address_is_no_name(self):
        """census2 T10: '"Mind your manners with the customers, Porter," Cuthbert scolds mildly.' became
        "..., Albreda Butler [[A]]," and the speaker scolded the wrong person."""
        keeper = self.people[0]
        given = keeper["name"].split()[0]
        text = ("The room is warm and the fire is high. "
                f"\"Mind your manners with the customers, Porter,\" {given} scolds mildly. "
                "Somebody laughs at a table near the door.")
        shipped, repairs, _notes = self._repair(text)
        self.assertNotIn("Porter", self._asked_names())
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_word_class_a_greeting_said_is_no_address(self):
        """census5 T1 (trace 000002): '"Hail," she says as you draw near, wiping sweat from her brow with the
        back of her gauntleted hand.' had "Hail" (a registry name) asked about and filled with the smith's own
        name, so she greeted the player by saying her name."""
        from app import name_repair

        keeper = self.people[0]
        text = (f"You approach {keeper['name']} [[{keeper['code']}]], a smith standing over her forge. "
                "\"Hail,\" she says as you draw near, wiping sweat from her brow with the back of her gauntleted hand.")
        self.assertIn("hail", name_repair.registry_words(), "the case is a greeting a registry also holds as a name")
        shipped, repairs, _notes = self._repair(text, player_input="I walk up to the smith and say good morning. "
                                                                   "What's your name?")
        self.assertNotIn("Hail", self._asked_names())
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])
        # A greeting word is a plain word on a comma alone, in a longer quote too.
        text = ("The room is warm and the fire is high. \"Grace, the bread is fresh today,\" "
                f"{keeper['name'].split()[0]} says.")
        shipped, _repairs, _notes = self._repair(text)
        self.assertNotIn("Grace", self._asked_names())
        self.assertEqual(shipped, text)

    def test_speaker_class_the_one_speaking_is_never_filled_into_their_own_quote(self):
        """census5 T1: the fill put the speaker's own name into her quote as an address. When the pick is the
        one the sentence says is speaking, the sentence is left as written and noted."""
        keeper = self.people[0]
        given = keeper["name"].split()[0]
        stranger = _unused_names(1)[0]
        self.reply = "1"
        text = ("The room is warm and the fire is high. "
                f"\"{stranger}, fetch another cask from the cellar,\" {given} says, wiping the counter.")
        shipped, repairs, notes = self._repair(text)
        self.assertEqual(self._asked_names(), [stranger])
        self.assertEqual(shipped, text)
        self.assertEqual([r.get("done") for r in repairs], ["left_speaker_own_name"])
        self.assertTrue(any(n[:2] == ("name_repair", "left_speaker_own_name") for n in notes), notes)

    def test_word_class_a_trade_family_name_next_to_a_given_name_is_a_name(self):
        """The same trade word with a given name before it is a person ("Jory Porter"), asked as one name."""
        bad = _unused_names(1)[0]
        text = ("The room is warm and the fire is high. "
                f"{bad} Porter wipes down the bar and grins at you. Somebody laughs at a table near the door.")
        self._repair(text)
        self.assertEqual(self._asked_names(), [f"{bad} Porter"])

    # -- Place names are not people ---------------------------------------

    def test_place_class_a_venue_and_a_street_are_no_names(self):
        """census2 T4 "You stand outside Fowler and Daughters tavern ..." (flagged) and T8 "... just off Rooke Alley
        in the Copper Market ward." (asked, answered 0, a true sentence giving directions cut)."""
        self.reply = "0"
        text = ("The morning is cold and grey over the rooftops. "
                "You stand outside Fowler and Daughters tavern, a sturdy wooden sign creaking in the morning breeze "
                "above your head. "
                "The shop is about 1 minute northwest from where you now stand, just off Rooke Alley in the Copper "
                "Market ward. Somebody laughs at a table near the door.")
        shipped, repairs, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_place_class_a_street_of_the_tiles_grid_is_no_name(self):
        """A street the town grid holds for the player's tile is a place, whatever its words."""
        from app import census_play, town_grid as tg, town_moves as tm
        from app.db import connect

        with connect().closing() as conn:
            spot = census_play.spot_of(conn)
            town = tg.get_cell(conn, tm.world_chart(conn), spot["cx"], spot["cy"])
        street = next(s for s in town["streets"] if len(s.split()) >= 2)
        self.reply = "0"
        text = (f"The room is warm and the fire is high. The keeper says the stall is down on {street} by the well. "
                "Somebody laughs at a table near the door.")
        shipped, _repairs, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)

    # -- Census run 4 (2026-12-05): four true sentences cut -----------------

    def _add_places(self, *names: str) -> None:
        from app.db import connect

        with connect().closing() as conn:
            for i, name in enumerate(names, 1):
                conn.execute("INSERT INTO locations (code, name, summary) VALUES (?, ?, '')", (f"LZ{i}", name))
            conn.commit()

    def _look(self):
        from app import census_play, name_repair
        from app.db import connect

        with connect().closing() as conn:
            return name_repair.Lookup(conn, [], "", census_play.spot_of(conn))

    def test_contraction_class_a_contraction_is_never_a_name(self):
        """census4 T4: "Don't" read as the name "Don"; the sentence "\\"Best be off then. Don't want to overstay
        your welcome.\\"" was asked about, answered 0 and cut."""
        self.assertTrue(self._look().is_name_word("Don"), "Don is a given name of the registries")
        self.reply = "0"
        text = ("You thank her and turn to go. \"Best be off then. Don't want to overstay your welcome.\" "
                "The bell over the door rings as it closes. Won't you come back? They'd like that.")
        shipped, repairs, _notes = self._repair(text, player_input="I thank her and leave.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_place_class_a_place_said_by_its_owners_name_is_no_person(self):
        """census4 T5: "... as you approach Cropper's, a red tile roof glinting in the early sunlight." and "A wooden
        sign creaks gently over the entrance: \\"Cropper's Bread & Pastries\\"." (Cropper's Bakery); T10: "You'd best
        head to Hazelrigg's and see if you can track her down yourself, stranger." (Hazelrigg's Forge). All cut."""
        look = self._look()
        self.assertTrue(look.is_name_word("Cropper") and look.is_name_word("Hazelrigg"))
        self._add_places("Cropper's Bakery", "Hazelrigg's Forge")
        self.reply = "0"
        text = ("The air is filled with the aroma of freshly baked bread. "
                "The air is filled with the aroma of freshly baked bread as you approach Cropper's, a red tile roof "
                "glinting in the early sunlight. A wooden sign creaks gently over the entrance: \"Cropper's Bread & "
                "Pastries\". \"Could be trouble. You'd best head to Hazelrigg's and see if you can track her down "
                "yourself, stranger.\" The Cropper place smells of yeast.")
        shipped, repairs, _notes = self._repair(text, player_input="I walk back to the bakery.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_place_class_a_possessive_owning_nothing_or_a_shop_is_a_place(self):
        """The same shapes for a place on no record: "X's" with nothing after it, a shop noun, or sign words."""
        bad = _unused_names(1)[0]
        self.reply = "0"
        text = ("The street is quiet. "
                f"\"Try {bad}'s, two doors down.\" "
                f"You pass {bad}'s smithy on the corner. "
                f"Head to {bad}'s and see if they are open. "
                "The town lies in the hills of " + bad + " beyond the river.")
        shipped, repairs, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_player_words_class_a_name_the_player_wrote_before_is_left(self):
        """census4 T8: "Hazelrigg's" came from the player's own line; a name the player used on an earlier turn
        is theirs too."""
        from app.db import connect

        bad = _unused_names(1)[0]
        with connect().closing() as conn:
            conn.execute("INSERT INTO journal (turn, kind, content) VALUES (1, 'player', ?)",
                         (f"Have you seen {bad} today?",))
            conn.commit()
        self.reply = "0"
        text = ("The room is warm and the fire is high. "
                f"\"{bad} was by this morning,\" the keeper says, \"and left early.\" Somebody laughs near the door.")
        shipped, repairs, _notes = self._repair(text, player_input="I nod and wait.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)

    def test_weak_class_a_plain_word_with_only_its_capital_is_left_and_noted(self):
        """A cut removes story: a word that is a plain English word too, with nothing but its capital to make it
        a name, is never asked about or cut; it is noted ``left_not_a_name``."""
        look = self._look()
        word = next(w for w in ("Hope", "Grace", "Faith", "Mercy", "Patience", "Prudence", "Joy", "Constance")
                    if look.is_name_word(w) and look.kind(w) == "common" and w.lower() not in look.tile_names)
        self.reply = "0"
        text = (f"The room is warm and the fire is high. A painted board by the door reads Welcome and {word} "
                "in faded letters. Somebody laughs at a table near the door.")
        shipped, repairs, notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])
        left = [n[2] for n in notes if n[:2] == ("name_repair", "left_not_a_name")]
        self.assertEqual(left[0]["name"], word)

    def test_reply_class_the_first_number_is_the_answer_and_two_numbers_are_none(self):
        """census4 T10 answered "0 for none. The sentence" (the ask echoed): 0. An echoed list is no answer."""
        from app import name_repair

        self.assertEqual(name_repair.read_pick("0 for none. The sentence", 2), 0)
        self.assertEqual(name_repair.read_pick("2 for the baker", 2), 2)
        self.assertEqual(name_repair.read_pick(" 1.", 2), 1)
        self.assertIsNone(name_repair.read_pick("1. Amabilia Draper\n2. Austin", 2))
        self.assertIsNone(name_repair.read_pick("3", 2))
        self.assertIsNone(name_repair.read_pick("none", 2))

    # -- The player's own words -------------------------------------------

    def test_player_words_class_the_players_line_retold_is_never_cut(self):
        """census2 T3: the player's own line, retold in quotes, was cut whole ("... May I come in and explain
        further?")."""
        bad = _unused_names(1)[0]
        self.reply = "0"
        line = ("I'm Wren, a hedge-mage's apprentice. I was hoping to speak with you about some odd "
                "occurrences. May I come in and explain further?")
        text = ("The door opens a crack and an eye looks you over. "
                f"\"{bad}? I'm Wren, a hedge-mage's apprentice. I was hoping to speak with you about some odd "
                "occurrences. May I come in and explain further?\" The eye blinks, and the door opens wider.")
        shipped, _repairs, notes = self._repair(text, player_input=line)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertTrue(any(n[:2] == ("name_repair", "player_words_left") for n in notes))

    # -- Nobody here ------------------------------------------------------

    def test_nobody_here_class_an_unknown_name_is_noted_not_cut(self):
        """census2 T2, an empty street: "I'm Jory Whitlock, cellarman at Fowler and Daughters Tavern ..." was cut
        without an ask, and the stranger's whole introduction vanished."""
        self.reply = "0"
        text = ("You step out onto the street at dawn's early light, boots crunching on the gravel. "
                "He nods to you as he passes. \"I'm Jory Whitlock, cellarman at Fowler and Daughters Tavern. "
                "The place doesn't open 'til eleven, but I've got deliveries before then. What brings you out so early?\"")
        shipped, repairs, notes = self._repair(text, context={"current_location": {"id": int(self.info["venue"]),
                                                                                  "npcs": []}})
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])
        unbound = [n for n in notes if n[:2] == ("name_repair", "unbound_name")]
        self.assertEqual(unbound[0][2]["name"], "Jory Whitlock")

    # -- The ask's result -------------------------------------------------

    def test_ask_class_the_fill_replaces_only_the_name_words(self):
        """A filled name keeps the title and every other word: "Master <name> nods" -> "Master <person> nods"."""
        bad = _unused_names(1)[0]
        keeper = self.people[0]
        text = f"The room is warm and the fire is high. Master {bad} nods to you from behind the bar."
        shipped, _repairs, _notes = self._repair(text)
        self.assertEqual(shipped, "The room is warm and the fire is high. "
                                  f"Master {keeper['name']} [[{keeper['code']}]] nods to you from behind the bar.")

    def test_a_wrong_name_is_filled_with_the_picked_person_in_that_sentence_only(self):
        bad = _unused_names(1)[0]
        keeper = self.people[0]
        text = (f"The room is warm and the fire is high. {bad} wipes down the bar and grins at you. "
                "Somebody laughs at a table near the door, and the smoke hangs low.")
        shipped, repairs, notes = self._repair(text)
        self.assertEqual(len(self.asked), 1)
        self.assertIn(f'"{bad}" is nobody here.', self.asked[0])
        self.assertIn(f"1. {keeper['name']}, {keeper['role']}, ", self.asked[0])
        self.assertIn(f"{keeper['name']} [[{keeper['code']}]] wipes down the bar", shipped)
        self.assertNotIn(bad, shipped)
        self.assertTrue(shipped.startswith("The room is warm and the fire is high."))
        self.assertTrue(shipped.endswith("Somebody laughs at a table near the door, and the smoke hangs low."))
        self.assertEqual(repairs[0]["done"], "filled")
        self.assertTrue(any(n[:2] == ("name_repair", "filled") for n in notes))

    def test_a_possessive_and_a_second_mention_are_filled(self):
        bad = _unused_names(1)[0]
        keeper = self.people[0]
        text = (f"The room is warm and the fire is high. {bad}'s apron is stained, and {bad} leans close. "
                "Somebody laughs at a table near the door, and the smoke hangs low.")
        shipped, _repairs, _notes = self._repair(text)
        given = keeper["name"].split()[0]
        self.assertIn(f"{keeper['name']} [[{keeper['code']}]]'s apron is stained, and {given} leans close.", shipped)

    def test_answer_none_cuts_the_sentence_and_notes_it(self):
        bad = _unused_names(1)[0]
        self.reply = "0"
        text = (f"The room is warm and the fire is high, and the talk at the tables is loud and easy. "
                f"{bad} raises a cup to you from the corner. "
                "Somebody laughs at a table near the door, and the smoke hangs low under the beams.")
        shipped, repairs, notes = self._repair(text)
        self.assertNotIn(bad, shipped)
        self.assertIn("Somebody laughs", shipped)
        self.assertEqual(repairs[0]["done"], "cut")
        cut = [n for n in notes if n[:2] == ("name_repair", "cut")]
        self.assertEqual(cut[0][2]["name"], bad)
        self.assertIn("raises a cup", cut[0][2]["sentence"])

    def test_an_unusable_reply_cuts_too(self):
        bad = _unused_names(1)[0]
        self.reply = "the barkeep"
        text = (f"The room is warm and the fire is high, and the talk at the tables is loud and easy. "
                f"{bad} raises a cup to you from the corner. "
                "Somebody laughs at a table near the door, and the smoke hangs low under the beams.")
        shipped, repairs, _notes = self._repair(text)
        self.assertNotIn(bad, shipped)
        self.assertEqual(repairs[0]["done"], "cut")

    def test_a_real_person_elsewhere_is_left(self):
        from app.db import connect

        other = _unused_names(1)[0]
        with connect().closing() as conn:
            row = conn.execute("SELECT id FROM locations WHERE id != ? ORDER BY id LIMIT 1", (int(self.info["venue"]),)).fetchone()
            conn.execute("INSERT INTO npcs (code, location_id, name, role, summary) VALUES ('ZZ', ?, ?, 'ferryman', '')",
                         (int(row[0]), f"{other} Fairweather"))
        text = (f"The room is warm and the fire is high. Someone says {other} is down at the river tonight. "
                "Somebody laughs at a table near the door.")
        shipped, repairs, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])

    def test_the_players_own_quoted_words_are_never_cut(self):
        bad = _unused_names(1)[0]
        self.reply = "0"
        line = '"Who runs this place?"'
        text = ("The room is warm and the fire is high, and the talk at the tables is loud and easy. "
                f"\"Who runs this place?\" you ask, and {bad} only laughs. "
                "Somebody laughs at a table near the door, and the smoke hangs low under the beams.")
        shipped, _repairs, notes = self._repair(text, player_input=f"I ask {line}")
        self.assertIn("Who runs this place?", shipped)
        self.assertEqual(self.asked, [])
        self.assertTrue(any(n[:2] == ("name_repair", "player_words_left") for n in notes))

    def test_the_first_sentence_is_never_cut(self):
        bad = _unused_names(1)[0]
        self.reply = "0"
        text = (f"{bad} waves you over from the hearth. The room is warm and the fire is high, and the talk is loud. "
                "Somebody laughs at a table near the door, and the smoke hangs low under the beams.")
        shipped, repairs, _notes = self._repair(text)
        self.assertEqual(shipped, text)
        self.assertEqual(repairs[0]["done"], "kept_first_sentence")

    def test_at_most_three_a_turn(self):
        names = _unused_names(5)
        self.assertEqual(len(names), 5)
        text = "The room is warm and the fire is high. " + " ".join(
            f"{n} drinks by the window with the others." for n in names)
        _shipped, repairs, _notes = self._repair(text)
        self.assertEqual(len(self.asked), 3)
        self.assertEqual(len(repairs), 3)

    def test_no_ask_without_a_model_written_turn(self):
        bad = _unused_names(1)[0]
        text = f"The room is warm and the fire is high. {bad} wipes down the bar and grins at you."
        shipped, repairs, notes = self._repair(text, traced=False)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        self.assertEqual(repairs, [])
        self.assertTrue(any(n[:2] == ("name_repair", "not_asked_no_model") for n in notes))

    def test_a_handed_person_and_the_players_own_words_are_no_fault(self):
        keeper = self.people[0]
        typed = _unused_names(1)[0]
        text = (f"The room is warm. {keeper['name'].split()[0]} pours you a drink. "
                f"Nobody here has heard of {typed}.")
        shipped, repairs, _notes = self._repair(text, player_input=f"I ask about {typed}.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)

    def test_the_ask_is_one_plain_question(self):
        from app import name_repair

        prompt = name_repair.ask_pick("Hal wipes the bar.", "Hal",
                                      [{"name": "Gaustul Grundseam", "trade": "tavern keeper", "pronoun": "he"}])
        self.assertEqual(prompt.count("?"), 1)
        self.assertIn("1. Gaustul Grundseam, tavern keeper, he", prompt)
        self.assertEqual(name_repair.read_pick("2", 3), 2)
        self.assertEqual(name_repair.read_pick("0", 3), 0)
        self.assertIsNone(name_repair.read_pick("5", 3))
        self.assertIsNone(name_repair.read_pick("nobody", 3))


class BoundFigure(unittest.TestCase):
    """census2 T5-T10: the engine bound "Cuthbert Dale" (a man) to the census person Albreda Butler (a woman,
    porter) and the story went on calling him Cuthbert for four turns beside "Albreda Butler [[A]]"."""

    def setUp(self):
        from app import name_repair

        self.info = play._fresh()
        with play._census_on():
            play._seat()
        _all_met()
        people = play._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        self.person = next((p for p in people if p["pronouns"] == "she"), people[0])
        self.wrong = "He" if self.person["pronouns"] == "she" else "She"
        self.right = "She" if self.wrong == "He" else "He"
        self.asked: list = []
        self.previous = name_repair.set_pick_ask(lambda *a: self.asked.append(a) or "1")

    def tearDown(self):
        from app import name_repair

        name_repair.set_pick_ask(self.previous)

    def _bind_turn(self, text: str) -> tuple[str, list]:
        from app import census_play, name_repair, world
        from app.db import connect

        census_play._REPORT.value = None
        census_play._report()["bound"].append(f"Cuthbert Dale -> {self.person['name']} (shell)")
        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        try:
            with play._census_on(), play._notes() as notes, connect().closing() as conn:
                name_repair.swap_bound(conn, result, "I wave.", 6)
                conn.commit()
        finally:
            census_play._REPORT.value = None
        return world._narration_text_of(result), notes

    def test_bound_class_the_proposed_name_becomes_the_person_with_no_ask(self):
        """census2 T6: "I'm Cuthbert, porter at the pawn shop." and "He looks up" after the bind."""
        name, code = self.person["name"], self.person["code"]
        text = ("You approach Cuthbert, who is sitting on a stool outside the pawn shop. "
                f"{self.wrong} looks up as you near and greets you with a smile.\n"
                "\"Good morrow,\" comes the answer. \"I'm Cuthbert Dale, porter at the pawn shop.\"")
        shipped, notes = self._bind_turn(text)
        self.assertNotIn("Cuthbert", shipped)
        self.assertIn(f"You approach {name} [[{code}]], who is sitting", shipped)
        self.assertIn(f"I'm {name.split()[0]}, porter", shipped)
        self.assertIn(f"{self.right} looks up", shipped)
        self.assertEqual(self.asked, [])
        self.assertTrue(any(n[:2] == ("name_repair", "bound_swapped") for n in notes))
        self.assertTrue(any(n[:2] == ("name_repair", "alias_made") for n in notes))

    def test_bound_class_the_alias_holds_next_turn_and_ends_when_a_real_namesake_is_here(self):
        """census2 T7-T10: "Cuthbert" again next turn ('"Mind your manners ...," Cuthbert scolds mildly')."""
        from app import name_repair, world
        from app.db import connect

        self._bind_turn("\"I'm Cuthbert Dale,\" comes the answer from the stool by the door.")
        text = ("The room is warm and the fire is high. "
                "Cuthbert's apron is stained, and Cuthbert scolds mildly. Somebody laughs at a table near the door.")
        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text},],
                  "_model_trace": [{"event": "request"}]}
        npcs = play._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        context = {"current_location": {"id": int(self.info["venue"]), "npcs": npcs}}
        with play._census_on(), play._notes() as notes:
            name_repair.repair_turn(result, "I look around.", context)
        shipped = world._narration_text_of(result)
        given = self.person["name"].split()[0]
        self.assertIn(f"{self.person['name']} [[{self.person['code']}]]'s apron is stained, and {given} scolds",
                      shipped)
        self.assertEqual(self.asked, [])
        self.assertTrue(any(n[:2] == ("name_repair", "alias_swapped") for n in notes))
        # A real Cuthbert is seated here: the alias ends, the name is his.
        with connect().closing() as conn:
            conn.execute("INSERT INTO npcs (code, location_id, name, role, summary) VALUES ('ZY', ?, 'Cuthbert Pyle', "
                         "'drover', '')", (int(self.info["venue"]),))
            conn.commit()
        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        with play._census_on(), play._notes() as notes:
            name_repair.repair_turn(result, "I look around.", context)
        self.assertIn("Cuthbert's apron", world._narration_text_of(result))
        self.assertTrue(any(n[:2] == ("name_repair", "alias_ended") for n in notes))
        with connect().closing() as conn:
            self.assertEqual(name_repair.load_aliases(conn), {})

    def test_bound_class_through_a_turn_the_prose_wears_the_bound_persons_name(self):
        """The whole turn: a named bartender the census binds is never shown under the model's name."""
        with play._census_on():
            out = play._play(narration="A broad man behind the bar nods at you. \"I'm Garrick,\" he says. "
                                       "The fire crackles and the talk is loud.",
                             npcs=[{"name": "Garrick", "role": "bartender", "summary": "behind the bar"}])
        from app import world

        shipped = world._narration_text_of(out.get("turn") or out)
        self.assertNotIn("Garrick", shipped)
        seated = play._rows("SELECT name, code FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        self.assertTrue(any(f"{r['name']} [[{r['code']}]]" in shipped for r in seated), shipped)
        journal = play._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")
        self.assertNotIn("Garrick", journal[0]["content"])
        self.assertIn("Garrick", play._scalar("SELECT value FROM settings WHERE key = 'name_aliases'"))
        with play._census_on():
            world.rewind_last_turn()
        self.assertIsNone(play._scalar("SELECT value FROM settings WHERE key = 'name_aliases'"))


class CensusRun5(unittest.TestCase):
    """The 100-turn census run (docs/showcase/hermes-census-runs-2026-12-05.md, run 5): F2's wrong cuts and F5."""

    def setUp(self):
        from app import name_repair

        self.info = play._fresh()
        with play._census_on():
            play._seat()
        _all_met()
        self.people = play._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        self.assertGreaterEqual(len(self.people), 2)
        self.asked: list[str] = []
        self.previous = name_repair.set_pick_ask(lambda phase, prompt, n: self.asked.append(prompt) or "0")

    def tearDown(self):
        from app import name_repair

        name_repair.set_pick_ask(self.previous)

    def _repair(self, text: str, player_input: str = "I look around.", npcs_ops: list | None = None) -> tuple[str, list]:
        from app import name_repair, world

        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}],
                  "_model_trace": [{"event": "request"}], "npcs": npcs_ops or []}
        context = {"current_location": {"id": int(self.info["venue"]), "npcs": [dict(r) for r in self.people]}}
        with play._census_on(), play._notes() as notes:
            name_repair.repair_turn(result, player_input, context)
        return world._narration_text_of(result), notes

    def _person(self, i: int) -> dict:
        from app import name_repair
        from app.db import connect

        with connect().closing() as conn:
            return name_repair._person_row(conn, npc_id=int(self.people[i]["id"]))

    # -- F5: two people's names run together ---------------------------------

    def test_an_alias_word_inside_another_invented_name_is_left(self):
        """census5 T95 (trace 000096): the draft's '"I am Jory Colley, the evening watchman for this ward," he replies'
        met the alias "Reinald Colley" (Fernando Lyle, T80); its family word was swapped inside "Jory Colley",
        giving "Jory Fernando Lyle [[BF]]", and the binder then bound "Jory Fernando" to the guard: "I am Aymer
        Brewster [[AZ]] Lyle [[BF]]". An invented full name is replaced as a whole or not at all."""
        from app import name_repair
        from app.db import connect

        lyle = self._person(1)
        with connect().closing() as conn:
            name_repair.save_aliases(conn, {"Reinald Colley": {"npc_id": int(lyle["id"]), "code": lyle["code"],
                                                               "person": lyle["name"], "turn": 80}})
            conn.commit()
            text = ("You step forward, calling out to a figure in the distance. "
                    "\"I am Jory Colley, the evening watchman for this ward,\" he replies curtly without looking back.")
            self.assertEqual(name_repair.swap_aliases(conn, text, "I'm Wren. And you are?"), text)
            # The alias itself, and its family word alone, still swap.
            again = name_repair.swap_aliases(conn, "Reinald Colley waves. Later Colley nods.", "")
        self.assertIn(f"{lyle['name']} [[{lyle['code']}]] waves", again)
        self.assertNotIn("Colley", again)

    def test_the_bound_figure_takes_the_whole_invented_name_once(self):
        """census5 T95: once the swap leaves "Jory Colley" whole, the binder's pair ("Jory Colley", the guard)
        puts the guard's name in its place, one name, no second person's words after it."""
        from app import census_play, name_repair, world
        from app.db import connect

        guard = self._person(0)
        text = ("The man pauses but does not turn. "
                "\"I am Jory Colley, the evening watchman for this ward,\" he replies curtly without looking back.")
        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        census_play._REPORT.value = None
        census_play._report()["bound"].append(f"Jory Colley -> {guard['name']} (shell)")
        try:
            with play._census_on(), connect().closing() as conn:
                name_repair.swap_bound(conn, result, "I'm Wren. And you are?", 96)
                conn.commit()
        finally:
            census_play._REPORT.value = None
        shipped = world._narration_text_of(result)
        self.assertIn(f"\"I am {guard['name']} [[{guard['code']}]], the evening watchman", shipped)
        self.assertNotIn("Colley", shipped)
        self.assertNotIn("Jory", shipped)

    def test_a_proposed_given_name_grows_to_the_full_name_the_prose_wrote(self):
        """census5 T27 (trace 000028): the op proposed "Bertram"; the prose had '"Erm...I'm Bertram Jessop. Welcome
        to Thornhallow," he says gruffly'. Bound, the whole "Bertram Jessop" becomes the person (no stray "Jessop"),
        and the fuller name is kept as an alias for later turns."""
        from app import census_play, name_repair, world
        from app.db import connect

        person = self._person(0)
        text = ("A man looks up from a crate of bottles. "
                "\"Erm...I'm Bertram Jessop. Welcome to Thornhallow,\" he says gruffly, not making eye contact.")
        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        census_play._REPORT.value = None
        census_play._report()["bound"].append(f"Bertram -> {person['name']} (npc_op)")
        try:
            with play._census_on(), connect().closing() as conn:
                name_repair.swap_bound(conn, result, "I look around.", 27)
                conn.commit()
                aliases = name_repair.load_aliases(conn)
        finally:
            census_play._REPORT.value = None
        shipped = world._narration_text_of(result)
        self.assertIn(f"I'm {person['name']} [[{person['code']}]]. Welcome", shipped)
        self.assertNotIn("Jessop", shipped)
        self.assertEqual(aliases.get("Bertram Jessop", {}).get("npc_id"), int(person["id"]))

    # -- F2: places and introductions cut as people ---------------------------

    def test_a_name_before_a_landmark_noun_or_after_to_the_is_a_place(self):
        """census5 T60 (trace 000061): '"... Said something about delivering some important package to the Northcott
        Guildhall. That's all I know."' was asked about ("Northcott Guildhall"), answered 0 and cut."""
        from app import name_repair

        self.assertIn("northcott", name_repair.registry_words(), "the case is a registry name before a landmark")
        text = ("The keeper shrugs and sets down the cup. "
                "\"He's a merchant, passed through here a couple of days ago heading north. Said something about "
                "delivering some important package to the Northcott Guildhall. That's all I know.\"")
        shipped, _notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)

    def test_a_name_after_bound_for_is_a_place_and_a_slip_of_a_typed_place_too(self):
        """census5 T91 (trace 000092): '"Not tonight, thank you. I'm bound for Halfpenny Bride."' (the player had
        typed "Halfpenny Bridge") was cut as a person."""
        from app import census_play, name_repair
        from app.db import connect

        text = ("The jeweller looks up from his tray of rings. \"Not tonight, thank you. I'm bound for Halfpenny "
                "Bride.\" He bows his head and goes back to his work.")
        line = "\"I'm bound for Halfpenny Bridge. You're Edgar the jeweller?\" We walk on together along the road."
        shipped, _notes = self._repair(text, player_input=line)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        # A slip of a place the player typed on an earlier turn, or of a town of the map, is a place wherever it is.
        with connect().closing() as conn:
            conn.execute("INSERT INTO journal (turn, kind, content) VALUES (90, 'player', ?)",
                         ("I walk the road to Halfpenny Bridge.",))
            conn.commit()
            spot = census_play.spot_of(conn)
            look = name_repair.Lookup(conn, [], "I look around.", spot)
            town = next(p for p in look.places if len(p.split()) == 1 and len(p) >= 6)
        self.assertTrue(look.slip_of_place("Halfpenny Bride"))
        self.assertFalse(look.slip_of_place("Halfpenny Garrick"))
        self.assertTrue(name_repair._one_slip(town.lower(), town.lower()[:-1]))

    def test_a_self_introduction_is_left_for_the_binder_never_cut(self):
        """census5 T27 (trace 000028): '"Erm...I'm Bertram Jessop. Welcome to Thornhallow," he says gruffly, not
        making eye contact.' was asked about, answered 0 and cut, so the stranger's introduction vanished and the
        op's "Bertram" was then dropped as not shown. A self-introduction is a figure for the binder."""
        text = ("A broad man in a leather apron looks up from a crate of bottles. "
                "\"Erm...I'm Bertram Jessop. Welcome to Thornhallow,\" he says gruffly, not making eye contact.")
        shipped, notes = self._repair(text, npcs_ops=[{"name": "Bertram", "role": "wine seller"}])
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        left = [n for n in notes if n[:2] == ("name_repair", "left_for_binder")]
        self.assertEqual(left[0][2]["why"], "proposed")
        # With no op proposing him, still never cut: the prose readers hand him to the binder.
        shipped, notes = self._repair(text)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        left = [n for n in notes if n[:2] == ("name_repair", "left_for_binder")]
        self.assertEqual(left[0][2]["why"], "introduced")
        from app import world

        found = world._self_named_people(text, [r["name"] for r in self.people])
        self.assertEqual([f["name"] for f in found], ["Bertram Jessop"])


class CensusRun6(unittest.TestCase):
    """Census run 6 (2026-12-05, M3): a shop sign's words were filled with a person's name."""

    def setUp(self):
        from app import name_repair

        self.info = play._fresh()
        with play._census_on():
            play._seat()
        self.people = play._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")
        self.asked: list[str] = []
        self.previous = name_repair.set_pick_ask(lambda phase, prompt, n: self.asked.append(prompt) or "1")

    def tearDown(self):
        from app import name_repair

        name_repair.set_pick_ask(self.previous)

    def _repair(self, text: str, player_input: str = "I look around.") -> tuple[str, list]:
        from app import name_repair, world

        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}],
                  "_model_trace": [{"event": "request"}]}
        context = {"current_location": {"id": int(self.info["venue"]), "npcs": [dict(r) for r in self.people]}}
        with play._census_on(), play._notes() as notes:
            name_repair.repair_turn(result, player_input, context)
        return world._narration_text_of(result), notes

    def _add_place(self, name: str) -> None:
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("INSERT INTO locations (code, name, summary) VALUES ('LZ9', ?, '')", (name,))
            conn.commit()

    def test_a_signs_words_are_never_a_person(self):
        """T14 (trace 000015): 'A sign above the door reads "Thornhallow Jeweller - Fine Jewelry and Artisanal Goods."'
        was asked about as "Fine Jewelry", answered 6, and filled with Marjorie Stafford's name. "Fine" is a given
        name of a registry and a plain word; "Jewelry" is in no registry, but as a capitalised word joined to it the
        run counted as a sure name. Written text is skipped whole; a run whose only name word is a plain word, joined
        to words no registry holds, is not sure; a venue's title after its name and a dash is the venue's."""
        from app import name_repair

        self._add_place("Thornhallow Jeweller")
        text = ("The jeweller's door stands slightly ajar as you approach. "
                "A sign above the door reads \"Thornhallow Jeweller - Fine Jewelry and Artisanal Goods.\" "
                "Inside, glass cases glitter in the lamplight.")
        shipped, _notes = self._repair(text, "I walk to the jeweller's, or another shop I have not visited, and ask "
                                             "the keeper's name.")
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, text)
        # Each rule alone: the written span; the title after the venue's name; a plain-word run not sure.
        plaque = 'A plaque by the door says "Garrick Stone, Fine Wares".'
        self.assertEqual([plaque[a:b] for a, b in name_repair.written_spans(plaque)], ['"Garrick Stone, Fine Wares"'])
        self.assertEqual(name_repair.written_spans('He hands you a letter and says "Garrick waits by the well."'), [])
        untitled = ("The jeweller's door stands slightly ajar. Over it hangs Thornhallow Jeweller - Fine Jewelry. "
                    "The window is full of Fine Jewelry and old coins.")
        shipped, notes = self._repair(untitled)
        self.assertEqual(self.asked, [])
        self.assertEqual(shipped, untitled)
        left = [n[2]["name"] for n in notes if n[:2] == ("name_repair", "left_not_a_name")]
        self.assertIn("Fine Jewelry", left)

    def test_a_name_in_a_letter_handed_over_is_still_read(self):
        """The written-text rule needs the thing to be what reads: a speaker's quote after "a letter and says" is
        speech, and an unknown name in it is still asked about."""
        bad = _unused_names(1)[0]
        text = f"The keeper looks up. He hands you a letter and says \"{bad} waits by the well.\""
        self._repair(text)
        self.assertTrue(self.asked, "the name in the speech is asked about")


class Off(unittest.TestCase):
    def test_off_nothing_is_read_or_asked(self):
        from app import name_repair, world

        play._fresh()
        asked: list = []
        previous = name_repair.set_pick_ask(lambda *a: asked.append(a) or "1")
        try:
            out = play._play(narration="The room is warm and the fire is high. Odo wipes the bar and grins.")
        finally:
            name_repair.set_pick_ask(previous)
        self.assertEqual(asked, [])
        self.assertIn("Odo wipes the bar", world._narration_text_of(out.get("turn") or out))


if __name__ == "__main__":
    unittest.main()
