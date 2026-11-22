"""Moves, energy and engine text, from the sixth full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-23-full6 stage_magic, stage_factions, stage_fighting_p,
stage_relationships, stage_map (trace file number = turn + 1).

1. 'I step back from @C ... "Go your way." I let him leave.' (magic T14): the move was held, yet the story walk
   ran four tiles east, the direction taken from the name of the place stood in ("East Coast Highway"), and
   "I let him leave" read as the player leaving. The marker now walks only after an accepted place change or
   for a line that asks to go; "let/watch <person> <verb>" is that person's act.
2. "I walk out through the town gate onto the east road, away from Stookworth." (factions T15): the draft's
   MOVE put the player back inside a lodge. A line whose last doorway motion is out does not enter a building
   it does not name.
3. "I turn on Theobald @C ... punch him hard in the face." (fighting T8): charged a fight's cost before the
   attack reader found no blow. With no blow made, the act costs what a plain act costs.
4. "... sleep through the night, eight hours, to mend." (fighting T41): "to mend" rolled craft and the failed
   check's "the work is not done" reached the story. A purpose after a rest verb is not an act done now.
5. Engine text in the story: a packet rule repeated (fighting T13, T41), SUMMARY/SCENE/GOAL with no OPS header,
   a code fence and the model's talk after it (relationships T10), literal "\\n" (relationships T8), map cells
   (map T12), a signed sum (map T15, from the clerk's done line "-2 gold"), an N/M health count (fighting T45).
"""
from __future__ import annotations

import contextlib
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full6-moves-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import act_clauses, currency, player_resources, prose_state, tile_world, turn_dsl, turn_ledger, world  # noqa: E402
from app import town_grid as tg, town_moves as tm  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

MAGIC_T14 = ('I step back from @C with my hands open. "Enough. I have no wish to fight further. Go your way." '
             'I let him leave.')
FACTIONS_T15 = "I walk out through the town gate onto the east road, away from Stookworth."
FIGHTING_T8 = "I turn on Theobald @C, draw back my fist and punch him hard in the face."
FIGHTING_T41 = ("I lie down on the bench at the edge of the market and sleep through the night, eight hours, "
                "to mend.")

_BASE: Path | None = None
_COPIES = 0


def _base() -> Path:
    global _BASE
    if _BASE is None:
        os.environ["AI_RPG_DB"] = str(_TMP / "base.db")
        init_db()
        generate_scaled_world(preset_id="forest_march", seed=20261008, density_percent=60, notice_percent=40)
        _BASE = _TMP / "base.db"
    return _BASE


def _fresh() -> dict:
    global _COPIES
    base = _base()
    _COPIES += 1
    target = _TMP / f"world_{_COPIES}.db"
    shutil.copy(base, target)
    os.environ["AI_RPG_DB"] = str(target)
    tg.clear_caches()
    return get_map(None)


@contextlib.contextmanager
def _notes():
    ledger = turn_ledger.Ledger("test")
    token = turn_ledger._CURRENT.set(ledger)
    try:
        yield ledger
    finally:
        turn_ledger._CURRENT.reset(token)


def _decisions(ledger) -> list[str]:
    return [str(n.get("decision") or "") for n in ledger.notes]


class _World(unittest.TestCase):
    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = tg._locate(self.chart, *tm.player_cell(self.chart))
        self.cells = tg._city_cells(self.city)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            conn.commit()

    def _row(self, name: str, **fields) -> int:
        with connect().closing() as conn:
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, ?, '', 1)",
                (world._next_code(conn, "locations", "L"), name),
            )
            row_id = int(cur.lastrowid)
            for key, value in fields.items():
                conn.execute(f"UPDATE locations SET {key} = ? WHERE id = ?", (value, row_id))
            conn.commit()
        return row_id

    def _code(self, row_id: int) -> str:
        with connect().closing() as conn:
            return str(conn.execute("SELECT code FROM locations WHERE id = ?", (row_id,)).fetchone()[0])

    def _stand_outside(self) -> tuple[int, tuple[int, int]]:
        with connect().closing() as conn:
            code = tm.outside_code(conn, self.city)
            outside = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            chart = get_map(None, conn=conn)
            spot = None
            for (cx, cy) in sorted(self.cells):
                x, y = cx + 3, cy
                if tg._locate(chart, x, y) is None and tm.outside_walkable(chart, x, y):
                    chart["player"] = {"x": x, "y": y}
                    spot = (x, y)
                    break
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (outside,))
            conn.commit()
        return outside, spot

    def _stand_in_town(self, name: str) -> int:
        start = self._row(name, parent_id=self.settle)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(self.cell["x"]), "y": int(self.cell["y"])}
            _save_map_payload(chart, conn=conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (start,))
            conn.commit()
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around.")
            tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=1)
            conn.commit()
        return start


