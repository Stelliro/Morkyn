"""People records from the ninth full staged 8B run (Hermes 3, Clerk on, 2026-11-23), from its recorded turns.

Evidence: playtest-runs/2026-11-23-full9/stage_<name>/run1/data/model_traces (trace file number = turn + 1);
the settings stage's openings from its own run folder.

settings 2:        a signpost and a plaque's quotes seeded "Bertram, weaver" on an empty forest edge.
settings 1:        the lamplighter who speaks was filed as a drawn "Payne", freight agent.
fighting T28:      'NPC_NEW: "NAME"Alaric Tapley"" "ROLEstable lad"" "LOCThe Ladle's Rest"' stored the op's raw
                   text as the role, and the op-only name took the guard's figure.
items T42,
skills T18:        counts rolled from sentences that show nobody arriving ("five merchants" in the distance,
                   "Three bandits are always on alert").
relationships T5:  Edith Nettles, named and present since the opening, faded.
factions T11/T17:  a figure the prose says is Tilda filed as "Figure 1"; Orabel Upcott named and given no row.
items T41,
skills T6:         Venn's attitude warmed on a turn spent with someone else; Jocelin's job changed on a boots line.
fighting T46,
skills T15:        Merchant 1 walked to the player's new place by prose; the bandit who left stayed filed.
people T1/T5:      talk rows with a code and a clipped name, and with the bare word "conversation".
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

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged9-people-")))

from app import entity_kinds, sketches, turn_dsl, unnamed, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start(place: str = "Cinderford Market"):
    init_db()
    world.start_playthrough({"player_name": "Maren", "start_location": place, "special_ability_origin": "none"})


def _here(conn) -> int:
    return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])


def _person(conn, name: str, role: str, location_id: int, kind: str = "", sex: str = "") -> dict:
    shell = world.create_shell_npc(conn, location_id, presence="event_worthy", role=role, kind=kind, sex=sex,
                                   name=name)
    if name:
        conn.execute("UPDATE npcs SET name = ? WHERE code = ?", (name, shell["code"]))
    return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (shell["code"],)).fetchone())


def _names(conn) -> list[str]:
    return [str(r[0]) for r in conn.execute("SELECT name FROM npcs ORDER BY id")]


class _Asker:
    """A stand-in for the model: a reply per phase (a list is used in order), every call kept."""

    def __init__(self, **replies):
        self.replies = {k: (list(v) if isinstance(v, list) else v) for k, v in replies.items()}
        self.calls: list[tuple[str, str]] = []

    def __call__(self, system, user, *, trace=None, usage=None, phase="", max_tokens=None):
        self.calls.append((phase, user))
        reply = self.replies.get(phase, "")
        if isinstance(reply, list):
            return reply.pop(0) if reply else ""
        return reply

    def asked(self, phase):
        return [c for c in self.calls if c[0] == phase]


class _Using:
    def __init__(self, asker):
        self.asker = asker

    def __enter__(self):
        self.previous = entity_kinds.set_kind_ask(self.asker)
        return self.asker

    def __exit__(self, *exc):
        entity_kinds.set_kind_ask(self.previous)


# --------------------------------------------------------------- 1. people with no person shown

SETUP2_OPENING = (
    "You stand on the edge of a dense forest, the trees stretching up like ancient giants. The air is cool and fresh, "
    "tinged with the scent of pine. A dirt path meanders into the woods.\n\n"
    "A signpost stands at the forest's edge. It points three directions - north to \"The Village of Marlow\", east "
    "to \"Sylvan Lake\", west to \"Cragmont Mines\".\n\n"
    "You notice a rough wooden bench beside the trail, and a weathered bronze plaque on it. The plaque reads:\n\n"
    "\"Welcome travelers! This path leads to the village or deeper into the wilds. Many have passed this way, seeking "
    "their fortune or fleeing misfortune. May you find your way.\"\n\n"
    "The sun is rising over the treetops to your east."
)
SETUP1_OPENING = (
    "You stand in the Pressure Valve Market [[L1]], a crowded open space where two merchants hawk their wares to "
    "passersby. The market bustles with activity as vendors shout out deals and prices. You wear cracked dress shoes, "
    "a pressed shirt under vest, and patched trousers. At your side are a hotel keycard and a small umbrella.\n\n"
    "The morning light filters through the market stalls, casting long shadows on the worn cobblestones. The air is "
    "filled with the scents of fresh bread, exotic spices, and the faint aroma of oil from nearby workshops. A lively "
    "melody plays in the background as street musicians entertain passersby.\n\n"
    "A lamplighter pushes through the crowd toward you, making way for his long pole and lit torch. \"Excuse me,\" "
    "he says with a nod. \"I haven't seen you around these parts before. Looking for something in particular?\""
)
FIGHTING_T28_LINE = "I kick Dunstan Joliffe @C in the knee."
FIGHTING_T28_OP = 'NPC_NEW: "NAME"Alaric Tapley"" "ROLEstable lad"" "LOCThe Ladle\'s Rest"'
FIGHTING_T28_PROSE = (
    "You kick Dunstan Joliffe [[C]] in the knee, but miss. The laundress Verity Birtle [[B]] watches from her tubs "
    "with a mix of shock and concern.\n\n"
    "Dunstan Joliffe [[C]] grimaces and rubs his leg. \"You'll pay for that!\" he shouts at you between gasps.\n\n"
    "A nearby guard steps over to you, alert eyes narrowing behind her helm. \"Problem here?\" she asks.\n\n"
    "\"No, no,\" calls out Dunstan, trying to regain his composure. He glances around the crowded market square as "
    "if seeking support. \"Just a clumsy traveller, nothing more.\"\n\n"
    "The guard studies you for another moment then nods curtly, turning to patrol along the crowd's edge. Verity "
    "Birtle [[B]] returns to her laundry with a sigh."
)


class NoOneFromASignOrAPlaque(unittest.TestCase):
    """settings setup 2: every quote is asked about until one is a person's; a name on a board is no line."""

    def test_the_recorded_opening_seeds_no_one(self):
        _start("Widow's Walk")
        turn = {"narration": SETUP2_OPENING, "npcs": []}
        asker = _Asker(quote_speaker=["No", "No"], figure_kind="no")
        with _Using(asker):
            entity_kinds.settle_kinds(turn, "")
        asked = [user for _, user in asker.asked("quote_speaker")]
        self.assertEqual(len(asked), 2, asked)  # the Marlow sign and the plaque; the bare names are not lines
        self.assertIn("Welcome travelers!", asked[1])
        with connect().closing() as conn:
            seeded = world._ensure_npcs_from_narration(conn, turn, SETUP2_OPENING, _here(conn))
            self.assertEqual(seeded, [])
            self.assertEqual(_names(conn), [])

    def test_a_spoken_line_after_a_sign_still_seeds_a_face(self):
        _start("Widow's Walk")
        prose = ("A signpost points north to \"The Village of Marlow\". A voice calls from the trees: \"Who goes "
                 "there? Name yourself!\"")
        turn = {"narration": prose, "npcs": []}
        asker = _Asker(quote_speaker=["No", "Yes"])
        with _Using(asker):
            entity_kinds.settle_kinds(turn, "")
        self.assertEqual(len(asker.asked("quote_speaker")), 2)
        with connect().closing() as conn:
            self.assertEqual(len(world._ensure_npcs_from_narration(conn, turn, prose, _here(conn))), 1)


