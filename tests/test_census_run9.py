"""
The ninth census live run (2026-12-05, Hermes 8B, forest_march map seed 4242, Thornhallow): faults U1-U6.

U1 the model made a person (row "Quentin Fowler", no cast_id) through world._upsert_npc while the player stood in
the Red Thimble; U2 the street pick never ran on "I step out onto the street ..." (the line was read as a call to
someone unseen); U3 a closed tavern's door was answered by the smith last spoken to; U4 a price asked of someone
described ("the young woman", "the tapster") read the item as "young woman how much"; U5 a name given as an answer
('"Tilda, dearie. Tilda Glover."') was cut; U6 the town block said "outside" the tavern the player was inside.
The engine decides each fact before the draft and hands it as a fact; the after-draft repair is the fallback.
No model runs: the drafts are fakes (the recorded ones where a turn is replayed).
"""
from __future__ import annotations

import ast
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


def _model_people() -> list[dict]:
    """Person rows the census did not make and the engine did not number or name: what U1 forbids."""
    out = []
    for row in S._rows("SELECT * FROM npcs WHERE COALESCE(cast_id, '') = ''"):
        numbered = int(row.get("kind_number") or 0) > 0 and str(row.get("kind") or "") \
            and str(row["name"]) == f"{row['kind']} {int(row['kind_number'])}"
        if numbered or int(row.get("outsider") or 0) == 1:
            continue
        out.append(row)
    return out


def _into_tavern(minute: int = 11 * 60 + 15) -> None:
    S._set_clock(minute)
    S._opening()
    S._set_clock(minute)
    S._play("I go into the Red Thimble tavern.", "You step into the tavern.")
    assert S._here()["plot_id"] == S.RED_THIMBLE, S._here()


def _facts(seen: dict) -> list[str]:
    from app.turn_dsl import facts_to_keep

    return facts_to_keep(seen["context"])


