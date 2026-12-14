"""
Stell's answers of 2026-12-15 to two follow-up questions. No model runs; drafts are fakes.

A. "Should a bribe be possible after a passed roll too, or should a bribe get a roll of its own?": "a bribe should
   get its own roll." The effect numbers: "keep." A direction bought with a bribe makes a connection good or bad by
   the bribe's own roll (the player's persuasion check, app/local_intel.py prepare_bribe_roll), not the ask's.
B. "Should a name the story wrote out count as told?": "yes". The narration writing out the real name of someone in
   view makes it known (app/census_play.py note_names_written).
"""
from __future__ import annotations

import contextlib
import json
import random
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir and helpers)
import test_play1_road as R  # noqa: E402
import test_play1_shown_as as A  # noqa: E402


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


class _Fixed(random.Random):
    """Every randint at its top (a natural 20) or its bottom (a natural 1)."""

    def __init__(self, high: bool):
        super().__init__(1)
        self.high = high

    def randint(self, a, b):
        return b if self.high else a


@contextlib.contextmanager
def _bribe_rolls(high: bool | None = None, margin: int | None = None):
    """Spy on the bribe's check: force its die (``high``) or its margin (``margin``); record every bribe check."""
    from app import skill_checks

    real = skill_checks.resolve_check
    made: list[dict] = []

    def spy(*args, **kwargs):
        bribe = str(kwargs.get("context_note") or "").startswith("Bribing")
        if bribe and high is not None:
            kwargs["rng"] = _Fixed(high)
        out = real(*args, **kwargs)
        if bribe:
            if margin is not None:
                out = {**out, "margin": margin, "total": int(out["dc"]) + margin}
            made.append({**out, "_kwargs": kwargs})
        return out

    with mock.patch.object(skill_checks, "resolve_check", side_effect=spy):
        yield made


def _trust(code: str) -> int:
    return int(S._scalar("SELECT trust FROM npcs WHERE code = ?", code) or 0)


def _area() -> dict:
    from app import world
    from app.db import connect

    with connect().closing() as conn:
        return dict(world._settings(conn).get("area_reputation") or {})


def _bribe_audit() -> list[dict]:
    return S._rows("SELECT * FROM dice_rolls WHERE source = 'bribe_direction' ORDER BY id")


def _hint(code: str, ask_step: str = "hard_failure") -> dict:
    """A told direction bought with a bribe, whose ask's own roll failed (as an ordinary-goods bribe always did)."""
    return {"told": True, "teller": code, "reason": "bribe", "label": "smithy", "good": "smith",
            "check": {"roll": 1, "bonus": 0, "dc": 12, "margin": -11, "step": ask_step}}


# --- A: a bribe gets its own roll ---------------------------------------------------------------------------------

