"""
Stell's answers of 2026-12-15 to four follow-up questions on the notice roll and the bribe. No model runs; drafts are
fakes, as in tests/test_play1_notice_job.py and tests/test_play1_answers3.py.

1. "Should a failed notice roll show?": "show". A failed automatic notice roll is in the response's rolls with its own
   plain last line and nothing noticed (app/notice_job.py).
2. "Is one automatic roll per person per day right?": "without actually attempting a perception check, yes". The
   player's own perception check aimed at one stranger notices their job on a success, whatever today's automatic
   roll did; a failed try writes nothing; that person gets no automatic roll the same turn (notice_job.own_check).
3. "Should a bribe count only when the coin is paid?": "yes". An unpaid bribe is no bribe: it is decided before the
   draft from the engine's records (money on, the purse holds the price; local_intel.bribe_payable), and the coin
   leaves the purse before the bribe's effect, which gives it back when it is not applied (local_intel._record_hint).
4. "Should the save's difficulty setting apply to the bribe roll?": "yes". The bribe's persuasion roll takes the save's
   check difficulty as an ordinary persuasion check does; the automatic notice roll stays one step easier than it.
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
def _rolls(notice: bool | None = None, own: bool | None = None):
    """Force the automatic notice roll's die (``notice``) and the turn's own perception check's die (``own``); None
    leaves the seeded die. Records both kinds: (notice rolls, own perception checks)."""
    from app import skill_checks

    real = skill_checks.resolve_check
    notices: list[dict] = []
    owns: list[dict] = []

    def spy(*args, **kwargs):
        is_notice = str(kwargs.get("context_note") or "").startswith("Noticing")
        is_own = not is_notice and str(kwargs.get("skill_code") or "") == "perception"
        if is_notice and notice is not None:
            kwargs["rng"] = _Fixed(notice)
        if is_own and own is not None:
            kwargs["rng"] = _Fixed(own)
        out = real(*args, **kwargs)
        if is_notice:
            notices.append(out)
        if is_own:
            owns.append(out)
        return out

    with mock.patch.object(skill_checks, "resolve_check", side_effect=spy):
        yield notices, owns


def _record() -> dict:
    from app import census_play, notice_job
    from app.db import connect

    with connect().closing() as conn:
        return notice_job.noticed(census_play.load_state(conn))


def _role_shown(code: str) -> str:
    with S._census_on():
        view, _raw = A._page()
    return A._people_by_code(view)[code.upper()].get("role", "")


def _talk_line(code: str) -> str:
    return f'I ask @{code}, "Good morning. How is trade today?"'


def _scan_line(code: str) -> str:
    """A line whose own check is perception, aimed at one person by a typed code (talk resolution rule "tag")."""
    return f"I scan @{code} closely to work out what they do for a living."


def _set_options(**opts) -> None:
    """Merge into the save's playthrough options."""
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
        current = json.loads(row["value"]) if row and row["value"] else {}
        current.update(opts)
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('playthrough_options', ?)",
                     (json.dumps(current),))
        conn.commit()


def _set_check_difficulty(value: str) -> None:
    """The save's check difficulty, where the save keeps it (its skill_check_settings when it has them)."""
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
    current = json.loads(row["value"]) if row and row["value"] else {}
    checks = current.get("skill_check_settings")
    if isinstance(checks, dict):
        _set_options(skill_check_settings={**checks, "check_difficulty": value})
    else:
        _set_options(check_difficulty=value)


# --- 1: a failed notice roll is shown --------------------------------------------------------------------------------

class TheFailedNoticeIsShown(unittest.TestCase):
    def test_a_failure_is_in_the_rolls_with_its_own_plain_line_and_reveals_nothing(self):
        from app import notice_job

        seated = A._street_game()
        code = seated[0]["code"].upper()
        with S._census_on(), _rolls(notice=False) as (notices, _owns):
            payload = S._play(_talk_line(code))
        self.assertEqual(len(notices), 1)
        shown = [c for c in payload["skill_checks"] if c.get("notice")]
        self.assertEqual(len(shown), 1, payload["skill_checks"])
        check = shown[0]
        self.assertEqual(check["notice"], {"code": code, "what": ""})
        self.assertNotIn(check["outcome"], notice_job.SUCCESS)
        self.assertEqual(check["flavor"], "You cannot tell what they do for a living.")
        self.assertEqual(check["lines"][-1], check["flavor"])
        self.assertTrue(check["display_block"].endswith(check["flavor"]))
        self.assertIsNotNone(check["natural"], "the banner shows a rolled check (static/app.js skillChecksHtml)")
        # Nothing noticed, nothing in the turn's own result, still one roll that day.
        self.assertEqual(_record()[str(seated[0]["id"])]["what"], [])
        self.assertEqual(_role_shown(code), "")
        self.assertFalse([c for c in payload["turn"].get("skill_checks") or [] if c.get("notice")])
        with S._census_on(), _rolls(notice=True) as (notices, _owns):
            S._play(_talk_line(code))
        self.assertEqual(notices, [], "one automatic roll per person per day")


