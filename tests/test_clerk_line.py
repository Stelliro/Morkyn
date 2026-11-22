"""The Clerk, stage 3a (docs/Clerk.md "After the draft"): the must-show line (app/clerk_line.py).

The attack line's pattern for what the clerk settled before the draft: a draft that omits a done sale gets
the engine's line after the matching sentence; one that shows it is left alone; one that contradicts the sum
is marked contradicted and gets the line; a refused give shown as handed over gets the refusal line; shadow
mode inserts nothing and notes ``clerk_line_shadow``. The sale is qwen30-waste100 T42's (the board to Rosa at
five caps), with drafts written for each case.

Run:  .venv/bin/python -m unittest tests.test_clerk_line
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-line-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

PURSE = 610
BOARD_PRICE = 5
T42_LINE = "I tell Rosa five caps is fine and hand her the circuit board."
PEOPLE = [{"code": "J", "name": "Rosa Jansen"}, {"code": "E", "name": "Bisi Fontaine"}]

OMITS = ("Rosa Jansen [[J]] looks you over, then past you at the door. The snow keeps falling on the counter. "
         "\"Cold day,\" she says. What do you do?")
SHOWS = "Rosa takes the circuit board and counts five bottle caps into your palm. The snow keeps falling."
WRONG_SUM = "Rosa takes the circuit board and counts ten bottle caps into your palm. The snow keeps falling."
REFUSES = "You hold out the circuit board to Rosa. She shakes her head and pushes it back. The snow keeps falling."
HANDED_ROPE = "You hand Rosa the rope and she coils it over her arm. The snow keeps falling."
EMPTY_HANDS = "Rosa looks at your empty hands and waits. The snow keeps falling."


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


def _sale_form():
    from app import clerk

    return clerk.make_request(act="sell", item={"name": "circuit board", "code": "I2", "qty": 1}, other="J", amount=BOARD_PRICE,
                              source="line", evidence=T42_LINE)


SALE_OK = {"ok": True, "reason": "clerk_ok",
           "facts": {"other": {"kind": "npc", "code": "J", "name": "Rosa Jansen", "present": True}, "item": {"name": "circuit board"}, "price": BOARD_PRICE}}
ROPE_REFUSED = {"ok": False, "reason": "clerk_not_held",
                "facts": {"other": {"kind": "npc", "code": "J", "name": "Rosa Jansen", "present": True}, "item": {"name": "rope", "held": 0}}}


def _rope_form():
    from app import clerk

    return clerk.make_request(act="give", item={"name": "rope", "qty": 1}, other="J", source="line", evidence="I give Rosa the rope.")


class Scripted:
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.reply


class TheLine(unittest.TestCase):
    def test_a_sale_line_names_the_other_the_item_and_the_coins_in_the_worlds_words(self):
        from app import clerk_line

        line = clerk_line.line_for(_sale_form(), SALE_OK, cset=_cset())
        self.assertIn("circuit board", line)
        self.assertIn("Rosa Jansen [[J]]", line)
        self.assertIn("5 bottle caps", line)
        self.assertEqual(line, clerk_line.line_for(_sale_form(), SALE_OK, cset=_cset()), "seeded: the same form reads the same")

    def test_a_refusal_line_says_what_is_lacking(self):
        from app import clerk, clerk_line

        self.assertIn("rope", clerk_line.line_for(_rope_form(), ROPE_REFUSED, cset=_cset()))
        pay = clerk.make_request(act="pay", other="J", amount=900, evidence="I pay Rosa 900 caps.")
        cannot = {"ok": False, "reason": clerk.CANNOT_PAY, "facts": {"other": {"kind": "npc", "code": "J", "name": "Rosa Jansen"}, "price": 900, "purse": PURSE}}
        self.assertIn("900 bottle caps", clerk_line.line_for(pay, cannot, cset=_cset()))
        take = clerk.make_request(act="take", item={"name": "valve"}, evidence="I take the valve.")
        self.assertIn("valve", clerk_line.line_for(take, {"ok": False, "reason": clerk.NOT_HELD, "facts": {}}, cset=_cset()))

    def test_the_names_map_fills_a_code_the_facts_lack(self):
        from app import clerk, clerk_line

        form = clerk.make_request(act="give", item={"name": "circuit board"}, other="J", evidence="")
        line = clerk_line.line_for(form, {"ok": True, "reason": "clerk_ok", "facts": {}}, cset=_cset(), names={"J": "Rosa Jansen"})
        self.assertIn("Rosa Jansen [[J]]", line)


class WhatTheDraftShows(unittest.TestCase):
    def _read(self, draft, form=None, verdict=None, refused=False):
        from app import clerk_line

        form = form or _sale_form()
        verdict = verdict or SALE_OK
        line = clerk_line.line_for(form, verdict, cset=_cset())
        return clerk_line.read(draft, form, line, records={"people": PEOPLE}, verdict=verdict, cset=_cset(), refused=refused)

    def test_a_draft_that_omits_the_sale_is_unshown_after_the_sentence_naming_rosa(self):
        seen = self._read(OMITS)
        self.assertEqual(seen["state"], "unshown")
        self.assertEqual(seen["action"], "inserted")
        self.assertEqual(seen["where"], "target")
        self.assertEqual(OMITS[:seen["after"]], "Rosa Jansen [[J]] looks you over, then past you at the door.")

    def test_a_draft_that_shows_the_sale_is_shown(self):
        seen = self._read(SHOWS)
        self.assertEqual(seen["state"], "shown")
        self.assertIsNone(seen["action"])

    def test_a_different_sum_is_contradicted_after_that_sentence(self):
        seen = self._read(WRONG_SUM)
        self.assertEqual((seen["state"], seen["why"]), ("contradicted", "sum"))
        self.assertEqual(WRONG_SUM[:seen["after"]], "Rosa takes the circuit board and counts ten bottle caps into your palm.")

    def test_the_other_refusing_is_contradicted(self):
        seen = self._read(REFUSES)
        self.assertEqual((seen["state"], seen["why"]), ("contradicted", "refusal"))

    def test_a_refused_give_shown_as_handed_over_is_contradicted(self):
        seen = self._read(HANDED_ROPE, _rope_form(), ROPE_REFUSED, refused=True)
        self.assertEqual(seen["state"], "contradicted")
        self.assertEqual(HANDED_ROPE[:seen["after"]], "You hand Rosa the rope and she coils it over her arm.")

    def test_a_refused_give_with_the_lack_shown_is_shown(self):
        seen = self._read(EMPTY_HANDS, _rope_form(), ROPE_REFUSED, refused=True)
        self.assertEqual(seen["state"], "shown")

    def test_an_empty_draft_goes_at_the_end(self):
        seen = self._read("")
        self.assertEqual((seen["state"], seen["action"]), ("unshown", "end"))


class ShowInsertsOnlyInOnMode(unittest.TestCase):
    def _pack(self, mode, form, verdict):
        return {"mode": mode, "requests": [form], "verdicts": [verdict], "cset": _cset()}

    def test_on_mode_inserts_the_line_after_the_matching_sentence(self):
        from app import clerk_line

        report: dict = {}
        out = clerk_line.show(OMITS, self._pack("on", _sale_form(), SALE_OK), report, records={"people": PEOPLE})
        beat = report["clerk_beats"][0]
        self.assertEqual((beat["state"], beat["action"], beat["where"]), ("unshown", "inserted", "target"))
        self.assertTrue(out.startswith("Rosa Jansen [[J]] looks you over, then past you at the door. " + beat["beat"]), out)
        self.assertTrue(out.endswith("What do you do?"), "nothing dropped")

    def test_a_shown_sale_is_left_alone(self):
        from app import clerk_line

        report: dict = {}
        out = clerk_line.show(SHOWS, self._pack("on", _sale_form(), SALE_OK), report, records={"people": PEOPLE})
        self.assertEqual(out, SHOWS)
        self.assertEqual(report["clerk_beats"][0]["state"], "shown")

    def test_a_contradicted_sum_keeps_the_prose_and_adds_the_line(self):
        from app import clerk_line

        report: dict = {}
        out = clerk_line.show(WRONG_SUM, self._pack("on", _sale_form(), SALE_OK), report, records={"people": PEOPLE})
        beat = report["clerk_beats"][0]
        self.assertEqual(beat["state"], "contradicted")
        # Since staged-full5 (magic T8) the draft's wrong sum is rewritten as the settled one; the rest is kept.
        self.assertIn("Rosa takes the circuit board and counts 5 bottle caps into your palm. " + beat["beat"], out)
        self.assertNotIn("ten bottle caps", out)
        self.assertEqual(beat["kept"], [])

    def test_a_refused_give_shown_as_handed_gets_the_refusal_line(self):
        from app import clerk_line

        report: dict = {}
        out = clerk_line.show(HANDED_ROPE, self._pack("on", _rope_form(), ROPE_REFUSED), report, records={"people": PEOPLE})
        beat = report["clerk_beats"][0]
        self.assertEqual((beat["ok"], beat["state"]), (False, "contradicted"))
        self.assertIn("rope", beat["beat"])
        # The sentence showing the refused hand-over goes; the refusal takes its place (staged-full3 2026-11-22,
        # persist T4 kept "You pick up ... and keep it" beside the refusal).
        self.assertEqual(out, beat["beat"] + " The snow keeps falling.")
        self.assertEqual(beat["kept"], [])

    def test_shadow_mode_inserts_nothing(self):
        from app import clerk_line

        report: dict = {}
        out = clerk_line.show(WRONG_SUM, self._pack("shadow", _sale_form(), SALE_OK), report, records={"people": PEOPLE})
        self.assertEqual(out, WRONG_SUM)
        self.assertEqual(report["clerk_beats"][0]["action"], "none")

    def test_the_line_goes_before_a_closing_question(self):
        from app import clerk_line

        draft = "The snow keeps falling. What do you do?"
        report: dict = {}
        out = clerk_line.show(draft, self._pack("on", _sale_form(), SALE_OK), report, records={"people": PEOPLE})
        self.assertTrue(out.endswith("What do you do?"), out)
        self.assertIn(report["clerk_beats"][0]["beat"], out)


# ---------------------------------------------------------------------------
# In the turn
# ---------------------------------------------------------------------------


def _turn(narration: str) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


class _TurnCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, currency, purse, trade
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('J', ?, 'Rosa Jansen', 'scrap trader')",
                               (self.here,))
            self.rosa = int(cur.lastrowid)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I1', 'worn boots', 1), ('I2', 'circuit board', 1)")
            trade.open_offer(conn, trade.make_offer(
                kind="sell", item_name="circuit board", quantity=1, unit_price=BOARD_PRICE, cset=currency.active_set(conn),
                seller_npc_id=self.rosa, location_id=self.here, turn=41,
            ))
            conn.commit()

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _play(self, line: str, narration: str) -> tuple[dict, dict]:
        from app import llm, world

        seen: dict = {}

        def gen(context, model_input):
            seen["context"] = context
            seen["model_input"] = model_input
            return _turn(narration)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            state = world.play_turn(line)
        seen["state"] = state
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8")), seen

    def _notes(self, trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _last_narration(self) -> str:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1").fetchone()
        return str(row[0] if row else "")


class OnModeInTheTurn(_TurnCase):
    def test_a_draft_that_omits_the_settled_sale_gets_the_engines_line(self):
        from app import clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "on"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace, seen = self._play(T42_LINE, OMITS)
        inserted = self._notes(trace, "clerk_line_inserted")
        self.assertEqual(len(inserted), 1, trace.get("engine"))
        self.assertEqual(inserted[0]["act"], "sell")
        beat = inserted[0]["beat"]
        self.assertIn("circuit board", beat)
        self.assertIn("5 bottle caps", beat)
        shipped = self._last_narration()
        self.assertIn(beat, shipped)
        self.assertIn("Cold day", shipped, "nothing dropped")
        self.assertEqual(self._notes(trace, "clerk_line_shadow"), [])

    def test_a_draft_that_shows_the_sale_is_left_alone(self):
        from app import clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "on"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace, _seen = self._play(T42_LINE, SHOWS)
        self.assertEqual(len(self._notes(trace, "clerk_line_shown")), 1, trace.get("engine"))
        self.assertEqual(self._notes(trace, "clerk_line_inserted"), [])
        shipped = self._last_narration()
        self.assertIn("counts five bottle caps into your palm", shipped)
        self.assertNotIn("[[J]]", shipped, "no engine line was put in")


class ShadowModeInTheTurn(_TurnCase):
    def test_shadow_inserts_nothing_and_notes_what_it_would_do(self):
        from app import clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "shadow"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace, _seen = self._play(T42_LINE, OMITS)
        shadow = self._notes(trace, "clerk_line_shadow")
        self.assertEqual(len(shadow), 1, trace.get("engine"))
        self.assertEqual((shadow[0]["state"], shadow[0]["would"]), ("unshown", "inserted"))
        self.assertEqual(self._notes(trace, "clerk_line_inserted"), [])
        self.assertNotIn(shadow[0]["beat"], self._last_narration())


if __name__ == "__main__":
    unittest.main()
