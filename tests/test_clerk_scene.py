"""The Clerk, stage 3b (docs/Clerk.md "After the draft"): the scene reader, proposals only (app/clerk_scene.py).

From the recorded qwen30-waste100 run (2026-11-02), narration read from its turns/ when the run dir is on
this machine, else the same prose verbatim:
  T40 the player offers five caps for the board, Rosa answers "half what it's worth" (no sum): the player's
      offer is filed, left offered; a sum in the answer would be a counter.
  T45 the six caps on the tile: a place holding of bottle caps x6.
  T10 the valve tugged free in the tunnel: a place holding; a take then passes clerk.check, and a T11-style
      "I hand the valve to Chiara" passes after it.
Nothing here moves purse or inventory. The ask cap holds; a None ask files nothing from the scene.

Run:  .venv/bin/python -m unittest tests.test_clerk_scene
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-scene-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/qwen30-waste100-2026-11-02")

LINES = {
    10: "I take the valve, put it in my pack, and climb back up to Chiara.",
    40: "I take the circuit board, and ask the woman her name, and offer her five caps for the board.",
    45: "I pick up the six caps from the tile and put them in my pocket, then thank Rosa.",
}
NARRATION = {
    10: ("The rusty metal of the water control lever bites into your grip as you tug it free from the collapsed "
         "tunnel’s muck. You scrape off a layer of grime with your sleeve, then shove the piece into your pack—no "
         "time for polish. The valves are never supposed to be wet or dirty; Chiara said that much before you went down. "
         "You climb back up through the narrow shaft, boots slipping on the mossy stone.\n\nAt the top, Chiara waits."),
    40: ("The circuit board lies on the scarred wooden counter, its copper traces etched with the ghost of pre-war tech. "
         "You snatch it up—cold, slightly pitted—and turn to the woman behind the deli counter. “What’s your "
         "name?” you ask, voice low but firm.\n\n“Rosa,” she says, finally. Not loud. She shifts slightly, and your "
         "eye catches the name tag: Rosa Jansen. “You want five? That’s… half what it’s worth.” Her voice is "
         "dry but not unkind."),
    45: ("Snow falls steadily over Rustwater [[L1]], a fine white mist that clings to the edges of rooftops. You reach "
         "down, pluck the single tile from the ground—its surface worn smooth by years of foot traffic—and slide the "
         "stack of bottle-cap coinage into your pocket. They press warm through your breeches.\n\nRosa Jansen [[J]] "
         "watches, her hands tucked into the sleeves of her thick wool coat."),
}
PURSE = 610


def _turn_file(turn: int) -> dict:
    path = RUN / "turns" / f"{turn:03d}.json"
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
    return {}


def _line(turn: int) -> str:
    return str(_turn_file(turn).get("player_line") or LINES[turn])


def _narration(turn: int) -> str:
    return str(_turn_file(turn).get("narration") or NARRATION[turn])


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


class Scripted:
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.reply


PEOPLE = [{"code": "J", "name": "Rosa Jansen", "id": 11}, {"code": "B", "name": "Chris Watanabe", "id": 12}]
CHIARA = [{"code": "C", "name": "Chiara Novak", "id": 3}]
PLACE = {"id": 7, "code": "L1", "name": "Rustwater"}
INV = [{"code": "I1", "name": "worn boots", "quantity": 1}, {"code": "I4", "name": "ration bar", "quantity": 2}]


def _read(narration, *, line="", people=PEOPLE, inventory=INV, ask=None, offers=None):
    from app import clerk_scene

    report: dict = {"asks": []}
    out = clerk_scene.proposals_from_scene(narration, player_name="Juno", inventory_rows=inventory, people_here=people,
                                           place=PLACE, cset=_cset(), ask=ask, report=report, player_line=line,
                                           player_offers=offers)
    return out, report


class ProposalsFromRecordedTurns(unittest.TestCase):
    def test_t40_the_players_offer_is_filed_and_rosas_answer_names_no_sum(self):
        ask = Scripted("yes")
        out, report = _read(_narration(40), line=_line(40), ask=ask,
                            offers=[{"act": "buy", "item": "board", "other": "J", "amount": 5}])
        offers = [p for p in out if p["kind"] == "offer"]
        self.assertEqual([(p["by"], p["offer_kind"], p["item"], p["unit_price"], p["counter"], p["owner"]["code"]) for p in offers],
                         [("player_offer", "buy", "board", 5, None, "J")])
        # The board lying on the counter is the place's to take (proposal only).
        finds = [p for p in out if p["kind"] == "holding"]
        self.assertEqual([(p["by"], p["item"], p["owner"]["kind"]) for p in finds], [("find", "circuit board", "place")])
        # Every yes/no is in the plain shape; the search turn's one list ask (stage1 F-B) comes after them.
        yes_no_prompts = [p for p in ask.prompts if "One per line" not in p]
        self.assertTrue(yes_no_prompts and all(p.endswith("in this text? Answer yes or no.") for p in yes_no_prompts), ask.prompts)

    def test_a_sum_in_the_answer_counters_the_players_offer(self):
        ask = Scripted("yes")
        text = _narration(40) + "\n\n“Ten caps,” Rosa says, “and not a cap less.”"
        out, report = _read(text, line=_line(40), ask=ask, offers=[{"act": "buy", "item": "board", "other": "J", "amount": 5}])
        offer = next(p for p in out if p["kind"] == "offer")
        self.assertEqual((offer["unit_price"], offer["counter"]), (5, 10))
        self.assertTrue(any("Does Rosa Jansen ask 10 bottle caps for the board" in p for p in ask.prompts), ask.prompts)

    def test_t45_the_caps_on_the_tile_are_the_places_holding(self):
        ask = Scripted("yes")
        out, report = _read(_narration(45), line=_line(45), ask=ask)
        self.assertEqual([(p["kind"], p["by"], p["item"], p["qty"], p["owner"]["kind"]) for p in out],
                         [("holding", "find", "bottle caps", 6, "place")])
        self.assertIn("Are there 6 bottle caps here to take", ask.prompts[0])

    def test_t10_the_valve_in_the_tunnel_is_the_places_holding(self):
        ask = Scripted("yes")
        out, report = _read(_narration(10), line=_line(10), people=CHIARA, ask=ask)
        self.assertEqual([(p["kind"], p["by"], p["item"], p["owner"]["kind"]) for p in out], [("holding", "find", "valve", "place")])
        self.assertEqual(ask.prompts[0].split("\n\n")[-1], "Is there a valve here to take in this text? Answer yes or no.")

    def test_a_thing_held_out_is_the_persons_holding(self):
        ask = Scripted("yes")
        text = "Rosa Jansen [[J]] reaches under the counter and holds out a brass key to you. “Take it,” she says."
        out, report = _read(text, line="I ask Rosa for the key.", ask=ask)
        self.assertEqual([(p["kind"], p["by"], p["item"], p["owner"]["code"]) for p in out], [("holding", "handed", "brass key", "J")])
        self.assertIn("Does Rosa Jansen hold out the brass key", ask.prompts[0])

    def test_a_price_quoted_for_a_held_thing_is_a_sell_offer(self):
        ask = Scripted("yes")
        text = "Rosa Jansen [[J]] eyes your ration bar. “I’ll give you three caps for the ration bar,” she says."
        out, report = _read(text, line="I show Rosa the ration bar.", ask=ask)
        self.assertEqual([(p["kind"], p["offer_kind"], p["item"], p["unit_price"], p["owner"]["code"]) for p in out],
                         [("offer", "sell", "ration bar", 3, "J")])
        self.assertIn("Does Rosa Jansen offer 3 bottle caps for the ration bar", ask.prompts[0])


class TheAsks(unittest.TestCase):
    def test_no_drops_and_none_files_nothing(self):
        out, report = _read(_narration(10), line=_line(10), people=CHIARA, ask=Scripted("No."))
        self.assertEqual(out, [])
        self.assertEqual(report["dropped"][0]["why"], "the model says no")
        out, report = _read(_narration(10), line=_line(10), people=CHIARA, ask=None)
        self.assertEqual(out, [])
        self.assertEqual(report["dropped"][0]["why"], "no model")
        self.assertEqual(report["asks"], [])

    def test_the_ask_cap(self):
        from app import clerk_scene

        text = " ".join(f"You find a {thing} in the rubble." for thing in
                        ("brass key", "tin cup", "copper wire", "glass lens", "steel bolt", "iron hook", "lead weight", "bone needle"))
        ask = Scripted("yes")
        out, report = _read(text, line="I search the rubble for anything useful.", ask=ask)
        self.assertEqual(len(ask.prompts), clerk_scene.MAX_ASKS)
        self.assertEqual(len(out), clerk_scene.MAX_ASKS)
        self.assertEqual(report["capped"], len(report["candidates"]) - clerk_scene.MAX_ASKS)

    def test_no_search_no_find(self):
        ask = Scripted("yes")
        out, _report = _read("You find a brass key in the rubble.", line="I talk to Rosa about the weather.", ask=ask)
        self.assertEqual(out, [])
        self.assertEqual(ask.prompts, [])


# ---------------------------------------------------------------------------
# Filing: records, never purse or inventory; then the clerk's check passes on them
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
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
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('C', ?, 'Chiara Novak', 'well mechanic')",
                               (self.here,))
            self.chiara = int(cur.lastrowid)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I1', 'worn boots', 1)")
            conn.commit()

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _state(self):
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn), {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory")}


class Filing(_DbCase):
    def test_t10_valve_filed_then_taken_then_handed_to_chiara(self):
        from app import clerk, clerk_scene

        people = [{"code": "C", "name": "Chiara Novak", "id": self.chiara}]
        place = {"id": self.here, "code": "L1", "name": "Rustwater"}
        before = self._state()
        with self.connect().closing() as conn:
            cset = _cset()
            report: dict = {"asks": []}
            proposals = clerk_scene.proposals_from_scene(
                _narration(10), player_name="Juno", inventory_rows=[{"code": "I1", "name": "worn boots", "quantity": 1}],
                people_here=people, place=place, cset=cset, ask=Scripted("yes"), report=report, player_line=_line(10),
            )
            filed = clerk_scene.file_proposals(conn, proposals, turn=10, cset=cset, here_id=self.here)
            conn.commit()
            self.assertEqual([(f["what"], f["owner"], f["item"]) for f in filed], [("holding", f"place:{self.here}", "valve")])
            self.assertEqual(self._state(), before, "a proposal moves nothing")
            # Filed once: the same scene again adds no second row.
            again = clerk_scene.file_proposals(conn, proposals, turn=11, cset=cset, here_id=self.here)
            self.assertTrue(again[0].get("already"))
            self.assertEqual(clerk.holding_row(conn, "place", self.here, "valve")["qty"], 1)
            # The player's next line takes it: the clerk's check passes on the holding row.
            take = clerk.make_request(act="take", item={"name": "valve"}, evidence="I take the valve.")
            self.assertEqual(clerk.check(conn, take)["reason"], clerk.OK)
            taken = clerk.apply(conn, take, turn=11)
            self.assertTrue(taken["ok"], taken)
            self.assertIsNone(clerk.holding_row(conn, "place", self.here, "valve"))
            # T11: "I hand the valve to @C" now passes.
            give = clerk.make_request(act="give", item={"name": "valve"}, other="C", evidence="I hand the valve to @C.")
            self.assertEqual(clerk.check(conn, give)["reason"], clerk.OK)
            given = clerk.apply(conn, give, turn=12)
            self.assertTrue(given["ok"], given)
            self.assertEqual(clerk.holding_row(conn, "npc", self.chiara, "valve")["qty"], 1)
            conn.commit()
        self.assertEqual(self._state()[1].get("valve", 0), 0)

    def test_the_players_offer_is_an_open_offer_and_a_counter_counters_it(self):
        from app import clerk, clerk_scene, trade

        people = [{"code": "C", "name": "Chiara Novak", "id": self.chiara}]
        place = {"id": self.here, "code": "L1", "name": "Rustwater"}
        with self.connect().closing() as conn:
            cset = _cset()
            report: dict = {"asks": []}
            text = "Chiara Novak [[C]] turns the valve over. “Eight caps,” she says, “or nothing.”"
            proposals = clerk_scene.proposals_from_scene(
                text, player_name="Juno", inventory_rows=[], people_here=people, place=place, cset=cset,
                ask=Scripted("yes"), report=report, player_line="I offer Chiara five caps for the valve.",
                player_offers=[{"act": "buy", "item": "valve", "other": "C", "amount": 5}],
            )
            filed = clerk_scene.file_proposals(conn, proposals, turn=20, cset=cset, here_id=self.here)
            conn.commit()
            offer = trade.get_offer(conn, filed[0]["id"])
            self.assertEqual((offer["kind"], offer["item_name"], offer["status"], offer["counter_price"], offer["last_player_bid"],
                              offer["seller_npc_id"]), ("buy", "valve", "countered", 8, 5, self.chiara))
            # The clerk now has a price on record for the valve: the buy is refused only for want of stock.
            buy = clerk.make_request(act="buy", item={"name": "valve"}, other="C", evidence="I pay the eight.")
            verdict = clerk.check(conn, buy)
            self.assertEqual((verdict["reason"], verdict["facts"].get("price"), verdict["facts"].get("basis")), (clerk.OK, 8, "offer"))
        self.assertEqual(self._state()[0], PURSE, "nothing paid by a proposal")

    def test_a_gift_held_out_is_a_holding_and_an_offer_at_nothing(self):
        from app import clerk, clerk_scene, trade

        people = [{"code": "C", "name": "Chiara Novak", "id": self.chiara}]
        place = {"id": self.here, "code": "L1", "name": "Rustwater"}
        with self.connect().closing() as conn:
            cset = _cset()
            report: dict = {"asks": []}
            text = "Chiara Novak [[C]] digs in her overalls and holds out a brass key to you. “Here, take it.”"
            proposals = clerk_scene.proposals_from_scene(
                text, player_name="Juno", inventory_rows=[], people_here=people, place=place, cset=cset,
                ask=Scripted("yes"), report=report, player_line="I ask Chiara for a key.",
            )
            filed = clerk_scene.file_proposals(conn, proposals, turn=20, cset=cset, here_id=self.here)
            conn.commit()
            self.assertEqual([f["what"] for f in filed], ["holding", "offer"])
            self.assertEqual(filed[1]["note"], clerk_scene.GIFT_NOTE)
            self.assertEqual(clerk.holding_row(conn, "npc", self.chiara, "brass key")["qty"], 1)
            self.assertEqual(trade.get_offer(conn, filed[1]["id"])["total_price"], 0)
            take = clerk.make_request(act="take", item={"name": "brass key"}, other="C", evidence="I take the key.")
            self.assertEqual(clerk.check(conn, take)["reason"], clerk.OK)
        self.assertEqual(self._state(), (PURSE, {"worn boots": 1}))


# ---------------------------------------------------------------------------
# In the turn: filed in shadow and on; the on-mode skip of a searched find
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


class InTheTurn(_DbCase):
    def _play(self, line: str, narration: str) -> tuple[dict, dict]:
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

    def _notes(self, trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def test_shadow_files_the_find_as_a_record_and_moves_nothing(self):
        from app import clerk, clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "shadow"
        clerk_read.ASK_OVERRIDE[0] = Scripted("no")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("yes")
        purse_before = self._state()[0]
        trace, _seen = self._play("I search the muck for anything I can use.",
                                  "You dig through the muck. You pull a brass valve free of the silt, cold and heavy.")
        filed = self._notes(trace, "clerk_scene_filed")
        self.assertEqual(len(filed), 1, trace.get("engine"))
        self.assertEqual([(f["what"], f["item"]) for f in filed[0]["filed"]], [("holding", "brass valve")])
        with self.connect().closing() as conn:
            self.assertEqual(clerk.holding_row(conn, "place", self.here, "brass valve")["qty"], 1)
        self.assertEqual(self._state()[0], purse_before)
        self.assertEqual(self._notes(trace, "clerk_find_filed"), [], "shadow leaves today's readers alone")

    def test_on_mode_does_not_also_grant_the_searched_find_from_the_prose(self):
        from app import clerk, clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "on"
        clerk_read.ASK_OVERRIDE[0] = Scripted("no")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("yes")
        trace, seen = self._play("I search the muck for anything I can use.",
                                 "You dig through the muck. You pull a brass valve free of the silt, cold and heavy.")
        self.assertTrue(self._notes(trace, "clerk_scene_filed"), trace.get("engine"))
        skipped = self._notes(trace, "clerk_find_filed")
        self.assertEqual(len(skipped), 1, trace.get("engine"))
        self.assertIn("valve", skipped[0]["item"])
        with self.connect().closing() as conn:
            self.assertEqual(clerk.holding_row(conn, "place", self.here, "brass valve")["qty"], 1)
        self.assertEqual(self._state()[1].get("brass valve", 0), 0, "a find is taken when the player's line takes it")
        # The next turn's narrator is told what is here to take.
        _trace2, seen2 = self._play("I look at the valve.", "The brass valve sits where you left it.")
        from app.turn_dsl import build_dsl_user_prompt

        packet = json.loads(build_dsl_user_prompt(seen2["context"], seen2["model_input"]))
        self.assertEqual(packet.get("here_to_take_or_buy"), ["brass valve (here)"])
        self.assertNotIn("here_to_take_or_buy", json.loads(build_dsl_user_prompt(seen["context"], seen["model_input"])))


if __name__ == "__main__":
    unittest.main()
