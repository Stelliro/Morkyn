"""
Stell's own playtest, 2026-12-14 (installed .deb, V0.11.8, census and clerk on, Hermes 3 8B): the road outside the
start town. Rows 170, 171, 172 and 179 of docs/PLAYTEST_ISSUES.md.

* 171 (T6, world event travel_ambush, no player line): the draft wrote ``player.move_to_location: ruined tower``; the
  engine minted "Ruined Tower" and stood the player there, away from the bandits. A place move on a turn the player
  did not write is held (offered), not made; a forced move stands.
* 170 (T7 "i punch the bandit"): the attack ask went to the two travellers only, said no, no dice were rolled, and the
  bandit was brought to the player's place only after the draft. An ambush's foes are engine rows at the player's place
  in an open fight before the draft (a group with no count is rolled), a foe of the open fight the line names by kind
  is the blow's target, and a foe filed elsewhere follows before the attack is decided.
* 179 (T8 Continue): the packet carried the two travellers and not the open fight. While a fight is on, its foes are
  in the people handed and the packet says the fight is on.
* 172 (T2, T3, T5): the same traveller was Freydis Thorvaldsdottir, Embla and Oddny Steinarsdottir while the row stayed
  "Traveler 1". With the census on, a traveller or a bandit met on the road is made and named by the engine before
  the scene (the numbered label is the row's handle), and a name the story invents for them is swapped for theirs.

No model runs: the drafts are fakes built from the traces' own prose.
"""
from __future__ import annotations

import contextlib
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


# The traces' own words (playtest-runs/2026-12-14-stell-play1).
T2_PROSE = ("As you stand there, contemplating your next move, a figure emerges from the swirling mists to the north. "
            "A weary yet determined woman approaches you, her eyes fixed upon your own. \"Good morrow,\" she greets, "
            "her voice carrying a hint of both weariness and hope. The stranger introduces herself as Freydis "
            "Thorvaldsdottir, en route to the town in search of fortune.")
# T6's draft (LOC_NEW "ruined tower", WALK "north"): the event's own prose walks the player off the road.
T6_PROSE = ("You have been walking for over two hours when you hear the sound of hooves on stone. A traveler in worn "
            "leather armor approaches, leading a weary horse.\n\n"
            "\"I heard word that they are hiding in a ruined tower not far from here, but I did not get a good look at "
            "it. They have been bold and ruthless.\" The traveler shifts, clearly uncomfortable with the delay.\n\n"
            "You consider the ruins. There is no telling whether bandits truly lurk there or if it was merely a warning "
            "of caution. Nonetheless, you feel compelled to investigate these ruins before they could pose a threat to "
            "travelers on this path. With a determined stride you set off towards them, leaving the road behind for "
            "now, and reach the ruined tower.")
T6_FORCED = ("The bandit's horse slams into you and the blow throws you through the gap in the wall of the ruined tower. "
             "You land hard among the fallen stones.")
T7_LINE = "i punch the bandit"
T7_PROSE = ("You punch the bandit square in the jaw, sending them staggering backwards into a heap on the ground. The blow "
            "catches you off guard as well - your fist throbs with pain and your knuckles are grazed.")
T8_PROSE = ("The first is a weary woman in worn leather armor leading a tired horse. She seems to be alone, though her "
            "posture is straight and she keeps one hand on her saddlebag.")
CONTINUE = "__continue_scene_request__: The player did not enter an action. Continue the current scene."


def _fake(narration: str, seen: dict | None = None, **extra):
    return S._fake(narration, seen, **extra)


def _road(census: bool) -> int:
    """A game the player has walked out of the start town in: the open road outside it (no census spot)."""
    from app import world
    from app.db import connect

    if census:
        S._base_game()
        with S._census_on():
            S._opening()
    else:
        S._start(f"off-{os.getpid()}-{S._COPIES[0]}.db", with_map=False, census=False)
        S._COPIES[0] += 1
        S._opening()
    with connect().closing() as conn:
        town = conn.execute("SELECT name FROM locations ORDER BY id LIMIT 1").fetchone()
        code = world._next_code(conn, "locations", "L")
        cur = conn.execute(
            "INSERT INTO locations (code, name, summary) VALUES (?, ?, ?)",
            (code, f"Outside {town['name']}", "The open road outside the town."))
        road = int(cur.lastrowid)
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (road,))
        from app import tile_world, town_grid, town_moves

        town_moves.clear_position(conn)  # off the town's grid, as at T2-T6
        chart = town_moves.world_chart(conn)
        if chart is not None:  # the map marker one cell out of town, on walkable ground
            x0, y0 = town_moves.player_cell(chart)
            for r in range(1, 12):
                cells = [(x0 + dx, y0 + dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1)]
                free = [c for c in cells if town_grid._locate(chart, *c) is None
                        and town_moves.outside_walkable(chart, *c)]
                if free:
                    chart["player"] = {**(chart.get("player") or {}), "x": free[0][0], "y": free[0][1]}
                    chart.pop("cell_index", None)
                    tile_world._save_map_payload(chart, conn)
                    break
    return road