# --- 2: the player's own perception check is not held to the day's automatic roll ------------------------------------

class TheOwnPerceptionCheck(unittest.TestCase):
    def setUp(self):
        self.seated = A._street_game()
        self.first = self.seated[0]
        self.code = self.first["code"].upper()
        self.rid = str(self.first["id"])

    def _play(self, line: str, *, notice: bool | None = None, own: bool | None = None, seen: dict | None = None):
        with S._census_on(), S._notes() as notes, _rolls(notice, own) as (notices, owns):
            payload = S._play(line, seen=seen)
        return payload, notices, owns, notes

    def test_a_success_notices_the_job_after_the_days_automatic_roll_failed(self):
        from app.shown_as import SEEN_JOB_FIELDS

        _p, notices, _o, _n = self._play(_talk_line(self.code), notice=False)
        self.assertEqual(len(notices), 1)
        failed = _record()[self.rid]
        self.assertEqual(failed["what"], [])
        seen: dict = {}
        payload, notices, owns, notes = self._play(_scan_line(self.code), notice=True, own=True, seen=seen)
        self.assertEqual(notices, [], "no automatic roll: the day's was made, and the own check was aimed at them")
        self.assertEqual(len(owns), 1, "the line rolls its own perception check")
        self.assertIn(owns[0]["outcome"], ("success", "critical_success"))
        rec = _record()[self.rid]
        self.assertEqual(rec["what"], ["job"])
        self.assertEqual(rec["by"], "own_check")
        self.assertEqual(_role_shown(self.code), self.first["role"])
        self.assertIn("role", SEEN_JOB_FIELDS)
        self.assertTrue([n for n in notes if n[:2] == ("notice", "own_check_job_noticed")], notes)
        # The response's copy is marked; the check's outcome and lines are kept, one plain line after them.
        own_turn = payload["turn"].get("skill_checks") or []
        self.assertEqual(len(own_turn), 1)
        marked = payload["skill_checks"][0]
        self.assertEqual(marked["notice"], {"code": self.code, "what": "job"})
        self.assertEqual(marked["outcome"], own_turn[0]["outcome"])
        self.assertEqual(marked["lines"][:-1], own_turn[0]["lines"])
        self.assertEqual(marked["lines"][-1], "You notice what they do for a living.")
        self.assertEqual(len(payload["skill_checks"]), 1, "no automatic roll was added")
        # The turn's own result and the narrator's packet carry no mark.
        self.assertNotIn("notice", own_turn[0])
        self.assertFalse([c for c in seen["context"].get("skill_checks") or [] if c.get("notice")])
        self.assertNotIn("You notice what they do for a living", json.dumps(seen["context"], default=str))

    def test_a_failed_try_writes_nothing_and_leaves_the_days_automatic_roll(self):
        payload, notices, owns, notes = self._play(_scan_line(self.code), notice=True, own=False)
        self.assertEqual(len(owns), 1)
        self.assertNotIn(owns[0]["outcome"], ("success", "critical_success"))
        self.assertEqual(notices, [])
        self.assertNotIn(self.rid, _record(), "no day stamp, nothing noticed")
        self.assertEqual(_role_shown(self.code), "")
        self.assertFalse([c for c in payload["skill_checks"] if c.get("notice")])
        self.assertTrue([n for n in notes if n[:2] == ("notice", "own_check_job_not_noticed")], notes)
        # The day's automatic roll is still there to be made.
        _p, notices, _o, _n = self._play(_talk_line(self.code), notice=True)
        self.assertEqual(len(notices), 1)
        self.assertEqual(_record()[self.rid]["what"], ["job"])

    def test_no_double_roll_when_the_line_also_talks(self):
        from app.conversation import talks

        line = f"I look around at @{self.code}, searching for any sign of their trade."
        self.assertTrue(talks(line), "the line would roll the automatic check by itself")
        payload, notices, owns, notes = self._play(line, notice=True, own=False)
        self.assertEqual(len(owns), 1, "its own check is perception")
        self.assertEqual(notices, [], "no automatic roll for the person the own check was aimed at")
        self.assertTrue([n for n in notes if n[:2] == ("notice", "job_roll_skipped")], notes)
        self.assertNotIn(self.rid, _record())

    def test_two_people_or_nobody_is_no_target(self):
        other = self.seated[1]["code"].upper()
        for line in (f"I scan @{self.code} and @{other} closely to work out what they do.",
                     "I scan the street closely for anyone's trade."):
            payload, _notices, owns, notes = self._play(line, own=True)
            self.assertEqual(len(owns), 1, line)
            self.assertEqual(_record(), {}, line)
            self.assertFalse([c for c in payload["skill_checks"] if c.get("notice")], line)
            self.assertTrue([n for n in notes if n[:2] == ("notice", "own_check_no_target")], (line, notes))

    def test_a_known_person_is_not_counted(self):
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            state = census_play.load_state(conn)
            state["known"] = sorted(set(state.get("known") or []) | {str(self.first["cast_id"])})
            census_play.save_state(conn, state)
            conn.commit()
        payload, _notices, _owns, notes = self._play(_scan_line(self.code), own=True)
        self.assertEqual(_record(), {})
        self.assertFalse([c for c in payload["skill_checks"] if c.get("notice")])
        self.assertTrue([n for n in notes if n[:2] == ("notice", "own_check_not_counted")], notes)

    def test_another_skill_is_not_an_own_perception_check(self):
        from app import notice_job
        from app.db import connect

        check = {"enabled": True, "natural": 20, "outcome": "critical_success", "skill": {"code": "stealth"}}
        with S._census_on(), connect().closing() as conn:
            got = notice_job.own_check(conn, turn_checks=[check], conversation_turn={"rule": "tag",
                                                                                     "addressed": [self.code]}, turn=5)
        self.assertEqual(got, {"marked": {}, "skip": set()})
        self.assertEqual(_record(), {})

    def test_investigation_and_insight_count_as_perception_does(self):
        # Stell, 2026-12-15 (question 51): "I study her" rolls investigation and "I read her" insight: "yes".
        from app import notice_job
        from app.db import connect

        self.assertEqual(notice_job.OWN_SKILLS, frozenset({"perception", "investigation", "insight"}))
        for skill in ("investigation", "insight"):
            with self.subTest(skill=skill):
                with S._census_on(), connect().closing() as conn:
                    from app import census_play

                    st = census_play.load_state(conn)  # each skill starts with nothing noticed
                    st.pop(notice_job.NOTICED_KEY, None)
                    census_play.save_state(conn, st)
                    conn.commit()
                    check = {"enabled": True, "natural": 20, "outcome": "success", "skill": {"code": skill},
                             "lines": ["roll"]}
                    got = notice_job.own_check(conn, turn_checks=[check],
                                               conversation_turn={"rule": "tag", "addressed": [self.code]}, turn=5)
                    conn.commit()
                self.assertEqual(list(got["marked"]), [0], skill)
                self.assertEqual(got["marked"][0]["notice"]["what"], "job")
                self.assertEqual(len(got["skip"]), 1)
                rec = list(_record().values())
                self.assertEqual(len(rec), 1)
                self.assertEqual((rec[0]["what"], rec[0]["by"]), (["job"], "own_check"))


