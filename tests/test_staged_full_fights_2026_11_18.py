"""Fight faults from the full staged run on the 8B (Hermes 3, Clerk on, 2026-11-18), from its recorded turns.

docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md, sections fighting, items and magic.
The lines, codes, names and replies below are the run's own.

1. A blow at a tagged person was resolved on a bystander. The fight block read the whole model input,
   the engine's "Resolved player references: ... an unnamed guard [[B]] ..." included, so every person
   present was "tagged" and a kind word ("guard") picked the target (fighting T15, items T17/T18/T34);
   and a bare person code E, L or I was filed as an event, place or item code (magic T10, "@E").
2. "I hit @B once more, an elbow to the temple" and "I slam my fist into @B" ran no attack: the ask
   showed the model "@B" and asked about "Guard 1", and it answered no for everyone (fighting T11, T12).
3. A tagged person at another place still lost health (fighting T14, @B at Mosswake Gate), the fight
   stood on a turn the body could not act (zero energy), and a fight the asks said was no attack took
   health with no roll behind it (items T43).
4. The encounter stayed active after a yield and a truce, a foe at 0 health and foes at another place
   (fighting T41-T50).
"""
from __future__ import annotations

import copy
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged-fights-")))

from app import attack_intent as A  # noqa: E402
from app import world  # noqa: E402
from app.encounter_board import merge_encounter, record_encounter_turn  # noqa: E402


# --- the run's own lines (player_input / model_input of the traces) -----------------------------

FIGHT_T11 = "I hit @B once more, an elbow to the temple."
FIGHT_T12 = "I slam my fist into @B."
FIGHT_T14 = "I attack @B again with a kick to the ribs."
FIGHT_T15 = "I attack @B with my fists until he stays down."
AWAY_NOTES = (
    "\n\nResolved player references: Conversation (engine decided) - the player calls to an unnamed guard [[B]], "
    "who is not at this location; an unnamed guard [[B]] may come over and answer if the scene allows it, and "
    "nobody present answers for them.; @B = an unnamed guard (B, NPC)"
)
BLOCKED = (
    "\n\n__action_blocked__: reasons=zero_energy,needs_rest. Player is too exhausted for this physical action. "
    "Narrate failure or forced rest — do not complete the full physical feat. Suggest wait/meditate/sleep."
)
ITEMS_T17 = "I punch @J Lambert Nayler hard in the jaw."
ITEMS_T18 = "I attack @J again: I drive my fist into Lambert Nayler's stomach."
ITEMS_T17_NOTES = (
    "\n\nResolved player references: Conversation (engine decided) - the player is talking to Lambert Nayler [[J]] "
    "(tagged by the player). Only Lambert Nayler [[J]] answers the player. Also present, listening (may react, does "
    "not answer for them): Agnes [[C]], Theobald Pollard [[D]], an unnamed guard [[B]], Hawise [[G]], an unnamed "
    "merchant [[L]], an unnamed merchant [[M]], an unnamed merchant [[N]].; Lambert = Lambert Nayler "
    "(@Clambert_nayler, J, NPC); @J = Lambert Nayler (J, NPC)"
)
ITEMS_T34 = "I attack Kit: I swing my fist at @K's face."
ITEMS_T43 = "I kick @B's legs out from under him."
MAGIC_T10 = "I do not trust the black livery. I attack @E: I cast Ember Lance at him."


def _row(id_: int, code: str, name: str, location_id: int, *, kind: str = "", number: int = 0, role: str = "",
         health: int = 21) -> dict:
    return {"id": id_, "code": code, "name": name, "location_id": location_id, "kind": kind, "kind_number": number,
            "role": role or (kind.lower() if kind else "villager"), "race": "human", "rank": "F",
            "attitude": "neutral", "health": health, "max_health": 21, "attack_min": 2, "attack_max": 6,
            "defense": 3, "dodge": 3, "died_turn": 0, "dead": 0, "stat_profile": {}}


def _state(here: dict, places: list[dict], *, present: list[str] | None = None, names: dict | None = None,
           addressed: list[str] | None = None) -> dict:
    return {
        "current_location": {k: here[k] for k in ("id", "code", "name")},
        "locations": places,
        "player": {"level": 1, "health": 20, "max_health": 20},
        "inventory": [],
        "settings": {"playthrough_options": {}},
        "conversation_turn": {"addressed": addressed or [], "present": present if present is not None else [],
                              "listening": [c for c in (present or []) if c not in (addressed or [])],
                              "names": names or {}},
        "last_narration": "",
    }


