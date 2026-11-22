"""People and talk from the fourth full staged 8B run (build 573f3a7, 2026-11-23).

Evidence: playtest-runs/2026-11-22-full4/stage_<name>/run1/data/model_traces (trace file number = turn + 1).

people T5:  the plain follow-up to Matilda @A left the target on Amice Cropper (D), who only waved from across
            the square (why "revealed").
people T1:  NPC_NEW "Ursula Hazelrigg, wet nurse and healer, neutral attitude" was redrawn "Emmot"; the prose's
            "She introduces herself as Ursula Hazelrigg" filed no one under her name.
people T4:  Woman 1 was renamed "Matilda" from an op; the prose never said the name.
magic T10:  NPC_NEW "Wenna Moorcroft" ROLE "spice seller" made the alewife the spice seller beside Arnulf.
map T3/T17, skills T3/T9, factions T4: thanks, help, a gift and a friendship line moved no standing.
factions T8: "B is in her mid-forties" (a bare code as a name).
relationships T6: "Mabel Wadley [[A]] (code A) already said:" and its list in the prose.
relationships T7: SKILL: DELTA 0, "partial success" filed a skill "Partial Success".
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged4-people-")))

from app import conversation, kind_acts, prose_state, turn_dsl, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": "Cinderford Market",
                             "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _numbered(conn, kind: str, role: str = "") -> dict:
    shell = world.create_shell_npc(conn, _here(conn), presence="event_worthy", role=role or kind.lower(), kind=kind)
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _named(conn, name: str, role: str) -> dict:
    world._upsert_npc(conn, {"name": name, "role": role, "location": "L1"})
    return dict(conn.execute("SELECT * FROM npcs WHERE name = ?", (name,)).fetchone())


PEOPLE_T5_LINE = '"And what would you do if you got it?"'
PEOPLE_T5_PROSE = (
    "“And what would you do if you got it?” you ask. You chat with Matilda [[A]], the cart driver. This "
    "market is full of secrets and hidden deals – but so are people's lives. A familiar face catches your eye "
    "across the bustling market square: that's Amice Cropper [[D]], the familiar keeper who helped you with that "
    "strange music box last night at the tavern. She waves over, her dark cloak billowing in the morning breeze as "
    "she makes her way through the crowds. As Matilda [[A]] waits for your answer, her smile remains friendly but "
    "expectant. Across the square, Amice waves more insistently now, her expression warm and welcoming as she draws "
    "nearer."
)


class NewcomerDoesNotTakeTheTarget(unittest.TestCase):
    """people T5."""

    def _context(self):
        npcs = [{"id": i + 1, "code": c, "name": n} for i, (c, n) in enumerate(
            [("A", "Matilda"), ("B", "Man 1"), ("C", "Woman 2"), ("D", "Amice Cropper")])]
        return {"current_location": {"id": 1, "code": "L1"}, "locations": [{"id": 1, "code": "L1", "npcs": npcs}],
                "party": [], "aliases": [], "settings": {}}

    def _state(self, resolution):
        previous = {"version": 1, "turn": 5, "location": "L1", "here": ["A", "B", "C", "D"], "present": ["A", "C"],
                    "target": ["A"], "group": False, "why": "partner", "revealed": [], "last_speaker": "",
                    "partner": ["A"], "chosen": False}
        return conversation.next_state(
            previous, context=self._context(), resolution=resolution,
            scene_before={"present": ["A", "C"], "interacting": ["A"]}, scene_after={},
            scene_cast={"present": ["D"], "interacting": []},
            narration=PEOPLE_T5_PROSE, player_input=PEOPLE_T5_LINE, turn=6)

    def test_the_partner_keeps_the_target_and_the_newcomer_is_present(self):
        state = self._state({"addressed": ["A"], "group": False})
        self.assertEqual(state["target"], ["A"])
        self.assertIn("D", state["present"])

    def test_with_no_one_addressed_the_newcomer_is_still_turned_to(self):
        state = self._state({"addressed": [], "group": False})
        self.assertEqual(state["target"], ["D"])
        self.assertEqual(state["why"], "revealed")


PEOPLE_T1_OPS = (
    "===NAR===\nA middle-aged woman approaches you.\n\n===OPS===\n"
    'NPC_NEW:"Ursula Hazelrigg, wet nurse and healer, neutral attitude"\n'
)
PEOPLE_T1_PROSE = (
    "“Who is here?” you ask. The air is brisk and fresh with the scent of freshly baked bread and the earthy "
    "aroma of animal hides for sale. \"Speak true,\" someone calls out from the crowd as they notice you. You "
    "recognize it's a common greeting in this town. A middle-aged woman with a kind face approaches you, her hands "
    "busy folding linens. She introduces herself as Ursula Hazelrigg, a wet nurse and healer. Ursula smiles warmly, "
    "\"There's always need here.\""
)


class ANameToldIsFiled(unittest.TestCase):
    """people T1."""

    def test_the_comma_packed_op_reads_name_job_and_attitude(self):
        turn = turn_dsl.parse_dsl_turn(PEOPLE_T1_OPS)
        npc = turn["npcs"][0]
        self.assertEqual(npc["name"], "Ursula Hazelrigg")
        self.assertEqual(npc["role"], "wet nurse and healer")
        self.assertEqual(npc["attitude"], "neutral")

    def test_a_self_introduction_in_the_prose_files_her_by_name(self):
        _start()
        with connect().closing() as conn:
            result = {"npcs": []}
            world._ensure_npcs_from_narration(conn, result, PEOPLE_T1_PROSE, _here(conn))
            names = [str(r[0]) for r in conn.execute("SELECT name FROM npcs").fetchall()]
            self.assertIn("Ursula Hazelrigg", names)
            # The kind-faced woman the next sentence names is her, not a second row.
            self.assertNotIn("Woman 1", names)


class AnUnshownNameIsAnAlias(unittest.TestCase):
    """people T4."""

    def test_an_op_name_the_prose_never_said_keeps_the_label(self):
        _start()
        with connect().closing() as conn:
            woman = _numbered(conn, "Woman", role="carter")
            world._upsert_npc(conn, {"name": "Matilda", "code": woman["code"], "role": "carter",
                                     "_name_shown": False})
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (woman["id"],)).fetchone()
            self.assertEqual(row["name"], "Woman 1")
            alias = conn.execute("SELECT entity_code FROM aliases WHERE alias = 'Matilda'").fetchone()
            self.assertEqual(alias["entity_code"], woman["code"])
            self.assertEqual(int(conn.execute("SELECT COUNT(*) FROM npcs").fetchone()[0]), 1)

    def test_a_name_the_prose_shows_still_renames(self):
        _start()
        with connect().closing() as conn:
            woman = _numbered(conn, "Woman", role="carter")
            world._upsert_npc(conn, {"name": "Matilda", "code": woman["code"], "role": "carter",
                                     "_name_shown": True})
            row = conn.execute("SELECT name FROM npcs WHERE id = ?", (woman["id"],)).fetchone()
            self.assertEqual(row["name"], "Matilda")


class ARoleIsNotAnothersRole(unittest.TestCase):
    """magic T10."""

    def test_the_alewife_keeps_her_trade_beside_the_spice_seller(self):
        _start()
        with connect().closing() as conn:
            wenna = _named(conn, "Wenna Moorcroft", "alewife")
            _named(conn, "Arnulf Lockwood", "spice seller")
            world._upsert_npc(conn, {"name": "Wenna Moorcroft", "role": "spice seller", "location": "L1"})
            row = conn.execute("SELECT role FROM npcs WHERE id = ?", (wenna["id"],)).fetchone()
            self.assertEqual(row["role"], "alewife")

    def test_a_new_trade_nobody_here_holds_still_lands(self):
        _start()
        with connect().closing() as conn:
            wenna = _named(conn, "Wenna Moorcroft", "alewife")
            world._upsert_npc(conn, {"name": "Wenna Moorcroft", "role": "brewer", "location": "L1"})
            row = conn.execute("SELECT role FROM npcs WHERE id = ?", (wenna["id"],)).fetchone()
            self.assertEqual(row["role"], "brewer")


MAP_T3 = ('I turn back to @A at the lodge door. "Marge, thank you for the welcome. Here, let me stack that firewood '
          'by your hearth, it is the least I can do for your kindness."')
MAP_T17 = ('I turn to @A and say, "It\'s me again, Marge. The east road was rough, a bandit tried to rob me. Thank you '
           'for your welcome this morning, it meant a lot. Here, a gift for your kindness." I give @A one waterskin.')
SKILLS_T3 = ('I help @A round up two geese that have strayed into the ditch, moving slowly so I don\'t spook them. '
             '"Let me help you, Philippa. You\'ve been kind to a stranger."')
SKILLS_T9 = ('I thank @A warmly. "Philippa, you were the first kind face I met on this road. If your geese stray '
             'again, call for me and I\'ll come."')
FACTIONS_T4 = ('"Thank you, @A. You\'ve been kind to a stranger, and I\'d be glad to call you a friend," I say, and '
               'offer her my hand.')


class KindActsMoveStanding(unittest.TestCase):
    """map T3, T17; skills T3, T9; factions T4."""

    def test_the_recorded_lines_read_as_kind_acts(self):
        self.assertEqual(kind_acts.read(MAP_T3, ["A"]), {"A": "word"})
        self.assertEqual(kind_acts.read(MAP_T17, ["A"], ["A"]), {"A": "gift"})
        self.assertEqual(kind_acts.read(SKILLS_T3, ["A"]), {"A": "help"})
        self.assertEqual(kind_acts.read(SKILLS_T9, ["A"]), {"A": "word"})
        self.assertEqual(kind_acts.read(FACTIONS_T4, ["A"]), {"A": "word"})

    def test_plain_lines_and_asking_for_help_are_no_kindness(self):
        self.assertEqual(kind_acts.read('"Which way are the shops?" I ask @A.', ["A"]), {})
        self.assertEqual(kind_acts.read("I ask @A for help with my pack.", ["A"]), {})
        self.assertEqual(kind_acts.read('"No thanks," I tell @A.', ["A"]), {})
        self.assertEqual(kind_acts.read(FACTIONS_T4, []), {})

    def test_a_kind_act_writes_the_relationship_and_trust(self):
        _start()
        with connect().closing() as conn:
            hawise = _named(conn, "Hawise", "herbalist")
            written = kind_acts.record(conn, {}, FACTIONS_T4, {"addressed": [hawise["code"]]})
            self.assertEqual(len(written), 1)
            rel = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?",
                               (hawise["id"],)).fetchone()
            self.assertGreater(int(rel["affinity"]), 0)
            trust = conn.execute("SELECT trust FROM npcs WHERE id = ?", (hawise["id"],)).fetchone()
            self.assertGreater(int(trust["trust"]), int(hawise["trust"] or 0))

    def test_words_stop_at_friendly_and_a_social_roll_decides_instead(self):
        _start()
        with connect().closing() as conn:
            marge = _named(conn, "Marge", "innkeeper")
            for _ in range(20):
                kind_acts.record(conn, {}, MAP_T3, {"addressed": [marge["code"]]})
            rel = conn.execute("SELECT affinity FROM npc_player_relationships WHERE npc_id = ?",
                               (marge["id"],)).fetchone()
            self.assertLess(int(rel["affinity"]), 35)
            rolled = {"skill_checks": [{"skill": {"category": "social"}, "outcome": "failure"}]}
            self.assertEqual(kind_acts.record(conn, rolled, SKILLS_T9, {"addressed": [marge["code"]]}), [])

    def test_relationships_off_writes_nothing(self):
        _start()
        with connect().closing() as conn:
            marge = _named(conn, "Marge", "innkeeper")
            self.assertEqual(kind_acts.record(conn, {}, MAP_T3, {"addressed": [marge["code"]]},
                                              relationships_on=False), [])

    def test_the_clerk_summary_names_the_gift(self):
        pack = {"applied": [{"act": "give", "inventory": [{"name": "waterskin", "quantity_delta": -1}],
                             "purse_delta": 0, "_who": "player", "_other": "A"}]}
        self.assertEqual(world._clerk_applied_summary(pack)["gifts"], ["A"])


FACTIONS_T8_PROSE = (
    "You hand the package over to [[B]], who stands behind the counter at Gilchrist's Lodge [[L3]]. \"It's bound "
    "for Gilchrist's Lodge, from Hawise the herbalist,\" you say. The innkeeper takes the wrapped bundle with a nod "
    "of thanks. B is in her mid-forties, with graying hair pulled back in a bun. She wears a blue apron over her "
    "dress.\n\n\"A delivery from Hawise, before noon as promised,\" you confirm. B's eyes flick to yours, noting "
    "your arrival time.\n\nB sets the package aside to tend to other guests' needs."
)
RELATIONSHIPS_T6_PROSE = (
    "Gareth Padgett [[B]] steps out from behind the bar with a quizzical look. \"Righting markets is a tall order "
    "for two.\"\n\nYou stand in the center of Cinderford Market [[L1]], surrounded by merchants, market stalls, and "
    "early-morning shoppers.\n\nMabel Wadley [[A]] (code A) already_said:\nOf course, If you have no interest in "
    "commerce today, perhaps the tavern might entertain you more? Gareth over there oft\nAn honestly scaled deal's "
    "a trusty tool in..."
)


class EngineShapesInProse(unittest.TestCase):
    """factions T8; relationships T6, T7."""

    def test_a_bare_letter_code_as_a_name_becomes_its_tag(self):
        out, fixes = prose_state.repair_meta_leaks(FACTIONS_T8_PROSE, names={"A": "Hawise", "B": "Guard 1"})
        self.assertNotRegex(out, r"(?<!\[)\bB(?:\s+is|['’]s|\s+sets)\b")
        self.assertIn("[[B]] is in her mid-forties", out)
        self.assertIn("[[B]]'s eyes", out)
        self.assertTrue(any(f["why"] == "bare_letter_code" for f in fixes))

    def test_the_article_a_is_left_alone(self):
        text = "A woman waves. A sudden noise rises. A is in the corner, and A's cup is full."
        out, _fixes = prose_state.repair_meta_leaks(text, names={"A": "Hawise"})
        self.assertIn("A woman waves. A sudden noise rises.", out)
        self.assertIn("[[A]] is in the corner", out)
        self.assertIn("[[A]]'s cup", out)
        same, _ = prose_state.repair_meta_leaks("Plan B is a fine one.", names={"B": "Guard 1"})
        self.assertEqual(same, "Plan B is a fine one.")

    def test_a_pasted_packet_block_goes(self):
        out, fixes = prose_state.repair_meta_leaks(RELATIONSHIPS_T6_PROSE, names={"A": "Mabel Wadley"})
        self.assertNotIn("(code A)", out)
        self.assertNotIn("already", out)
        self.assertNotIn("Gareth over there oft", out)
        self.assertIn("early-morning shoppers.", out)
        self.assertTrue(any(f["why"] == "packet_header_line" for f in fixes))

    def test_an_outcome_is_no_skill(self):
        turn = turn_dsl.parse_dsl_turn('===NAR===\nMabel nods.\n\n===OPS===\nSKILL: DELTA 0, "partial success"\n'
                                       'SKILL: "Haggling" DELTA small\n')
        self.assertEqual([s["name"] for s in turn["skill_changes"]], ["Haggling"])


if __name__ == "__main__":
    unittest.main()
