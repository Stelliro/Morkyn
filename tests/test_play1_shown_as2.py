"""
Two follow-ups to the on-screen label of a person whose name is not known (Stell, 2026-12-15).

1. "A stranger's trade and summary still show in the panels (one real example: 'cutpurse's lookout'). Hide those
   until you meet them?" "yes, hide it." Every field of a person record that says who they are is blank in what
   the page is sent (app/shown_as.py HIDDEN_FIELDS, hide_unmet), for a resident, a road traveller and a foe of the
   open fight (which keeps its kind and fight facts). Once the name is known it all comes back.
2. "'the woman at the counter' followed by her label reads 'the woman at the counter a woman (B)'. Want the label
   dropped where the sentence already describes her?" "yes, drop the label." The engine sends
   ``the [[B|woman at the counter]]`` (link_descriptions) and the page links the description with no label.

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

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402
import test_play1_road as R  # noqa: E402
import test_play1_shown_as as A  # noqa: E402

APP_JS = ROOT / "static" / "app.js"


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _empty(value) -> bool:
    return value in (None, "", 0, [], {}) or value is False


class _Checks(unittest.TestCase):
    def assert_hidden(self, shown: dict, row: dict, raw: str, *, foe_word: str = ""):
        from app.shown_as import HIDDEN_FIELDS

        self.assertIs(shown.get("name_known"), False, shown)
        for key in HIDDEN_FIELDS:
            if key not in shown:
                continue
            if foe_word and key == "role":
                self.assertEqual(shown[key], foe_word)
            elif foe_word and key == "kind":
                continue
            elif key == "known_facts":
                self.assertFalse([f for f in shown[key] if not str(f).startswith("To the player:")], shown[key])
            else:
                self.assertTrue(_empty(shown[key]), f"{key} = {shown[key]!r}")
        for key in ("summary", "personality", "likes", "dislikes", "principles"):
            secret = str(row.get(key) or "")
            if len(secret) > 6:
                self.assertNotIn(secret, raw, key)
        role = str(row.get("role") or "")
        if role and role != foe_word:
            self.assertNotIn(f'"role":{json.dumps(role, ensure_ascii=False)}', raw.replace(": ", ":"))
            self.assertNotIn(f'"note":{json.dumps(role.title(), ensure_ascii=False)}', raw.replace(": ", ":"))


class HideUntilMet(_Checks):
    def test_a_resident_not_met_has_no_trade_summary_or_workplace_then_all_of_it_once_met(self):
        seated = A._street_game()
        first = seated[0]
        self.assertTrue(first["role"] and first["summary"])
        with S._census_on():
            view, raw = A._page()
        people = A._people_by_code(view)
        for row in seated:
            self.assert_hidden(people[row["code"].upper()], row, raw)
        # The unseated people's line names no trades either (the real case: "1 cutpurse's lookout").
        others = str((view.get("current_location") or {}).get("others_here") or "")
        self.assertNotIn(":", others)
        with S._census_on():
            S._learn(first["name"])  # a name the player writes is no longer learned by being written
            view, raw = A._page()
        shown = A._people_by_code(view)[first["code"].upper()]
        self.assertNotIn("name_known", shown)
        self.assertEqual(shown["role"], first["role"])
        self.assertEqual(shown["summary"], first["summary"])
        self.assertIn(first["summary"], raw)

    def test_the_marker_note_and_a_party_style_record_are_blank_for_someone_not_met(self):
        seated = A._street_game()
        first = seated[0]
        marker = {"npc_id": str(first["id"]), "name": first["name"], "marker_type": "vendor",
                  "note": str(first["role"]).title(), "coords": {"x": 1.0, "y": 2.0}}
        party = {"npc_id": first["id"], "npc_name": first["name"], "role": first["role"], "rank": "C", "morale": 50}
        with S._census_on():
            view, raw = A._page({"markers": [marker], "party": [party]})
        self.assertEqual(view["markers"][0]["note"], "")
        self.assertEqual(view["markers"][0]["marker_type"], "vendor")
        self.assertIs(view["markers"][0]["name_known"], False)
        self.assertEqual(view["party"][0]["role"], "")
        self.assertEqual(view["party"][0]["rank"], "")
        self.assertEqual(view["party"][0]["npc_name"], view["party"][0]["shown_as"])
        self.assertNotIn(first["name"], raw)

    def test_a_road_traveller_not_named_has_no_kind_or_trade_then_all_of_it_once_named(self):
        R._road(True)
        with S._census_on():
            travel = R._encounter("traveler", 111774)
            row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
            view, raw = A._page()
            shown = A._people_by_code(view)[row["code"].upper()]
            self.assert_hidden(shown, row, raw)
            self.assertEqual(shown.get("kind"), "")
            R._event(travel, R.T2_PROSE, npcs=[{"name": "Freydis Thorvaldsdottir", "role": "traveler",
                                                 "race": "human", "location": f"[[{S._here()['code']}]]",
                                                 "attitude": "neutral", "summary": ""}])
            view, raw = A._page()
        shown = A._people_by_code(view)[row["code"].upper()]
        self.assertNotIn("name_known", shown)
        fresh = S._rows("SELECT * FROM npcs WHERE id = ?", row["id"])[0]
        self.assertEqual(shown["kind"], fresh["kind"])
        self.assertEqual(shown["role"], fresh["role"])

    def test_a_foe_in_the_open_fight_keeps_its_kind_and_fight_facts_and_nothing_more(self):
        R._road(True)
        with S._census_on():
            travel = R._encounter("bandit_ambush", 400952)
            R._event(travel, R.T6_PROSE)
            bandits = R._bandits()
            view, raw = A._page()
        people = A._people_by_code(view)
        foes = {f["code"].upper(): f for f in view["active_encounter"]["foes"]}
        for b in bandits:
            shown = people[b["code"].upper()]
            self.assert_hidden(shown, b, raw, foe_word="bandit")
            self.assertEqual(shown["kind"], b["kind"])
            self.assertEqual(shown["health"], b["health"])
            foe = foes[b["code"].upper()]
            self.assertEqual(foe["role"], "bandit")
            self.assertEqual(foe["detail"], "")
            self.assertIn("health", foe)
        # Once the name is known (the story told it), everything is back.
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            state = census_play.load_state(conn)
            state[census_play.KNOWN_OUTSIDERS_KEY] = sorted({str(b["id"]) for b in bandits})
            census_play.save_state(conn, state)
            conn.commit()
        with S._census_on():
            view, raw = A._page()
        people = A._people_by_code(view)
        for b in bandits:
            shown = people[b["code"].upper()]
            self.assertNotIn("name_known", shown)
            self.assertEqual(shown["summary"], b["summary"])
            self.assertEqual(shown["name"], b["name"])

    def test_census_off_nothing_is_hidden_or_rewritten(self):
        from app.world import get_state

        R._road(False)
        R._encounter("traveler", 111774)
        state = get_state()
        state["story"] = "The woman at the counter [[B]] looks up."
        view, _raw = A._page(state)
        self.assertEqual(view, json.loads(json.dumps(state, ensure_ascii=False)))
        self.assertTrue([n for loc in view["locations"] for n in loc.get("npcs") or [] if n.get("role")])


class DropTheLabel(unittest.TestCase):
    def setUp(self):
        from app.shown_as import SIGHT_WORDS

        self.heads = set(SIGHT_WORDS) | {"baker", "lookout"}

    def test_the_rule(self):
        from app.shown_as import link_descriptions

        cases = {
            "The woman at the counter [[B]] looks up.": "The [[B|woman at the counter]] looks up.",
            "An old man [[B]] waves.": "An [[B|old man]] waves.",
            "The baker's wife [[B]] laughs.": "The [[B|baker's wife]] laughs.",
            "You nod to the lookout [[B]].": "You nod to the [[B|lookout]].",
            # The swapped-in label and a tail: the repeated "(B)" goes too.
            "A woman (B) at the counter [[B]] smiles.": "A [[B|woman at the counter]] smiles.",
            # Nothing describes the person: the code stays, the page shows the label.
            "[[B]] looks up from her dough.": "[[B]] looks up from her dough.",
            "The woman with [[B]] laughs.": "The woman with [[B]] laughs.",
            "The guard, [[B]], nods.": "The guard, [[B]], nods.",
            "The guard at the gate greets [[B]].": "The guard at the gate greets [[B]].",
            "Her eyes. [[B]] waits.": "Her eyes. [[B]] waits.",
        }
        for text, want in cases.items():
            self.assertEqual(link_descriptions(text, {"B"}, self.heads), want, text)
        # A known person's code is never touched.
        self.assertEqual(link_descriptions("The woman at the counter [[C]] looks up.", {"B"}, self.heads),
                         "The woman at the counter [[C]] looks up.")

    def test_through_the_page_view_unknown_rewritten_known_untouched(self):
        seated = A._street_game()
        first, second = seated[0], seated[1]
        text = (f"The woman at the counter [[{first['code']}]] looks up. "
                f"The man by the door [[{second['code']}]] coughs. [[{first['code']}]] smiles.")
        with S._census_on():
            view, _raw = A._page({"history": [{"content": text}]})
        got = view["history"][0]["content"]
        self.assertIn(f"The [[{first['code']}|woman at the counter]] looks up.", got)
        self.assertIn(f"The [[{second['code']}|man by the door]] coughs.", got)
        self.assertIn(f"[[{first['code']}]] smiles.", got)
        with S._census_on():
            S._learn(first["name"])  # a name the player writes is no longer learned by being written
            view, _raw = A._page({"history": [{"content": text}]})
        got = view["history"][0]["content"]
        self.assertIn(f"The woman at the counter [[{first['code']}]] looks up.", got)


class Page(unittest.TestCase):
    def test_the_meta_lines_drop_empty_parts(self):
        text = APP_JS.read_text(encoding="utf-8")
        for gone in ("${escapeHtml(npc.race || \"human\")} · ${escapeHtml(npc.role)} · rank",
                     "${escapeHtml(m.role)} · rank ${escapeHtml(m.rank)}",
                     "<strong>Role:</strong> ${escapeHtml(entity.role)} ·"):
            self.assertNotIn(gone, text)
        for kept in ('[npc.race || "human", npc.role, npc.rank ? `rank ${npc.rank}` : ""',
                     '<strong>Role:</strong> ${escapeHtml(entity.role || "Unknown")}',
                     "const meta = [person?.role, person?.attitude].filter(",      # the Combat tab
                     'escapeHtml([n.race, n.role].filter(Boolean).join(" · ") || "local")',  # the roster
                     "roleEl.textContent = [npc.race, npc.role, rank ? `Rank ${rank}` : \"\"]"):  # the focused person
            self.assertIn(kept, text)

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_rendering_in_node(self):
        text = APP_JS.read_text(encoding="utf-8")

        def lift(name: str) -> str:
            match = re.search(rf"^function {name}\(.*?^\}}\n", text, re.M | re.S)
            self.assertTrue(match, name)
            return match.group(0)

        names = ("escapeHtml", "escapeRegExp", "entityLabel", "shownName", "nameUnknown", "mentionSlug", "mentionToken",
                 "entityLinkHtml", "stripLeakedEntityHtml", "collapseNameCodePairs", "linkifyKnownEntityNames",
                 "linkifyText", "ttsClientClean", "encounterHealthText", "encounterAbilityHtml", "encounterPersonHtml")
        script = "\n".join(lift(n) for n in names) + r"""