class InsertGuard(unittest.TestCase):
    """U1, by class: every INSERT INTO npcs in app/ asks census_play.person_row_refused first (in its own function
    or one that encloses it), so no code path can file a person the census did not make."""

    CALLERS = {
        ("world.py", "create_shell_npc"), ("world.py", "_upsert_npc"), ("world.py", "ensure_settlement_ruler"),
        ("sketches.py", "revive_named_by_player"), ("census_play.py", "seat"),
    }

    def test_every_npcs_insert_is_guarded(self):
        found: set[tuple[str, str]] = set()
        for path in sorted((ROOT / "app").glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            parents: dict[ast.AST, ast.AST] = {}
            for node in ast.walk(tree):
                for child in ast.iter_child_nodes(node):
                    parents[child] = node
            for node in ast.walk(tree):
                if not (isinstance(node, ast.Constant) and isinstance(node.value, str)
                        and node.value.lstrip().lower().startswith("insert into npcs")):
                    continue
                chain = []
                up = parents.get(node)
                while up is not None:
                    if isinstance(up, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        chain.append(up)
                    up = parents.get(up)
                self.assertTrue(chain, f"{path.name}: an INSERT INTO npcs outside any function")
                guarded = any(
                    isinstance(n, ast.Attribute) and n.attr == "person_row_refused"
                    or isinstance(n, ast.Name) and n.id == "person_row_refused"
                    for fn in chain for n in ast.walk(fn))
                self.assertTrue(guarded, f"{path.name}:{node.lineno} {chain[0].name}: INSERT INTO npcs with no "
                                         f"census_play.person_row_refused check")
                found.add((path.name, chain[-1].name))
        # The walk found the callers this fix guards (a new one is guarded by the assertion above).
        self.assertLessEqual(self.CALLERS, found, found)

    def test_the_guard_lets_in_only_census_people_numbered_rows_and_named_outsiders(self):
        from app import census_play
        from app.db import connect

        S._base_game()
        with S._census_on(), S._notes() as notes, connect().closing() as conn:
            refused = census_play.person_row_refused
            self.assertFalse(refused(conn, caller="t", name="Efa Knight", cast_id="P1"))
            self.assertFalse(refused(conn, caller="t", name="Ghoul 3", kind="Ghoul", kind_number=3))
            self.assertTrue(refused(conn, caller="t", name="Quentin Fowler"))
            self.assertTrue(refused(conn, caller="t", name="Ghoul 4", kind="Ghoul", kind_number=3))
            self.assertTrue(refused(conn, caller="t", name="Ida Moss", outsider=True), "outside minting_outsider")
            with census_play.minting_outsider():
                self.assertFalse(refused(conn, caller="t", name="Ida Moss", outsider=True))
        got = [n for n in notes if n[:2] == ("census", "model_person_refused")]
        self.assertEqual([n[2]["name"] for n in got], ["Quentin Fowler", "Ghoul 4", "Ida Moss"], got)
        with connect().closing() as conn:
            self.assertFalse(census_play.person_row_refused(conn, caller="t", name="Quentin Fowler"),
                             "switch off: never refused")


class U1ThePatron(unittest.TestCase):
    """U1: T19 in the Red Thimble at 11:22, "I turn to a patron and ask their name and trade."; the day plans had
    nobody in but the staff (census/addressed_none_here), the narrator invented "Quentin Fowler, an alchemist's
    runner" and NPC_NEW Quentin Fowler LOC L1 was filed with no cast_id by world._upsert_npc."""

    NARRATION = ("You turn to a patron and ask their name and trade. Quentin Fowler, an alchemist's runner, stands at "
                 "the bar nursing a tankard of mead.\n\n\"Quentin Fowler,\" he says with a nod. \"I run messages "
                 "between the alchemists' guildhall and our shop on Coppermarket. Keeps me busy.\"")

    def setUp(self):
        S._base_game()

    def _town_code(self) -> str:
        return str(S._rows("SELECT code FROM locations WHERE id = ?", S._settlement_id())[0]["code"])

    def test_the_recorded_turn_files_no_person_the_census_did_not_make(self):
        """The recorded T19 draft and its op played through the turn: afterwards no npcs row lacks a cast_id but an
        engine-numbered one or an outsider the engine named; the patron is the engine's outsider, handed before the
        draft as the one spoken to, and the invented name wears theirs."""
        from app import world

        with S._census_on(), S._notes() as notes:
            _into_tavern(11 * 60 + 15)
            seen: dict = {}
            S._set_clock(11 * 60 + 22)
            out = S._play("I turn to a patron and ask their name and trade.", self.NARRATION, seen,
                          npcs=[{"name": "Quentin Fowler", "race": "human", "location": self._town_code(),
                                 "role": "alchemist's runner", "attitude": "neutral"}])
        self.assertEqual(_model_people(), [], [n for n in notes if n[0] == "census"])
        self.assertFalse(S._rows("SELECT * FROM npcs WHERE name = 'Quentin Fowler'"))
        picks = [n for n in notes if n[:2] == ("census", "addressed_picked")]
        self.assertTrue(picks and picks[0][2].get("outsider"), [n for n in notes if n[0] == "census"])
        if picks:
            entry = (seen["context"].get("current_location") or {}).get("npcs")[0]
            self.assertEqual(entry["name"], picks[0][2]["person"])
            self.assertEqual(seen["context"]["conversation_turn"].get("addressed"), [entry["code"]])
            row = S._rows("SELECT * FROM npcs WHERE id = ?", int(entry["id"]))[0]
            if picks[0][2].get("outsider"):
                self.assertEqual(int(row["outsider"]), 1)
                self.assertEqual(row["pronouns"], "he", "the prose's sex, made this turn")
                self.assertEqual(row["cast_id"], "")
                self.assertEqual(row["role"], "alchemist's runner",
                                 [n for n in notes if n[0] in ("census", "npc", "name_repair")])
                text = world._narration_text_of(out) if isinstance(out, dict) else ""
                text = text or str(S._rows("SELECT content FROM journal WHERE kind = 'narration' "
                                           "ORDER BY id DESC LIMIT 1")[0]["content"])
                self.assertNotIn("Quentin Fowler", text)
                self.assertIn(row["name"].split()[0], text)
        else:
            none = [n for n in notes if n[:2] == ("census", "addressed_none_here")]
            self.assertTrue(none and none[0][2]["fact"].startswith("No patrons are here yet"), notes)

    def test_the_op_alone_is_bound_where_the_player_stands_or_named_by_the_engine(self):
        """NPC_NEW "Quentin Fowler" LOC L1 with nobody picked: the town's row has no census spot while the player is
        inside, so the proposal is bound at the player's place; in a tavern a stranger is an outsider the engine
        makes with a registry name, never the model's."""
        from app import census_play, world
        from app.db import connect

        with S._census_on():
            _into_tavern(11 * 60 + 15)
            with S._notes() as notes, connect().closing() as conn:
                census_play._reset_turn_binds()
                got = world._upsert_npc(conn, {"name": "Quentin Fowler", "role": "alchemist's runner",
                                               "location": self._town_code(), "_figure_pronouns": "he"})
                conn.commit()
        self.assertTrue([n for n in notes if n[:2] == ("census", "bound_at_player_place")], notes)
        self.assertEqual(_model_people(), [])
        self.assertFalse(S._rows("SELECT * FROM npcs WHERE name = 'Quentin Fowler'"))
        if got:
            row = S._rows("SELECT * FROM npcs WHERE id = ?", int(got))[0]
            self.assertTrue(row["cast_id"] or int(row["outsider"]) == 1, row)
            if int(row["outsider"]) == 1:
                self.assertEqual(row["pronouns"], "he")
                self.assertTrue([n for n in notes if n[:2] == ("census", "outsider_named")], notes)

    def test_an_outsider_name_comes_from_the_registry_of_the_people_here_and_is_deterministic(self):
        from app import census_play, name_registry
        from app.db import connect

        with S._census_on(), connect().closing() as conn:
            spot = census_play.spot_of(conn)
            a = census_play.outsider_name(conn, spot, "male", 4, 19, "quentin fowler")
            b = census_play.outsider_name(conn, spot, "male", 4, 19, "quentin fowler")
            reg = census_play._registry_here(conn, spot)
        self.assertTrue(a)
        self.assertEqual(a, b, "deterministic")
        given = a.split()[0]
        self.assertIn(given, name_registry.registry(reg["id"])["given"]["male"] if reg.get("given") else [given])
        self.assertFalse(S._rows("SELECT 1 FROM cast WHERE name = ?", a), "worn by nobody in the census")

    def test_a_shop_with_no_customer_hands_who_is_there_instead(self):
        """With nobody of the kind asked in a shop (no strangers there), the fact handed says who is: the staff."""
        from app import census_play
        from app.db import connect

        with S._census_on():
            S._set_clock(8 * 60 + 16)
            S._opening()
            S._set_clock(8 * 60 + 16)
            S._play("I go to the bakery and ask the person at the counter their name.", "You step inside.")
            self.assertEqual(S._here()["plot_id"], S.BAKERY)
            with connect().closing() as conn:
                spot = census_play.spot_of(conn)
                fact = census_play._none_here_fact(conn, "patron", spot, census_play._minute(conn))
        self.assertRegex(fact, r"^No patrons are here yet: only .+\.$")
        self.assertIn("Amabilia Draper", fact)


class U2TheStreetPick(unittest.TestCase):
    """U2: T7 at 08:20 outside the bakery, "I step out onto the street and ask the first person I see their name and
    trade.": conversation.resolve read "step out" as a call to someone unseen (rule "unseen"), so pick_addressed never
    ran and the narrator brought back Efa Knight, the smith already met."""

    def test_the_players_own_step_out_is_no_call_to_the_unseen(self):
        from app import conversation

        self.assertFalse(conversation._calls_unseen("i step out onto the street and ask the first person i see"))
        self.assertFalse(conversation._calls_unseen("We come out of the shop."))
        self.assertTrue(conversation._calls_unseen('"Come out!" I shout at the shadows.'))
        self.assertTrue(conversation._calls_unseen("I tell whoever is hiding to step out."))
        self.assertTrue(conversation._calls_unseen("Show yourself!"))

    def test_out_of_the_bakery_the_first_person_is_picked_on_the_street(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(8 * 60 + 5)
            S._opening()
            S._set_clock(8 * 60 + 5)
            S._play("I go to the bakery and ask the person at the counter their name.",
                    'You step into Cropper\'s Bakery. Amabilia Draper looks up. "Amabilia," she says.')
            self.assertEqual(S._here()["plot_id"], S.BAKERY)
            seen: dict = {}
            S._set_clock(8 * 60 + 20)
            S._play("I step out onto the street and ask the first person I see their name and trade.",
                    "You step out of the bakery onto the cobbles.", seen)
        conv = seen["context"]["conversation_turn"]
        self.assertNotEqual(conv.get("rule"), "unseen", conv)
        picks = [n for n in notes if n[:2] == ("census", "addressed_picked")]
        self.assertEqual(len(picks), 1, [n for n in notes if n[0] == "census"])
        self.assertEqual(picks[0][2]["kind"], "street")
        self.assertNotIn(picks[0][2]["person"], ("Amabilia Draper", "Efa Knight"))
        self.assertEqual(conv.get("rule"), "chosen")


class U3TheClosedDoor(unittest.TestCase):
    """U3: T13 at about 09:20, "I walk to the Red Thimble Tavern and ask whoever is at the door or inside their
    name.": the tavern was closed; the walk ended within the same stretch of street, so no walk-end hand-over ran,
    the line fell to the last partner and the smith "peered out" of the tavern's door."""

    def test_nobody_answers_a_shut_tavern_and_the_partner_is_not_carried_to_its_door(self):
        S._base_game()
        with S._census_on(), S._notes() as notes:
            S._set_clock(9 * 60)
            S._opening()
            S._set_clock(9 * 60)
            S._play("I walk to Hazelrigg's Forge and greet the smith.",
                    "You walk to the forge. Efa Knight looks up from her anvil.")
            efa = S._npc("Efa Knight")["code"]
            S._set_clock(9 * 60 + 10)
            S._play("I step outside and ask Efa about the street.", f"Efa Knight [[{efa}]] follows you out and nods.")
            seen: dict = {}
            S._set_clock(9 * 60 + 17)
            S._play("I walk to the Red Thimble Tavern and ask whoever is at the door or inside their name.",
                    "You approach the closed doors of the tavern.", seen)
        conv = seen["context"]["conversation_turn"]
        self.assertNotIn(efa, conv.get("addressed") or [], conv)
        self.assertNotIn(efa, conv.get("listening") or [], conv)
        none = [n for n in notes if n[:2] == ("census", "addressed_none_here")]
        picked = [n for n in notes if n[:2] == ("census", "addressed_picked")]
        self.assertFalse(picked, picked)
        self.assertTrue(none, [n for n in notes if n[0] == "census"])
        self.assertEqual(none[0][2]["kind"], "door")
        fact = none[0][2]["fact"]
        self.assertEqual(fact, "Nobody answers at the door of Red Thimble Tavern; it opens at 11:00.")
        self.assertIn(fact, _facts(seen))


class U4PriceAskedOfSomeoneDescribed(unittest.TestCase):
    """U4: T4 "I ask the young woman how much a bread roll costs." -> clerk_quote_not_asked {item: "young woman how
    much"}; T16 "I ask the tapster what a mug of ale costs." -> {item: "tapster what a mug"}; T17 "Arnulf, how much is
    a mug of ale?" worked. The one asked is never part of the thing."""

    def test_the_recorded_lines_and_a_spread_of_shapes(self):
        from app import clerk_read, currency

        cset = currency.current_set()
        for line, item in (
            ("I ask the young woman how much a bread roll costs.", "bread roll"),
            ("I ask the tapster what a mug of ale costs.", "mug of ale"),
            ("Arnulf, how much is a mug of ale?", "mug of ale"),
            ("How much for a roll?", "roll"),
            ("I ask what the ale costs", "ale"),
            ("I ask her the price of a loaf", "loaf"),
            ("I ask the man at the counter how much the boots are.", "boots"),
            ("What do you charge for a lantern?", "lantern"),
            ("A coil of rope, please. How much?", "coil of rope"),
            ("I ask Amabilia how much a bread roll costs.", "bread roll"),
        ):
            self.assertEqual(clerk_read.price_question(line, cset), item, line)
        # A room is a service, not a thing (clerk_read._NOT_A_THING): no item, and never the asker's words.
        self.assertIsNone(clerk_read.price_question("What do you charge for a room?", cset))
        self.assertIsNone(clerk_read.price_question("I ask the young woman how much.", cset))
        self.assertIsNone(clerk_read.price_question("I sell it at that price", cset))


class U5ANameGivenAsAnAnswer(unittest.TestCase):
    """U5: trace 000016 (T15 "I go into the tavern and ask the keeper their name."): name_repair/cut "Tilda" in
    '"Tilda, dearie. Tilda Glover. And who might you be?"' (reply "0")."""

    QUOTE = ('She laughs. "Tilda, dearie. Tilda Glover. And who might you be?" Her gaze is sharp as she sizes '
             'you up.')

    def test_the_answer_shapes_are_introductions(self):
        from app import name_repair as nr

        text = self.QUOTE
        start = text.index("Tilda")
        self.assertTrue(nr._answers_a_name(text, start, start + 5, ["Tilda"], False), "the given name, then the full")
        self.assertTrue(nr._answers_a_name(text, start, start + 5, ["Tilda"], True))
        other = 'He bows. "Corwin Ashe, at your service."'
        s = other.index("Corwin")
        self.assertTrue(nr._answers_a_name(other, s, s + len("Corwin Ashe"), ["Corwin", "Ashe"], False))
        plain = '"Tilda." She wipes the bar.'
        self.assertTrue(nr._answers_a_name(plain, 1, 6, ["Tilda"], True), "asked a name: the name alone")
        self.assertFalse(nr._answers_a_name(plain, 1, 6, ["Tilda"], False))
        self.assertFalse(nr._answers_a_name("Tilda walks in.", 0, 5, ["Tilda"], True), "not in a quote")
        self.assertTrue(nr._ASKS_NAME_RE.search("I go into the tavern and ask the keeper their name."))

    def test_the_recorded_sentence_is_left_for_the_binder_and_the_answer_is_proposed(self):
        from app import census_play, name_repair, world
        from app.db import connect

        S._base_game()
        with S._census_on():
            _into_tavern(11 * 60 + 5)
            with connect().closing() as conn:
                spot = census_play.spot_of(conn)
                faults = name_repair.detect(conn, self.QUOTE, handed=[],
                                            player_input="I go into the tavern and ask the keeper their name.",
                                            spot=spot)
            tilda = [f for f in faults if f["name"].startswith("Tilda")]
            for fault in tilda:
                self.assertTrue(fault["intro"], fault)
            census_play.set_turn_text(self.QUOTE, "I go into the tavern and ask the keeper their name.")
            try:
                named = world._self_named_people(self.QUOTE, ["Wren Ashcombe"])
            finally:
                census_play.set_turn_text("", "")
        self.assertIn("Tilda Glover", [p["name"] for p in named])


class U6InsideIsInside(unittest.TestCase):
    """U6: T16 inside the Red Thimble (save: inside) was handed town.at "outside Red Thimble Tavern (tavern, open)"
    beside town.inside, and the prose sat the player on a bench outside. The player's own spot comes first."""

    def test_the_town_block_says_inside(self):
        S._base_game()
        with S._census_on():
            _into_tavern(11 * 60 + 30)
            seen: dict = {}
            S._set_clock(11 * 60 + 35)
            S._play("I look around the room.", "You look around the taproom.", seen)
        contract = seen["context"].get("movement_contract") or {}
        town = contract.get("town") or seen["context"].get("town_contract") or {}
        self.assertTrue(town, list(seen["context"]))
        self.assertTrue(str(town.get("at") or "").startswith("inside "), town.get("at"))
        self.assertIn("Red Thimble", town["at"])


if __name__ == "__main__":
    unittest.main()