def _encounter(kind: str, seed: int) -> dict:
    """The map step's travel result for an encounter on the road (minutes 0: nothing is spent)."""
    from app import world

    enc = {"happened": True, "kind": kind, "hostile_default": kind == "bandit_ambush",
           "wary_not_evil": kind == "traveler", "outcome_seed": seed, "participant_tier": "nameless"}
    return world.apply_map_travel_step({"minutes": 0, "terrain": "plains", "encounter": enc})


def _event(travel: dict, narration: str, seen: dict | None = None, **extra) -> dict:
    from app import world

    with mock.patch.dict(os.environ, S.WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(narration, seen, **extra)):
        return world.play_world_event_turn(travel["queued_event"], input_kind="event")


def _continue(seen: dict | None = None) -> dict:
    from app import world

    with mock.patch.dict(os.environ, S.WRITER_OFF), \
            mock.patch.object(world, "generate_turn", side_effect=_fake(T8_PROSE, seen)):
        return world.play_continue_turn()


def _here_id() -> int:
    return int(S._scalar("SELECT current_location_id FROM player WHERE id = 1") or 0)


def _bandits() -> list[dict]:
    return S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'bandit' ORDER BY kind_number")


def _board() -> dict:
    from app.db import connect
    from app.encounter_board import load_encounter

    with connect().closing() as conn:
        return load_encounter(conn)


# --------------------------------------------------------------------------- 171


class Row171AnEventTurnMovesNobody(unittest.TestCase):
    def _t6(self, census: bool, prose: str) -> tuple[int, list, dict]:
        road = _road(census)
        ctx = S._census_on() if census else contextlib.nullcontext()
        with ctx, S._notes() as notes:
            travel = _encounter("bandit_ambush", 400952)
            _event(travel, prose, player={"move_to_location": "ruined tower"},
                   locations=[{"name": "ruined tower", "summary": "Discovered location: ruined tower"}])
        return road, notes, travel

    def test_the_drafts_place_move_on_an_ambush_event_is_held_and_no_place_is_minted_to_stand_in(self):
        for census in (True, False):
            with self.subTest(census=census):
                road, notes, _travel = self._t6(census, T6_PROSE)
                self.assertEqual(_here_id(), road, "the player is still on the road with the bandits")
                held = [n[2] for n in notes if n[:2] == ("movement", "move_held_not_players_turn")]
                self.assertTrue(held and "ruined tower" in held[-1]["destination"].lower(), notes[-40:])
                standing = S._rows("SELECT l.name FROM player p JOIN locations l ON l.id = p.current_location_id")
                self.assertNotIn("ruined tower", standing[0]["name"].lower())

    def test_a_move_the_prose_shows_by_force_still_stands(self):
        road, notes, _travel = self._t6(True, T6_FORCED)
        self.assertNotEqual(_here_id(), road, "thrown through the wall: a forced move is made")
        self.assertFalse([n for n in notes if n[:2] == ("movement", "move_held_not_players_turn")])

    def test_a_continue_turns_move_is_held_too(self):
        from app import world

        from app.db import connect

        road = _road(True)
        with connect().closing() as conn:  # a place on record (the draft's move names a known place)
            conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L92', 'Old Mill', 'A mill by the road.')")
        with S._census_on(), S._notes() as notes, mock.patch.dict(os.environ, S.WRITER_OFF), \
                mock.patch.object(world, "generate_turn", side_effect=_fake(
                    "You leave the road and walk to the old mill, and step inside its door.", None,
                    player={"move_to_location": "Old Mill"},
                    locations=[{"name": "Old Mill", "summary": "A mill by the road."}])):
            world.play_continue_turn()
        self.assertEqual(_here_id(), road)
        held = {"move_held_not_players_turn", "unshown_named_move_dropped"}
        self.assertTrue([n for n in notes if n[0] == "movement" and n[1] in held], notes[-30:])

    def test_the_silent_turn_hold_reads_the_turns_kind_not_its_journal_text(self):
        """The event turn's line reaches the movement readers as its journal text ("World event [travel_ambush]:
        ..."), never the __event_request__ form; the turn's kind decides."""
        from app import world
        from app.db import connect

        road = _road(True)
        with connect().closing() as conn:
            conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L93', 'Old Mill', 'A mill.')")
            for kind, held in (("event", True), ("wait", True), ("continue", True), ("opening", True)):
                result = {"player": {"move_to_location": "Old Mill"}, "narration": "You walk to the old mill."}
                with S._notes() as notes:
                    report = world._hold_unasked_move(
                        conn, result, {"status": "repaired", "rule": "new_location"},
                        "World event [travel_ambush]: Bandits try the path.", "You walk to the old mill.",
                        silent=kind in world._SILENT_TURN_KINDS)
                self.assertEqual(report.get("rule"), "silent_turn_move", kind)
                self.assertIsNone(result["player"]["move_to_location"])
                self.assertTrue([n for n in notes if n[:2] == ("movement", "move_held_not_players_turn")])
            result = {"player": {"move_to_location": "Old Mill"}, "narration": T6_FORCED}
            report = world._hold_unasked_move(conn, result, {"status": "repaired", "rule": "new_location"},
                                              "World event [travel_ambush]: x", T6_FORCED, silent=True)
            self.assertEqual(result["player"]["move_to_location"], "Old Mill", "a forced move stands")
        self.assertTrue(road)


