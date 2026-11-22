"""The Clerk, buying and items, from the third staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-22,
playtest-runs/2026-11-22-full3, build e35dfa4: stage_factions_b, stage_magic_b, stage_map_c, stage_skills_b,
stage_persist_c, stage_items_b, stage_fighting_b). The lines and scenes are the recorded ones; the small asks are
mocked ("Yes" for the line reader, "No" for the scene reader).

Buy 1a  Factions T9 '"Five silvers."', magic T6 "Two silver for a round loaf here.", map T6 "that'll be five silver
        pieces": the seller's answer to the price the line asked was never filed. The line's price question names the
        thing (clerk_read.asked_price_thing, used by clerk_scene._line_items / _offer_candidates); "here" ends a noun
        phrase (clerk_read._STOP). A seller's quote is also filed in the price ledger (clerk_scene.file_proposals),
        so the buy after the 3-turn offer expiry still has a price (magic T10).
Buy 1b  "pay him", "the price he asked/named" with no sum (factions T10, map T7, magic T7) was dropped and only a take
        was left: the pay is the buy at that person's open priced offer (clerk_read._priced_offer_of), the take of the
        bought thing is the buy's hand-over (clerk_read._one_transaction). A seller who quoted the thing, or whose
        trade or shop it is, has it to sell (clerk.stock_plausible in propose_price), instead of "the answer is hers".
Buy 1c  A refused move's showing sentences are removed and the refusal takes their place (clerk_line.read/show);
        with the clerk on, the model's "Bought ..." journal note is not filed (world.apply_turn).
Buy 1d  A thing held out by a seller who priced something is not a 0-price gift (clerk_scene.file_proposals); a line
        stating a sum never answers a gift offer, nor an offer for another thing (clerk_read.offer_answer /
        requests_from_line). Factions T11 bought the 'weapon' for no copper.
Item 2  Items T9: "take the small loaf out of my pack" with no such row was a take from the bakery, and the previous
        turn's pack listing was filed as the bakery's holding (clerk_read.candidates, world._clerk_reconcile_take,
        clerk_scene.own_gear_sentence); map T9's "check your supplies" list was filed as finds by the road.
Item 3  Put on / wear equips (clerk.apply use, clerk._equip_worn); "set X down" is a drop (clerk_read._join_particles);
        with the clerk on, the old give reader does not run (skills T19 "put my linen shirt back on" was a give).
Item 4  Junk in filed names: a present person's name, a field label, a bare describing word (clerk.clean_item_name, at
        world._apply_inventory and clerk.hold).
Item 5  Items off: the model's item ops ("punch") are not read (world.apply_turn, items_off_reader_skipped).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full3_clerk_2026_11_22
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full3-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

FACTIONS_T9_LINE = ('"A plain blade a hand long with a wooden grip, one from the row behind you," I tell @C. "Name your '
                    'price in silver for that belt knife."')
FACTIONS_T9_NARR = ('"A plain blade a hand long with a wooden grip, one from the row behind you," you tell the smith. "Name '
                    'your price in silver for that belt knife," you say.\n\nThe smith glances at the blade and nods. "Five '
                    'silvers. It\'s got a sharp edge and no flaws."')
FACTIONS_T10_LINE = "I count out the coin @C asked for the belt knife, pay him, and take the knife from the row."
FACTIONS_T11_LINE = "I buy the knife from @C for 5 silver: I put five silver coins in his hand and take the knife."
MAGIC_T6_LINE = ('"I accept @Q1, @A. I\'ll carry your message to the River Guild and back," I tell her. "Before I go, what '
                 'would a fresh loaf cost me?"')
MAGIC_T6_NARR = ('"I accept Message to River Guild, @A. I\'ll carry your message to the River Guild and back," you tell her. '
                 '"Before I go, what would a fresh loaf cost me?" you ask.\n\nShe wipes her floury hands on her apron and '
                 'nods. "Two silver for a round loaf here. Takes a day\'s worth of dough."')
MAGIC_T7_LINE = '"Then I\'ll take one loaf," I say to @A, and I pay her the price she named and take the loaf of bread.'
MAP_T6_LINE = '"And a coil of rope, please. How much?" I ask @B.'
MAP_T6_NARR = ('"Aye, what can I do you for?" Gage says, eyeing you curiously as he picks up one of the medium-sized ropes. '
               '"This is our standard 30-foot length, good for most purposes." He holds it out to you with both hands.\n\n'
               'Gage smiles and reaches for a roll of brown paper and string. "Right then, that\'ll be five silver pieces."')
MAP_T7_LINE = "I pay @B the price he asked for the rope and take the coil of rope."
PERSIST_T3_LINE = ('"A friend then, @A, if you will have one," I say warmly. "Sell me a small pouch of your salt." I pay him '
                   '$200 for the pouch of salt and take it. "And if you have a delivery you need carried, I will carry it '
                   'for you for a fair wage."')
PERSIST_T4_LINE = ("I pick up a length of old rope lying by the roadside and keep it, then I climb the stone footing of the "
                   "bridge to look up and down the river for boats.")
PERSIST_T4_DRAFT = ("You pick up a length of old rope lying by the roadside and keep it. Climbing the stone footing of the "
                    "bridge, you look up and down the river for boats.\n\nThe road narrows as it approaches the stone arches "
                    "of Pale Bridge Footing [[L1]].")
ITEMS_T8_NARR = ("You survey your pack once more. Inside, you find:\n\n- Your soft-soled boots [[I1]]\n- Patched tunic [[I2]] "
                 "\n- Rough breeches [[I3]]\n- Small loaf from Elias Lacey [[A]]\n\nThe market bustles around you as vendors "
                 "call out their wares.")
ITEMS_T9_LINE = "I take the small loaf out of my pack and eat it."
MAP_T9_NARR = ("You stand on the King's Highway outside Stookworth [[L6]], gazing at the worn path that stretches ahead into "
               "the forest. The steady rain has dampened the earth and left a thin sheen of water across the packed dirt. "
               "You pause to check your supplies: water skin, coil of rope, and patched clothing suitable for travel or work "
               "in the fields.")
ITEMS_T16_LINE = "I pick my soft-soled boots up from the ground and put them back on."
ITEMS_T17_LINE = "I put on my soft-soled boots !I1."
SKILLS_T19_LINE = "I put my linen shirt back on."
ITEMS_T41_LINE = "I set the small belt knife !I9 down on Warin Pollard's counter and leave it there."
MAGIC_T10_JOURNAL = "Bought a bread from Alditha Moorcroft for 2 copper."

PURSE = 120000  # 12 gold
PEOPLE = [
    ("A", "Alditha Moorcroft", "baker"), ("B", "Gage", "shopkeeper"), ("C", "Man 1", "smith"),
    ("D", "Elias Lacey", "healer"), ("E", "Warin Pollard", "local"),
]


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Ashbound", "player_public_name": "Ashbound", "start_location": "Mosswake",
                             "special_ability_origin": "none", "dice_checks_enabled": False})


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


def _cset():
    from app import currency

    return currency.theme_set("coin_medieval")


def _people(*codes: str) -> list[dict]:
    return [{"code": c, "name": n, "id": i + 1} for i, (c, n, _r) in enumerate(PEOPLE) if not codes or c in codes]


def _shape(forms: list[dict]) -> list[tuple]:
    return [(f["act"], (f.get("item") or {}).get("name"), f.get("other"), f.get("amount")) for f in forms]


def _offer(oid: int, item: str, price: int, seller: str, status: str = "offered") -> dict:
    return {"id": oid, "status": status, "kind": "buy", "item_name": item, "quantity": 1, "total_price": price,
            "counter_price": 0, "seller_code": seller}


class Answers:
    def __init__(self, default: str = "yes", rules: dict[str, str] | None = None):
        self.default = default
        self.rules = dict(rules or {})
        self.phases: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.rules.get(phase, self.default)


def _draft(narration: str, ops: list[dict] | None = None, journal: list[dict] | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "inventory_changes": [dict(op) for op in ops or []],
        "journal": [dict(j) for j in journal or []],
        "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
        "turn_summary": "a beat",
        "scene_focus": "action",
        "scene_cast": {"present": [], "interacting": [], "off": []},
        "_interpreter_pending": {"config": {}},
        "_model_trace": [],
        "_model_usage": [],
    }


# ---------------------------------------------------------------------------
# Pure reads
# ---------------------------------------------------------------------------


class Buy1aTheSellersQuoteIsFiled(unittest.TestCase):
    def test_the_line_names_the_thing_it_asks_the_price_of(self):
        from app import clerk_read

        self.assertEqual(clerk_read.asked_price_thing(FACTIONS_T9_LINE, _cset()), "belt knife")
        self.assertEqual(clerk_read.asked_price_thing(MAGIC_T6_LINE, _cset()), "fresh loaf")
        self.assertEqual(clerk_read.asked_price_thing(MAP_T6_LINE, _cset()), "coil of rope")
        self.assertIsNone(clerk_read.asked_price_thing("I walk to the market and look around.", _cset()))

    def _offers(self, narration: str, line: str, codes: tuple[str, ...]) -> list[tuple]:
        from app import clerk_read, clerk_scene

        every = clerk_scene._sentences(narration)
        items = clerk_scene._line_items(line, None, None, [], _people(*codes), _cset())
        out = clerk_scene._offer_candidates(every, narration, _people(*codes), [], _cset(), items,
                                            clerk_read.amounts_in(line, _cset()), asked=clerk_scene._asked_thing(line, _cset()))
        return [(o["item"], o["unit_price"], o["owner"]["code"]) for o in out]

    def test_factions_t9_five_silvers_is_the_knifes_price(self):
        self.assertEqual(self._offers(FACTIONS_T9_NARR, FACTIONS_T9_LINE, ("C",)), [("belt knife", 500, "C")])

    def test_magic_t6_a_round_loaf_here(self):
        self.assertEqual(self._offers(MAGIC_T6_NARR, MAGIC_T6_LINE, ("A",)), [("round loaf", 200, "A")])

    def test_map_t6_thatll_be_five_silver_pieces(self):
        self.assertEqual(self._offers(MAP_T6_NARR, MAP_T6_LINE, ("B",)), [("coil of rope", 500, "B")])

    def test_a_bare_sum_with_no_price_asked_is_no_quote(self):
        narr = 'She nods. "Five silvers. It\'s a long road."'
        self.assertEqual(self._offers(narr, "I ask @A about the road.", ("A",)), [])


class Buy1bPayingTheAskedPrice(unittest.TestCase):
    def _read(self, line: str, offers: list[dict], codes: tuple[str, ...], rows: list[dict] | None = None) -> tuple:
        from app import clerk_read

        report: dict = {}
        out = clerk_read.requests_from_line(line, inventory_rows=rows or [], people_here=_people(*codes),
                                            purse_units=PURSE, cset=_cset(), ask=Answers("Yes"), report=report,
                                            open_offers=offers)
        return _shape(out), report

    def test_factions_t10_pay_him_is_the_buy_of_the_knife(self):
        shape, report = self._read(FACTIONS_T10_LINE, [_offer(1, "belt knife", 500, "C")], ("C",))
        self.assertEqual(shape, [("buy", "belt knife", "C", 500)], report)
        self.assertTrue(any("thing taken is the thing bought" in d["why"] for d in report["dropped"]), report["dropped"])

    def test_map_t7_the_price_he_asked_for_the_rope(self):
        shape, report = self._read(MAP_T7_LINE, [_offer(3, "coil of rope", 500, "B")], ("B",))
        self.assertEqual(shape, [("buy", "coil of rope", "B", 500)], report)

    def test_magic_t7_the_price_she_named(self):
        shape, report = self._read(MAGIC_T7_LINE, [_offer(4, "round loaf", 200, "A")], ("A",))
        self.assertEqual([s[:2] + s[2:] for s in shape if s[0] == "buy"], [("buy", "round loaf", "A", 200)], report)
        self.assertFalse([s for s in shape if s[0] == "take"], shape)

    def test_a_pay_with_no_sum_and_nothing_priced_builds_nothing(self):
        shape, _report = self._read("I pay @C and leave.", [_offer(5, "weapon", 0, "C")], ("C",))
        self.assertEqual(shape, [])


class Buy1dNoGiftAtAPrice(unittest.TestCase):
    def test_factions_t11_a_sum_never_answers_the_gift(self):
        from app import clerk_read

        rows = [_offer(2, "weapon", 0, "C")]
        self.assertIsNone(clerk_read.offer_answer(FACTIONS_T11_LINE, rows, _cset()))

    def test_factions_t11_the_knifes_buy_stands_alone(self):
        from app import clerk_read

        report: dict = {}
        out = clerk_read.requests_from_line(FACTIONS_T11_LINE, inventory_rows=[], people_here=_people("C"),
                                            purse_units=PURSE, cset=_cset(), ask=Answers("Yes"), report=report,
                                            open_offers=[_offer(2, "weapon", 0, "C")])
        self.assertEqual(_shape(out), [("buy", "knife", "C", 500)], report)


class Buy1cTheRefusalReplacesTheShownMove(unittest.TestCase):
    def test_persist_t4_the_take_shown_goes(self):
        from app import clerk, clerk_line

        req = clerk.make_request(act="take", item={"name": "length of old rope", "code": None, "qty": 1}, other=None,
                                 amount=None, source="line", evidence=PERSIST_T4_LINE)
        verdict = {"ok": False, "reason": clerk.NOT_HELD,
                   "facts": {"item": {"name": "length of old rope", "held": 0}, "other": {"kind": "place", "id": 1}}}
        pack = {"mode": "on", "requests": [req], "verdicts": [verdict], "cset": _cset()}
        report: dict = {}
        out = clerk_line.show(PERSIST_T4_DRAFT, pack, report)
        self.assertNotIn("and keep it", out)
        self.assertIn("Climbing the stone footing", out)
        beat = report["clerk_beats"][0]
        self.assertIn(beat["beat"], out)
        self.assertTrue(beat.get("removed"), beat)


class Item2OwnPack(unittest.TestCase):
    def test_items_t9_out_of_my_pack_with_no_row_is_no_take(self):
        from app import clerk_read

        report: dict = {}
        found = clerk_read.candidates(ITEMS_T9_LINE, inventory_rows=[], people_here=_people("D"), cset=_cset(),
                                      report=report)
        self.assertEqual([f for f in found if f["act"] == "take"], [])
        self.assertTrue(any("own pack" in d["why"] for d in report["dropped"]), report)

    def test_items_t8_the_pack_listing_is_the_players_own(self):
        from app import clerk_scene

        every = clerk_scene._sentences(ITEMS_T8_NARR)
        loaf = next(s for _a, _b, s in every if "Small loaf" in s)
        self.assertTrue(clerk_scene.own_gear_sentence(loaf, ITEMS_T8_NARR))
        self.assertFalse(clerk_scene.own_gear_sentence("A small loaf sits on the counter.", "The bakery is warm."))

    def test_map_t9_the_supplies_checked_are_no_finds(self):
        from app import clerk_scene

        report: dict = {}
        kept = clerk_scene.list_finds("water skin\npatched clothing\nearth", cset=_cset(), people=[], inventory_rows=[],
                                      report=report, narration=MAP_T9_NARR)
        self.assertEqual(kept, [], report)


class Item3WearAndSetDown(unittest.TestCase):
    ROWS = [{"code": "I1", "name": "soft-soled boots", "quantity": 1}, {"code": "I9", "name": "small belt knife", "quantity": 1},
            {"code": "I2", "name": "linen shirt", "quantity": 1}]

    def _found(self, line: str, rows: list[dict] | None = None) -> list[tuple]:
        from app import clerk_read

        return _shape(clerk_read.candidates(line, inventory_rows=self.ROWS if rows is None else rows,
                                            people_here=_people("E"), cset=_cset()))

    def test_items_t41_set_down_is_a_drop(self):
        self.assertEqual(self._found(ITEMS_T41_LINE), [("drop", "small belt knife", None, None)])

    def test_put_on_is_used(self):
        self.assertEqual(self._found(ITEMS_T17_LINE), [("use", "soft-soled boots", None, None)])
        self.assertEqual(self._found(SKILLS_T19_LINE), [("use", "linen shirt", None, None)])

    def test_items_t16_pick_up_and_put_them_back_on(self):
        rows = [r for r in self.ROWS if r["code"] != "I1"]
        self.assertEqual(self._found(ITEMS_T16_LINE, rows),
                         [("take", "soft-soled boots", None, None), ("use", "soft-soled boots", None, None)])

    def test_put_on_the_counter_is_no_wear(self):
        self.assertNotIn("use", [s[0] for s in self._found("I put the small belt knife on the counter.")])


# ---------------------------------------------------------------------------
# In the turn (on mode, a real save in a temp data dir)
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, clerk_read, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        self.ask = Answers("Yes")
        clerk_read.ASK_OVERRIDE[0] = self.ask
        self.scene_ask = Answers("No")
        clerk_scene.ASK_OVERRIDE[0] = self.scene_ask
        os.environ["AI_RPG_CLERK"] = "on"
        self.ids: dict[str, int] = {}
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "coin_medieval"})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE pacing SET value = '10' WHERE key = 'turn'")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            for code, name, role in PEOPLE:
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)",
                                   (code, self.here, name, role))
                self.ids[code] = int(cur.lastrowid)
                clerk.set_npc_purse(conn, self.ids[code], 1000)
            conn.commit()

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _give_item(self, name: str, qty: int = 1, slot: str = "") -> str:
        from app import world

        with self.connect().closing() as conn:
            world._apply_inventory(conn, [{"name": name, "quantity_delta": qty}])
            if slot:
                conn.execute("UPDATE inventory SET equipped_slot = ? WHERE name = ?", (slot, name))
            conn.commit()
            row = conn.execute("SELECT code FROM inventory WHERE name = ?", (name,)).fetchone()
            return str(row[0]) if row else ""

    def _play(self, line: str, narration: str, ops: list[dict] | None = None, journal: list[dict] | None = None) -> dict:
        from app import llm, world

        with mock.patch.object(world, "generate_turn", side_effect=lambda context, model_input: _draft(narration, ops, journal)), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _purse(self) -> int:
        from app import purse

        with self.connect().closing() as conn:
            return purse.purse_units(conn)

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _holding(self, kind: str, owner: int, name: str) -> int:
        with self.connect().closing() as conn:
            row = conn.execute("SELECT qty FROM holdings WHERE owner_kind = ? AND owner_id = ? AND item_name = ?",
                               (kind, owner, name)).fetchone()
            return int(row[0]) if row else 0


class Buy1aFiled(_DbCase):
    def test_a_quote_is_in_the_ledger_and_the_held_out_rope_is_no_gift(self):
        from app import clerk_scene, currency, trade

        proposals = [
            {"kind": "offer", "by": "price", "offer_kind": "buy", "item": "coil of rope", "qty": 1, "unit_price": 500,
             "owner": {"kind": "npc", "id": self.ids["B"], "code": "B"}},
            {"kind": "holding", "by": "handed", "item": "medium-sized ropes", "qty": 1,
             "owner": {"kind": "npc", "id": self.ids["B"], "code": "B"}},
        ]
        with self.connect().closing() as conn:
            filed = clerk_scene.file_proposals(conn, proposals, turn=10, cset=currency.active_set(conn), here_id=self.here)
            conn.commit()
            prices = [int(o["total_price"]) for o in trade.open_offers(conn, limit=20)]
            known = trade.known_price(conn, "coil of rope")
        self.assertEqual(prices, [500], filed)
        self.assertTrue(known)


class Buy1bInTheTurn(_DbCase):
    def test_magic_t10_the_buy_after_the_offer_expired_settles(self):
        from app import clerk, currency, trade

        with self.connect().closing() as conn:
            trade.record_price(conn, item_name="bread", unit_price=2, npc_id=self.ids["A"], location_id=self.here,
                               turn=7, source="quote")
            conn.commit()
            req = clerk.make_request(act="buy", item={"name": "bread", "code": None, "qty": 1}, other="A", amount=2,
                                     source="line", evidence='I pay her $2 and take the bread.')
            out = clerk.propose_price(conn, req, turn=10, cset=currency.active_set(conn), line=req["evidence"])
            conn.commit()
        self.assertEqual(out["decision"], "accepted", out)

    def test_a_shopkeeper_with_no_stock_on_record_answers_with_a_price(self):
        from app import clerk, currency

        with self.connect().closing() as conn:
            req = clerk.make_request(act="buy", item={"name": "coil of rope", "code": None, "qty": 1}, other="B",
                                     amount=1, source="line", evidence="I pay @B one copper for the coil of rope.")
            out = clerk.propose_price(conn, req, turn=10, cset=currency.active_set(conn), line=req["evidence"])
            conn.commit()
        self.assertIn(out["decision"], ("accepted", "countered", "refused", "withdrawn"), out)
        self.assertNotEqual(out["decision"], "stock_unknown")

    def test_factions_t10_in_the_turn_coin_leaves_and_the_knife_comes(self):
        from app import currency, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="belt knife", quantity=1, unit_price=500,
                                                    cset=currency.active_set(conn), seller_npc_id=self.ids["C"],
                                                    location_id=self.here, turn=10, note="price"))
            conn.commit()
        trace = self._play(FACTIONS_T10_LINE, "The smith takes your coin and passes you the belt knife.",
                           journal=[{"kind": "fact", "content": "Bought a belt knife from the smith for 5 silver."}])
        self.assertEqual(self._purse(), PURSE - 500)
        self.assertEqual(self._inventory().get("belt knife"), 1)
        self.assertEqual(len([k for k in self._inventory() if "knife" in k]), 1, self._inventory())
        self.assertTrue(self._notes(trace, "clerk_trade_note_dropped"))

    def test_magic_t10_the_models_bought_note_is_not_filed(self):
        trace = self._play('"Two coppers for the bread, as you said," I tell @A. I pay her $2 and take the bread.',
                           "You hand over 2 coppers and take the bread from Alditha Moorcroft. She smiles.",
                           journal=[{"kind": "fact", "content": MAGIC_T10_JOURNAL}])
        self.assertTrue(self._notes(trace, "clerk_trade_note_dropped"))
        with self.connect().closing() as conn:
            rows = [r[0] for r in conn.execute("SELECT content FROM journal")]
        self.assertNotIn(MAGIC_T10_JOURNAL, rows)


class Item2InTheTurn(_DbCase):
    def test_items_t9_the_pack_listing_is_never_the_bakerys(self):
        from app import clerk, world

        report: dict = {}
        req = clerk.make_request(act="take", item={"name": "small loaf", "code": None, "qty": 1}, other=None, amount=None,
                                 source="line", evidence=ITEMS_T9_LINE)
        with self.connect().closing() as conn:
            out = world._clerk_reconcile_take(conn, req, {"last_narration": ITEMS_T8_NARR}, Answers("Yes"), report,
                                              here=self.here, turn=10)
        self.assertIsNone(out)
        self.assertEqual(self._holding("place", self.here, "small loaf"), 0)


class Item3InTheTurn(_DbCase):
    def test_items_t17_put_on_equips_the_boots(self):
        code = self._give_item("soft-soled boots")
        self._play(ITEMS_T17_LINE.replace("!I1", f"!{code}"), "You pull your soft-soled boots back on.")
        with self.connect().closing() as conn:
            slot = conn.execute("SELECT equipped_slot FROM inventory WHERE code = ?", (code,)).fetchone()[0]
        self.assertTrue(slot)

    def test_skills_t19_the_shirt_put_on_is_not_given_away(self):
        self._give_item("linen shirt")
        self._play(SKILLS_T19_LINE, "It's a bit chilly this time of day.")
        self.assertEqual(self._inventory().get("linen shirt"), 1)

    def test_items_t41_the_knife_set_down_is_the_places(self):
        code = self._give_item("small belt knife")
        self._play(ITEMS_T41_LINE.replace("!I9", f"!{code}"),
                   "You set the small belt knife down on the counter and leave it there.")
        self.assertNotIn("small belt knife", self._inventory())
        self.assertEqual(self._holding("place", self.here, "small belt knife"), 1)


class Item4Names(_DbCase):
    def test_a_present_persons_name_and_a_label_are_cut_a_bare_word_refused(self):
        from app import clerk

        with self.connect().closing() as conn:
            self.assertEqual(clerk.clean_item_name(conn, "small loaf elias lacey")[0], "small loaf")
            self.assertEqual(clerk.clean_item_name(conn, "horseshoe nail warin pollard")[0], "horseshoe nail")
            self.assertEqual(clerk.clean_item_name(conn, "item's name small belt knife")[0], "small belt knife")
            self.assertEqual(clerk.clean_item_name(conn, "round")[0], "")
            self.assertEqual(clerk.clean_item_name(conn, "name tag")[0], "name tag")
            self.assertEqual(clerk.clean_item_name(conn, "round loaf")[0], "round loaf")

    def test_the_inventory_files_the_clean_name(self):
        self._give_item("small loaf elias lacey")
        self._give_item("round")
        inv = self._inventory()
        self.assertIn("small loaf", inv)
        self.assertNotIn("round", inv)


class Item5ItemsOff(_DbCase):
    def test_fighting_t8_punch_is_not_read(self):
        from app import world

        real = world._play_system_enabled
        with mock.patch.object(world, "_play_system_enabled",
                               side_effect=lambda conn, key, default=True: False if key == "items_enabled" else real(conn, key, default)):
            trace = self._play("I punch @C hard in the face.", "You punch the smith hard in the face.",
                               ops=[{"name": "punch", "quantity_delta": -1}])
        self.assertTrue(self._notes(trace, "items_off_reader_skipped"))
        self.assertFalse(self._notes(trace, "take_of_unowned_read_as_gain"))


if __name__ == "__main__":
    unittest.main()