def _place(id_: int, code: str, name: str, npcs: list[dict]) -> dict:
    return {"id": id_, "code": code, "name": name, "npcs": [copy.deepcopy(n) for n in npcs]}


class Notes:
    def __init__(self):
        self.rows: list[dict] = []

    def __call__(self, area, decision, **detail):
        self.rows.append({"area": area, "decision": decision, **detail})

    def named(self, decision: str) -> list[dict]:
        return [r for r in self.rows if r["decision"] == decision]


def _no_ask(phase, prompt, max_tokens):
    raise AssertionError(f"no attack ask is needed: {phase} {prompt[:80]}")


# --- the scenes -----------------------------------------------------------------------------------

# Fighting T11-T12: Mosswake Gate (L1).
OSBERT = _row(1, "A", "Osbert Treloar", 1, role="beekeeper")
GUARD1 = _row(2, "B", "Guard 1", 1, kind="Guard", number=1, health=8)
GUARD2 = _row(3, "C", "Guard 2", 1, kind="Guard", number=2)
CRISPIN = _row(4, "D", "Crispin", 1, role="stablehand")
GATE_NAMES = {"A": "Osbert Treloar", "B": "Guard 1", "C": "Guard 2", "D": "Crispin"}


def _gate_t11() -> dict:
    return _state({"id": 1, "code": "L1", "name": "Mosswake Gate"},
                  [_place(1, "L1", "Mosswake Gate", [OSBERT, GUARD1, GUARD2, CRISPIN])],
                  present=["B", "C", "A", "D"], addressed=["B"], names=GATE_NAMES)


# Fighting T15: the player on the Road Out Of Town (L3) with Guard 3; Guard 1 (@B) at Mosswake Gate (L1).
GUARD3 = _row(5, "E", "Guard 3", 3, kind="Guard", number=3)


def _road_t15() -> dict:
    away_b = {**GUARD1, "health": 6}
    return _state({"id": 3, "code": "L3", "name": "Road Out Of Town"},
                  [_place(3, "L3", "Road Out Of Town", [GUARD3]), _place(1, "L1", "Mosswake Gate", [OSBERT, away_b])],
                  present=[], names={"E": "Guard 3"})


# Fighting T14: the player in the Gatehouse Yard (L2), no one there; Guard 1 and 2 at Mosswake Gate.
def _yard_t14() -> dict:
    return _state({"id": 2, "code": "L2", "name": "Gatehouse Yard"},
                  [_place(2, "L2", "Gatehouse Yard", []),
                   _place(1, "L1", "Mosswake Gate", [{**GUARD1, "health": 7}, GUARD2])])


# Items T17/T18: the square (L1) with nine people.
LAMBERT = _row(10, "J", "Lambert Nayler", 1, role="carter")
HAWISE = _row(7, "G", "Hawise", 1, role="seamstress")
BENNET = _row(11, "K", "Bennet", 1, role="porter")
THEOBALD = _row(4, "D", "Theobald Pollard", 1, role="scribe")
AGNES = _row(3, "C", "Agnes", 1, role="clerk")
MERCH = [_row(12 + i, c, f"Merchant {i + 1}", 1, kind="Merchant", number=i + 1) for i, c in enumerate("LMN")]
SQUARE_NAMES = {"J": "Lambert Nayler", "C": "Agnes", "D": "Theobald Pollard", "B": "Guard 1", "G": "Hawise",
                "L": "Merchant 1", "M": "Merchant 2", "N": "Merchant 3"}


def _square_t17() -> dict:
    rows = [LAMBERT, HAWISE, BENNET, GUARD1, THEOBALD, *MERCH, AGNES]
    return _state({"id": 1, "code": "L1", "name": "Mosswake Gate"}, [_place(1, "L1", "Mosswake Gate", rows)],
                  present=["J", "C", "D", "B", "G", "L", "M", "N"], addressed=["J"], names=SQUARE_NAMES)


# Items T34: Kit (@K) and Hawise at L3.
KIT = _row(11, "K", "Kit", 3, role="porter")


def _t34() -> dict:
    return _state({"id": 3, "code": "L3", "name": "Hawise's Stall"},
                  [_place(3, "L3", "Hawise's Stall", [KIT, {**HAWISE, "location_id": 3}])],
                  present=["G", "K"], names={"G": "Hawise", "K": "Kit"})


