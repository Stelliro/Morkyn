"""
What the narrator is handed of a person whose name the player does not know (Stell, 2026-12-15, app/narrator_view.py).

Asked whether the narrator should be handed what can be seen ("a woman", her tag) for people whose name the player
does not know, so the name comes out only when she gives it, Stell: "yes". With the census on, every model call made
while a turn's narration is written gets the stranger's label and code in place of the name; the name is left in on
the turn the player asks it or gives their own; a name the story invents is put right only when the engine can tell
whose it is, and never renames anyone. With the census off nothing the narrator is sent changes.

No model runs: the model's replies are fakes at app/llm.py ``_chat_content_unlocked`` (so the real draft, verifier and
repair calls are built and captured), or the whole draft is a fake as in tests/test_play1_shown_as.py.
"""
from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)
import test_play1_answers3 as A3  # noqa: E402
import test_play1_shown_as as A  # noqa: E402

STREET = ("You stand in the street. Carts pass and a bell rings somewhere. " * 6).strip()


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _real_turn(line: str, prose: str = STREET, census: bool = True) -> list[tuple[str, str]]:
    """One turn through the real narrator pipeline; every message the model is sent, in order."""
    from app import llm, world

    calls: list[tuple[str, str]] = []

    def reply(system, user, **_kw):
        calls.append((str(system), str(user)))
        if "===NAR===" in user or "nar_ops" in user:
            return "===NAR===\n" + prose + "\n===OPS===\n"
        return "0"

    env = dict(S.WRITER_OFF)
    env["AI_RPG_CENSUS"] = "on" if census else "off"
    with mock.patch.dict(os.environ, env), mock.patch.object(llm, "_chat_content_unlocked", side_effect=reply):
        world.play_turn(line)
    return calls


def _draft(calls: list[tuple[str, str]]) -> str:
    drafts = [s + "\n" + u for s, u in calls if "===NAR===" in u or "nar_ops" in u]
    return drafts[0] if drafts else ""


def _cast(row: dict) -> tuple[str, str]:
    got = S._rows("SELECT given, family FROM cast WHERE id = ?", row["cast_id"])
    return (str(got[0]["given"] or ""), str(got[0]["family"] or "")) if got else ("", "")


def _other_words() -> set[str]:
    """Words of the place names and the player's names: a stranger's family name can be a shop's name too."""
    from app import unmet_names as U
    from app.db import connect

    with connect().closing() as conn:
        phrases = U._place_names(conn) + U._player_names(conn)
    return {w.lower() for p in phrases for w in re.findall(r"[\w'’]+", str(p))}


def _name_bits_in(text: str, row: dict, skip: set[str]) -> list[str]:
    """Any part of this person's name in the text (the full name always; a single word unless a place has it)."""
    hits = []
    if re.search(r"\b" + re.escape(row["name"]) + r"\b", text):
        hits.append(row["name"])
    for word in {*row["name"].split(), *_cast(row)}:
        if len(word) > 2 and word.lower() not in skip and re.search(r"\b" + re.escape(word) + r"\b", text):
            hits.append(word)
    return hits


def _make_known(row: dict) -> None:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        state = census_play.load_state(conn)
        state["known"] = sorted({str(c) for c in state.get("known") or []} | {str(row["cast_id"])})
        census_play.save_state(conn, state)
        conn.commit()


def _shown(row: dict) -> dict:
    with S._census_on():
        view, _raw = A._page()
    return A._people_by_code(view)[row["code"].upper()]


