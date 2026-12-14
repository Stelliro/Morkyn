"""
Stell's answers of 2026-12-15 on the move prompt, strangers and help (QUESTIONS_FOR_STELL.md 30-35), and the
follow-up on the prompt during a Continue or a wait. No model runs; drafts are fakes.

1. The move prompt's words: "it needs to be more ominous ... maybe something like 'there seems to be something of
   great importance there'".
2. The journal shows a place by its name: Yes sends "#L92"; the player later reads "I walk to Old Mill".
3. Naming someone not yet met plays no turn: the engine's reply, the Discord link, no time passes
   (app/unmet_names.py). Pointing by tag or by what can be seen still plays and teaches no name.
4. A discovery is help only when someone had told the player of it ("on discovery, a search should be done to see
   if another npc had mentioned a location or such and if so, it should then be awarded").
5. Directions bought with a bribe follow the check: "irl connections made through bribery are still connections and
   can be seen as good or bad, so it actually depends on your skill check more than anything".
6. The held-move prompt goes away when a Continue or a wait is played instead of answering it ("go away").
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir and helpers)
import test_play1_move_offer as MO  # noqa: E402
import test_play1_road as R  # noqa: E402

APP_JS = ROOT / "static" / "app.js"


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


# --- 1: the move prompt's words ---------------------------------------------------------------------------------

class TheMovePromptsWords(unittest.TestCase):
    def test_the_kicker_is_ominous_and_tells_no_story(self):
        body = MO._function(APP_JS.read_text(encoding="utf-8"), "renderHeldMoveOffer")
        self.assertIn("There seems to be something of great importance there.", body)
        self.assertNotIn("The story points there", body)
        self.assertIn('data-held-move="yes"', body)
        self.assertIn('data-held-move="no"', body)
        self.assertIn("offer.label", body)


# --- 2: the journal shows a place by its name -------------------------------------------------------------------

class TheJournalShowsThePlacesName(unittest.TestCase):
    def test_shown_line_names_a_bare_place_code_and_leaves_any_other_line(self):
        from app import move_offer
        from app.db import connect

        R._road(True)
        with connect().closing() as conn:
            conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L92', 'Old Mill', 'A mill.')")
            self.assertEqual(move_offer.shown_line(conn, "#L92"), "I walk to Old Mill")
            self.assertEqual(move_offer.shown_line(conn, "[[L92]]"), "I walk to Old Mill")
            self.assertEqual(move_offer.shown_line(conn, "I head to #L92 and knock."), "I head to #L92 and knock.",
                             "a code typed in a sentence is kept as typed")
            self.assertEqual(move_offer.shown_line(conn, "#L999"), "#L999", "a code with no place is kept")
            self.assertEqual(move_offer.replay_line(conn, "I walk to Old Mill"), "#L92")
            self.assertEqual(move_offer.replay_line(conn, "I walk to Nowhere"), "I walk to Nowhere")

    def test_yes_on_a_place_on_record_is_journalled_by_name_and_still_walks_by_code(self):
        from app import world

        road, mill = MO._held_on_record()
        line = world.get_state()["move_offer"]["line"]
        self.assertEqual(line, "#L92")
        with S._census_on(), S._notes() as notes:
            S._play(line, "You leave the road and walk to the old mill, and step inside its door.")
        self.assertEqual(R._here_id(), mill, notes[-40:])
        said = S._rows("SELECT content FROM journal WHERE kind = 'player' ORDER BY id DESC LIMIT 1")[0]["content"]
        self.assertEqual(said, "I walk to Old Mill")
        self.assertEqual(world.resume_snapshot(world.get_state())["last_input"], "I walk to Old Mill")
        summary = S._rows("SELECT summary FROM turn_summaries ORDER BY id DESC LIMIT 1")[0]["summary"]
        self.assertNotIn("#L92", summary)
        self.assertFalse([n for n in notes if n[:2] == ("movement", "going_asked")], "bound with no ask")


# --- 3: naming someone not yet met ------------------------------------------------------------------------------

def _street() -> list[dict]:
    S._base_game()
    S._set_clock(8 * 60)
    with S._census_on():
        S._opening()
    return S._rows("SELECT n.*, c.given, c.family FROM npcs n JOIN cast c ON c.id = n.cast_id ORDER BY n.id")


def _check(line: str) -> dict | None:
    from app import unmet_names
    from app.db import connect

    with S._census_on(), connect().closing() as conn:
        return unmet_names.unmet_name_in_line(conn, line)


def _know(cast_id: str) -> None:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        state = census_play.load_state(conn)
        state["known"] = sorted(set(state.get("known") or []) | {cast_id})
        census_play.save_state(conn, state)
        conn.commit()


class TheMatcher(unittest.TestCase):
    def setUp(self):
        self.seated = _street()
        self.assertTrue(self.seated)
        self.one = self.seated[0]

    def test_a_seated_strangers_full_name_fires(self):
        hit = _check(f"I wave to {self.one['name']}.")
        self.assertEqual((hit or {}).get("rule"), "full_name")
        self.assertEqual(hit["cast_id"], self.one["cast_id"])

    def test_a_full_name_in_lower_case_fires_too(self):
        self.assertIsNotNone(_check(f"i wave to {self.one['name'].lower()}"))

    def test_the_given_name_alone_of_someone_in_view_fires(self):
        hit = _check(f"I ask {self.one['given']} about the road.")
        self.assertEqual((hit or {}).get("rule"), "in_view")

    def test_a_full_name_of_someone_elsewhere_fires_but_their_given_name_alone_does_not(self):
        seated_ids = [r["cast_id"] for r in self.seated]
        marks = ",".join("?" * len(seated_ids))
        away = S._rows(f"SELECT id, name, given, family FROM cast WHERE id NOT IN ({marks}) AND died_day = 0 "
                       f"AND given NOT IN (SELECT given FROM cast WHERE id IN ({marks})) "
                       f"AND family NOT IN (SELECT family FROM cast WHERE id IN ({marks})) LIMIT 1",
                       *seated_ids, *seated_ids, *seated_ids)[0]
        self.assertEqual((_check(f"I go and look for {away['name']}.") or {}).get("rule"), "full_name")
        self.assertIsNone(_check(f"I go and look for {away['given']}."))

    def test_a_known_person_does_not_fire(self):
        _know(self.one["cast_id"])
        self.assertIsNone(_check(f"I wave to {self.one['name']}."))
        self.assertIsNone(_check(f"I ask {self.one['given']} about the road."))

    def test_the_players_own_name_does_not_fire(self):
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("UPDATE player SET name = ? WHERE id = 1", (self.one["name"],))
            conn.commit()
        self.assertIsNone(_check(f"I am {self.one['name']}, a traveller."))

    def test_a_place_named_after_a_person_does_not_fire(self):
        from app.db import connect

        sign = f"{self.one['family']}'s Bakery"
        with connect().closing() as conn:
            conn.execute("INSERT INTO locations (code, name, summary) VALUES ('L977', ?, 'A bakery.')", (sign,))
            conn.commit()
        self.assertIsNone(_check(f"I walk to {sign}."))
        self.assertIsNotNone(_check(f"I wave to {self.one['family']}."), "the surname alone, not the sign, fires")

    def test_an_ordinary_word_name_fires_only_when_plainly_a_name(self):
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("UPDATE cast SET given = 'Rose', name = ? WHERE id = ?",
                         (f"Rose {self.one['family']}", self.one["cast_id"]))
            conn.execute("UPDATE npcs SET name = ? WHERE id = ?", (f"Rose {self.one['family']}", self.one["id"]))
            conn.commit()
        self.assertIsNone(_check('I say, "Look, Rose petals on the step."'), "a dictionary word in quoted speech")
        self.assertIsNone(_check("I pick a rose from the bush."))
        self.assertIsNone(_check("Rose petals lie on the step, so I step over them."))
        self.assertIsNone(_check("I admire the Rose on the sign."))
        self.assertIsNotNone(_check("I wave to Rose."))

    def test_codes_and_sight_labels_do_not_fire(self):
        self.assertIsNone(_check(f"I nod to @{self.one['code']}."))
        self.assertIsNone(_check(f"I nod to [[{self.one['code']}]]."))
        self.assertIsNone(_check("I nod to the woman by the cart."))
        self.assertIsNone(_check("I look around the street."))


class NoTurnIsPlayed(unittest.TestCase):
    def setUp(self):
        self.one = _street()[0]

    def _counts(self) -> dict:
        return {
            "turn": S._scalar("SELECT value FROM pacing WHERE key = 'turn'"),
            "snapshots": S._scalar("SELECT COUNT(*) FROM turn_snapshots"),
            "journal": S._scalar("SELECT COUNT(*) FROM journal"),
            "energy": S._scalar("SELECT energy FROM player WHERE id = 1"),
            "clock": S._rows("SELECT key, value FROM settings WHERE key LIKE '%clock%' OR key LIKE '%time%'"),
            "known": S._rows("SELECT value FROM settings WHERE key LIKE 'census%'"),
        }

    def test_a_strangers_name_plays_nothing_and_the_engine_answers(self):
        from app import unmet_names, world

        before = self._counts()
        model = mock.Mock(side_effect=AssertionError("no model call"))
        with S._census_on(), S._notes() as notes, mock.patch.dict(os.environ, S.WRITER_OFF), \
                mock.patch.object(world, "generate_turn", model):
            out = world.play_turn(f"I wave to {self.one['name']} and ask about work.")
        model.assert_not_called()
        self.assertIs(out["advanced_turn"], False)
        self.assertEqual(out["command"], "unmet_name")
        self.assertEqual(out["answer"], unmet_names.REPLY)
        self.assertIn("https://discord.gg/Nqkmc6Etfk", out["answer"])
        self.assertIn("ticket", out["answer"])
        for word in (self.one["name"], self.one["given"], self.one["family"], str(self.one["role"] or "x" * 9)):
            self.assertNotIn(word, out["answer"])
        self.assertNotIn("state", out)
        self.assertEqual(self._counts(), before, "no clock, energy, turn number, journal or rewind record")
        self.assertTrue([n for n in notes if n[:2] == ("census", "unmet_name_refused")], notes)

    def test_the_page_shows_it_as_the_out_of_character_notice(self):
        """requestTurn: advanced_turn false with an answer -> appendComposerNote (the note in the story column)."""
        text = APP_JS.read_text(encoding="utf-8")
        body = MO._function(text, "requestTurn")
        self.assertIn("payload.advanced_turn === false && payload.answer", body)
        self.assertIn("appendComposerNote(cleanText, payload.answer)", body)

    def test_pointing_by_tag_plays_normally_and_teaches_no_name(self):
        from app.main import _ShownJSON
        from app.world import get_state

        with S._census_on():
            out = S._play(f"I nod to @{self.one['code']}.")
            raw = _ShownJSON(get_state()).body.decode("utf-8")
        self.assertNotEqual(out.get("advanced_turn"), False)
        self.assertNotIn(self.one["name"], raw)

    def test_a_name_given_in_answer_to_an_asked_name_is_learned(self):
        """Census run 8's bakery: "ask the person at the counter their name" -> '"Amabilia," she says.' Writing a
        name no longer teaches it, so the answer itself must: a quoted reply that opens with the name."""
        with S._census_on():
            S._play("I ask the nearest person their name.", f'"{self.one["given"]}," comes the reply.')
            self.assertIsNone(_check(f"I thank {self.one['given']}."))
        other = _street()[0]
        # No name was asked: a quoted reply is no answer to one (a name the story writes out for someone in view is
        # told by its own rule since Stell's "yes" of 2026-12-15, tests/test_play1_answers3.py).
        from app import census_play

        self.assertFalse(census_play.name_told(f'"{other["given"]}," someone calls.', other["name"], "I look around."))

    def test_the_census_off_checks_nothing(self):
        from app import unmet_names

        with mock.patch.object(unmet_names, "check_line", side_effect=AssertionError("checked")):
            out = S._play(f"I wave to {self.one['name']}.")
        self.assertNotEqual(out.get("advanced_turn"), False)

    def test_a_road_strangers_full_name_fires_until_the_story_tells_it(self):
        from app import unmet_names
        from app.db import connect

        R._road(True)
        with S._census_on():
            R._encounter("traveler", 111774)
        row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
        with connect().closing() as conn:
            hit = unmet_names.unmet_name_in_line(conn, f"I greet {row['name']}.")
        self.assertEqual((hit or {}).get("npc_id"), int(row["id"]))
        from app import census_play

        with connect().closing() as conn:
            census_play.note_met_names_told(conn, f"I greet {row['name']}.", "The traveller nods.")
            self.assertIsNotNone(unmet_names.unmet_name_in_line(conn, f"I greet {row['name']}."),
                                 "writing the name does not teach it")
            census_play.note_met_names_told(conn, "", f'"I am {row["name"]}," she says.')
            self.assertIsNone(unmet_names.unmet_name_in_line(conn, f"I greet {row['name']}."))


# --- 4: a discovery is help only when someone had told the player ---------------------------------------------

class DiscoveryNeedsATeller(unittest.TestCase):
    def setUp(self):
        from app.db import connect
        from app.world import create_shell_npc

        self.road = R._road(True)
        with connect().closing() as conn:
            self.npc = create_shell_npc(conn, self.road, role="woodcutter")
            conn.commit()
        self.code = str(self.npc["code"])

    def _trust(self) -> int:
        return int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0)

    def _help(self, kind: str, payload: dict):
        from app import world

        with S._notes() as notes:
            rep = world._maybe_apply_event_help_reputation(kind=kind, payload=payload)
        return rep, notes

    def test_nobody_told_the_player_so_nothing_is_awarded(self):
        trust = self._trust()
        for kind in ("travel_hidden_base", "discovery", "quest_stage", "quest_portal", "quest_force", "rumor_spike"):
            rep, notes = self._help(kind, {"helper_npc_code": self.code})
            self.assertIsNone(rep, kind)
            self.assertTrue([n for n in notes if n[:2] == ("reputation", "discovery_not_help")], kind)
        self.assertEqual(self._trust(), trust)
        self.assertEqual(int(S._scalar("SELECT karma FROM player WHERE id = 1") or 0), 0)

    def test_a_direction_marked_here_by_a_teller_credits_them(self):
        from app import local_intel
        from app.db import connect
        from app.tile_world import _save_map_payload, get_map

        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            x, y = int(chart["player"]["x"]), int(chart["player"]["y"])
            local_intel.reveal_cells(chart, x, y)
            local_intel.place_marker(chart, x + 1, y, "old camp", source="direction", teller=self.code)
            _save_map_payload(chart, conn=conn)
            conn.commit()
        trust = self._trust()
        rep, notes = self._help("travel_hidden_base", {})
        self.assertIsNotNone(rep)
        self.assertEqual(self._trust(), trust + 8)
        counted = [n[2] for n in notes if n[:2] == ("reputation", "discovery_help_counted")]
        self.assertEqual(counted[-1]["teller"], self.code.upper())
        self.assertIn("map mark", counted[-1]["record"])
        # A quest beat is not credited by where it is, only by a name or a job.
        trust = self._trust()
        self.assertIsNone(self._help("quest_stage", {})[0])
        self.assertEqual(self._trust(), trust)

    def test_a_job_whose_giver_sent_the_player_here_credits_the_giver(self):
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("INSERT INTO quests (code, title, giver_npc_id, target_location_id, created_turn) "
                         "VALUES ('Q7', 'Find the old shrine', ?, ?, 0)", (int(self.npc["id"]), self.road))
            conn.commit()
        trust = self._trust()
        rep, notes = self._help("quest_portal", {"stage_id": "shrine"})
        self.assertIsNotNone(rep)
        self.assertEqual(self._trust(), trust + 8)
        record = [n[2] for n in notes if n[:2] == ("reputation", "discovery_help_counted")][-1]["record"]
        self.assertIn("Q7", record)

    def test_a_conversation_naming_the_place_credits_the_speaker(self):
        from app.db import connect

        with connect().closing() as conn:
            conn.execute("INSERT INTO conversations (turn, npc_id, topic, summary) VALUES (0, ?, 'the hills', ?)",
                         (int(self.npc["id"]), "She spoke of the Hollow Cairn up in the hills."))
            conn.commit()
        trust = self._trust()
        rep, _notes = self._help("discovery", {"place": "Hollow Cairn"})
        self.assertIsNotNone(rep)
        self.assertEqual(self._trust(), trust + 8)
        self.assertIsNone(self._help("discovery", {"place": "Sunken Bell"})[0])

    def test_someone_wary_but_not_hostile_taking_part_is_kept_as_it_was(self):
        rep, _notes = self._help("travel_hidden_base", {"wary_not_evil": True, "helper_npc_code": self.code})
        self.assertIsNotNone(rep)


# --- 5: bribed directions follow the check ----------------------------------------------------------------------

class BribedDirections(unittest.TestCase):
    def setUp(self):
        from app.db import connect
        from app.world import create_shell_npc

        S._new_db("answers2-bribe.db")
        with connect().closing() as conn:
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            self.code = str(create_shell_npc(conn, self.here, role="fence")["code"])
            conn.commit()

    def _count(self, step: str | None) -> tuple[int, dict]:
        from app import world
        from app.db import connect
        from app.local_intel import _count_direction_help

        trust = int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0)
        with connect().closing() as conn:
            area = dict(world._settings(conn).get("area_reputation") or {})
        hint = {"told": True, "teller": self.code, "reason": "bribe", "label": "black market",
                # The bribe's own roll sets the step now (Stell, 2026-12-15: "a bribe should get its own roll").
                "bribe_check": {"source": "check", "skill": "persuasion", "step": step, "margin": 0} if step else None}
        with S._notes():
            with connect().closing() as conn:
                _count_direction_help(conn, hint)
                conn.commit()
        with connect().closing() as conn:
            after = dict(world._settings(conn).get("area_reputation") or {})
        moved = {k: v - area.get(k, 0) for k, v in after.items() if v != area.get(k)}
        return int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0) - trust, moved

    def test_a_good_check_is_a_connection_made(self):
        trust, area = self._count("hard_success")
        self.assertEqual((trust, list(area.values())), (8, [3]))

    def test_the_four_steps(self):
        from app.local_intel import BRIBE_STEP_EFFECT

        trust, area = self._count("soft_success")
        self.assertEqual(trust, 4)
        self.assertEqual(list(area.values()), [1])
        trust, area = self._count("soft_failure")
        self.assertEqual((trust, area), (-2, {}), "a poor result sours it and the area gains nothing")
        trust, area = self._count("hard_failure")
        self.assertEqual((trust, area), (-5, {}))
        self.assertEqual(BRIBE_STEP_EFFECT["hard_success"], (8, 3))

    def test_the_check_on_the_hint_is_the_asks_own_d20(self):
        from app import local_intel as LI

        self.assertEqual(LI.BRIBE_GOLD, 2, "the bribe's price is not touched")
        for margin, step in ((5, "hard_success"), (0, "soft_success"), (-1, "soft_failure"), (-6, "soft_failure"),
                             (-7, "hard_failure")):
            self.assertEqual(LI.check_step(margin), step)
        for npc_id in range(1, 40):
            d20, bonus = LI.stand_in_roll(npc_id, 3, "where is the black market", 10)
            self.assertEqual(LI.stand_in_check(npc_id, 3, "where is the black market", 10),
                             d20 + bonus >= LI.STAND_IN_DC)

    def test_an_unbribed_direction_is_unchanged(self):
        from app.db import connect
        from app.local_intel import _count_direction_help

        trust = int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0)
        with connect().closing() as conn:
            _count_direction_help(conn, {"told": True, "teller": self.code, "reason": "willing"})
            conn.commit()
        self.assertEqual(int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0), trust + 8)


# --- 6: the prompt goes away on a Continue or a wait ------------------------------------------------------------

class TheOfferGoesAwayOnAnyTurn(unittest.TestCase):
    def _ended(self, notes) -> list[str]:
        return [n[2]["why"] for n in notes if n[:2] == ("movement", "held_move_offer_ended")]

    def test_a_continue_ends_it(self):
        MO._held_on_event()
        self.assertIsNotNone(MO._offer())
        with S._census_on(), S._notes() as notes:
            R._continue()
        self.assertIsNone(MO._offer())
        self.assertIn("turn_played", self._ended(notes))

    def test_a_wait_ends_it(self):
        from app import world

        MO._held_on_event()
        self.assertIsNotNone(MO._offer())
        with S._census_on(), S._notes() as notes, mock.patch.dict(os.environ, S.WRITER_OFF), \
                mock.patch.object(world, "generate_turn", side_effect=S._fake("You wait by the road.")):
            world.play_wait_turn(30)
        self.assertIsNone(MO._offer())
        self.assertIn("turn_played", self._ended(notes))

    def test_a_line_refused_before_play_leaves_it(self):
        from app import world

        MO._held_on_event()
        stranger = S._rows("SELECT name FROM cast WHERE died_day = 0 LIMIT 1")[0]["name"]
        with S._census_on():
            out = world.play_turn(f"I shout for {stranger}.")
        self.assertIs(out["advanced_turn"], False)
        self.assertIsNotNone(MO._offer())


if __name__ == "__main__":
    unittest.main()
