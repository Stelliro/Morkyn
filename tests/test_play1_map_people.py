"""
People in view on the Settlement map, selectable into the player's line (Stell, 2026-12-15).

"the player should never need to type the @B call we need a way to be able to select them on the map, maybe putting
it in the text input for them." GET /api/town/people (app/map_people.py) sends the page each living person the census
counts as in view of the player (the place's rows less census_play.out_of_view_ids, the narrator's own rule), under
the label the player may see (app/shown_as.py), with where they stand on the town grid. The page draws a line diamond
for each, shows the label only in the hover tip, and a click puts ``@<code>`` in the player's line through insertRef.

No model runs: the drafts are fakes, as in tests/test_play1_shown_as.py.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)
import test_play1_shown_as as A  # noqa: E402

APP_JS = ROOT / "static" / "app.js"


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _sent() -> tuple[dict, str]:
    """What GET /api/town/people sends the page (through the response class every route uses)."""
    from app.main import _ShownJSON, api_town_people

    body = _ShownJSON(api_town_people()).body.decode("utf-8")
    return json.loads(body), body


def _in_view_ids() -> set[int]:
    """The census's own in-view rule: the place's living rows less out_of_view_ids."""
    from app import census_play
    from app import world as W
    from app.db import connect

    with connect().closing() as conn:
        here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
        unseen = census_play.out_of_view_ids(conn, here)
        return {int(r["id"]) for r in conn.execute("SELECT * FROM npcs WHERE location_id = ?", (here,)).fetchall()
                if int(r["id"]) not in unseen and not W._dead_row(r)}


class WhoIsSent(unittest.TestCase):
    def test_the_people_in_view_are_sent_with_code_label_and_spot_and_no_unknown_name(self):
        seated = A._street_game()
        self.assertTrue(seated)
        with S._census_on():
            view, raw = _sent()
            expected = _in_view_ids()
            spot = S._spot()
        self.assertTrue(view["available"])
        self.assertEqual(view["city_id"], spot["city_id"])
        people = view["people"]
        self.assertTrue(people, "a street at 8:00 has someone in view")
        self.assertEqual({p["npc_id"] for p in people}, expected)
        # Outdoors only the people handed in detail are in view; the counted others are not sent.
        others = {int(r["id"]) for r in seated} - expected
        self.assertTrue(others, "the street has counted others (STREET_HANDED_MAX)")
        by_id = {int(r["id"]): r for r in seated}
        for p in people:
            row = by_id[p["npc_id"]]
            self.assertEqual(p["code"], row["code"].upper())
            self.assertIs(p["known"], False)
            self.assertIn(A._base(p["shown_as"]), A.LOOKS, p)
            self.assertEqual(p["name"], p["shown_as"])
            self.assertEqual(p["role"], "", "a stranger's trade is not sent")
            self.assertIs(p["foe"], False)
            self.assertNotIn(row["name"], raw, "the real name of someone not yet known leaves the server")
            self.assertEqual((p["cx"], p["cy"]), (spot["cx"], spot["cy"]))
            self.assertIsInstance(p["fx"], (int, float))
            self.assertIsInstance(p["fy"], (int, float))
            self.assertIn(p["at"], ("street", "door", "inside", "with_you"))
            self.assertTrue(p["doing"], p)
        for rid in others:
            self.assertNotIn(by_id[rid]["name"], raw)
        self.assertIn(f'"{people[0]["code"]}"', raw)

    def test_a_known_person_is_sent_by_name_with_their_trade(self):
        A._street_game()
        with S._census_on():
            first = _sent()[0]["people"][0]
            row = S._rows("SELECT * FROM npcs WHERE id = ?", first["npc_id"])[0]
            S._learn(row["name"])
            view, raw = _sent()
        again = next(p for p in view["people"] if p["npc_id"] == first["npc_id"])
        self.assertIs(again["known"], True)
        self.assertEqual(again["shown_as"], row["name"])
        self.assertEqual(again["role"], row["role"])
        self.assertIn(row["name"], raw)

    def test_the_dead_and_people_at_another_place_are_not_sent(self):
        A._street_game()
        with S._census_on():
            people = _sent()[0]["people"]
            self.assertGreaterEqual(len(people), 2)
            dead, away = people[0], people[1]
            from app.db import connect

            with connect().closing() as conn:
                # Another settlement's place: a row of its own, in another city.
                other = conn.execute("INSERT INTO locations (code, name, summary, city_id) VALUES "
                                     "('L900', 'Farmoor', 'a town far off', 'C999')").lastrowid
                conn.execute("UPDATE npcs SET died_turn = 1 WHERE id = ?", (dead["npc_id"],))
                conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (other, away["npc_id"]))
                conn.commit()
            ids = {p["npc_id"] for p in _sent()[0]["people"]}
        self.assertNotIn(dead["npc_id"], ids)
        self.assertNotIn(away["npc_id"], ids)

    def test_a_foe_of_the_open_fight_is_marked(self):
        A._street_game()
        with S._census_on():
            first = _sent()[0]["people"][0]
            board = {"active": True, "foes": [{"code": first["code"]}]}
            with mock.patch("app.encounter_board.load_encounter", return_value=board):
                view, _raw = _sent()
        marked = {p["code"]: p["foe"] for p in view["people"]}
        self.assertIs(marked[first["code"]], True)
        self.assertEqual(sum(marked.values()), 1)

    def test_inside_a_plot_everyone_stands_in_that_plot(self):
        with S._census_on():
            S._base_game()
            S._opening()
            S._play("I walk into the inn.", "You push open the door of the inn. Warm air and the smell of ale.")
            view, raw = _sent()
            spot = S._spot()
            expected = _in_view_ids()
        self.assertIsNotNone(spot["plot"])
        people = view["people"]
        self.assertTrue(people, "the inn's keeper is in")
        self.assertEqual({p["npc_id"] for p in people}, expected)
        for p in people:
            self.assertEqual((p["cx"], p["cy"]), (spot["cx"], spot["cy"]))
            if p["at"] == "inside":
                self.assertEqual(p["plot"], spot["plot_ref"])
        self.assertTrue(any(p["at"] == "inside" for p in people), people)

    def test_census_off_sends_nothing(self):
        A._street_game()
        view, raw = _sent()
        self.assertEqual(view, {"available": False, "reason": "census off", "people": []})


class TownCanvas(unittest.TestCase):
    def test_the_page_fetches_draws_and_inserts_the_tag(self):
        text = APP_JS.read_text(encoding="utf-8")
        for needle in (
            'fetch("/api/town/people"',                    # one route for the people
            "const peopleLoaded = refreshTownPeople();",   # refreshed with the streets after every turn
            "paintTownPeople(ctx, geo, tokens);",          # drawn on the streets canvas
            'danger: cssToken("--moon"',                   # a foe takes the danger token
            'insertRef("npc", String(person.code));',      # a click is a tag in the line, never a turn
            "tip.textContent = townPersonTip(person);",    # the label only on hover
            "const person = townPersonUnder(at.x, at.y);", # a person wins over the plot beneath
        ):
            self.assertIn(needle, text)
        paint = re.search(r"^function paintTownPeople\(.*?^\}\n", text, re.M | re.S).group(0)
        self.assertNotIn("fillText", paint, "no label beside a marker")
        self.assertNotIn("fill()", paint, "a line, never a fill")

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_fan_hit_and_tip_in_node(self):
        text = APP_JS.read_text(encoding="utf-8")

        def lift(name: str) -> str:
            match = re.search(rf"^function {name}\(.*?^\}}\n", text, re.M | re.S)
            self.assertTrue(match, name)
            return match.group(0)

        script = "const TOWN_PERSON_RING = 8;\nconst TOWN_PERSON_HIT = 8;\n" + "\n".join(
            lift(n) for n in ("townFanOffset", "townPersonAt", "townPersonTip")) + r"""