# --- 3: a bribe counts only when the coin is paid ----------------------------------------------------------------------

def _cell(x: int, y: int) -> dict:
    def district(kind, name, anchor, shops, perms):
        return {"id": f"{kind}-{name}", "type": kind, "label": {"black_market": "black market"}.get(kind, kind),
                "name": name, "anchor": list(anchor), "shop_count": shops, "permissions": perms, "tile_count": 40}

    return {"x": x, "y": y, "side": 32, "density": 80, "seed": 3, "notices": [],
            "districts": [district("food", "Granary Ward", [4, 4], 2, ["food"]),
                          district("black_market", "The Pit", [8, 8], 1, ["black_market"])]}


class TheBribeIsPaid(unittest.TestCase):
    """The real direction path: apply_turn_intel's own read of the line (parse, the speaker, resolve_direction with the
    payable coin, _record_hint), and turn_direction_hint, the pre-draft read play_turn hands the narrator."""

    def setUp(self):
        from app.db import connect
        from app.local_intel import direction_roll, _world_day
        from app.tile_world import _save_map_payload, generate_scaled_world, get_map
        from app.world import create_shell_npc

        S._COPIES[0] += 1
        S._new_db(f"answers4-bribe-{S._COPIES[0]}.db")
        generate_scaled_world(preset_id="ash_plain", seed=4, density_percent=20, notice_percent=0)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            px, py = int(chart["player"]["x"]), int(chart["player"]["y"])
            chart["theme"] = "medieval"
            chart["cities"] = [{"id": "C1", "name": "Harth", "cells": [_cell(px, py)]}]
            _save_map_payload(chart, conn=conn)
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            npc = create_shell_npc(conn, here, role="clerk")
            self.code = str(npc["code"])
            day = _world_day(conn)
            conn.commit()
        # A black-market ask the clerk answers only for a bribe (will_tell: not shady, a roll under 35).
        question = "where is the black market? I will bribe him"
        for extra in range(120):
            candidate = question + (" please" * extra)
            if direction_roll(day, int(npc["id"]), candidate.lower()) < 35:
                question = candidate
                break
        self.question = question
        self.assertLess(direction_roll(day, int(npc["id"]), question.lower()), 35)

    def _purse(self, gold: int) -> None:
        from app import currency, purse
        from app.db import connect

        with connect().closing() as conn:
            cset = currency.active_set(conn)
            purse.write_purse(conn, currency.from_legacy_gold(gold, cset), cset)
            conn.commit()

    def _units(self) -> int:
        from app import currency, purse
        from app.db import connect

        with connect().closing() as conn:
            return purse.purse_units(conn, currency.active_set(conn))

    def _state(self) -> dict:
        return {"trust": int(S._scalar("SELECT trust FROM npcs WHERE code = ?", self.code) or 0),
                "units": self._units(), "audit": len(S._rows("SELECT id FROM dice_rolls")),
                "notes": json.dumps(self._map_notes())}

    def _map_notes(self) -> list:
        from app.tile_world import get_map

        return list(((get_map() or {}).get("knowledge") or {}).get("notes") or [])

    def _ask(self) -> tuple[str, list]:
        from app.db import connect
        from app.local_intel import apply_turn_intel

        with S._notes() as notes, connect().closing() as conn:
            out = apply_turn_intel(conn, self.question, 1)
            conn.commit()
        return out, notes

    def _pre_draft_hint(self) -> tuple[dict | None, list]:
        from app.local_intel import turn_direction_hint
        from app.world import get_state

        with S._notes() as notes:
            hint = turn_direction_hint(get_state(include_hidden=True), self.question)
        return hint, notes

    def _assert_not_taken(self, why: str) -> None:
        before = self._state()
        hint, notes = self._pre_draft_hint()
        self.assertIsNotNone(hint)
        self.assertNotEqual(hint.get("reason"), "bribe", "the ask is the same ask without the bribe")
        self.assertFalse(hint.get("told"), "the clerk does not tell the black market for nothing")
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "bribe_not_taken") and n[2]["why"] == why], notes)
        out, notes = self._ask()
        self.assertNotIn("paid", out.lower())
        self.assertEqual(self._state(), before, "no trust, no coin, no roll, no map mark")
        self.assertFalse([n for n in notes if n[1] in ("bribed_direction_counted", "direction_help_counted")], notes)

    def test_an_empty_purse_takes_no_bribe(self):
        self._purse(0)
        self._assert_not_taken("the purse does not hold the price")

    def test_a_purse_short_of_the_price_takes_no_bribe(self):
        from app.local_intel import BRIBE_GOLD

        self._purse(BRIBE_GOLD - 1)
        self._assert_not_taken("the purse does not hold the price")

    def test_money_switched_off_takes_no_bribe_even_with_a_full_purse(self):
        self._purse(50)
        _set_options(economy_enabled=False)
        self._assert_not_taken("money is switched off in this save")

    def test_a_paid_bribe_charges_and_applies(self):
        from app import currency
        from app.db import connect
        from app.local_intel import BRIBE_GOLD

        self._purse(10)
        hint, _notes = self._pre_draft_hint()
        self.assertEqual(hint.get("reason"), "bribe")
        self.assertTrue(hint.get("told"))
        before = self._state()
        out, notes = self._ask()
        self.assertIn("paid", out.lower())
        with connect().closing() as conn:
            price = currency.from_legacy_gold(BRIBE_GOLD, currency.active_set(conn))
        self.assertEqual(self._units(), before["units"] - price)
        self.assertNotEqual(self._state()["trust"], before["trust"], "the bribe's effect is applied")
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "bribed_direction_counted")], notes)
        self.assertGreater(len(self._map_notes()), len(json.loads(before["notes"])))

    def test_a_purse_emptied_during_the_turn_buys_nothing_after_the_draft(self):
        from app.db import connect
        from app.local_intel import _record_hint

        self._purse(10)
        hint, _notes = self._pre_draft_hint()
        self.assertEqual(hint.get("reason"), "bribe")
        self._purse(0)
        before = self._state()
        with S._notes() as notes, connect().closing() as conn:
            got = _record_hint(conn, hint, 1)
            conn.commit()
        self.assertEqual(got, [])
        self.assertEqual(self._state(), before)
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "bribe_not_paid")], notes)
        self.assertFalse((hint.get("bribe_check") or {}).get("counted"))

    def test_an_effect_that_fails_gives_the_coin_back_and_marks_nothing(self):
        from app import world
        from app.db import connect
        from app.local_intel import _record_hint

        self._purse(10)
        hint, _notes = self._pre_draft_hint()
        before = self._state()
        with S._notes() as notes, connect().closing() as conn, \
                mock.patch.object(world, "apply_event_help_reputation", side_effect=RuntimeError("boom")), \
                mock.patch.object(world, "adjust_npc_trust", side_effect=RuntimeError("boom")):
            got = _record_hint(conn, hint, 1)
            conn.commit()
        self.assertEqual(got, [])
        self.assertEqual(self._units(), before["units"], "refunded")
        self.assertEqual(self._state()["notes"], before["notes"], "no mark")
        self.assertTrue([n for n in notes if n[:2] == ("reputation", "bribe_refunded")], notes)


