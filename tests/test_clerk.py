"""The Clerk, stage 1 (docs/Clerk.md): every item and coin move asks the engine first.

Cases from the recorded turns the design was drawn from:
  qwen30-waste100 T52-55: a knife bought from Rosa at a stated price was *removed* from the
    inventory and the purse moved by the wrong sum (610 -> 600 for a 30-cap knife).
  qwen30-waste100 T42-45: the circuit board sold to Rosa for five caps never moved the caps or
    the board, across four turns.
  hermes-waste100 T87: "With your trusty antique pistols in hand" removed the pistol
    (give_taken_from_line) though nothing was given.
  hermes-waste100 T54: Glen's half-full flask of water was paid for (2263 -> 2258) and never filed.
Here the clerk's check is pure, every refusal is a decision string and leaves purse, inventory and
holdings as they were, and apply writes through the engine's own writers.

Run:  .venv/bin/python -m unittest tests.test_clerk
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

PURSE = 610          # caps, qwen30 T52 before the knife
KNIFE_PRICE = 30     # twenty offered, ten more asked (T52-53)
BOARD_PRICE = 5      # "five caps is fine" (T42)


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)
    from app.db import init_db

    init_db()


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _reset(conn) -> dict[str, int]:
    """A caps wasteland: the player at Rustwater with 610 caps, Rosa (scrap trader) at her stall there."""
    from app import currency, purse, trade

    trade.ensure_schema(conn)
    for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "journal"):
        conn.execute(f"DELETE FROM {table}")
    conn.execute("UPDATE player SET current_location_id = (SELECT id FROM locations WHERE code = 'L1') WHERE id = 1")
    conn.execute("DELETE FROM locations WHERE code IN ('L8', 'L9')")
    conn.execute("DELETE FROM settings WHERE key IN ('currency_config', 'playthrough_options')")
    currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
    cur = conn.execute("INSERT INTO locations (code, name, kind) VALUES ('L9', 'Rustwater', 'town')")
    here = int(cur.lastrowid)
    cur = conn.execute("INSERT INTO locations (code, name) VALUES ('L8', 'Far Camp')")
    away = int(cur.lastrowid)
    conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (here,))
    purse.write_purse(conn, PURSE, currency.active_set(conn))
    cur = conn.execute(
        "INSERT INTO npcs (code, location_id, name, role) VALUES ('J', ?, 'Rosa Jansen', 'scrap trader')", (here,)
    )
    rosa = int(cur.lastrowid)
    cur = conn.execute(
        "INSERT INTO npcs (code, location_id, name, role) VALUES ('G', ?, 'Glen', 'water hauler')", (here,)
    )
    glen = int(cur.lastrowid)
    conn.execute(
        "INSERT INTO inventory (code, name, quantity) VALUES ('I1', 'worn boots', 1), ('I2', 'circuit board', 1), "
        "('I3', 'antique pistol', 1), ('I4', 'ration bar', 2)"
    )
    conn.commit()
    return {"here": here, "away": away, "rosa": rosa, "glen": glen}


def _purse(conn) -> int:
    from app import purse

    return purse.purse_units(conn)


def _inventory(conn) -> dict[str, int]:
    return {str(r["name"]): int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory").fetchall()}


def _state(conn) -> tuple[int, dict[str, int], list[tuple]]:
    holdings = [tuple(r) for r in conn.execute("SELECT owner_kind, owner_id, item_name, qty FROM holdings").fetchall()]
    return _purse(conn), _inventory(conn), holdings


class _ClerkCase(unittest.TestCase):
    def setUp(self):
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            self.ids = _reset(conn)

    def assertUnchanged(self, conn, before, verdict, reason):
        self.assertFalse(verdict["ok"], verdict)
        self.assertEqual(verdict["reason"], reason, verdict)
        self.assertEqual(_state(conn), before, "a refusal must leave purse, inventory and holdings as they were")


class BuyThroughTheClerk(_ClerkCase):
    def test_knife_bought_at_the_offer_on_record_is_filed_and_paid_once(self):
        """qwen30 T52-53: the knife must come in and the purse must drop by the price, not the other way."""
        from app import clerk, currency, trade

        with self.connect().closing() as conn:
            cset = currency.active_set(conn)
            offer = trade.open_offer(conn, trade.make_offer(
                kind="buy", item_name="knife", quantity=1, unit_price=KNIFE_PRICE, cset=cset,
                seller_npc_id=self.ids["rosa"], location_id=self.ids["here"], turn=52,
            ))
            req = clerk.make_request(act="buy", item={"name": "knife", "qty": 1}, other="@J", amount=KNIFE_PRICE,
                                     evidence="I pay Rosa the extra ten caps she asked for, and take the knife.")
            verdict = clerk.check(conn, req)
            self.assertTrue(verdict["ok"], verdict)
            self.assertEqual(verdict["reason"], "clerk_ok")
            self.assertEqual(verdict["facts"]["price"], KNIFE_PRICE)
            self.assertEqual(verdict["facts"]["basis"], "offer")
            # check never writes
            self.assertEqual(_purse(conn), PURSE)
            self.assertNotIn("knife", _inventory(conn))
            out = clerk.apply(conn, req, turn=53)
            conn.commit()
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn).get("knife"), 1)
            self.assertEqual(_purse(conn), PURSE - KNIFE_PRICE)
            self.assertEqual(out["applied"]["purse_delta"], -KNIFE_PRICE)
            self.assertEqual(out["applied"]["inventory"][0]["source"], "clerk")
            self.assertEqual(trade.get_offer(conn, offer["id"])["status"], "settled")
            self.assertEqual(out["applied"]["offer"], offer["id"])
            # Rosa's purse grew by the price (rolled first, then paid)
            rosa = conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids["rosa"],)).fetchone()
            self.assertIsNotNone(rosa["purse_units"])
            self.assertEqual(rosa["purse_units"], clerk.npc_purse(conn, self.ids["rosa"]))
            self.assertEqual(out["applied"]["npc_purse"][self.ids["rosa"]], KNIFE_PRICE)
            journal = conn.execute("SELECT content FROM journal ORDER BY id DESC LIMIT 1").fetchone()[0]
            self.assertIn("Bought knife", journal)

    def test_buy_with_nothing_on_record_is_refused_and_writes_nothing(self):
        """A stated price alone is no record (stage 4 files it as an offer)."""
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="buy", item={"name": "steel pipe"}, other="@J", amount=10,
                                     evidence="I ask @J to sell me a steel pipe; I offer ten caps.")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_no_offer")
            out = clerk.apply(conn, req, turn=54)
            self.assertEqual(out["reason"], "clerk_no_offer")
            self.assertEqual(out["applied"], {})
            self.assertEqual(_state(conn), before)

    def test_flask_bought_at_a_ledger_price_is_filed(self):
        """hermes-waste100 T54: Glen's flask cost 5 and never reached the pack."""
        from app import clerk, trade

        with self.connect().closing() as conn:
            trade.record_price(conn, item_name="half-full flask of water", unit_price=5, npc_id=self.ids["glen"], turn=50)
            req = clerk.make_request(act="buy", item={"name": "flask of water"}, other="@G",
                                     evidence="I buy the flask from Glen.")
            verdict = clerk.check(conn, req)
            self.assertTrue(verdict["ok"], verdict)
            self.assertEqual(verdict["facts"]["basis"], "ledger")
            out = clerk.apply(conn, req, turn=54)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_purse(conn), PURSE - 5)
            self.assertEqual(_inventory(conn).get("flask of water"), 1)

    def test_buy_beyond_the_purse_is_refused(self):
        from app import clerk, currency, trade

        with self.connect().closing() as conn:
            cset = currency.active_set(conn)
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="generator", quantity=1, unit_price=PURSE + 1,
                                                    cset=cset, seller_npc_id=self.ids["rosa"], turn=1))
            before = _state(conn)
            req = clerk.make_request(act="buy", item={"name": "generator"}, other="@J")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_cannot_pay")


