"""The Clerk, items and money, from the fourth staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-22,
playtest-runs/2026-11-22-full4: stage_items_c, stage_skills_c, stage_magic_c, stage_map_d, stage_factions_d). The
lines and scenes are the recorded ones; the small asks are mocked.

F1  Item ops outside the clerk: with the clerk on, a gain or loss of a thing that no act the clerk settled backs was
    applied (items T9 birdseed on a price question, skills T17 the shirt to 0, magic T11 a countered tankard, magic
    T12 keys picked up for the player). world._drop_item_moves_no_clerk_act, the item mirror of
    clerk_loss_not_settled for coin.
F2  A hand-over the player asked for (items T28 twine): "looks at you warily, then ... hands it over" read "you" as
    the subject (clerk_scene._player_is_subject), and the asked-for gift is taken (world._clerk_accept_asked_gift).
F3  A drop of a thing never held built no form, so nothing refused it (items T31, T43): clerk_read.candidates.
F4  Quotes: "What do I owe you" asks the price (magic T9); "a fair price" names no thing (items T34); the scene's
    offers are read after its people are filed (world._clerk_scene_read kinds / people_after; map T5, factions T9).
F5  One purchase, two waterskins (map T6 / T15): a line's take from a person or of the thing bought is no find
    lying here (clerk_scene._find_candidates); "take ... at your price" before the pay is the buy's
    (clerk_read._one_transaction).
F6  "buckle the fine blade onto my belt and wear it": "it" is the held thing the line named (factions T11).
F7  A job's package the giver hands over is theirs on the records (world._clerk_job_item_of; factions T6).
F8  Junk names: 'solid' (a left hook), 'hooded rider', 'sharp angles', 'gift' (the player's line told back), offer
    'fair', 'bit of string wymarc'.

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full4_clerk_2026_11_23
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full4-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

ITEMS_T9_LINE = 'I say to Tobin Hollis @A, "I would like to buy a small sack of birdseed from you. What is your price?"'
ITEMS_T9_NARR = ("Tobin Hollis [[A]] stands behind his counter, hands busy sorting through small sacks of birdseed.\n\n"
                 '"I would like to buy a small sack of birdseed from you. What is your price?"')
ITEMS_T9_OP = {"name": "birdseed", "description": "", "item_type": "misc", "quantity_delta": 1}
ITEMS_T34_LINE = ('I say to Tobin Hollis @A, "I would like to buy that small pouch from you. Would 3 silver be a fair '
                  'price?"')
SKILLS_T17_LINE = ("I sit on a log and mend the torn seam of my linen shirt, stitching it carefully with a thorn and a "
                   "thread pulled from the hem.")
ITEMS_T28_LINE = ('I say to Wymarc Sallow @C, "I am sorry for the trouble just now. Could you spare me a bit of string to '
                  'carry for luck?"')
ITEMS_T28_NARR = ('You approach Wymarc Sallow [[C]], a passerby with a suspicious glower. "I am sorry for the trouble just '
                  'now. Could you spare me a bit of string to carry for luck?" you say, extending your hand out to her. '
                  'The market bustles around you in the crisp morning air as you make this request.\n\n'
                  'Wymarc looks at you warily, then fishes out a length of twine from her pocket and hands it over with a '
                  'grunt. "Keep your luck to yourself." She turns away without another word.')
ITEMS_T29_LINE = "I take the bit of string Wymarc Sallow @C hands me and put it in my pack."
ITEMS_T31_LINE = "I drop the bit of string on the ground."
ITEMS_T43_LINE = "I drop a gold ring on the ground."
MAGIC_T9_LINE = '"A mug of your ale, @A. What do I owe you for it?" I ask, reaching for my purse.'
MAP_T6_LINE = "I pay @G the six silver he asked for the waterskin and take the waterskin."
MAP_T6_NARR = ('You pay Gage the six silver for the waterskin and he hands it to you. With a satisfied nod, Gage pockets '
               'your coins. "Fine. Paid in full," he confirms.\n\nTaking your waterskin. The sun is climbing over the roofs '
               'opposite.')
MAP_T15_LINE = '"I\'ll take the waterskin at your price, two gold." I pay @G two gold for the waterskin.'
MAP_T17_LINE = ('I turn to @A and say, "It\'s me again, Marge. The east road was rough, a bandit tried to rob me. Thank you '
                'for your welcome this morning, it meant a lot. Here, a gift for your kindness." I give @A one waterskin.')
MAP_T17_NARR = ('"Your welcome this morning meant a great deal to me, Marge. Here, a gift for your kindness." You handed '
                'her the waterskin. Marge [[A]] took the waterskin and held it appreciatively.')
FACTIONS_T6_LINE = ('"I\'ll carry it now. Hand me the package for Gilchrist\'s Lodge, @A," I say, and I take the package '
                    'from her.')
FACTIONS_T9_LINE = '"Is there a belt knife for sale here? What do you ask for one?" I ask the keeper of the lodge.'
FACTIONS_T9_NARR = ('You approach the lodge keeper, a gruff-looking man with a thick beard and a fur-lined cloak. He looks up '
                    'from the ledger he\'s writing in as you speak.\n\n"Is there a belt knife for sale here?" you ask. "What '
                    'do you ask for one?"\n\nThe keeper frowns. "A fine blade runs 12 silver pieces," he replies gruffly.')
FACTIONS_T11_LINE = "I buckle the fine blade onto my belt and wear it at my hip."
SKILLS_T6_NARR = ('The rider reined in just past you, eyes sweeping the road behind and to either side before settling on '
                  'you. They pull back their hood, revealing a woman\'s face with sharp angles and piercing grey eyes.')

PURSE = 120000  # 12 gold
PEOPLE = [
    ("A", "Tobin Hollis", "familiar-keeper"), ("B", "Hawise", "herbalist"), ("C", "Wymarc Sallow", "passerby"),
    ("G", "Gage", "shopkeeper"),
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


class Answers:
    def __init__(self, default: str = "yes", rules: dict[str, str] | None = None):
        self.default = default
        self.rules = dict(rules or {})
        self.phases: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.rules.get(phase, self.default)


def _draft(narration: str, ops: list[dict] | None = None) -> dict:
    return {
        "scene_plan": {"goal": "act", "focus_points": []},
        "narration_segments": [{"label": "scene", "text": narration}],
        "narration": narration,
        "player": {},
        "inventory_changes": [dict(op) for op in ops or []],
        "journal": [],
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


class F1NoItemMoveWithoutAClerkAct(unittest.TestCase):
    def _drop(self, changes, pack=None, line=""):
        from app import turn_ledger, world

        with mock.patch.object(turn_ledger, "note") as note:
            kept = world._drop_item_moves_no_clerk_act([dict(c) for c in changes], pack or {"mode": "on"}, line)
        return kept, [c.kwargs.get("item") for c in note.call_args_list if c.args[1:2] == ("clerk_item_not_settled",)]

    def test_items_t9_a_price_question_adds_no_birdseed(self):
        kept, noted = self._drop([ITEMS_T9_OP], line=ITEMS_T9_LINE)
        self.assertEqual(kept, [])
        self.assertEqual(noted, ["birdseed"])

    def test_skills_t17_mending_takes_no_shirt_away(self):
        kept, noted = self._drop([{"name": "linen shirt", "quantity_delta": -1}], line=SKILLS_T17_LINE)
        self.assertEqual(kept, [])
        self.assertEqual(noted, ["linen shirt"])

    def test_the_clerks_own_coin_and_settled_items_stand(self):
        pack = {"mode": "on", "applied": [{"act": "buy", "inventory": [{"name": "small sack of birdseed", "quantity_delta": 1}]}]}
        changes = [{"name": "birdseed", "quantity_delta": 1}, {"name": "rope", "quantity_delta": 1, "source": "clerk"},
                   {"name": "silver", "quantity_delta": -3}]
        kept, noted = self._drop(changes, pack, ITEMS_T9_LINE)
        self.assertEqual([c["name"] for c in kept], ["birdseed", "rope", "silver"])
        self.assertEqual(noted, [])

    def test_a_thing_the_line_makes_stands(self):
        kept, _noted = self._drop([{"name": "whittled spear", "quantity_delta": 1}], line="I whittle a spear from the ash branch.")
        self.assertEqual(len(kept), 1)


class F2AHandOverTheLineAskedFor(unittest.TestCase):
    def test_items_t28_looks_at_you_then_hands_it_over(self):
        from app import clerk_scene

        every = clerk_scene._sentences(ITEMS_T28_NARR)
        found = clerk_scene._handed_candidates(every, ITEMS_T28_NARR, _people(), [], _cset())
        self.assertEqual([(c["item"], c["owner"]["code"]) for c in found], [("length of twine", "C")])

    def test_the_players_own_hand_over_is_still_theirs(self):
        from app import clerk_scene

        self.assertTrue(clerk_scene._player_is_subject("You smile and ", _people()))
        self.assertTrue(clerk_scene._player_is_subject("Then you ", _people()))
        self.assertFalse(clerk_scene._player_is_subject("Wymarc looks at you warily, then ", _people()))
        self.assertFalse(clerk_scene._player_is_subject("You nod, and she ", _people()))


class F3DropOfAThingNeverHeld(unittest.TestCase):
    def test_items_t31_and_t43_build_a_drop_the_clerk_refuses(self):
        from app import clerk_read

        self.assertEqual(_shape(clerk_read.candidates(ITEMS_T31_LINE, inventory_rows=[], people_here=_people(), cset=_cset())),
                         [("drop", "bit of string", None, None)])
        self.assertEqual(_shape(clerk_read.candidates(ITEMS_T43_LINE, inventory_rows=[], people_here=_people(), cset=_cset())),
                         [("drop", "gold ring", None, None)])

    def test_a_coin_word_alone_is_still_a_sum(self):
        from app import clerk_read

        self.assertFalse(clerk_read._is_thing("gold", _cset()))
        self.assertFalse(clerk_read._is_thing("gold coins", _cset()))
        self.assertTrue(clerk_read._is_thing("gold ring", _cset()))


class F4Quotes(unittest.TestCase):
    def test_magic_t9_what_do_i_owe_you_asks_the_price(self):
        from app import clerk_read

        self.assertEqual(clerk_read.asked_price_thing(MAGIC_T9_LINE, _cset()), "mug of your ale")

    def test_items_t34_a_fair_price_is_no_thing(self):
        from app import clerk_read

        self.assertEqual(clerk_read.asked_price_thing(ITEMS_T34_LINE, _cset()), "small pouch")


class F5OnePurchaseOneWaterskin(unittest.TestCase):
    def test_map_t15_take_at_your_price_is_the_buy(self):
        from app import clerk_read

        found = clerk_read.candidates(MAP_T15_LINE, inventory_rows=[], people_here=_people(), cset=_cset())
        report: dict = {}
        self.assertEqual([(f["act"], f["item"]["name"]) for f in clerk_read._one_transaction(found, report)],
                         [("buy", "waterskin")])

    def test_a_take_before_the_buy_with_no_price_still_stands(self):
        from app import clerk_read

        found = clerk_read.candidates("I take the board and pay @G two gold for the board.", inventory_rows=[],
                                      people_here=_people(), cset=_cset())
        acts = [f["act"] for f in clerk_read._one_transaction(found, {})]
        self.assertIn("take", acts)

    def test_map_t6_the_waterskin_bought_is_no_find_lying_here(self):
        from app import clerk_scene

        every = clerk_scene._sentences(MAP_T6_NARR)
        found = clerk_scene._find_candidates(every, MAP_T6_NARR, _people(), [], _cset(), {"id": 1, "code": "L1", "name": "Shop"},
                                             MAP_T6_LINE)
        self.assertEqual([c["item"] for c in found if c.get("kind") == "holding"], [])


class F6WearIt(unittest.TestCase):
    def test_factions_t11_wear_it_is_the_blade(self):
        from app import clerk_read

        rows = [{"name": "fine blade", "code": "I5", "quantity": 1}]
        forms = clerk_read.candidates(FACTIONS_T11_LINE, inventory_rows=rows, people_here=_people(), cset=_cset())
        self.assertEqual([(f["act"], f["item"]["name"]) for f in forms], [("use", "fine blade")])


class F8JunkNames(unittest.TestCase):
    def test_a_left_hook_is_no_find(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene._FIND_BEFORE_RE.search("You land a solid left hook on his jaw."))
        self.assertIsNotNone(clerk_scene._FIND_BEFORE_RE.search("A pack left behind by the road."))

    def test_skills_t6_a_rider_and_a_face_are_no_finds(self):
        from app import clerk_scene

        report: dict = {}
        kept = clerk_scene.list_finds("bronze coin\nhooded rider\nsharp angles\npiercing grey eyes", cset=_cset(),
                                      people=[], inventory_rows=[], report=report, narration=SKILLS_T6_NARR)
        names = [n for n, _q in kept]
        self.assertNotIn("hooded rider", names)
        self.assertNotIn("sharp angles", names)

    def test_map_t17_the_players_line_told_back_files_no_gift(self):
        from app import clerk_scene

        self.assertTrue(clerk_scene._echoes_line('"Here, a gift for your kindness." You handed her the waterskin.',
                                                 MAP_T17_LINE))
        self.assertFalse(clerk_scene._echoes_line('"A small sack of birdseed costs two silver, friend."', ITEMS_T9_LINE))
        report: dict = {}
        out = clerk_scene.proposals_from_scene(MAP_T17_NARR, player_name="Ashbound", player_line=MAP_T17_LINE,
                                               people_here=_people("A"), inventory_rows=[],
                                               place={"id": 1, "code": "L1", "name": "Lodge"}, cset=_cset(),
                                               ask=Answers("Yes"), report=report)
        self.assertNotIn("gift", [p.get("item") for p in out])

    def test_items_t29_the_thing_ends_at_the_persons_name(self):
        from app import clerk_read

        self.assertEqual(clerk_read.noun_after(" the bit of string Wymarc Sallow @C hands me", _cset(), _people()),
                         ("bit of string", 1))


# ---------------------------------------------------------------------------
# On the save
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
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts", "journal",
                          "quests"):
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

    def _play(self, line: str, narration: str, ops: list[dict] | None = None) -> dict:
        from app import llm, world

        with mock.patch.object(world, "generate_turn", side_effect=lambda context, model_input: _draft(narration, ops)), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    def _inventory(self) -> dict[str, int]:
        with self.connect().closing() as conn:
            return {r["name"]: int(r["quantity"]) for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}


class F1InTheTurn(_DbCase):
    def test_items_t9_the_birdseed_op_is_not_applied(self):
        trace = self._play(ITEMS_T9_LINE, ITEMS_T9_NARR, ops=[ITEMS_T9_OP])
        self.assertNotIn("birdseed", self._inventory())
        self.assertTrue(self._notes(trace, "clerk_item_not_settled"))


class F2InTheTurn(_DbCase):
    def test_items_t28_the_twine_asked_for_is_taken(self):
        self.scene_ask.default = "Yes"
        trace = self._play(ITEMS_T28_LINE, ITEMS_T28_NARR)
        self.assertEqual(self._inventory().get("length of twine"), 1, self._notes(trace, "clerk_scene_filed"))
        # Decided before the item readers since staged-full6 (world._clerk_hand_over_early); the late gift accept stays
        # for people filed this turn.
        self.assertTrue(self._notes(trace, "clerk_gift_accepted") or self._notes(trace, "clerk_hand_over_taken"))

    def test_a_hand_over_nobody_asked_for_is_only_filed(self):
        self.scene_ask.default = "Yes"
        self._play("I wave to @C.", ITEMS_T28_NARR)
        self.assertNotIn("length of twine", self._inventory())


class F3InTheTurn(_DbCase):
    def test_items_t43_the_drop_of_a_ring_never_held_is_refused(self):
        trace = self._play(ITEMS_T43_LINE, "You drop the gold ring on the ground. It glints in the mud.")
        verdicts = [v.get("reason") for n in self._notes(trace, "clerk_on") for v in n.get("verdicts") or []]
        self.assertIn("clerk_not_held", verdicts)


class F4LateRead(_DbCase):
    def test_factions_t9_the_keeper_filed_this_turn_gets_the_quote(self):
        from app import trade, world

        self.scene_ask.default = "Yes"
        with self.connect().closing() as conn:
            before =int(conn.execute("SELECT MAX(id) FROM npcs").fetchone()[0])
            early = world._clerk_scene_read(conn, {}, FACTIONS_T9_NARR, FACTIONS_T9_LINE, "player", kinds=("find",))
            self.assertEqual(trade.open_offers(conn, limit=10), [])
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('K', ?, 'Keeper 1', 'lodge keeper')",
                               (self.here,))
            keeper = int(cur.lastrowid)
            conn.commit()
            world._clerk_scene_read(conn, {}, FACTIONS_T9_NARR, FACTIONS_T9_LINE, "player", kinds=("offer", "handed"),
                                    place_id=int((early or {}).get("place_id") or self.here), people_after=before)
            offers = [(o["item_name"], int(o["seller_npc_id"] or 0), int(o["total_price"])) for o in trade.open_offers(conn, limit=10)]
        self.assertEqual(offers, [("fine blade", keeper, 1200)])


class F7JobItem(_DbCase):
    def test_factions_t6_the_package_of_the_job_she_gave_is_hers(self):
        from app import clerk, world

        with self.connect().closing() as conn:
            conn.execute("INSERT INTO quests (code, title, description, status, created_turn, notes) VALUES "
                         "('Q1', 'Package Delivery', 'deliver a package across town', 'active', 4, '')")
            conn.execute("INSERT INTO journal (turn, kind, content) VALUES "
                         "(4, 'player', '\"What task do you need done today, @B, and what will you pay for it?\" I ask.')")
            conn.commit()
            req = clerk.make_request(act="take", item={"name": "package", "code": None, "qty": 1}, other="B", amount=None,
                                     source="line", evidence=FACTIONS_T6_LINE)
            got = world._clerk_reconcile_take(conn, req, {}, None, {}, here=self.here, turn=10)
            verdict = clerk.check(conn, req)
            other = world._clerk_reconcile_take(conn, {**req, "other": "C"}, {}, None, {}, here=self.here, turn=10)
        self.assertEqual((got or {}).get("item"), "package")
        self.assertTrue(verdict["ok"], verdict)
        self.assertIsNone(other)


if __name__ == "__main__":
    unittest.main()