class TheBribesOwnRoll(unittest.TestCase):
    def setUp(self):
        from app.db import connect
        from app.world import create_shell_npc

        S._COPIES[0] += 1
        S._new_db(f"answers3-bribe-{S._COPIES[0]}.db")
        with connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            self.code = str(create_shell_npc(conn, here, role="smith")["code"])
            conn.commit()

    def _context(self, **opts) -> dict:
        from app.world import get_state

        state = get_state(include_hidden=True)
        if opts:
            settings = dict(state.get("settings") or {})
            settings["playthrough_options"] = {**(settings.get("playthrough_options") or {}), **opts}
            state["settings"] = settings
        return state

    def _bribe(self, hint: dict, *, high: bool | None = None, margin: int | None = None, **opts):
        """prepare_bribe_roll then the count, as the turn does: (trust moved, area moved, the bribe's roll)."""
        from app.db import connect
        from app.local_intel import _count_direction_help, prepare_bribe_roll

        trust, area = _trust(self.code), _area()
        with _bribe_rolls(high, margin) as made, S._notes() as notes:
            out = prepare_bribe_roll(self._context(**opts), hint, "I slip the smith a coin for the way to the smithy.")
            with connect().closing() as conn:
                _count_direction_help(conn, hint, turn=7)
                conn.commit()
        after = _area()
        moved = {k: v - area.get(k, 0) for k, v in after.items() if v != area.get(k)}
        self.notes = notes
        self.made = made
        return _trust(self.code) - trust, moved, out

    def test_the_bribes_own_roll_sets_the_step_each_step_its_effect(self):
        from app.local_intel import BRIBE_STEP_EFFECT

        for margin, step in ((5, "hard_success"), (0, "soft_success"), (-1, "soft_failure"), (-7, "hard_failure")):
            trust, area, out = self._bribe(_hint(self.code), margin=margin)
            self.assertEqual(out["step"], step)
            self.assertEqual(out["source"], "check")
            want_trust, want_area = BRIBE_STEP_EFFECT[step]
            self.assertEqual(trust, want_trust, step)
            self.assertEqual(sum(area.values()), want_area, step)
        self.assertEqual(BRIBE_STEP_EFFECT, {"hard_success": (8, 3), "soft_success": (4, 1),
                                             "soft_failure": (-2, 0), "hard_failure": (-5, 0)}, "kept")

    def test_the_roll_is_the_players_persuasion_at_its_base_difficulty(self):
        from app import local_intel as LI

        self._bribe(_hint(self.code))
        self.assertEqual(len(self.made), 1)
        check = self.made[0]
        self.assertEqual(check["skill"]["code"], "persuasion")
        self.assertEqual(check["difficulty"], "normal")
        self.assertIsNotNone(check["_kwargs"].get("rng"), "seeded")
        self.assertIn("player_stats", check["_kwargs"])
        self.assertEqual(LI.BRIBE_GOLD, 2, "the bribe's price is not touched")

    def test_an_ordinary_goods_bribe_can_now_come_out_positive_and_the_asks_roll_does_not_decide(self):
        trust, area, out = self._bribe(_hint(self.code, ask_step="hard_failure"), high=True)
        self.assertEqual(out["step"], "hard_success", out)
        self.assertEqual(trust, 8)
        self.assertEqual(sum(area.values()), 3)
        trust, _area_moved, out = self._bribe(_hint(self.code, ask_step="hard_success"), high=False)
        self.assertEqual(out["step"], "hard_failure", "a good ask's roll does not save a bad bribe")
        self.assertEqual(trust, -5)

    def test_a_rewind_rolls_the_same(self):
        from app.local_intel import prepare_bribe_roll

        ctx = self._context()
        first = prepare_bribe_roll(ctx, _hint(self.code), "I slip the smith a coin.")
        again = prepare_bribe_roll(ctx, _hint(self.code), "I slip the smith a coin.")
        self.assertEqual((first["natural"], first["margin"], first["step"]),
                         (again["natural"], again["margin"], again["step"]))

    def test_it_is_audited_and_noted_with_the_person_skill_dc_roll_margin_step_and_effect(self):
        _trust_moved, _area_moved, out = self._bribe(_hint(self.code), margin=5)
        rows = _bribe_audit()
        self.assertEqual(len(rows), 1, rows)
        inputs = json.loads(rows[0]["inputs"])
        self.assertEqual((inputs["code"], inputs["step"], inputs["trust"], inputs["area_standing"]),
                         (self.code, "hard_success", 8, 3))
        self.assertEqual(rows[0]["turn"], 7)
        note = [n for n in self.notes if n[:2] == ("reputation", "bribed_direction_counted")]
        self.assertTrue(note, self.notes)
        detail = note[-1][2]
        for key in ("teller", "skill", "dc", "natural", "margin", "step", "trust", "area_standing"):
            self.assertIn(key, detail)
        self.assertEqual(detail["skill"], "persuasion")
        self.assertTrue(out["counted"])

    def test_the_shown_check_says_success_or_failure_plainly(self):
        from app.local_intel import bribe_shown_check

        _t, _a, good = self._bribe(_hint(self.code), margin=5)
        _t, _a, bad = self._bribe(_hint(self.code), margin=-7)
        shown_good, shown_bad = bribe_shown_check(good), bribe_shown_check(bad)
        self.assertEqual(shown_good["bribe"]["step"], "hard_success")
        self.assertEqual(shown_bad["bribe"]["step"], "hard_failure")
        self.assertNotEqual(shown_good["flavor"], shown_bad["flavor"])
        self.assertEqual(shown_bad["lines"][-1], shown_bad["flavor"])

    def test_skills_off_falls_back_to_the_stand_in_on_its_own_lane(self):
        from app import local_intel as LI

        _t, _a, out = self._bribe(_hint(self.code), skills_enabled=False)
        self.assertEqual(out["source"], "stand_in")
        self.assertEqual(self.made, [], "no check rolled")
        self.assertIsNone(LI.bribe_shown_check(out), "nothing shown when the save rolls no checks")
        self.assertTrue([n for n in self.notes if n[:2] == ("reputation", "bribe_roll_stand_in")], self.notes)
        self.assertEqual(len(_bribe_audit()), 1, "still audited")
        # The stand-in is a separate die from the ask's stand_in_roll.
        lanes = [(LI.bribe_stand_in_roll(i, 3, "where is the smithy", 0)["natural"],
                  LI.stand_in_roll(i, 3, "where is the smithy", 0)[0]) for i in range(1, 40)]
        self.assertTrue(any(a != b for a, b in lanes))

    def test_no_bribe_no_roll(self):
        from app.db import connect
        from app.local_intel import _count_direction_help, prepare_bribe_roll

        hint = {"told": True, "teller": self.code, "reason": "willing", "label": "smithy"}
        with _bribe_rolls() as made:
            self.assertIsNone(prepare_bribe_roll(self._context(), hint, "Where is the smithy?"))
            with connect().closing() as conn:
                _count_direction_help(conn, hint, turn=3)
                conn.commit()
        self.assertEqual(made, [])
        self.assertEqual(_bribe_audit(), [])
        self.assertIsNone(prepare_bribe_roll(self._context(), {**hint, "reason": "bribe", "told": False}, "x"))