# Magic T10: Stookworth (L2), Guard 2, Wulfstan Rendle (@E), Jory Rowntree.
WULFSTAN = _row(5, "E", "Wulfstan Rendle", 2, role="sellsword")
JORY = _row(4, "D", "Jory Rowntree", 2, role="drover")


def _magic_t10() -> dict:
    return _state({"id": 2, "code": "L2", "name": "Stookworth"},
                  [_place(2, "L2", "Stookworth", [{**GUARD2, "location_id": 2}, WULFSTAN, JORY])],
                  present=["E", "C"], addressed=["E"], names={"E": "Wulfstan Rendle", "C": "Guard 2"})


def _melee(ref: dict) -> dict:
    """The trigger tables' melee, aimed (as recorded) at the fight block's target."""
    return {"skill_code": "melee", "social": False, "opposition": {"name": ref["name"]},
            "npc_ref": {"code": ref["code"], "name": ref["name"], "role": ref.get("role")}}


# --- 1. the code the line writes is whom the blow is at -----------------------------------------


class BareLettersArePeople(unittest.TestCase):
    def test_e_l_and_i_alone_are_person_codes(self):
        refs = world._explicit_turn_references(MAGIC_T10)
        self.assertEqual(refs["npcs"], ["E"])
        self.assertEqual(refs["events"], [])
        refs = world._explicit_turn_references("I shove @L aside and grab @I by the collar.")
        self.assertEqual(refs["npcs"], ["L", "I"])
        self.assertEqual((refs["locations"], refs["items"]), ([], []))

    def test_numbered_codes_keep_their_kind(self):
        refs = world._explicit_turn_references("I walk to #L2, drop !I6 and look at &E1, then nod at [[L3]].")
        self.assertEqual(refs["locations"], ["L2", "L3"])
        self.assertEqual(refs["items"], ["I6"])
        self.assertEqual(refs["events"], ["E1"])
        self.assertEqual(refs["npcs"], [])


class TheFightIsOnTheTaggedPerson(unittest.TestCase):
    def _combat(self, state: dict, model_input: str) -> dict:
        with mock.patch("app.turn_ledger.note", Notes()), mock.patch.object(world, "_current_turn_number", return_value=15):
            return world._build_mechanics_context(state, model_input)["combat"]

    def test_fighting_t15_the_guard_here_is_not_hit_for_b_away(self):
        combat = self._combat(_road_t15(), FIGHT_T15 + AWAY_NOTES + BLOCKED)
        self.assertNotEqual(combat.get("status"), "resolved_player_attack")
        self.assertNotIn("resolution", combat)
        self.assertNotIn("target", combat)
        self.assertEqual(combat.get("target_candidates"), [])

    def test_items_t17_punch_at_j_is_at_lambert(self):
        combat = self._combat(_square_t17(), ITEMS_T17 + ITEMS_T17_NOTES)
        self.assertEqual(combat["status"], "resolved_player_attack")
        self.assertEqual(combat["target"]["code"], "J")
        self.assertEqual([c["code"] for c in combat["target_candidates"]], ["J"])

    def test_items_t18_and_t34(self):
        self.assertEqual(self._combat(_square_t17(), ITEMS_T18 + ITEMS_T17_NOTES)["target"]["code"], "J")
        self.assertEqual(self._combat(_t34(), ITEMS_T34)["target"]["code"], "K")

    def test_magic_t10_the_lance_is_at_wulfstan(self):
        combat = self._combat(_magic_t10(), MAGIC_T10)
        self.assertEqual(combat["target"]["code"], "E")

    def test_the_trigger_roll_aimed_at_a_bystander_goes_to_the_coded_person(self):
        cases = [
            (_magic_t10(), MAGIC_T10, GUARD2, "E"),
            (_square_t17(), ITEMS_T18 + ITEMS_T17_NOTES, GUARD1, "J"),
            (_t34(), ITEMS_T34, HAWISE, "K"),
        ]
        for ctx, line, ref, want in cases:
            inferred = _melee(ref)
            check, report = A.decide(line, ctx, inferred, _no_ask)
            self.assertIsNotNone(check, line)
            self.assertEqual(check["attack"]["code"], want, line)
            self.assertTrue(check["replaces_inferred"])
            self.assertEqual(check["skill_code"], "melee")
            self.assertEqual(report["from"], "code")
            self.assertEqual(report["not_the_lines"]["code"], ref["code"])
            self.assertEqual(inferred["not_at"], [ref["code"]])

    def test_a_trigger_roll_already_on_the_coded_person_is_unchanged(self):
        inferred = _melee(WULFSTAN)
        check, report = A.decide(MAGIC_T10, _magic_t10(), inferred, _no_ask)
        self.assertIsNone(check)
        self.assertEqual(report["target"]["code"], "E")
        self.assertEqual(report["from"], "trigger")

    def test_a_code_outside_the_blow_does_not_take_it(self):
        # "I shout at @E to get back, then stab at ..." (base100 T27): the blow writes no code.
        self.assertEqual(A.blow_codes("I shout at @E to get back, then stab at the dire wolf's neck."), [])
        self.assertEqual(A.blow_codes(MAGIC_T10), ["E"])
        self.assertEqual(A.blow_codes(FIGHT_T11 + AWAY_NOTES), ["B"])