class WhatTheNarratorIsHanded(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.view = A3._in_view(self.seated)
        self.assertGreaterEqual(len(self.view), 2, "the street seats people in view")

    def test_no_part_of_a_strangers_name_in_any_message_but_label_code_and_role_are(self):
        strangers = self.view
        with S._notes() as notes:
            calls = _real_turn("I look around the street and ask the nearest woman what is for sale.")
        self.assertGreaterEqual(len(calls), 2, "the draft and at least one later call (retry / repair) are captured")
        skip = _other_words()
        for i, (system, user) in enumerate(calls):
            for row in strangers:
                self.assertEqual(_name_bits_in(system + "\n" + user, row, skip), [], f"call {i}: {row['code']}")
        draft = _draft(calls)
        for row in strangers:
            label = _shown(row)["shown_as"]
            code = row["code"].upper()
            self.assertRegex(draft, r'"code":\s*"' + code + '"', "the code stays, so two strangers stay apart")
            self.assertIn(label, draft)
            if row.get("role"):
                self.assertIn(row["role"], draft, "what they do stays")
        held = [n[2] for n in notes if n[:2] == ("census", "names_held_back")]
        self.assertTrue(held, notes)
        self.assertTrue({r["code"].upper() for r in strangers} <= set(held[0]["codes"]), held)

    def test_a_known_persons_name_is_handed_as_before(self):
        stranger, known = self.view[0], self.view[1]
        _make_known(known)
        with S._notes() as notes:
            calls = _real_turn("I look around the street and ask the nearest woman what is for sale.")
        draft = _draft(calls)
        self.assertIn(known["name"], draft)
        skip = _other_words() | {w.lower() for w in known["name"].split()}
        for system, user in calls:
            self.assertEqual(_name_bits_in(system + "\n" + user, stranger, skip), [])
        held = [n[2] for n in notes if n[:2] == ("census", "names_held_back")]
        self.assertTrue(held and stranger["code"].upper() in held[0]["codes"], held)
        self.assertNotIn(known["code"].upper(), held[0]["codes"])

    def test_two_strangers_who_look_alike_are_told_apart_by_their_code(self):
        from app import narrator_view
        from app.db import connect

        with S._census_on(), connect().closing() as conn:
            view = narrator_view.build(conn)
        a, b = self.view[0], self.view[1]
        out = view.text(f'[{{"name": "{a["name"]}", "code": "{a["code"]}"}}, '
                        f'{{"name": "{b["name"]}", "code": "{b["code"]}"}}]')
        self.assertNotIn(a["name"], out)
        self.assertNotIn(b["name"], out)
        self.assertIn(f'"name": "{_shown(a)["shown_as"]}", "code": "{a["code"]}"', out)
        self.assertIn(f'"name": "{_shown(b)["shown_as"]}", "code": "{b["code"]}"', out)
        self.assertEqual(view.held, {a["code"].upper(), b["code"].upper()})

    def test_a_known_person_who_shares_a_given_name_with_a_stranger_is_untouched(self):
        from app import narrator_view
        from app.db import connect

        stranger, known = self.view[0], self.view[1]
        given, _family = _cast(stranger)
        self.assertTrue(given)
        twin = f"{given} Hollowmere"
        with connect().closing() as conn:
            conn.execute("UPDATE npcs SET name = ? WHERE id = ?", (twin, known["id"]))
            conn.execute("UPDATE cast SET name = ?, given = ?, family = 'Hollowmere' WHERE id = ?",
                         (twin, given, known["cast_id"]))
            conn.commit()
        _make_known(known)
        with S._census_on(), connect().closing() as conn:
            view = narrator_view.build(conn)
        out = view.text(f"{twin} nods. {stranger['name']} waves. {given} laughs.")
        self.assertIn(f"{twin} nods.", out, "the known person's full name is kept whole")
        self.assertNotIn(stranger["name"], out)
        self.assertIn(f"{given} laughs.", out, "a given name a known person carries is never swapped alone")

    def test_with_the_census_off_every_message_is_sent_byte_for_byte(self):
        from app import narrator_view

        seen: list[tuple[tuple[str, str], tuple[str, str]]] = []
        real = narrator_view.apply

        def spy(system, user):
            out = real(system, user)
            seen.append(((system, user), out))
            return out

        with mock.patch.object(narrator_view, "apply", side_effect=spy):
            calls = _real_turn("I look around the street and ask the nearest woman what is for sale.", census=False)
        self.assertTrue(calls and seen)
        for given, out in seen:
            self.assertEqual(given, out)
        self.assertIsNone(narrator_view.current())


class TheNameComesOutWhenGiven(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.view = A3._in_view(self.seated)
        self.assertGreaterEqual(len(self.view), 2)
        self.one, self.other = self.view[0], self.view[1]
        self.code = self.one["code"].upper()

    def test_the_name_asked_is_handed_and_the_story_tells_it_then_it_is_known(self):
        name = self.one["name"]
        prose = f'The woman [[{self.code}]] smiles. "I\'m {name}," she says. "And you?"'
        with S._notes() as notes:
            calls = _real_turn(f"I greet @{self.code} and ask her for her name.", prose)
        self.assertTrue([n for n in notes if n[:2] == ("census", "name_offered") and n[2]["code"] == self.code
                         and n[2]["why"] == "asked"], notes)
        draft = _draft(calls)
        self.assertIn(name, draft, "the asked person's name is left in what the narrator is handed")
        skip = _other_words() | {w.lower() for w in name.split()}
        self.assertEqual(_name_bits_in(draft, self.other, skip), [], "everyone else stays a stranger")
        self.assertTrue(A3._known(self.one))
        shown = _shown(self.one)
        self.assertEqual(shown["name"], name)
        self.assertEqual(S._rows("SELECT name FROM npcs WHERE id = ?", self.one["id"])[0]["name"], name)
        # The turn after: known, so handed by name like anyone known; the other stranger still is not.
        calls = _real_turn(f"I nod to @{self.code}.")
        self.assertIn(name, _draft(calls))
        for system, user in calls:
            self.assertEqual(_name_bits_in(system + "\n" + user, self.other, skip), [])

    def test_the_players_own_name_given_leaves_theirs_in(self):
        with S._notes() as notes:
            calls = _real_turn(f"I greet @{self.code}. \"My name is Wren Ashcombe.\"")
        offered = [n[2] for n in notes if n[:2] == ("census", "name_offered")]
        self.assertTrue(offered and offered[0]["code"] == self.code and offered[0]["why"] == "own_name_given",
                        offered)
        self.assertIn(self.one["name"], _draft(calls))

    def test_a_name_only_an_engine_line_carries_is_not_told_by_the_story(self):
        """A clerk's or an attack's line may carry the stored name; the person has not given it."""
        from app import narrator_view

        narration = f"You pay {self.one['name']} [[{self.code}]] two copper. She nods."
        self.assertTrue(A3._written("I pay her.", narration), "no model call on record: read as before")
        try:
            with narrator_view.scope(narrator_view.View([], {})):
                narrator_view.heard("She nods.")
            with S._notes() as notes:
                self.assertEqual(A3._written("I pay her.", narration), [])
            self.assertTrue([n for n in notes if n[:2] == ("census", "name_not_from_story")], notes)
            with narrator_view.scope(narrator_view.View([], {})):
                narrator_view.heard(f"You pay {self.one['name']} [[{self.code}]] two copper.")
            self.assertTrue(A3._written("I pay her.", narration), "the model wrote it: told")
        finally:
            with narrator_view.scope(None):
                pass

    def test_a_name_asked_and_not_given_is_not_added_and_stays_unknown(self):
        prose = f'The woman [[{self.code}]] only shrugs and turns back to her work.'
        with S._notes() as notes:
            _real_turn(f"I greet @{self.code} and ask her for her name.", prose)
        text = _prose()
        self.assertNotIn("The name is", text)
        self.assertNotIn(self.one["name"], text)
        self.assertFalse(A3._known(self.one))
        self.assertTrue([n for n in notes if n[:2] == ("census", "name_not_given")], notes)
        self.assertNotEqual(_shown(self.one)["name"], self.one["name"])


def _prose() -> str:
    return str(S._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"])


class ANameTheStoryInvents(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.view = A3._in_view(self.seated)
        self.assertGreaterEqual(len(self.view), 2)
        self.one = self.view[0]
        self.code = self.one["code"].upper()

    def _unchanged(self):
        for row in self.seated:
            self.assertEqual(S._rows("SELECT name FROM npcs WHERE id = ?", row["id"])[0]["name"], row["name"])
        self.assertFalse(S._rows("SELECT id FROM npcs WHERE name LIKE '%Maren%'"), "no one is made Maren")

    def test_her_own_introduction_beside_her_code_is_put_right_and_she_is_known(self):
        prose = f'A woman [[{self.code}]] wipes her hands on her apron. "I\'m Maren," she says. "What can I do?"'
        with S._census_on(), S._notes() as notes:
            S._play(f"I greet @{self.code}.", prose)
        text = _prose()
        self.assertNotIn("Maren", text)
        self.assertIn(f"I'm {self.one['name']}", text)
        self.assertTrue(A3._known(self.one))
        fixed = [n[2] for n in notes if n[:2] == ("census", "invented_name_repaired")]
        self.assertTrue(fixed and fixed[0]["code"] == self.code and fixed[0]["was"] == "Maren", fixed)
        self._unchanged()

    def test_an_introduction_the_engine_cannot_tie_to_anyone_is_left_and_nothing_is_learned(self):
        prose = 'Someone nearby wipes her hands on her apron. "I\'m Maren," she says. "What can I do?"'
        # The line points at nobody: a line that tags one stranger settles it (the one pointed at answers,
        # tests/test_play1_narrator_view2.py TheOnePointedAtIntroducesThemselves).
        with S._census_on(), S._notes() as notes:
            S._play("I look around.", prose)
        text = _prose()
        self.assertIn("I'm Maren", text, "the prose is left alone")
        for row in self.view:
            self.assertFalse(A3._known(row), row["code"])
            self.assertNotIn(row["name"], text)
        self.assertTrue([n for n in notes if n[:2] == ("census", "invented_name_unbound")], notes)
        self.assertFalse([n for n in notes if n[:2] == ("census", "invented_name_repaired")], notes)
        self._unchanged()

    def test_a_label_in_the_prose_is_not_turned_into_her_real_name(self):
        """The prose repairs that write a stored name before a code (llm._repair_entity_names_in_turn) leave a
        stranger's label: writing her name in would tell it for her."""
        prose = f'A woman [[{self.code}]] wipes her hands on her apron and nods to you.'
        _real_turn(f"I greet @{self.code}.", prose)
        text = _prose()
        self.assertNotIn(self.one["name"], text)
        for word in _cast(self.one):
            if word and word.lower() not in _other_words():
                self.assertNotIn(word, text)
        self.assertFalse(A3._known(self.one))


if __name__ == "__main__":
    unittest.main()
