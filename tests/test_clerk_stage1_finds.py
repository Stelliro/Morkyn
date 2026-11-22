"""The Clerk live, stage 1 (docs/showcase/clerk-stage1-findings-2026-11-03.md): F-B and F-C, from the recorded
turns of ~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage1-2026-11-03/ (the line and the narration of T07 and T08
verbatim, read from the run dir when it is on this machine, else the same text inline).

F-B  the scene reader missed listed finds and filed junk: T07 `I search the stalls and the ground near the market
     entrance.`; the scene listed an old radio, rusted tools, frayed wire and a vial; the reader filed one holding,
     `items are` (from "The items are scattered about haphazardly"). Now a search turn gets one list ask over the
     narration (clerk_scene.list_ask_text), the engine keeps the answers that name a thing (list_finds) and files
     them `by "find_list"`; every find candidate passes the junk guard (clerk_scene.is_junk).
F-C  a take of a thing the previous scene showed was refused: T08 `I pick up the old radio from the blanket.` ->
     clerk_not_held and "There is no old radio here to take." inserted. Now a take of a thing on no record looks
     at the previous scene (world._clerk_reconcile_take: clerk_scene.shown_before, one yes/no); yes files the
     holding and the take goes through (clerk_take_reconciled); never shown, or no, and the refusal stands.

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage1_finds
"""
from __future__ import annotations

import json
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage1-finds-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage1-2026-11-03")

PURSE = 1200
KEEPER = [{"code": "A", "name": "Keeper 1", "id": 1}]
PLACE = {"id": 1, "code": "L1", "name": "Rustwater"}

T07_LINE = "I search the stalls and the ground near the market entrance."
T07_NARR = (
    "The morning air is thick with humidity and the smell of ripe fruit. You see a stall selling fresh vegetables, "
    "another peddling various meats, and yet others offering trinkets and salvage. Among these stalls, you catch sight "
    "of something else - bits of metal and wire sticking out from beneath a tattered blue blanket.\n\n"
    "As you approach, an old woman with weathered skin and hands calls out to you. \"Looking for something specific?\" "
    "she asks, her voice raspy but friendly.\n\n"
    "The items are scattered about haphazardly, as if they were gathered in a hurry. There's an old radio with a broken "
    "antenna, some rusted tools that look like they've seen better days, and several lengths of frayed electrical wire. "
    "As you sift through the pile, your hand grazes something sharp - it feels like the edge of a razor or perhaps a "
    "piece of broken glass.\n\n"
    "You pull out the object and realize it's a small vial filled with what appears to be clear liquid. It looks "
    "delicate and precious amidst all this junk. Curiosity piqued, you carefully pocket the vial before standing back "
    "up.\n\n"
    "The old woman watches you intently from beneath her worn hat. \"Find what you're looking for?\" she asks, a glint "
    "of mischief in her eye."
)
T07_RADIO_SENTENCE = ("There's an old radio with a broken antenna, some rusted tools that look like they've seen better "
                      "days, and several lengths of frayed electrical wire.")
T08_LINE = "I pick up the old radio from the blanket."
T08_DRAFT = (
    "You pick up the radio from under a tattered blanket, its metal casing scratched and dented. The buttons are "
    "faded but still readable. You stuff it into your pack.\n\n"
    "The keeper at the gate watches you curiously as he finishes lighting his pipe with one hand. \"Radio, eh? "
    "Haven't seen one of those in ages.\"\n\n\"Depends on if it works.\" He takes a drag and puffs out a cloud of "
    "smoke. \"There's not much call for tunes anymore, but some folks might trade for the parts.\"\n\n"
    "He motions with his head towards Rustwater [[L1]] proper. \"If you're looking to sell, there's always someone "
    "at the market who'll give you a price. If it's salvage you need, there's a few places in town that might have "
    "what you want.\""
)
NO_RADIO_LINE = "I look around the market."
NO_RADIO_NARR = ("The market is quiet this early. An old woman behind a stall of fruit nods at you and goes back to her "
                 "sorting. Nothing here catches your eye.")
