"""Movement and the town grid, from the staged full 8B run with the Clerk on (Hermes 3, 2026-11-18).

Findings: docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md (map, factions, magic,
skills and items stages). Three fault classes, each fixed where it is decided:

1. A typed code for a town plot goes into the plot (Stell, 2026-11-18: "go straight into the shop").
   map T16 "I sheathe the knife, leave the birds alone, and go to #L3." from the road outside landed in
   the town (venue_redirect) and the marker two tiles short; T17 "I follow the signpost into town and go
   into #L3." and T18 from the town's row were venue_unreachable: a plot is entered from its door tile
   and nothing walked the player there (town_moves.arrive_at_plot). magic T6 "I go to #L1 and ask @B"
   from the town's grid ended town_stay before the typed code was read (resolve_town_movement).
2. The marker and the location row drift apart (see the classes below).
3. A move the player did not ask for (see the classes below).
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-movement-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import entity_kinds, town_grid as tg, town_moves as tm, turn_ledger, where_ended, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

MAP_T16_LINE = "I sheathe the knife, leave the birds alone, and go to #{code}."
MAP_T16_PROSE = (
    "You leave the songbird's nest undisturbed, sheathing your knife and stepping away. The path south leads "
    "through a stand of tall pines with needles that crunch underfoot. As you walk, the road winds gently towards "
    "{town} in the distance."
)
MAP_T17_LINE = "I follow the signpost into town and go into #{code}."
MAP_T17_PROSE = (
    "You follow the weathered wooden signpost that points north towards {town}, a bustling market town. The road "
    "has grown busier since morning's first light as four merchants prepare to set up their stalls."
)
MAGIC_T6_LINE = (
    'I go to #{code} and ask @B, "Do the gate wardens pay for work against those bandits? I will take the job '
    'if the coin is fair."'
)
MAGIC_T6_PROSE = (
    "You stride purposefully towards the imposing Mosswake Gate, a towering stone arch that blocks your path. "
    "Ahead on the cobbled road, an unnamed guard approaches you with a steely gaze."
)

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


def _turn(result: dict, line: str, *, going: str = "Yes", letter: str | None = None, confirm: str = "No.") -> dict:
    """play_turn's order: the reference asks, the where-ended ask, then apply_turn. Returns the movement report."""
    def kind_ask(system, user, *, trace=None, usage=None, phase="", max_tokens=0):
        return going

    prev_kind = entity_kinds.set_kind_ask(kind_ask)
    prev_where = where_ended.set_ask((lambda s, u: letter if s == "Answer with one letter." else confirm)
                                     if letter else None)
    try:
        entity_kinds.settle_place_reference(result, line)
        if letter:
            with connect().closing() as conn:
                where_ended.ask_where(conn, result, line, result["narration"])
        state = world.apply_turn(result, line)
    finally:
        entity_kinds.set_kind_ask(prev_kind)
        where_ended.set_ask(prev_where)
    return (state or {}).get("movement") or {}


def _here() -> dict:
    with connect().closing() as conn:
        row = conn.execute(
            "SELECT l.* FROM player p JOIN locations l ON l.id = p.current_location_id WHERE p.id = 1"
        ).fetchone()
        return dict(row) if row else {}


def _pos() -> dict | None:
    with connect().closing() as conn:
        return tm.get_position(conn)


def _city(chart: dict) -> tuple[dict, dict]:
    return tg._locate(chart, *tm.player_cell(chart))


class _TownWorld(unittest.TestCase):
    """The generated forest_march world; a named shop plot of the start city realized as a row."""

    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = _city(self.chart)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            town = tg.get_cell(conn, self.chart, int(self.cell["x"]), int(self.cell["y"]), create=True)
            self.plot = next(p for p in town["plots"] if p.get("k") in ("shop", "service") and p.get("f")
                             and p.get("name"))
            self.venue = tm.realize_plot(conn, self.chart, str(self.plot["id"]))
            conn.execute("UPDATE locations SET open_minute = -1, close_minute = -1 WHERE id = ?", (self.venue,))
            self.code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (self.venue,)).fetchone()[0])
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            conn.commit()

    def _outside(self) -> tuple[int, int]:
        """A walkable world cell outside the city within one turn's walk of it."""
        cells = tg._city_cells(self.city)
        for (cx, cy) in sorted(cells):
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (0, 2), (0, -2), (2, 0), (-2, 0)):
                x, y = cx + dx, cy + dy
                if (x, y) not in cells and tg._locate(self.chart, x, y) is None and tm.outside_walkable(self.chart, x, y):
                    return x, y
        self.skipTest("no walkable cell beside the city")

    def _stand_outside(self, name: str = "road south of the town") -> int:
        x, y = self._outside()
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": x, "y": y}
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, ?, '', 1)",
                (world._next_code(conn, "locations", "L"), name),
            )
            here = int(cur.lastrowid)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (here,))
            conn.commit()
        return here

    def _stand_in_town(self, *, position: bool) -> None:
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(self.cell["x"]), "y": int(self.cell["y"])}
            _save_map_payload(chart, conn=conn)
            if position:
                tm.enter_town(conn, chart, None)
            else:
                tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.settle,))
            conn.commit()