# --------------------------------------------------------------------------- 170


class Row170TheAmbushIsAFightBeforeTheDraft(unittest.TestCase):
    def test_the_ambush_bandits_are_rolled_rows_at_the_players_place_in_an_open_fight_before_the_draft(self):
        road = _road(True)
        seen: dict = {}
        with S._census_on(), S._notes() as notes:
            travel = _encounter("bandit_ambush", 400952)
            bandits = _bandits()
            self.assertGreaterEqual(len(bandits), 2, "'Bandits try the path': a group with no count is rolled")
            self.assertTrue(all(int(b["location_id"]) == road for b in bandits))
            self.assertTrue([n for n in notes if n[:2] == ("encounter", "ambush_count_rolled")] or bandits)
            rolls = S._rows("SELECT * FROM dice_rolls WHERE tag LIKE 'unnamed_count%'")
            self.assertTrue(rolls, "the count is in the dice audit")
            from app import world

            def generate(context, model_input):
                seen["board"] = _board()
                seen["context"] = context
                return _fake(T6_PROSE)(context, model_input)

            with mock.patch.dict(os.environ, S.WRITER_OFF), mock.patch.object(world, "generate_turn", side_effect=generate):
                world.play_world_event_turn(travel["queued_event"], input_kind="event")
        board = seen["board"]
        self.assertTrue(board.get("active"), board)
        self.assertEqual({f["code"] for f in board["foes"]}, {b["code"] for b in bandits})
        self.assertTrue([n for n in notes if n[:2] == ("encounter", "fight_opened_by_event")])

    def test_the_punch_at_the_bandit_runs_the_attack_on_a_bandit_with_dice(self):
        road = _road(True)
        with S._census_on(), S._notes() as notes:
            travel = _encounter("bandit_ambush", 400952)
            _event(travel, T6_PROSE)
            S._play(T7_LINE, T7_PROSE)
        codes = {b["code"] for b in _bandits()}
        found = [n[2] for n in notes if n[:2] == ("check", "attack_found")]
        self.assertTrue(found, [n for n in notes if n[0] == "check"])
        self.assertIn(found[-1]["target"]["code"], codes)
        self.assertFalse([n for n in notes if n[:2] == ("check", "combat_off_unmade_blow")], notes)
        self.assertEqual(_here_id(), road)

    def test_a_foe_filed_elsewhere_follows_before_the_attack_is_decided(self):
        """T7 as played: Bandit 1 [J] on the board, filed on the road (L3) while the player stood at L4."""
        from app.db import connect

        road = _road(True)
        with S._census_on(), S._notes() as notes:
            travel = _encounter("bandit_ambush", 400952)
            _event(travel, T6_PROSE)
            with connect().closing() as conn:
                cur = conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L91', 'Ruined Tower', '')")
                tower = int(cur.lastrowid)
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (tower,))
            S._play(T7_LINE, T7_PROSE)
        followed = [n[2] for n in notes if n[:2] == ("encounter", "foe_followed_here_before_attack")]
        self.assertTrue(followed, notes[-40:])
        found = [n[2] for n in notes if n[:2] == ("check", "attack_found")]
        self.assertTrue(found and found[-1]["target"]["code"] in {b["code"] for b in _bandits()}, notes[-40:])
        first = [i for i, n in enumerate(notes) if n[:2] == ("encounter", "foe_followed_here_before_attack")][0]
        attack = [i for i, n in enumerate(notes) if n[:2] == ("check", "attack_found")][0]
        self.assertLess(first, attack, "the foe is here before the attack is decided")
        self.assertNotEqual(road, tower)

    def test_the_fight_foe_reader_never_takes_a_bystander_of_the_same_kind(self):
        from app import attack_intent

        ctx = {"active_encounter": {"active": True, "foes": [{"code": "J"}]},
               "current_location": {"id": 3, "npcs": [
                   {"code": "J", "name": "Bandit 1", "kind": "Bandit", "kind_number": 1, "role": "bandit", "location_id": 3},
                   {"code": "K", "name": "Traveler 2", "kind": "Traveler", "kind_number": 2, "role": "traveler",
                    "location_id": 3}]}}
        self.assertEqual(attack_intent.fight_foe_by_kind(T7_LINE, [], ctx)["code"], "J")
        self.assertIsNone(attack_intent.fight_foe_by_kind("i punch the traveler", [], ctx))
        ctx["current_location"]["npcs"].append(
            {"code": "M", "name": "Bandit 2", "kind": "Bandit", "kind_number": 2, "role": "bandit", "location_id": 3})
        self.assertIsNone(attack_intent.fight_foe_by_kind(T7_LINE, [], ctx), "a bandit not in the fight: the asks decide")
        ctx["active_encounter"]["active"] = False
        self.assertIsNone(attack_intent.fight_foe_by_kind(T7_LINE, [], ctx))