LIST_REPLY = "old radio\nrusted tools\nelectrical wire\nvial\nitems are"
LIST_ASK_TAIL = "What things lie here that the player could pick up? One per line, short names. Write none if nothing."


def _turn_file(turn: int) -> dict:
    path = RUN / "turns" / f"{turn:03d}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def _t07_line() -> str:
    return str(_turn_file(7).get("player_line") or T07_LINE)


def _t07_narration() -> str:
    return str(_turn_file(7).get("narration") or T07_NARR)


def _t08_line() -> str:
    return str(_turn_file(8).get("player_line") or T08_LINE)


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Juno Vasquez", "player_public_name": "Juno", "start_location": "Rustwater",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _cset():
    from app import currency

    cset = currency.custom_set("bottle cap", "bottle caps", 25)
    cset.setdefault("generic_words", [])
    return cset


def _recorded(fn):
    """Run fn inside a turn ledger; (its result, the ledger's notes)."""
    from app import turn_ledger

    notes: list[dict] = []

    @turn_ledger.recorded("test")
    def go():
        out = fn()
        notes.extend(turn_ledger.current().notes)
        return out

    return go(), notes


def _notes(notes, decision):
    return [n for n in notes if n.get("decision") == decision]


class Answers:
    """The fake ask: the list ask gets ``listing``, a yes/no whose question holds one of ``rules``' keys gets that
    reply, any other yes/no gets ``default``."""

    def __init__(self, default: str = "yes", listing: str = "none", rules: dict[str, str] | None = None):
        self.default = default
        self.listing = listing
        self.rules = rules or {}
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        if prompt.endswith(LIST_ASK_TAIL):
            return self.listing
        for key, reply in self.rules.items():
            if key in prompt:
                return reply
        return self.default

    def list_prompts(self) -> list[str]:
        return [p for p in self.prompts if p.endswith(LIST_ASK_TAIL)]


def _read(narration, *, line, ask, people=KEEPER, inventory=None):
    from app import clerk_scene

    report: dict = {"asks": []}
    out = clerk_scene.proposals_from_scene(narration, player_name="Juno", inventory_rows=inventory or [], people_here=people,
                                           place=PLACE, cset=_cset(), ask=ask, report=report, player_line=line)
    return out, report


# ---------------------------------------------------------------------------
# F-B, pure: the junk guard and the list ask
# ---------------------------------------------------------------------------


class JunkGuard(unittest.TestCase):
    def test_t07_items_are_is_junk_and_never_a_thing(self):
        from app import clerk_scene

        self.assertTrue(clerk_scene.is_junk("items are"))
        self.assertFalse(clerk_scene._is_thing("items are", _cset(), KEEPER))
        for junk in ("tools scattered", "radio lying", "something else", "it", "them", "the", "thing is"):
            self.assertTrue(clerk_scene.is_junk(junk), junk)
        for thing in ("old radio", "rusted tools", "frayed electrical wire", "vial", "small vial"):
            self.assertFalse(clerk_scene.is_junk(thing), thing)
            self.assertTrue(clerk_scene._is_thing(thing, _cset(), KEEPER), thing)

    def test_t07_the_regex_path_alone_files_no_junk(self):
        """With the list ask answering none, the before-pattern's "items are" (the recorded fault) is no candidate."""
        ask = Answers(default="yes", listing="none")
        (out, report), notes = _recorded(lambda: _read(_t07_narration(), line=_t07_line(), ask=ask))
        self.assertEqual([p["item"] for p in out], [], out)
        self.assertNotIn("items are", [c.get("item") for c in report.get("candidates") or []])
        self.assertEqual(len(ask.list_prompts()), 1, "a search turn asks the list once")


