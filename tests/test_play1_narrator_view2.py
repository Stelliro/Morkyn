"""
The narrator view after four scripted 8B runs (Stell, 2026-12-15; app/narrator_view.py): three faults, fixed by class.

1. An engine repair wrote a stranger's real name into the story (run1 T3: "You wave at the innkeeper, Beatrix
   Fletcher." became "..., Cormac Coulter." by world._repair_role_name_drift, with the innkeeper unknown). No engine
   path writes the name of someone the player does not know: the repair writes what can be seen, bound by code
   ("the innkeeper [[B]]", a linked "innkeeper" on the page), the Clerk's and the attack's lines name them by label,
   and one net before the story is saved catches any other engine-written name.
2. The narrator copied the handle it was handed (run1 T5: "A woman (D) and a man (E), both in their fifties, are
   with you." shown as written). Where a reply comes back the handle is read as that person's code form.
3. An introduction under an invented name the engine could not tie to anyone stayed and later contradicted the real
   name (a-101 T1: "He introduces himself as Elric, the shopkeeper", two strangers in view). The existing pick ask is
   asked, with the people in view as they can be seen; a pick of one stranger puts their name in.

No model runs: the replies are fakes (app/llm.py ``_chat_content_unlocked``) or the whole draft is, and the pick is a
stand-in (name_repair.set_pick_ask).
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
import test_play1_answers3 as A3  # noqa: E402
import test_play1_narrator_view as NV  # noqa: E402
import test_play1_shown_as as A  # noqa: E402


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _reply_turn(line: str, draft: str) -> list[tuple[str, str]]:
    """One turn through the real pipeline whose draft reply is ``draft`` (prose and ops as the model wrote them)."""
    from app import llm, world

    calls: list[tuple[str, str]] = []

    def reply(system, user, **_kw):
        calls.append((str(system), str(user)))
        if "===NAR===" in user or "nar_ops" in user:
            return draft
        return "0"

    env = dict(S.WRITER_OFF)
    env["AI_RPG_CENSUS"] = "on"
    with mock.patch.dict(os.environ, env), mock.patch.object(llm, "_chat_content_unlocked", side_effect=reply):
        world.play_turn(line)
    return calls


def _page_text(text: str) -> str:
    view, _raw = A._page({"narration": text})
    return view["narration"]


def _label(row: dict) -> str:
    from app.narrator_view import _bare_label

    return _bare_label(NV._shown(row)["shown_as"])


class Setup(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.view = A3._in_view(self.seated)
        self.assertGreaterEqual(len(self.view), 2, "the street seats people in view")


class AnEngineRepairNamesNoStranger(Setup):
    def _unique_holder(self) -> dict:
        from app import world
        from app.db import connect

        with S._census_on(), connect().closing() as conn:
            for row in self.view:
                if row["role"] and len(world._role_holders(conn, row["role"], None)) == 1:
                    return row
        self.skipTest("no job held by one person in view on this street")

    def test_the_job_holders_name_is_their_role_and_code_and_the_page_links_the_role(self):
        """run1 T3, the line as the model wrote it, on the one holder of a job here."""
        from app import world
        from app.db import connect

        row = self._unique_holder()
        role, code = row["role"], row["code"].upper()
        with S._census_on(), S._notes() as notes, connect().closing() as conn:
            out, changes = world._repair_role_name_drift(conn, f"You wave at the {role}, Beatrix Fletcher.")
        self.assertEqual(out, f"You wave at the {role} [[{code}]].")
        self.assertNotIn(row["name"], out)
        self.assertEqual(changes[0]["to"], f"[[{code}]]")
        self.assertTrue([n for n in notes if n[:2] == ("census", "engine_line_label")], notes)
        with S._census_on():
            self.assertEqual(_page_text(out), f"You wave at the [[{code}|{role}]].")

    def test_a_known_holder_is_still_named_as_before(self):
        from app import world
        from app.db import connect

        row = self._unique_holder()
        NV._make_known(row)
        with S._census_on(), connect().closing() as conn:
            out, _changes = world._repair_role_name_drift(conn, f"You wave at the {row['role']}, Beatrix Fletcher.")
        self.assertEqual(out, f"You wave at the {row['role']}, {row['name']}.")

    def test_through_a_turn_the_saved_story_holds_no_name_and_nobody_is_learned(self):
        row = self._unique_holder()
        prose = f"You wave at the {row['role']}, Beatrix Fletcher. She nods to you and goes back to her work."
        with S._census_on():
            S._play(f"I wave at the {row['role']}.", prose)
        text = NV._prose()
        self.assertNotIn(row["name"], text)
        self.assertNotIn("Beatrix", text)
        self.assertIn(f"the {row['role']} [[{row['code'].upper()}]]", text)
        self.assertFalse(A3._known(row))

    def test_the_net_turns_an_engine_written_name_into_what_can_be_seen(self):
        from app import narrator_view
        from app.db import connect

        row, other = self.view[0], self.view[1]
        name, code = row["name"], row["code"].upper()
        label = _label(row)
        try:
            with narrator_view.scope(narrator_view.View([], {})):
                narrator_view.heard("You nod to her.")
            with S._census_on(), S._notes() as notes, connect().closing() as conn:
                paid, hit = narrator_view.hide_engine_names(conn, f"You pay {name} [[{code}]] two copper.")
                appos, _ = narrator_view.hide_engine_names(conn, f"You greet the {row['role']}, {name}.")
                opens, _ = narrator_view.hide_engine_names(conn, f"{name} [[{code}]] counts the coins.")
            self.assertEqual(paid, f"You pay {label} [[{code}]] two copper.")
            self.assertEqual(appos, f"You greet the {row['role']} [[{code}]].")
            self.assertEqual(opens, f"{label[:1].upper()}{label[1:]} [[{code}]] counts the coins.")
            self.assertEqual(hit, [code])
            self.assertTrue([n for n in notes if n[:2] == ("census", "hidden_name_caught")], notes)
            # A name the model wrote this turn is the person giving it: left.
            with narrator_view.scope(narrator_view.View([], {})):
                narrator_view.heard(f'"I\'m {name}," she says.')
            with S._census_on(), connect().closing() as conn:
                same, hit = narrator_view.hide_engine_names(conn, f'"I\'m {name} [[{code}]]," she says.')
            self.assertEqual(hit, [])
            self.assertIn(name, same)
            self.assertNotEqual(other["code"], row["code"])
        finally:
            with narrator_view.scope(None):
                pass

    def test_the_clerks_and_the_attacks_label_is_what_can_be_seen(self):
        from app import clerk_line
        from app.narrator_view import engine_ref

        row = self.view[0]
        name, code = row["name"], row["code"].upper()
        with S._census_on():
            said = clerk_line._label({"other": code}, {"other": {"code": code, "name": name}}, None)
            self.assertEqual(said, f"{_label(row)} [[{code}]]")
            self.assertEqual(engine_ref("the bandit", code), f"the bandit [[{code}]]", "already what can be seen")
            line = clerk_line._fill("{O} has no {I} to sell.", O=said, I="bread")
            self.assertTrue(line.startswith(_label(row)[:1].upper()), line)
        NV._make_known(row)
        with S._census_on():
            self.assertEqual(clerk_line._label({"other": code}, {"other": {"code": code, "name": name}}, None),
                             f"{name} [[{code}]]")


class TheHandleReadsBack(Setup):
    def test_the_handle_is_the_persons_code_form(self):
        from app.narrator_view import read_back

        line = "A woman (D) and a man (E), both in their fifties, are with you."
        self.assertEqual(read_back(line, {"D", "E"}),
                         "A woman [[D]] and a man [[E]], both in their fifties, are with you.")
        self.assertEqual(read_back("a woman (D) [[D]] waves.", {"D"}), "a woman [[D]] waves.")
        self.assertEqual(read_back("Option (Z) stays.", {"D"}), "Option (Z) stays.", "no one held back under Z")
        self.assertEqual(read_back(line, set()), line)

    def test_through_a_turn_no_letter_reaches_the_story(self):
        """run1 T5's line, on the two strangers in view here."""
        a, b = self.view[0], self.view[1]
        ca, cb = a["code"].upper(), b["code"].upper()
        prose = (f"{_label(a)[:1].upper()}{_label(a)[1:]} ({ca}) and {_label(b)} ({cb}), both in their fifties, are "
                 "with you. The street is busy and carts rattle past on the cobbles. " * 2).strip()
        with S._notes() as notes:
            _reply_turn("I look around and take in who is nearby.", "===NAR===\n" + prose + "\n===OPS===\n")
        text = NV._prose()
        self.assertNotIn(f"({ca})", text)
        self.assertNotIn(f"({cb})", text)
        self.assertIn(f"[[{ca}]]", text)
        with S._census_on():
            shown = _page_text(text)
        self.assertNotIn(f"({ca})", shown)
        self.assertIn(f"[[{ca}|", shown)
        self.assertTrue([n for n in notes if n[:2] == ("census", "handle_read_back")], notes)

    def test_an_op_naming_a_stranger_by_handle_is_that_stranger_not_a_new_name(self):
        """a-101's opening: NPC_NEW: NAME "a man (A)" was read as a non-person label and renamed "Emery"."""
        row = self.view[0]
        code = row["code"].upper()
        handle = f"{_label(row)} ({code})"
        before = S._rows("SELECT id, name FROM npcs ORDER BY id")
        prose = (f"{handle[:1].upper()}{handle[1:]} stands at the door beside you and nods. "
                 "Carts rattle past on the cobbles and a bell rings somewhere. " * 2).strip()
        draft = (f"===NAR===\n{prose}\n===OPS===\n"
                 f'NPC_NEW: NAME "{handle}" ROLE {row["role"] or "local"}\nCAST: present interacting {handle}\n')
        with S._notes() as notes:
            _reply_turn("I look around.", draft)
        self.assertEqual(S._rows("SELECT id, name FROM npcs ORDER BY id")[:len(before)], before)
        self.assertEqual(S._rows("SELECT name FROM npcs WHERE id = ?", row["id"])[0]["name"], row["name"])
        checks = " ".join(r["content"] for r in S._rows("SELECT content FROM journal WHERE kind = 'self_check'"))
        self.assertNotIn("Replaced non-person labels", checks)
        self.assertFalse([n for n in notes if n[:2] == ("npc", "unshown_person_not_filed")], notes)
        self.assertNotIn(row["name"], NV._prose())


