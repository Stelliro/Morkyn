"""People and who a line is to, from the sixth full staged 8B run (2026-11-23).

Evidence: playtest-runs/2026-11-23-full6/stage_<name>/run1/data/model_traces (trace file number = turn + 1).

items T3:              "I say to Merchant 1 @A" rolled persuasion against Merchant 2 (the word "merchant").
relationships T9:      "Are you Edwina? Millicent speaks well ..." to the fuller rolled against Millicent; Edwina
                       had faded at the market, so the line reached the partner.
relationships T10-T12: praise, an insult and an apology to Edwina wrote nothing.
fighting T3-T9:        Theobald (C) was merged into Merchant 1 (A); his record was deleted, C meant no one, and
                       "I punch Theobald @C" ran no attack.
map T3:                the guard said goodbye to walked into the shop with the player.
map T6:                "a figure ... It's Humphrey Tapley [[B]]" filed Figure 1 and left Humphrey in his shop.
relationships T3,
factions T11:          op names the prose never says took the figure of someone already here.
map T5:                NPC_NEW Humphrey Tapley ("B", "lamplighter", "Gage's Shop") stored "( lamplighter Gage's Shop )".
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged6-people-")))

from app import conversation, kind_acts, sketches, turn_dsl, unnamed, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.skill_checks import _check_with_opposition, _topic_only_codes  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _other_place(conn) -> int:
    row = conn.execute("SELECT id FROM locations WHERE id != ? ORDER BY id LIMIT 1", (_here(conn),)).fetchone()
    if row is not None:
        return int(row[0])
    conn.execute("INSERT INTO locations (code, name) VALUES ('L9', 'Outside')")
    return int(conn.execute("SELECT id FROM locations WHERE code = 'L9'").fetchone()[0])


def _person(conn, name: str, role: str, location_id: int, kind: str = "", sex: str = "") -> dict:
    shell = world.create_shell_npc(conn, location_id, presence="event_worthy", role=role, kind=kind, sex=sex,
                                   name=name)
    if name:
        conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


# --------------------------------------------------------------- 1. who a check is against

ITEMS_T3 = 'I say to Merchant 1 @A, "You were kind to greet a stranger and I respect that. Have you traded here long?"'
REL_T9 = ('I turn to the fuller nearby and say, "Good day to you. I am Maren. Are you Edwina? Millicent speaks well '
          'of this market\'s folk."')


def _ctx(npcs, conv):
    return {"current_location": {"id": 1, "npcs": npcs}, "locations": [{"id": 1, "npcs": npcs}],
            "conversation_turn": conv}


class TheTypedCodeIsTheOtherSide(unittest.TestCase):
    """items T3."""

    def test_the_tag_wins_over_a_shared_kind_word(self):
        npcs = [{"code": c, "name": n, "role": "merchant"} for c, n in
                [("A", "Sewal Yates"), ("B", "Merchant 2"), ("C", "Merchant 3"), ("D", "Merchant 4")]]
        conv = {"addressed": ["A"], "rule": "tag", "present": ["A", "B", "C", "D"]}
        check = _check_with_opposition("persuasion", ITEMS_T3.lower(), _ctx(npcs, conv), cased=ITEMS_T3)
        self.assertEqual(check["opposition"]["name"], "Sewal Yates")

    def test_a_name_still_decides_without_a_tag(self):
        npcs = [{"code": "A", "name": "Sewal Yates", "role": "merchant"},
                {"code": "B", "name": "Hob Carter", "role": "carter"}]
        line = 'I say to Hob, "Good day."'
        conv = {"addressed": ["B"], "rule": "name", "present": ["A", "B"]}
        check = _check_with_opposition("persuasion", line.lower(), _ctx(npcs, conv), cased=line)
        self.assertEqual(check["opposition"]["name"], "Hob Carter")


class ATopicIsNotTheOtherSide(unittest.TestCase):
    """relationships T9."""

    def test_millicent_in_the_quoted_words_is_a_topic(self):
        pool = [{"code": "A", "name": "Millicent Sowerby", "role": "guard", "pronouns": "she/her"},
                {"code": "C", "name": "Edwina", "role": "fuller", "pronouns": "she/her"}]
        self.assertEqual(_topic_only_codes(REL_T9, pool), {"A"})
        conv = {"addressed": ["C"], "rule": "name", "present": ["A", "C"]}
        check = _check_with_opposition("persuasion", REL_T9.lower(), _ctx(pool, conv), cased=REL_T9)
        self.assertEqual(check["opposition"]["name"], "Edwina")

    def test_the_faded_fuller_named_by_her_one_name_comes_back(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            _person(conn, "Millicent Sowerby", "guard", here, sex="female")
            edwina = _person(conn, "Edwina", "fuller", here, sex="female")
            sketches._fade(conn, conn.execute("SELECT * FROM npcs WHERE id = ?", (edwina["id"],)).fetchone(), 5,
                           {"faded": []})
            self.assertIsNone(conn.execute("SELECT 1 FROM npcs WHERE name = 'Edwina'").fetchone())
            back = sketches.revive_named_by_player(conn, REL_T9, 9)
            self.assertEqual(back, ["Edwina"])
            row = conn.execute("SELECT code, location_id FROM npcs WHERE name = 'Edwina'").fetchone()
            self.assertEqual((row["code"], int(row["location_id"])), (edwina["code"], here))

    def test_a_one_name_shared_by_someone_living_brings_no_one_back(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            gone = _person(conn, "Edwina", "fuller", here, sex="female")
            sketches._fade(conn, conn.execute("SELECT * FROM npcs WHERE id = ?", (gone["id"],)).fetchone(), 5,
                           {"faded": []})
            _person(conn, "Edwina Hale", "baker", here, sex="female")
            self.assertEqual(sketches.revive_named_by_player(conn, REL_T9, 9), [])


# --------------------------------------------------------------- 2. words with no check

REL_T10 = '"Your work must be hard on the hands, Edwina. I admire anyone who keeps at an honest trade. How did you come to it?"'
REL_T11 = 'I say sharply to Edwina, "Frankly, I think your cloth is poor and your prices are a swindle, and I will tell everyone so."'
REL_T12 = '"Forgive me, Edwina. That was unkind and untrue. Your wool is fine work, and I am sorry I spoke so."'


class WordsMoveStandingBothWays(unittest.TestCase):
    """relationships T10-T12: the tone is one small ask; a rude word mirrors a kind one."""

    def setUp(self):
        self.asked: list[str] = []
        self.answer = "kind"

        def ask(system, user):
            self.asked.append(user)
            return self.answer

        self.previous = kind_acts.set_ask(ask)

    def tearDown(self):
        kind_acts.set_ask(self.previous)

    def _edwina(self, conn):
        return _person(conn, "Edwina", "fuller", _here(conn), sex="female")

    def _affinity(self, conn, npc_id):
        from app.relationships import get_or_create_relationship

        return int(get_or_create_relationship(conn, npc_id).get("affinity") or 0)

    def test_the_three_recorded_lines(self):
        _start()
        with connect().closing() as conn:
            edwina = self._edwina(conn)
            code = edwina["code"]
            self.assertEqual(kind_acts.read(REL_T10, [code]), {})  # the word classes missed it
            start = self._affinity(conn, edwina["id"])
            kind_acts.record(conn, {}, REL_T10, {"addressed": [code]})
            praised = self._affinity(conn, edwina["id"])
            self.assertGreater(praised, start)
            self.assertIn("Edwina", self.asked[-1])
            self.answer = "rude"
            trust_before = int(conn.execute("SELECT trust FROM npcs WHERE id = ?", (edwina["id"],)).fetchone()[0] or 0)
            kind_acts.record(conn, {}, REL_T11, {"addressed": [code]})
            insulted = self._affinity(conn, edwina["id"])
            self.assertEqual(insulted, praised - 3)
            trust_after = int(conn.execute("SELECT trust FROM npcs WHERE id = ?", (edwina["id"],)).fetchone()[0] or 0)
            self.assertLess(trust_after, trust_before)
            self.answer = "kind"
            kind_acts.record(conn, {}, REL_T12, {"addressed": [code]})
            self.assertGreater(self._affinity(conn, edwina["id"]), insulted)

    def test_plain_words_move_nothing_even_with_a_thank_you(self):
        _start()
        with connect().closing() as conn:
            edwina = self._edwina(conn)
            self.answer = "plain"
            start = self._affinity(conn, edwina["id"])
            self.assertEqual(kind_acts.record(conn, {}, '"Thanks. Where is the well?"', {"addressed": [edwina["code"]]}),
                             [])
            self.assertEqual(self._affinity(conn, edwina["id"]), start)

    def test_rude_words_stop_at_the_floor(self):
        _start()
        with connect().closing() as conn:
            edwina = self._edwina(conn)
            self.answer = "rude"
            from app.relationships import get_or_create_relationship, update_relationship

            get_or_create_relationship(conn, edwina["id"])
            update_relationship(conn, edwina["id"], affinity_delta=-30 - self._affinity(conn, edwina["id"]),
                                reason="test")
            self.assertEqual(kind_acts.record(conn, {}, REL_T11, {"addressed": [edwina["code"]]}), [])
            self.assertEqual(self._affinity(conn, edwina["id"]), -30)

    def test_a_rolled_check_decides_and_nothing_is_asked(self):
        _start()
        with connect().closing() as conn:
            edwina = self._edwina(conn)
            rolled = {"skill_checks": [{"skill": {"category": "social"}, "outcome": "success"}]}
            self.assertEqual(kind_acts.record(conn, rolled, REL_T11, {"addressed": [edwina["code"]]}), [])
            self.assertEqual(self.asked, [])

    def test_with_no_model_the_word_classes_stand(self):
        kind_acts.set_ask(None)
        _start()
        with connect().closing() as conn:
            edwina = self._edwina(conn)
            written = kind_acts.record(conn, {}, '"Thank you, friend."', {"addressed": [edwina["code"]]})
            self.assertEqual([w["kind"] for w in written], ["word"])
            self.assertEqual(kind_acts.record(conn, {}, REL_T11, {"addressed": [edwina["code"]]}), [])


# --------------------------------------------------------------- 3. a merge keeps the shown code

class AMergeOrphansNoCode(unittest.TestCase):
    """fighting T3-T9."""

    def test_theobald_folded_into_merchant_1(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            merchant = _person(conn, "", "merchant", here, kind="Merchant")
            self.assertTrue(unnamed.still_numbered(merchant))
            theobald = _person(conn, "Theobald", "merchant", here, sex="male")
            src = conn.execute("SELECT * FROM npcs WHERE id = ?", (theobald["id"],)).fetchone()
            dst = conn.execute("SELECT * FROM npcs WHERE id = ?", (merchant["id"],)).fetchone()
            sketches.merge_into(conn, src, dst, 3, {"merged": [], "renames": {}})
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (merchant["id"],)).fetchone()
            self.assertEqual(row["name"], "Theobald")
            aliases = {str(r[0]) for r in conn.execute(
                "SELECT alias FROM aliases WHERE entity_type = 'npc' AND entity_code = ?", (merchant["code"],))}
            self.assertIn(merchant["name"], aliases)
            # The next turns' readers must not drop the record (T4 deleted it).
            sketches._faded(conn)
            sketches.revive_named_by_player(conn, "I punch Theobald @" + theobald["code"] + " in the stomach.", 9)
            self.assertEqual(sketches.code_now(conn, theobald["code"]), merchant["code"])
            line, renames = sketches.merged_codes_in_line(
                conn, "I turn on Theobald @" + theobald["code"] + ", draw back my fist and punch him hard in the face.")
            self.assertEqual(renames, {theobald["code"].upper(): merchant["code"].upper()})
            self.assertIn("@" + merchant["code"], line)
            self.assertNotEqual(world._next_alpha_code(conn).upper(), theobald["code"].upper())

    def test_a_held_code_is_left_alone(self):
        _start()
        with connect().closing() as conn:
            a = _person(conn, "Hob Carter", "carter", _here(conn))
            line = "I punch @" + a["code"] + "."
            self.assertEqual(sketches.merged_codes_in_line(conn, line), (line, {}))

    def test_a_new_person_on_a_freed_id_does_not_drop_a_faded_record(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            gone = _person(conn, "Linnet Warrender", "weaver", here, sex="female")
            sketches._fade(conn, conn.execute("SELECT * FROM npcs WHERE id = ?", (gone["id"],)).fetchone(), 5,
                           {"faded": []})
            newcomer = _person(conn, "Hob Carter", "carter", here)
            conn.execute("UPDATE npcs SET id = ? WHERE id = ?", (gone["id"], newcomer["id"]))
            names = [f["name"] for f in sketches._faded(conn)]
            self.assertIn("Linnet Warrender", names)


# --------------------------------------------------------------- 4. the guard left at the street

MAP_T3 = ("You say goodbye to Egbert Haverill [[A]]. The guard nods, his eyes lingering on you for a moment before he "
          "turns back to the street. You walk south down Old Key Road toward the shops and stalls that line its eastern "
          "side.\n\nA few paces later, you pass Gage's General Store. Its sign creaks in the morning breeze. The door is "
          "open; a bell jingles as you step inside.\n\nThe shop is dimly lit but well-stocked. Racks of clothing line one "
          "wall, while barrels and boxes of supplies fill the rest of the floor space. An older man looks up from "
          "polishing a set of iron pots behind the counter.\n\n\"Morning,\" he says with a nod. \"Looking for something "
          "in particular?\"")


class TheGuardStaysAtTheStreet(unittest.TestCase):
    """map T3: the focus row follows only when the prose after the leaving shows its kind."""

    def test_egbert_is_not_walked_into_the_shop(self):
        _start()
        with connect().closing() as conn:
            street = _here(conn)
            shop = _other_place(conn)
            egbert = _person(conn, "Egbert Haverill", "guard", street, kind="Guard", sex="male")
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (shop,))
            before = int(conn.execute("SELECT MAX(id) FROM npcs").fetchone()[0])
            result = {"npcs": [], "_figures": {"guard": {"figure": True}}}
            unnamed.file_figures(conn, result, MAP_T3, shop, before, turn=4, focus={egbert["code"]})
            row = conn.execute("SELECT location_id FROM npcs WHERE id = ?", (egbert["id"],)).fetchone()
            self.assertEqual(int(row["location_id"]), street)


# --------------------------------------------------------------- 5. Humphrey at the gate

MAP_T6 = ("You leave Gage's Shop [[L3]] and walk east through the quiet streets of Stookworth [[L2]], the first rays of "
          "morning sun illuminating the cobblestones beneath your feet. The town is still waking, its residents "
          "beginning to stir.\n\nAs you approach the ancient stone archway marking the exit from the city, a figure "
          "steps into view from an alley to your right. The man, dressed in simple traveler's garb, approaches with a "
          "wry smile on his face. \"Penny for your thoughts,\" he asks, his tone lighthearted yet curious.\n\nIt's "
          "Humphrey Tapley [[B]], Gage's lamplighter and waterskin seller, known throughout the region for his keen "
          "observations about those who pass through Stookworth [[L2]]. He eyes your worn leather boots and patched "
          "cotton tunic, taking in every detail of your appearance.")


class TheFigureIsHumphrey(unittest.TestCase):
    """map T6."""

    def test_humphrey_comes_to_the_gate_and_no_figure_is_minted(self):
        _start()
        with connect().closing() as conn:
            shop = _here(conn)
            gate = _other_place(conn)
            humphrey = _person(conn, "Humphrey Tapley", "lamplighter", shop, sex="male")
            conn.execute("INSERT INTO locations (code, name) VALUES ('L8', 'Stookworth')")
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (gate,))
            count = int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0])
            world._ensure_npcs_from_narration(conn, {"npcs": []}, MAP_T6, gate)
            row = conn.execute("SELECT location_id FROM npcs WHERE id = ?", (humphrey["id"],)).fetchone()
            self.assertEqual(int(row["location_id"]), gate)
            self.assertEqual(int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0]), count)

    def test_a_figure_with_no_known_name_is_still_filed(self):
        _start()
        with connect().closing() as conn:
            gate = _other_place(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (gate,))
            count = int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0])
            prose = MAP_T6.split("\n\nIt's")[0]
            world._ensure_npcs_from_narration(conn, {"npcs": []}, prose, gate)
            self.assertGreater(int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0]), count)


# --------------------------------------------------------------- 6. op names the prose never says

REL_T3 = ("“That sounds like long, hard work. Thank you for telling me. Is there anyone in this town I ought to be "
          "careful of? I ask as a friend,” you ask. You stand chatting with the market guard, Millicent Sowerby "
          "[[A]]. She's been on her beat for two weeks now and clearly takes it seriously.\n\nMillicent considers this a "
          "moment. Then she says:\n\n\"Best keep your eyes open. There's been bold thieves about these last days.\"")
FACTIONS_T11 = ("You enter Gilchrist's Lodge [[L3]], a modest inn with worn floorboards underfoot. The smell of roasting "
                "meat hangs in the air from the kitchen at the back. A middle-aged woman with graying hair tucked under "
                "a mobcap stands by the counter.\n\n\"Good morning,\" she greets you with a reserved nod. \"Payment "
                "first, then you can help yourself to whatever's left for breakfast.\"\n\nYou set down your pack and "
                "approach her.\n\n\"Rosamund Lowther, I want to stand with the River Guild against the Toll Wardens. Is "
                "there River Guild work to be had, a message or a parcel I could carry for them?\" you ask.\n\nThe "
                "scryer eyes you appraisingly. \"I've heard of those types before,\" she says.")


class AnUnshownNameTakesNoOnesFigure(unittest.TestCase):

    def _talking_to(self, conn, code):
        conversation.save_state(conn, {"target": [code], "present": [code], "why": "partner"})

    def test_the_market_guard_is_millicent(self):
        """relationships T3: "Edwina, fuller" from the op took Millicent's figure."""
        _start()
        with connect().closing() as conn:
            millicent = _person(conn, "Millicent Sowerby", "guard", _here(conn), sex="female")
            self._talking_to(conn, millicent["code"])
            npcs = [{"name": "Edwina", "role": "fuller", "code": None}]
            self.assertEqual(world._npcs_shown_in_prose(conn, npcs, REL_T3), [])

    def test_the_woman_at_the_counter_is_rosamund(self):
        """factions T11: "Aldric, Guild Master" took the woman the player addressed as @A."""
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            rosamund = _person(conn, "Rosamund Lowther", "scryer", here, sex="female")
            _person(conn, "Gwenllian", "drover at rest", here, sex="female")
            self._talking_to(conn, rosamund["code"])
            npcs = [{"name": "Aldric", "role": "Guild Master", "code": None}]
            self.assertEqual(world._npcs_shown_in_prose(conn, npcs, FACTIONS_T11), [])

    def test_a_stranger_beside_the_one_talked_to_still_takes_a_name(self):
        _start()
        with connect().closing() as conn:
            millicent = _person(conn, "Millicent Sowerby", "guard", _here(conn), sex="female")
            self._talking_to(conn, millicent["code"])
            prose = ("Millicent Sowerby [[A]] nods. A stout woman in a dyer's apron walks up to the stall beside you "
                     "and sets down a basket.")
            npcs = [{"name": "Edwina", "role": "dyer", "code": None}]
            self.assertEqual([n["name"] for n in world._npcs_shown_in_prose(conn, npcs, prose)], ["Edwina"])


# --------------------------------------------------------------- 7. op brackets are no role

class OpBracketsAreNoRole(unittest.TestCase):
    """map T5."""

    def _npc(self, op):
        turn = turn_dsl.parse_dsl_turn("===NAR===\nHe nods.\n\n===OPS===\n" + op)
        return (turn.get("npcs") or [{}])[0]

    def test_the_recorded_op(self):
        npc = self._npc('NPC_NEW: Humphrey Tapley ("B", "lamplighter", "Gage\'s Shop")')
        self.assertEqual(npc.get("name"), "Humphrey Tapley")
        self.assertEqual(npc.get("role"), "lamplighter")
        self.assertNotIn("(", json.dumps(npc))

    def test_a_bracket_inside_a_name_stays(self):
        npc = self._npc('NPC_NEW: "Old Tom (the ferryman)" ferryman')
        self.assertEqual(npc.get("name"), "Old Tom (the ferryman)")


if __name__ == "__main__":
    unittest.main()