# ---------------------------------------------------------------------------------------------------------
# 1. No story walk without an accepted move; another person's act is theirs
# ---------------------------------------------------------------------------------------------------------


class LettingHimLeaveIsNoWalk(_World):
    def test_magic_t14_the_line_does_not_ask_to_go(self):
        with connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, MAGIC_T14))
        self.assertNotIn("leave", act_clauses.acts_now(MAGIC_T14))

    def test_magic_t14_the_marker_stays(self):
        outside, spot = self._stand_outside()
        result = {"player": {}, "map_walk": {"direction": "east", "steps": 4}}
        report = {"status": "dropped_unshown", "from": self._code(outside)}
        with _notes() as ledger, connect().closing() as conn:
            out = world._apply_story_map_walk(conn, result, MAGIC_T14, "player", report)
            chart = get_map(None, conn=conn)
        self.assertEqual(out.get("reason"), "no_accepted_move", out)
        self.assertEqual((int(chart["player"]["x"]), int(chart["player"]["y"])), spot)
        self.assertIn("map_walk_no_accepted_move", _decisions(ledger))

    def test_a_walk_the_line_asks_for_is_not_stopped_by_the_gate(self):
        outside, _ = self._stand_outside()
        result = {"player": {}, "map_walk": {"direction": "east", "steps": 2}}
        report = {"status": "none", "from": self._code(outside)}
        with _notes() as ledger, connect().closing() as conn:
            world._apply_story_map_walk(conn, result, "I walk east along the road.", "player", report)
        self.assertNotIn("map_walk_no_accepted_move", _decisions(ledger))

    def test_asking_along_in_speech_still_asks_to_go(self):
        with connect().closing() as conn:
            self.assertTrue(world.line_asks_to_go(conn, '"Come with me, Rolf." I nod toward the road.'))
            self.assertTrue(world.line_asks_to_go(conn, "I ask Mara to take me to the clinic."))

    def test_let_him_lead_me_stays_the_players_act(self):
        self.assertIn("lead me", act_clauses.acts_now("I let him lead me to the market."))
        self.assertIn("leave", act_clauses.acts_now("I leave the inn."))


# ---------------------------------------------------------------------------------------------------------
# 2. A line that goes out does not enter a building it does not name
# ---------------------------------------------------------------------------------------------------------


class GoingOutIsNoGoingIn(_World):
    def test_factions_t15_the_drafts_enter_is_held(self):
        start = self._stand_in_town("Town Gate")
        lodge = self._row("Gilchrist's Lodge", parent_id=self.settle)
        code = self._code(lodge)
        result = {"player": {"move_to_location_code": code}, "map_walk": None}
        report = {"status": "model", "rule": "model_move", "from": self._code(start), "destination": code}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, FACTIONS_T15, "You step into Gilchrist's Lodge.")
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["rule"], "enter_on_leave")
        self.assertIsNone(result["player"]["move_to_location_code"])
        self.assertIn("enter_held_line_leaves", _decisions(ledger))

    def test_a_typed_code_still_enters(self):
        start = self._stand_in_town("Town Gate")
        lodge = self._row("Gilchrist's Lodge", parent_id=self.settle)
        code = self._code(lodge)
        result = {"player": {"move_to_location_code": code}}
        report = {"status": "repaired", "rule": "player_code", "from": self._code(start), "destination": code}
        with connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, f"I walk out of the gate and go to #{code}.",
                                           "You go to the lodge.")
        self.assertEqual(out["rule"], "player_code")
        self.assertEqual(result["player"]["move_to_location_code"], code)

    def test_walking_out_of_the_shop_still_exits(self):
        shop = self._stand_in_town("Gage's Shop")
        result = {"player": {}, "_town_turn": {"plan": {"kind": "exit", "rule": "town_exit"}}}
        report = {"status": "model", "rule": "town_exit", "from": self._code(shop), "destination": self.town_name}
        with connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, "I walk out of the shop into the street.",
                                           "You step out into the street.")
        self.assertEqual(out["rule"], "town_exit")
        self.assertIsNotNone(result["_town_turn"]["plan"])


