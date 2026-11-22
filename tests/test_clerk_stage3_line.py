"""The Clerk live, stage 3, the player's line side (the third 15-turn run on Hermes 3 8B, 2026-11-03): the fault
classes F-Z, F-AB, F-AI, F-AE, F-X, F-AC, F-AD and F-P2, from the recorded lines of
~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage3-2026-11-03/ (read from the run dir when it is on this machine, else
the same text inline). Market Square, bottle caps, Sofia Osei [[A]] here; the player holds the father's pre-war
multimeter [[I4]] and the rusty multimeter [[I5]].

F-Z   T08 `I offer to sell @A my rusty multimeter for thirty caps.` sold the father's pre-war multimeter: the held
      matcher took the longest row sharing the head noun. Now the row whose own words the line has wins
      (clerk.best_named / name_match_rank, clerk_read.held_item_in, clerk._pick_match); the head alone matches only
      a single row.
F-AB  T10 `I offer @A ten caps to buy back my father's pre-war multimeter.` built a sell and a buy of the rusty one.
      Now a sum offered "to buy (back) X" is the one buy of X (clerk_read._TO_BUY_RE, "back" stripped before the
      noun), and one clause never yields a sell and a buy of the same thing.
F-AI  T15 `I offer @A one hundred caps for my father's pre-war multimeter.` bought it at the ledger's 30. Now the
      ledger's price is only the asking propose_price weighs the sum against; the stated sum is the deal's price
      (clerk.check, clerk.propose_price).
F-AE  T11 `Deal. Here are twenty caps for my father's pre-war multimeter, @A.` built nothing. Now a sum handed over
      for a thing is a buy of it at that sum (clerk_read._handed_sum); with an offer on record it is the accept.
F-X   T05 `I offer @A twenty caps for the wiring you mentioned.` bought "wiring you mentioned". Now the noun stops
      before a relative clause (you / we / I joined the stops).
F-AC  T10's draft op put an item named "20" in the pack. Now a name that is only a number is a sum, never a thing
      (world._not_a_thing_name, `inventory_name_is_a_sum`).
F-AD  T10's sale and purchase at one price net 0 and the prose coin reader woke ("You hand over 20"). Now the guard
      keys on the clerk having moved coin at all (world._clerk_applied_summary `coin_acts`).
F-P2  T07 `I switch on my father's pre-war multimeter ...` built nothing. Now switch on / turn on / power up / fire
      up / activate are use verbs.

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage3_line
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage3-line-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}
RUN = Path("/home/stelliro/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage3-2026-11-03")

PURSE = 1200
SOFIA_PURSE = 500
FATHERS = "father's pre-war multimeter"
RUSTY = "rusty multimeter"
LINES = {
    5: "I offer @A twenty caps for the wiring you mentioned.",
    7: "I switch on my father's pre-war multimeter and sweep it over the nearest wall.",
    8: "I offer to sell @A my rusty multimeter for thirty caps.",
    10: "I offer @A ten caps to buy back my father's pre-war multimeter.",
    11: "Deal. Here are twenty caps for my father's pre-war multimeter, @A.",
    15: "I offer @A one hundred caps for my father's pre-war multimeter.",
}
T10_NARR = (
    "Market Square [[L2]] bustles with early morning trade. Vendors set out their wares and barter with customers.\n\n"
    "Sofia Osei [[A]] says, \"Ah, just in-\"\n\nYou interrupt her, offering ten bottle caps to buy back your father's "
    "rusty multimeter [[I5]]. She considers the offer.\n\n\"Alright,\" she agrees after a moment's thought. \"It'll cost "
    "you twenty though.\"\n\nYou hand over 20 bottle caps and take the well-worn but serviceable pre-war salvage tool."
)
ROWS = [{"code": "I4", "name": FATHERS, "quantity": 1}, {"code": "I5", "name": RUSTY, "quantity": 1}]
SOFIA = [{"code": "A", "name": "Sofia Osei", "id": 1}]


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


def _narr(turn: int, default: str) -> str:
    return str(_turn_file(turn).get("narration") or default)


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


def _shape(forms: list[dict]) -> list[tuple]:
    return [(f["act"], (f.get("item") or {}).get("name"), f.get("other"), f.get("amount"), f.get("by")) for f in forms]


class Answers:
    def __init__(self, default: str = "yes"):
        self.default = default
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.default


def _recorded(fn):
    from app import turn_ledger

    notes: list[dict] = []

    @turn_ledger.recorded("test")
    def go():
        out = fn()
        notes.extend(turn_ledger.current().notes)
        return out

    return go(), notes


# ---------------------------------------------------------------------------
# Pure reads: the line's candidates
# ---------------------------------------------------------------------------


class HeldRowByItsWords(unittest.TestCase):
    """F-Z: the held row whose own words the line has."""

    def test_t08_the_rusty_multimeter_not_the_fathers(self):
        from app import clerk_read

        held = clerk_read.held_item_in(_line(8), ROWS)
        self.assertEqual((held["name"], held["code"]), (RUSTY, "I5"))
        self.assertEqual(_shape(clerk_read.candidates(_line(8), inventory_rows=ROWS, people_here=SOFIA, cset=_cset())),
                         [("sell", RUSTY, "A", 30, "code")])

    def test_t10_the_fathers_not_the_rusty_when_both_are_held(self):
        from app import clerk_read

        held = clerk_read.held_item_in(_line(10), ROWS)
        self.assertEqual((held["name"], held["code"]), (FATHERS, "I4"))

    def test_the_head_noun_alone_matches_only_a_single_row(self):
        from app import clerk, clerk_read

        self.assertIsNone(clerk_read.held_item_in("I sell my multimeter to @A.", ROWS))
        self.assertEqual(clerk_read.held_item_in("I sell my multimeter to @A.", ROWS[1:])["name"], RUSTY)
        # Describing words every row lacks: still the head, and still only one row.
        self.assertEqual(clerk_read.held_item_in("I sell my blue multimeter to @A.", ROWS[:1])["name"], FATHERS)
        self.assertIsNone(clerk_read.held_item_in("I sell my blue multimeter to @A.", ROWS))
        self.assertEqual(clerk.name_match_rank(_line(8).lower(), RUSTY), (True, 2, True))
        self.assertEqual(clerk.name_match_rank(_line(8).lower(), FATHERS), (False, 1, False))

    def test_pick_match_follows_the_same_rule(self):
        from app import clerk

        rows = [{"item_name": FATHERS}, {"item_name": RUSTY}]
        self.assertEqual(clerk._pick_match(FATHERS, rows, "item_name")["item_name"], FATHERS)
        self.assertEqual(clerk._pick_match(RUSTY, rows, "item_name")["item_name"], RUSTY)
        self.assertEqual(clerk._pick_match("my father's multimeter", rows, "item_name")["item_name"], FATHERS)
        self.assertIsNone(clerk._pick_match("multimeter", rows, "item_name"))
        self.assertEqual(clerk._pick_match("multimeter", rows[1:], "item_name")["item_name"], RUSTY)
        self.assertEqual(clerk._pick_match("wiring", [{"item_name": "coil of wiring"}], "item_name")["item_name"], "coil of wiring")


class OneBuyForBuyBack(unittest.TestCase):
    """F-AB: "offer <sum> to buy back X" is one buy of X."""

    def test_t10_builds_one_buy_of_the_fathers_multimeter(self):
        from app import clerk_read

        report: dict = {}
        found = clerk_read.candidates(_line(10), inventory_rows=ROWS[1:], people_here=SOFIA, cset=_cset(), report=report,
                                      npc_holdings={"A": [FATHERS]})
        self.assertEqual(_shape(found), [("buy", FATHERS, "A", 10, "code")], report)

    def test_offer_to_sell_is_one_sell(self):
        from app import clerk_read

        found = clerk_read.candidates("I offer to sell @A my rusty multimeter for thirty caps.", inventory_rows=ROWS,
                                      people_here=SOFIA, cset=_cset())
        self.assertEqual([f["act"] for f in found], ["sell"])

    def test_a_clause_never_yields_a_sell_and_a_buy_of_one_thing(self):
        from app import clerk_read

        report: dict = {}
        found = clerk_read.candidates("I sell @A my rusty multimeter for ten caps so I can buy it back later.",
                                      inventory_rows=ROWS, people_here=SOFIA, cset=_cset(), report=report)
        self.assertEqual([f["act"] for f in found], ["sell"], report)
        self.assertEqual([d["act"] for d in report["dropped"]], ["buy"])


class HandedSum(unittest.TestCase):
    """F-AE: "Deal. Here are twenty caps for X" is a buy of X at that sum."""

    def test_t11_builds_a_buy_at_twenty_from_the_one_named(self):
        from app import clerk_read

        report: dict = {}
        found = clerk_read.candidates(_line(11), inventory_rows=ROWS[1:], people_here=SOFIA, cset=_cset(), report=report,
                                      npc_holdings={"A": [FATHERS]})
        self.assertEqual(_shape(found), [("buy", FATHERS, "A", 20, "code")], report)

    def test_the_holder_is_the_other_side_when_nobody_is_named(self):
        from app import clerk_read

        found = clerk_read.candidates("Done. Twenty caps for the multimeter.", inventory_rows=[], people_here=SOFIA,
                                      cset=_cset(), npc_holdings={"A": [FATHERS]})
        self.assertEqual(_shape(found), [("buy", "multimeter", "A", 20, "name")])
        found = clerk_read.candidates("Take these ten caps for it.", inventory_rows=[], people_here=SOFIA, cset=_cset(),
                                      npc_holdings={"A": [FATHERS]}, addressed="A")
        self.assertEqual(_shape(found), [("buy", FATHERS, "A", 10, "name")])

    def test_a_bare_sum_for_a_thing_with_no_deal_before_it_builds_nothing(self):
        from app import clerk_read

        self.assertEqual(clerk_read.candidates("Twenty caps for the multimeter.", inventory_rows=[], people_here=SOFIA,
                                               cset=_cset(), npc_holdings={"A": [FATHERS]}), [])


class NounStopsAtARelativeClause(unittest.TestCase):
    """F-X: the thing is "wiring", not "wiring you mentioned"."""

    def test_t05_the_item_is_wiring(self):
        from app import clerk_read

        self.assertEqual(clerk_read.thing_for("twenty caps for the wiring you mentioned", _cset()), "wiring")
        found = clerk_read.candidates(_line(5), inventory_rows=ROWS, people_here=SOFIA, cset=_cset())
        self.assertEqual(_shape(found), [("buy", "wiring", "A", 20, "code")])

    def test_other_relative_clauses_and_a_trailing_please(self):
        from app import clerk_read

        self.assertEqual(clerk_read.thing_for("ten caps for the knife she showed me", _cset()), "knife")
        self.assertEqual(clerk_read.thing_for("ten caps for the lamp that I saw", _cset()), "lamp")
        self.assertEqual(clerk_read.thing_for("ten caps for the lamp we talked about", _cset()), "lamp")
        self.assertEqual(clerk_read.thing_for("ten caps for the lamp please", _cset()), "lamp")
        self.assertEqual(clerk_read.noun_after(" the wiring you mentioned", _cset()), ("wiring", 1))


class SwitchOnIsAUse(unittest.TestCase):
    """F-P2."""

    def test_t07_builds_a_use_of_the_fathers_multimeter(self):
        from app import clerk_read

        found = clerk_read.candidates(_line(7), inventory_rows=ROWS, people_here=SOFIA, cset=_cset())
        self.assertEqual(_shape(found), [("use", FATHERS, None, None, "name")])

    def test_the_other_use_verbs(self):
        from app import clerk_read

        for line in ("I turn on my rusty multimeter.", "I power up the rusty multimeter.", "I fire up my rusty multimeter.",
                     "I activate the rusty multimeter."):
            found = clerk_read.candidates(line, inventory_rows=ROWS, people_here=SOFIA, cset=_cset())
            self.assertEqual(_shape(found), [("use", RUSTY, None, None, "name")], line)


class SumIsNeverAnItem(unittest.TestCase):
    """F-AC."""

    def test_t10_the_number_twenty_is_a_sum(self):
        from app import world

        self.assertEqual(world._not_a_thing_name("20"), {"decision": "inventory_name_is_a_sum", "sum": "20"})
        self.assertEqual(world._not_a_thing_name("twenty"), {"decision": "inventory_name_is_a_sum", "sum": "twenty"})
        self.assertEqual(world._not_a_thing_name("one hundred and twenty"),
                         {"decision": "inventory_name_is_a_sum", "sum": "one hundred and twenty"})
        self.assertIsNone(world._not_a_thing_name(RUSTY))
        self.assertIsNone(world._not_a_thing_name("20 gauge shotgun"))

    def test_t10_the_recorded_change_is_dropped_with_the_note(self):
        from app import world
        from app.db import connect

        def go():
            with connect().closing() as conn:
                return world._filter_inventory_changes(conn, [{"name": "20", "quantity_delta": -1, "source": "model"}],
                                                       narration=_narr(10, T10_NARR), player_input=_line(10))

        kept, notes = _recorded(go)
        self.assertEqual(kept, [])
        self.assertEqual([(n["decision"], n["item"]) for n in notes if n.get("decision") == "inventory_name_is_a_sum"],
                         [("inventory_name_is_a_sum", "20")])


class ClerkMovedCoin(unittest.TestCase):
    """F-AD: the summary says the clerk moved coin even when the net is 0."""

    def test_t10s_pack_shape_nets_zero_but_coin_acts_is_true(self):
        from app import world

        pack = {"applied": [
            {"act": "sell", "inventory": [{"name": RUSTY, "quantity_delta": -1}], "purse_delta": 30, "npc_purse": {"1": -30}},
            {"act": "buy", "inventory": [{"name": RUSTY, "quantity_delta": 1}], "purse_delta": -30, "npc_purse": {"1": 30}},
        ]}
        summary = world._clerk_applied_summary(pack)
        self.assertEqual((summary["units"], summary["coin_acts"], summary["acts"], summary["items"]),
                         (0, True, ["sell", "buy"], [RUSTY]))
        self.assertEqual(world._clerk_applied_summary({"applied": []})["coin_acts"], False)
        self.assertEqual(world._clerk_applied_summary({"applied": [{"act": "use", "inventory": [], "purse_delta": 0}]})["coin_acts"], False)


# ---------------------------------------------------------------------------
# In the records (on mode)
# ---------------------------------------------------------------------------


def _draft(narration: str, ops: list[dict]) -> dict:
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
    """Juno at the start place with 1200 caps, both multimeters held; Sofia Osei [[A]] here with 500 caps."""

    def setUp(self):
        from app import clerk, clerk_read, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        self.ask = Answers("yes")
        clerk_read.ASK_OVERRIDE[0] = self.ask
        clerk_scene.ASK_OVERRIDE[0] = Answers("no")
        os.environ["AI_RPG_CLERK"] = "on"
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            conn.execute("UPDATE pacing SET value = '8' WHERE key = 'turn'")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('A', ?, 'Sofia Osei', 'tow truck driver')",
                               (self.here,))
            self.sofia = int(cur.lastrowid)
            clerk.set_npc_purse(conn, self.sofia, SOFIA_PURSE)
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I4', ?, 1), ('I5', ?, 1)", (FATHERS, RUSTY))
            conn.commit()
        self.people = [{"code": "A", "name": "Sofia Osei", "id": self.sofia}]
        self.context = {"player": {"public_name": "Juno", "name": "Juno Vasquez"}, "npcs": self.people, "skills": [],
                        "settings": {"playthrough_options": {"dice_checks_enabled": False}},
                        "conversation_turn": {"addressed": ["A"]}}

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _turn(self, turn: int) -> None:
        with self.connect().closing() as conn:
            conn.execute("UPDATE pacing SET value = ? WHERE key = 'turn'", (str(turn),))
            conn.commit()

    def _read(self, line: str) -> dict:
        from app import world

        return world._clerk_requests_for_line(line, self.context, [], []) or {}

    def _play(self, line: str, narration: str, ops: list[dict]) -> dict:
        from app import llm, world

        def gen(context, model_input):
            return _draft(narration, ops)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _trace_notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _purse(self) -> int:
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn)

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _sofia_purse(self) -> int:
        with self.connect().closing() as conn:
            return int(conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.sofia,)).fetchone()[0])

    def _sofia_holds(self) -> dict[str, int]:
        from app import clerk

        with self.connect().closing() as conn:
            return {h["item_name"]: int(h["qty"]) for h in clerk.holdings_of(conn, "npc", self.sofia)}

    def _sell_to_sofia(self, name: str, price: int) -> None:
        """The player's row goes to Sofia and the ledger records the price (T08's record, as it stands)."""
        from app import clerk, trade

        with self.connect().closing() as conn:
            conn.execute("UPDATE inventory SET quantity = 0 WHERE name = ?", (name,))
            clerk.hold(conn, "npc", self.sofia, name, 1, 8)
            trade.record_price(conn, item_name=name, unit_price=price, quantity=1, npc_id=self.sofia, turn=8, source="clerk_sell")
            conn.commit()

    def _offers(self) -> list[dict]:
        from app import trade

        with self.connect().closing() as conn:
            return [trade._decode_offer(r) for r in conn.execute("SELECT * FROM trade_offers ORDER BY id").fetchall()]


class SaleOfTheRustyOne(_DbCase):
    def test_t08_sells_the_rusty_multimeter_and_keeps_the_fathers(self):
        from app import trade

        # The engine answers the player's price (stage 5); fixed at an accept so the test reads the sale itself.
        with mock.patch.object(trade, "resolve_haggle", lambda *a, **k: {"decision": "accept", "price": 30, "outcome": "success", "round": 1}):
            pack = self._read(_line(8))
        self.assertEqual([(c["act"], c["item"]["name"], c["item"]["code"], c["amount"]) for c in pack["candidates"]],
                         [("sell", RUSTY, "I5", 30)])
        self.assertEqual([(o["act"], o["item"], o["stated"]) for o in pack["offers"]], [("sell", RUSTY, 30)])
        self.assertEqual([(r["act"], r["item"]["name"], r["item"]["code"]) for r in pack["requests"]], [("sell", RUSTY, "I5")])
        self.assertEqual(pack["refused"], [])
        # The rusty one leaves and the father's stays, whatever price the engine settled the sale at.
        self.assertEqual(self._inventory(), {FATHERS: 1})
        self.assertEqual(self._sofia_holds(), {RUSTY: 1})
        paid = int(pack["requests"][0]["amount"])
        self.assertGreater(paid, 0)
        self.assertEqual((self._purse(), self._sofia_purse()), (PURSE + paid, SOFIA_PURSE - paid))


class BuyBackAtTheStatedSum(_DbCase):
    def setUp(self):
        super().setUp()
        self._sell_to_sofia(FATHERS, 30)
        self._turn(10)

    def test_t10_is_one_buy_of_the_fathers_multimeter_answered_against_the_ledger(self):
        pack = self._read(_line(10))
        self.assertEqual([c["act"] for c in pack["candidates"]], ["buy"])
        self.assertEqual([(o["act"], o["item"], o["stated"], o["asking"], o["basis"]) for o in pack["offers"]],
                         [("buy", FATHERS, 10, 30, "ledger")])
        self.assertIn(pack["offers"][0]["decision"], ("accepted", "countered", "refused", "withdrawn"))
        # Whatever the answer, nothing was sold: the rusty one is still held.
        self.assertEqual(self._inventory().get(RUSTY), 1)
        self.assertNotIn("sell", [r["act"] for r in pack["requests"]])
        if pack["offers"][0]["decision"] == "accepted":
            self.assertEqual((self._purse(), self._inventory().get(FATHERS)), (PURSE - 10, 1))
        else:
            self.assertEqual((self._purse(), self._inventory().get(FATHERS, 0)), (PURSE, 0))

    def test_t15_one_hundred_caps_pays_one_hundred_not_the_ledgers_thirty(self):
        self._turn(15)
        pack = self._read(_line(15))
        self.assertEqual([(o["act"], o["stated"], o["asking"], o["basis"], o["decision"], o["price"]) for o in pack["offers"]],
                         [("buy", 100, 30, "ledger", "accepted", 100)])
        self.assertEqual([(r["act"], r["item"]["name"], r["amount"]) for r in pack["requests"]], [("buy", FATHERS, 100)])
        self.assertEqual(pack["done"], [f"the {FATHERS} from Sofia Osei [[A]], for 100 bottle caps"])
        self.assertEqual((self._purse(), self._sofia_purse()), (PURSE - 100, SOFIA_PURSE + 100))
        self.assertEqual(self._inventory(), {RUSTY: 1, FATHERS: 1})
        self.assertEqual(self._sofia_holds(), {})

    def test_check_takes_the_stated_sum_over_the_ledger(self):
        from app import clerk

        with self.connect().closing() as conn:
            verdict = clerk.check(conn, clerk.make_request(act="buy", item={"name": FATHERS, "code": None, "qty": 1},
                                                            other="A", amount=100, source="line", evidence=_line(15)))
        self.assertEqual((verdict["ok"], verdict["facts"]["price"], verdict["facts"]["asking"], verdict["facts"]["basis"]),
                         (True, 100, 30, "ledger"))


class DealHereAreTwentyCaps(_DbCase):
    def setUp(self):
        super().setUp()
        self._sell_to_sofia(FATHERS, 30)
        self._turn(11)

    def test_t11_with_no_offer_on_record_buys_it_at_twenty(self):
        from app import trade

        # Twenty is under the ledger's thirty: the engine answers; fix the answer so the test reads the deal.
        with mock.patch.object(trade, "resolve_haggle", lambda *a, **k: {"decision": "accept", "price": 20, "outcome": "success", "round": 1}):
            pack = self._read(_line(11))
        self.assertEqual([(c["act"], c["item"]["name"], c["amount"], c["by"]) for c in pack["candidates"]],
                         [("buy", FATHERS, 20, "code")])
        self.assertEqual([(r["act"], r["amount"]) for r in pack["requests"]], [("buy", 20)])
        self.assertEqual((self._purse(), self._sofia_purse()), (PURSE - 20, SOFIA_PURSE + 20))
        self.assertEqual(self._inventory(), {RUSTY: 1, FATHERS: 1})

    def test_t11_with_her_counter_at_twenty_on_record_is_the_accept(self):
        from app import trade

        with self.connect().closing() as conn:
            offer = trade.make_offer(kind="buy", item_name=FATHERS, quantity=1, unit_price=10, cset=_cset(),
                                     seller_npc_id=self.sofia, location_id=self.here, turn=10, price_basis="player")
            offer = trade.open_offer(conn, offer)
            trade.counter_offer(conn, int(offer["id"]), price=20, turn=10, bid=10)
            conn.commit()
        pack = self._read(_line(11))
        self.assertEqual((pack["answer"]["action"], pack["answer"]["decision"]), ("accept", "accepted"))
        self.assertEqual([(r["act"], r["item"]["name"], r["amount"]) for r in pack["requests"]], [("buy", FATHERS, 20)])
        self.assertEqual(pack["done"], [f"the {FATHERS} from Sofia Osei [[A]], for 20 bottle caps"])
        self.assertEqual((self._purse(), self._sofia_purse()), (PURSE - 20, SOFIA_PURSE + 20))
        self.assertEqual(self._inventory(), {RUSTY: 1, FATHERS: 1})
        self.assertEqual(self._offers()[0]["status"], "settled")


class ProseCoinStaysOff(_DbCase):
    def test_a_sale_and_a_purchase_at_one_price_keep_the_prose_reader_off(self):
        from app import clerk, trade

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.sofia, "knife", 1, 8)
            trade.record_price(conn, item_name="knife", unit_price=10, quantity=1, npc_id=self.sofia, turn=8, source="clerk_sell")
            conn.commit()
        trace = self._play("I sell @A my rusty multimeter for ten caps and buy her knife for ten caps.",
                           "Sofia Osei [[A]] takes the multimeter. You hand over 20 bottle caps and take the knife.", [])
        on = self._trace_notes(trace, "clerk_on")
        self.assertEqual(len(on), 1, trace.get("engine"))
        self.assertEqual(sorted(r["act"] for r in on[0]["requests"]), ["buy", "sell"], on)
        self.assertEqual([v["reason"] for v in on[0]["verdicts"]], ["clerk_ok", "clerk_ok"], on)
        guarded = self._trace_notes(trace, "clerk_already_applied")
        self.assertIn("_settle_stated_gold", [n.get("reader") for n in guarded], trace.get("engine"))
        self.assertEqual(self._purse(), PURSE, "net 0: the prose's 20 is not paid again")
        self.assertEqual(self._inventory(), {FATHERS: 1, "knife": 1})


if __name__ == "__main__":
    unittest.main()