class SellThroughTheClerk(_ClerkCase):
    def _board_offer(self, conn):
        from app import currency, trade

        return trade.open_offer(conn, trade.make_offer(
            kind="sell", item_name="circuit board", quantity=1, unit_price=BOARD_PRICE, cset=currency.active_set(conn),
            seller_npc_id=self.ids["rosa"], location_id=self.ids["here"], turn=41,
        ))

    def test_board_sold_to_rosa_moves_the_board_and_the_caps(self):
        """qwen30 T42: 'five caps is fine and hand her the circuit board' moved nothing for four turns."""
        from app import clerk, trade

        with self.connect().closing() as conn:
            offer = self._board_offer(conn)
            rosa_before = clerk.npc_purse(conn, self.ids["rosa"])
            req = clerk.make_request(act="sell", item={"name": "the circuit board"}, other="@J", amount=BOARD_PRICE,
                                     evidence="I tell Rosa five caps is fine and hand her the circuit board.")
            verdict = clerk.check(conn, req)
            self.assertTrue(verdict["ok"], verdict)
            self.assertEqual(verdict["facts"]["item"]["name"], "circuit board")
            out = clerk.apply(conn, req, turn=42)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn).get("circuit board"), 0)
            self.assertEqual(_purse(conn), PURSE + BOARD_PRICE)
            self.assertEqual(clerk.npc_purse(conn, self.ids["rosa"]), rosa_before - BOARD_PRICE)
            self.assertEqual(trade.get_offer(conn, offer["id"])["status"], "settled")
            held = clerk.holdings_of(conn, "npc", self.ids["rosa"])
            self.assertEqual([(h["item_name"], h["qty"]) for h in held], [("circuit board", 1)])

    def test_sell_to_rosa_elsewhere_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            self._board_offer(conn)
            conn.execute("UPDATE npcs SET location_id = ? WHERE id = ?", (self.ids["away"], self.ids["rosa"]))
            before = _state(conn)
            req = clerk.make_request(act="sell", item={"name": "circuit board"}, other="@J", amount=BOARD_PRICE)
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_not_here")
            self.assertEqual(clerk.apply(conn, req, turn=42)["applied"], {})
            self.assertEqual(_state(conn), before)

    def test_sell_with_no_offer_on_record_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="sell", item={"name": "circuit board"}, other="@J", amount=BOARD_PRICE)
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_no_offer")

    def test_sell_to_nobody_named_is_not_here(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="sell", item={"name": "circuit board"}, other="@Z", amount=BOARD_PRICE)
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_not_here")


