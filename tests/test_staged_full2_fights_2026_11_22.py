"""Fight faults from the second full staged 8B run (Hermes 3, Clerk on, 2026-11-22), from its recorded turns.

The lines, codes, names and prose below are the run's own (stage_fighting, stage_factions, stage_magic,
stage_skills, stage_map; brief turn T = trace file number - 1).

1. The attack ask said "No." to plain attack lines ("I punch Elsabet @A in the stomach", fighting T10/T11).
   A first-person strike verb (or a strike sent at someone) with a present person as its object is an
   attack by grammar, with no ask.
2. A blow the player tried and could not make counted as a quiet turn, so the fight closed.
3. Energy: "throw a hard right hook", "drive my knee into their ribs" and "hit @C again" were charged as
   general work and resolved at 0 energy while "punch" lines were blocked (one decision now); a blow
   refused for energy that the prose shows landing gets the engine's line (fighting T29).
4. "A bandit steps out ... slash at the bandit" was bound to Margery (factions T15); "I punch the bandit"
   with no one here rolled defense and no attack (skills T14).
5. "I draw my belt knife ... attack @E with the knife" resolved unarmed (the turn's inventory was empty),
   and "your blade" was cut as an unowned weapon (magic T11).
6. "I sheathe my knife ... and stop fighting" rolled an attack and charged a fight (factions T16).
7. "cast Ember Spark ... light a dry twig, and show @A" opened a fight on Beatrix (magic T2).
8. Health 20 -> 9 with nothing shown: two self-injuries kept because the foe "falls to one knee", one
   rolled from the man's own act "@E blocks the track" (map T11).
9. A person beaten to 0 health (not dead) was filed by witnesses as "Player killed <name>".
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

_ENV = isolated_data_env(tempfile.mkdtemp(prefix="morkyn-full2-fights-"))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Maren", "player_public_name": "Maren", "start_location": "Stookworth",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


from app import attack_intent as A  # noqa: E402
from app import world  # noqa: E402


# --- the run's own lines --------------------------------------------------------------------------

FIGHT_T10 = "I draw back my fist and punch Elsabet @A hard in the face."
FIGHT_T11 = "I punch Elsabet @A in the stomach."
FIGHT_T12 = "I throw a hard right hook at Elsabet @A."
FIGHT_T13 = "I grab Elsabet @A by the collar and drive my knee into their ribs."
FIGHT_T15 = "I hit Elsabet @A again, as hard as I can."
FIGHT_T29 = "I tackle Merchant 2 @C to the ground and punch them."
FIGHT_T29_PROSE = (
    "The market is busy this fine spring morn, with a buzz of trade from the vendors calling out. You weave through "
    "the crowd in your soft-soled boots, making for merchant C.\n\n"
    "Suddenly you see your chance - an opening as C turns to restock their stall. With a burst of energy you lunge, "
    "grabbing them around the waist and tackling them to the ground.\n\n"
    "C yelps as they hit the cobblestones, trying to fend off your punches. But you land two solid blows before three "
    "market guards arrive, pulling you apart with shouts.\n\n"
    "\"Thief! Get away from my stall!\" C gasps out, nursing bruised ribs as you are dragged off by the guards for "
    "the authorities."
)
FIGHT_T38 = "I grab Alditha Oldfield @D by the collar and drive my knee into their ribs."
FIGHT_T44 = "I kick Alditha Oldfield @D in the knee."
FACTIONS_T15 = ("A bandit steps out of the trees, blocks the road and demands the River Guild's toll. "
                "I draw my belt knife and slash at the bandit.")
FACTIONS_T16 = ('I sheathe my knife, step back with my hands open and stop fighting. "Peace. I struck at the wrong '
                'shadow, and I\'m sorry for it."')
SKILLS_T14 = "A bandit steps out of the trees, blocks the road and reaches for my pocket. I punch the bandit hard in the jaw."
MAGIC_T2 = ('I hold out my hand and cast Ember Spark, letting a small flame dance on my fingertips to light a dry twig, '
            'and show @A. "Hedge magic, nothing more. Do folk here trust it?"')
MAGIC_T11 = "I draw my belt knife, cast Ember Spark at @E's face to blind him, and attack @E with the knife."
MAGIC_T11_CUT = [
    "You lower your blade, breathing heavily from the exertion.",
    "With the distraction of flame gone, you lunge at him with your blade, aiming to cut through his defenses.",
]
MAP_T11 = "@E blocks the track and reaches for my purse. I punch @E hard in the jaw."
MAP_T11_PROSE = (
    "You punch the man hard in the jaw, but miss. He staggers back, clutching his face and falling to one knee. "
    "\"Thief!\" he roars. Behind you, another voice calls out, \"Stop right there!\"\n\n"
    "The second man steps into your view – a burly workman with a shock of red hair, holding a short-handled axe.\n\n"
    "\"Give me one good reason I shouldn't cut you down where you stand,\" he says to you, not the first man.\n\n"
    "You have two enemies now and only your fists to defend yourself."
)


def _row(id_: int, code: str, name: str, location_id: int, *, kind: str = "", number: int = 0, role: str = "",
         health: int = 21) -> dict:
    return {"id": id_, "code": code, "name": name, "location_id": location_id, "kind": kind, "kind_number": number,
            "role": role or (kind.lower() if kind else "villager"), "race": "human", "rank": "F",
            "attitude": "neutral", "health": health, "max_health": 21, "attack_min": 2, "attack_max": 6,
            "defense": 3, "dodge": 3, "died_turn": 0, "dead": 0, "stat_profile": {}}


def _state(here: dict, rows: list[dict], *, present: list[str], names: dict, addressed: list[str] | None = None,
           last: str = "") -> dict:
    return {
        "current_location": dict(here),
        "locations": [{**here, "npcs": [copy.deepcopy(r) for r in rows]}],
        "player": {"level": 1, "health": 20, "max_health": 20},
        "inventory": [],
        "settings": {"playthrough_options": {}},
        "conversation_turn": {"addressed": addressed or [], "present": present,
                              "listening": [c for c in present if c not in (addressed or [])], "names": names},
        "last_narration": last,
    }


# Fighting: the market (L1).
ELSABET = _row(1, "A", "Elsabet", 1, role="fishwife")
MERCH1 = _row(2, "B", "Merchant 1", 1, kind="Merchant", number=1)
MERCH2 = _row(3, "C", "Merchant 2", 1, kind="Merchant", number=2)
ALDITHA = _row(4, "D", "Alditha Oldfield", 1, role="weaver")
MARKET_NAMES = {"A": "Elsabet", "B": "Merchant 1", "C": "Merchant 2", "D": "Alditha Oldfield"}


def _market() -> dict:
    return _state({"id": 1, "code": "L1", "name": "Stookworth Market"}, [ELSABET, MERCH1, MERCH2, ALDITHA],
                  present=["A", "B", "C", "D"], names=MARKET_NAMES)


# Factions T15: on the road out of town with Margery carried in the scene.
MARGERY = _row(5, "A", "Margery", 4, role="toll keeper")


def _road(rows: list[dict], present: list[str], names: dict) -> dict:
    return _state({"id": 4, "code": "L4", "name": "Outside Stookworth"}, rows, present=present, names=names)


class Asks:
    """The recorded 8B answer: "No." to every attack ask."""

    def __init__(self, reply: str = "No."):
        self.reply = reply
        self.calls: list[str] = []

    def __call__(self, phase, prompt, max_tokens):
        self.calls.append(phase)
        return self.reply


class Notes:
    def __init__(self):
        self.rows: list[dict] = []

    def __call__(self, area, decision, **detail):
        self.rows.append({"area": area, "decision": decision, **detail})

    def named(self, decision: str) -> list[dict]:
        return [r for r in self.rows if r["decision"] == decision]


# --- 1. a plain attack line is an attack by grammar -----------------------------------------------


class APlainBlowNeedsNoAsk(unittest.TestCase):
    def test_fighting_lines_are_attacks_with_no_ask(self):
        for line, code in ((FIGHT_T10, "A"), (FIGHT_T11, "A"), (FIGHT_T12, "A"), (FIGHT_T13, "A"), (FIGHT_T15, "A"),
                           (FIGHT_T29, "C"), (FIGHT_T38, "D"), (FIGHT_T44, "D")):
            ask = Asks("No.")
            check, report = A.decide(line, _market(), None, ask)
            self.assertIsNotNone(check, line)
            self.assertEqual(check["attack"]["code"], code, line)
            self.assertEqual(report["from"], "grammar", line)
            self.assertEqual(ask.calls, [], line)

    def test_an_unclear_line_is_still_asked(self):
        ask = Asks("No.")
        check, report = A.decide("I step up to Elsabet @A and glare at her.", _market(), None, ask)
        self.assertIsNone(check)
        self.assertTrue(ask.calls)

    def test_a_strike_that_is_no_blow_is_not_read_as_one(self):
        self.assertEqual(A.own_blow_objects("I strike a deal with Elsabet @A."), ["a deal with Elsabet @A"])
        self.assertFalse(A.own_blow_at("I strike a deal with Elsabet @A.", ELSABET, [ELSABET, MERCH1]))
        # Another's blow, speech, a plan and a denial are not the player's own.
        for line in ('"I will punch you, @A," I warn.', "I will not hit Elsabet @A.",
                     "Elsabet @A punches me in the face.", "I would punch Elsabet @A if I dared."):
            self.assertFalse(A.own_blow_at(line, ELSABET, [ELSABET, MERCH1]), line)

    def test_their_is_the_one_person_the_line_names(self):
        self.assertTrue(A.own_blow_at(FIGHT_T13, ELSABET, [ELSABET, MERCH1, MERCH2]))
        self.assertFalse(A.own_blow_at(FIGHT_T13, MERCH1, [ELSABET, MERCH1, MERCH2]))


# --- 2. a tried blow is no quiet turn -------------------------------------------------------------


class ATriedBlowKeepsTheFightOpen(unittest.TestCase):
    def _board(self) -> dict:
        from app.encounter_board import empty_board

        return empty_board() | {"active": True, "foes": [{"code": "C", "name": "Merchant 2", "health": 14,
                                                           "health_known": True, "notes": [], "abilities": []}],
                                "allies": [], "quiet_turns": 0}

    def _turn(self, board: dict, turn: int, attempted: bool) -> dict:
        from app.encounter_board import merge_encounter

        return merge_encounter(board, {"turn": turn, "combat": {"status": "not_combat"}, "moved": False,
                                       "player": {"name": "Maren", "health": 20, "max_health": 20},
                                       "present": [{"code": "C", "name": "Merchant 2", "health": 14, "max_health": 21}],
                                       "attempted": attempted, "narration": "You are too spent.",
                                       "player_input": FIGHT_T29})

    def test_blocked_blows_do_not_close_the_fight(self):
        board = self._board()
        for turn in (30, 31, 32):
            board = self._turn(board, turn, True)
        self.assertTrue(board["active"])
        self.assertEqual(board["quiet_turns"], 0)

    def test_two_turns_with_no_blow_tried_still_close_it(self):
        board = self._board()
        for turn in (30, 31):
            board = self._turn(board, turn, False)
        self.assertFalse(board["active"])


# --- 3. one energy decision for every blow ---------------------------------------------------------


class OneEnergyDecision(unittest.TestCase):
    def test_every_blow_line_is_charged_as_a_fight(self):
        for line in (FIGHT_T10, FIGHT_T11, FIGHT_T12, FIGHT_T13, FIGHT_T15, FIGHT_T29, FIGHT_T38, FIGHT_T44):
            self.assertEqual(world._action_cost_kind(line, {}), "combat", line)
        self.assertNotEqual(world._action_cost_kind(FACTIONS_T16, {}), "combat")

    def _pack(self, energy: int, kind: str = "general") -> dict:
        before = {"energy": energy, "max_energy": 16, "fatigue": 10, "max_fatigue": 20, "mana": 0, "max_mana": 0}
        return {"ok": True, "blocked": False, "kind": kind, "reasons": [], "before": before, "after": before}

    def test_a_found_attack_at_zero_energy_is_blocked_whatever_it_was_charged_as(self):
        notes = Notes()
        with mock.patch("app.turn_ledger.note", notes):
            gated = world._attack_spend_gate(self._pack(0), {"target": {"code": "C", "name": "Merchant 2"}}, {})
        self.assertTrue(gated["blocked"])
        self.assertEqual(gated["kind"], "combat")
        self.assertIn("zero_energy", gated["reasons"])
        self.assertEqual(notes.named("attack_blocked_for_energy")[0]["charged_as"], "general")

    def test_short_of_a_fights_energy_is_blocked(self):
        with mock.patch("app.turn_ledger.note", Notes()):
            gated = world._attack_spend_gate(self._pack(1), {"target": {"code": "C", "name": "Merchant 2"}}, {})
        self.assertTrue(gated["blocked"])
        self.assertIn("insufficient_energy", gated["reasons"])

    def test_rested_or_no_attack_or_already_a_fight_is_left_alone(self):
        with mock.patch("app.turn_ledger.note", Notes()):
            self.assertIsNone(world._attack_spend_gate(self._pack(16), {"target": {"code": "C"}}, {}))
            self.assertIsNone(world._attack_spend_gate(self._pack(0), {"target": None}, {}))
            self.assertIsNone(world._attack_spend_gate(self._pack(0, "combat"), {"target": {"code": "C"}}, {}))

    def test_fighting_t29_the_prose_landing_blows_gets_the_engines_line(self):
        from app import interpreter

        records = {"people": [{**MERCH2}], "places": [], "player_line": FIGHT_T29}
        match = interpreter.Matcher(records["people"], [])
        report: dict = {}
        notes = Notes()
        with mock.patch.object(interpreter, "_note", lambda event, **f: notes("interpreter", event, **f)):
            out = interpreter.show_spent_attack(FIGHT_T29_PROSE, {"_spent_attack": {"code": "C", "name": "Merchant 2"}},
                                                match, report, records)
        self.assertIn("You are too spent to land a blow on", out)
        self.assertIn("[[C]]", out)
        # The draft's words stay.
        self.assertIn("you land two solid blows", out)
        self.assertTrue(notes.named("spent_attack_line_added"))

    def test_a_draft_showing_no_blow_gets_nothing(self):
        from app import interpreter

        records = {"people": [{**MERCH2}], "places": [], "player_line": FIGHT_T29}
        prose = "You reach for Merchant 2 [[C]], but your arms are lead. You sag against the stall, gasping."
        with mock.patch.object(interpreter, "_note", lambda event, **f: None):
            out = interpreter.show_spent_attack(prose, {"_spent_attack": {"code": "C"}},
                                                interpreter.Matcher(records["people"], []), {}, records)
        self.assertEqual(out, prose)


# --- 4. a kind word that is no one present is filed, never someone else -----------------------------


class TheBanditIsFiled(unittest.TestCase):
    def _melee_on(self, ref: dict) -> dict:
        return {"skill_code": "melee", "social": False, "opposition": {"name": ref["name"]},
                "npc_ref": {"code": ref["code"], "name": ref["name"], "role": ref.get("role")}}

    def test_factions_t15_the_bandit_is_minted_not_margery(self):
        minted = _row(9, "F", "Bandit 1", 4, kind="Bandit", number=1)
        asked: list[str] = []

        def minter(kind):
            asked.append(kind)
            return dict(minted)

        inferred = self._melee_on(MARGERY)
        check, report = A.decide(FACTIONS_T15, _road([MARGERY], ["A"], {"A": "Margery"}), inferred, Asks(), minter=minter)
        self.assertEqual(asked, ["bandit"])
        self.assertEqual(check["attack"]["code"], "F")
        self.assertTrue(check["replaces_inferred"])
        self.assertEqual(report["not_the_lines"]["code"], "A")

    def test_with_nothing_filed_the_roll_has_no_target(self):
        inferred = self._melee_on(MARGERY)
        check, report = A.decide(FACTIONS_T15, _road([MARGERY], ["A"], {"A": "Margery"}), inferred, Asks(),
                                 minter=lambda kind: None)
        self.assertIsNone(check)
        self.assertIsNone(report["target"])
        self.assertIsNone(inferred["npc_ref"])
        self.assertEqual(report["unknown_noun"], "bandit")

    def test_skills_t14_the_blow_with_no_attack_roll_files_and_targets_the_bandit(self):
        minted = _row(9, "E", "Bandit 1", 4, kind="Bandit", number=1)
        inferred = {"skill_code": "defense", "social": False, "opposition": None, "npc_ref": None}
        check, report = A.decide(SKILLS_T14, _road([], [], {}), inferred, Asks(), minter=lambda kind: dict(minted))
        self.assertEqual(check["attack"]["code"], "E")
        self.assertEqual(check["skill_code"], "melee")
        self.assertTrue(check["replaces_inferred"])
        self.assertEqual(report["from"], "minted")


# --- 5. a held, readied weapon is the weapon --------------------------------------------------------


KNIFE = {"id": 4, "code": "I4", "name": "Belt knife", "item_type": "tool", "quantity": 1, "equipped_slot": "",
         "stat_modifiers": {}, "rarity": "common", "weight": 1}


class TheKnifeIsTheWeapon(unittest.TestCase):
    def test_magic_t11_the_drawn_knife_is_chosen(self):
        state = {"inventory": [dict(KNIFE)]}
        self.assertEqual(world._selected_attack_weapon(state, MAGIC_T11, {"items": []})["code"], "I4")

    def test_an_empty_turn_inventory_reads_the_save(self):
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("DELETE FROM inventory")
            conn.execute("INSERT INTO inventory (code, name, item_type, quantity) VALUES ('I4', 'Belt knife', 'tool', 1)")
        try:
            weapon = world._selected_attack_weapon({"inventory": []}, MAGIC_T11, {"items": []})
            self.assertEqual(weapon["name"], "Belt knife")
        finally:
            with connect().closing() as conn:
                conn.execute("DELETE FROM inventory")

    def test_your_blade_is_the_held_knife(self):
        from app.prose_state import repair_unowned_weapon

        text = " ".join(["You draw the belt knife and face him."] + MAGIC_T11_CUT + ["He backs away, wary of the steel."])
        out, fixes = repair_unowned_weapon(text, ["Belt knife"], MAGIC_T11)
        self.assertEqual(fixes, [])
        self.assertEqual(out, text)
        # With no edged thing held, the blade is still cut.
        _out, fixes = repair_unowned_weapon(text, ["Rope"], "I raise my fists.")
        self.assertTrue(fixes)


# --- 6. stopping a fight is no blow ------------------------------------------------------------------


class StopFightingIsNoBlow(unittest.TestCase):
    def test_factions_t16(self):
        from app.act_clauses import acts_now
        from app.player_resources import action_kind_from_text
        from app.skill_checks import infer_check_from_action

        self.assertNotIn("fighting", acts_now(FACTIONS_T16))
        self.assertIn("sheathe my knife", acts_now(FACTIONS_T16))
        self.assertNotEqual(world._turn_intent(FACTIONS_T16)[0], "combat")
        self.assertNotEqual(action_kind_from_text(FACTIONS_T16), "combat")
        inferred = infer_check_from_action(FACTIONS_T16, {}) or {}
        self.assertNotIn(inferred.get("skill_code"), A.ATTACK_SKILLS)
        self.assertEqual(A.own_blow_objects(FACTIONS_T16), [])


# --- 7. a peaceful spell opens no fight ------------------------------------------------------------


class APeacefulSpellOpensNoFight(unittest.TestCase):
    POSITIONING = {"status": "combat_positioning", "action_kind": "combat_positioning",
                   "target": {"code": "A", "name": "Beatrix Orme"}}

    def test_magic_t2_the_fight_block_is_taken_off(self):
        notes = Notes()
        report = {"asks": [{"phase": A.PHASE_ATTACK, "code": "A", "reply": "No."}], "target": None,
                  "attack_roll": False, "people": ["A"]}
        with mock.patch("app.turn_ledger.note", notes), mock.patch.object(world, "_encounter_active", return_value=False):
            out = world._combat_off_unmade_blow({"combat": dict(self.POSITIONING)}, report, False)
        self.assertEqual(out["combat"]["status"], "not_combat")
        self.assertEqual(notes.named("combat_off_unmade_blow")[0]["why"], "no_attack_found")

    def test_a_defensive_move_in_a_fight_that_is_on_keeps_it(self):
        report = {"asks": [], "target": None, "attack_roll": False}
        with mock.patch("app.turn_ledger.note", Notes()), mock.patch.object(world, "_encounter_active", return_value=True):
            self.assertIsNone(world._combat_off_unmade_blow({"combat": dict(self.POSITIONING)}, report, False))

    def test_the_reader_not_run_changes_nothing(self):
        with mock.patch("app.turn_ledger.note", Notes()), mock.patch.object(world, "_encounter_active", return_value=False):
            self.assertIsNone(world._combat_off_unmade_blow({"combat": dict(self.POSITIONING)}, {}, False))


# --- 8. no hurt the prose does not show on the player --------------------------------------------


class NoUnshownHurt(unittest.TestCase):
    MELEE_MISHAP = {"skill": {"code": "melee"}, "natural": 1, "outcome": "critical_failure",
                    "injury": {"kind": "self_injury", "limb": "ribs", "health_delta": -3, "lasting": True,
                               "summary": "Unskilled with Melee: you injure your own ribs."}}
    SURVIVAL_MISHAP = {"skill": {"code": "survival"}, "natural": 1, "outcome": "critical_failure",
                       "injury": {"kind": "self_injury", "limb": "leg", "health_delta": -6, "lasting": True,
                                  "summary": "Botched Survival: you hurt your leg."}}

    def test_map_t11_the_foes_fall_is_not_the_players_hurt(self):
        from app.skill_checks import prose_shows_hurt

        self.assertFalse(prose_shows_hurt(MAP_T11_PROSE, self.MELEE_MISHAP["injury"]))
        with mock.patch("app.turn_ledger.note", Notes()):
            kept = world.drop_unshown_check_injuries([dict(self.MELEE_MISHAP), dict(self.SURVIVAL_MISHAP)], MAP_T11_PROSE)
        self.assertEqual([k["injury"] for k in kept], [None, None])
        # The player's own hurt is still shown.
        self.assertTrue(prose_shows_hurt(MAP_T11_PROSE + " Pain flares in your ribs.", self.MELEE_MISHAP["injury"]))

    def test_the_mans_own_act_rolls_nothing_for_the_player(self):
        from app.skill_checks import _strip_others_acts, infer_check_from_action

        self.assertEqual(_strip_others_acts(MAP_T11, set()).strip(), "I punch @E hard in the jaw.")
        self.assertNotEqual((infer_check_from_action(MAP_T11, {}) or {}).get("skill_code"), "survival")


# --- 9. health 0 is down, not dead -------------------------------------------------------------------


class DownIsNotDead(unittest.TestCase):
    def setUp(self):
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            conn.execute("DELETE FROM npcs")
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0] or 1)
            for code, name, health in (("C", "Merchant 2", 3), ("B", "Merchant 1", 21)):
                conn.execute(
                    "INSERT INTO npcs (code, name, location_id, health, max_health, role, attitude, summary) "
                    "VALUES (?, ?, ?, ?, 21, 'merchant', 'neutral', '')", (code, name, here, health))

    def _reasons(self) -> list[str]:
        with self.connect().closing() as conn:
            try:
                return [str(r[0] or "") for r in conn.execute("SELECT reason FROM npc_relationship_log").fetchall()]
            except Exception:
                return [str(r[0] or "") for r in conn.execute(
                    "SELECT last_reason FROM npc_player_relationships").fetchall()]

    def test_a_beating_to_zero_is_not_a_kill(self):
        combat = {"status": "resolved_player_attack", "target": {"code": "C", "name": "Merchant 2"},
                  "player_attack": {"weapon": "unarmed"},
                  "resolution": {"outcome": "hit", "damage": 5}}
        with self.connect().closing() as conn:
            world._apply_deterministic_combat(conn, combat, 30)
            health = conn.execute("SELECT health FROM npcs WHERE code = 'C'").fetchone()[0]
            rows = [dict(r) for r in conn.execute(
                "SELECT n.code, r.* FROM npc_player_relationships r JOIN npcs n ON n.id = r.npc_id").fetchall()]
        self.assertEqual(health, 0)
        text = repr(rows)
        self.assertNotIn("killed", text)
        self.assertIn("beat Merchant 2 down", text)

    def test_the_death_on_record_is_the_kill(self):
        with self.connect().closing() as conn:
            npc_id = int(conn.execute("SELECT id FROM npcs WHERE code = 'C'").fetchone()[0])
            world.witnesses_of_player_kill(conn, npc_id, "Merchant 2", 31)
            rows = [dict(r) for r in conn.execute(
                "SELECT n.code, r.* FROM npc_player_relationships r JOIN npcs n ON n.id = r.npc_id").fetchall()]
        self.assertIn("Player killed Merchant 2 nearby", repr(rows))


if __name__ == "__main__":
    unittest.main()