class ATypedPlotCodeGoesIn(_TownWorld):
    def test_map_t16_from_the_road_outside_the_walk_ends_inside_the_plot(self):
        self._stand_outside()
        line = MAP_T16_LINE.format(code=self.code)
        result = {"narration": MAP_T16_PROSE.format(town=self.town_name), "player": {"move_to_location": self.town_name}}
        with _notes():
            report = _turn(result, line)
        self.assertEqual(int(_here()["id"]), self.venue, report)
        pos = _pos()
        self.assertIsNotNone(pos)
        self.assertEqual(pos["inside"], str(self.plot["id"]))
        self.assertEqual(tm.player_cell(get_map(None)), (int(self.cell["x"]), int(self.cell["y"])),
                         "the marker is on the plot's cell")
        self.assertEqual([pos["fx"], pos["fy"]], [int(v) for v in self.plot["f"]])

    def test_map_t16_a_closed_plot_leaves_the_player_at_its_door_in_town(self):
        self._stand_outside()
        with connect().closing() as conn:
            conn.execute("UPDATE locations SET open_minute = 600, close_minute = 660 WHERE id = ?", (self.venue,))
            world._pacing_set(conn, "world_minute", 100)
            conn.commit()
        result = {"narration": MAP_T16_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T16_LINE.format(code=self.code))
        self.assertEqual(int(_here()["id"]), self.settle, report)
        pos = _pos()
        self.assertEqual(pos["plot"], str(self.plot["id"]))
        self.assertEqual(pos["inside"], "")
        self.assertEqual(report.get("refused"), "venue_closed", report)

    def test_map_t17_from_the_towns_row_with_no_position_goes_in(self):
        self._stand_in_town(position=False)
        result = {"narration": MAP_T17_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T17_LINE.format(code=self.code), letter="A) still in", confirm="Yes")
        self.assertEqual(int(_here()["id"]), self.venue, report)
        self.assertEqual((_pos() or {}).get("inside"), str(self.plot["id"]))

    def test_map_t17_on_the_towns_grid_the_typed_code_walks_to_the_plot_and_goes_in(self):
        self._stand_in_town(position=True)
        result = {"narration": MAP_T17_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T17_LINE.format(code=self.code), letter="A) still in", confirm="Yes")
        self.assertEqual(int(_here()["id"]), self.venue, report)
        self.assertEqual((_pos() or {}).get("inside"), str(self.plot["id"]))

    def test_far_away_the_journey_still_ends_in_the_town(self):
        # Beyond one turn's walk nothing jumps to the door: the gate's redirect stands.
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            cells = tg._city_cells(self.city)
            far = None
            for d in range(12, 40):
                x, y = int(self.cell["x"]) + d, int(self.cell["y"])
                if (x, y) not in cells and tg._locate(chart, x, y) is None and tm.outside_walkable(chart, x, y):
                    far = (x, y)
                    break
            if far is None:
                self.skipTest("no far cell")
            chart["player"] = {"x": far[0], "y": far[1]}
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            conn.commit()
            self.assertIsNone(tm.arrive_at_plot(conn, str(self.plot["id"])))
        self.assertIsNone(_pos())


class ATypedCodeOutsideTheGridLeavesTheTown(_TownWorld):
    def test_magic_t6_go_to_a_place_outside_the_town_from_its_grid(self):
        with connect().closing() as conn:
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, 'Wardens Waystone', '', 1)",
                (world._next_code(conn, "locations", "L"),),
            )
            gate_id = int(cur.lastrowid)
            gate_code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (gate_id,)).fetchone()[0])
            conn.commit()
        self._stand_in_town(position=True)
        result = {"narration": MAGIC_T6_PROSE, "player": {}}
        with _notes() as ledger:
            report = _turn(result, MAGIC_T6_LINE.format(code=gate_code), letter="B) outside", confirm="Yes, you are")
        self.assertEqual(int(_here()["id"]), gate_id, report)
        self.assertEqual(report.get("rule"), "player_code", report)
        self.assertFalse([n for n in ledger.notes if n.get("decision") == "travel_unresolved"])


if __name__ == "__main__":
    unittest.main()