# --- 2. the ask reads the person's name, and only the tagged person is asked about ---------------


class TheAskNamesThePerson(unittest.TestCase):
    # These lines are attacks by grammar since full2 (attack_intent.own_blow_at: no ask is made). The ask's
    # own naming is still what an unclear line gets, so the grammar is held off here to test it.
    def setUp(self):
        patcher = mock.patch.object(A, "own_blow_at", return_value=False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_lines_are_attacks_by_grammar_with_no_ask(self):
        mock.patch.stopall()
        for line in (FIGHT_T11, FIGHT_T12):
            check, report = A.decide(line, _gate_t11(), None, _no_ask)
            self.assertEqual(check["attack"]["code"], "B", line)
            self.assertEqual(report["from"], "grammar")

    def _ask_that_needs_the_name(self, prompts: list[str]):
        """The recorded 8B behaviour: no to a line that shows "@B" while the question names someone."""
        def ask(phase, prompt, max_tokens):
            prompts.append(prompt)
            line = prompt.split('The player wrote: "', 1)[1].split('"', 1)[0]
            asked = prompt.rsplit("hurt or kill ", 1)[-1].split("?", 1)[0]
            if phase == A.PHASE_ATTACK:
                return "Yes" if "@" not in line and asked in line else "No, the player does not try to"
            return "No"
        return ask

    def test_fighting_t11_and_t12_find_the_blow_on_guard_1(self):
        for line in (FIGHT_T11, FIGHT_T12):
            prompts: list[str] = []
            check, report = A.decide(line, _gate_t11(), None, self._ask_that_needs_the_name(prompts))
            self.assertIsNotNone(check, line)
            self.assertEqual(check["attack"]["code"], "B")
            self.assertEqual(report["people"], ["B"])
            self.assertTrue(all("@B" not in p for p in prompts))
            # Guard 2 is here too, so Guard 1 is called by his name in the line and in the question.
            self.assertIn(line.replace("@B", "Guard 1"), prompts[0])
            self.assertEqual([a["code"] for a in report["asks"]], ["B", "B"])

    def test_with_two_tagged_the_names_are_their_own(self):
        prompts: list[str] = []
        ask = self._ask_that_needs_the_name(prompts)
        line = "I push past @C and punch @B in the jaw."
        self.assertEqual(A.blow_codes(line), ["B"])
        check, report = A.decide(line, _gate_t11(), None, ask)
        self.assertEqual(check["attack"]["code"], "B")
        self.assertEqual(report["people"], ["B"])
        # Each tagged person by their own name.
        self.assertIn("I push past Guard 2 and punch Guard 1 in the jaw.", prompts[0])

    def test_items_t17_only_lambert_is_asked_and_his_name_is_said_once(self):
        prompts: list[str] = []
        check, report = A.decide(ITEMS_T17 + ITEMS_T17_NOTES, _square_t17(), None, self._ask_that_needs_the_name(prompts))
        self.assertEqual(check["attack"]["code"], "J")
        self.assertEqual(report["people"], ["J"])
        self.assertIn('wrote: "I punch Lambert Nayler hard in the jaw."', prompts[0])

    def test_a_code_with_no_person_here_stays_as_written(self):
        self.assertEqual(A.named_line("I hit @Z and @B.", {"B": "Guard 1"}), "I hit @Z and Guard 1.")


# --- 3. no health off someone the blow cannot reach, or with no blow made -------------------------


FIGHT_COMBAT_B = {
    "status": "resolved_player_attack", "action_kind": "player_attack",
    "target": {"code": "B", "name": "Guard 1"},
    "resolution": {"outcome": "hit", "damage": 4, "target_health_before": 14, "target_health_after": 10},
}


class NoBlowNoHealth(unittest.TestCase):
    def test_fighting_t14_b_at_another_place_takes_nothing(self):
        with mock.patch("app.turn_ledger.note", Notes()), mock.patch.object(world, "_current_turn_number", return_value=14):
            combat = world._build_mechanics_context(_yard_t14(), FIGHT_T14 + AWAY_NOTES + BLOCKED)["combat"]
        self.assertNotIn("resolution", combat)
        self.assertEqual(combat.get("target_candidates"), [])

    def test_a_blocked_body_makes_no_fight(self):
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            out = world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, None, True)
        self.assertEqual(out["combat"]["status"], "not_combat")
        self.assertEqual(notes.named("combat_off_unmade_blow")[0]["why"], "action_blocked")

    def test_items_t43_the_asks_said_no_so_the_fight_does_not_stand(self):
        report = {"asks": [{"phase": "attack_ask", "code": "Q", "reply": "No. The player is not trying to"},
                           {"phase": "attack_ask", "code": "B", "reply": "No. The player's action of kicking"}],
                  "target": None}
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            out = world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, report, False)
        self.assertEqual(out["combat"]["status"], "not_combat")
        self.assertEqual(notes.named("combat_off_unmade_blow")[0]["why"], "asked_no_attack")

    def test_a_fight_with_its_roll_or_no_ask_stands(self):
        with mock.patch("app.turn_ledger.note", Notes()):
            # The asks were not made (no model, or the ask is off): the fight block stands as before.
            self.assertIsNone(world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, {"asks": []}, False))
            self.assertIsNone(world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, None, False))
            # A yes found the attack on B.
            yes = {"asks": [{"phase": "attack_ask", "code": "B", "reply": "Yes"}], "target": {"code": "B"}}
            self.assertIsNone(world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, yes, False))
            # A rolled attack on B stands though an ask about B said no.
            rolled = {"combat": copy.deepcopy(FIGHT_COMBAT_B),
                      "resolved_checks": [{"natural": 15, "outcome": "success", "attack": {"code": "B"}}]}
            no = {"asks": [{"phase": "attack_ask", "code": "B", "reply": "No."}], "target": None}
            self.assertIsNone(world._combat_off_unmade_blow(rolled, no, False))
            # An ask that failed is no answer.
            failed = {"asks": [{"phase": "attack_ask", "code": "B", "reply": "", "error": "TimeoutError"}]}
            self.assertIsNone(world._combat_off_unmade_blow({"combat": copy.deepcopy(FIGHT_COMBAT_B)}, failed, False))