const MENTION_KIND = { npc: "C" };
const map = new Map([
  ["B", { type: "npc", entity: { code: "B", name: "a woman", shown_as: "a woman", name_known: false } }],
  ["C", { type: "npc", entity: { code: "C", name: "Mara Fenwick", shown_as: "Mara Fenwick" } }],
]);
function getEntityMap() { return map; }
const unmet = { code: "B", name: "a woman", shown_as: "a woman", name_known: false, role: "", attitude: "", detail: "",
                health_known: true, health: 9, max_health: 12, notes: [], abilities: [] };
const foe = { ...unmet, role: "bandit", attitude: "hostile" };
process.stdout.write(JSON.stringify({
  described: linkifyText("The [[B|woman at the counter]] looks up."),
  plain: linkifyText("[[B]] looks up."),
  known: linkifyText("Mara Fenwick [[C]] nods."),
  tts: ttsClientClean("The [[B|woman at the counter]] looks up. [[B]] nods."),
  unmet: encounterPersonHtml(unmet),
  foe: encounterPersonHtml(foe),
}));
"""
        done = subprocess.run(["node", "-e", script], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        out = json.loads(done.stdout)
        self.assertRegex(out["described"], r'^The <span class="entityLink" role="link" tabindex="0" data-code="B"[^>]*>'
                                           r"woman at the counter</span> looks up\.$")
        self.assertNotIn("a woman", out["described"])
        self.assertRegex(out["plain"], r'data-code="B"[^>]*>a woman</span> looks up\.$')
        self.assertRegex(out["known"], r'^<span [^>]*data-code="C"[^>]*>Mara Fenwick</span> nods\.$')
        self.assertEqual(re.sub(r"\s+", " ", out["tts"]).strip(), "The woman at the counter looks up. nods.")
        for html in (out["unmet"], out["foe"]):
            self.assertNotIn("undefined", html)
            self.assertNotIn("null", html)
            self.assertNotRegex(html, r"·\s*·|\(\s*\)|<p class=\"encounter(Meta|Detail)\">\s*</p>")
        self.assertNotIn("encounterMeta", out["unmet"])
        self.assertIn('<p class="encounterMeta">bandit · hostile</p>', out["foe"])


if __name__ == "__main__":
    unittest.main()
