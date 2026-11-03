"""The Clerk live, stage 1 (docs/showcase/clerk-stage1-findings-2026-11-03.md): F-A, F-D and F-I, from the
recorded turns of ~/STELLIROS_WORKSHOP/morkyn-runs/clerk-stage1-2026-11-03/ (lines, drafts and the clerk's
packs verbatim; the drafts are the recorded narrations without the line the must-show put in).

F-A  the narrator's inventory ops bypassed the verdict (on mode):
     T03 `I offer @A twenty caps for the knife.` -> clerk_no_offer, yet GRANT knife reached the pack;
     T04 `Deal. I hand over twenty caps and take the knife, if @A agrees.` -> the clerk granted one knife and the
         narrator's op a second (x1 -> x3);
     T08 `I pick up the old radio from the blanket.` -> clerk_not_held, yet the shown take granted a radio;
     T10 "He holds up an ancient-looking device that you recognize as a pre-war communications receiver." ->
         the device the Keeper holds up was granted to the player.
     Now: a change naming an item the clerk decided this turn is dropped (clerk_op_dropped); a gain the scene
     shows in someone else's hands is that person's holding, not the player's (clerk_op_held_by_other).
F-D  T03's scene reader filed a "sheathed knife" holding from the very beat the must-show marked contradicted;
     now the beats clerk_line.read marks contradicted are skipped (clerk_scene_skipped_contradicted).
F-I  T13's clerk_debt_paid note named the go-between as creditor; now paid_to is who took the coin and
     creditor is the row's own ("Ledger").

Run:  cd tests && ../.venv/bin/python -m unittest test_clerk_stage1_ops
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-clerk-stage1-ops-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}

PURSE = 1200
KEEPER = [{"code": "A", "name": "Keeper 1", "id": 1}]
THREE_HERE = [{"code": "A", "name": "Keeper 1", "id": 1}, {"code": "B", "name": "Tomas Lambert", "id": 2},
              {"code": "D", "name": "Pete", "id": 4}]

T03_LINE = "I offer @A twenty caps for the knife."
T03_KEPT = ("A slight smile plays on their lips as they take the offered payment and hand over the sheathed knife "
            "to you.")
T03_DRAFT = (
    "The air is crisp, the streets are quiet. At the corner of your eye you see a hooded figure - an unnamed keeper "
    "[[A]] approaches. \"Salutations, traveler,\" they say in a low voice, keeping their eyes downcast. \"I see you've "
    "noticed my blade. It's quite fine, isn't it? I'm sure we could come to an agreement.\" \"I offer you twenty caps "
    "for the knife,\" you say plainly.\n\n"
    "The unnamed keeper looks at the bottle caps, then back up at you. " + T03_KEPT + "\n"
    "\"An agreeable deal,\" they murmur, \"I appreciate your business.\""
)
T03_REQUEST = {"who": "player", "act": "buy", "item": {"name": "knife", "code": None, "qty": 1}, "other": "A",
               "amount": 20, "source": "line", "evidence": T03_LINE, "offer_id": 0}
T03_VERDICT = {"ok": False, "reason": "clerk_no_offer", "facts": {
    "here": 1, "act": "buy", "who": "player",
    "other": {"kind": "npc", "id": 1, "code": "A", "name": "Keeper 1", "present": True, "dead": False, "role": "keeper"},
    "amount_stated": 20, "purse": 1200, "why": "no offer or ledger price for this item"}}
T03_OP = {"name": "knife", "description": "", "weight": 1.0, "slot_size": 1, "item_type": "misc", "rarity": "common",
          "enchantments": [], "stat_modifiers": {}, "granted_abilities": [], "stack_limit": 20, "carry_modifier": 1.0,
          "container_bonus_weight": 0, "container_bonus_slots": 0, "dimensional_space": False, "quantity_delta": 1}

T04_LINE = "Deal. I hand over twenty caps and take the knife, if @A agrees."
T04_DRAFT = (
    "You approach the unnamed keeper, who is busy sharpening his knife. \"Salutations, traveler,\" he greets you with "
    "a nod.\n\n\"Twenty caps for the knife,\" you offer, holding up the bottle cap money.\n\n"
    "The keeper considers your offer, then nods slowly in agreement. \"Very well. Here you go - take the knife.\" He "
    "hands over the blade as he pockets the twenty caps."
)
T04_REQUEST = {**T03_REQUEST, "evidence": T04_LINE, "offer_id": 1}
T04_VERDICT = {"ok": True, "reason": "clerk_ok", "facts": {}}
T04_OP = dict(T03_OP)

T08_LINE = "I pick up the old radio from the blanket."
T08_DRAFT = (
    "You pick up the radio from under a tattered blanket, its metal casing scratched and dented. The buttons are "
    "faded but still readable. You stuff it into your pack.\n\n"
    "The keeper at the gate watches you curiously as he finishes lighting his pipe with one hand. \"Radio, eh? "
    "Haven't seen one of those in ages.\"\n\n\"Depends on if it works.\" He takes a drag and puffs out a cloud of "
    "smoke. \"There's not much call for tunes anymore, but some folks might trade for the parts.\"\n\n"
    "He motions with his head towards Rustwater [[L1]] proper. \"If you're looking to sell, there's always someone "
    "at the market who'll give you a price. If it's salvage you need, there's a few places in town that might have "
    "what you want.\""
)
T08_REQUEST = {"who": "player", "act": "take", "item": {"name": "old radio", "code": None, "qty": 1}, "other": None,
               "amount": None, "source": "line", "evidence": T08_LINE, "offer_id": 0}
T08_VERDICT = {"ok": False, "reason": "clerk_not_held", "facts": {}}
T08_SHOWN_TAKE = {"name": "radio", "description": "Picked up in the scene.", "weight": 1.0, "slot_size": 1,
                  "item_type": "misc", "rarity": "common", "enchantments": [], "quantity_delta": 1, "source": "shown_take"}

T10_LINE = "Deal at fifteen caps? I hold out the radio to @A and wait for his answer."
T10_SENTENCE = "He holds up an ancient-looking device that you recognize as a pre-war communications receiver."
T10_DRAFT = (
    "Morning sunlight glints off the rusted pipes and crumbling bricks of Rustwater [[L1]]. The city is still waking "
    "up. You pass an open air shop selling tinned food, its owner just setting out a sign reading \"Canned Goods - 10 "
    "c per can.\" A few early customers browse the stock.\n\n"
    "Further on, a small crowd has gathered around a man in a worn leather vest sitting on a crate. " + T10_SENTENCE
    + " \"I'm selling this rare item,\" he calls out to the onlookers, \"for just fifteen cap pieces! Make an "
    "offer.\"\n\n"
    "You pause a few steps away from him, the offered price and deal still hanging in your thoughts. The man notices "
    "you approaching and looks up at you expectantly."
)
T10_OP = {**T03_OP, "name": "the ancient-looking device"}

T13_LINE = "I pay @B twenty caps toward my debt to the Ledger"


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


def _pack(requests, verdicts, mode="on"):
    return {"mode": mode, "requests": list(requests), "verdicts": list(verdicts), "cset": _cset(),
            "applied": [], "done": [], "refused": []}


def _recorded(fn):
    """Run fn inside a turn ledger; (its result, the ledger's notes)."""
    from app import turn_ledger

    notes: list[dict] = []

    @turn_ledger.recorded("test")
    def go():
        out = fn()
        notes.extend(turn_ledger.current().notes)
        return out

    return go(), notes


def _notes(notes, decision):
    return [n for n in notes if n.get("decision") == decision]


class Scripted:
    def __init__(self, reply):
        self.reply = reply
        self.prompts: list[str] = []

    def __call__(self, phase: str, prompt: str, max_tokens: int) -> str:
        self.prompts.append(prompt)
        return self.reply


# ---------------------------------------------------------------------------
# F-A, pure: the ops the clerk decided are dropped
# ---------------------------------------------------------------------------


class DropOpsTheClerkDecided(unittest.TestCase):
    def test_t03_the_knife_the_clerk_refused_is_not_granted_by_the_narrators_op(self):
        from app import world

        kept, notes = _recorded(lambda: world._drop_ops_the_clerk_decided([T03_OP], _pack([T03_REQUEST], [T03_VERDICT])))
        self.assertEqual(kept, [])
        dropped = _notes(notes, "clerk_op_dropped")
        self.assertEqual(len(dropped), 1, notes)
        self.assertEqual(dropped[0]["item"], "knife")
        self.assertEqual(dropped[0]["delta"], 1)
        self.assertIn("clerk_no_offer", dropped[0]["why"])

    def test_t04_the_narrators_second_knife_is_dropped_the_clerks_one_stands(self):
        from app import world

        kept, notes = _recorded(lambda: world._drop_ops_the_clerk_decided([T04_OP], _pack([T04_REQUEST], [T04_VERDICT])))
        self.assertEqual(kept, [])
        self.assertIn("clerk_ok", _notes(notes, "clerk_op_dropped")[0]["why"])

    def test_t08_the_shown_take_of_the_radio_the_clerk_refused_is_dropped(self):
        from app import world

        kept, notes = _recorded(lambda: world._drop_ops_the_clerk_decided([T08_SHOWN_TAKE], _pack([T08_REQUEST], [T08_VERDICT])))
        self.assertEqual(kept, [], "'radio' is the 'old radio' the clerk refused")
        dropped = _notes(notes, "clerk_op_dropped")
        self.assertEqual((dropped[0]["item"], dropped[0]["source"]), ("radio", "shown_take"))
        self.assertIn("clerk_not_held", dropped[0]["why"])

    def test_a_loss_of_the_decided_item_is_dropped_too_and_other_items_pass(self):
        from app import world

        rope = {"name": "rope", "quantity_delta": -1}
        loss = {"name": "sheathed knife", "quantity_delta": -1}
        kept, notes = _recorded(lambda: world._drop_ops_the_clerk_decided([rope, loss], _pack([T03_REQUEST], [T03_VERDICT])))
        self.assertEqual(kept, [rope])
        self.assertEqual([n["item"] for n in _notes(notes, "clerk_op_dropped")], ["sheathed knife"])

    def test_no_forms_no_drop(self):
        from app import world

        kept, notes = _recorded(lambda: world._drop_ops_the_clerk_decided([T03_OP], _pack([], [])))
        self.assertEqual(kept, [T03_OP])
        self.assertEqual(_notes(notes, "clerk_op_dropped"), [])


# ---------------------------------------------------------------------------
# F-A, pure: a gain shown in someone else's hands
# ---------------------------------------------------------------------------


class HeldByOther(unittest.TestCase):
    def test_t10_the_device_the_man_holds_up_is_in_his_hands(self):
        from app import clerk_scene

        shown = clerk_scene.held_by_other(T10_DRAFT, "the ancient-looking device", THREE_HERE)
        self.assertIsNotNone(shown)
        self.assertEqual(shown["sentence"], T10_SENTENCE)
        self.assertEqual((shown["subject"], shown["verb"]), ("he", "holds up"))
        self.assertIsNone(shown["holder"], "three people here and none named in the paragraph: no row to file to")

    def test_the_one_person_here_is_the_holder(self):
        from app import clerk_scene

        shown = clerk_scene.held_by_other(T10_DRAFT, "the ancient-looking device", KEEPER)
        self.assertEqual(shown["holder"]["code"], "A")

    def test_a_named_person_is_the_holder(self):
        from app import clerk_scene

        text = "Tomas Lambert turns over a brass compass in his hands. \"Pretty thing,\" he says."
        shown = clerk_scene.held_by_other(text, "brass compass", THREE_HERE)
        self.assertEqual(shown["holder"]["code"], "B")

    def test_a_thing_held_out_to_you_is_a_gift_not_held_by_other(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.held_by_other("She holds out a brass key to you.", "brass key", KEEPER))
        self.assertIsNone(clerk_scene.held_by_other("He lifts a lantern and hands it to you.", "lantern", KEEPER))

    def test_the_players_own_lift_is_not_held_by_other(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.held_by_other("You lift the lantern from its hook.", "lantern", KEEPER))

    def test_another_thing_in_hand_is_not_this_one(self):
        from app import clerk_scene

        self.assertIsNone(clerk_scene.held_by_other(T10_DRAFT, "rope", THREE_HERE))


# ---------------------------------------------------------------------------
# F-D, pure: the beats the must-show contradicts are no evidence for a record
# ---------------------------------------------------------------------------


class ContradictedBeats(unittest.TestCase):
    def test_t03_the_hand_over_sentence_is_the_contradicted_beat(self):
        from app import clerk_line

        skip = clerk_line.contradicted_sentences(T03_DRAFT, _pack([T03_REQUEST], [T03_VERDICT]), records={"people": KEEPER})
        self.assertEqual(skip, [T03_KEPT])

    def test_t04_a_shown_done_form_has_no_contradicted_beat(self):
        from app import clerk_line

        text = T04_DRAFT.replace("He hands over the blade", "He hands over the knife")
        self.assertEqual(clerk_line.contradicted_sentences(text, _pack([T04_REQUEST], [T04_VERDICT]), records={"people": KEEPER}), [])

    def test_off_or_empty_pack_reads_nothing(self):
        from app import clerk_line

        self.assertEqual(clerk_line.contradicted_sentences(T03_DRAFT, None), [])
        self.assertEqual(clerk_line.contradicted_sentences(T03_DRAFT, _pack([T03_REQUEST], [T03_VERDICT], mode="off")), [])

    def _read(self, skip):
        from app import clerk_scene

        report: dict = {"asks": []}
        offer = {"act": "buy", "item": {"name": "knife"}, "other": "A", "amount": 20}
        out = clerk_scene.proposals_from_scene(T03_DRAFT, player_name="Juno", inventory_rows=[], people_here=KEEPER,
                                               place={"id": 1, "code": "L1", "name": "Rustwater"}, cset=_cset(),
                                               ask=Scripted("yes"), report=report, player_line=T03_LINE,
                                               player_offers=[offer], skip_sentences=skip)
        return out, report

    def test_t03_the_scene_reader_skips_the_contradicted_beat(self):
        (control, _r), _n = _recorded(lambda: self._read([]))
        self.assertIn(("holding", "sheathed knife"), [(p["kind"], p["item"]) for p in control],
                      "without the skip the beat files the holding (the recorded fault)")
        (out, report), notes = _recorded(lambda: self._read([T03_KEPT]))
        self.assertNotIn("holding", [p["kind"] for p in out])
        self.assertEqual([(p["kind"], p["by"]) for p in out], [("offer", "player_offer")], "the player's own offer still files")
        self.assertEqual([s["item"] for s in report.get("skipped") or []], ["sheathed knife"])
        skipped = _notes(notes, "clerk_scene_skipped_contradicted")
        self.assertEqual(len(skipped), 1, notes)
        self.assertEqual(skipped[0]["sentence"], T03_KEPT)


# ---------------------------------------------------------------------------
# In the turn (on mode): the save after apply_turn
# ---------------------------------------------------------------------------


def _turn(narration: str, ops: list[dict]) -> dict:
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
    def setUp(self):
        from app import clerk, currency, purse, trade
        from app.db import connect

        self.connect = connect
        with connect().closing() as conn:
            trade.ensure_schema(conn)
            clerk.ensure_schema(conn)
            for table in ("inventory", "npcs", "holdings", "trade_offers", "price_ledger", "price_index", "debts"):
                conn.execute(f"DELETE FROM {table}")
            conn.execute("DELETE FROM settings WHERE key = 'currency_config'")
            currency.update_currency_config(conn, {"set": "custom", "coin": "bottle cap", "coin_plural": "bottle caps", "rate": 25})
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            conn.execute("UPDATE player SET public_name = 'Juno' WHERE id = 1")
            purse.write_purse(conn, PURSE, currency.active_set(conn))
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('A', ?, 'Keeper 1', 'keeper')", (self.here,))
            self.keeper = int(cur.lastrowid)
            conn.commit()
        os.environ["AI_RPG_CLERK"] = "on"

    def tearDown(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = None
        clerk_scene.ASK_OVERRIDE[0] = None
        os.environ.pop("AI_RPG_CLERK", None)

    def _inventory(self):
        with self.connect().closing() as conn:
            return {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}

    def _play(self, line: str, narration: str, ops: list[dict]) -> dict:
        from app import llm, world

        def gen(context, model_input):
            return _turn(narration, ops)

        with mock.patch.object(world, "generate_turn", side_effect=gen), \
                mock.patch.object(llm, "_chat_content", return_value="No"):
            world.play_turn(line)
        files = sorted((_TMP / "model_traces").glob("turn-*.json"), key=lambda p: p.stat().st_mtime)
        return json.loads(files[-1].read_text(encoding="utf-8"))

    @staticmethod
    def _trace_notes(trace: dict, decision: str) -> list[dict]:
        return [n for n in (((trace.get("engine") or {}).get("ledger") or {}).get("notes") or []) if n.get("decision") == decision]

    @staticmethod
    def _clerk_granted(trace: dict, name: str) -> int:
        """How many of this thing the clerk's own apply granted this turn."""
        total = 0
        for n in _DbCase._trace_notes(trace, "clerk_applied"):
            for change in (n.get("applied") or {}).get("inventory") or []:
                if name in str(change.get("name") or "").lower():
                    total += int(change.get("quantity_delta") or 0)
        return total


class InTheTurn(_DbCase):
    def test_t03_the_narrators_knife_follows_the_clerks_verdict(self):
        from app import clerk, clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("yes")
        trace = self._play(T03_LINE, T03_DRAFT, [T03_OP])
        dropped = self._trace_notes(trace, "clerk_op_dropped")
        self.assertEqual([n["item"] for n in dropped], ["knife"], trace.get("engine"))
        self.assertEqual(self._inventory().get("knife", 0), self._clerk_granted(trace, "knife"),
                         "the pack holds exactly what the clerk granted (nothing, on a refusal)")
        # F-D: when the clerk refused, the hand-over beat is contradicted and files no holding for the keeper.
        if self._trace_notes(trace, "clerk_line_contradicted"):
            self.assertTrue(self._trace_notes(trace, "clerk_scene_skipped_contradicted"), trace.get("engine"))
            with self.connect().closing() as conn:
                self.assertIsNone(clerk.holding_row(conn, "npc", self.keeper, "sheathed knife"))

    def test_t04_the_clerks_one_knife_is_the_only_knife(self):
        from app import clerk_read, clerk_scene, trade

        with self.connect().closing() as conn:
            trade.open_offer(conn, trade.make_offer(kind="buy", item_name="knife", quantity=1, unit_price=20, cset=_cset(),
                                                    seller_npc_id=self.keeper, location_id=self.here, turn=3, note="player_offer"))
            conn.commit()
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace = self._play(T04_LINE, T04_DRAFT, [T04_OP])
        self.assertEqual(self._clerk_granted(trace, "knife"), 1, trace.get("engine"))
        self.assertEqual(self._inventory().get("knife", 0), 1, "x1 -> x3 was the fault")
        self.assertEqual([n["item"] for n in self._trace_notes(trace, "clerk_op_dropped")], ["knife"])

    def test_t08_the_radio_follows_the_clerks_verdict(self):
        from app import clerk_read, clerk_scene

        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace = self._play(T08_LINE, T08_DRAFT, [{"name": "old radio", "quantity_delta": 1}])
        dropped = self._trace_notes(trace, "clerk_op_dropped")
        self.assertTrue(dropped, trace.get("engine"))
        self.assertTrue(all("radio" in n["item"] for n in dropped), dropped)
        inv = self._inventory()
        radios = sum(q for name, q in inv.items() if "radio" in name)
        self.assertEqual(radios, self._clerk_granted(trace, "radio"), "only what the clerk itself granted, if anything")

    def test_t10_the_device_the_keeper_holds_up_is_his_holding_not_a_grant(self):
        from app import clerk, clerk_read, clerk_scene

        with self.connect().closing() as conn:
            conn.execute("INSERT INTO inventory (code, name, quantity) VALUES ('I6', 'radio', 1)")
            conn.commit()
        clerk_read.ASK_OVERRIDE[0] = Scripted("no")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace = self._play(T10_LINE, T10_DRAFT, [T10_OP])
        held = self._trace_notes(trace, "clerk_op_held_by_other")
        self.assertEqual(len(held), 1, trace.get("engine"))
        self.assertEqual((held[0]["item"], held[0]["holder"], held[0]["filed"]), ("ancient-looking device", "A", True))
        self.assertEqual(held[0]["sentence"], T10_SENTENCE)
        inv = self._inventory()
        self.assertFalse(any("device" in name for name in inv), inv)
        with self.connect().closing() as conn:
            self.assertEqual(clerk.holding_row(conn, "npc", self.keeper, "ancient-looking device")["qty"], 1)

    def test_shadow_mode_leaves_the_narrators_ops_alone(self):
        from app import clerk_read, clerk_scene

        os.environ["AI_RPG_CLERK"] = "shadow"
        clerk_read.ASK_OVERRIDE[0] = Scripted("yes")
        clerk_scene.ASK_OVERRIDE[0] = Scripted("no")
        trace = self._play(T10_LINE, T10_DRAFT, [T10_OP])
        self.assertEqual(self._trace_notes(trace, "clerk_op_held_by_other"), [])
        self.assertEqual(self._trace_notes(trace, "clerk_op_dropped"), [])


# ---------------------------------------------------------------------------
# F-I: the debt note names who was paid and whose debt it is
# ---------------------------------------------------------------------------


class DebtNote(_DbCase):
    def test_t13_paid_to_tomas_creditor_the_ledger(self):
        from app import clerk

        def go():
            with self.connect().closing() as conn:
                cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES ('B', ?, 'Tomas Lambert', 'building super')",
                                   (self.here,))
                tomas = int(cur.lastrowid)
                clerk.owe(conn, "Ledger", 200, "a water filter she broke on her last run", turn=0)
                out = clerk.apply(conn, clerk.make_request(who="player", act="pay", item=None, other="B", amount=20,
                                                           evidence=T13_LINE), turn=13)
                conn.commit()
                return out, tomas

        (out, tomas), notes = _recorded(go)
        self.assertTrue(out["ok"], out)
        paid = _notes(notes, clerk.DEBT_PAID)
        self.assertEqual(len(paid), 1, notes)
        self.assertEqual(paid[0]["paid_to"], "Tomas Lambert")
        self.assertEqual(paid[0]["creditor"], "Ledger")
        self.assertEqual((paid[0]["paid"], paid[0]["remaining"]), (20, 180))
        with self.connect().closing() as conn:
            row = conn.execute("SELECT creditor_name, creditor_id, amount_units FROM debts").fetchone()
            self.assertEqual((row["creditor_name"], row["creditor_id"], row["amount_units"]), ("Ledger", tomas, 180))


if __name__ == "__main__":
    unittest.main()