const one = townFanOffset(0, 1, 10);
const around = townFanOffset(0, 1, 10, true);
const ten = Array.from({ length: 10 }, (_, i) => townFanOffset(i, 10, 10));
const keys = new Set(ten.map((o) => `${o.dx},${o.dy}`));
const minGap = Math.min(...ten.flatMap((a, i) => ten.slice(i + 1).map((b) => Math.hypot(a.dx - b.dx, a.dy - b.dy))));
const pts = ten.map((o, i) => ({ person: { code: "P" + i }, x: 100 + o.dx, y: 100 + o.dy }));
const picked = pts.map((p) => townPersonAt(pts, p.x, p.y)?.code);
process.stdout.write(JSON.stringify({
  one, around, distinct: keys.size, minGap, picked,
  miss: townPersonAt(pts, 300, 300), empty: townPersonAt([], 0, 0),
  tipUnknown: townPersonTip({ shown_as: "a woman (B)", role: "", doing: "walking" }),
  tipKnown: townPersonTip({ shown_as: "Mara Fenwick", role: "rope_maker", doing: "" }),
}));
"""
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertEqual(out["one"], {"dx": 0, "dy": 0})
        self.assertNotEqual(out["around"], {"dx": 0, "dy": 0}, "beside the player, never on the player's marker")
        self.assertEqual(out["distinct"], 10)
        self.assertGreaterEqual(out["minGap"], 5)
        self.assertEqual(out["picked"], [f"P{i}" for i in range(10)], "each fanned marker picks its own person")
        self.assertIsNone(out["miss"])
        self.assertIsNone(out["empty"])
        self.assertEqual(out["tipUnknown"], "a woman (B) · walking")
        self.assertEqual(out["tipKnown"], "Mara Fenwick · rope maker")


if __name__ == "__main__":
    unittest.main()