class TheLamplighterWhoSpeaksIsALamplighter(unittest.TestCase):
    """settings setup 1: the kind ask said no, the line says he speaks; the speaks ask settles it."""

    def test_the_speaker_is_numbered_as_the_lamplighter(self):
        _start("Pressure Valve Market")
        turn = {"narration": SETUP1_OPENING, "npcs": []}
        asker = _Asker(figure_kind="no", figure_speaks="yes", quote_speaker="yes")
        with _Using(asker):
            entity_kinds.settle_kinds(turn, "")
        self.assertTrue((turn.get("_figures") or {}).get("lamplighter", {}).get("figure"), turn.get("_figures"))
        self.assertEqual(len(asker.asked("figure_speaks")), 1)
        with connect().closing() as conn:
            here = _here(conn)
            before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
            world._ensure_npcs_from_narration(conn, turn, SETUP1_OPENING, here)
            unnamed.file_figures(conn, turn, SETUP1_OPENING, here, max_id_before=before)
            rows = {str(r["name"]): str(r["role"]) for r in conn.execute("SELECT name, role FROM npcs")}
        self.assertIn("Lamplighter 1", rows, rows)
        self.assertEqual(rows["Lamplighter 1"], "lamplighter")
        self.assertNotIn("freight agent", rows.values())

    def test_a_declined_noun_whose_line_is_not_its_own_stays_no_figure(self):
        _start("Pressure Valve Market")
        turn = {"narration": SETUP1_OPENING, "npcs": []}
        asker = _Asker(figure_kind="no", figure_speaks="no", quote_speaker="yes")
        with _Using(asker):
            entity_kinds.settle_kinds(turn, "")
        self.assertFalse((turn.get("_figures") or {}).get("lamplighter", {}).get("figure"))