A101_T1 = ('As you survey your surroundings, a man stands at the entrance to the general store beside you. "Good '
           'morning," he says with a friendly nod. "Looking for anything in particular?" He introduces himself as '
           'Elric, the shopkeeper.')


class AnIntroductionIsPicked(Setup):
    def _play(self, reply: str) -> tuple[list[str], list]:
        from app import name_repair

        asked: list[str] = []
        previous = name_repair.set_pick_ask(lambda phase, prompt, n: asked.append(prompt) or reply)
        try:
            with S._census_on(), S._notes() as notes:
                S._play("I look around and take in who is nearby.", A101_T1,
                        npcs=[{"name": "Elric", "role": "", "location": "here"}])
        finally:
            name_repair.set_pick_ask(previous)
        return asked, notes

    def test_one_stranger_picked_wears_their_own_name_and_it_is_told(self):
        picked = self.view[1]
        labels = [NV._shown(row)["shown_as"] for row in self.view]
        asked, notes = self._play("2")
        self.assertTrue(asked, notes)
        for row, label in zip(self.view, labels):
            self.assertNotIn(row["name"], asked[0], "the ask is shown what can be seen, never a name")
            self.assertIn(label, asked[0])
        text = NV._prose()
        self.assertNotIn("Elric", text)
        self.assertIn(f"introduces himself as {picked['name']}", text)
        self.assertTrue(A3._known(picked))
        fixed = [n[2] for n in notes if n[:2] == ("census", "invented_name_repaired")]
        self.assertTrue(fixed and fixed[0]["how"] == "picked" and fixed[0]["code"] == picked["code"].upper(), fixed)
        self.assertEqual(S._rows("SELECT name FROM npcs WHERE id = ?", picked["id"])[0]["name"], picked["name"])
        self.assertFalse(S._rows("SELECT id FROM npcs WHERE name LIKE '%Elric%'"))

    def test_no_pick_leaves_the_story_and_nobody_is_learned(self):
        asked, notes = self._play("0")
        self.assertTrue(asked, notes)
        text = NV._prose()
        self.assertIn("introduces himself as Elric", text)
        for row in self.view:
            self.assertFalse(A3._known(row))
            self.assertNotIn(row["name"], text)
        self.assertTrue([n for n in notes if n[:2] == ("census", "invented_name_unbound")], notes)

    def test_a_bind_the_records_settle_needs_no_ask(self):
        """a-101 T1's own bind: rule "venue" with one candidate (the one shopkeeper there): resolved, no ask."""
        from app import census_play, name_repair, world
        from app.db import connect

        person = self.view[1]
        census_play._REPORT.value = None
        census_play._report()["bound"].append(f"Elric -> {person['name']} (npc_op)")
        census_play._report().setdefault("sure", []).append("Elric")
        asked: list = []
        previous = name_repair.set_pick_ask(lambda *a: asked.append(a) or "1")
        result = {"narration": A101_T1, "narration_segments": [{"label": "scene", "text": A101_T1}]}
        try:
            with S._census_on(), S._notes() as notes, connect().closing() as conn:
                name_repair.swap_bound(conn, result, "I look around.", 2)
                conn.commit()
        finally:
            census_play._REPORT.value = None
            name_repair.set_pick_ask(previous)
        self.assertEqual(asked, [])
        self.assertIn(f"introduces himself as {person['name']}", world._narration_text_of(result))
        self.assertTrue(A3._known(person))
        self.assertTrue([n for n in notes if n[:2] == ("census", "invented_name_repaired")
                         and n[2]["how"] == "picked"], notes)


