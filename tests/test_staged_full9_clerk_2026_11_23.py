"""Items and the Clerk, from the ninth staged full run on Hermes 3 8B with AI_RPG_CLERK=on (2026-11-23,
playtest-runs/2026-11-23-full9: stage_items_r12, stage_skills_k14, stage_factions_j15, stage_map_z13,
stage_persist_q17). The lines and scenes are the recorded ones; the small asks are mocked.

1  Another's act in the player's speech is not the player's (items T14 '"You sell honest bread, Rosalind."').
2  "egg" and "eggs" are one name (items T38).
3  "a copper piece each" for three eggs is three at one copper, not the three for one (items T29).
4  Holdings from talk and scenery: "a grateful smile once they're set down" (skills T2), "take off my boots" is no
   search (skills T5), a listed thing shown only as how something looks is no find (skills T20), "2 silver for
   passing through" is no thing (factions T10), "A penny for one." after the apple held out is a price, not a gift
   (map T8), the line's own payment on the counter is no coin find (persist T4), "looking for honest work" is no
   search.
5  "Her bowl is 2 silver a serving" is an offer, and a spoken price (persist T2-T3).
7  "One measure of my finest beans is 10 silver" names the measure of beans (factions T7); "a handful of" the
   beans is part eaten and the measure is kept (factions T9).
8  The rope handed over keeps its head noun: "ragged length of coarse rope" (items T16).

Run:  cd tests && ../.venv/bin/python -m unittest test_staged_full9_clerk_2026_11_23
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full9-clerk-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

# --- The recorded lines and scenes -------------------------------------------------------------------------------

ITEMS_T14_LINE = ('I say to Rosalind Fowler @A, "You sell honest bread, Rosalind. I am glad I met you and I would like us to '
                  'be friends. Who in this market do you trust?"')
ITEMS_T29_LINE = 'I say to Rosalind Fowler @A, "How much for three eggs? Name your price for the three."'
ITEMS_T29_NARR = ('“How much for three eggs? Name your price for the three,” you ask. You approach the counter where Rosalind '
                  'Fowler [[A]] stands, wiping her hands on her apron. Her eyes narrow slightly as you ask for three eggs. '
                  '"Three eggs? You\'ll pay a copper piece each, and that\'s my final offer," she says firmly but not unkindly. '
                  '"We\'re short on supplies at the moment. I can\'t afford to let them go for less."\nRosalind picks up a '
                  'small wicker basket from beneath the counter and selects three fresh brown eggs from it, placing them '
                  'carefully in a folded scrap of cloth. She hands over the eggs and waits for your response, ready to barter '
                  'further if necessary.')
ITEMS_T16_LINE = 'I say to Venn @B, "Could you spare a length of rope, as a kindness? Hand it over and I will be grateful."'
ITEMS_T16_EVIDENCE = ("Venn [[B]] reaches into his coat and pulls out a ragged length of coarse rope, holding it out for you "
                      "to take.")
SKILLS_T2_LINE = ('"Your casks look heavy, Jocelin. Let me help." I take one end of @A\'s nearest cask and help her carry it '
                  'to where she wants it.')
SKILLS_T2_NARR = ('“Your casks look heavy, Jocelin. Let me help,” you say. She gives you a grateful smile once they\'re set '
                  'down. "A fine helper you are," she says with a laugh in her voice. "Most folks don\'t stop to lend a hand, '
                  'even when my sign\'s out."')
SKILLS_T5_LINE = "I take off my soft-soled boots and put them in my pack."
SKILLS_T20_NARR = ("You search the undergrowth beside the dirt lane for any edible berries or herbs you recognize. The heat of "
                   "the day is making the vegetation sparse, but you find a few wild onions and a handful of sour berries. "
                   "Sunlight filters through the leaves overhead, casting dappled shadows on the ground. A gentle breeze "
                   "rustles the branches and carries the distant sound of birdsong. The lane itself is worn and dusty, with "
                   "occasional hoofprints and cart wheels marking its surface. To your left, - a small cabin [[L5]] - sits "
                   "partially hidden among the trees, its weathered wooden planks bleached by years in the sun. You can hear "
                   "the faint sounds of activity coming from within.")
FACTIONS_T10_LINE = ('I turn to @C. "You have come in off the road. Did the toll wardens stop you, and what toll did they take '
                     'from you?" I ask.')
FACTIONS_T10_NARR = ('The traveler glances around, gauging the crowd before answering softly, "Aye, we got stopped south of '
                     'town. 2 silver for passing through, plus a copper tax per pack animal." They eye a nearby cart laden '
                     'with goods. "I sold some hides to make up the difference."')
MAP_T8_LINE = "I stop at the side of the road, sit down on a milestone, and rest my feet while I look over the fields."
MAP_T8_NARR = ('A child approaches you from one of those fields, a young boy maybe 6 or 7 years old. He wears simple brown '
               'homespun and carries a small basket overflowing with ripe red apples. "Apples from our orchard," he says '
               'with a shy smile, offering you a bright crimson fruit. "A penny for one."')
PERSIST_T2_LINE = ('"I accept the job @Q1, @A, and thank you kindly," I say warmly. "The River Guild and the toll wardens: which '
                   'side does this house favour?" Then I ask what a bowl of her stew costs.')
PERSIST_T2_NARR = ("The lodge is warm and inviting, with a crackling fire burning in the hearth. The air is filled with the "
                   "mouth-watering aroma of Hester's stew - thick chunks of venison, carrots, potatoes, all slowly simmered "
                   "to perfection. Hunger gnaws at your stomach. Her bowl is 2 silver a serving; it's hearty enough to stick "
                   "to your ribs and fill you up.")
PERSIST_T4_LINE = "I count two silver onto the counter. I pay @A $200 for the bowl of venison stew and take the bowl."
PERSIST_T4_NARR = ('You place two silvers on the counter. The innkeeper looks at them, then up at your face.\n\n"Hmm," she '
                   'says. "I don\'t think so. Two silvers only gets you a bowl of gruel."')
FACTIONS_T7_LINE = ('"Before I go, @A, I would buy a measure of your beans. How much do you ask for one measure?" I say.')
FACTIONS_T7_NARR = ('You pause, considering the offer. Before leaving, you decide to buy a measure of her beans.\n\nShe smiles. '
                    '"One measure of my finest beans is 10 silver pieces."')
FACTIONS_T9_LINE = "I eat a handful of the beans from the measure."
HONEST_WORK_LINE = "I walk the market looking for honest work."

PURSE = 120000
PEOPLE = [("A", "Rosalind Fowler", "baker"), ("B", "Venn", "drover"), ("C", "Traveler 1", "traveler"),
          ("D", "Child 1", "child")]


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in list(_ENV) + ["AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    from app import db, world

    db.init_db()
    world.start_playthrough({"player_name": "Maren", "player_public_name": "Maren", "start_location": "Cinderford",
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


class Answers:
    def __init__(self, default: str = "yes"):
        self.default = default
        self.phases: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.phases.append(phase)
        return self.default


def _people() -> list[dict]:
    return [{"code": code, "name": name, "id": i + 1} for i, (code, name, _role) in enumerate(PEOPLE)]


def _scene(narr: str, line: str, people=None, rows=None, kinds=("offer", "handed"), ask=None) -> list[dict]:
    from app import clerk_scene

    return clerk_scene.proposals_from_scene(
        narr, player_name="Maren", inventory_rows=rows or [], people_here=people or _people(),
        place={"id": 1, "code": "L1"}, cset=_cset(), ask=ask or Answers("Yes"), report={}, player_line=line, kinds=kinds)


def _candidates(line: str, rows=None):
    from app import clerk_read

    return clerk_read.candidates(line, people_here=_people(), inventory_rows=rows or [], cset=_cset())


# ---------------------------------------------------------------------------
# 1  Another's act inside the player's speech
# ---------------------------------------------------------------------------


class F1AnothersAct(unittest.TestCase):
    def test_items_t14_you_sell_honest_bread_is_no_sale(self):
        found = _candidates(ITEMS_T14_LINE, rows=[{"code": "I5", "name": "loaf of whole-grain sourdough", "quantity": 1}])
        self.assertFalse([c for c in found if c["act"] == "sell"], found)

    def test_the_doer_is_read_from_the_words_before_the_verb(self):
        from app import clerk_read

        self.assertEqual(clerk_read.other_doer('"you', _people()), "you")
        self.assertEqual(clerk_read.other_doer("rosalind will", _people()), "rosalind")
        self.assertIsNone(clerk_read.other_doer("i", _people()))
        self.assertIsNone(clerk_read.other_doer("then i", _people()))

    def test_the_players_own_sale_still_is(self):
        found = _candidates("I sell my loaf of sourdough to @A for 2 copper.",
                            rows=[{"code": "I5", "name": "loaf of sourdough", "quantity": 1}])
        self.assertTrue([c for c in found if c["act"] == "sell"], found)


# ---------------------------------------------------------------------------
# 2  One and many
# ---------------------------------------------------------------------------


class F2EggAndEggs(unittest.TestCase):
    def test_items_t38_egg_and_eggs_are_one_name(self):
        from app import clerk

        self.assertTrue(clerk._name_matches("egg", "eggs"))
        self.assertTrue(clerk._name_matches("eggs", "egg"))
        self.assertFalse(clerk._name_matches("egg", "loaf of bread"))


# ---------------------------------------------------------------------------
# 3 / 4 / 5 / 7  Offers and holdings from the scene
# ---------------------------------------------------------------------------


class F3EachPrice(unittest.TestCase):
    def test_items_t29_a_copper_piece_each_is_three_at_one_copper(self):
        out = [p for p in _scene(ITEMS_T29_NARR, ITEMS_T29_LINE) if p["kind"] == "offer" and p.get("unit_price")]
        self.assertTrue(out, out)
        self.assertEqual((out[0]["item"], out[0]["qty"], out[0]["unit_price"]), ("eggs", 3, 1))


class F4TalkAndScenery(unittest.TestCase):
    def test_skills_t2_a_grateful_smile_is_no_holding(self):
        out = _scene(SKILLS_T2_NARR, SKILLS_T2_LINE)
        self.assertFalse([p for p in out if "smile" in str(p.get("item"))], out)

    def test_skills_t5_taking_off_ones_boots_is_no_search(self):
        from app import clerk_scene

        self.assertFalse(clerk_scene.searched_or_took(SKILLS_T5_LINE))
        self.assertTrue(clerk_scene.searched_or_took("I take the knife from the table."))

    def test_honest_work_is_no_search(self):
        from app import clerk_scene

        self.assertFalse(clerk_scene.searched_or_took(HONEST_WORK_LINE))

    def test_skills_t20_only_what_the_search_found_is_shown_loose(self):
        from app import clerk_scene

        sents = {s[2]: s for s in clerk_scene._sentences(SKILLS_T20_NARR)}
        found = next(s for s in sents if "wild onions" in s)
        self.assertTrue(clerk_scene.shown_loose(found, "wild onions"))
        self.assertTrue(clerk_scene.shown_loose(found, "sour berries"))
        planks = next(s for s in sents if "planks" in s)
        self.assertFalse(clerk_scene.shown_loose(planks, "weathered wooden planks"))
        lane = next(s for s in sents if "hoofprints" in s)
        self.assertFalse(clerk_scene.shown_loose(lane, "hoofprints"))
        self.assertTrue(clerk_scene.shown_loose("A rusted knife lies half-buried in the mud.", "rusted knife"))

    def test_factions_t10_passing_through_is_no_thing(self):
        from app import clerk_read

        self.assertIsNone(clerk_read.thing_for("2 silver for passing through, plus a copper tax", _cset()))
        out = _scene(FACTIONS_T10_NARR, FACTIONS_T10_LINE)
        self.assertFalse([p for p in out if "passing" in str(p.get("item"))], out)

    def test_map_t8_a_penny_for_one_prices_the_apple(self):
        out = _scene(MAP_T8_NARR, MAP_T8_LINE)
        priced = [p for p in out if p["kind"] == "offer" and int(p.get("unit_price") or 0) == 1]
        self.assertTrue(priced, out)

    def test_persist_t4_the_lines_own_payment_is_no_coin_find(self):
        out = _scene(PERSIST_T4_NARR, PERSIST_T4_LINE, kinds=("find",))
        self.assertFalse([p for p in out if "silver" in str(p.get("item"))], out)


class F5PricedByIs(unittest.TestCase):
    def test_persist_t2_her_bowl_is_2_silver_a_serving_is_an_offer(self):
        from app import clerk_scene

        people = [{"code": "A", "name": "Hester Haverill", "id": 1}]
        out = [p for p in _scene(PERSIST_T2_NARR, PERSIST_T2_LINE, people=people) if p["kind"] == "offer"]
        self.assertEqual([(p["item"], p["unit_price"]) for p in out], [("bowl of stew", 200)])
        spoken = clerk_scene.spoken_prices(PERSIST_T2_NARR, _cset())
        self.assertEqual([s["units"] for s in spoken], [200])

    def test_a_thing_described_is_not_priced(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.priced_by_is("Her bowl is warm and full.", _cset()))


class F7Measure(unittest.TestCase):
    def test_factions_t7_the_offer_names_the_measure_of_beans(self):
        from app import clerk

        people = [{"code": "A", "name": "Tilda", "id": 1}]
        out = [p for p in _scene(FACTIONS_T7_NARR, FACTIONS_T7_LINE, people=people) if p["kind"] == "offer"]
        self.assertEqual(len(out), 1, out)
        self.assertIn("measure of", out[0]["item"])
        self.assertIn("beans", out[0]["item"])
        self.assertTrue(clerk._name_matches("measure of beans", out[0]["item"]))

    def test_factions_t9_a_handful_of_the_beans_keeps_the_measure(self):
        found = _candidates(FACTIONS_T9_LINE, rows=[{"code": "I4", "name": "measure of beans", "quantity": 1}])
        self.assertFalse([c for c in found if c["act"] == "consume"], found)

    def test_eating_the_whole_thing_still_uses_it_up(self):
        found = _candidates("I eat the apple.", rows=[{"code": "I4", "name": "apple", "quantity": 1}])
        self.assertTrue([c for c in found if c["act"] == "consume"], found)


# ---------------------------------------------------------------------------
# On the save
# ---------------------------------------------------------------------------


class _DbCase(unittest.TestCase):
    def setUp(self):
        from app import clerk, clerk_scene, currency, purse, trade
        from app.db import connect

        self.connect = connect
        clerk_scene.ASK_OVERRIDE[0] = Answers("Yes")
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
            conn.commit()

    def tearDown(self):
        from app import clerk_scene

        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)


class F2TakeTheEgg(_DbCase):
    def test_items_t38_the_egg_is_taken_from_the_eggs_here(self):
        from app import clerk

        with self.connect().closing() as conn:
            clerk.hold(conn, "place", self.here, "eggs", 1, 32)
            conn.commit()
            req = clerk.make_request(act="take", item={"name": "egg", "code": None, "qty": 1}, source="line",
                                     evidence="I pick the egg back up from the ground and put it in my pack.")
            verdict = clerk.check(conn, req)
        self.assertTrue(verdict.get("ok"), verdict)


class F8RopeHanded(_DbCase):
    def test_items_t16_the_rope_keeps_its_head_noun(self):
        from app import world

        names = []
        with self.connect().closing() as conn:
            names = world._clerk_hand_over_early(conn, {"_clerk": {"mode": "on", "requests": []}},
                                                 ITEMS_T16_EVIDENCE, ITEMS_T16_LINE, "player")
            conn.commit()
            held = [r[0] for r in conn.execute("SELECT name FROM inventory WHERE quantity > 0")]
        self.assertEqual(names, ["ragged length of coarse rope"], held)
        self.assertIn("ragged length of coarse rope", held)


if __name__ == "__main__":
    unittest.main()