class GiveDropUse(_ClerkCase):
    def test_giving_what_is_not_held_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="give", item={"name": "rope"}, other="@J", evidence="I hand Rosa the rope.")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_not_held")

    def test_more_than_held_is_short(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="give", item={"name": "ration bars", "qty": 3}, other="@J")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_short")
            ok = clerk.make_request(act="give", item={"name": "ration bars", "qty": 2}, other="@J")
            out = clerk.apply(conn, ok, turn=10)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn)["ration bar"], 0)
            self.assertEqual(clerk.holdings_of(conn, "npc", self.ids["rosa"])[0]["qty"], 2)

    def test_give_by_code_moves_the_row_the_code_names(self):
        from app import clerk

        with self.connect().closing() as conn:
            req = clerk.make_request(act="give", item={"name": "the board", "code": "I2"}, other="@J")
            out = clerk.apply(conn, req, turn=10)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn)["circuit board"], 0)
            self.assertEqual(_purse(conn), PURSE)

    def test_pistol_in_hand_is_a_use_and_stays(self):
        """hermes-waste100 T87: 'your trusty antique pistols in hand' took the pistol away. A use moves nothing."""
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="use", item={"name": "antique pistols"},
                                     evidence="With your trusty antique pistols in hand")
            verdict = clerk.check(conn, req)
            self.assertTrue(verdict["ok"], verdict)
            self.assertEqual(verdict["facts"]["item"]["name"], "antique pistol")
            out = clerk.apply(conn, req, turn=87)
            self.assertTrue(out["ok"])
            self.assertEqual(out["applied"]["inventory"], [])
            self.assertEqual(_state(conn), before)

    def test_drop_leaves_the_thing_at_the_place(self):
        from app import clerk

        with self.connect().closing() as conn:
            out = clerk.apply(conn, clerk.make_request(act="drop", item={"name": "worn boots"}), turn=3)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn)["worn boots"], 0)
            self.assertEqual(clerk.holdings_of(conn, "place", self.ids["here"])[0]["item_name"], "worn boots")