# --- 4: the save's difficulty applies to the bribe roll (and the notice roll) ------------------------------------------

class TheDifficultySetting(unittest.TestCase):
    def setUp(self):
        from app.db import connect
        from app.world import create_shell_npc

        S._COPIES[0] += 1
        S._new_db(f"answers4-diff-{S._COPIES[0]}.db")
        with connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            self.npc = create_shell_npc(conn, here, role="smith")
            conn.commit()

    def _bribe_check(self, **opts) -> dict:
        from app import local_intel as LI
        from app.world import get_state

        state = get_state(include_hidden=True)
        settings = dict(state.get("settings") or {})
        settings["playthrough_options"] = {**(settings.get("playthrough_options") or {}), **opts}
        state["settings"] = settings
        hint = {"told": True, "teller": str(self.npc["code"]), "reason": "bribe", "label": "smithy"}
        out = LI.prepare_bribe_roll(state, hint, "I slip the smith a coin for the way to the smithy.")
        self.assertEqual(out["source"], "check")
        return out["check"]

    def test_the_bribe_roll_follows_the_check_difficulty_like_an_ordinary_persuasion_check(self):
        from app.skill_checks import DIFFICULTY_DC_SHIFT, resolve_check

        normal = self._bribe_check()
        self.assertEqual(normal["difficulty"], "normal")
        for setting in ("easy", "hard", "brutal"):
            got = self._bribe_check(check_difficulty=setting)
            self.assertEqual(got["difficulty"], setting)
            self.assertEqual(got["dc"], normal["dc"] + DIFFICULTY_DC_SHIFT[setting], setting)
        # As an ordinary persuasion check with no rating of its ask: no difficulty of its own, so resolve_check takes
        # the save's setting from the merged check settings. (A DC compared with a check rolled on another die would
        # differ by the power sway when power_rng is on, so the call itself is checked.)
        from app import skill_checks

        calls: list[dict] = []

        def spy(*args, **kwargs):
            calls.append(kwargs)
            return resolve_check(*args, **kwargs)

        with mock.patch.object(skill_checks, "resolve_check", side_effect=spy):
            self._bribe_check(check_difficulty="hard")
        self.assertEqual(len(calls), 1)
        self.assertIsNone(calls[0].get("difficulty"))
        self.assertEqual(calls[0]["settings"]["check_difficulty"], "hard")

    def test_the_notice_roll_stays_one_step_easier_than_the_setting(self):
        from app.notice_job import DIFFICULTY, difficulty_for

        self.assertEqual(difficulty_for({"check_difficulty": "normal"}), DIFFICULTY)
        self.assertEqual(difficulty_for({}), "easy")
        self.assertEqual(difficulty_for({"check_difficulty": "hard"}), "normal")
        self.assertEqual(difficulty_for({"check_difficulty": "legendary"}), "brutal")
        self.assertEqual(difficulty_for({"check_difficulty": "easy"}), "trivial")
        self.assertEqual(difficulty_for({"check_difficulty": "trivial"}), "trivial", "the easiest step at the bottom")

    def test_a_played_notice_roll_on_a_hard_save(self):
        seated = A._street_game()
        code = seated[0]["code"].upper()
        _set_check_difficulty("hard")
        with S._census_on(), _rolls(notice=True) as (notices, _owns):
            S._play(_talk_line(code))
        self.assertEqual(len(notices), 1)
        self.assertEqual(notices[0]["difficulty"], "normal")


if __name__ == "__main__":
    unittest.main()