class ListAsk(unittest.TestCase):
    def test_t07_the_list_ask_files_the_four_things_and_drops_the_junk(self):
        from app import clerk_scene

        ask = Answers(default="yes", listing=LIST_REPLY)
        (out, report), notes = _recorded(lambda: _read(_t07_narration(), line=_t07_line(), ask=ask))
        self.assertEqual([(p["kind"], p["by"], p["item"], p["qty"], p["owner"]["kind"]) for p in out],
                         [("holding", clerk_scene.FIND_LIST, "old radio", 1, "place"),
                          ("holding", clerk_scene.FIND_LIST, "rusted tools", 1, "place"),
                          ("holding", clerk_scene.FIND_LIST, "electrical wire", 1, "place"),
                          ("holding", clerk_scene.FIND_LIST, "vial", 1, "place")])
        self.assertEqual(report["list"]["kept"], ["old radio", "rusted tools", "electrical wire", "vial"])
        # "are" ends the noun since staged-full5 (clerk_read._STOP), so "items are" reads as the category "items".
        self.assertEqual([d["name"] for d in report["list"]["dropped"]], ["items are"])
        self.assertIn(report["list"]["dropped"][0]["why"], ("not a thing", "category"))
        listed = _notes(notes, "clerk_scene_list")
        self.assertEqual(len(listed), 1, notes)
        self.assertTrue(listed[0]["asked"])
        self.assertEqual(listed[0]["kept"], ["old radio", "rusted tools", "electrical wire", "vial"])
        self.assertEqual([d["name"] for d in listed[0]["dropped"]], ["items are"])
        self.assertEqual(len(ask.list_prompts()), 1)
        prompt = ask.list_prompts()[0]
        self.assertTrue(prompt.startswith("Read this.\n\n"))
        self.assertIn(T07_RADIO_SENTENCE, prompt)
        self.assertEqual(len(report["asks"]), 1, "the list is the one ask; no yes/no per listed thing")

    def test_no_list_ask_off_a_search_line(self):
        ask = Answers(default="yes", listing=LIST_REPLY)
        out, report = _read(_t07_narration(), line="I ask the old woman her name.", ask=ask)
        self.assertEqual(ask.list_prompts(), [])
        self.assertNotIn("list", report)
        self.assertEqual([p["item"] for p in out], [])

    def test_no_list_ask_without_a_model(self):
        out, report = _read(_t07_narration(), line=_t07_line(), ask=None)
        self.assertNotIn("list", report)
        self.assertEqual(out, [])

    def test_the_list_names_are_cleaned_capped_and_filtered(self):
        from app import clerk_scene

        reply = ("- An old radio\n2. several lengths of frayed electrical wire\n* the ground\n* Keeper 1\n* brass key\n"
                 "* a very long name of some thing indeed\n* nothing\n* two ration bars\n* crate\n* lamp\n* rope\n* hat\n* bell")
        listing: dict = {}
        kept = clerk_scene.list_finds(reply, cset=_cset(), people=KEEPER,
                                      inventory_rows=[{"code": "I1", "name": "brass key", "quantity": 1}], report=listing)
        self.assertEqual(kept, [("old radio", 1), ("frayed electrical wire", 1), ("ration bars", 2), ("crate", 1),
                               ("lamp", 1), ("rope", 1)])
        why = {d["name"]: d["why"] for d in listing["dropped"]}
        self.assertEqual(why.get("the ground"), "not a thing")
        self.assertEqual(why.get("keeper 1"), "not a thing")
        self.assertEqual(why.get("brass key"), "held")
        self.assertEqual(why.get("a very long name of some thing indeed"), "too long")
        self.assertEqual(why.get("hat"), "list cap")
        self.assertEqual(why.get("bell"), "list cap")
        self.assertEqual(clerk_scene.list_finds("none", cset=_cset(), people=KEEPER, inventory_rows=[]), [])
        self.assertEqual(clerk_scene.list_finds("None.", cset=_cset(), people=KEEPER, inventory_rows=[]), [])

    def test_a_thing_the_regex_path_found_is_not_filed_twice(self):
        from app import clerk_scene

        text = "You tug the valve free from the muck. There's a coil of rope by the wall too."
        ask = Answers(default="yes", listing="valve\nrope")
        out, report = _read(text, line="I take the valve and search the tunnel floor.", ask=ask)
        self.assertEqual([(p["item"], p["by"]) for p in out], [("valve", "find"), ("rope", clerk_scene.FIND_LIST)], out)
        self.assertEqual([(d["name"], d["why"]) for d in report["list"]["dropped"]], [("valve", "already found")])
        self.assertEqual(len(report["asks"]), 2, "the valve's yes/no first, then the one list ask")
        self.assertTrue(ask.prompts[-1].endswith(LIST_ASK_TAIL), "the cues are the first pass; the list comes after")

    def test_the_list_ask_counts_toward_the_cap(self):
        from app import clerk_scene

        text = " ".join(f"You find a {thing} in the rubble." for thing in
                        ("brass key", "tin cup", "copper wire", "glass lens", "steel bolt", "iron hook", "lead weight"))
        ask = Answers(default="yes", listing="bone needle")
        (out, report), notes = _recorded(lambda: _read(text, line="I search the rubble.", ask=ask))
        self.assertEqual(len(report["asks"]), clerk_scene.MAX_ASKS)
        self.assertEqual(ask.list_prompts(), [], "the cap was spent on the cues; no list ask")
        self.assertEqual(report["list"], {"asked": False, "why": "ask cap", "answers": [], "kept": [], "dropped": []})
        self.assertEqual(_notes(notes, "clerk_scene_list")[0]["why"], "ask cap")
        self.assertNotIn("bone needle", [p["item"] for p in out])