class PayThroughTheClerk(_ClerkCase):
    def test_pay_more_than_the_purse_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="pay", other="@J", amount=PURSE + 1, evidence="I pay Rosa 611 caps.")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_cannot_pay")
            self.assertEqual(clerk.apply(conn, req, turn=5)["applied"], {})
            self.assertEqual(_state(conn), before)

    def test_pay_within_the_purse_moves_both_purses(self):
        from app import clerk

        with self.connect().closing() as conn:
            rosa_before = clerk.npc_purse(conn, self.ids["rosa"])
            out = clerk.apply(conn, clerk.make_request(act="pay", other="@J", amount=10), turn=5)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_purse(conn), PURSE - 10)
            self.assertEqual(clerk.npc_purse(conn, self.ids["rosa"]), rosa_before + 10)

    def test_pay_with_no_sum_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            self.assertUnchanged(conn, before, clerk.check(conn, clerk.make_request(act="pay", other="@J")), "clerk_no_offer")

    def test_npc_pays_the_player_from_a_rolled_purse(self):
        from app import clerk

        with self.connect().closing() as conn:
            rosa = clerk.npc_purse(conn, self.ids["rosa"])
            self.assertGreater(rosa, 0)
            too_much = clerk.make_request(who="@J", act="pay", other="@J", amount=rosa + 1)
            self.assertEqual(clerk.check(conn, too_much)["reason"], "clerk_cannot_pay")
            out = clerk.apply(conn, clerk.make_request(who="@J", act="pay", other="@J", amount=BOARD_PRICE), turn=43)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_purse(conn), PURSE + BOARD_PRICE)
            self.assertEqual(clerk.npc_purse(conn, self.ids["rosa"]), rosa - BOARD_PRICE)


class TakeFromHoldings(_ClerkCase):
    def test_valve_taken_from_the_place_that_holds_it(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.ids["here"], "brass valve", 1, 30)
            req = clerk.make_request(act="take", item={"name": "the valve"}, other="#L9", evidence="I take the valve.")
            verdict = clerk.check(conn, req)
            self.assertTrue(verdict["ok"], verdict)
            out = clerk.apply(conn, req, turn=31)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn).get("brass valve"), 1)
            self.assertEqual(clerk.holdings_of(conn, "place", self.ids["here"]), [])

    def test_take_defaults_to_the_players_place(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.ids["here"], "brass valve", 2, 30)
            out = clerk.apply(conn, clerk.make_request(act="take", item={"name": "valve"}), turn=31)
            self.assertTrue(out["ok"], out)
            self.assertEqual(clerk.holdings_of(conn, "place", self.ids["here"])[0]["qty"], 1)

    def test_take_what_the_place_does_not_hold_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            before = _state(conn)
            req = clerk.make_request(act="take", item={"name": "valve"}, other="#L9")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_not_held")

    def test_take_from_a_place_elsewhere_is_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.ids["away"], "brass valve", 1, 30)
            before = _state(conn)
            req = clerk.make_request(act="take", item={"name": "valve"}, other="#L8")
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_not_here")

    def test_take_more_than_held_is_short(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.ids["here"], "brass valve", 1, 30)
            before = _state(conn)
            req = clerk.make_request(act="take", item={"name": "valve", "qty": 2})
            self.assertUnchanged(conn, before, clerk.check(conn, req), "clerk_short")

    def test_take_from_a_person_who_holds_it(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "npc", self.ids["glen"], "water flask", 1, 30)
            out = clerk.apply(conn, clerk.make_request(act="take", item={"name": "flask"}, other="@G"), turn=31)
            self.assertTrue(out["ok"], out)
            self.assertEqual(_inventory(conn).get("water flask"), 1)


