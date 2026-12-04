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


def _unused_names(count: int) -> list[str]:
    """Given names from the registries that nobody in this save wears and that are no common word."""
    from app import name_registry, name_repair
    from app.db import connect

    with connect().closing() as conn:
        taken = set()
        for (name,) in conn.execute("SELECT name FROM npcs"):
            taken |= {w.lower() for w in str(name).split()}
        for (name,) in conn.execute("SELECT name FROM cast"):
            taken |= {w.lower() for w in str(name).split()}
        for (name,) in conn.execute("SELECT name FROM locations"):
            taken |= {w.lower() for w in str(name).split()}
    out: list[str] = []
    for given in name_registry.given_names("common", "medieval", "male"):
        low = given.lower()
        if low in taken or low in name_repair._COMMON_OPENERS or not given.isalpha() or len(given) < 4:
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

    def _repair(self, text: str, player_input: str = "I look around.", traced: bool = True) -> tuple[str, list, list]:
        from app import name_repair, world

        result = {"narration": text, "narration_segments": [{"label": "scene", "text": text}]}
        if traced:
            result["_model_trace"] = [{"event": "request"}]
        with play._census_on(), play._notes() as notes:
            repairs = name_repair.repair_turn(result, player_input, self._context())
        return world._narration_text_of(result), repairs, notes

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