class FilingListFinds(unittest.TestCase):
    def test_find_list_proposals_become_the_places_holdings(self):
        from app import clerk, clerk_scene
        from app.db import connect

        ask = Answers(default="yes", listing=LIST_REPLY)
        out, _report = _read(_t07_narration(), line=_t07_line(), ask=ask)
        with connect().closing() as conn:
            clerk.ensure_schema(conn)
            conn.execute("DELETE FROM holdings")
            filed = clerk_scene.file_proposals(conn, out, turn=7, cset=_cset(), here_id=PLACE["id"])
            conn.commit()
            self.assertEqual([(f["what"], f["item"], f["by"]) for f in filed],
                             [("holding", "old radio", "find_list"), ("holding", "rusted tools", "find_list"),
                              ("holding", "electrical wire", "find_list"), ("holding", "vial", "find_list")])
            self.assertEqual(clerk.holding_row(conn, "place", PLACE["id"], "old radio")["qty"], 1)
            self.assertIsNone(clerk.holding_row(conn, "place", PLACE["id"], "items are"))
            conn.execute("DELETE FROM holdings")
            conn.commit()


# ---------------------------------------------------------------------------
# F-C, pure: the previous scene is looked at before a take is refused
# ---------------------------------------------------------------------------


class ShownBefore(unittest.TestCase):
    def test_t07_shows_the_old_radio(self):
        from app import clerk_scene

        shown = clerk_scene.shown_before(_t07_narration(), "old radio")
        self.assertIsNotNone(shown)
        self.assertEqual(shown["sentences"], [T07_RADIO_SENTENCE])
        self.assertEqual(shown["passage"], T07_RADIO_SENTENCE)
        self.assertEqual(clerk_scene.shown_ask_text("old radio", shown["passage"]),
                         f"Read this.\n\n{T07_RADIO_SENTENCE}\n\nIs there an old radio here the player could pick up? "
                         "Answer yes or no.")

    def test_a_bare_radio_matches_the_old_radio_and_an_article_is_stripped(self):
        from app import clerk_scene

        self.assertIsNotNone(clerk_scene.shown_before(_t07_narration(), "radio"))
        self.assertIsNotNone(clerk_scene.shown_before(_t07_narration(), "the radio"))
        self.assertEqual(clerk_scene.shown_ask_text("the vial", "x").split("\n\n")[-1],
                         "Is there a vial here the player could pick up? Answer yes or no.")

    def test_a_thing_the_scene_never_showed_is_none(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.shown_before(_t07_narration(), "crowbar"))
        self.assertIsNone(clerk_scene.shown_before(NO_RADIO_NARR, "old radio"))
        self.assertIsNone(clerk_scene.shown_before("", "old radio"))