# --------------------------------------------------------------------------- 179


class Row179TheContinueTurnKnowsTheFight(unittest.TestCase):
    def test_the_continue_packet_hands_the_open_fights_foes_and_says_the_fight_is_on(self):
        from app import prompts

        _road(True)
        seen: dict = {}
        with S._census_on():
            travel = _encounter("bandit_ambush", 400952)
            _event(travel, T6_PROSE)
            _continue(seen)
        world_view = prompts._visible_world(seen["context"], CONTINUE)
        fight = (world_view.get("mechanics_context") or {}).get("fight_open")
        codes = {b["code"] for b in _bandits()}
        self.assertTrue(fight and fight.get("on"), world_view.get("mechanics_context"))
        self.assertEqual({f["code"] for f in fight["foes"]}, codes)
        handed = {p["code"] for p in (world_view.get("current_location") or {}).get("people") or []}
        self.assertTrue(codes <= handed, handed)

    def test_census_off_a_nameless_foe_of_the_open_fight_is_handed_as_someone_here(self):
        from app import prompts

        _road(False)
        seen: dict = {}
        travel = _encounter("bandit_ambush", 400952)
        _event(travel, T6_PROSE)
        _continue(seen)
        world_view = prompts._visible_world(seen["context"], CONTINUE)
        codes = {b["code"] for b in S._rows("SELECT code FROM npcs WHERE role = 'bandit'")}
        self.assertTrue(codes)
        fight = (world_view.get("mechanics_context") or {}).get("fight_open") or {}
        self.assertEqual({f["code"] for f in fight.get("foes") or []}, codes)
        handed = {p["code"] for p in (world_view.get("current_location") or {}).get("people") or []}
        self.assertTrue(codes <= handed, handed)

    def test_no_fight_no_fact(self):
        from app import world

        self.assertIsNone(world._open_fight_view({"active_encounter": {"active": False, "foes": [{"code": "J"}]}}))


# --------------------------------------------------------------------------- 172