# b-202 T5 (controlled run, 2026-12-15): "I study @A closely ..." and the old man answers "I'm Thackeray, the town's
# finest tailor."; the binder had guessed someone else and the pick ask's reply was cut before its number.
B202_T5 = ('{who} looks up at you and smiles slightly. "I\'m Thackeray, the town\'s finest tailor. What brings you to '
           'my humble workshop?"')


class TheOnePointedAtIntroducesThemselves(Setup):
    def _pronoun(self, row: dict) -> str:
        return str(S._rows("SELECT pronouns FROM npcs WHERE id = ?", row["id"])[0]["pronouns"] or "").split("/")[0]

    def _play(self, row: dict, who: str, reply: str = "0") -> tuple[list, list]:
        from app import name_repair

        asked: list = []
        previous = name_repair.set_pick_ask(lambda phase, prompt, n: asked.append((prompt, n)) or reply)
        try:
            with S._census_on(), S._notes() as notes:
                S._play(f"I study @{row['code']} closely to work out what they do for a living.",
                        B202_T5.format(who=who), npcs=[{"name": "Thackeray", "role": "", "location": "here"}])
        finally:
            name_repair.set_pick_ask(previous)
        return asked, notes

    def test_the_person_the_line_pointed_at_wears_their_own_name_with_no_ask(self):
        row = self.view[0]
        asked, notes = self._play(row, "The figure")
        text = NV._prose()
        fixed = [n[2] for n in notes if n[:2] == ("census", "invented_name_repaired")]
        self.assertTrue(fixed and fixed[0]["how"] == "addressed" and fixed[0]["code"] == row["code"].upper(),
                        (fixed, notes))
        self.assertEqual(asked, [], "the engine's own record settles it: no ask")
        self.assertNotIn("Thackeray", text)
        self.assertIn(f"I'm {row['name']}", text)
        self.assertTrue(A3._known(row))
        for other in self.view[1:]:
            self.assertFalse(A3._known(other))
        self.assertEqual(S._rows("SELECT name FROM npcs WHERE id = ?", row["id"])[0]["name"], row["name"])

    def test_words_of_the_other_sex_beside_the_quote_are_not_the_one_pointed_at(self):
        row = next((r for r in self.view if self._pronoun(r) in ("he", "she")), None)
        if row is None:
            self.skipTest("nobody in view with he or she")
        who = "She" if self._pronoun(row) == "he" else "He"
        asked, notes = self._play(row, who)
        self.assertTrue([n for n in notes if n[:2] == ("census", "pointed_not_the_speaker")], notes)
        self.assertFalse([n for n in notes if n[:2] == ("census", "invented_name_repaired")
                          and n[2]["how"] == "addressed"], notes)
        self.assertFalse(A3._known(row))

    def test_the_introduction_pick_has_room_for_a_sentence_answer(self):
        from app import name_repair

        self.assertGreaterEqual(name_repair.INTRO_PICK_TOKENS, 12)
        self.assertEqual(name_repair.read_pick("The sentence is about number 2.", 5), 2)
        row = next((r for r in self.view if self._pronoun(r) in ("he", "she")), None)
        if row is None:
            self.skipTest("nobody in view with he or she")
        who = "She" if self._pronoun(row) == "he" else "He"
        asked, _notes = self._play(row, who)  # the pointed-at rule steps aside, so the ask is made
        self.assertTrue(asked and asked[0][1] == name_repair.INTRO_PICK_TOKENS, asked)


if __name__ == "__main__":
    unittest.main()