class AGluedOpIsReadByItsLabels(unittest.TestCase):
    """fighting T28: the op's raw text is never a field."""

    def test_the_recorded_op(self):
        turn = turn_dsl.parse_dsl_turn(f"===NAR===\n{FIGHTING_T28_PROSE}\n\n===OPS===\n{FIGHTING_T28_OP}\n")
        npc = turn["npcs"][0]
        self.assertEqual((npc["name"], npc["role"], npc["location"]), ("Alaric Tapley", "stable lad", "The Ladle's Rest"))

    def test_a_well_formed_op_is_unchanged(self):
        line = 'NPC_NEW: NAME "Alaric Tapley" ROLE "stable lad" LOC L1'
        turn = turn_dsl.parse_dsl_turn(f"===NAR===\nAlaric waits.\n\n===OPS===\n{line}\n")
        npc = turn["npcs"][0]
        self.assertEqual((npc["name"], npc["role"], npc["location"]), ("Alaric Tapley", "stable lad", "L1"))

    def test_the_op_only_name_does_not_take_the_guard(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            _person(conn, "Verity Birtle", "laundress", here, sex="female")
            _person(conn, "Dunstan Joliffe", "bowl seller", here, sex="male")
            npc = turn_dsl.parse_dsl_turn(f"===NAR===\n{FIGHTING_T28_PROSE}\n\n===OPS===\n{FIGHTING_T28_OP}\n")["npcs"][0]
            self.assertEqual(world._npcs_shown_in_prose(conn, [npc], FIGHTING_T28_PROSE), [])

    def test_a_general_worker_still_binds(self):
        _start()
        with connect().closing() as conn:
            prose = "The nearest worker, a burly man, wipes his hands and looks up at you."
            npcs = [{"name": "Tobin Yates", "role": "tallyman", "code": None}]
            self.assertEqual([n["name"] for n in world._npcs_shown_in_prose(conn, npcs, prose)], ["Tobin Yates"])


# --------------------------------------------------------------- 2. counts from sentences with nobody arriving

ITEMS_T42_DRAFT = (
    "You stand in the center of Cinderford Market, surveying your belongings. Your soft-soled boots are worn but "
    "serviceable.\n\nThe market bustles with activity as merchants hawk their wares to the noonday crowd. With a deep "
    "breath, you ready yourself for the rigors of trade in this frontier fantasy town."
)
SKILLS_T18_DRAFT = (
    "You slip down from the oak and sneak through the undergrowth, keeping low and silent. The rustling of leaves is "
    "your only sound.\n\nThe bandit, hidden in the shadow of a tree, eyes you warily but does not challenge you. They "
    "have likely heard your approach, though you were careful to stay quiet. Bandits are always on alert when "
    "traveling alone."
)


class AnUncountedGroupMustMeetThePlayer(unittest.TestCase):

    def _file(self, conn, prose, kind_row: tuple[str, str], line: str = ""):
        here = _here(conn)
        unnamed.mint(conn, here, kind_row[0], role=kind_row[1])
        result = {"narration": prose, "npcs": []}
        if line:
            result["_figure_objects"] = sorted(unnamed.player_objects(line))
        before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
        return unnamed.file_figures(conn, result, prose, here, max_id_before=before, turn=5), result

    def test_merchants_hawking_on_a_pack_look_roll_nothing(self):
        """items T42."""
        _start()
        with connect().closing() as conn:
            created, result = self._file(conn, ITEMS_T42_DRAFT, ("Merchant", "merchant"))
            self.assertEqual(created, [])
            self.assertNotIn("five", result["narration"].lower())
            self.assertEqual(_names(conn), ["Merchant 1"])

    def test_bandits_always_on_alert_roll_nothing(self):
        """skills T18."""
        _start()
        with connect().closing() as conn:
            created, _ = self._file(conn, SKILLS_T18_DRAFT, ("Bandit", "bandit"))
            self.assertEqual(created, [])

    def test_a_group_that_comes_at_the_player_is_still_rolled(self):
        _start()
        with connect().closing() as conn:
            created, _ = self._file(conn, "Bandits burst from the trees and level their blades at you.",
                                    ("Bandit", "bandit"))
            self.assertGreaterEqual(len(created), 1)

    def test_more_of_a_hostile_kind_here_is_still_rolled(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            unnamed.mint(conn, here, "Raider", attitude="hostile")
            prose = "Behind the wreck, raiders pour out of the ruined hall."
            result = {"narration": prose, "npcs": []}
            before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
            self.assertGreaterEqual(len(unnamed.file_figures(conn, result, prose, here, max_id_before=before,
                                                             turn=5)), 1)


# --------------------------------------------------------------- 3. a named person here does not fade

REL_OPENING = (
    "You see an old woman in tattered robes standing near the well, gazing at you curiously. She introduces herself "
    "as Edith Nettles [[C]] when you approach her. \"There's magic in the market air this morn, I can feel it,\" she "
    "says cryptically."
)


class ANamedPersonHereDoesNotFade(unittest.TestCase):

    def _settle(self, conn, turn, narration, before=None):
        if before is None:
            before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
        return sketches.settle(conn, turn=turn, max_id_before=before, narration=narration)

    def test_edith_stays_through_five_turns_of_talk_with_others(self):
        """relationships T1-T5."""
        _start()
        with connect().closing() as conn:
            conn.execute("DELETE FROM npcs")
            edith = _person(conn, "Edith Nettles", "passerby", _here(conn), sex="female")
            self._settle(conn, 1, REL_OPENING, before=int(edith["id"]) - 1)
            for turn in range(2, 8):
                self._settle(conn, turn, "Nicol smiles and straightens his charms.")
            row = conn.execute("SELECT sketch_turn, sketch_named FROM npcs WHERE name = 'Edith Nettles'").fetchone()
            self.assertIsNotNone(row)
            self.assertEqual((int(row[0]), int(row[1])), (1, 1))  # still a sketch: a later return is still checked

    def test_a_name_only_an_op_gave_still_fades(self):
        _start()
        with connect().closing() as conn:
            conn.execute("DELETE FROM npcs")
            alaric = _person(conn, "Alaric Tapley", "stable lad", _here(conn), sex="male")
            self._settle(conn, 1, "A nearby guard steps over to you.", before=int(alaric["id"]) - 1)
            for turn in range(2, 7):
                self._settle(conn, turn, "The market bustles.")
            self.assertNotIn("Alaric Tapley", _names(conn))


# --------------------------------------------------------------- 4. a figure the prose names is that person

FACTIONS_T11 = (
    "You stroll down Staggate Street, the morning light casting long shadows from the buildings. Market stalls line "
    "both sides of the road, their goods wrapped in cloth to keep dry under a light rain. A few paces ahead, the "
    "street opens into a large town gate - your destination.\n\n"
    "As you approach, a cloaked figure steps out into the road. \"Halt there, traveler,\" they call out. \"I must "
    "ask your business here.\" You recognize them as Tilda [[A]], the trader from Gage's Shop."
)
FACTIONS_T17 = (
    "You walk west along Bell Court, the early morning sun casting long shadows on the cobblestones beneath your "
    "feet. The houses lining the narrow lane stand in quiet respect for the new day, their windows dark and still.\n\n"
    "As you make your way down the block, you pass the front door to a modest two-story home standing at number 2 "
    "Bell Court. A neat brass plate beside the entrance bears the name \"Upcott\" in flowing script.\n\n"
    "Suddenly, a figure steps out from behind the door and approaches you with purposeful strides. It's Orabel "
    "Upcott, the message runner you saw earlier, her dark hair bound tightly beneath a cap. She regards you with "
    "mild curiosity as she draws closer."
)


def _gate(conn) -> int:
    conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L7', 'Town Gate', '')")
    gate = int(conn.execute("SELECT id FROM locations WHERE code = 'L7'").fetchone()[0])
    conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (gate,))
    return gate


class TheFigureIsWhoThePronseNames(unittest.TestCase):

    def test_the_cloaked_figure_is_tilda(self):
        """factions T11: Tilda is brought to the gate; no Figure 1."""
        _start("Stookworth")
        with connect().closing() as conn:
            market = _here(conn)
            conn.execute("DELETE FROM npcs")
            tilda = _person(conn, "Tilda", "trader", market, sex="female")
            gate = _gate(conn)
            world._ensure_npcs_from_narration(conn, {"npcs": []}, FACTIONS_T11, gate)
            self.assertEqual(_names(conn), ["Tilda"])
            row = conn.execute("SELECT location_id FROM npcs WHERE id = ?", (tilda["id"],)).fetchone()
            self.assertEqual(int(row[0]), gate)

    def test_a_tagged_first_name_of_a_full_name_is_that_person(self):
        _start("Stookworth")
        with connect().closing() as conn:
            market = _here(conn)
            conn.execute("DELETE FROM npcs")
            tilda = _person(conn, "Tilda Gage", "trader", market, sex="female")
            gate = _gate(conn)
            world._ensure_npcs_from_narration(conn, {"npcs": []}, FACTIONS_T11, gate)
            self.assertEqual(_names(conn), ["Tilda Gage"])
            self.assertEqual(int(conn.execute("SELECT location_id FROM npcs WHERE id = ?",
                                              (tilda["id"],)).fetchone()[0]), gate)

    def test_a_name_with_another_code_brings_no_one(self):
        _start("Stookworth")
        with connect().closing() as conn:
            market = _here(conn)
            conn.execute("DELETE FROM npcs")
            tilda = _person(conn, "Tilda", "trader", market, sex="female")
            gate = _gate(conn)
            prose = FACTIONS_T11.replace("Tilda [[A]]", "Tilda [[Q]]")
            world._ensure_npcs_from_narration(conn, {"npcs": []}, prose, gate)
            self.assertEqual(int(conn.execute("SELECT location_id FROM npcs WHERE id = ?",
                                              (tilda["id"],)).fetchone()[0]), market)

    def test_orabel_named_in_kept_prose_gets_her_row(self):
        """factions T17 (the walk made): the new full name is filed, not a drawn figure."""
        _start("Stookworth")
        with connect().closing() as conn:
            conn.execute("DELETE FROM npcs")
            gate = _gate(conn)
            world._ensure_npcs_from_narration(conn, {"npcs": []}, FACTIONS_T17, gate)
            self.assertEqual(_names(conn), ["Orabel Upcott"])


# --------------------------------------------------------------- 5. a stance changes only in a scene with the person

ITEMS_T41_OP = 'NPC_NEW: NAME Venn ROLE drover LOC here NOTE attitude friendly'


class AStanceChangesOnlyInTheirScene(unittest.TestCase):

    def _venn(self, conn):
        venn = _person(conn, "Venn", "drover", _here(conn), sex="male")
        conn.execute("UPDATE npcs SET attitude = 'angry' WHERE id = ?", (venn["id"],))
        return venn

    def test_venn_stays_angry_on_a_turn_with_the_notary(self):
        """items T41: the op is the only cause; Venn is not in the story."""
        _start()
        with connect().closing() as conn:
            venn = self._venn(conn)
            world._upsert_npc(conn, {"name": "Venn", "role": "drover", "location": "here", "attitude": "friendly",
                                     "_name_shown": False, "_shown_here": False, "_role_in_story": False,
                                     "_player_moving": False})
            row = conn.execute("SELECT attitude FROM npcs WHERE id = ?", (venn["id"],)).fetchone()
            self.assertEqual(row[0], "angry")

    def test_a_scene_with_venn_still_warms_him(self):
        _start()
        with connect().closing() as conn:
            venn = self._venn(conn)
            world._upsert_npc(conn, {"name": "Venn", "role": "drover", "location": "here", "attitude": "friendly",
                                     "_name_shown": True, "_shown_here": True, "_role_in_story": False,
                                     "_player_moving": False})
            row = conn.execute("SELECT attitude FROM npcs WHERE id = ?", (venn["id"],)).fetchone()
            self.assertEqual(row[0], "friendly")


# --------------------------------------------------------------- 6. where a person is follows the engine and the story

FIGHTING_T46_PROSE = (
    "You punch Merchant 1 in the stomach. He grunts and doubles over, clutching at his middle. The other market "
    "vendors stare, aghast at the sudden violence."
)
SKILLS_T15_PROSE = (
    "You step back from the bandit with your hands open. \"Enough. Take yourself off and I will let you be,\" you "
    "say.\nThe bandit glares at you, then turns and stalks away into the morning light.\n\nAs the bandit disappears "
    "over a hill, you take stock of where you are. Outside Stookworth [[L3]], just west of the toll road."
)


class WhereAPersonIsFollowsTheEngine(unittest.TestCase):

    def test_a_blow_ruled_absent_does_not_bring_merchant_1(self):
        """fighting T46: the engine ruled @D absent; the prose's going along moves no one."""
        from app.conversation import bring_called_here

        _start()
        with connect().closing() as conn:
            market = _here(conn)
            merchant = unnamed.mint(conn, market, "Merchant", role="merchant")
            gate = _gate(conn)
            code = str(merchant["code"])
            moved = bring_called_here(conn, {"called": [code]}, FIGHTING_T46_PROSE.replace("Merchant 1", "Merchant 1"),
                                      absent=[code])
            self.assertEqual(moved, [])
            self.assertEqual(int(conn.execute("SELECT location_id FROM npcs WHERE code = ?", (code,)).fetchone()[0]),
                             market)
            self.assertNotEqual(market, gate)

    def test_the_bandit_shown_going_leaves_the_scene(self):
        """skills T15."""
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            conn.execute("UPDATE locations SET parent_id = 0 WHERE id = ?", (here,))
            bandit = unnamed.mint(conn, here, "Bandit", attitude="hostile")
            result = {"narration": SKILLS_T15_PROSE, "npcs": []}
            before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
            unnamed.file_figures(conn, result, SKILLS_T15_PROSE, here, max_id_before=before, turn=16)
            row = conn.execute("SELECT location_id, presence FROM npcs WHERE id = ?", (bandit["id"],)).fetchone()
            self.assertEqual(str(row[1]), "nameless")
            self.assertNotIn(str(bandit["code"]).upper(), (result.get("scene_cast") or {}).get("present", []))

    def test_a_bandit_who_only_glares_stays(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            bandit = unnamed.mint(conn, here, "Bandit", attitude="hostile")
            prose = "The bandit glares at you, then turns away and spits in the dirt."
            result = {"narration": prose, "npcs": []}
            before = int(conn.execute("SELECT COALESCE(MAX(id), 0) FROM npcs").fetchone()[0])
            unnamed.file_figures(conn, result, prose, here, max_id_before=before, turn=16)
            row = conn.execute("SELECT location_id, presence FROM npcs WHERE id = ?", (bandit["id"],)).fetchone()
            self.assertEqual(int(row[0]), here)
            self.assertNotEqual(str(row[1]), "nameless")


# --------------------------------------------------------------- 7. talk rows: no codes, full names, no placeholder

PEOPLE_T1_TALK = 'TALK: Kendra Sowerby [[A]], "offered odd jobs to help with her repairs."'
PEOPLE_T5_TALK = 'TALK: "What brings you to my shop on this fine market morn?"'


def _talks(line: str) -> list[dict]:
    from app import turn_dsl

    turn = {"conversations": []}
    for entry in turn_dsl.parse_ops(line):
        turn_dsl._apply_op(turn, entry)
    return turn["conversations"]


class TalkRowsAreClean(unittest.TestCase):

    def test_a_name_with_its_code_is_the_person_and_the_topic_is_what_follows(self):
        """people T1."""
        self.assertEqual(_talks(PEOPLE_T1_TALK), [{"npc_code": "A", "topic": "offered odd jobs to help with her repairs.",
                                                   "summary": "offered odd jobs to help with her repairs.",
                                                   "player_claims": []}])

    def test_a_spoken_line_alone_is_the_topic_not_a_person(self):
        """people T5: no 'conversation' placeholder in topic and summary."""
        talks = _talks(PEOPLE_T5_TALK)
        self.assertEqual(talks[0]["npc_code"], "")
        self.assertEqual(talks[0]["topic"], "What brings you to my shop on this fine market morn?")

    def test_a_bare_talk_has_no_placeholder(self):
        self.assertEqual(_talks("TALK: B")[0]["topic"], "")

    def test_stored_talk_names_people_in_full_without_codes(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            conn.execute("DELETE FROM npcs")
            kendra = _person(conn, "Kendra Sowerby", "mender", here, sex="female")
            code = str(kendra["code"])
            prose = f"Kendra Sowerby [[{code}]] wipes her hands. \"There's odd jobs if you want them,\" she says."
            world._apply_conversations(conn, [{"npc_code": code, "topic": f"Sowerby [[{code}]] offered odd jobs",
                                               "summary": f"Sowerby [[{code}]] offered odd jobs", "player_claims": []}],
                                       2, prose, "Hello, Kendra.")
            world._apply_conversations(conn, [{"npc_code": code, "topic": "", "summary": "", "player_claims": []}],
                                       3, prose, "Hello again.")
            rows = conn.execute("SELECT turn, topic, summary FROM conversations ORDER BY turn").fetchall()
            self.assertEqual([tuple(r) for r in rows], [(2, "Kendra Sowerby offered odd jobs",
                                                         "Kendra Sowerby offered odd jobs"), (3, "", "")])

    def test_words_before_a_code_that_are_not_the_name_stay(self):
        _start()
        with connect().closing() as conn:
            here = _here(conn)
            kendra = _person(conn, "Kendra Sowerby", "mender", here, sex="female")
            code = str(kendra["code"])
            self.assertEqual(world._talk_text_named(conn, f"Then Sowerby [[{code}]] laughed"),
                             "Then Kendra Sowerby laughed")


if __name__ == "__main__":
    unittest.main()