class Row172TheRoadsTravellerKeepsOneName(unittest.TestCase):
    def test_the_traveller_is_named_by_the_engine_and_the_storys_name_is_swapped_for_theirs(self):
        road = _road(True)
        with S._census_on(), S._notes() as notes:
            travel = _encounter("traveler", 111774)
            row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
            self.assertEqual(int(row["outsider"]), 1)
            self.assertEqual(int(row["location_id"]), road)
            self.assertNotRegex(row["name"], r"^Traveler \d+$", "the handle is no name")
            self.assertGreater(int(row["kind_number"]), 0, "the numbered label stays as the handle")
            _event(travel, T2_PROSE, npcs=[{"name": "Freydis Thorvaldsdottir", "role": "traveler", "race": "human",
                                            "location": f"[[{S._here()['code']}]]", "attitude": "neutral",
                                            "summary": ""}])
        prose = S._rows("SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT 1")[0]["content"]
        self.assertNotIn("Freydis Thorvaldsdottir", prose)
        self.assertIn(row["name"], prose)
        after = S._rows("SELECT * FROM npcs WHERE id = ?", row["id"])[0]
        self.assertEqual(after["name"], row["name"])
        self.assertFalse(S._rows("SELECT * FROM npcs WHERE name LIKE 'Freydis%'"))
        self.assertTrue([n for n in notes if n[:2] == ("census", "figure_bound") and n[2].get("rule") == "met_outsider"])
        # The story told her name: the player knows it now.
        from app.census_play import KNOWN_OUTSIDERS_KEY, load_state
        from app.db import connect

        with connect().closing() as conn:
            self.assertIn(str(row["id"]), load_state(conn).get(KNOWN_OUTSIDERS_KEY) or [])

    def test_a_name_the_story_gives_later_is_the_same_traveller(self):
        """T3 'I'm Embla' (a figure the prose names) and T5 NPC_NEW 'Oddny Steinarsdottir' ROLE traveler."""
        from app import census_play, world
        from app.db import connect

        road = _road(True)
        with S._census_on():
            _encounter("traveler", 111774)
            row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
            # The story follows the engine's row (handed before the draft): the same sex as theirs.
            she = str(row["pronouns"] or "").lower().startswith("she")
            with connect().closing() as conn:
                shell = world.create_shell_npc(conn, road, presence="event_worthy", role="traveler", name="Embla",
                                               sex="female" if she else "male")
                self.assertEqual(int(shell["id"]), int(row["id"]))
                npc = {"name": "Oddny Steinarsdottir", "role": "traveler", "pronouns": "she" if she else "he"}
                got = world._census_bind_proposal(conn, npc, "Oddny Steinarsdottir", "traveler", road, "friendly",
                                                  "", {}, {}, 0, "")
                self.assertEqual(int(got), int(row["id"]))
            pairs = census_play.bound_this_turn()
            census_play._flush_report()
        self.assertIn(("Embla", row["name"]), pairs)
        self.assertIn(("Oddny Steinarsdottir", row["name"]), pairs)
        self.assertEqual(len(S._rows("SELECT * FROM npcs WHERE location_id = ?", road)), 1, "nobody else is made")

    def test_the_bandits_have_names_the_player_has_not_heard(self):
        _road(True)
        seen: dict = {}
        with S._census_on():
            travel = _encounter("bandit_ambush", 400952)
            _event(travel, T6_PROSE)
            _continue(seen)
        bandits = _bandits()
        self.assertTrue(bandits)
        for b in bandits:
            self.assertNotRegex(b["name"], r"^Bandit \d+$")
            self.assertEqual(b["attitude"], "hostile")
        handed = {p["code"]: p for p in S._handed(seen)}
        for b in bandits:
            self.assertIs(handed[b["code"]].get("name_known"), False, handed[b["code"]])

    def test_census_off_the_road_encounter_is_made_as_before(self):
        """Shared code (world.apply_map_travel_step, create_shell_npc): with the switch off, the traveller is the
        drawn-name shell it always was, with no handle and no outsider flag."""
        _road(False)
        _encounter("traveler", 111774)
        rows = S._rows("SELECT * FROM npcs WHERE role = 'traveler'")
        self.assertEqual(len(rows), 1)
        self.assertEqual(int(rows[0]["outsider"] or 0), 0)
        self.assertEqual(int(rows[0]["kind_number"] or 0), 0)
        self.assertEqual(rows[0]["attitude"], "wary")


if __name__ == "__main__":
    unittest.main()