# ---------------------------------------------------------------------------------------------------------
# 3. No blow made: a plain act's cost
# ---------------------------------------------------------------------------------------------------------


class AnUnmadeBlowCostsAPlainAct(_World):
    def _spend(self) -> tuple[dict, dict]:
        with connect().closing() as conn:
            player_resources.set_player_resources(conn, energy=16, fatigue=0)
            player_resources.save_resource_carry(conn, {"energy": 0.0, "fatigue": 0.0, "mana": 0.0})
            before = player_resources.get_player_resources(conn)
            pack = player_resources.apply_action_spend(conn, kind="combat", minutes=6)
            conn.commit()
        return before, pack

    def test_fighting_t8_charged_as_a_plain_act(self):
        before, pack = self._spend()
        self.assertEqual(pack["kind"], "combat")
        with _notes() as ledger:
            out = world._reprice_unmade_blow(pack, {"combat": {"status": "not_combat"}}, [])
        self.assertIsNotNone(out)
        self.assertGreaterEqual(int(out["after"]["energy"]), int(before["energy"]) - 1)
        self.assertEqual(int(out["after"]["fatigue"]), int(before["fatigue"]))
        self.assertIn("unmade_blow_charged_as_plain_act", _decisions(ledger))

    def test_a_rolled_blow_keeps_the_fights_cost(self):
        _before, pack = self._spend()
        checks = [{"natural": 12, "skill": {"code": "melee"}}]
        self.assertIsNone(world._reprice_unmade_blow(pack, {}, checks))

    def test_a_fight_on_keeps_the_fights_cost(self):
        _before, pack = self._spend()
        self.assertIsNone(world._reprice_unmade_blow(pack, {"combat": {"status": "active"}}, []))


# ---------------------------------------------------------------------------------------------------------
# 4. A purpose after a rest verb is not an act
# ---------------------------------------------------------------------------------------------------------


class SleepingToMendIsSleep(unittest.TestCase):
    def test_fighting_t41_no_mend_act(self):
        acts = act_clauses.acts_now(FIGHTING_T41)
        self.assertNotIn("mend", acts)
        self.assertIn("sleep", acts)
        rules = prose_state.act_rules(acts)
        self.assertNotEqual((rules or {}).get("skill_code"), "craft", rules)

    def test_fighting_t41_still_sleep(self):
        self.assertEqual(player_resources.recovery_kind(FIGHTING_T41), "sleep")

    def test_a_mend_with_no_rest_is_still_an_act(self):
        self.assertIn("mend", act_clauses.acts_now("I sit down to mend my cloak."))


# ---------------------------------------------------------------------------------------------------------
# 5. Engine text in the story
# ---------------------------------------------------------------------------------------------------------