class NpcPurse(_ClerkCase):
    def test_null_purse_is_rolled_stored_and_stable(self):
        from app import clerk

        with self.connect().closing() as conn:
            row = conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids["rosa"],)).fetchone()
            self.assertIsNone(row["purse_units"])
            first = clerk.npc_purse(conn, self.ids["rosa"], seed=1234)
            stored = conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids["rosa"],)).fetchone()
            self.assertEqual(stored["purse_units"], first)
            self.assertEqual(clerk.npc_purse(conn, self.ids["rosa"], seed=1234), first)
            # A trader's band in caps at 25 per gold: 10-40 gold
            self.assertTrue(250 <= first <= 1000, first)
            # the same seed and id roll the same number without storing
            conn.execute("UPDATE npcs SET purse_units = NULL WHERE id = ?", (self.ids["rosa"],))
            peek = clerk.npc_purse(conn, self.ids["rosa"], seed=1234, store=False)
            self.assertEqual(peek, first)
            self.assertIsNone(conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids["rosa"],)).fetchone()["purse_units"])

    def test_check_does_not_store_a_purse(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.check(conn, clerk.make_request(who="@J", act="pay", other="@J", amount=1))
            row = conn.execute("SELECT purse_units FROM npcs WHERE id = ?", (self.ids["rosa"],)).fetchone()
            self.assertIsNone(row["purse_units"])

    def test_bands_by_role(self):
        from app import clerk

        self.assertEqual(clerk.purse_band("scrap trader")[0], "shop")
        self.assertEqual(clerk.purse_band("guard captain")[0], "arms")
        self.assertEqual(clerk.purse_band("beggar")[0], "poor")
        self.assertEqual(clerk.purse_band("mayor")[0], "wealthy")
        self.assertEqual(clerk.purse_band("")[0], "local")


class TheForm(unittest.TestCase):
    def test_normalises_codes_amounts_and_defaults(self):
        from app import clerk

        req = clerk.make_request(act="Buy", item={"name": " a  knife ", "code": "!i5", "qty": "2"}, other="@j", amount="30")
        self.assertEqual(req, {"who": "player", "act": "buy", "item": {"name": "a knife", "code": "I5", "qty": 2},
                               "other": "J", "amount": 30, "source": "line", "evidence": "", "offer_id": 0})
        self.assertIsNone(clerk.make_request(act="pay", amount=5)["item"])
        with self.assertRaises(ValueError):
            clerk.make_request(act="steal", item={"name": "x"})
        with self.assertRaises(ValueError):
            clerk.make_request(act="pay", amount=-1)
        with self.assertRaises(ValueError):
            clerk.make_request(act="pay", amount="a handful")


class LedgerNotes(_ClerkCase):
    def test_refusal_and_apply_are_noted_and_safe_without_a_ledger(self):
        from app import clerk, turn_ledger

        with self.connect().closing() as conn:
            # no ledger open: nothing raised
            clerk.check(conn, clerk.make_request(act="give", item={"name": "rope"}, other="@J"))
            ledger = turn_ledger.Ledger("test")
            token = turn_ledger._CURRENT.set(ledger)
            try:
                clerk.check(conn, clerk.make_request(act="give", item={"name": "rope"}, other="@J"))
                clerk.apply(conn, clerk.make_request(act="drop", item={"name": "worn boots"}), turn=1)
            finally:
                turn_ledger._CURRENT.reset(token)
            decisions = [(n["area"], n["decision"]) for n in ledger.notes]
            self.assertIn(("clerk", "clerk_not_held"), decisions)
            self.assertIn(("clerk", "clerk_applied"), decisions)
            self.assertEqual(ledger.notes[0]["request"]["item"]["name"], "rope")


class OldSaveOpens(unittest.TestCase):
    def test_a_save_without_the_table_or_column_gets_both(self):
        from app import db
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("DROP TABLE IF EXISTS holdings")
            if sqlite3.sqlite_version_info >= (3, 35, 0):
                conn.execute("ALTER TABLE npcs DROP COLUMN purse_units")
            conn.commit()
        db.init_db()
        with connect().closing() as conn:
            tables = {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}
            self.assertIn("holdings", tables)
            columns = {r["name"] for r in conn.execute("PRAGMA table_info(npcs)").fetchall()}
            self.assertIn("purse_units", columns)
            holdings = {r["name"] for r in conn.execute("PRAGMA table_info(holdings)").fetchall()}
            self.assertEqual(holdings, {"id", "owner_kind", "owner_id", "item_name", "qty", "turn"})

    def test_holdings_rides_with_the_campaign(self):
        from app import world

        self.assertIn("holdings", world.WORLD_TABLES)
        self.assertIn("holdings", world.RESTORE_ORDER)
        self.assertIn("holdings", world.AUTOINC_TABLES)


if __name__ == "__main__":
    unittest.main()