# --- 4. the encounter ends ----------------------------------------------------------------------


def _player(health: int = 20) -> dict:
    return {"name": "Ashen Courier", "health": health, "max_health": 20}


TRAVELER = {"code": "I", "name": "Traveler 1", "health": 9, "max_health": 21, "role": "traveler"}


def _hit_traveler(turn: int, after: int) -> dict:
    target = {**TRAVELER, "health": after}
    return {
        "turn": turn, "player": _player(), "present": [target], "target": target, "sheet": [target],
        "combat": {"status": "resolved_player_attack", "target": {"code": "I", "name": "Traveler 1"},
                   "resolution": {"outcome": "hit", "damage": 3, "target_health_after": after}},
        "player_input": "I attack @I and knock him flat.", "narration": "You knock him flat.",
    }


def _talk(turn: int, line: str, *, health: int = 20, away: list[str] | None = None) -> dict:
    return {"turn": turn, "player": _player(health), "present": [TRAVELER], "sheet": [TRAVELER],
            "combat": {"status": "not_combat"}, "player_input": line, "narration": "Osbert nods.",
            "away": away or []}


class TheFightEnds(unittest.TestCase):
    def test_fighting_t42_t44_a_yield_and_a_truce_close_it(self):
        board = merge_encounter(None, _hit_traveler(42, 9))
        self.assertTrue(board["active"])
        board = merge_encounter(board, _talk(43, 'I lower my fists and say to @I, "You yield, so it ends here. '
                                                 'Apologise to the beekeeper and go on your way."'))
        # Full3 round 3 (2026-11-22): the player lowering their fists and ending it, with no blow either way,
        # is a stand-down, and a stand-down closes the fight now (act_clauses.stands_down). It was a
        # one-turn pause before, closed only by the quiet timeout at T44.
        self.assertFalse(board["active"])
        self.assertEqual(board["closed_turn"], 43)
        self.assertEqual(board["outcome"], "You stood down.")
        board = merge_encounter(board, _talk(44, 'I turn to @A and say, "I told you I would stand with you, Osbert. '
                                                 'I am sorry it came to fists again. Are you hurt?"'))
        self.assertFalse(board["active"])

    def test_one_quiet_turn_with_no_stand_down_is_a_pause(self):
        board = merge_encounter(None, _hit_traveler(42, 9))
        board = merge_encounter(board, _talk(43, 'I say to @I, "Apologise to the beekeeper and go on your way."'))
        self.assertTrue(board["active"], "one quiet turn is a pause")
        board = merge_encounter(board, _talk(44, 'I turn to @A and say, "Are you hurt, Osbert?"'))
        self.assertFalse(board["active"])
        self.assertEqual(board["closed_turn"], 44)

    def test_a_blow_taken_keeps_it_open(self):
        board = merge_encounter(None, _hit_traveler(42, 9))
        board = merge_encounter(board, _talk(43, "I step back.", health=17))
        board = merge_encounter(board, _talk(44, "I step back again.", health=15))
        self.assertTrue(board["active"])
        board = merge_encounter(board, _hit_traveler(45, 6))
        self.assertTrue(board["active"])
        self.assertEqual(board["quiet_turns"], 0)

    def test_foes_at_another_place_leave_the_board_and_zero_health_closes_it(self):
        # T41-T46: Guard 1 and Guard 3 on the road (L3) stayed foes, so Traveler 1 at 0 closed nothing.
        board = merge_encounter(None, _hit_traveler(41, 9))
        board["foes"] += [{"code": "B", "name": "Guard 1", "side": "theirs", "health": 6, "max_health": 21,
                           "health_known": True, "notes": [], "abilities": []},
                          {"code": "E", "name": "Guard 3", "side": "theirs", "health": 17, "max_health": 21,
                           "health_known": True, "notes": [], "abilities": []}]
        packet = _hit_traveler(46, 0)
        packet["away"] = ["B", "E"]
        board = merge_encounter(board, packet)
        self.assertEqual([f["code"] for f in board["foes"]], ["I"])
        self.assertFalse(board["active"])
        self.assertIn("cannot keep fighting", board["outcome"])

    def test_every_foe_gone_elsewhere_closes_it(self):
        board = merge_encounter(None, _hit_traveler(10, 9))
        board = merge_encounter(board, _talk(11, "I wait.", away=["I"]))
        self.assertFalse(board["active"])
        self.assertEqual(board["foes"], [])

    def test_record_encounter_turn_reads_who_is_elsewhere_and_dead(self):
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.executescript(
            """
            CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE player (id INTEGER PRIMARY KEY, name TEXT, health INTEGER, max_health INTEGER,
                                 current_location_id INTEGER);
            CREATE TABLE npcs (id INTEGER PRIMARY KEY, code TEXT, name TEXT, health INTEGER, max_health INTEGER,
                               location_id INTEGER, role TEXT, attitude TEXT, summary TEXT, died_turn INTEGER);
            CREATE TABLE abilities (name TEXT, description TEXT);
            CREATE TABLE party_members (id INTEGER PRIMARY KEY, npc_id INTEGER);
            INSERT INTO player VALUES (1, 'Ashen Courier', 20, 20, 1);
            INSERT INTO npcs VALUES (2, 'B', 'Guard 1', 6, 21, 3, 'guard', 'hostile', '', 0);
            INSERT INTO npcs VALUES (9, 'I', 'Traveler 1', 9, 21, 1, 'traveler', 'hostile', '', 0);
            """
        )
        hit = {"status": "resolved_player_attack", "target": {"code": "I", "name": "Traveler 1"},
               "resolution": {"outcome": "hit", "damage": 3, "target_health_after": 9}}
        board = record_encounter_turn(conn, turn=41, player_input="I attack @I.", narration="You hit him.",
                                      combat=hit, moved=False)
        board["foes"].append({"code": "B", "name": "Guard 1", "side": "theirs", "health": 6, "max_health": 21,
                              "health_known": True, "notes": [], "abilities": []})
        conn.execute("UPDATE settings SET value = ? WHERE key = 'active_encounter'", (__import__("json").dumps(board),))
        conn.execute("UPDATE npcs SET died_turn = 42, health = 3 WHERE code = 'I'")
        board = record_encounter_turn(conn, turn=42, player_input="I look down at him.", narration="He lies still.",
                                      combat={"status": "not_combat"}, moved=False)
        self.assertEqual([f["code"] for f in board["foes"]], ["I"])
        self.assertFalse(board["active"])


if __name__ == "__main__":
    unittest.main()
