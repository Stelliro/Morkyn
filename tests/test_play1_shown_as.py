"""
What the screen calls a person whose name the player has not learned (Stell, 2026-12-15).

"we need to keep in mind what is visible so instead of saying a name or role state as 'person' or something more
fitting, when the player learns their name, that title should change."

Before: the narrator's packet carried ``name_known: False``, but /api/state (and every response that embeds it)
sent the stored name, and the page showed it in the people panels, the talk target, the Combat tab and wherever the
prose's [[B]] code was rendered (entityLabel read ``name``). Now the engine (app/shown_as.py) gives every person the
label the player should see, the page reads it, and the real name of someone not yet known is in no response the
page reads (app/main.py ``_ShownJSON``).

No model runs: the drafts are fakes, as in tests/test_play1_road.py.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)
import test_play1_road as R  # noqa: E402

APP_JS = ROOT / "static" / "app.js"
LOOKS = {"a girl", "a boy", "a child", "a young woman", "a young man", "a young person", "a woman", "a man",
         "a person", "an old woman", "an old man", "an old person"}


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _page(content=None):
    """What the page is sent: the state through the response class every JSON route uses."""
    from app.main import _ShownJSON
    from app.world import get_state

    body = _ShownJSON(get_state() if content is None else content).body
    return json.loads(body.decode("utf-8")), body.decode("utf-8")


def _people_by_code(view: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for loc in view.get("locations") or []:
        for npc in loc.get("npcs") or []:
            out[str(npc.get("code") or "").upper()] = npc
    return out


def _base(label: str) -> str:
    return re.sub(r" \([A-Z]+\)$", "", label)


def _street_game() -> list[dict]:
    """The start street with its people seated (the opening at 8:00), none of them met."""
    S._base_game()
    S._set_clock(8 * 60)
    with S._census_on():
        S._opening()
    return S._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') != '' ORDER BY id")


class Residents(unittest.TestCase):
    def test_a_resident_not_met_is_shown_as_they_look_and_their_name_is_in_no_field(self):
        seated = _street_game()
        self.assertTrue(seated)
        with S._census_on():
            view, raw = _page()
        people = _people_by_code(view)
        for row in seated:
            shown = people[row["code"].upper()]
            self.assertIs(shown.get("name_known"), False, shown)
            self.assertIn(_base(shown["shown_as"]), LOOKS, shown)
            self.assertEqual(shown["name"], shown["shown_as"])
            self.assertNotIn(row["name"], raw, "the real name of someone not yet known leaves the server")
            sex, band = S._rows("SELECT sex, age_band FROM cast WHERE id = ?", row["cast_id"])[0].values()
            from app.shown_as import looks_label

            self.assertEqual(_base(shown["shown_as"]), looks_label(sex, band))

    def test_a_name_the_player_writes_is_not_learned_by_writing_it(self):
        """Stell, 2026-12-15: naming someone not yet met plays no turn (app/unmet_names.py), so writing the name
        no longer teaches it (this test pinned the old rule: the label became the name once the player wrote it)."""
        seated = _street_game()
        first = seated[0]
        with S._census_on():
            out = S._play(f"I wave to {first['name']}.")
            view, raw = _page()
        self.assertIs(out.get("advanced_turn"), False)
        shown = _people_by_code(view)[first["code"].upper()]
        self.assertIs(shown.get("name_known"), False)
        self.assertNotIn(first["name"], raw)

    def test_a_code_tag_is_a_reference_not_the_name(self):
        """The page tags an unknown person by code (@B); that tells the player nothing (census_play)."""
        seated = _street_game()
        first = seated[0]
        with S._census_on():
            S._play(f"I nod to @{first['code']}.")
            view, raw = _page()
        self.assertIs(_people_by_code(view)[first["code"].upper()].get("name_known"), False)
        self.assertNotIn(first["name"], raw)


class Road(unittest.TestCase):
    def test_a_traveller_not_yet_named_is_a_woman_or_a_man_then_her_name_once_the_story_tells_it(self):
        R._road(True)
        with S._census_on():
            travel = R._encounter("traveler", 111774)
            row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
            view, raw = _page()
            shown = _people_by_code(view)[row["code"].upper()]
            she = str(row["pronouns"] or "").lower().startswith("she")
            self.assertEqual(shown["shown_as"], "a woman" if she else "a man")
            self.assertIs(shown["name_known"], False)
            self.assertNotIn(row["name"], raw)
            R._event(travel, R.T2_PROSE, npcs=[{"name": "Freydis Thorvaldsdottir", "role": "traveler",
                                                 "race": "human", "location": f"[[{S._here()['code']}]]",
                                                 "attitude": "neutral", "summary": ""}])
            view, raw = _page()
        shown = _people_by_code(view)[row["code"].upper()]
        self.assertEqual(shown["shown_as"], row["name"], "told by the story: the name, everywhere")
        self.assertIn(row["name"], raw)

    def test_bandits_in_the_open_fight_are_a_bandit_told_apart_by_code(self):
        R._road(True)
        with S._census_on():
            travel = R._encounter("bandit_ambush", 400952)
            R._event(travel, R.T6_PROSE)
            bandits = R._bandits()
            board = R._board()
            self.assertTrue(board.get("active"))
            view, raw = _page()
        self.assertGreaterEqual(len(bandits), 2)
        people = _people_by_code(view)
        labels = [people[b["code"].upper()]["shown_as"] for b in bandits]
        self.assertEqual(len(set(labels)), len(labels), labels)
        for b, label in zip(bandits, labels):
            self.assertEqual(label, f"a bandit ({b['code'].upper()})")
            self.assertNotIn(b["name"], raw)
        # The Combat tab reads the board: its foes carry the same label.
        foes = {f["code"].upper(): f for f in view["active_encounter"]["foes"]}
        for b, label in zip(bandits, labels):
            self.assertEqual(foes[b["code"].upper()]["shown_as"], label)
            self.assertEqual(foes[b["code"].upper()]["name"], label)


class Rule(unittest.TestCase):
    def _rows(self) -> int:
        from app.db import connect

        R._road(True)
        with connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            for i, (name, pron, kind, num, out) in enumerate((
                    ("Ingrid Alvasdottir", "she/her", "Traveler", 7, 1),
                    ("Sigrun Haldorsdottir", "she/her", "Traveler", 8, 1),
                    ("Ghoul 2", "it/its", "Ghoul", 2, 0))):
                conn.execute(
                    "INSERT INTO npcs (code, name, role, pronouns, location_id, kind, kind_number, outsider) "
                    "VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (f"Z{'XYW'[i]}", name, kind.lower(), pron, here, kind, num, out))
        return here

    def test_two_alike_at_one_place_are_told_apart_and_a_creature_keeps_its_kind_and_number(self):
        self._rows()
        from app import shown_as
        from app.db import connect

        with S._census_on(), connect().closing() as conn:
            folk = {p["code"]: p for p in shown_as.people(conn).values()}
        self.assertEqual(folk["ZX"]["shown_as"], "a woman (ZX)")
        self.assertEqual(folk["ZY"]["shown_as"], "a woman (ZY)")
        self.assertEqual(folk["ZW"]["shown_as"], "Ghoul 2")
        self.assertTrue(folk["ZW"]["known"])

    def test_text_holding_an_unknown_name_has_the_label_and_known_names_stay(self):
        self._rows()
        with S._census_on():
            view, raw = _page({"history": [{"content": "Ingrid Alvasdottir nods. You follow Ingrid Alvasdottir's cart."}],
                               "keep": "Ghoul 2 snarls."})
        self.assertEqual(view["history"][0]["content"], "A woman (ZX) nods. You follow a woman (ZX)'s cart.")
        self.assertEqual(view["keep"], "Ghoul 2 snarls.")
        self.assertNotIn("Ingrid", raw)


class CensusOff(unittest.TestCase):
    def test_census_off_the_page_is_sent_what_it_was(self):
        from app.world import get_state

        R._road(False)
        R._encounter("traveler", 111774)
        state = get_state()
        view, _raw = _page(state)
        self.assertEqual(view, json.loads(json.dumps(state, ensure_ascii=False)))
        names = [n["name"] for loc in view["locations"] for n in loc.get("npcs") or []]
        self.assertTrue(names)
        self.assertFalse([n for loc in view["locations"] for n in loc.get("npcs") or [] if "shown_as" in n])


class Routes(unittest.TestCase):
    def test_every_json_route_goes_through_the_page_view_and_the_save_tools_do_not(self):
        from fastapi.responses import JSONResponse

        from app import main

        self.assertIs(main.app.router.default_response_class.value
                      if hasattr(main.app.router.default_response_class, "value")
                      else main.app.router.default_response_class, main._ShownJSON)
        plain = {"/api/save-editor/{slot}", "/api/debug-trace"}
        for route in main.app.routes:
            if getattr(route, "path", "") in plain:
                self.assertIs(route.response_class, JSONResponse, route.path)
            elif getattr(route, "path", "") == "/api/state":
                rc = route.response_class
                self.assertIs(getattr(rc, "value", rc), main._ShownJSON)


class Page(unittest.TestCase):
    def test_the_page_reads_the_engines_label_everywhere_it_names_a_person(self):
        text = APP_JS.read_text(encoding="utf-8")
        self.assertRegex(text, r"function entityLabel\(entity\) \{\n  if \(!entity\) return \"Unknown\";\n"
                               r"  return entity\.shown_as \|\|")
        for needle in (
                'escapeHtml(shownName(person, "Unknown"))',   # the Combat tab
                "shownName(person, person.code)",              # the talk target
                "escapeHtml(shownName(person, code))",         # the talk target menu
                "shownName(npc, code || \"Someone\")",         # the cast cards
                "shownName(n, n.code)",                        # the people picker
                'shownName(npc, "Unknown")',                   # the focused person
                "shownName(n, key)",                           # the roster
                "shownName(keeper)",                           # behind the counter
                "if (nameUnknown(found?.entity)) continue;",   # "a woman" in prose links nobody
        ):
            self.assertIn(needle, text)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_entity_label_and_tags_in_node(self):
        text = APP_JS.read_text(encoding="utf-8")

        def lift(name: str) -> str:
            match = re.search(rf"^function {name}\(.*?^\}}\n", text, re.M | re.S)
            self.assertTrue(match, name)
            return match.group(0)

        script = "\n".join(lift(n) for n in ("entityLabel", "shownName", "nameUnknown", "mentionSlug", "mentionToken",
                                             "refToken")) + r"""
const PREFIX = { npc: "@" };
const MENTION_KIND = { npc: "C" };
const map = new Map([
  ["B", { type: "npc", entity: { code: "B", name: "a woman", shown_as: "a woman", name_known: false } }],
  ["C", { type: "npc", entity: { code: "C", name: "Mara Fenwick", shown_as: "Mara Fenwick" } }],
]);
function getEntityMap() { return map; }
process.stdout.write(JSON.stringify([
  entityLabel(map.get("B").entity), entityLabel(map.get("C").entity), entityLabel({ name: "x", shown_as: "a man" }),
  refToken("npc", "B"), refToken("npc", "C"),
]));
"""
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(json.loads(done.stdout), ["a woman", "Mara Fenwick", "a man", "@B", "@Cmara_fenwick"])


if __name__ == "__main__":
    unittest.main()