class TheBribeInATurn(unittest.TestCase):
    """A played turn: the bribe's roll is in the response's checks after the turn's own, never in the narrator's
    packet or the turn's own result."""

    def test_shown_in_the_response_only_and_the_turns_own_check_is_untouched(self):
        from app import local_intel as LI

        seated = A._street_game()
        code = seated[0]["code"].upper()
        hint = _hint(code)

        def record(conn, hint, turn, *, chart=None):
            LI._count_direction_help(conn, hint, turn=turn)
            return []

        seen: dict = {}
        line = f"I try to persuade @{code} to tell me where the smithy is, and slip them a coin."
        with S._census_on(), _bribe_rolls(high=True), \
                mock.patch.object(LI, "turn_direction_hint", return_value=hint), \
                mock.patch.object(LI, "_record_hint", side_effect=record):
            payload = S._play(line, "They point down the lane.", seen)
        checks = payload.get("skill_checks") or []
        bribes = [c for c in checks if isinstance(c, dict) and c.get("bribe")]
        self.assertEqual(len(bribes), 1, checks)
        self.assertEqual(bribes[0]["bribe"]["step"], "hard_success")
        own = [c for c in checks if isinstance(c, dict) and not c.get("bribe") and not c.get("notice")]
        self.assertTrue(own, "the turn's own check is still there")
        self.assertLess(checks.index(own[0]), checks.index(bribes[0]), "after the turn's own checks")
        self.assertFalse([c for c in (payload["turn"].get("skill_checks") or []) if c.get("bribe")],
                         "not in the turn's own result")
        packet = json.dumps(seen.get("context") or {}, default=str)
        self.assertNotIn("bribe_check", packet)
        self.assertNotIn("Bribing", packet)
        self.assertEqual(len(_bribe_audit()), 1)


# --- B: a name the story wrote out counts as told -----------------------------------------------------------------

def _state() -> dict:
    from app import census_play
    from app.db import connect

    with connect().closing() as conn:
        return census_play.load_state(conn)


def _known(row: dict) -> bool:
    return str(row["cast_id"]) in set(_state().get("known") or [])


def _written(player_line: str, narration: str) -> list[dict]:
    from app import census_play
    from app.db import connect

    with S._census_on(), connect().closing() as conn:
        return census_play.names_written(conn, player_line, narration)


def _given(row: dict) -> str:
    return str(S._scalar("SELECT given FROM cast WHERE id = ?", row["cast_id"]) or "")


def _rename(row: dict, given: str) -> None:
    """Give a seated person's census record a new given name (the name word the bindings read; the row's own name
    is identity-locked)."""
    from app.db import connect

    with connect().closing() as conn:
        conn.execute("UPDATE cast SET given = ? WHERE id = ?", (given, row["cast_id"]))
        conn.commit()


def _in_view(seated: list[dict]) -> list[dict]:
    from app import census_play
    from app.db import connect

    here = int(S._scalar("SELECT current_location_id FROM player WHERE id = 1"))
    with S._census_on(), connect().closing() as conn:
        unseen = census_play.out_of_view_ids(conn, here)
    return [r for r in seated if int(r["location_id"] or 0) == here and int(r["id"]) not in unseen]