class EngineTextIsCut(unittest.TestCase):
    def test_fighting_t13_packet_rule_echo(self):
        text = ("Your swing goes wide. But you're still unskilled with Melee - it goes wrong or falls short: "
                "the work is not done. Theobald laughs.")
        out, fixes = prose_state.repair_meta_leaks(text)
        self.assertEqual(out, "Your swing goes wide. Theobald laughs.")
        self.assertEqual(fixes[0]["why"], "packet_rule_echo")

    def test_fighting_t41_packet_rule_echo(self):
        self.assertTrue(prose_state.repeats_packet_rule(
            "Your attempts to mend have gone wrong or fallen short: the work is not done."))
        self.assertFalse(prose_state.repeats_packet_rule('"The work is not done," she says, "it goes wrong or falls short."'))
        self.assertFalse(prose_state.repeats_packet_rule("You work the leather until the seam holds."))

    def test_headless_op_block_split(self):
        text = ("You nod to the smith and leave the forge.\n\nSUMMARY: The player left the forge.\n"
                "SCENE: street\nGOAL: find an inn")
        with _notes() as ledger:
            narration, ops = turn_dsl.split_nar_ops(text)
        self.assertEqual(narration.strip(), "You nod to the smith and leave the forge.")
        self.assertIn("SUMMARY:", ops)
        self.assertIn("headless_op_block_split", _decisions(ledger))

    def test_one_colon_line_is_prose(self):
        text = "You read the sign.\n\nNote: the gate closes at dusk."
        narration, _ops = turn_dsl.split_nar_ops(text)
        self.assertIn("the gate closes at dusk", narration)

    def test_relationships_t10_code_fence_and_talk_cut(self):
        draft = ('She smiles. "I admire anyone who works hard."\n```scss\n\nYou\'ve given me no world_state. '
                 'Could you send over a complete world_state?')
        kept, tail = prose_state.cut_code_fence(draft)
        self.assertEqual(kept, 'She smiles. "I admire anyone who works hard."')
        self.assertTrue(tail.startswith("```"))
        out, fixes = prose_state.repair_meta_leaks(draft)
        self.assertNotIn("world_state", out)
        self.assertIn("code_fence_tail", [f["why"] for f in fixes])

    def test_a_wrapping_fence_keeps_the_story(self):
        self.assertEqual(prose_state.cut_code_fence("```\nYou walk in.\n```"), ("You walk in.", "```"))
        self.assertEqual(prose_state.cut_code_fence("No fence here."), ("No fence here.", ""))

    def test_relationships_t8_literal_newline(self):
        out, fixes = prose_state.repair_meta_leaks("She smiles.\\n\\nYou leave the stall.")
        self.assertEqual(out, "She smiles.\n\nYou leave the stall.")
        self.assertEqual(fixes[0]["why"], "literal_newline")

    def test_fighting_t45_health_count(self):
        out, fixes = prose_state.repair_meta_leaks(
            "Your fist cracks into his jaw. He's taken 4 damage from your punch and is now at 17/20 health. He reels.")
        self.assertEqual(out, "Your fist cracks into his jaw. He reels.")
        self.assertEqual(fixes[0]["why"], "status_line")

    def test_map_t15_signed_sum(self):
        out, fixes = prose_state.repair_meta_leaks('You nod, handing over -2 gold in payment. "That\'s -2 gold," he jokes.')
        self.assertEqual(out, 'You nod, handing over 2 gold in payment. "That\'s -2 gold," he jokes.')
        self.assertEqual(fixes[0]["why"], "signed_sum")

    def test_map_t15_the_clerks_done_line_has_no_sign(self):
        cset = currency.CURRENCY_SETS["coin_medieval"]
        req = {"act": "buy", "item": {"name": "simple waterskin"}}
        out = {"facts": {"other": {"name": "Humphrey Tapley", "code": "B"}, "price": 20000}}
        line = world._clerk_done_line(req, out, cset)
        self.assertEqual(line, "the simple waterskin from Humphrey Tapley [[B]], for 2 gold")
        sell = world._clerk_done_line({"act": "sell", "item": {"name": "radio"}}, out, cset)
        self.assertNotIn("+", sell)


class MapCellsAreWords(unittest.TestCase):
    def test_map_t12_distance_words(self):
        self.assertEqual(tile_world.distance_words(0), "right here")
        self.assertEqual(tile_world.distance_words(1), "close by")
        self.assertEqual(tile_world.distance_words(4), "a short walk away")
        self.assertEqual(tile_world.distance_words(8), "a long walk away")
        self.assertEqual(tile_world.distance_words(9), "far away")


if __name__ == "__main__":
    unittest.main()
