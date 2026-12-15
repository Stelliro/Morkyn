"""The Clerk, stage 2 (docs/Clerk.md): the pre-draft read of the player's line, shadow and on.

Cases from the recorded qwen30-waste100 run (2026-11-02), read from its inbox/ when the run dir is
on this machine, else the same lines verbatim:
  T40 "I take the circuit board, and ask the woman her name, and offer her five caps for the board."
      -> a take of the board and an offer-as-buy of the board at 5 caps (a one-unit set: 5).
  T24 "I count out thirty caps and hand them to Bisi, ..." -> pay 30 to Bisi.
  T42 "I tell Rosa five caps is fine and hand her the circuit board." -> sell at 5 to Rosa.
The engine builds every candidate from keywords and records; the model only confirms, one yes/no
per candidate; shadow mode writes nothing; on mode applies and tells the narrator (done / refused).

Run:  .venv/bin/python -m unittest tests.test_clerk_read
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-read-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/qwen30-waste100-2026-11-02")

LINES = {
    40: "I take the circuit board, and ask the woman her name, and offer her five caps for the board.",
    24: "I count out thirty caps and hand them to Bisi, and ask her to mark them against my debt.",
    42: "I tell Rosa five caps is fine and hand her the circuit board.",
}
PURSE = 610
BOARD_PRICE = 5


def _line(turn: int) -> str:
    path = RUN / "inbox" / f"{turn:03d}.txt"
    if path.exists():
        return path.read_text(encoding="utf-8").strip()
    return LINES[turn]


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


INV = [
    {"code": "I1", "name": "worn boots", "quantity": 1},
    {"code": "I2", "name": "circuit board", "quantity": 1},
    {"code": "I3", "name": "antique pistol", "quantity": 1},
    {"code": "I4", "name": "ration bar", "quantity": 2},
    {"code": "I5", "name": "knife", "quantity": 1},
    {"code": "I6", "name": "steel wire", "quantity": 1},
    {"code": "I7", "name": "father's pre-war multimeter", "quantity": 1},
]
PEOPLE = [{"code": "J", "name": "Rosa Jansen"}, {"code": "E", "name": "Bisi Fontaine"}, {"code": "H", "name": "Omar Laurent"}]


class Scripted:
    """A model that answers every ask the same way, and keeps the prompts."""

    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.reply


def _read(line: str, ask, inventory=INV, people=PEOPLE):
    from app import clerk_read

    report: dict = {"asks": []}
    out = clerk_read.requests_from_line(line, inventory_rows=inventory, people_here=people, purse_units=PURSE,
                                        cset=_cset(), ask=ask, report=report)
    return out, report


class CandidatesFromRecordedLines(unittest.TestCase):
    def test_t40_take_and_offer_as_buy(self):
        from app import clerk_read

        found = clerk_read.candidates(_line(40), inventory_rows=[], people_here=[], cset=_cset())
        self.assertEqual([(f["act"], f["item"]["name"], f["other"], f["amount"]) for f in found],
                         [("take", "circuit board", None, None), ("buy", "board", None, 5)])

    def test_t24_pay_thirty_to_bisi(self):
        from app import clerk_read

        found = clerk_read.candidates(_line(24), inventory_rows=INV, people_here=PEOPLE, cset=_cset())
        self.assertEqual([(f["act"], f["item"], f["other"], f["amount"]) for f in found], [("pay", None, "E", 30)])

    def test_t42_sale_at_the_lines_sum_to_the_one_named(self):
        from app import clerk_read

        found = clerk_read.candidates(_line(42), inventory_rows=INV, people_here=PEOPLE, cset=_cset())
        self.assertEqual([(f["act"], f["item"]["code"], f["other"], f["amount"]) for f in found], [("sell", "I2", "J", 5)])

    def test_codes_build_a_sell_marked_by_code(self):
        from app import clerk_read

        found = clerk_read.candidates("I sell !I2 to @J for $5.", inventory_rows=INV, people_here=PEOPLE, cset=_cset())
        self.assertEqual(len(found), 1, found)
        self.assertEqual((found[0]["act"], found[0]["item"]["code"], found[0]["other"], found[0]["amount"], found[0]["by"]),
                         ("sell", "I2", "J", 5, "code"))

    def test_no_verb_builds_nothing_and_asks_nothing(self):
        ask = Scripted("yes")
        out, report = _read("I look around the market and listen to the hawkers.", ask)
        self.assertEqual(out, [])
        self.assertEqual(ask.prompts, [])
        self.assertEqual(report["asks"], [])

    def test_a_question_and_a_denial_build_nothing(self):
        from app import clerk_read

        for line in ("I ask Rosa whether she would sell me the knife.", "I don't give her the circuit board.",
                     "I ask @J to hand me the pipe.", "I keep my hand on the steel wire."):
            self.assertEqual(clerk_read.candidates(line, inventory_rows=INV, people_here=PEOPLE, cset=_cset()), [], line)


class TheAsk(unittest.TestCase):
    def test_the_ask_is_the_plain_shape_and_yes_keeps(self):
        ask = Scripted("Yes")
        out, report = _read("I give Rosa the circuit board.", ask)
        self.assertEqual(len(ask.prompts), 1)
        self.assertEqual(ask.prompts[0], "Read this.\n\nI give Rosa the circuit board.\n\n"
                                         "Does the player hand the circuit board to Rosa Jansen in this line? Answer yes or no.")
        self.assertEqual([(r["act"], r["item"]["name"], r["other"], r["source"]) for r in out], [("give", "circuit board", "J", "line")])
        self.assertEqual(out[0]["evidence"], "I give Rosa the circuit board.")
        self.assertEqual(report["asks"][0]["phase"], "clerk_give")

    def test_the_ask_never_names_a_seller_the_line_does_not_name(self):
        """Census run 5, T5 (the bakery, talking to the baker Amabilia Draper): "I buy a bread roll for 2
        copper." was asked as "buy a bread roll from Amabilia Draper"; the 8B said no (the line names
        nobody), the buy was dropped and the purse never moved. The seller is the engine's pick (the one
        addressed); the ask is about the line's own act. A seller the line names is still asked about."""
        from app import clerk_read, currency

        cset = currency.CURRENCY_SETS["coin_medieval"]
        people = [{"code": "A", "name": "Amabilia Draper"}, {"code": "D", "name": "Austin Truelove"}]
        ask = Scripted("Yes")
        report: dict = {"asks": []}
        out = clerk_read.requests_from_line("I buy a bread roll for 2 copper.", inventory_rows=[], people_here=people,
                                            purse_units=120000, cset=cset, ask=ask, report=report, addressed="A")
        self.assertEqual(ask.prompts, ["Read this.\n\nI buy a bread roll for 2 copper.\n\n"
                                       "Does the player buy a bread roll in this line? Answer yes or no."])
        self.assertEqual([(r["act"], r["item"]["name"], r["other"], r["amount"]) for r in out],
                         [("buy", "bread roll", "A", 2)])
        ask = Scripted("Yes")
        clerk_read.requests_from_line("I buy a bread roll from Amabilia for 2 copper.", inventory_rows=[],
                                      people_here=people, purse_units=120000, cset=cset, ask=ask,
                                      report={"asks": []}, addressed="A")
        self.assertIn("from Amabilia Draper", ask.prompts[0])

    def test_no_drops_the_candidate(self):
        out, report = _read("I give Rosa the circuit board.", Scripted("No."))
        self.assertEqual(out, [])
        self.assertEqual(report["dropped"][0]["why"], "the model says no")

    def test_none_keeps_only_what_a_code_built(self):
        out, report = _read("I give @J the circuit board and hand Bisi the knife.", None)
        self.assertEqual([(r["act"], r["item"]["name"], r["other"]) for r in out], [("give", "circuit board", "J")])
        self.assertEqual(len(report["dropped"]), 1)
        self.assertIn("built from a name", report["dropped"][0]["why"])
        self.assertEqual(report["asks"], [])

    def test_the_ask_cap(self):
        from app import clerk_read

        line = ("I give Rosa the boots, give Rosa the circuit board, give Rosa the pistol, give Rosa the ration bar, "
                "give Rosa the knife, give Rosa the wire, give Rosa the multimeter.")
        ask = Scripted("yes")
        out, report = _read(line, ask)
        self.assertEqual(len(report["candidates"]), 7)
        self.assertEqual(len(ask.prompts), clerk_read.MAX_ASKS)
        self.assertEqual(len(out), clerk_read.MAX_ASKS)
        self.assertEqual(report["capped"], 1)
        self.assertIn("ask cap", report["dropped"][0]["why"])