# ---------------------------------------------------------------------------
# In the turn (on mode): T07 then T08 through play_turn
# ---------------------------------------------------------------------------


def _turn(narration: str, ops: list[dict]) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "inventory_changes": [dict(op) for op in ops],
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, currency, purse, trade
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('A', ?, 'Keeper 1', 'keeper')", (self.here,))
            self.keeper = int(cur.lastrowid)
            conn.commit()
        os.environ["AI_RPG_CLERK"] = "on"

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _inventory(self):
        with self.connect().closing() as conn:
            return {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _holdings_here(self):
        from app import clerk

        with self.connect().closing() as conn:
            return {h["item_name"]: int(h["qty"]) for h in clerk.holdings_of(conn, "place", self.here)}

    def _play(self, line: str, narration: str, ops: list[dict]) -> dict:
        from app import llm, world

        def gen(context, model_input):
            return _turn(narration, ops)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _last_narration() -> str:
        from app import world

        for row in world.get_state(include_hidden=True).get("history") or []:
            if isinstance(row, dict) and row.get("kind") == "narration":
                return str(row.get("content") or "")
        return ""

    @staticmethod
    def _trace_notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    @staticmethod
    def _clerk_granted(trace: dict, name: str) -> int:
        total = 0
        for n in _DbCase._trace_notes(trace, "clerk_applied"):
            for change in (n.get("applied") or {}).get("inventory") or []:
                if name in str(change.get("name") or "").lower():
                    total += int(change.get("quantity_delta") or 0)
        return total


class InTheTurn(_DbCase):
    def test_t07_the_search_files_the_four_finds_and_no_junk(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="yes", listing=LIST_REPLY)
        trace = self._play(_t07_line(), _t07_narration(), [])
        listed = self._trace_notes(trace, "clerk_scene_list")
        self.assertEqual(len(listed), 1, trace.get("engine"))
        self.assertEqual(listed[0]["kept"], ["old radio", "rusted tools", "electrical wire", "vial"])
        self.assertEqual([d["name"] for d in listed[0]["dropped"]], ["items are"])
        self.assertEqual(self._holdings_here(), {"old radio": 1, "rusted tools": 1, "electrical wire": 1, "vial": 1})
        self.assertEqual(self._inventory(), {}, "finds are the place's holdings, not grants")

    def test_t08_a_take_the_previous_scene_showed_is_filed_and_applied_not_refused(self):
        from app import clerk_read, clerk_scene

        # T07 as it was recorded: the finds were not filed (the list answers none, every find ask no).
        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(_t07_line(), _t07_narration(), [])
        self.assertEqual(self._holdings_here(), {})
        self.assertIn("old radio", self._last_narration())
        # T08: the line's take is confirmed, the previous scene's sentence answers yes.
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_t08_line(), T08_DRAFT, [{"name": "old radio", "quantity_delta": 1}])
        reconciled = self._trace_notes(trace, "clerk_take_reconciled")
        self.assertEqual(len(reconciled), 1, trace.get("engine"))
        self.assertEqual((reconciled[0]["item"], reconciled[0]["qty"], reconciled[0]["sentence"]), ("old radio", 1, T07_RADIO_SENTENCE))
        self.assertEqual(self._trace_notes(trace, "clerk_not_held"), [])
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual(len(on), 1, trace.get("engine"))
        self.assertEqual(on[0]["refused"], [])
        self.assertEqual([v["reason"] for v in on[0]["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._clerk_granted(trace, "radio"), 1)
        inv = self._inventory()
        self.assertEqual(sum(q for name, q in inv.items() if "radio" in name), 1, inv)
        self.assertEqual(self._holdings_here().get("old radio", 0), 0, "taken: the place's holding is spent")
        self.assertNotIn("no old radio here", self._last_narration().lower())
        self.assertEqual(self._trace_notes(trace, "clerk_line_contradicted"), [])
        asked = [p for p in clerk_read.ASK_OVERRIDE[0].prompts if "could pick up" in p]
        self.assertEqual(asked, [f"Read this.\n\n{T07_RADIO_SENTENCE}\n\nIs there an old radio here the player could pick up? "
                                 "Answer yes or no."])

    def test_t08_a_take_the_previous_scene_never_showed_is_refused_as_before(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(NO_RADIO_LINE, NO_RADIO_NARR, [])
        self.assertNotIn("radio", self._last_narration())
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_t08_line(), T08_DRAFT, [{"name": "old radio", "quantity_delta": 1}])
        self.assertEqual(self._trace_notes(trace, "clerk_take_reconciled"), [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_not_held")), 1, trace.get("engine"))
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual(on[0]["refused"], ["no old radio here to take"])
        self.assertEqual(self._clerk_granted(trace, "radio"), 0)
        self.assertFalse(any("radio" in name for name in self._inventory()), self._inventory())
        self.assertEqual([p for p in clerk_read.ASK_OVERRIDE[0].prompts if "could pick up" in p], [],
                         "never mentioned: no ask, the refusal stands")

    def test_t08_the_previous_scene_answers_no_and_the_refusal_stands(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(_t07_line(), _t07_narration(), [])
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes", rules={"could pick up": "no"})
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_t08_line(), T08_DRAFT, [{"name": "old radio", "quantity_delta": 1}])
        self.assertEqual(self._trace_notes(trace, "clerk_take_reconciled"), [])
        not_shown = self._trace_notes(trace, "clerk_take_not_shown")
        self.assertEqual(len(not_shown), 1, trace.get("engine"))
        self.assertEqual((not_shown[0]["item"], not_shown[0]["answer"]), ("old radio", False))
        self.assertEqual(self._trace_notes(trace, "clerk_on")[0]["refused"], ["no old radio here to take"])
        self.assertFalse(any("radio" in name for name in self._inventory()), self._inventory())

    def test_t08_after_t07_filed_the_radio_no_reconcile_is_needed(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="yes", listing=LIST_REPLY)
        self._play(_t07_line(), _t07_narration(), [])
        self.assertEqual(self._holdings_here().get("old radio"), 1)
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_t08_line(), T08_DRAFT, [{"name": "old radio", "quantity_delta": 1}])
        self.assertEqual(self._trace_notes(trace, "clerk_take_reconciled"), [])
        self.assertEqual(self._trace_notes(trace, "clerk_on")[0]["refused"], [])
        self.assertEqual(self._clerk_granted(trace, "radio"), 1)
        self.assertEqual(sum(q for name, q in self._inventory().items() if "radio" in name), 1)
        self.assertEqual(self._holdings_here().get("old radio", 0), 0)
        self.assertEqual([p for p in clerk_read.ASK_OVERRIDE[0].prompts if "could pick up" in p], [])

    def test_shadow_mode_files_the_holding_and_only_checks_the_take(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Answers(default="no")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        self._play(_t07_line(), _t07_narration(), [])
        os.environ["AI_RPG_CLERK"] = "shadow"
        clerk_read.ASK_OVERRIDE[0] = Answers(default="yes")
        clerk_scene.ASK_OVERRIDE[0] = Answers(default="no", listing="none")
        trace = self._play(_t08_line(), T08_DRAFT, [])
        self.assertEqual(len(self._trace_notes(trace, "clerk_take_reconciled")), 1, trace.get("engine"))
        shadow = self._trace_notes(trace, "clerk_shadow")
        self.assertEqual([v["reason"] for v in shadow[0]["verdicts"]], ["clerk_ok"])
        self.assertEqual(self._trace_notes(trace, "clerk_applied"), [])
        self.assertEqual(self._holdings_here().get("old radio"), 1, "the record is filed; shadow mode takes nothing")


if __name__ == "__main__":
    unittest.main()