class AWrittenNameIsTold(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.view = _in_view(self.seated)
        self.assertGreaterEqual(len(self.view), 2, "the street seats people in view")
        from app.unmet_names import _ordinary

        # Someone in view with a plain given name nobody else in view carries, no ordinary word.
        givens = [_given(r).lower() for r in self.view]
        ordinary = _ordinary()
        pick = [r for r, g in zip(self.view, givens) if g and givens.count(g) == 1 and g not in ordinary
                and " " in str(r["name"] or "")]
        self.assertTrue(pick, "someone in view has a name of their own")
        self.one = pick[0]
        self.unique = str(self.one["name"])
        self.given = _given(self.one)
        self.other = next(r for r in self.view if r["id"] != self.one["id"])

    def test_the_full_name_written_makes_her_known_and_the_same_turns_response_shows_it(self):
        self.assertFalse(_known(self.one))
        with S._census_on(), S._notes() as notes:
            payload = S._play("I look around the street.", f"{self.unique} looks up from her work.")
            view, raw = A._page(payload)
        self.assertTrue(_known(self.one))
        self.assertIn(self.unique, raw, "the turn that writes the name shows the name")
        people = {}
        for loc in (view.get("state") or {}).get("locations") or []:
            for npc in loc.get("npcs") or []:
                people[str(npc.get("code") or "").upper()] = npc
        shown = people.get(self.one["code"].upper())
        if shown is not None:
            self.assertEqual(shown.get("shown_as"), self.unique)
        hit = [n for n in notes if n[:2] == ("census", "name_written_known")]
        self.assertEqual(hit[0][2]["binding"], "full_name")
        self.assertEqual(hit[0][2]["person"], self.one["code"].upper())

    def test_after_it_typing_the_name_plays_a_turn(self):
        from app import unmet_names
        from app.db import connect

        with S._census_on():
            with connect().closing() as conn:
                self.assertIsNotNone(unmet_names.unmet_name_in_line(conn, f"I wave to {self.unique}."))
            S._play("I look around the street.", f"{self.unique} looks up from her work.")
            with connect().closing() as conn:
                self.assertIsNone(unmet_names.unmet_name_in_line(conn, f"I wave to {self.unique}."))
            out = S._play(f"I wave to {self.unique}.", "She waves back.")
        self.assertNotEqual(out.get("advanced_turn"), False)
        self.assertNotEqual(out.get("command"), "unmet_name")

    def test_a_given_name_beside_the_persons_own_code(self):
        # The other person's code in the same sentence does not bind the word to them.
        _rename(self.other, self.given)
        found = _written("I look around.", f"{self.given} [[{self.one['code'].upper()}]] sets down a basket.")
        self.assertEqual([(f["person"]["id"], f["binding"]) for f in found], [(self.one["id"], "beside_code")])

    def test_a_given_name_alone_with_one_candidate_in_view(self):
        found = _written("I look around.", f"{self.given} sets down a basket and stretches.")
        self.assertEqual([(f["person"]["id"], f["binding"]) for f in found], [(self.one["id"], "only_one_in_view")])

    def test_two_candidates_in_view_tell_nothing(self):
        _rename(self.other, self.given)
        self.assertEqual(_written("I look around.", f"{self.given} sets down a basket."), [])

    def test_an_ordinary_word_tells_nothing(self):
        from app.unmet_names import _ordinary

        word = next(w for w in sorted(_ordinary()) if w.isalpha() and len(w) >= 4)
        _rename(self.other, word.capitalize())
        found = _written("I look around.", f"{word.capitalize()} is what the sign above the door says.")
        self.assertFalse([f for f in found if f["person"]["id"] == self.other["id"]], found)

    def test_the_players_own_typed_quote_tells_nothing_but_a_person_speaking_it_does(self):
        line = f'I say, "Good morning, {self.given}."'
        self.assertEqual(_written(line, f'You say, "Good morning, {self.given}." The street is quiet.'), [])
        found = _written(line, f'You say good morning. "{self.given}, the bread is ready," a man calls.')
        self.assertEqual([f["person"]["id"] for f in found], [self.one["id"]])

    def test_a_far_away_person_stays_unknown(self):
        far = S._rows("SELECT id, name FROM cast WHERE id NOT IN "
                      "(SELECT cast_id FROM npcs WHERE COALESCE(cast_id, '') != '') AND name LIKE '% %' LIMIT 1")[0]
        with S._census_on():
            S._play("I look around the street.", f"A child mentions {far['name']}, who lives across town.")
        self.assertNotIn(str(far["id"]), set(_state().get("known") or []))

    def test_the_census_off_changes_nothing(self):
        from app import census_play
        from app.db import connect

        before = _state()
        with connect().closing() as conn:
            self.assertEqual(census_play.note_names_written(conn, "", f"{self.unique} looks up."), [])
            conn.commit()
        self.assertEqual(_state(), before)


class AWrittenNameOnTheRoad(unittest.TestCase):
    def test_a_road_outsiders_name_written_out_is_known(self):
        from app import census_play, unmet_names
        from app.db import connect

        R._road(True)
        with S._census_on():
            R._encounter("traveler", 111774)
        row = S._rows("SELECT * FROM npcs WHERE LOWER(kind) = 'traveler'")[0]
        with S._census_on(), connect().closing() as conn:
            self.assertIsNotNone(unmet_names.unmet_name_in_line(conn, f"I greet {row['name']}."))
            census_play.note_met_names_told(conn, "I look at the traveller.", f"{row['name']} adjusts the pack.")
            self.assertIsNone(unmet_names.unmet_name_in_line(conn, f"I greet {row['name']}."))
            self.assertIn(str(row["id"]), census_play.load_state(conn).get(census_play.KNOWN_OUTSIDERS_KEY) or [])


if __name__ == "__main__":
    unittest.main()