# ---------------------------------------------------------------------------
# In the turn: shadow writes nothing; on applies and tells the narrator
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
        from app import currency, purse, trade
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            from app import clerk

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
            conn.commit()

    def tearDown(self):
        from app import clerk_read

        clerk_read.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _state(self):
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn), {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory")}

    def _play(self, line: str, narration: str = "Rosa nods and takes it.") -> tuple[dict, dict]:
        """play_turn with a stub narrator; returns (trace, the context the narrator was handed)."""
        from app import llm, world

        seen: dict = {}

        def gen(context, model_input):
            seen["context"] = context
            seen["model_input"] = model_input
            return _turn(narration)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8")), seen

    def _ledger(self, trace: dict) -> dict:
        return ((trace.get("engine") or {}).get("ledger") or {})

    def _notes(self, trace: dict, decision: str) -> list[dict]:
        return [n for n in self._ledger(trace).get("notes") or [] if n.get("decision") == decision]

    def _clerk_writes(self, trace: dict) -> list[dict]:
        return [w for w in self._ledger(trace).get("writes") or [] if any("clerk.py" in str(f) for f in w.get("at") or [])]


class ClerkOff(_TurnCase):
    def test_off_builds_nothing(self):
        from app import world

        os.environ["AI_RPG_CLERK"] = "off"
        self.assertIsNone(world._clerk_requests_for_line("I give Rosa the circuit board.", {"player": {}}, [], []))


class ShadowMode(_TurnCase):
    def test_shadow_checks_notes_and_writes_nothing(self):
        from app import clerk_read

        # Shadow is no longer the default (on since 2026-12-15): this test names it.
        os.environ["AI_RPG_CLERK"] = "shadow"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        purse_before, _ = self._state()
        trace, seen = self._play("I give Rosa the circuit board.")
        # The clerk wrote nothing (today's readers still act on the line: give_taken_from_line takes
        # the board, as before; that path retires in stage 5). The purse is untouched.
        self.assertEqual(self._clerk_writes(trace), [], "shadow mode must write nothing through the clerk")
        self.assertEqual(self._notes(trace, "clerk_applied"), [])
        self.assertEqual(self._state()[0], purse_before)
        notes = self._notes(trace, "clerk_shadow")
        self.assertEqual(len(notes), 1, trace.get("engine"))
        self.assertEqual(notes[0]["verdicts"], [{"ok": True, "reason": "clerk_ok"}])
        clerk = (seen["context"].get("mechanics_context") or {}).get("clerk") or {}
        self.assertEqual(clerk.get("mode"), "shadow")
        self.assertEqual([r["act"] for r in clerk["requests"]], ["give"])
        self.assertNotIn("done", clerk)
        from app.turn_dsl import CLERK_RULE, build_dsl_user_prompt

        prompt = build_dsl_user_prompt(seen["context"], seen["model_input"])
        packet = json.loads(prompt)
        self.assertNotIn("done", packet)
        self.assertNotIn("refused", packet)
        self.assertNotIn(CLERK_RULE, prompt)


class OnMode(_TurnCase):
    def test_on_applies_a_sale_with_an_offer_on_record_and_the_packet_carries_done(self):
        from app import clerk_read, currency, trade

        os.environ["AI_RPG_CLERK"] = "on"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(
                kind="sell", item_name="circuit board", quantity=1, unit_price=BOARD_PRICE, cset=currency.active_set(conn),
                seller_npc_id=self.rosa, location_id=self.here, turn=41,
            ))
            conn.commit()
        trace, seen = self._play(_line(42), "Rosa takes the board and counts five caps into your palm.")
        purse, inventory = self._state()
        self.assertEqual(purse, PURSE + BOARD_PRICE)
        self.assertEqual(inventory.get("circuit board", 0), 0)
        self.assertTrue(self._notes(trace, "clerk_applied"), trace.get("engine"))
        clerk = (seen["context"].get("mechanics_context") or {}).get("clerk") or {}
        self.assertEqual(clerk.get("mode"), "on")
        self.assertEqual(clerk.get("done"), ["the circuit board to Rosa Jansen [[J]], for 5 bottle caps"])
        from app.turn_dsl import CLERK_RULE, build_dsl_user_prompt

        prompt = build_dsl_user_prompt(seen["context"], seen["model_input"])
        packet = json.loads(prompt)
        self.assertEqual(packet["done"], clerk["done"])
        self.assertNotIn("trade_offer", packet)
        self.assertIn(CLERK_RULE, prompt)
        # The post-draft readers left the sale alone (the purse moved once).
        self.assertTrue(self._notes(trace, "clerk_already_applied"), trace.get("engine"))

    def test_a_refused_give_carries_refused_by_the_players_public_name(self):
        from app import clerk_read

        os.environ["AI_RPG_CLERK"] = "on"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        before = self._state()
        trace, seen = self._play("I give Rosa the rope.", "Rosa looks at your empty hands.")
        self.assertEqual(self._state(), before)
        clerk = (seen["context"].get("mechanics_context") or {}).get("clerk") or {}
        self.assertEqual(clerk.get("refused"), ["Juno has no rope"])
        self.assertEqual(clerk.get("done"), [])
        self.assertTrue(self._notes(trace, "clerk_not_held"), trace.get("engine"))
        from app.turn_dsl import CLERK_RULE, build_dsl_user_prompt

        prompt = build_dsl_user_prompt(seen["context"], seen["model_input"])
        packet = json.loads(prompt)
        self.assertEqual(packet["refused"], ["Juno has no rope"])
        self.assertNotIn("done", packet)
        self.assertIn(CLERK_RULE, prompt)


if __name__ == "__main__":
    unittest.main()
