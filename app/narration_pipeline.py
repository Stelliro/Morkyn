"""
Adaptive paragraph narration pipeline (design: docs/NarrationPipeline.md).

v1 implements:
  - scene density + model-tier paragraph budget
  - attempt ledger (source of truth for said facts / attempts)
  - surgical edit ops on paragraph text
  - cascade adjacent-check helpers (deterministic overlap/contradiction heuristics)
  - orchestrator skeleton (LLM micro-calls wired later behind AI_RPG_NARRATION_PIPELINE)

Does not replace generate_turn until the feature flag is hooked in llm.py.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Callable


PIPELINE_VERSION = "V0.2.0"
DEFAULT_MAX_PAIR_EDITS = 2
# Overlap above this → treat as near-duplicate (surgical deletes were shredding prose).
OVERLAP_REJECT = 0.48
OVERLAP_DROP = 0.62

# A sentence is only policed for repetition once it is substantial enough that
# saying it twice reads as a mistake. Short lines -- "She waited.", '"I know."'
# -- echo on purpose, and a model that writes two similar beats is not doing
# the thing this guard exists to stop.
REPEAT_MIN_CHARS = 45
# Verbatim reuse is the common case; this catches the one-word reskin of it.
REPEAT_NEAR_MATCH = 0.85
# Two sentences can share a clause and still measure as different, because one
# of them wraps it in extra words or re-skins the rest. A run of identical
# consecutive words is what a reader actually notices.
#
# Set from measurement, not taste. Two reported turns:
#   "a rusted chain, still attached to a wooden crate"    9 words, jaccard 0.54
#   "thick with the scent of oil and metal"               8 words, jaccard 0.34
# Both read as obvious repeats and both sit far under the near-match bar, so a
# first guess of twelve caught neither. Eight catches both, and the shortest
# innocent collision found while checking -- "leans against the counter and",
# two different people at the same bar -- is five.
REPEAT_SHARED_RUN_WORDS = 8
# The same sentence with its words re-inflected or shuffled (playtest #3):
#   "You follow Aria, and the scent of ink grows stronger with each step."
#   "You follow Aria down the lane, the scent of ink growing stronger with each step."
# Raw tokens put that pair at 0.67, under the near-match bar, and the longest
# shared run is five words. Compared on content stems -- glue words out,
# grows/growing folded together -- it is 8 of 9. Both sentences need enough
# content for the score to mean anything; "Aria nods." is never policed.
REPEAT_STEM_MATCH = 0.7
REPEAT_STEM_MIN = 5
# Spoken lines are compared as whole quotations, across paragraphs only
# (playtest #5: three paragraphs each re-answered one remark, each ending on
# "But then again, isn't everyone..."). A shared five-word run counts only when
# three of the five are content words, so "I don't know what you" -- glue that
# any two people say -- never costs a line.
SPEECH_SHARED_RUN_WORDS = 5
SPEECH_RUN_MIN_CONTENT = 3
# A whole line this long said again word for word is a repeat however few content words it has.
SPEECH_WHOLE_LINE_MIN_WORDS = 5

# --- env helpers -------------------------------------------------------------


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not str(raw).strip():
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def pipeline_enabled() -> bool:
    return _env_bool("AI_RPG_NARRATION_PIPELINE", False)


# --- ledger ------------------------------------------------------------------


@dataclass
class AttemptRecord:
    id: str
    kind: str
    para_index: int | None
    input_digest: str
    output_text: str
    status: str
    issues: list[str] = field(default_factory=list)
    edit_ops: list[dict[str, Any]] = field(default_factory=list)
    ts: str = ""


@dataclass
class SaidFact:
    id: str
    text: str
    para: int
    status: str = "accepted"


@dataclass
class NarrationLedger:
    turn: int
    player_input: str
    budget: dict[str, Any]
    said_facts: list[SaidFact] = field(default_factory=list)
    attempts: list[AttemptRecord] = field(default_factory=list)
    final_paragraphs: list[str] = field(default_factory=list)
    final_narration: str = ""
    version: str = PIPELINE_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "turn": self.turn,
            "player_input": self.player_input,
            "budget": self.budget,
            "said_facts": [asdict(f) for f in self.said_facts],
            "attempts": [asdict(a) for a in self.attempts],
            "final_paragraphs": list(self.final_paragraphs),
            "final_narration": self.final_narration,
        }

    def record_attempt(
        self,
        kind: str,
        para_index: int | None,
        input_payload: Any,
        output_text: str,
        status: str,
        issues: list[str] | None = None,
        edit_ops: list[dict[str, Any]] | None = None,
    ) -> AttemptRecord:
        digest = _digest(input_payload)
        attempt = AttemptRecord(
            id=f"a{len(self.attempts) + 1}",
            kind=kind,
            para_index=para_index,
            input_digest=digest,
            output_text=(output_text or "")[:4000],
            status=status,
            issues=list(issues or [])[:12],
            edit_ops=list(edit_ops or [])[:12],
            ts=time.strftime("%Y-%m-%dT%H:%M:%S"),
        )
        self.attempts.append(attempt)
        return attempt

    def add_said_fact(self, text: str, para: int) -> SaidFact:
        clean = _trim(text, 240)
        for existing in self.said_facts:
            if _norm(existing.text) == _norm(clean):
                return existing
        fact = SaidFact(id=f"f{len(self.said_facts) + 1}", text=clean, para=para, status="accepted")
        self.said_facts.append(fact)
        return fact

    def forbidden_repeats(self) -> list[str]:
        return [f.text for f in self.said_facts if f.status == "accepted"]

    def previously_attempted_texts(self, para_index: int | None = None) -> list[str]:
        out: list[str] = []
        for attempt in self.attempts:
            if attempt.status in {"rejected", "superseded"} and attempt.output_text:
                if para_index is None or attempt.para_index == para_index:
                    out.append(attempt.output_text)
        return out[-8:]


def ledger_file_name(turn: int) -> str:
    """turn-<campaign>-<turn>-narration-ledger.json: a new game keeps the last one's (playtest #48)."""
    try:
        from app.rng import campaign_seed

        cid = f"{campaign_seed() & 0xFFFFFFFF:08x}"
    except Exception:
        cid = "nocampaign"
    return f"turn-{cid}-{int(turn):06d}-narration-ledger.json"


def save_ledger(ledger: NarrationLedger, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(ledger.to_dict(), ensure_ascii=True, indent=2), encoding="utf-8")
    return path


def load_ledger(path: Path) -> NarrationLedger:
    raw = json.loads(path.read_text(encoding="utf-8"))
    ledger = NarrationLedger(
        turn=int(raw.get("turn") or 0),
        player_input=str(raw.get("player_input") or ""),
        budget=dict(raw.get("budget") or {}),
        version=str(raw.get("version") or PIPELINE_VERSION),
        final_paragraphs=list(raw.get("final_paragraphs") or []),
        final_narration=str(raw.get("final_narration") or ""),
    )
    for item in raw.get("said_facts") or []:
        if isinstance(item, dict):
            ledger.said_facts.append(
                SaidFact(
                    id=str(item.get("id") or f"f{len(ledger.said_facts) + 1}"),
                    text=str(item.get("text") or ""),
                    para=int(item.get("para") or 0),
                    status=str(item.get("status") or "accepted"),
                )
            )
    for item in raw.get("attempts") or []:
        if isinstance(item, dict):
            ledger.attempts.append(
                AttemptRecord(
                    id=str(item.get("id") or f"a{len(ledger.attempts) + 1}"),
                    kind=str(item.get("kind") or "unknown"),
                    para_index=item.get("para_index"),
                    input_digest=str(item.get("input_digest") or ""),
                    output_text=str(item.get("output_text") or ""),
                    status=str(item.get("status") or "unknown"),
                    issues=list(item.get("issues") or []),
                    edit_ops=list(item.get("edit_ops") or []),
                    ts=str(item.get("ts") or ""),
                )
            )
    return ledger


# --- model tier + budget -----------------------------------------------------


def infer_model_tier(config: dict[str, Any] | None = None) -> str:
    """small / medium / large from context window, response caps, and model name."""
    cfg = config or {}
    name = " ".join(
        str(cfg.get(key) or "")
        for key in ("mle_model", "gguf_model_path", "model", "model_name")
    ).lower()
    try:
        context = int(cfg.get("context_window") or cfg.get("n_ctx") or 0)
    except (TypeError, ValueError):
        context = 0
    try:
        soft = int(cfg.get("response_token_cap") or 0)
    except (TypeError, ValueError):
        soft = 0

    small_name = any(token in name for token in ("3b", "4b", "7b", "8b", "1.5b", "0.5b", "mini", "tiny"))
    large_name = any(token in name for token in ("70b", "72b", "34b", "32b", "27b", "22b", "20b", "14b", "13b"))

    if small_name or (context and context <= 8192) or (soft and soft <= 900):
        return "small"
    if large_name or (context and context >= 32768 and soft >= 1800):
        return "large"
    if (context and context <= 16384) or (soft and soft <= 1500):
        return "medium"
    return "medium"


def _location_match_keys(loc: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    if loc.get("id") is not None:
        keys.add(f"id:{loc.get('id')}")
    code = str(loc.get("code") or loc.get("location_code") or "").strip().upper()
    if code:
        keys.add(f"code:{code}")
    name = str(loc.get("name") or loc.get("location_name") or "").strip().lower()
    if name:
        keys.add(f"name:{name}")
    return keys


def _npc_at_location(npc: dict[str, Any], loc_keys: set[str]) -> bool:
    if not loc_keys:
        return True
    # location_code / location_name / location_id are get_state joins.
    # DSL + JSON schema store the place on `location` (code or name). Never treat
    # npc.code (entity A/B/…) as a place code.
    probe_keys = set()
    if npc.get("location_id") is not None:
        probe_keys.add(f"id:{npc.get('location_id')}")
    if npc.get("location_code"):
        probe_keys.add(f"code:{str(npc.get('location_code')).strip().upper()}")
    if npc.get("location_name"):
        probe_keys.add(f"name:{str(npc.get('location_name')).strip().lower()}")
    loc_field = str(npc.get("location") or "").strip()
    if loc_field:
        probe_keys.add(f"code:{loc_field.upper()}")
        probe_keys.add(f"name:{loc_field.lower()}")
    return bool(probe_keys & loc_keys) if probe_keys else False


def collect_local_npcs(context: dict[str, Any]) -> list[dict[str, Any]]:
    """
    NPCs near the player. get_state() puts current_location WITHOUT nested npcs
    (nested npcs live on locations[] tree entries), so we merge several shapes:
    current_location.npcs, matching locations[].npcs, top-level npcs, action_context.
    """
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    loc_keys = _location_match_keys(loc)
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(npc: Any) -> None:
        if not isinstance(npc, dict):
            return
        key = str(npc.get("code") or npc.get("id") or npc.get("name") or "").strip().lower()
        if not key or key in seen:
            return
        seen.add(key)
        found.append(npc)

    if isinstance(loc.get("npcs"), list):
        for npc in loc["npcs"]:
            _add(npc)

    for place in context.get("locations") or []:
        if not isinstance(place, dict):
            continue
        place_keys = _location_match_keys(place)
        if loc_keys and not (place_keys & loc_keys):
            continue
        for npc in place.get("npcs") or []:
            _add(npc)

    for npc in context.get("npcs") or []:
        if isinstance(npc, dict) and _npc_at_location(npc, loc_keys):
            _add(npc)

    def _add_code(code: Any) -> None:
        token = str(code or "").strip()
        if token:
            _add({"code": token})

    # Prompt-context working sets. world._working_set ships nearby_npc_codes,
    # not a `npcs` list; world._action_context ships local_focus_codes.nearby_npcs.
    # Focused handoff may drop locations[], so these code lists are the local cast.
    for key in ("local_npcs", "nearby_npcs"):
        for npc in context.get(key) or []:
            _add(npc)
    action = context.get("action_context") if isinstance(context.get("action_context"), dict) else {}
    for key in ("local_npcs", "nearby_npcs", "npcs"):
        for npc in action.get(key) or []:
            _add(npc)
    focus = action.get("local_focus_codes") if isinstance(action.get("local_focus_codes"), dict) else {}
    for code in focus.get("nearby_npcs") or []:
        _add_code(code)
    targets = action.get("target_codes") if isinstance(action.get("target_codes"), dict) else {}
    for code in targets.get("npcs") or []:
        _add_code(code)
    working = context.get("working_set") if isinstance(context.get("working_set"), dict) else {}
    for npc in working.get("npcs") or []:
        _add(npc)
    for code in working.get("nearby_npc_codes") or []:
        _add_code(code)

    return found


def collect_relevant_events(context: dict[str, Any]) -> list[dict[str, Any]]:
    """Events from top-level list, location tree, and current location."""
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    loc_keys = _location_match_keys(loc)
    found: list[dict[str, Any]] = []
    seen: set[str] = set()

    def _add(event: Any) -> None:
        if not isinstance(event, dict):
            return
        key = str(event.get("code") or event.get("id") or event.get("title") or "").strip().lower()
        if not key or key in seen:
            return
        status = str(event.get("status") or "").lower()
        # Prefer active pressure; still count blank/background lightly via caller caps.
        if status in {"resolved", "closed", "ended", "done"}:
            return
        seen.add(key)
        found.append(event)

    for event in context.get("events") or []:
        _add(event)
    if isinstance(loc.get("events"), list):
        for event in loc["events"]:
            _add(event)
    for place in context.get("locations") or []:
        if not isinstance(place, dict):
            continue
        if loc_keys and not (_location_match_keys(place) & loc_keys):
            continue
        for event in place.get("events") or []:
            _add(event)
    return found


def collect_inventory(context: dict[str, Any]) -> list[dict[str, Any]]:
    inv = context.get("inventory") if isinstance(context.get("inventory"), list) else []
    summary = context.get("inventory_summary") if isinstance(context.get("inventory_summary"), dict) else {}
    items = [i for i in inv if isinstance(i, dict)]
    if not items and summary:
        # summary-only contexts still count as carrying gear
        return [{"name": "inventory", "quantity": 1}] if summary else []
    return items


def scene_density(context: dict[str, Any], player_input: str = "") -> dict[str, Any]:
    """Deterministic density score from events, people, locations, items, intent."""
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    npcs = collect_local_npcs(context)
    locations = context.get("locations") if isinstance(context.get("locations"), list) else []
    events = collect_relevant_events(context)
    inventory = collect_inventory(context)
    active_events = [
        e
        for e in events
        if str(e.get("status") or "").lower() in {"", "active", "open", "ongoing", "background", "story"}
    ]
    # If status missing, still count up to a few events as pressure.
    if not active_events and events:
        active_events = events[:3]

    intent = (player_input or "").lower()
    combatish = any(w in intent for w in ("attack", "fight", "strike", "kill", "weapon", "dodge", "block", "flee combat"))
    complex_action = len(intent.split()) >= 18 or intent.count(" and ") >= 2
    social = any(w in intent for w in ("ask", "talk", "tell", "speak", "merchant", "npc", "warn", "rumor"))
    item_focus = any(w in intent for w in ("item", "give", "take", "buy", "sell", "equip", "satchel", "letter", "inventory"))

    # Opening scenes: treat start location as at least moderate density even before NPCs exist.
    kind = str((context.get("turn_kind") or context.get("input_kind") or "")).lower()
    opening_boost = 2 if kind in {"opening", "opening_scene"} or str(player_input).startswith("__opening_scene") else 0

    parts = {
        "npcs": min(4, len(npcs)) + (1 if social and npcs else 0),
        "locations": min(3, max(1, len(locations) if locations else (1 if loc else 0))),
        "items": min(2, (1 if inventory else 0) + (1 if item_focus else 0)),
        "events": min(3, len(active_events) + (1 if events else 0)),
        "combat": 3 if combatish else 0,
        "action_complexity": 2 if complex_action else (1 if len(intent.split()) >= 10 else 0),
        "opening": opening_boost,
    }
    # Cap npc part at 4 for scoring stability
    parts["npcs"] = min(4, int(parts["npcs"]))
    score = int(sum(parts.values()))
    return {
        "score": score,
        "parts": parts,
        "active_npc_count": len(npcs),
        "active_event_count": len(active_events),
        "npc_names": [str(n.get("name") or n.get("code") or "") for n in npcs[:6]],
        "event_titles": [str(e.get("title") or e.get("code") or "") for e in active_events[:6]],
    }


def plan_paragraph_budget(
    context: dict[str, Any],
    player_input: str = "",
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    density = scene_density(context, player_input)
    tier = infer_model_tier(config)
    detail = str(((context.get("settings") or {}).get("playthrough_options") or {}).get("narration_detail") or context.get("narration_detail") or "balanced").lower()

    # Base paragraph count by tier, then density.
    # small tier: slightly richer floor so 8B openings are not ~400 chars of air.
    if tier == "small":
        base, lo, hi = 3, 2, 4
        chars = (320, 480)
    elif tier == "large":
        base, lo, hi = 4, 3, 6
        chars = (350, 550)
    else:
        base, lo, hi = 3, 2, 4
        chars = (320, 480)

    score = int(density["score"])
    if score >= 10:
        base += 2
    elif score >= 7:
        base += 1
    elif score <= 3:
        base -= 1

    if "concise" in detail:
        base -= 1
    elif any(token in detail for token in ("rich", "expansive", "detailed")):
        base += 1

    count = max(lo, min(hi, base))
    # Opening / continue scenes get at least tier floor + 1 when dense.
    kind = str((context.get("turn_kind") or context.get("input_kind") or "")).lower()
    if kind in {"opening", "opening_scene"} or str(player_input).startswith("__opening_scene"):
        count = min(hi, max(count, 3 if tier == "small" else count + 1))

    roles = _beat_roles(count)
    # A fight: one paragraph per event, attempt and reaction (Stell, 2026-12-15).
    parts = fight_beat_parts(context, player_input)
    if parts:
        count = len(parts)
        # With no attempt this turn the event is the turn's action.
        roles = ["act" if p == "event" and "attempt" not in parts else _FIGHT_PART_ROLES[p] for p in parts]
    max_tokens = max(140, min(420, chars[1] // 3 + 50))
    soft_total = count * ((chars[0] + chars[1]) // 2)
    # Explicit soft floors by tier (comparison run showed ~466 on small was too thin). A fight's paragraphs are
    # counted by its parts, so its length is theirs: a tier floor above it would send the turn to the whole-turn
    # depth retry (llm._ensure_narration_depth), which rewrites the parts as one.
    if parts:
        pass
    elif tier == "small":
        soft_total = max(soft_total, 900)
    elif tier == "medium":
        soft_total = max(soft_total, 1100)
    else:
        soft_total = max(soft_total, 1400)

    return {
        "tier": tier,
        "paragraphs": count,
        "chars_per_paragraph": {"min": chars[0], "max": chars[1]},
        "max_tokens_per_paragraph": max_tokens,
        "density": density,
        "narration_detail": detail,
        "beat_roles": roles,
        "beat_parts": parts or [],
        "soft_total_chars": soft_total,
        "skip_consolidator": should_skip_consolidator(count, score),
    }


def is_event_turn(player_input: str) -> bool:
    """A world event's turn: the engine's event request is the turn's input (world.run_world_event)."""
    return str(player_input or "").startswith("__event_request__")


# What each part of a fight is written as: the event that opens or shifts it, the player's attempt (the blow and the
# engine's outcome for it), and the reaction (what the foe or the world does next).
_FIGHT_PART_ROLES = {"event": "establish", "attempt": "act", "reaction": "react"}


def fight_beat_parts(context: dict[str, Any], player_input: str) -> list[str] | None:
    """
    The paragraphs of a fight turn, one per part: ["event"?, "attempt"?, "reaction"], or None when this is no fight.

    Stell (2026-12-15): "yes, and the same for combat, except one paragraph per event, attempt and reaction". A fight
    is an attack the engine resolved this turn or a fight the encounter board holds open (mechanics_context
    fight_open). The event part is there on a world event's turn, the attempt when the player wrote a line; a turn
    with neither (a wait or Continue during a fight) keeps the usual plan.
    """
    mech = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
    combat = mech.get("combat") if isinstance(mech.get("combat"), dict) else {}
    fight = mech.get("fight_open") if isinstance(mech.get("fight_open"), dict) else {}
    if not (fight.get("on") or combat.get("status") == "resolved_player_attack"):
        return None
    parts: list[str] = []
    if is_event_turn(player_input):
        parts.append("event")
    if player_input and not str(player_input).startswith("__"):
        parts.append("attempt")
    if not parts:
        return None
    parts.append("reaction")
    return parts


def event_beat_index(roles: list[str], parts: list[str] | None = None) -> int:
    """
    The one beat an event turn hands the event to tell.

    A fight's event part when the plan has one; otherwise the "act" beat, the beat meant for the turn's action (on
    an event turn there is no player act, so the event is the action): the beats before it lead up to it, those
    after it follow from it. Without an act beat (a two-beat plan: establish, pressure), the last beat, the one
    that lands new pressure.
    """
    if parts and "event" in parts:
        return parts.index("event")
    if "act" in roles:
        return roles.index("act")
    return max(0, len(roles) - 1)


def should_skip_consolidator(paragraph_count: int, density_score: int) -> bool:
    """
    Skip whole-scene consolidator on lean 2-paragraph / low-density turns.
    Saves an LLM call when there is little to reconcile.
    Env AI_RPG_NARRATION_PIPELINE_CONSOLIDATE=0 still disables always.
    """
    if not _env_bool("AI_RPG_NARRATION_PIPELINE_CONSOLIDATE", True):
        return True
    if paragraph_count <= 2 and density_score < 7:
        return True
    return False


def _beat_roles(count: int) -> list[str]:
    # Last beat is pressure, not "choice". PROSE_VOICE / DSL_SYSTEM_PROMPT
    # forbid ending on a restated option menu ("The choice is yours") — that
    # hands the turn back unplayed. End on consequence or new pressure.
    if count <= 1:
        return ["act"]
    if count == 2:
        return ["establish", "pressure"]
    if count == 3:
        return ["establish", "act", "pressure"]
    if count == 4:
        return ["establish", "act", "consequence", "pressure"]
    if count == 5:
        return ["establish", "act", "react", "consequence", "pressure"]
    return ["establish", "act", "react", "consequence", "pressure", "hook"][:count]


# --- surgical edits ----------------------------------------------------------


def looks_truncated(text: str) -> bool:
    """True when prose ends mid-word / mid-clause (common 8B + max_chars cut)."""
    t = _collapse_ws(text)
    if not t or len(t) < 12:
        return True
    # An unclosed quotation is a cut, not an ending (playtest #29): the next
    # beat restated the line to finish the quote.
    if _quote_marks(t) % 2:
        return True
    if _SENTENCE_END_AT_EOS_RE.search(t):
        return False
    # ellipsis / dash closeouts can be intentional
    if t.endswith(("…", "...", "—", "–")):
        return False
    last = t[-1]
    if last.isalnum() or last in ",;:":
        return True
    return False


def looks_garbage_fragment(text: str) -> bool:
    """Mid-edit shreds like 'ent faint hum…' or lowercase mid-sentence starts."""
    t = _collapse_ws(text)
    if not t:
        return True
    if looks_truncated(t):
        return True
    # leftover word stump at start ("ent faint", "could be, its")
    if re.match(r"^[a-z]{1,4}\s", t):
        return True
    if t[0].islower() and not re.match(
        r"^(and|but|or|then|so|yet|for|nor|still|now|here|there|inside|outside|above|below)\b",
        t,
        re.I,
    ):
        return True
    # single incomplete clause under ~2 sentences with no period
    if len(t) < 90 and not re.search(r"[.!?]", t):
        return True
    return False


# A sentence end: . ! ? and any closing quote or bracket after it. The curly
# closers were missing, so '.”' was never a cut point (playtest #29).
_SENTENCE_END_RE = re.compile(r'[.!?]["\'\u201d\u2019)\]]*(?=\s|$)')
_SENTENCE_END_AT_EOS_RE = re.compile(r'[.!?]["\'\u201d\u2019)\]]*\s*$')


def polish_paragraph(text: str, max_chars: int = 480) -> str:
    """
    Never hard-slice mid-word. Prefer the last complete sentence inside budget.
    Drops a trailing incomplete clause when the model or a char cap cut off.
    """
    t = _collapse_ws(text)
    if not t:
        return ""
    max_chars = max(80, int(max_chars or 480))

    def _last_sentence_cut(window: str) -> str:
        # Only where the quotes balance (playtest #29): a cut inside a quotation
        # left an unclosed line the next beat restarted to finish.
        ends = [
            m.end()
            for m in _SENTENCE_END_RE.finditer(window)
            if _quote_marks(window[: m.end()]) % 2 == 0
        ]
        if ends:
            cut = window[: ends[-1]].strip()
            if len(cut) >= 60:
                return cut
        # word boundary fallback (still better than mid-token)
        if " " in window:
            return window.rsplit(" ", 1)[0].rstrip(" ,;:—-")
        return window

    if len(t) > max_chars:
        t = _last_sentence_cut(t[:max_chars])
    elif looks_truncated(t):
        # model stopped mid-sentence without hitting our char cap
        t = _last_sentence_cut(t)
        if looks_truncated(t) and " " in t:
            # drop the incomplete final clause after last punctuation
            m = [x for x in re.finditer(r'[.!?]["\'\u201d\u2019)\]]*\s+', t) if _quote_marks(t[: x.end()]) % 2 == 0]
            if m:
                t = t[: m[-1].end()].strip()
            else:
                t = t.rsplit(" ", 1)[0].rstrip(" ,;:—-")
    t = _collapse_ws(t)
    # Capitalize accidental lowercase start from prior edits
    if t and t[0].islower():
        t = t[0].upper() + t[1:]
    return t


def apply_edit_ops(text: str, ops: list[dict[str, Any]]) -> str:
    """Apply surgical edit ops without rewriting the whole paragraph."""
    result = text or ""
    for op in ops or []:
        if not isinstance(op, dict):
            continue
        kind = str(op.get("op") or op.get("type") or "").lower()
        match = str(op.get("match") or "")
        replacement = str(op.get("with") or op.get("replacement") or "")
        if kind in {"rewrite", "drop", "reject"}:
            # Signal full rewrite; caller should not publish empty mid-edits.
            return ""
        if kind in {"replace_span", "replace"} and match:
            if match in result:
                result = result.replace(match, replacement, 1)
            else:
                # soft fallback: case-insensitive single replace
                pattern = re.compile(re.escape(match), re.IGNORECASE)
                result, n = pattern.subn(replacement, result, count=1)
                if n == 0 and replacement:
                    result = result.rstrip() + " " + replacement
        elif kind in {"delete_span", "delete"} and match:
            result = result.replace(match, "", 1)
        elif kind in {"soft_bridge", "append", "bridge"} and replacement:
            if replacement not in result:
                result = (result.rstrip() + " " + replacement.strip()).strip()
        elif kind in {"prepend"} and replacement:
            if not result.startswith(replacement):
                result = (replacement.strip() + " " + result.lstrip()).strip()
        elif kind in {"set"}:
            result = replacement
    cleaned = polish_paragraph(_collapse_ws(result), max_chars=max(len(text or "") + 40, 480))
    if looks_garbage_fragment(cleaned):
        return ""
    return cleaned


# --- adjacent / cascade checks (deterministic core) --------------------------


def token_set(text: str) -> set[str]:
    return {t for t in re.findall(r"[a-z0-9']+", (text or "").lower()) if len(t) > 2}


def jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


# House idiom, matching app/world.py and app/setup_composer.py. It deliberately
# under-splits a sentence that ends inside a quotation mark ('He said "go."'),
# which costs a detection now and then and never mangles the prose.
# A title before a name is not a sentence end: "Dr. Beth" split into "Dr."
# and "Beth grabs a scalpel ...", the repeat pass dropped the second half and
# "With surprising speed for someone her age, Dr." shipped (#29, cc87dd29
# T13). Orthography, not meaning: the abbreviations that only ever stand
# before a name.
_TITLE_ABBREVIATIONS = (
    "Dr", "Mr", "Mrs", "Ms", "Mx", "Prof", "Capt", "Lt", "Sgt", "Cpl", "Pvt", "Col", "Gen", "Adm",
    "Cmdr", "Rev", "Fr", "Insp", "Det", "Supt", "Gov", "Sen", "Rep", "Hon", "Mt", "Ft", "St",
)
NOT_AFTER_TITLE = "".join(rf"(?<!\b{t}\.)" for t in _TITLE_ABBREVIATIONS)
_SENTENCE_SPLIT_RE = re.compile(NOT_AFTER_TITLE + r"(?<=[.!?])\s+")
_SENTENCE_NORM_RE = re.compile(r"[^a-z0-9 ]+")
_BLOCK_SPLIT_RE = re.compile(r"\n\s*\n")


def split_sentences(text: str) -> list[str]:
    return [s for s in (part.strip() for part in _SENTENCE_SPLIT_RE.split(text or "")) if s]


def _sentence_key(sentence: str) -> str:
    """Compare on words alone, so punctuation and casing cannot hide a repeat."""
    return " ".join(_SENTENCE_NORM_RE.sub(" ", (sentence or "").lower()).split())


def _shared_runs(sentence_key: str) -> set[str]:
    """Every REPEAT_SHARED_RUN_WORDS-word run in a sentence, for clause reuse."""
    words = sentence_key.split()
    if len(words) < REPEAT_SHARED_RUN_WORDS:
        return set()
    return {
        " ".join(words[i : i + REPEAT_SHARED_RUN_WORDS])
        for i in range(len(words) - REPEAT_SHARED_RUN_WORDS + 1)
    }


# Closed-class words, plus the few verbs that only hold a sentence together.
# A job title is not in this set. Titles are counted and then kept.
_STRUCTURE_WORDS = frozenset({
    "a", "an", "the",
    "and", "but", "or", "nor", "yet", "so",
    "if", "as", "because", "although", "though", "while", "when", "where",
    "whether", "once", "unless", "until",
    "of", "to", "in", "on", "at", "for", "with", "from", "by", "into",
    "over", "under", "about", "after", "before", "between", "through",
    "without", "within", "across", "around", "toward", "towards", "upon",
    "onto", "off", "out", "up", "down", "than", "then",
    "that", "this", "these", "those",
    "it", "its", "is", "are", "was", "were", "be", "been", "being", "am",
    "do", "does", "did", "have", "has", "had",
    "will", "would", "could", "should", "may", "might", "must", "can",
    "not", "no",
    "you", "your", "yours", "we", "our", "ours", "they", "them", "their",
    "he", "she", "him", "her", "his", "hers", "i", "me", "my",
    "who", "whom", "what", "which", "there", "here",
    "said", "says", "asked", "ask", "replied", "told",
})
_CONTENT_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")
# Uses already on the page before a later copy is removed.
WORD_REPEAT_CAP = 3
WORD_COUNT_LOOKBACK = 8


def count_content_words(texts: list[str]) -> dict[str, int]:
    """How many times each content word appears. Glue words are not counted."""
    counts: dict[str, int] = {}
    for text in texts:
        for match in _CONTENT_WORD_RE.finditer(str(text or "")):
            word = match.group(0).lower()
            if len(word) < 2 or word in _STRUCTURE_WORDS:
                continue
            counts[word] = counts.get(word, 0) + 1
    return counts


def narration_keep_words(
    context: dict[str, Any] | None,
    result: dict[str, Any] | None = None,
) -> tuple[set[str], set[str]]:
    """
    Names are never filtered. Job titles are counted elsewhere and also never
    filtered. A title is not a link to one record.

    Names include the names of powers: the player's abilities and skills
    (proficiencies are mirrored into skills), abilities an NPC or an item
    carries, and ones a turn just gained or changed. They used to be left out,
    so a power named in more than WORD_REPEAT_CAP recent scenes had its words
    hidden from the sampler and came out half-written.
    """
    names: set[str] = set()
    titles: set[str] = set()

    def add_name(value: Any) -> None:
        for match in _CONTENT_WORD_RE.finditer(str(value or "")):
            word = match.group(0).lower()
            if len(word) >= 2:
                names.add(word)

    def add_title(value: Any) -> None:
        for match in _CONTENT_WORD_RE.finditer(str(value or "")):
            word = match.group(0).lower()
            if len(word) >= 2 and word not in _STRUCTURE_WORDS:
                titles.add(word)

    packets: list[dict[str, Any]] = []
    if isinstance(context, dict):
        packets.append(context)
    if isinstance(result, dict):
        packets.append(result)
    for packet in packets:
        player = packet.get("player") if isinstance(packet.get("player"), dict) else {}
        for key in ("name", "public_name"):
            add_name(player.get(key))
        add_title(player.get("title"))
        alias = packet.get("active_player_alias")
        if isinstance(alias, dict):
            add_name(alias.get("name"))
        for alias in packet.get("player_aliases") or []:
            if isinstance(alias, dict):
                add_name(alias.get("name"))
        current = packet.get("current_location")
        if isinstance(current, dict):
            add_name(current.get("name"))
        for location in packet.get("locations") or []:
            if not isinstance(location, dict):
                continue
            add_name(location.get("name"))
            for npc in location.get("npcs") or []:
                if isinstance(npc, dict):
                    add_name(npc.get("name"))
                    add_title(npc.get("role"))
        for npc in packet.get("npcs") or []:
            if isinstance(npc, dict):
                add_name(npc.get("name"))
                add_title(npc.get("role"))
                _add_power_names(npc.get("abilities"), add_name)
        for item in packet.get("inventory") or []:
            if isinstance(item, dict):
                add_name(item.get("name"))
                _add_power_names(item.get("granted_abilities"), add_name)
                _add_power_names(item.get("enchantments"), add_name)
        for item in packet.get("inventory_changes") or []:
            if isinstance(item, dict):
                add_name(item.get("name"))
        for key in ("abilities", "skills", "ability_updates", "skill_changes"):
            _add_power_names(packet.get(key), add_name)
    return names, titles


def _add_power_names(entries: Any, add_name: Callable[[Any], None]) -> None:
    """Ability, skill or enchantment names from a list of rows or plain names."""
    if not isinstance(entries, list):
        return
    for entry in entries:
        if isinstance(entry, dict):
            add_name(entry.get("name") or entry.get("skill") or entry.get("ability_name"))
        elif isinstance(entry, str):
            add_name(entry)


def words_past_cap(
    counts: dict[str, int] | None,
    *,
    names: set[str] | None = None,
    titles: set[str] | None = None,
    cap: int = WORD_REPEAT_CAP,
) -> list[str]:
    """
    Content words the middle should hide on the next reply.

    This list is for the sampler, before a word is chosen. It does not edit
    a reply that has already been written. Names and job titles are never
    on the list. A title still counts; it is just never hidden.
    """
    kept_names = {word.lower() for word in (names or set())}
    kept_titles = {word.lower() for word in (titles or set())}
    blocked: list[str] = []
    for word, seen in sorted((counts or {}).items(), key=lambda item: (-item[1], item[0])):
        low = str(word or "").lower()
        if seen <= cap or not low:
            continue
        if low in _STRUCTURE_WORDS or low in kept_names or low in kept_titles:
            continue
        blocked.append(low)
    return blocked


def _is_speech_fragment(sentence: str) -> bool:
    """An unclosed quote opener or a line that trails off: '"Twelve gold...'."""
    text = str(sentence or "").strip()
    quotes = sum(text.count(mark) for mark in ('"', "“", "”"))
    return quotes % 2 == 1 or text.endswith(("...", "…"))


def _stem(word: str) -> str:
    """Fold the common inflections together: grows/growing/grown stay apart, grows/growing meet."""
    w = word.lower().strip("'-")
    if len(w) > 5 and w.endswith("ing"):
        w = w[:-3]
    elif len(w) > 4 and w.endswith("ed"):
        w = w[:-2]
    elif len(w) > 4 and w.endswith("es"):
        w = w[:-2]
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    if len(w) > 4 and w.endswith("e"):
        w = w[:-1]
    return w


def content_stems(text: str) -> set[str]:
    """Content words of a sentence, inflection folded, glue words out."""
    out: set[str] = set()
    for match in _CONTENT_WORD_RE.finditer(str(text or "")):
        word = match.group(0).lower()
        # "what's", "it's", "you're": the glue word under the contraction
        # (7B run 24, T2: "what'" counted as a shared content word).
        word = re.sub(r"['’](?:s|re|m|ll|ve|d|t)$", "", word)
        if len(word) < 3 or word in _STRUCTURE_WORDS:
            continue
        out.add(_stem(word))
    return out


def is_near_restatement(a: str, b: str) -> bool:
    """Same sentence re-worded: content stems overlap REPEAT_STEM_MATCH or more."""
    sa, sb = content_stems(a), content_stems(b)
    if len(sa) < REPEAT_STEM_MIN or len(sb) < REPEAT_STEM_MIN:
        return False
    return jaccard(sa, sb) >= REPEAT_STEM_MATCH


_QUOTE_SPAN_RE = re.compile(r'"([^"]+)"|\u201c([^\u201d]+)\u201d')


def _quote_marks(text: str) -> int:
    return sum(str(text or "").count(mark) for mark in ('"', "\u201c", "\u201d"))


def quoted_spans(text: str) -> list[str]:
    """Every quoted line in a passage, quotes removed."""
    return [
        (m.group(1) or m.group(2) or "").strip()
        for m in _QUOTE_SPAN_RE.finditer(str(text or ""))
        if (m.group(1) or m.group(2) or "").strip()
    ]


def _speech_key(text: str) -> str:
    """Like _sentence_key, but "isn't" stays one word so contractions do not pad runs.

    An entity code is not a word said (7B run 6, T4: '"..., Oldfield [[B]]. ..."'
    read as a reworded player line only because of the code)."""
    folded = re.sub(r"\[\[[A-Za-z0-9]{1,4}\]\]", " ", str(text or ""))
    folded = re.sub(r"['\u2019]", "", folded.lower())
    return " ".join(_SENTENCE_NORM_RE.sub(" ", folded).split())


def _speech_runs(text: str) -> set[str]:
    words = _speech_key(text).split()
    runs: set[str] = set()
    for i in range(len(words) - SPEECH_SHARED_RUN_WORDS + 1):
        run = words[i : i + SPEECH_SHARED_RUN_WORDS]
        if sum(1 for w in run if w not in _STRUCTURE_WORDS and len(w) > 2) >= SPEECH_RUN_MIN_CONTENT:
            runs.add(" ".join(run))
    return runs


# Unlike split_sentences, also splits after a closing quote ('...soon." She
# turns'), so a spoken line and the narration after it are separate units.
# A lowercase word after the quote is its attribution ('?" she asks') and stays.
_UNIT_SPLIT_RE = re.compile(NOT_AFTER_TITLE + r'(?<=[.!?])\s+|(?<=[.!?]["\u201d])\s+(?=[A-Z"\u201c])')
UNIT_SPLIT_RE = _UNIT_SPLIT_RE


# A quotation's own tag after a capital: '"What brings you here, traveler?"
# Wyatt [[C]] asks, not looking up from his work.' (integ-r4 T2). Grammar, not
# a verb list: the clause is only its speaker (a name, with a title or code, or
# he/she/they) and one verb, which takes no object of its own because the
# quotation is what it says. "Wyatt turns away." and "Wyatt says nothing." are
# sentences of their own.
_TAG_OPENING = (
    r"^(?:(?:[A-Z][\w'’-]*\.?\s+){0,2}(?!(?:You|Your|The|A|An|It|Its|This|That|There)\b)[A-Z][\w'’-]*"
    r"(?:\s*\[\[[A-Za-z0-9]{1,4}\]\])?|He|She|They)"
    r"\s+(?:[a-z]+ly\s+)?[a-z][a-z'’-]*"
)
_OWN_TAG_RE = re.compile(_TAG_OPENING + r"(?=\s*(?:[,.!?…]|$))")
# A sentence that opens like a tag and goes on with only a place or a manner
# ('Beth [[B]] asks from the doorway.', 'Wyatt [[C]] runs to the door.'): the
# text alone cannot say which it is. Its speaker is a known person (a coded
# name) or a pronoun, and its verb takes no object ('He looks you over' is a
# sentence); the prepositions are grammar, not a list of meanings.
_TAG_OPENING_RE = re.compile(
    r"^(?:(?:[A-Z][\w'’-]*\.?\s+){0,2}[A-Z][\w'’-]*\s*\[\[[A-Za-z0-9]{1,4}\]\]|He|She|They)"
    r"\s+(?:[a-z]+ly\s+)?[a-z][a-z'’-]*"
    r"(?:\s*(?:[,.!?…]|$)|\s+(?:from|at|to|in|on|by|near|toward|towards|across|over|behind|beside|through|into|"
    r"under|without|with|before|after)\b)"
)


def _quote_only(unit: str) -> bool:
    outside = _QUOTE_SPAN_RE.sub(" ", str(unit or ""))
    outside = re.sub(r"\[\[[A-Za-z0-9]{1,4}\]\]", " ", outside)
    return bool(quoted_spans(unit)) and not outside.strip(" \t\n,.;:!?…—–-")


def tag_follows(units: list[str], index: int) -> bool:
    """units[index] is a quotation alone and the next unit may be its tag.

    A dropper that takes such a quotation would leave 'Beth asks from the
    doorway.' with nothing said (#29), so it keeps the line instead: a
    repeated line is style, a bare tag is broken prose.
    """
    if index + 1 >= len(units) or not _quote_only(units[index]):
        return False
    # Only a line that ends on ? or ! takes a tag after a capital; '"Fine."
    # Beth turns away.' is a finished line and a new sentence.
    if not re.search(r"[?!…][\"”]\s*$", str(units[index])):
        return False
    after = str(units[index + 1] or "")
    return not _quote_marks(after) and bool(_TAG_OPENING_RE.match(after))


def speech_units(block: str) -> list[str]:
    """Sentences, but a quotation that spans several sentences stays one unit,
    and a quotation keeps its own tag ('"Q?" Wyatt asks, ...'), so a line that
    goes takes its tag with it and never leaves it bare (#29)."""
    units: list[str] = []
    pending = ""
    parts = (part.strip() for part in _UNIT_SPLIT_RE.split(str(block or "")))
    for sentence in (part for part in parts if part):
        if not pending and units and _quote_only(units[-1]) and not _quote_marks(sentence) and _OWN_TAG_RE.match(sentence):
            units[-1] = f"{units[-1]} {sentence}"
            continue
        pending = f"{pending} {sentence}".strip() if pending else sentence
        if _quote_marks(pending) % 2 == 0:
            units.append(pending)
            pending = ""
    if pending:
        units.append(pending)
    return units


def speech_repeats(earlier_speech: list[str], speech: str, *, mostly_new_stays: bool = False) -> bool:
    """True when a spoken line restates one already spoken (shared run or re-worded).

    ``mostly_new_stays`` (lines from an earlier scene): a shared run in a line
    that is mostly new is no repeat.
    """
    runs = _speech_runs(speech)
    # A short line said again word for word (7B run 10, T2-T3: "Very well,
    # then. What do you have to offer?") has too few content words for a run.
    whole = _speech_key(speech)
    whole_ok = len(whole.split()) >= SPEECH_WHOLE_LINE_MIN_WORDS
    new_stems = content_stems(speech)
    for prev in earlier_speech:
        if runs & _speech_runs(prev):
            # A shared phrase in a mostly new line is no repeat: "... The
            # guild's got a contract for a shipwreck off the northern coast,
            # something with a cargo of rare goods" shared "a cargo of rare
            # goods" with the turn before and lost the job's offer (8B run 38, T2).
            if not mostly_new_stays or not new_stems or len(new_stems & content_stems(prev)) * 2 >= len(new_stems):
                return True
        if whole_ok and _speech_key(prev) == whole:
            return True
        if is_near_restatement(prev, speech):
            return True
    return False


def _pasted_line(unit: str, earlier_speech: list[str]) -> bool:
    """An unquoted sentence that is mostly an earlier spoken line, word for word."""
    words = _speech_key(unit).split()
    if len(words) < 6:
        return False
    # The narrator speaks to "you"; a sentence in the first person outside
    # quotes is someone's speech ("You see a ship moored at the dock" is not).
    if not re.search(r"\b(?:I|I'm|I'll|me|my|we|we're|we'll|us|our|ours|ourselves)\b", unit):
        return False
    runs = _speech_runs(unit)
    if not any(runs & _speech_runs(prev) for prev in earlier_speech):
        return False
    # A reply stored as two lines can come back as one sentence.
    said = {w for prev in earlier_speech for w in _speech_key(prev).split()}
    return sum(1 for w in words if w in said) >= 0.7 * len(words)


def drop_repeated_speech(paragraphs: list[str]) -> tuple[list[str], list[str]]:
    """
    Remove a spoken line that restates a line from an earlier paragraph.

    Works on whole quotations, so a reply that runs over several sentences is
    kept or dropped as one piece and never leaves an unclosed quote behind.
    Lines inside one paragraph are not compared with each other.
    """
    seen: list[str] = []
    kept_paragraphs: list[str] = []
    dropped: list[str] = []
    for para in paragraphs:
        pending: list[str] = []
        kept_blocks: list[str] = []
        for block in _BLOCK_SPLIT_RE.split(str(para or "")):
            kept_units: list[str] = []
            units = speech_units(block)
            for index, unit in enumerate(units):
                spans = quoted_spans(unit)
                if not spans or _quote_marks(unit) % 2 or tag_follows(units, index):
                    kept_units.append(unit)
                    continue
                speech = " ".join(spans)
                if seen and speech_repeats(seen, speech):
                    dropped.append(unit)
                    continue
                pending.append(speech)
                kept_units.append(unit)
            block_text = " ".join(kept_units).strip()
            if block_text:
                kept_blocks.append(block_text)
        seen.extend(pending)
        kept_paragraphs.append("\n\n".join(kept_blocks).strip())
    return kept_paragraphs, dropped


_UNIT_NOT_A_NAME = frozenset({"He", "She", "They", "It", "The", "A", "An", "His", "Her", "Their", "Its", "You", "Your"})


def drop_speech_said_before(
    paragraphs: list[str],
    earlier_speech: list[str],
    earlier_units: list[str] = (),
    player_input: str = "",
    earlier_codes: list[str] | None = None,
    unit_codes: dict[str, str] | None = None,
) -> tuple[list[str], list[str]]:
    """
    Remove a spoken line that restates one from an earlier scene (playtest #78).

    drop_repeated_speech only compares lines inside one turn. Live, Bertram's
    T10 reply came back word for word in T12, and '"Understood," Juliana says,
    nodding.' from T9 opened T12 again. A unit goes when its speech restates an
    earlier line (shared run or re-worded) or the whole unit is one already
    written. The player's own lines are never dropped here.
    """
    quotes = player_quotes(player_input)
    unit_keys = {key for key in (_speech_key(u) for u in earlier_units or ()) if len(key.split()) >= 3}
    # Who said each earlier line, when known (Saltmarrow #78, T7: Philippa's
    # "The customs bell," was cut because Una had said those words). A line is
    # a repeat of the same person's line; with either speaker unknown, of anyone's.
    codes = list(earlier_codes or [])
    pairs = [
        (str(s), str(codes[i] if i < len(codes) else "") or "")
        for i, s in enumerate(earlier_speech or ())
        if str(s or "").strip()
    ]
    earlier = [s for s, _c in pairs]
    speakers = {" ".join(k.split()): str(v or "").upper() for k, v in (unit_codes or {}).items()}
    if not earlier and not unit_keys:
        return list(paragraphs), []
    kept_paragraphs: list[str] = []
    dropped: list[str] = []
    for para in paragraphs:
        kept_blocks: list[str] = []
        for block in _BLOCK_SPLIT_RE.split(str(para or "")):
            kept_units: list[str] = []
            units = speech_units(block)
            for index, unit in enumerate(units):
                spans = quoted_spans(unit)
                outside = _QUOTE_SPAN_RE.sub(" ", unit)
                # Someone's earlier line pasted in as narration, quotes and all
                # gone: "The work is always a gamble, flat-runner, but the
                # weather is on our side for once." (7B run 29, T10, Osric's T9 line).
                if not spans and not _quote_marks(unit) and earlier and _pasted_line(unit, earlier):
                    dropped.append(unit)
                    continue
                if (
                    not spans
                    or _quote_marks(unit) % 2
                    or all(_is_player_line(s, quotes) for s in spans)
                    or _PLAYER_SPEECH_VERB_RE.search(outside)
                    or tag_follows(units, index)
                ):
                    kept_units.append(unit)
                    continue
                speech = " ".join(spans)
                # A whole unit said before goes only when it is that person's
                # line: a named speaker ('"Understood," Juliana says') or speech
                # long enough to be theirs. '"Yes," she says.' is anyone's answer.
                named = any(w not in _UNIT_NOT_A_NAME for w in re.findall(r"\b[A-Z][a-z][\w'-]*", outside))
                whole = _speech_key(unit) in unit_keys and (named or len(speech.split()) >= SPEECH_RUN_MIN_CONTENT)
                who = speakers.get(" ".join(unit.split()), "")
                # A line with no tag of its own has no speaker but a guess (the
                # last person named): Avice's T6 lines came back untagged in a
                # Wait, were credited to the last name in the prose, and were
                # never compared with hers (7B run 27, T7). Untagged, it is a
                # repeat of anyone's recent line.
                if who and not named and not _OTHER_SPEAKER_TAG_RE.search(outside):
                    who = ""
                against = [s for s, c in pairs if not who or not c or c.upper() == who] if who else earlier
                if whole or (against and speech_repeats(against, speech, mostly_new_stays=True)):
                    dropped.append(unit)
                    continue
                kept_units.append(unit)
            block_text = " ".join(kept_units).strip()
            if block_text:
                kept_blocks.append(block_text)
        kept_paragraphs.append("\n\n".join(kept_blocks).strip())
    return kept_paragraphs, dropped


# A sentence of a spoken line said again in a later scene (#78, cc87dd29 T8/T9).
# Compared sentence by sentence, so a line stitched from two earlier lines
# counts. Only near-identical sentences: the same words, or for a sentence of
# LINE_REPEAT_RESKIN_WORDS or more, all but one word in the same order (T9's
# 'enemy' -> 'hostile'). A short stock line with one word changed ('I don't
# know what you want.' after '... what you mean.') is a new line (round 2).
LINE_REPEAT_MIN_WORDS = 4
LINE_REPEAT_RESKIN_WORDS = 8
LINE_REPEAT_SHARE = 0.6


def _said_sentences(text: str) -> list[str]:
    return [s for s in (_speech_key(p) for p in _SENTENCE_SPLIT_RE.split(str(text or ""))) if s]


def _sentence_said_before(key: str, earlier: list[list[str]]) -> bool:
    from difflib import SequenceMatcher

    words = key.split()
    if len(words) < LINE_REPEAT_MIN_WORDS:
        return False
    for prev in earlier:
        if prev == words:
            return True
        if len(words) < LINE_REPEAT_RESKIN_WORDS or abs(len(prev) - len(words)) > 1:
            continue
        matched = sum(block.size for block in SequenceMatcher(None, prev, words, autojunk=False).get_matching_blocks())
        if max(len(prev), len(words)) - matched <= 1:
            return True
    return False


def drop_lines_from_earlier_scenes(
    paragraphs: list[str], earlier_speech: list[str], player_input: str = ""
) -> tuple[list[str], list[str]]:
    """
    Remove spoken sentences that repeat a sentence spoken in an earlier scene,
    whoever says them now (#78, cc87dd29: Beth's T8 and T9 lines were, word for
    word, the line T7's prose had given the player).

    drop_speech_said_before compares whole lines and, by design, one person's
    line with that person's own; a reply rebuilt from two earlier lines and a
    line moved to another speaker both got through. Here each sentence inside
    a quotation is compared with each sentence of the earlier scenes' lines.
    A quotation that is mostly repeats goes whole with its unit; one that only
    holds a repeated sentence of its own loses that sentence and keeps the
    rest. The player's own typed words are never dropped. Short sentences
    ('What the hell?') may echo.
    """
    quotes = player_quotes(player_input)
    earlier = [s.split() for line in earlier_speech or () for s in _said_sentences(line)]
    earlier = [w for w in earlier if len(w) >= LINE_REPEAT_MIN_WORDS]
    if not earlier:
        return list(paragraphs), []
    out: list[str] = []
    dropped: list[str] = []
    for para in paragraphs:
        kept_blocks: list[str] = []
        for block in _BLOCK_SPLIT_RE.split(str(para or "")):
            kept_units: list[str] = []
            units = speech_units(block)
            for index, unit in enumerate(units):
                spans = quoted_spans(unit)
                if not spans or _quote_marks(unit) % 2 or any(_is_player_line(s, quotes) for s in spans):
                    kept_units.append(unit)
                    continue
                pieces = [(p, _speech_key(p)) for span in spans for p in _SENTENCE_SPLIT_RE.split(span) if p.strip()]
                said = [p for p, key in pieces if _sentence_said_before(key, earlier)]
                if not said:
                    kept_units.append(unit)
                    continue
                total = sum(len(key.split()) for _p, key in pieces) or 1
                repeated = sum(len(_speech_key(p).split()) for p in said)
                if repeated >= LINE_REPEAT_SHARE * total and not tag_follows(units, index):
                    dropped.append(unit)
                    continue
                # Only part of it was said before: those sentences go from
                # inside the quotation, the new words stay.
                trimmed = unit
                for p in said:
                    trimmed = re.sub(r"\s*" + re.escape(p.strip()), "", trimmed, count=1)
                trimmed = re.sub(r'(["“])\s+', r"\1", trimmed)
                # Never a bare tag or an emptied quotation ('"," she says').
                if (
                    quoted_spans(trimmed)
                    and _quote_marks(trimmed) % 2 == 0
                    and len(quoted_spans(trimmed)) == len(spans)
                    and all(re.search(r"\w", s) for s in quoted_spans(trimmed))
                ):
                    dropped.extend(p.strip() for p in said)
                    kept_units.append(trimmed)
                else:
                    kept_units.append(unit)
            block_text = " ".join(kept_units).strip()
            if block_text:
                kept_blocks.append(block_text)
        out.append("\n\n".join(kept_blocks).strip())
    if dropped and not any(p.strip() for p in out):
        return list(paragraphs), []
    return out, dropped


def drop_untold_name(text: str, names: list[str]) -> tuple[str, list[str]]:
    """
    Take the player's name out of one quoted line said by someone who was never
    told it (playtest #78: '"What can I do for you, Bartholomew?"'). Only the
    name said to the player goes: ', Bartholomew?' becomes '?', and a leading
    'Bartholomew, ' goes with the next word capitalised.
    """
    forms = [str(n) for n in names or () if len(str(n or "")) >= 3]
    if not forms:
        return text, []
    alternatives = "|".join(re.escape(n) for n in sorted(forms, key=len, reverse=True))
    trailing = re.compile(r",\s*(?:" + alternatives + r")\b(?=\s*[.!?,…]|\s*$)")
    leading = re.compile(r"^(\s*)(?:" + alternatives + r")\s*,\s*")
    removed: list[str] = []

    def _fix_body(body: str) -> str:
        new = trailing.sub("", body)
        lead = leading.match(new)
        if lead:
            rest = new[lead.end():]
            new = lead.group(1) + rest[:1].upper() + rest[1:]
        if new != body:
            removed.append(body)
        return new

    def _fix(match: re.Match[str]) -> str:
        if match.group(1) is not None:
            return '"' + _fix_body(match.group(1)) + '"'
        return "“" + _fix_body(match.group(2)) + "”"

    out = re.sub(r'"([^"]+)"|“([^”]+)”', _fix, str(text or ""))
    # A line that was only the name leaves nothing to say (Saltmarrow #108:
    # '"Isk Tarrow," Jocosa repeats' shipped as '"" Jocosa repeats'). The empty
    # quote goes, with the speech tag that only carried it.
    out = re.sub(
        r'(?:""|“”)\s*(?:[A-Z][\w\'’-]*(?:\s+[A-Z][\w\'’-]*)?\s+'
        r"(?:repeats|says|said|echoes|murmurs|whispers|asks|replies|answers|tries)\b,?\s*(?:and\s+)?)?([a-z]?)",
        lambda m: m.group(1).upper(),
        out,
    )
    return out, removed


def _echo_pieces(block: str) -> list[str]:
    """Sentences of a block, also split after a closing quote, never merged."""
    return [p.strip() for p in _UNIT_SPLIT_RE.split(str(block or "")) if p and p.strip()]


def last_line(text: str, limit: int = 160) -> str:
    """The last sentence of a paragraph, at most `limit` characters, cut at a word."""
    blocks = [b for b in _BLOCK_SPLIT_RE.split(str(text or "").strip()) if b.strip()]
    pieces = _echo_pieces(_collapse_ws(blocks[-1])) if blocks else []
    line = pieces[-1] if pieces else ""
    if len(line) > limit:
        line = line[-limit:].split(" ", 1)[-1]
    return line


# How many of the previous paragraph's closing sentences a new paragraph may not open with.
TAIL_ECHO_SENTENCES = 2


def drop_tail_echo_openers(paragraphs: list[str]) -> tuple[list[str], list[str]]:
    """
    Drop a paragraph's opening sentences when they restate the last sentences
    of the paragraph before it (playtest #29).

    Live, a beat told to continue from the previous tail opened by repeating
    it: 'He leans in, his voice low.' closed one paragraph and opened the next.
    Those are short lines, below the length the turn-wide repeat pass compares,
    so this rule ignores length but only fires at a paragraph boundary, on an
    exact match. A short echo anywhere else is left alone.

    Returns (paragraphs, dropped) with the input's length.
    """
    out: list[str] = []
    dropped: list[str] = []
    previous = ""
    for para in paragraphs:
        text = str(para or "")
        if previous.strip() and text.strip():
            prev_blocks = [b for b in _BLOCK_SPLIT_RE.split(previous.strip()) if b.strip()]
            tail = {
                key
                for key in (_sentence_key(p) for p in _echo_pieces(prev_blocks[-1])[-TAIL_ECHO_SENTENCES:])
                if len(key.split()) >= 2
            }
            blocks = [b for b in _BLOCK_SPLIT_RE.split(text.strip()) if b.strip()]
            pieces = _echo_pieces(blocks[0])
            count = 0
            while count < min(len(pieces), TAIL_ECHO_SENTENCES) and _sentence_key(pieces[count]) in tail:
                count += 1
            if count:
                head = pieces[:count]
                rest = " ".join(pieces[count:]).strip()
                # The echo opened a quotation the rest goes on with: give the
                # rest its opening mark back, so no closer is left orphaned.
                if rest and _quote_marks(rest) % 2 and not _quote_marks(blocks[0]) % 2:
                    rest = ("\u201c" if any("\u201c" in h for h in head) else '"') + rest
                dropped.extend(head)
                if rest:
                    blocks[0] = rest[0].upper() + rest[1:] if rest[0].islower() else rest
                else:
                    blocks.pop(0)
                text = "\n\n".join(blocks).strip()
        out.append(text)
        if text.strip():
            previous = text
    return out, dropped


def drop_repeated_sentences(paragraphs: list[str]) -> tuple[list[str], list[str]]:
    """
    Remove any sentence already said earlier in the same turn, however far back.

    The pair walker above only ever compares a paragraph with the one directly
    above it, and it scores whole paragraphs. Both choices miss the shape that
    actually reaches players: a paragraph that repeats one sentence verbatim and
    then adds a fresh one, which dilutes the paragraph-level overlap below the
    reject bar while reading as an obvious stutter.

    Returns (paragraphs, dropped_sentences). The first list is the same length
    as the input, with "" where a paragraph was nothing but repeats, so callers
    holding parallel data (segment labels) stay aligned.
    """
    original = list(paragraphs)
    paragraphs, echo_dropped = drop_tail_echo_openers(list(paragraphs))
    paragraphs, speech_dropped = drop_repeated_speech(list(paragraphs))
    speech_dropped = echo_dropped + speech_dropped
    seen_keys: set[str] = set()
    seen_tokens: list[set[str]] = []
    seen_stems: list[set[str]] = []
    seen_runs: set[str] = set()
    kept_paragraphs: list[str] = []
    dropped: list[str] = list(speech_dropped)

    for para in paragraphs:
        kept_blocks: list[str] = []
        # Paragraph breaks inside a single segment are structure, not noise.
        for block in _BLOCK_SPLIT_RE.split(str(para or "")):
            kept_sentences: list[str] = []
            # Pieces end at a closing quote too, so the narration after a line
            # is judged apart from it (#29, cc87dd29 T13: 'deadly intentions
            # here today?" With surprising speed ...' went whole and left the
            # quotation open).
            for sentence in _echo_pieces(block):
                key = _sentence_key(sentence)
                if len(key) < REPEAT_MIN_CHARS:
                    # Short lines are exempt from the near-match tests, not from
                    # an exact repeat: "Twelve gold..." opened the same reply
                    # three times in one turn because it was 12 characters.
                    # Complete short lines ("I know," he said.) may echo; a
                    # repeated fragment -- an unclosed quote or a trailing
                    # ellipsis -- is the model restarting the same reply.
                    fragment = _is_speech_fragment(sentence)
                    if fragment and len(key.split()) >= 2 and key in seen_keys:
                        dropped.append(sentence)
                        continue
                    if fragment and len(key.split()) >= 2:
                        seen_keys.add(key)
                    kept_sentences.append(sentence)
                    continue
                if _quote_marks(sentence) % 2:
                    # Part of a quotation that runs over sentences: dropping
                    # it would leave half a line. The speech passes judge it.
                    kept_sentences.append(sentence)
                    continue
                if key in seen_keys:
                    dropped.append(sentence)
                    continue
                tokens = token_set(sentence)
                if any(jaccard(tokens, prev) >= REPEAT_NEAR_MATCH for prev in seen_tokens):
                    dropped.append(sentence)
                    continue
                runs = _shared_runs(key)
                if runs & seen_runs:
                    dropped.append(sentence)
                    continue
                # Re-worded restatement. Only a sentence with balanced quotes,
                # so dropping it can never leave half a quotation behind.
                stems = content_stems(sentence)
                if (
                    _quote_marks(sentence) % 2 == 0
                    and len(stems) >= REPEAT_STEM_MIN
                    and any(
                        len(prev) >= REPEAT_STEM_MIN and jaccard(stems, prev) >= REPEAT_STEM_MATCH
                        for prev in seen_stems
                    )
                ):
                    dropped.append(sentence)
                    continue
                seen_keys.add(key)
                seen_tokens.append(tokens)
                seen_stems.append(stems)
                seen_runs |= runs
                kept_sentences.append(sentence)
            block_text = " ".join(kept_sentences).strip()
            if block_text:
                kept_blocks.append(block_text)
        kept_paragraphs.append("\n\n".join(kept_blocks).strip())

    # A turn that repeated itself end to end still has to say something.
    if original and not any(p.strip() for p in kept_paragraphs):
        first = str(original[0] or "").strip()
        if first:
            return [first] + [""] * (len(original) - 1), []

    return kept_paragraphs, dropped


def check_adjacent_paragraphs(earlier: str, later: str) -> dict[str, Any]:
    """
    Deterministic pair check. Returns pass/issues/edit_ops.
    LLM consolidator can refine later; this catches doubling and empty drift.
    """
    issues: list[dict[str, str]] = []
    edit_ops: list[dict[str, Any]] = []
    e = (earlier or "").strip()
    l = (later or "").strip()

    if not l:
        return {
            "pass": False,
            "issues": [{"type": "empty", "detail": "Later paragraph is empty."}],
            "edit_ops": [{"target": "later", "op": "set", "with": e[:180] and "The moment continues without repeating itself." or "The scene holds."}],
        }

    # Near-duplicate paragraphs — request full rewrite, never shred mid-sentence.
    if e and (l == e or (len(l) > 40 and l in e) or (len(e) > 40 and e in l)):
        issues.append({"type": "double", "detail": "Later paragraph duplicates earlier text."})
        edit_ops.append({"target": "later", "op": "rewrite", "with": ""})

    overlap = jaccard(token_set(e), token_set(l))
    if e and overlap >= OVERLAP_REJECT:
        issues.append(
            {
                "type": "double",
                "detail": f"High lexical overlap with previous paragraph ({overlap:.0%}).",
            }
        )
        edit_ops.append({"target": "later", "op": "rewrite", "with": ""})

    if looks_truncated(l) or looks_garbage_fragment(l):
        issues.append({"type": "truncated", "detail": "Later paragraph is truncated or a garbage fragment."})
        edit_ops.append({"target": "later", "op": "rewrite", "with": ""})

    # Simple simultaneous dual-intent heuristic
    dual_pairs = [
        ("buy", "flee"),
        ("attack", "rest"),
        ("sleep", "run"),
        ("give", "steal"),
    ]
    l_low = l.lower()
    for a, b in dual_pairs:
        if a in l_low and b in l_low and "then" not in l_low and "before" not in l_low and "after" not in l_low:
            issues.append(
                {
                    "type": "dual_intent",
                    "detail": f"Paragraph tries to do '{a}' and '{b}' without sequencing.",
                }
            )
            edit_ops.append(
                {
                    "target": "later",
                    "op": "soft_bridge",
                    "with": f"First the {a} resolves; only then does the {b} become possible.",
                }
            )
            break

    # Contradiction stubs (presence)
    if e and re.search(r"\b(gone|left|departed|dead)\b", e, re.I) and re.search(r"\b(still here|remains|stands nearby|is present)\b", l, re.I):
        issues.append({"type": "contradiction", "detail": "Earlier text removed someone/something that later text still presents."})
        edit_ops.append({"target": "later", "op": "soft_bridge", "with": "Only traces remain of what was already gone."})

    passed = not issues
    return {"pass": passed, "issues": issues, "edit_ops": edit_ops, "overlap": round(overlap, 3) if e else 0.0}


def cascade_fix_pairs(paragraphs: list[str], max_edits: int = DEFAULT_MAX_PAIR_EDITS) -> tuple[list[str], list[dict[str, Any]]]:
    """
    Walk pairs forward. On hard doubles/truncation, drop the later paragraph
    rather than surgical-delete into fragments.
    Returns (paragraphs, pair_reports).
    """
    texts = [p for p in paragraphs if _collapse_ws(p)]
    reports: list[dict[str, Any]] = []
    if len(texts) < 2:
        return texts, reports

    i = 1
    while i < len(texts):
        edits = 0
        while edits <= max_edits:
            result = check_adjacent_paragraphs(texts[i - 1], texts[i])
            reports.append({"pair": [i - 1, i], "direction": "forward", **result, "edit_round": edits})
            if result.get("pass"):
                break
            issue_types = {
                str(iss.get("type") or "")
                for iss in (result.get("issues") or [])
                if isinstance(iss, dict)
            }
            ops = [op for op in result.get("edit_ops") or [] if str(op.get("target") or "later") == "later"]
            if "double" in issue_types or "truncated" in issue_types or any(
                str(op.get("op") or "").lower() in {"rewrite", "drop", "reject"} for op in ops
            ):
                # Prefer dropping the later duplicate over shredding it.
                reports.append(
                    {
                        "pair": [i - 1, i],
                        "direction": "forward_drop",
                        "pass": False,
                        "issues": result.get("issues") or [],
                        "edit_ops": [{"target": "later", "op": "drop"}],
                        "edit_round": edits,
                    }
                )
                texts.pop(i)
                i -= 1
                break
            if not ops:
                break
            edited = apply_edit_ops(texts[i], ops)
            if not edited or looks_garbage_fragment(edited):
                texts.pop(i)
                i -= 1
                break
            texts[i] = edited
            edits += 1
        i += 1

    return texts, reports


def consolidate_scene_heuristic(paragraphs: list[str], ledger: NarrationLedger) -> list[str]:
    """
    Lightweight whole-stack pass without LLM:
    - polish truncations
    - drop garbage fragments and near-duplicates
    Full LLM consolidator plugs in later as consolidate_fn.
    """
    cleaned: list[str] = []
    for para in paragraphs:
        text = polish_paragraph(para, max_chars=560)
        if not text or looks_garbage_fragment(text):
            ledger.record_attempt(
                "consolidate",
                len(cleaned),
                {"drop_garbage": True},
                str(para)[:200],
                "rejected",
                issues=["garbage_or_truncated"],
            )
            continue
        if cleaned:
            # Against every earlier paragraph, not just the previous one. A
            # paragraph that repeats the opening is no better than one that
            # repeats its neighbour, and the model reaches back more than one
            # step whenever a scene runs long.
            tokens = token_set(text)
            duplicate_of = None
            best_overlap = 0.0
            for earlier in cleaned:
                ov = jaccard(token_set(earlier), tokens)
                contained = (len(text) > 40 and text in earlier) or (len(earlier) > 40 and earlier in text)
                if ov >= OVERLAP_DROP or contained:
                    duplicate_of = earlier
                    best_overlap = max(best_overlap, ov)
                    break
                best_overlap = max(best_overlap, ov)
            if duplicate_of is not None:
                ledger.record_attempt(
                    "consolidate",
                    len(cleaned),
                    {"drop_duplicate_of": duplicate_of[:120], "overlap": round(best_overlap, 3)},
                    text,
                    "rejected",
                    issues=["duplicate_of_earlier"],
                )
                continue
            # Strip leading echo of previous opener (first 8 words)
            prev_open = " ".join(cleaned[-1].split()[:8]).lower()
            this_open = " ".join(text.split()[:8]).lower()
            if prev_open and this_open == prev_open and len(text.split()) > 12:
                rest = " ".join(text.split()[8:]).lstrip(" ,;:—-")
                if rest:
                    text = rest[0].upper() + rest[1:] if rest[0].islower() else rest
        cleaned.append(text)
    if not cleaned and paragraphs:
        seed = polish_paragraph(paragraphs[0], max_chars=560)
        cleaned = [seed if seed and not looks_garbage_fragment(seed) else "The scene holds, waiting for the next clear choice."]
    return cleaned


# --- briefs + orchestrator ---------------------------------------------------


# Reply status for every beat after the one that answers the player (playtest
# #5): each beat used to get the player's line as fresh input and answered it
# again.
REPLY_GIVEN_NOTE = (
    "The reply to the player's line is already given in an earlier paragraph. "
    "Do not answer it again or restate it. Move forward: a consequence, a new "
    "pressure, or something else that happens next."
)
_SPEECH_INTENT_RE = re.compile(
    r"^\s*(?:i\s+)?(?:say|says|said|ask|asks|tell|tells|reply|replies|answer|answers|"
    r"shout|shouts|yell|yells|whisper|whispers|call|calls|mutter|mutters)\b",
    re.IGNORECASE,
)
_DSL_DIRECTIVE_LINE_RE = re.compile(r"^\s*(?:FOCUS|CAST|SCENE)\b.*$", re.MULTILINE)


def player_quotes(player_input: str) -> list[str]:
    """What the player said aloud, as typed. These words belong to the player."""
    text = str(player_input or "")
    if text.startswith("__"):
        return []
    # Engine notes ride on the input after a blank line; only the player's own part counts.
    own = re.split(r"\n\s*\n", text, maxsplit=1)[0]
    return [q for q in quoted_spans(own) if len(q.split()) >= 2]


def player_spoke(player_input: str) -> bool:
    text = str(player_input or "")
    if text.startswith("__"):
        return False
    return bool(player_quotes(text)) or bool(_SPEECH_INTENT_RE.match(text))


_PLAYER_SPEECH_VERB_RE = re.compile(
    r"\byou(?:\s+\w+ly)?\s+(?:say|said|tell|told|ask|asked|reply|replied|answer|answered|"
    r"snap|snapped|growl|growled|mutter|muttered|add|added|continue|continued|warn|warned|"
    r"call|called|shout|shouted|whisper|whispered|speak|spoke|spit|spat|sneer|sneered|"
    r"retort|retorted|declare|declared|state|stated|insist|insisted|repeat|repeated|"
    r"press|pressed|begin|began|start|started|finish|finished|let|bark|barked|hiss|hissed|"
    r"suggest|suggested|offer|offered|explain|explained|murmur|murmured|counter|countered)\b"
    r"|\byour\s+(?:words|voice|question|retort|reply|threat|remark)\b"
    # A gesture as the tag, right before the line: 'You nod, "Just a few things
    # to attend to. Thanks for the offer, Kit."' (7B run 31, T5).
    r"|\byou(?:\s+\w+ly)?\s+(?:nod|nodded|smile|smiled|shrug|shrugged|grin|grinned|laugh|laughed|sigh|sighed|"
    r"chuckle|chuckled|wave|waved)(?:\s+[\w'’]+){0,3}?,(?=\s*(?:[\"“]|$))",
    re.IGNORECASE,
)


def _is_player_line(span: str, quotes: list[str]) -> bool:
    """A quoted line that carries the player's own words."""
    if not quotes:
        return False
    key = _speech_key(span)
    for quote in quotes:
        runs = _speech_runs(quote)
        if runs and runs & _speech_runs(span):
            return True
        qkey = _speech_key(quote)
        if not runs and len(qkey.split()) >= 2 and qkey in key:
            return True
        # A piece of the typed line said word for word is still the player's:
        # the prose split "I track well and I throw fire. I accept the job: I
        # will drive the bandits off the crossroads. What will the wardens pay
        # me when it is done?" over two quotations, the second half shares no
        # five-word run of content words, and the scene was cut at it as a
        # line put to the player, losing the guard's offer (magic stage
        # 2026-11-18, T7).
        if len(key.split()) >= 4 and f" {key} " in f" {qkey} ":
            return True
    return False


def _slice_has_npc_speech(piece: str, quotes: list[str]) -> bool:
    """Someone other than the player speaks in this part of the draft."""
    for unit in speech_units(piece):
        spans = quoted_spans(unit)
        if not spans or all(_is_player_line(s, quotes) for s in spans):
            continue
        if _PLAYER_SPEECH_VERB_RE.search(unit):
            continue
        return True
    return False


def player_words_misattributed(text: str, quotes: list[str]) -> bool:
    """
    True when a paragraph puts the player's quoted words in a quotation that is
    not given to the player (playtest #6: the player's threat came out of an
    NPC's mouth). The player saying them -- "you say", "you snap" -- is fine.
    """
    if not quotes:
        return False
    units = speech_units(_collapse_ws(str(text or "").replace("\n", " ")))
    for index, unit in enumerate(units):
        for span in quoted_spans(unit):
            if not _is_player_line(span, quotes):
                continue
            around = unit + " " + (units[index - 1] if index else "")
            if not _PLAYER_SPEECH_VERB_RE.search(around):
                return True
    return False


# Speech verbs that attribute a quotation to the player. Narrower than
# _PLAYER_SPEECH_VERB_RE, which also lists action verbs (offer, press, let,
# add) that would claim an NPC's line in "You offer the coin. 'Fair,' she says."
_YOU_SAID_RE = re.compile(
    r"\byou(?:\s+\w+ly)?\s+(?:say|said|ask|asked|reply|replied|answer|answered|mutter|muttered|"
    r"whisper|whispered|shout|shouted|murmur|murmured|retort|retorted|snap|snapped|growl|growled|"
    r"hiss|hissed|speak|spoke|insist|insisted|declare|declared|"
    # 7B run 5 (#86): '"Warin Croft," you repeat' (T88), 'You explain, "..."'
    # (T82) and 'you call out, "..."' (T38) went unread as the player's lines.
    r"repeat|repeated|explain|explained|call\s+out|called\s+out|tell|told|respond|responded|"
    r"remark|remarked|admit|admitted|comment|commented|"
    # 7B run 13, T3: '"I need to know, Reeve," you press, your voice firm'.
    r"press|pressed|demand|demanded|urge|urged|counter|countered|add|added|continue|continued|"
    # 7B run 20, T4: '"Is this Thaddeus?" you inquire' and 'You state, "..."'.
    r"inquire|inquired|enquire|enquired|state|stated|offer|offered|suggest|suggested|venture|ventured|"
    # 7B run 9: '"I'll check with the old man first," you decide' (T4) and
    # '"Thanks, Hal," you call back, "I'll be careful."' (T2).
    r"decide|decided|resolve|resolved|agree|agreed|promise|promised|announce|announced|vow|vowed|"
    r"call\s+back|called\s+back|"
    # 8B run 150, T32: '"I didn't mean to," you start, but Mabel cuts you off'
    # went unread, and the scene ran on past the player's invented line.
    r"start|started|begin|began|manage|managed|blurt|blurted|stammer|stammered|falter|faltered|"
    r"protest|protested|plead|pleaded|breathe|breathed|cut\s+in|interject|interjected|"
    # 7B run 11, T2: 'You read the details aloud: "Lifting supplies ..."' chose a job for the player.
    r"read\s+(?:[\w'’]+\s+){0,3}?(?:aloud|out\s+loud)|read\s+out)\b"
    # A gesture as the tag right before the line: 'You nod, "Just a few things
    # to attend to. Thanks for the offer, Kit."' (7B run 31, T5).
    r"|\byou(?:\s+\w+ly)?\s+(?:nod|nodded|smile|smiled|shrug|shrugged|grin|grinned|laugh|laughed|sigh|sighed|"
    r"chuckle|chuckled|wave|waved)(?:\s+[\w'’]+){0,3}?,(?=\s*(?:[\"“]|$))",
    re.IGNORECASE,
)
# The player's "you" carried over "and" to a speech verb right before the line:
# 'You stride up to the innkeeper, Jasper Wayfarer, and with a flourish of
# your hand declare, "The guard O was never here at all."' (cheat100 T71: the
# player's T69 line put back in their mouth on a turn that only asked for
# work). The tag is the grammar of the one sentence, so no one else may be a
# subject between "you" and the verb. A bare "You then ask, ..." is left to the
# readings that already judge it (7B run 5, T51: a voiced request kept).
_YOU_AND_SAID_RE = re.compile(
    r"^you\b(?:(?!\b(?:who|whom|whose|which|he|she|they|it)\b)[^\"“”.!?])*?"
    r"\band\b(?:(?!\b(?:who|whom|whose|which|he|she|they|it)\b)[^\"“”.!?]){0,60}?"
    r"\b(?:say|ask|declare|announce|proclaim|exclaim|reply|answer|whisper|shout|call\s+out|mutter|murmur|"
    r"state|insist|explain|add|demand|remark|respond|tell\s+\w+)\s*[,:]?\s*[\"“]",
    re.IGNORECASE,
)
# Someone else's speech tag in the same unit: the line is theirs.
_OTHER_SAID_RE = re.compile(
    r"\b(?:says|asks|replies|answers|mutters|whispers|shouts|calls|growls|snaps|adds|continues|"
    r"tells|warns|explains|murmurs|counters|insists|presses|barks|hisses|grunts|laughs|sighs|offers)\b",
    re.IGNORECASE,
)
# The player asked to speak without giving the words ("I ask him about the
# docks"): the narration may voice it, so nothing can be checked word for word.
_INDIRECT_SPEECH_RE = re.compile(
    r"\b(?:say|says|said|ask|asks|asked|tell|tells|told|reply|replies|answer|answers|shout|yell|"
    r"whisper|call|calls|mutter|greet|greets|explain|explains|argue|plead|beg|begs|demand|demands|"
    r"question|inquire|enquire|talk|talks|speak|speaks|chat|thank|thanks|apologi[sz]e|promise|agree|"
    r"refuse|insist|warn|offer|request|introduce|haggle|bargain|negotiate|persuade|convince|lie|joke|"
    r"threaten|respond|mention|admit|confess|suggest|reassure|comfort|accuse|discuss|inform)\w*\b",
    re.IGNORECASE,
)
# The same word as a noun is not the player speaking (7B Saltmarrow #97, T81:
# "toward where the whisper came from" let the prose give the player '"What's
# in there?" you ask', since no line was checked).
_SPEECH_NOUN_LEAD_RE = re.compile(
    r"\b(?:the|a|an|this|that|his|her|their|its|my|your|our|some|any|no|whose)\s+(?:\w+\s+)?$",
    re.IGNORECASE,
)


def asks_to_speak(own: str) -> bool:
    """The player's line asks to speak without giving the words ("I ask him about the docks")."""
    text = str(own or "")
    for match in _INDIRECT_SPEECH_RE.finditer(text):
        if not _SPEECH_NOUN_LEAD_RE.search(text[: match.start()][-40:]):
            return True
    return False


def _outside_quotes(unit: str) -> str:
    return _QUOTE_SPAN_RE.sub(" ", str(unit or ""))


def _words_from_player(span: str, own: str, quotes: list[str]) -> bool:
    """The quoted words come from what the player typed (quoted, or plainly)."""
    if quotes and _is_player_line(span, quotes):
        return True
    if quotes:
        # The player said their words in quotes; the narrated part of their
        # line is acts, not speech (7B run 17, T5: '"That looks useful," you
        # say' shared "look" with "I look around the passage" and was kept).
        own = " ".join(quotes)
    # The name a line is said to is not the player's words (7B run 13, T3:
    # '"Thank you, Reeve," you say' shared only "Reeve" with the typed line
    # and was kept as theirs).
    core = _VOCATIVE_START_RE.sub("", _VOCATIVE_END_RE.sub("", str(span or "").rstrip(" ,;:—-")))
    # A name alone is not the player's words: '"Is this Thaddeus?" you inquire'
    # shared only "Thaddeus" with the typed question (7B run 20, T4).
    core = re.sub(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z][\w'’-]*", " ", core)
    stems = content_stems(core) if core.strip() else content_stems(span)
    if stems:
        shared = len(stems & content_stems(own))
        # With typed quotes one shared word is not enough: '"Flat-runner. My
        # name is Isk. But what's in it for me?"' shared only "name" with
        # "...what's your name?" (7B run 28, T6).
        # Short lines too: '"I'll take it."' shared only "take" with "how much
        # does it take off?" and stood as the player's acceptance (8B run 136, T3).
        if quotes and shared < 2:
            return False
        return shared * 2 >= len(stems)
    words = set(_speech_key(span).split())
    return bool(words) and words <= set(_speech_key(own).split())


_FIRST_PERSON_RE = re.compile(r"\b(?:I|I'm|I’m|I've|I’ve|I'll|I’ll|I'd|I’d|my|me|mine)\b")
_TO_PLAYER_RE = re.compile(r"\b(?:you|your|you're|you’re|you've|you’ve|lass|lad)\b", re.I)


def _reworded_sentence(sentence: str, quote: str) -> bool:
    """One sentence that says the typed line in other words: most of its content words are the line's."""
    from difflib import SequenceMatcher

    said, typed = content_stems(sentence), content_stems(quote)
    if len(said) < 3 or len(typed) < 3:
        return False
    shared = said & typed
    if len(shared) * 2 >= max(len(said), len(typed)):
        return True
    return SequenceMatcher(None, _speech_key(sentence), _speech_key(quote)).ratio() >= 0.7


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=[.!?])\s+", str(text or "").strip(), maxsplit=1)[0]


def _asks_the_player(quote: str) -> bool:
    """The quotation ends on a question put to the player ('You're a bit hurt there. What happened?')."""
    text = str(quote or "").strip().rstrip("\"'”’ ")
    return text.endswith("?") and bool(_TO_PLAYER_RE.search(text))


_CAPITAL_YOU_TAG_RE = re.compile(
    r"([?!,][\"”])\s+You\s+(ask|asks|asked|say|says|said|reply|replied|answer|answered|add|added|"
    r"inquire|inquired|state|stated|offer|offered|counter|countered|press|pressed|demand|demanded)\b"
)
_GREETING_WORDS = frozenset({
    "morning", "evening", "afternoon", "good", "well", "yes", "no", "aye", "nay", "hello", "welcome", "ah", "oh",
    "sir", "madam", "friend", "traveler", "traveller", "stranger", "lad", "lass", "listen", "look", "now", "so",
})
_CODE_TAG = r"(?:\s*\[\[[A-Za-z0-9]{1,4}\]\])?"
_VOCATIVE_END_RE = re.compile(r",\s*([A-Z][\w'’-]+)" + _CODE_TAG + r"\s*[.!?]*\s*$")
_VOCATIVE_START_RE = re.compile(r"^\s*([A-Z][\w'’-]+)" + _CODE_TAG + r"\s*,")


def _addressed_name(span: str, before: str) -> str:
    """
    The name a quotation is said to ('Thanks, Oldfield.'), when that person is
    the one who spoke in the block before it (named first there, as its
    subject). Someone only spoken about there ('Oldfield turns to Isolde.')
    is not: the reply to them may be anyone's.
    """
    subject = next(
        (w for w in re.findall(r"\b[A-Z][\w'’-]+", before or "") if w not in {"The", "A", "An", "You", "Your", "He", "She", "They", "It", "His", "Her"}),
        "",
    )
    if not subject:
        return ""
    # The name may close the first sentence of a longer line: "Thanks, Idony.
    # I'll head there right away." (7B run 20, T1).
    first = re.split(r"(?<=[.!?])\s+", str(span or "").strip(), maxsplit=1)[0]
    for text in (span, first):
        for pattern in (_VOCATIVE_END_RE, _VOCATIVE_START_RE):
            match = pattern.search(text)
            if match and match.group(1) == subject:
                return subject
    return ""


def _drop_vocative(span: str, name: str) -> str:
    """The quotation without the name it is said to."""
    text = re.sub(rf",\s*{re.escape(name)}{_CODE_TAG}(?=\s*[.!?]*\s*$)", "", span)
    return re.sub(rf"^\s*{re.escape(name)}{_CODE_TAG}\s*,\s*", "", text)


def _drop_invented_spans(unit: str, keep) -> tuple[str, list[str]]:
    """The unit without the quotations ``keep`` refuses, and those quotations as dropped text."""
    gone: list[str] = []
    out = str(unit or "")
    for match in reversed(list(_QUOTE_SPAN_RE.finditer(out))):
        span = (match.group(1) or match.group(2) or "").strip()
        if keep(span):
            continue
        gone.append(match.group(0))
        start = match.start()
        lead = re.search(r"[\s,;:—-]*$", out[:start])
        start = lead.start() if lead else start
        out = out[:start] + out[match.end():]
    out = out.rstrip(" ,;:—-")
    if out and out[-1] not in ".!?\"”":
        out += "."
    return out, list(reversed(gone))


# Engine turns in which the player has done and said nothing yet.
# A Wait or Sleep is silent too (7B run 18, T9: a night's sleep became a
# working day - she woke, walked to the pier, said "Of course, Captain" and
# loaded a ship she never chose to).
SILENT_TURN_PREFIXES = ("__opening_scene_request__", "__continue_scene_request__", "__wait_request__")


# A sentence whose subject is someone else doing something to the player: "The
# guard eyes you", "An old woman studies you".
_OTHER_ACTS_ON_YOU_RE = re.compile(
    r"(?:the|a|an)\s+[a-z]+(?:\s+[a-z]+)?\s+(?:[a-z]+ly\s+)?[a-z]+s\s+(?:at\s+)?you\b", re.I
)


def _names_someone(unit: str) -> bool:
    """The sentence brings in a person other than the player: a he/she/they or a name past its first word."""
    text = str(unit or "").strip()
    return bool(
        re.search(r"\b(?:he|she|they|him|his|her|them|someone|somebody)\b|\b(?:a|the)\s+voice\b", text, re.I)
        or re.search(r"(?<!^)(?<![.!?]\s)\b[A-Z][a-z]+", text)
        # "You hand over the rope, and the captain inspects it" (7B run 5, T21).
        or re.search(r"[,;]\s*(?:and|as|while|but)\s+(?:the|a|an)\s+[a-z]+(?:\s+[a-z]+)?\s+[a-z]+s\b", text)
    )


def _voices_the_player(line: str, own_stems: set[str]) -> bool:
    """A voiced line says what the player's line asked to say, not a story of its own.

    One shared word let '"Yes. The barrels and the crate are still sealed, but
    the fish and rum were already taken. I don't know who took them, but I
    think it's someone who knew about the shipment."' stand for "tell Eda I
    found the Black Tide's cargo ... three barrels, two crates and a bundle of
    salted fish and rum" (8B run 153, T6). Half its words have to be the
    player's.
    """
    said = content_stems(line)
    if not said or not own_stems:
        return False
    return len(said & own_stems) * 2 >= len(said)


def drop_invented_player_speech(
    paragraphs: list[str],
    player_input: str,
    *,
    says: Callable[[str], "bool | None"] | None = None,
    voices: Callable[[str, str], "bool | None"] | None = None,
) -> tuple[list[str], list[str]]:
    """
    Remove quotations the narration gives the player when the player did not
    say them (playtest #30).

    A quotation is the player's when it is tagged "you say/ask/..." in its
    own unit, continues straight on from such a line, or stands in a dialogue
    paragraph that opens on the player's action and holds nothing but that
    action and untagged quotation, as a reply to someone who spoke before it
    in the narration. Without an earlier line from someone else, that shape
    is the other person opening ("You step up to the counter. 'What can I get
    you?'"), so it stays. It is invented when its words are not in
    what the player typed. When the player asked to speak without giving the
    words, the prose may voice that request: a line on the player's subject
    stays, and for an asked question the first question; the other lines the
    prose gave the player go (7B run 5, #86, T41: "ask him what he'll pay"
    became five invented lines of haggling). For any other indirect speech
    the first voiced line stays too. Whole units go, so no half quote is left.
    Returns (paragraphs, dropped) with the input's length.

    ``says`` and ``voices`` are the small asks of app/player_agency (#30,
    cc87dd29 T7 and T14). ``says(unit)``: a quotation with "you" right beside
    it whose tag word the speech-verb list does not hold ('"You're not the
    enemy," you confirm'); yes makes it the player's line. ``voices(own,
    line)``: on a turn that asked to speak without the words, whether a line
    with no words of the request in it is what the player chose to say; it
    is decided before the length rule ('"I'm looking for work if you've got
    something," you add' for "i say hi"). A yes keeps the line; it is dropped
    only when a second question also says no (AgencyAsks.voices). An unclear
    answer keeps the old rule.
    """
    from app.player_agency import you_beside_quote

    raw = str(player_input or "")
    # The opening and a Continue are turns the player has not acted in: every
    # line the prose gives them is invented (7B run 10, T0: '"Good morn," you
    # say ... "Is there work to be done today?"' and an offer of her reckoner).
    silent = raw.startswith(SILENT_TURN_PREFIXES)
    if not raw.strip() or (raw.startswith("__") and not silent):
        return list(paragraphs), []
    own = "" if silent else re.split(r"\n\s*\n", raw, maxsplit=1)[0]
    quotes = [] if silent else player_quotes(raw)
    voiced = not quotes and asks_to_speak(own)
    own_stems = content_stems(own) if voiced else set()
    asked = voiced and bool(re.search(r"\b(?:ask|asks|asked|inquire|enquire|question)\w*\b", own, re.I))
    voicing_kept = False  # the one line that voices an indirect request
    said_by_player: set[str] = set()  # content stems of the player's lines kept so far
    out: list[str] = []
    dropped: list[str] = []
    other_spoke = False  # someone else has a line earlier in this narration
    prev_outside = ""  # the words outside speech in the block before this one
    prev_spoke = False  # and whether it held speech
    prev_last_quote = ""  # and the last quotation in it
    prev_by_player = False  # and whether that speech was the player's
    for para in paragraphs:
        kept_blocks: list[str] = []
        # '"...for me?" You ask, eyeing him' (7B run 28, T6): a capital "You"
        # after the closing quote starts a new sentence, so the line read as
        # untagged. The tag belongs to the quote (and is lower case there).
        para = _CAPITAL_YOU_TAG_RE.sub(lambda m: m.group(1) + " you " + m.group(2), str(para or ""))
        for block in _BLOCK_SPLIT_RE.split(str(para or "")):
            units = speech_units(block.strip())
            if not units:
                continue
            bare = [not _outside_quotes(u).strip(" ,.;:!?\u2014-") for u in units]
            # Dialogue paragraph by convention: the player's action, then their line.
            lead = 0
            while lead < len(units) and not quoted_spans(units[lead]) and re.match(r"^you\b", units[lead], re.I):
                lead += 1
            if not lead:
                # A narrator sentence that brings in no one else may come first:
                # 'The guild is not known for its generosity ... You step closer,
                # your voice low. "I need to work."' (8B run 48, T1).
                first_quote = next((i for i, u in enumerate(units) if quoted_spans(u)), -1)
                back = first_quote
                while back > 0 and re.match(r"^you\b", units[back - 1], re.I) and not quoted_spans(units[back - 1]):
                    back -= 1
                if 0 < back < first_quote and not any(_names_someone(u) for u in units[:first_quote]):
                    lead = first_quote
                # The player's own thoughts, then a bare line: 'The offer hangs
                # between you ... You know the Wrecked Reach ... "I'll take it."'
                # (8B run 136, T3). No he/she/they before it: only the player is there.
                elif first_quote > 0 and all(bare[first_quote:]) and any(
                    re.search(r"\byou\b", u, re.I) for u in units[:first_quote]
                ) and not any(
                    re.search(r"\b(?:he|she|they|his|her|their|him|them)\b", _outside_quotes(u), re.I)
                    # Someone else acting on the player is no thought of
                    # theirs: 'The guard eyes you appraisingly ... "A bold
                    # claim ..."' is the guard's answer, and dropping it lost
                    # his job offer (magic stage 2026-11-18, T7).
                    or _OTHER_ACTS_ON_YOU_RE.match(_outside_quotes(u).strip())
                    for u in units[:first_quote]
                ):
                    lead = first_quote
            # A paragraph opening on a bare first-person quote after another's
            # line, whose only narration is the player's own beat ('"I found a
            # few things ..." You pause, the weight of the words settling.
            # "It wasn't the guild's name."'), is the player answering (8B run
            # 150, T91: a whole invented answer stood and the scene ran on).
            opens_on_quote = bool(
                other_spoke and prev_spoke and not prev_by_player and not voiced and len(units) > 1
                and quoted_spans(units[0]) and bare[0]
                and all(bare[i] for i, u in enumerate(units) if quoted_spans(u))
                and any(not quoted_spans(u) for u in units)
                and all(re.match(r"^you\b", u, re.I) for u in units if not quoted_spans(u))
                and not any(_names_someone(u) for u in units if not quoted_spans(u))
                and _FIRST_PERSON_RE.search(" ".join(quoted_spans(units[0])))
            )
            players_block = (other_spoke and 0 < lead < len(units) and all(bare[lead:])) or opens_on_quote
            # No one but the player in the sentences before the line: theirs even
            # for a voiced request, where the paragraph guess is otherwise off.
            alone = players_block and not any(_names_someone(u) for u in units[:lead])
            # On a turn the player has not acted in, "You approach Millicent,
            # your purpose clear. 'Millicent, I need to know when the tide will
            # turn.'" is the player speaking: a line after their own action that
            # opens by calling someone by name (7B run 14, T0).
            if silent and not players_block and 0 < lead < len(units) and all(bare[lead:]):
                called = _VOCATIVE_START_RE.match(" ".join(quoted_spans(units[lead])))
                name = called.group(1) if called else ""
                players_block = bool(
                    name
                    and name.lower() not in _GREETING_WORDS
                    and re.search(rf"\b{re.escape(name)}\b", _outside_quotes(" ".join(str(p) for p in paragraphs)))
                )
            # A line alone in its block, untagged, said to the person who spoke
            # just before by name, is the player answering them (7B run 6, T9:
            # 'Oldfield gives you a nod. "Well, you've earned this."' then
            # '"Thanks, Oldfield."'). Their name is not the player's words.
            addressed = ""
            if other_spoke and prev_spoke and not voiced and len(units) == 1 and bare[0]:
                addressed = _addressed_name(" ".join(quoted_spans(units[0])), prev_outside)
            # The same line with the player's own acts around it (7B run 20,
            # T1: 'You nod. "Thanks, Idony. I'll head there right away." You
            # start walking towards the inn'): one untagged quotation, nothing
            # but "You ..." acts before and after it.
            elif other_spoke and prev_spoke and not voiced and len(units) > 1:
                quoted_at = [i for i, u in enumerate(units) if quoted_spans(u)]
                if len(quoted_at) == 1:
                    q = quoted_at[0]
                    if (
                        bare[q]
                        and q == lead
                        and q + 1 < len(units)
                        and re.match(r"^you\b", units[q + 1], re.I)
                    ):
                        addressed = _addressed_name(" ".join(quoted_spans(units[q])), prev_outside)
            # A line alone in its block, untagged, answering in the first person
            # a question someone just put to the player is the player answering
            # (7B run 18, T7: '"You're a bit hurt there. What happened?"' then
            # '"I fell into a crate of broken pots. ... Can I start tomorrow?"').
            # On a voiced turn too ("tell Eda I found the cargo"): the reply is
            # the player's, and is then judged as the voicing (8B run 153, T6).
            answering = bool(
                not addressed and other_spoke and prev_spoke and not prev_by_player
                and len(units) == 1 and bare[0]
                and _asks_the_player(prev_last_quote)
                # Anywhere in the line: '"Not since the storm. I've been
                # tracking the tides"' answers in its second sentence (run 23, T1).
                and _FIRST_PERSON_RE.search(" ".join(quoted_spans(units[0])))
            )
            prev_outside = " ".join(_outside_quotes(u) for u in units)
            prev_spoke = any(quoted_spans(u) for u in units)
            prev_last_quote = (quoted_spans(units[-1]) or [""])[-1] if prev_spoke else ""
            kept_units: list[str] = []
            player_turn = False
            dropped_here = len(dropped)
            for index, unit in enumerate(units):
                spans = quoted_spans(unit)
                if not spans or _quote_marks(unit) % 2:
                    kept_units.append(unit)
                    player_turn = False
                    continue
                outside = _outside_quotes(unit)
                tagged = bool(_YOU_SAID_RE.search(outside)) and not _OTHER_SAID_RE.search(
                    _YOU_SAID_RE.sub(" ", outside)
                )
                if not tagged and _YOU_AND_SAID_RE.match(unit.strip()) and not _OTHER_SAID_RE.search(outside):
                    tagged = True
                if (
                    not tagged
                    and says is not None
                    and not _OTHER_SAID_RE.search(outside)
                    and you_beside_quote(unit)
                    and not all(_words_from_player(span, own, quotes) for span in spans)
                ):
                    tagged = bool(says(unit))
                # For a voiced request only tagged lines count: the dialogue-paragraph
                # guess read Roger's appraisal as the player's (run 5, T20).
                if answering and not tagged and not _OTHER_SAID_RE.search(outside):
                    if all(_words_from_player(span, own, quotes) for span in spans):
                        kept_units.append(unit)
                    elif voiced and not voicing_kept and _voices_the_player(" ".join(spans), own_stems):
                        voicing_kept = True
                        kept_units.append(unit)
                    else:
                        dropped.append(unit)
                    player_turn = True
                    continue
                if addressed and not tagged and not _OTHER_SAID_RE.search(outside):
                    if all(
                        (quotes and _is_player_line(span, quotes))
                        or (_drop_vocative(span, addressed).strip(" ,.!?")
                            and _words_from_player(_drop_vocative(span, addressed), own, quotes))
                        for span in spans
                    ):
                        kept_units.append(unit)
                    else:
                        dropped.append(unit)
                    player_turn = True
                    continue
                # After the player's own action, a line that calls someone by
                # name with only a gesture after it is the player's (7B run 17,
                # T5: 'You take the chisel ... "Thanks. I'll use it well. What
                # about you, Madoc? Any leads?" he shrugs'): Madoc does not ask
                # himself about Madoc.
                gesture_player = False
                close = max(unit.rfind('"'), unit.rfind("”"))
                gesture_tail = bool(re.match(r"\s*,?\s*(?:he|she|they)\s+[a-z]+", unit[close + 1:])) if close >= 0 else False
                if (
                    gesture_tail and not tagged and other_spoke and 0 < lead <= index
                    and not _OTHER_SAID_RE.search(outside)
                ):
                    called = re.search(r",\s*([A-Z][\w'’-]+)\s*[?.!]", " ".join(spans))
                    name = called.group(1) if called else ""
                    gesture_player = bool(
                        name
                        and name.lower() not in _GREETING_WORDS
                        and re.search(rf"\b{re.escape(name)}\b", _outside_quotes(" ".join(str(p) for p in paragraphs)))
                    )
                if tagged or gesture_player or (bare[index] and (player_turn or (players_block and (not voiced or alone)))):
                    player_turn = True
                    stems = content_stems(" ".join(spans))
                    if stems and said_by_player and len(stems & said_by_player) >= 0.8 * len(stems):
                        # Said once is said: '"Then tell me what it is, and what
                        # it pays," you say' after the typed line was already
                        # given in full (8B run 10, T3) repeats the player.
                        dropped.append(unit)
                    elif all(_words_from_player(span, own, quotes) for span in spans):
                        kept_units.append(unit)
                        said_by_player.update(stems)
                        # With no words typed, this line is the voicing (8B run 49, T1).
                        voicing_kept = voicing_kept or voiced
                    elif tagged and quotes and len(spans) > 1 and any(_is_player_line(s, quotes) for s in spans):
                        # The player's own line with an invented half after the tag
                        # (7B run 9, T2: '"Thanks, Hal," you call back, "I'll be
                        # careful."'): the invented half goes, the typed half stays.
                        trimmed, gone = _drop_invented_spans(unit, lambda s: _is_player_line(s, quotes))
                        kept_units.append(trimmed)
                        dropped.extend(gone)
                    elif voiced and not voicing_kept and _voices_the_player(" ".join(spans), own_stems):
                        # One line voices the request: "I need to speak with you
                        # about my debt" and then "I can work ... I'll do whatever
                        # it takes" both stood for "ask the tallyman what work
                        # he'll take" (8B run 48, T1).
                        voicing_kept = True
                        kept_units.append(unit)
                    elif voiced and not voicing_kept and voices is not None and (
                        heard := voices(own, " ".join(spans))
                    ) is not None:
                        if heard:
                            voicing_kept = True
                            kept_units.append(unit)
                        else:
                            dropped.append(unit)
                    elif voiced and not voicing_kept and (
                        ("?" in " ".join(spans)) if asked
                        # A told message voiced in other words is kept only when
                        # short; a long line with words of its own is the
                        # narrator's story in the player's mouth (8B run 153, T6).
                        else len(re.findall(r"[A-Za-z']+", " ".join(spans))) <= 12
                    ):
                        voicing_kept = True
                        kept_units.append(unit)
                    else:
                        dropped.append(unit)
                    continue
                player_turn = False
                other_spoke = True
                kept_units.append(unit)
            # Whose words closed this block: a question the player asked is not
            # one put to them (7B run 17, T5: Madoc's "I've got a few" answered
            # the player's own "Any leads on a job around here?").
            prev_by_player = player_turn
            # The beat that only led into a cut line goes with it: 'You leaned
            # forward. "What kind of job?"' left "You leaned forward." standing
            # alone as a paragraph (8B run 39, T2).
            if (
                len(dropped) > dropped_here
                and kept_units
                and kept_units == units[: len(kept_units)]
                and len(kept_units) <= lead
                and all(len(u.split()) <= 8 for u in kept_units)
                # Only the player's own gesture: a beat where someone else acts
                # ("and he gestures toward the water") or something changes hands
                # ("You take the coin and thank Emrys") carries the scene.
                and not any(
                    re.search(r"\b(?:he|she|they|it|him|her|them)\b|\s[A-Z][a-z]", u[1:])
                    or re.search(r"\b(?:take|took|accept|pocket|hand|give|gave|pay|paid|grab|stow)\w*\b", u, re.I)
                    for u in kept_units
                )
            ):
                try:
                    from app import turn_ledger

                    turn_ledger.note("player_words", "lead_in_beat_dropped", beat=" ".join(kept_units)[:160])
                except Exception:
                    pass
                kept_units = []
            block_text = " ".join(kept_units).strip()
            if block_text:
                kept_blocks.append(block_text)
        out.append("\n\n".join(kept_blocks).strip())
    if dropped and not any(p.strip() for p in out):
        return list(paragraphs), []
    return out, dropped


# Someone other than the player is the speaker of a quotation: "she says",
# "Verity [[H]] asks", "the clerk replies". Read in the text right around it.
_OTHER_SPEAKER_TAG_RE = re.compile(
    r"\b(?:he|she|they|it|[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*)*(?:\s*\[\[[A-Za-z0-9]+\]\])?|"
    r"the\s+\w+(?:\s+\w+)?)\s+(?:\w+ly\s+)?"
    r"(?:says|said|asks|asked|replies|replied|answers|answered|mutters|muttered|whispers|whispered|"
    r"shouts|shouted|calls|called|snaps|snapped|adds|added|continues|continued|repeats|repeated|"
    r"tells|told|warns|warned|explains|explained|murmurs|murmured|counters|countered|insists|insisted)\b"
)
# '," says Yolande Dunmore' -- the verb first.
_INVERTED_TAG_RE = re.compile(
    r"\s*,?\s*(?:says|said|asks|asked|replies|replied|calls|called|mutters|muttered|adds|added)\s+"
    r"(?:the\s+\w+|[A-Z][\w'’-]*)"
)
_SAID_SOFT_END_RE = re.compile(r"[.\s]+$")


def _quote_matches(span: str, quote: str) -> str:
    """'exact' when the player's words are all in the quotation, 'near' when reworded, else ''."""
    from difflib import SequenceMatcher

    q, s = _speech_key(quote), _speech_key(span)
    if not q or not s:
        return ""
    if q in s:
        return "exact"
    if SequenceMatcher(None, q, s).ratio() >= 0.6 or _is_player_line(span, [quote]):
        return "near"
    return ""


def _quote_part(span: str, quote: str) -> bool:
    """The quotation is a piece of the player's line: its words are the line's, but for one (a name said to them)."""
    words = _speech_key(span).split()
    line = set(_speech_key(quote).split())
    if not words or not (content_stems(span) & content_stems(quote)):
        return False
    return sum(1 for w in words if w not in line) <= 1 and len(words) >= 1


def _speaker_of(text: str, start: int, end: int, prev_end: int) -> str:
    """'player', 'other' or '' for the quotation text[start:end], from the words around it."""
    # The tag after the quotation, up to the end of its clause: '," she says, glancing at you.'
    tail = text[end:end + 120]
    stop = re.search(r'[.!?\n"“]', tail)
    tail = tail[: stop.start()] if stop else tail
    first: list[tuple[int, str]] = []
    mine = _YOU_SAID_RE.search(tail)
    theirs = _OTHER_SPEAKER_TAG_RE.search(tail) or _INVERTED_TAG_RE.match(tail)
    if mine:
        first.append((mine.start(), "player"))
    if theirs:
        first.append((theirs.start(), "other"))
    if first:
        return min(first)[1]  # the nearest tag is the speaker's
    # The lead-in before it, from the start of its sentence: 'You walk up to Roger and ask, "...'
    head_from = max(prev_end, text.rfind("\n", 0, start) + 1)
    head = text[head_from:start]
    cuts = list(re.finditer(r"[.!?][\"”]?\s+", head))
    if cuts:
        head = head[cuts[-1].end():]
    if not re.search(r"[,:]?\s*$", head) or not head.strip():
        return ""
    # "Hereward Treloar [[A]]'s words echo in your mind:" (7B run 17, T2): the
    # line is given to Hereward.
    if re.search(
        r"\b[A-Z][\w'’-]+(?:\s+[A-Z][\w'’-]+)?(?:\s*\[\[[A-Za-z0-9]{1,4}\]\])?['’]s\s+"
        r"(?:words|voice|reply|answer|warning|advice|question)\b[^.!?]{0,40}[:,]\s*$",
        head,
    ):
        return "other"
    lead = re.search(
        r"\b(?:say|says|said|ask|asks|asked|reply|replies|replied|answer|answers|answered|call\s+out|calls\s+out|"
        r"called\s+out|explain|explains|explained|add|adds|added|shout|shouts|shouted|tell|tells|told\s+\w+|"
        r"whisper|whispers|whispered|mutter|mutters|muttered|continue|continues|continued)\b[^,:]*[,:]?\s*$",
        head,
        re.I,
    )
    if not lead:
        return ""
    subject = head[: lead.start()]
    if re.match(r"\s*you\b", head, re.I) and not re.search(r"\b(?:he|she|they)\b", subject, re.I):
        return "player"
    if _OTHER_SPEAKER_TAG_RE.search(head[: lead.end()]) or re.match(r"\s*(?:he|she|they)\b", head, re.I):
        return "other"
    return ""


_RETELL_SPEECH_RE = re.compile(r"\byou\s+(?:\w+\s+){0,6}?(?:say|says|said|ask|asks|asked|tell|tells|told|reply|replies|answer|answers)\b", re.I)
_PERSON_SWAP = {"i": "you", "me": "you", "my": "your", "mine": "yours", "i'm": "you're", "i'll": "you'll", "i've": "you've"}


def _drop_retold_lines(body: str, quotes: list[str], own_line: str = "") -> tuple[str, list[str]]:
    """Drop the unquoted "you" sentences that only tell one of these lines: its
    words are the line's (I -> you), or it reports speech with most of its
    words from the player's line."""
    def key_of(text: str) -> set[str]:
        words = [_PERSON_SWAP.get(w, w) for w in re.findall(r"[a-z']+", text.lower().replace("’", "'"))]
        words += [w.replace("i'll", "you'll") for w in words]
        return {w for w in words if len(w) >= 3 or w == "you"} | ({"you'll"} if "will" in words else set())

    keys = [key_of(quote) for quote in quotes]
    whole = key_of(own_line) if own_line else set()
    dropped: list[str] = []
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", body):
        low = sentence.lower().replace("’", "'")
        if re.search(r"[\"“”]", sentence):
            out.append(sentence)
            continue
        if not re.match(r"\W*you\b", low):
            # A bare echo of a line: "The docks." after '"The docks, then. I will
            # take it," you say.' (8B run 128, T3).
            bits = {w for w in re.findall(r"[a-z']+", low) if len(w) >= 3} - {"the", "and"}
            if bits and len(re.findall(r"[a-z']+", low)) <= 3 and any(bits <= key for key in keys):
                dropped.append(sentence[:160])
            else:
                out.append(sentence)
            continue
        words = {w for w in re.findall(r"[a-z']+", low) if len(w) >= 3 or w == "you"} - {"you", "your", "the", "and"}
        if not words:
            out.append(sentence)
            continue
        hit = any(len(words & key) == len(words) for key in keys)
        if not hit and _RETELL_SPEECH_RE.search(sentence) and any(len(words & key) >= 2 for key in keys):
            told = len(words & (whole | set().union(*keys)))
            hit = told * 5 >= len(words) * 3
        if hit:
            dropped.append(sentence[:160])
        else:
            out.append(sentence)
    return " ".join(out), dropped


def _said_line(quotes: list[str]) -> str:
    """'"Words," you say.' for the player's quotes, in order."""
    parts: list[str] = []
    for index, quote in enumerate(quotes):
        q = quote.strip()
        if index == 0:
            # The tag goes with the line it follows: '"I owe the guild, not you
            # or Colm," you ask.' took "ask" from the question after it (8B run 2, T4-T10).
            verb = "ask" if "?" in q else "say"
            body = q if q[-1:] in "?!," else _SAID_SOFT_END_RE.sub("", q) + ","
            parts.append(f"“{body}” you {verb}.")
        else:
            parts.append(f"“{q}”")
    return " ".join(parts)


_OTHER_DOES_RE = re.compile(
    r"(?:(?<=^)|(?<=[.!?]\s)|(?<=[.!?][\"”]\s))(?P<subj>(?:He|She|They)|[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?(?:\s+\[\[[A-Z][A-Z0-9]{0,4}\]\])?)"
    r"\s+(?P<verb>[a-z]+?)(?P<inf>es|s)\b(?P<rest>[^.!?\"“”\n]*[.!?])"
)


# A bare pronoun opening a sentence with a past-tense verb: "She lunged forward ...".
_PRONOUN_DID_RE = re.compile(
    r"(?:(?<=^)|(?<=[.!?]\s)|(?<=[.!?][\"”]\s)|(?<=\n))(?:He|She|They)"
    r"\s+(?P<verb>[a-z]{3,}ed)\b(?P<rest>[^.!?\"“”\n]*[.!?])"
)


def player_acts_given_back(text: str, player_input: str) -> tuple[str, list[str]]:
    """The player's typed act told of "he"/"she"/a name, given back to "You", outside quotes (3e of
    keep_player_words, for every turn: it ran only when the player's line had a quote, so "She walks
    west ... Stookworth" for "I walk west along the road ... of Stookworth" stayed; full5 map T12)."""
    if not str(player_own_line(player_input) or "").strip():
        return str(text or ""), []
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", str(text or ""))
    given_all: list[str] = []
    for index in range(0, len(pieces), 2):
        pieces[index], given = _give_act_back(pieces[index], player_input)
        given_all.extend(given)
    return "".join(pieces), given_all


def _give_act_back(text: str, player_input: str) -> tuple[str, list[str]]:
    """Sentences where someone else does an act the player typed, given back to "You"."""
    acts = []
    for clause in re.split(r"[.!?;]|\band\b|,", _QUOTE_SPAN_RE.sub(" ", player_own_line(player_input))):
        m = re.match(r"\s*(?:(?:I|then)\s+)?(?:\w+ly\s+)?([a-z]{3,})\b(.*)$", clause.strip())
        if m and len(content_stems(m.group(2))) >= 2:
            acts.append((m.group(1).lower(), content_stems(m.group(2))))
    if not acts:
        return text, []
    given: list[str] = []

    def _fix(match: re.Match[str]) -> str:
        subj, verb = match.group("subj"), match.group("verb")
        if subj.split()[0] in ("The", "A", "An", "It", "You", "Your", "This", "That"):
            return match.group(0)
        # Working beside the player is their own act: "Dunstan sets another
        # trap beside yours" stays.
        if re.search(r"\b(?:another|too|also|as\s+well|beside|alongside|his\s+own|her\s+own|their\s+own|you|yours)\b",
                     match.group("rest"), re.I):
            return match.group(0)
        for typed, stems in acts:
            # "tamps" -> "tamp", "pushes" -> "push", "tames" -> "tame"
            if typed not in (verb, verb + "e", verb + match.group("inf")[:-1]):
                continue
            if len(content_stems(match.group("rest")) & stems) < 2:
                continue
            rest = re.sub(r"\b(?:his|her|their)\b", "your", match.group("rest"))
            rest = re.sub(r"\b(?:himself|herself|themselves)\b", "yourself", rest)
            given.append(match.group(0).strip())
            return f"You {typed}{rest}"
        return match.group(0)

    out = _OTHER_DOES_RE.sub(_fix, text)

    # The same act told in the past, or as the -ing of another verb, by a bare pronoun: "She lunged
    # forward suddenly, kicking him hard in the ribs" for "I kick @F hard in the ribs" (full5 skills
    # T13). Only He/She/They (a name may be someone else's act), only the typed verb, and two of the
    # typed clause's content words; the subject becomes "You" and the tense is kept.
    def _fix_past(match: re.Match[str]) -> str:
        verb, rest = match.group("verb").lower(), match.group("rest")
        if re.search(r"\b(?:another|too|also|as\s+well|beside|alongside|his\s+own|her\s+own|their\s+own|you|yours)\b",
                     rest, re.I):
            return match.group(0)
        for typed, stems in acts:
            past = verb[:-2] if verb.endswith("ed") else ""
            as_past = bool(past) and typed in (past, past + "e", verb[:-1], past[:-1] if len(past) > 3 and past[-1] == past[-2] else "")
            as_ing = bool(re.search(rf"\b(?:{re.escape(typed)}ing|{re.escape(typed[:-1])}ing|{re.escape(typed + typed[-1])}ing)\b", rest))
            if not (as_past or as_ing):
                continue
            if len(content_stems(rest) & stems) < 2:
                continue
            given.append(match.group(0).strip())
            return f"You {match.group('verb')}{rest}"
        return match.group(0)

    out = _PRONOUN_DID_RE.sub(_fix_past, out)

    # "Dunstan watches as you, setting the next trap" (same draft): the
    # player's typed verb as a cut-off "-ing" after "as you," is "as you set".
    def _as_you(match: re.Match[str]) -> str:
        gerund = match.group(1).lower()
        for typed, _stems in acts:
            if gerund in (typed + "ing", typed + typed[-1] + "ing", typed[:-1] + "ing"):
                given.append(match.group(0))
                return f"as you {typed} "
        return match.group(0)

    out = re.sub(r"\bas you,\s+([a-z]+ing)\s+", _as_you, out)
    return out, given


_FIRST_TO_SECOND = (
    (r"\bmyself\b", "yourself"), (r"\bmine\b", "yours"), (r"\bmy\b", "your"), (r"\bme\b", "you"),
)


def to_second_person(sentence: str) -> str:
    """'I wipe my hands on my trousers.' -> 'You wipe your hands on your trousers.'"""
    out = re.sub(r"^(\W*)I\b", r"\1You", sentence, count=1)
    out = re.sub(r"(?<=[,;]\s)I\b(?!['’])", "you", out)
    out = re.sub(r"\band\s+I\b(?!['’])", "and you", out)
    # Lowercase only: a capital "My" inside a sentence is a name ("My Lady's Rest").
    for pattern, new in _FIRST_TO_SECOND:
        out = re.sub(pattern, new, out)
    out = re.sub(r"^(\W*)My\b", r"\1Your", out, count=1)
    return out


def narrator_voice_to_second_person(text: str, player_input: str) -> tuple[str, list[str]]:
    """
    A narrator sentence in the player's first person becomes second person
    (7B run 30, T15: "I nod and turn to leave, the sense of duty guiding me."
    and "...remind me of the work still to be done."). Only outside quotes,
    only a sentence that opens "I <verb>" or holds me/my/myself, never one
    that is a typed quote (step 3b quotes those) and never an "I'll / I'm"
    opener, which reads as someone's speech.
    """
    quotes = [re.sub(r"\W+", " ", q).strip().lower() for q in player_quotes(player_input)]
    changed: list[str] = []

    def _fix(match: re.Match[str]) -> str:
        sentence = match.group(0)
        bare = sentence.strip()
        if not re.search(r"^\W*I\s+[a-z]|\b(?:me|my|myself)\b", bare):
            return sentence
        if re.match(r"^\W*I['’]", bare):
            return sentence
        plain = re.sub(r"\W+", " ", bare).strip().lower()
        if any(plain and (plain in q or q in plain) for q in quotes if q):
            return sentence
        new = to_second_person(bare)
        if new == bare:
            return sentence
        changed.append(bare)
        return sentence.replace(bare, new, 1)

    paragraphs = re.split(r"(\n\s*\n)", str(text or ""))
    for p_index in range(0, len(paragraphs), 2):
        para = paragraphs[p_index]
        # Unpaired quote marks hide where speech is ('"Ah," she says with a
        # smile. I can help you with that." - run 5 T26): left as written.
        if (para.count('"') % 2) or para.count("“") != para.count("”"):
            continue
        pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", para)
        for index in range(0, len(pieces), 2):
            pieces[index] = re.sub(r"(?:(?<=^)|(?<=[.!?]\s)|(?<=[.!?][\"”]\s)|(?<=\n))[^.!?\"“”\n]+[.!?]", _fix, pieces[index])
        paragraphs[p_index] = "".join(pieces)
    out = "".join(paragraphs)
    # The third-person slip on the player's own typed act ("She walks west ...", "She lunged
    # forward, kicking him ..."), by the same reading keep_player_words uses (player_acts_given_back).
    out, given = player_acts_given_back(out, player_input)
    changed.extend(given)
    return out, changed


_NAME_TAG_VERBS = {
    "says": "say", "asks": "ask", "replies": "reply", "adds": "add", "offers": "offer", "answers": "answer",
    "continues": "continue", "mutters": "mutter", "calls": "call", "insists": "insist", "promises": "promise",
    "said": "said", "asked": "asked", "replied": "replied", "added": "added", "offered": "offered",
    "answered": "answered", "continued": "continued", "muttered": "muttered", "called": "called",
    "insisted": "insisted", "promised": "promised",
}


def player_name_tags_to_you(text: str, names: list[str]) -> tuple[str, list[str]]:
    """A line tagged with the player's own name is tagged "you", so the speech drop can judge it.

    staged full3, fighting T44: '"I'll pay you for them," Maren says. "What
    are they worth?"' for a player named Maren who only apologised. The
    narrator's third person hid the line from the "you say" reading, and the
    player offered to pay in words they never typed. Only a speech tag right
    after a closing quote, or a name opening a sentence that goes straight
    into a quote; the caller leaves out a name someone in the scene shares.
    """
    names = sorted({n.strip() for n in names if len(str(n or "").strip()) >= 3}, key=len, reverse=True)
    if not names:
        return str(text or ""), []
    alt = "|".join(re.escape(n) for n in names)
    verbs = "|".join(_NAME_TAG_VERBS)
    changed: list[str] = []
    after = re.compile(rf"([\"”])(\s*,?\s*)(?:{alt})(?:\s*\[\[[A-Z][A-Z0-9]*\]\])?\s+({verbs})\b")
    before = re.compile(rf"(^|(?<=[.!?]\s)|(?<=[.!?][\"”]\s)|(?<=\n))(?:{alt})(?:\s*\[\[[A-Z][A-Z0-9]*\]\])?\s+({verbs})\b(?=\s*[,:]?\s*[\"“])")

    def _after(match: re.Match[str]) -> str:
        changed.append(match.group(0))
        return f"{match.group(1)}{match.group(2)}you {_NAME_TAG_VERBS[match.group(3)]}"

    def _before(match: re.Match[str]) -> str:
        changed.append(match.group(0))
        return f"{match.group(1)}You {_NAME_TAG_VERBS[match.group(2)]}"

    out = after.sub(_after, str(text or ""))
    out = before.sub(_before, out)
    return out, changed


_SUBJECT_LEAD_RE = r"(?:(?<=^)|(?<=[.!?]\s)|(?<=[.!?][\"”]\s)|(?<=\n)|(?<=\bbefore\s)|(?<=\bas\s)|(?<=\bwhile\s)|(?<=\bwhen\s)|(?<=\band\s)|(?<=\bthen\s))"
_NOT_A_VERB = frozenset({
    "his", "hers", "its", "this", "us", "yes", "less", "unless", "across", "always", "perhaps",
    "towards", "afterwards", "besides", "sometimes", "nevertheless", "thus", "plus",
})
_POSSESSIVE_STOP = frozenset({
    "a", "an", "the", "to", "in", "on", "at", "by", "for", "with", "from", "of", "and", "or", "but", "as", "that",
    "this", "up", "down", "out", "off", "away", "back", "over", "into", "again", "now", "then", "too",
})


def _to_base_verb(verb: str) -> str:
    """'introduces' -> 'introduce', 'takes' -> 'take', 'watches' -> 'watch', 'tries' -> 'try'."""
    low = verb.lower()
    irregular = {"is": "are", "has": "have", "does": "do", "goes": "go", "was": "were"}
    if low in irregular:
        return irregular[low]
    if low.endswith("ies") and len(low) > 4:
        return low[:-3] + "y"
    if re.search(r"(?:ch|sh|ss|x|z|o)es$", low):
        return low[:-2]
    return low[:-1]


def player_name_subjects_to_you(text: str, names: list[str], pronoun: str = "") -> tuple[str, list[str]]:
    """
    A sentence whose subject is the player under any of their names is the player acting: "you".

    Stell's play1 T3 ("i introduce myself to the traveler ..."): 'You exchange nods
    of acknowledgment before Hildr Skyforge, enchantress, introduces herself' and
    'Hildr takes a moment to consider her response ...' - the player under her
    public name, in the third person. The narrator's third person hid both from
    the "you" readings, so nothing judged the words and acts it gave her. The
    name (full name, public name, title, alias, or a first name nobody here
    shares; the caller picks them) followed by a present-tense verb, after an
    optional appositive, becomes "you" + the verb's base form; in the rest of
    that sentence the player's own reflexive and possessive pronoun follow. A
    quoted self-introduction under one of the player's names ('"I'm Hildr
    Skyforge, enchantress," she says.') is the player's line whoever the tag
    names, and its tag becomes "you say". The drops after this judge the result
    as they judge any "you" sentence; nothing is cut here.
    """
    names = sorted({n.strip() for n in names if len(str(n or "").strip()) >= 3}, key=len, reverse=True)
    if not names or not text:
        return str(text or ""), []
    alt = "|".join(re.escape(n) for n in names)
    pron = str(pronoun or "").strip().lower()
    reflexive = {"she": "herself", "he": "himself", "they": "themsel(?:f|ves)"}.get(pron, "")
    possessive = {"she": "her", "he": "his", "they": "their"}.get(pron, "")
    changed: list[str] = []
    subject = re.compile(
        _SUBJECT_LEAD_RE
        + rf"(?:[Tt]he\s+)?(?:{alt})(?:\s*\[\[[A-Z][A-Z0-9]*\]\])?(?:,\s*[^,.!?\"“”\n]{{1,40}},)?\s+([a-z]+(?:es|s))\b([^.!?\"“”\n]*)"
    )

    def _rest(rest: str) -> str:
        if reflexive:
            rest = re.sub(rf"\b{reflexive}\b", "yourself", rest)
        if possessive:
            def _poss(m: re.Match[str]) -> str:
                nxt = m.group(1)
                return m.group(0) if nxt.lower() in _POSSESSIVE_STOP else f"your {nxt}"

            rest = re.sub(rf"\b{possessive}\s+([a-z][\w'’-]*)", _poss, rest)
        return rest

    spoken = [m.span() for m in re.finditer(r"\"[^\"\n]*\"|“[^”\n]*”", str(text))]

    def _subject(match: re.Match[str]) -> str:
        verb = match.group(1)
        if verb.lower() in _NOT_A_VERB or verb.lower().endswith("ss"):
            return match.group(0)
        if any(a <= match.start() < b for a, b in spoken):
            return match.group(0)
        start = match.start()
        before = match.string[max(0, start - 2):start]
        opener = start == 0 or before.endswith("\n") or bool(re.search(r"[.!?][\"”]?\s$", match.string[max(0, start - 3):start]))
        you = "You" if opener else "you"
        changed.append(match.group(0).strip())
        return f"{you} {_to_base_verb(verb)}{_rest(match.group(2))}"

    out = subject.sub(_subject, str(text))
    # A self-introduction under the player's name is the player's line.
    intro = rf"(?:I['’]m|I\s+am|[Mm]y\s+name\s+is|[Mm]y\s+name['’]s|[Nn]ame['’]s|[Cc]all\s+me)\s+(?:{alt})\b"
    verbs = "|".join(_NAME_TAG_VERBS)
    tagged = re.compile(
        rf"([\"“]\s*{intro}[^\"”\n]*[\"”])(\s*,?\s*)(?:she|he|they|[A-Z][\w'’-]*(?:\s+[A-Z][\w'’-]*){{0,2}})\s+({verbs})\b"
    )

    def _tag(match: re.Match[str]) -> str:
        changed.append(match.group(0))
        return f"{match.group(1)}{match.group(2)}you {_NAME_TAG_VERBS[match.group(3)]}"

    out = tagged.sub(_tag, out)
    return out, changed


def _retold_quote(sentence: str, quotes: list[str], body: str) -> bool:
    """An unquoted "you" sentence that retells a typed line the prose already has the player say.

    8B run 4, T3: '"I am here for salvage, same as every dry tide," you say.'
    then "You're here for salvage, just like every other dry tide, but the
    guild's hauls from the lower district have piqued your interest." Four or
    more of the line's content words, and most of them, are in the sentence.
    """
    if not re.match(r"^\W*(?:but\s+|and\s+|so\s+)?you\b", sentence, re.I):
        return False
    words = content_stems(sentence)
    for quote in quotes:
        q = quote.strip()
        if len(q.split()) < 5 or q.rstrip(".!?,") not in body:
            continue
        stems = content_stems(q)
        shared = words & stems
        if len(shared) >= 4 and len(shared) * 5 >= len(stems) * 3:
            return True
    return False


def _paraphrased_quote(sentence: str, quotes: list[str]) -> bool:
    """An unquoted sentence ending in a typed quote's closing vocative and sharing two more of its words."""
    tail = re.search(r",\s*([A-Za-z][\w'’-]*(?:\s+[A-Za-z][\w'’-]*){0,2})\s*[.!?]$", sentence.strip())
    if not tail:
        return False
    vocative = _speech_key(tail.group(1))
    if not vocative:
        return False
    head = sentence.strip()[: tail.start()]
    rest = content_stems(head)
    rest_words = set(_speech_key(head).split())
    for quote in quotes:
        q_tail = re.search(r",\s*([A-Za-z][\w'’-]*(?:\s+[A-Za-z][\w'’-]*){0,2})\s*[.!?]?\s*$", quote.strip())
        if not q_tail or _speech_key(q_tail.group(1)) != vocative:
            continue
        q_head = quote.strip()[: q_tail.start()]
        if rest & content_stems(q_head) and len(rest_words & set(_speech_key(q_head).split())) >= 3:
            return True
    return False


def drop_echoed_own_questions(text: str, player_input: str) -> tuple[str, list[dict[str, Any]]]:
    """The player's own unquoted question, copied into the prose as narration, goes.

    8B run 14, T1: "... without touching anything yet. Is it a person, and how
    long has it been there?" came back as the prose's first lines, the
    player's wondering read out by the narrator. The scene answers it; it
    does not repeat it.
    """
    line = re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0]
    bare_line = _QUOTE_SPAN_RE.sub(" ", line)
    asked = {
        re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
        for s in re.split(r"(?<=[.!?])\s+", bare_line)
        if s.strip().endswith("?") and len(s.split()) >= 3
    }
    if not asked or not str(text or "").strip():
        return str(text or ""), []
    changes: list[dict[str, Any]] = []

    def unit_out(match: re.Match[str]) -> str:
        sentence = match.group(0)
        if re.search(r"[\"“”]", sentence):
            return sentence
        if re.sub(r"[^a-z0-9 ]", "", sentence.lower()).strip() in asked:
            changes.append({"action": "own_question_echo_dropped", "text": sentence.strip()[:200]})
            return ""
        return sentence

    fixed = re.sub(r"[^.!?\n]*\?\s*", unit_out, str(text))
    fixed = re.sub(r"[ \t]{2,}", " ", fixed).strip()
    return (fixed, changes) if changes else (str(text), [])


def keep_player_words(text: str, player_input: str) -> tuple[str, list[dict[str, Any]]]:
    """
    The player's quoted words are said by the player, as typed (7B run 5, #123).

    The 7B dropped the quote (T21 "The reckoner is not for sale."), reworded
    it ("guild" -> "salvage's", T38), swapped it for a line of its own (T71)
    or gave it to the clerk (T64, T77) in a third of the speaking turns. The
    scene around it is kept; only the player's line is put right:

    - a quotation the prose gives the player that rewords their line becomes
      their line, word for word;
    - one invented line given to the player, when one of theirs is missing,
      becomes the missing one;
    - the player's words in someone else's mouth go, when the player never
      says them;
    - a line still missing is said at the start of the scene.

    Returns (text, changes); each change is {"action", "quote", ...}.
    """
    quotes = player_quotes(player_input)
    body = str(text or "")
    if not quotes or not body.strip():
        return body, []
    changes: list[dict[str, Any]] = []

    def spans_of(value: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = []
        prev_end = 0
        last_speaker = ""
        for m in _QUOTE_SPAN_RE.finditer(value):
            inner = (m.group(1) or m.group(2) or "")
            speaker = _speaker_of(value, m.start(), m.end(), prev_end)
            between = value[prev_end:m.start()]
            # '"Four's steep," she says, glancing at you. "Do you have a room?"' -- one
            # speaker: only the first line's tag clause stands between the two.
            chained = bool(found) and "\n" not in between and bool(
                re.fullmatch(r"[^.!?\n\"“”]*[.!?]?\s*", between)
            )
            if not speaker and chained:
                speaker = last_speaker
            found.append({"start": m.start(), "end": m.end(), "inner": inner,
                          "inner_start": m.start(1) if m.group(1) is not None else m.start(2),
                          "speaker": speaker, "chained": chained})
            prev_end, last_speaker = m.end(), speaker
        return found

    def said_by_player(value: str, quote: str) -> bool:
        """Said by the player (or by no one named) in one quotation or a chain of them."""
        key = _speech_key(quote)
        run: list[str] = []
        for s in spans_of(value):
            if s["speaker"] == "other":
                run = []
                continue
            if _quote_matches(s["inner"], quote) == "exact":
                return True
            run = (run if s["chained"] else []) + [s["inner"]]
            if key and key in _speech_key(" ".join(run)):
                return True  # '"I'll take the hold," you say, "How much does it pay?"'
        return False

    # 1. A reworded line of the player's becomes their line.
    for quote in quotes:
        if said_by_player(body, quote):
            continue
        for span in spans_of(body):
            if span["speaker"] in ("player", "") and _quote_matches(span["inner"], quote) == "near":
                inner = span["inner"]
                fixed = quote.strip()
                if inner.rstrip().endswith(",") and fixed[-1:] == ".":
                    fixed = fixed[:-1] + ","
                body = body[: span["inner_start"]] + fixed + body[span["inner_start"] + len(inner):]
                changes.append({"action": "reworded_line_restored", "quote": quote, "was": inner[:200]})
                break

    # 1b. Inside a quotation that holds one typed line word for word, a
    # sentence rewording another typed line is that line (7B run 18, T7: '"A
    # share of the salvaged goods sounds better than nothing yet. Loading and
    # unloading, I can do. ..."' kept the rewording and the typed line was
    # said again at the opening).
    for quote in quotes:
        if said_by_player(body, quote):
            continue
        fixed_here = False
        for span in spans_of(body):
            if span["speaker"] not in ("player", "") or fixed_here:
                continue
            inner = span["inner"]
            if not any(q != quote and _quote_matches(inner, q) == "exact" for q in quotes):
                continue
            for sentence in re.split(r"(?<=[.!?])\s+", inner):
                if not sentence.strip() or any(_quote_matches(sentence, q) == "exact" for q in quotes):
                    continue
                if _reworded_sentence(sentence, quote):
                    at = span["inner_start"] + inner.find(sentence)
                    body = body[:at] + quote.strip() + body[at + len(sentence):]
                    changes.append({"action": "reworded_line_restored", "quote": quote, "was": sentence[:200]})
                    fixed_here = True
                    break

    # 2. The player's words in someone else's mouth go, when the player never says them.
    for quote in quotes:
        if said_by_player(body, quote):
            continue
        found = spans_of(body)
        index = len(found)
        cut_later = False
        while index > 0:
            index -= 1
            span = found[index]
            # A short span of the other speaker's is not the player's longer line
            # in their mouth: '"The Stormborn," he said, voice low, "is a wreck
            # ..."' read as "I'll take the Stormborn." and was cut, leaving
            # '"is a wreck that sank ..."' (8B run 27, T3).
            short = (len(_speech_key(span["inner"]).split()) * 5 < len(_speech_key(quote).split()) * 3
                     and _quote_matches(span["inner"], quote) != "exact")
            # Said back as a repeat is theirs: '"The rusted tools," he repeats'
            # (8B run 52, T3); the player's own line is still said, at the start.
            repeated = bool(re.match(r"[^.!?\n\"“]{0,30}\b(?:repeat|repeats|repeated|echo|echoes|echoed)\b",
                                     body[span["end"]:]))
            if span["speaker"] == "other" and not short and not repeated and _quote_matches(span["inner"], quote):
                start, end = span["start"], span["end"]
                # The speech tag after it goes with it: '"...," she says, glancing at you.'
                tail = body[end:]
                tag = re.match(r"[^.!?\n\"“]*[.!?]?", tail)
                end += tag.end() if tag and _OTHER_SPEAKER_TAG_RE.search(tag.group(0)) else 0
                # And the half after that tag: '"I am sorting the docks for the
                # guild," the stranger replies, ... "What are you carrying
                # there?"' left the second half standing alone (8B run 88, T7).
                # Only while nothing after this span has been cut yet.
                if (not cut_later and index + 1 < len(found) and not body[end:found[index + 1]["start"]].strip()
                        and _quote_part(found[index + 1]["inner"], quote)):
                    end = found[index + 1]["end"]
                # The player's line split over two quotations by the other
                # speaker's tag goes whole (7B run 6, T2: '"Salvagers, Isk," he
                # says, his voice a low tone. "From where? Not ours, then."'
                # left the stub '"Salvagers," he says').
                # A speech tag stands between the halves; a word quoted in the
                # narration ('pause at the word "tools."') is no half (8B run 52, T3).
                if (span["chained"] and index > 0 and _quote_part(found[index - 1]["inner"], quote)
                        and _OTHER_SPEAKER_TAG_RE.search(body[found[index - 1]["end"]:span["start"]])):
                    index -= 1  # spans before it keep their offsets
                    start = found[index]["start"]
                # Its lead-in goes with it: "Hereward's words echo in your mind:" (run 17, T2).
                lead_in = re.search(
                    r"(?:^|(?<=[.!?]\s)|(?<=[.!?][\"”]\s))[^.!?\n\"“”]*['’]s\s+"
                    r"(?:words|voice|reply|answer|warning|advice|question)\b[^.!?\n]{0,40}[:,]\s*$",
                    body[:start],
                )
                if lead_in:
                    start = lead_in.start()
                head_part = body[:start].rstrip(" ")
                rest = body[end:].lstrip(" ")
                # The other half of a split line stays a sentence: '"A silver and a
                # promise," he says, "that's the price ..."' lost its first half and
                # left '"that's the price ...' (8B run 33, T2).
                rest = re.sub(r'^([“"])([a-z])', lambda m: m.group(1) + m.group(2).upper(), rest)
                body = (head_part + " " + rest).strip(" ")
                cut_later = True
                changes.append({"action": "line_taken_from_other_speaker", "quote": quote})

    # 3. One invented line given to the player, while one of theirs is missing.
    missing = [q for q in quotes if not said_by_player(body, q)]
    if len(missing) == 1:
        # A line that voices the unquoted part of the player's turn stays
        # ("ask Warin for a bed" -> "Could you give me a bed?", run 5 T50).
        asked = content_stems(_QUOTE_SPAN_RE.sub(" ", player_own_line(player_input)))
        # A piece of a line the player does say is not an invented one (7B run
        # 11, T1: '"Morning," you reply, ... "Not a traveller - I was born
        # here."' had its "Morning," swapped for the missing line).
        typed_keys = [f" {_speech_key(q)} " for q in quotes]
        invented = [
            s for s in spans_of(body)
            if s["speaker"] == "player"
            and not any(_quote_matches(s["inner"], q) for q in quotes)
            and not (content_stems(s["inner"]) & asked)
            and not (_speech_key(s["inner"]) and any(f" {_speech_key(s['inner'])} " in k for k in typed_keys))
        ]
        if len(invented) == 1:
            span = invented[0]
            inner = span["inner"]
            fixed = missing[0].strip()
            if inner.rstrip().endswith(",") and fixed[-1:] == ".":
                fixed = fixed[:-1] + ","
            body = body[: span["inner_start"]] + fixed + body[span["inner_start"] + len(inner):]
            changes.append({"action": "invented_line_replaced", "quote": missing[0], "was": inner[:200]})
            missing = []

    # 3b. The line is there, written without quotation marks (7B run 12, T1:
    # "Morning, Mattias. Tide-reading and salvage, same as always. You glance
    # at the forge ..."): it is quoted where it stands instead of said again
    # at the opening, which shipped the player's words twice.
    for quote in list(missing):
        words = quote.strip()
        if len(words.split()) < 3:
            continue
        for found_at in re.finditer(re.escape(words), body):
            before = body[: found_at.start()]
            if sum(before.count(mark) for mark in ('"', "“", "”")) % 2:
                continue  # inside someone's quotation
            body = body[: found_at.start()] + "“" + words + "”" + body[found_at.end():]
            missing.remove(quote)
            changes.append({"action": "unquoted_line_quoted", "quote": quote})
            break

    # 3c. Pieces of the player's line echoed as narration (7B run 21, T1: '...
    # you say. Morning, Cressida. I check the reckoner. "Seen anyone...?"'): an
    # unquoted sentence that repeats the start of a typed quote goes, and the
    # player's own narrated words copied in the first person become "You ...".
    narrated = [s.strip() for s in re.split(r"(?<=[.!?])\s+", _QUOTE_SPAN_RE.sub(" ", player_own_line(player_input))) if s.strip()]
    def _echo_fix(match: re.Match[str]) -> str:
        sentence = match.group(0)
        bare = sentence.strip()
        if len(bare.split()) >= 2 and any(q.strip().startswith(bare) for q in quotes):
            changes.append({"action": "echoed_quote_piece_dropped", "text": bare})
            return ""
        # One word is the typed line's first sentence only when the whole line
        # is already in the prose, quoted (7B run 31, T2: 'Morning. You stop at
        # the edge of the path and ask, "Morning. Whose grave is that ..."').
        # The line may end on a comma before its tag ('... turns," you ask.
        # Morning.', run 37 T1), so its last mark is not compared.
        if len(bare.split()) == 1 and any(
            re.split(r"(?<=[.!?])\s+", q.strip())[0] == bare and len(q.split()) > 1
            and q.strip().rstrip(".!?,") in body
            for q in quotes
        ):
            changes.append({"action": "echoed_quote_piece_dropped", "text": bare})
            return ""
        if bare in narrated and re.match(r"I\s", bare):
            # "I wipe my hands on my trousers." came back "You wipe my hands
            # ..." (7B run 30, T15): the whole sentence turns, my and me too.
            changes.append({"action": "echoed_act_to_second_person", "text": bare})
            return sentence.replace(bare, to_second_person(bare), 1)
        # A paraphrase that keeps the typed line's vocative (7B run 30, T7:
        # "You have not shared your name, mole catcher." for '"I have not
        # told you my name, mole catcher."'): the narrator never ends a
        # sentence by calling someone, so it is the player's line again.
        if _paraphrased_quote(bare, quotes) or _retold_quote(bare, quotes, body):
            changes.append({"action": "echoed_quote_paraphrase_dropped", "text": bare})
            return ""
        return sentence
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", body)
    for index in range(0, len(pieces), 2):
        pieces[index] = re.sub(r"(?:(?<=^)|(?<=[.!?]\s)|(?<=[.!?][\"”]\s))[^.!?\"“”\n]+[.!?]", _echo_fix, pieces[index])
    body = "".join(pieces)

    # 3d. Speech put in the player's mouth without quotation marks (7B run 30,
    # T1: "Morning, flat-runner, you say, stepping closer to the tannery door."
    # for '"Morning. Moles in the flats? ..." I step closer to the tannery
    # door.'). A piece of a typed line still missing becomes that line, quoted;
    # anything else is words the player never said and goes. A clause on the
    # player's own act stays as "You step closer to the tannery door."
    typed_verbs = [v.lower() for v in re.findall(r"\bI\s+(?:\w+ly\s+)?([a-z]{3,})", _QUOTE_SPAN_RE.sub(" ", player_own_line(player_input)))]

    def _clause_as_act(clause: str) -> str:
        clause = clause.strip()
        m = re.match(r"([a-z]+ing)\b(.*)$", clause)
        if not m:
            return ""
        word, rest = m.group(1), m.group(2)
        for verb in typed_verbs:
            if word in (verb + "ing", verb + verb[-1] + "ing") or (verb.endswith("e") and word == verb[:-1] + "ing"):
                return f"You {verb}{rest}."
        return ""

    def _unquoted_say_fix(match: re.Match[str]) -> str:
        speech = match.group("speech").strip()
        clause = match.group("clause") or ""
        lead = match.group(0)[: match.start("speech") - match.start(0)]
        spoken = _speech_key(speech)
        owner = next(
            (q for q in missing if _quote_matches(speech, q) or (spoken and _speech_key(q).startswith(spoken))), None
        )
        if owner is not None:
            missing.remove(owner)
            line = _said_line([owner])
            if clause.strip():
                line = line[:-1] + ", " + clause.strip() + "."
            changes.append({"action": "unquoted_line_quoted", "quote": owner, "was": speech[:200]})
            return lead + line
        changes.append({"action": "unquoted_player_speech_dropped", "text": speech[:200]})
        act = _clause_as_act(clause)
        return lead + act if act else lead.rstrip()

    unquoted_say = re.compile(
        r"(?:(?<=^)|(?<=[.!?]\s))(?P<speech>[A-Z][^.!?\"“”\n]{1,120}?),\s+you\s+"
        r"(?:say|ask|reply|answer|add|murmur|mutter|call\s+out|greet\s+(?:him|her|them))"
        r"(?:,\s*(?P<clause>[^.!?\"“”\n]{2,160}))?[.!?]"
    )
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", body)
    for index in range(0, len(pieces), 2):
        if index and not re.search(r"[.!?][\"”]$", pieces[index - 1]):
            # A piece right after a quotation that does not end a sentence
            # starts with that quotation's tag: never a sentence of its own.
            head, sep, rest = pieces[index].partition(". ")
            pieces[index] = head + sep + unquoted_say.sub(_unquoted_say_fix, rest) if sep else pieces[index]
            continue
        pieces[index] = unquoted_say.sub(_unquoted_say_fix, pieces[index])
    body = "".join(pieces)

    # 3e. The player's typed act done by someone else (7B run 30, T7: "I ...
    # tamp the earth flat with my palm" came back as "He tamps the earth flat
    # with his palm"). The act is the player's: that sentence gets "You" back.
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", body)
    for index in range(0, len(pieces), 2):
        pieces[index], given = _give_act_back(pieces[index], player_input)
        for sentence in given:
            changes.append({"action": "player_act_given_back", "text": sentence})
    body = "".join(pieces)

    # 3f. A shorter saying of a missing line is that line, in its place: '"Whatever
    # pays most," you said ... "Name it."' for '"Salvage. Out on the flats,
    # whatever pays most against the ledger." ... "Name it and I'll go."' was
    # kept, then the typed lines were said again at the start (8B run 63, T3).
    if missing:
        found_spans = spans_of(body)
        said_tag = re.compile(r"\s*,?\s*you\s+(?:\w+ly\s+)?(?:say|said|ask|asked|reply|replied|add|added|answer|answered|"
                              r"murmur|murmured|call|called)\b", re.I)

        def tagged(i: int) -> bool:
            # The player's own tag after it, or the line it continues had one; a
            # sign's '"Harbour Office."' is no line of theirs (7B run 20, T5).
            span = found_spans[i]
            if said_tag.match(body[span["end"]:]):
                return True
            return bool(span.get("chained") and i > 0 and said_tag.match(body[found_spans[i - 1]["end"]:]))

        def owner_of(i: int) -> str | None:
            span = found_spans[i]
            if span["speaker"] != "player" or not tagged(i):
                return None
            words = _speech_key(span["inner"]).split()
            if not words or (len(words) < 2 and not span.get("chained")):
                return None
            return next((q for q in missing if set(words) <= set(_speech_key(q).split())), None)

        owners = [owner_of(i) for i in range(len(found_spans))]
        index = len(found_spans) - 1
        while index >= 0:
            owner = owners[index]
            if owner is None or owner not in missing:
                index -= 1
                continue
            span = found_spans[index]
            start = span["inner_start"]
            # Two halves of one typed line around its tag ('"A name," you say,
            # "or I ask at the guild."', 8B run 5, T5) are said as the one line.
            if index > 0 and span.get("chained") and owners[index - 1] == owner:
                start = found_spans[index - 1]["inner_start"]
                index -= 1
            end = span["inner_start"] + len(span["inner"])
            inner = body[start:end]
            fixed = owner.strip()
            if span["inner"].rstrip().endswith(",") and fixed[-1:] == ".":
                fixed = fixed[:-1] + ","
            # Joined halves lose the tag between them; the line's own tag is
            # put back below (player_line_tagged).
            body = body[:start] + fixed + body[end:]
            missing.remove(owner)
            changes.append({"action": "shortened_line_restored", "quote": owner, "was": inner[:200]})
            index -= 1

    # 4. Still missing: the player says it as the scene opens, or right after
    # the line they typed before it, so their lines keep their order (7B run
    # 11, T1: "Heading out, yes ..." was put before "Morning. Not a traveller").
    if missing:
        opening: list[str] = []
        for quote in missing:
            at = _after_earlier_line(body, quote, quotes, spans_of)
            if at is None:
                opening.append(quote)
                continue
            body = body[:at].rstrip(" ") + " " + _said_line([quote]) + " " + body[at:].lstrip(" ")
        if opening:
            # The draft's own telling of those lines goes once they are said:
            # "You can dive. You square your shoulders and say you'll take the
            # reef job." stood under the quoted lines (8B run 114, T3).
            body, retold = _drop_retold_lines(body, opening, player_own_line(player_input))
            body = _said_line(opening) + " " + body.lstrip()
            if retold:
                changes.append({"action": "retold_line_dropped", "sentences": retold})
        changes.append({"action": "missing_line_said", "quotes": missing})

    # 5. The player's line carries no entity code: they said a name, not a tag
    # (7B run 6, T4: '"..., Oldfield [[B]]. What's it pay?"').
    for span in reversed(spans_of(body)):
        if "[[" not in span["inner"] or span["speaker"] == "other":
            continue
        if any(_quote_matches(span["inner"], q) == "exact" for q in quotes):
            clean = re.sub(r"\s*\[\[[A-Za-z0-9]{1,4}\]\]", "", span["inner"])
            start = span["inner_start"]
            body = body[:start] + clean + body[start + len(span["inner"]):]
            changes.append({"action": "code_taken_out_of_player_line", "quote": clean[:200]})

    # 6. The player's line with no tag right after someone else's action reads
    # as theirs (7B run 13, T1: 'She turns to you, her face stern. "Reeve
    # Colley. You're out early..."' gave Isk's words to the reeve). It is the
    # player's: "you say" goes in front.
    for span in reversed(spans_of(body)):
        if span["speaker"] or not any(_quote_matches(span["inner"], q) == "exact" for q in quotes):
            continue
        lead = body[: span["start"]]
        para = lead.rsplit("\n", 1)[-1]
        sentences = [s for s in re.split(r"(?:(?<=[.!?])|(?<=[.!?][\"”]))\s+", para.strip()) if s.strip()]
        if not sentences or para.rstrip()[-1:] not in ".!?":
            continue
        last = sentences[-1].lstrip("\"“” ")
        if re.match(r"(?:you|your)\b", last, re.I) or not re.match(r"(?:he|she|they|[A-Z][a-z]+)\b", last):
            continue
        body = body[: span["start"]] + "You say, " + body[span["start"]:]
        changes.append({"action": "untagged_player_line_tagged", "quote": span["inner"][:200]})

    # 7. The player's line glued to someone else's reply reads as theirs (7B
    # run 30, T1: '"Morning," he replies. "Morning. Moles in the flats? ..."
    # You ask'): it starts a paragraph of its own, and its tag reads as one.
    found = spans_of(body)
    for index in range(len(found) - 1, 0, -1):
        span, prev = found[index], found[index - 1]
        if span["speaker"] != "player" or prev["speaker"] != "other":
            continue
        if not any(_quote_matches(span["inner"], q) == "exact" for q in quotes):
            continue
        between = body[prev["end"]:span["start"]]
        if "\n" in between or not re.fullmatch(r"[^.!?\n\"“”]*[.!?]\s+", between):
            continue
        tail = body[span["end"]:]
        if re.match(r" You (?:ask|say|reply|answer|add|murmur|mutter)\b", tail):
            inner_end = span["inner_start"] + len(span["inner"])
            if body[inner_end - 1] == ".":
                body = body[: inner_end - 1] + "," + body[inner_end: span["end"]] + " you" + tail[4:]
            else:
                body = body[: span["end"]] + " you" + tail[4:]
        body = body[: prev["end"]] + between.rstrip() + "\n\n" + body[span["start"]:]
        changes.append({"action": "player_line_given_own_paragraph", "quote": span["inner"][:200]})
    # A piece of a typed line said again on its own, beside the whole line:
    # '"Morning," you say, your voice carrying ... "Morning. You look like you
    # are waiting for somebody ..." you ask.' (8B run 5, T1). The piece and its
    # tag go; the whole line stays.
    for q in quotes:
        inner = str(q or "").strip()
        first = re.split(r"(?<=[.!?])\s+", inner)[0].rstrip(".!?,").strip()
        if not first or first == inner.rstrip(".!?,").strip() or inner.rstrip(".!?,") not in body:
            continue
        piece_re = re.compile(
            rf"[\"“]{re.escape(first)}[.,!?]?[\"”]\s*,?\s*you\s+(?:say|said|ask|asked|reply|replied|call|called)"
            r"(?:,[^.!?\"“”]*)?[.!?]\s*"
        )
        new_body, n = piece_re.subn("", body, count=1)
        if n and inner.rstrip(".!?,") in new_body:
            body = new_body
            changes.append({"action": "repeated_piece_of_line_dropped", "text": first[:80]})
    # Any sentence of it, in a quotation of its own, tagged or not: the 8B
    # split "Has anyone told the harbour reeve? If the town's water is going
    # bad, someone should know." over two quotes, the first was restored to the
    # whole line, and '"If the town's waters are going bad, someone should
    # know."' stayed beside it (8B run 15, T5).
    for q in quotes:
        inner = str(q or "").strip()
        pieces = [p for p in re.split(r"(?<=[.!?])\s+", inner) if len(p.split()) >= 3]
        whole = inner.rstrip(".!?,")
        if len(pieces) < 2 or whole not in body:
            continue
        whole_at = body.find(whole)
        spans = spans_of(body)
        for index, span in enumerate(spans):
            if span["inner_start"] <= whole_at < span["inner_start"] + len(span["inner"]) + 1:
                continue
            # Only the player's: tagged as theirs, or run straight on from the
            # whole line. An answer that echoes a few of their words ('"Line by
            # line, I'll show you what's owed"') is the other person's.
            prev = spans[index - 1] if index else None
            after_whole = bool(
                prev and span["chained"] and prev["inner_start"] <= whole_at < prev["inner_start"] + len(prev["inner"]) + 1
            )
            if not (span["speaker"] == "player" or after_whole):
                continue
            # A near match is a repeat only at about the piece's length: "The docks
            # are under the Reeve." answers "The docks, then." (8B run 128, T3).
            span_words = len(_speech_key(span["inner"]).split())
            if not any(
                _quote_matches(span["inner"], p) == "exact"
                or (_quote_matches(span["inner"], p) == "near" and span_words <= len(_speech_key(p).split()) + 2)
                for p in pieces
            ):
                continue
            # The tag goes with the quote, whatever its verb: '"I'd hear what I'm
            # owed," you repeat, the weight of the unspoken debt pressing' left
            # "you repeat, the weight ..." standing alone (8B run 150, T98).
            rest = body[span["end"]:]
            lead_ws = re.match(r"\s*,?\s*", rest).end()
            tag = _YOU_SAID_RE.match(rest[lead_ws:])
            if tag:
                clause = re.match(r"[^.!?\"“”]*[.!?]?", rest[lead_ws + tag.end():])
                end = span["end"] + lead_ws + tag.end() + (clause.end() if clause else 0)
            else:
                end = span["end"]
            body = (body[: span["start"]].rstrip(" ") + " " + body[end:].lstrip(" ")).strip()
            changes.append({"action": "repeated_piece_of_line_dropped", "text": span["inner"][:80]})
            break
    # The player's typed line with no tag, right before someone else's name,
    # reads as that person's (7B run 35/36, T2: '"Do you know who is taking a
    # boat out ...?" Emrys Slade ponders for a moment'). It gets its tag.
    for q in quotes:
        inner = str(q or "").strip()
        if len(inner.split()) < 3:
            continue
        pattern = re.compile(
            rf"(?:(?<=^)|(?<=\n)|(?<=[.!?…][\"”]\s)|(?<=[.!?…]\s))([\"“]){re.escape(inner)}([\"”])(\s+)(?=(?!You\b)[A-Z][a-z]+)"
        )
        tag = " you ask." if inner.endswith("?") else " you say."

        def _tag(m: re.Match[str]) -> str:
            # Already the player's: '"... high," you reply. "Moles out on the
            # flats? ..."' needs no second tag (7B run 38, T1).
            if re.search(r"[\"”]\s*,?\s*you\s+(?:\w+ly\s+)?(?:say|ask|reply|add|answer|continue|call|tell|explain)\w*"
                         r"(?:,[^.!?\"“”\n]{0,40})?[.,]?[ \t]*$",
                         m.string[max(0, m.start() - 80):m.start()], re.I):
                return m.group(0)
            changes.append({"action": "player_line_tagged", "quote": inner[:200]})
            said = inner[:-1] + "," if inner.endswith(".") else inner
            return f"{m.group(1)}{said}{m.group(2)}{tag}{m.group(3)}"

        body = pattern.sub(_tag, body, count=1)
    if changes:
        body = re.sub(r"[ \t]{2,}", " ", body)
        body = re.sub(r"[ \t]*\n[ \t]*", "\n", body)
        body = re.sub(r"\n{3,}", "\n\n", body).strip()
    return body, changes


def _after_earlier_line(body: str, quote: str, quotes: list[str], spans_of) -> int | None:
    """Where a missing line goes: the end of the sentence holding the player's line typed just before it, or None."""
    try:
        index = quotes.index(quote)
    except ValueError:
        return None
    for earlier in reversed(quotes[:index]):
        key = _speech_key(earlier)
        run: list[str] = []
        for span in spans_of(body):
            if span["speaker"] == "other":
                run = []
                continue
            # The earlier line may be split by its tag: '"Morning," you reply, "Not a traveller ..."'.
            run = (run if span["chained"] else []) + [span["inner"]]
            if _quote_matches(span["inner"], earlier) != "exact" and not (key and key in _speech_key(" ".join(run))):
                continue
            tail = body[span["end"]:]
            if re.match(r"[ \t]*(?:[A-Z“\"]|\n|$)", tail):
                return span["end"]  # the quotation ends its sentence
            stop = re.search(r'[.!?][\'"”’]?(?=\s|$)', tail)
            return span["end"] + (stop.end() if stop else 0)
    return None


def player_own_line(player_input: str) -> str:
    """The player's own input, without the engine notes after it; "" for engine requests."""
    text = str(player_input or "")
    if text.startswith("__"):
        return ""
    return re.split(r"\n\s*\n", text, maxsplit=1)[0].strip()


_ITEM_HEAD_SKIP = frozenset({"of", "the", "a", "an", "and", "with", "pair", "set", "bundle", "some"})


def _item_head(name: str) -> str:
    """The noun an item is called by: "work gloves" -> "glove", "satchel of tools" -> "satchel"."""
    low = re.sub(r"[^a-z\s'-]", " ", str(name or "").lower())
    low = re.split(r"\s+(?:of|with|from|for)\s+", low, maxsplit=1)[0]
    words = [w.strip("'-") for w in low.split() if w.strip("'-") and w.strip("'-") not in _ITEM_HEAD_SKIP]
    if not words:
        return ""
    head = words[-1]
    return head[:-1] if head.endswith("s") and not head.endswith("ss") and len(head) > 3 else head


def _text_words(text: str) -> set[str]:
    out: set[str] = set()
    for word in re.findall(r"[a-z][a-z'-]*", str(text or "").lower()):
        word = word.strip("'-")
        out.add(word)
        if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
            out.add(word[:-1])
    return out


def _item_in_play(item: dict[str, Any], words: set[str], codes: set[str]) -> bool:
    """The draft, the player's words or the ops name this item."""
    code = str(item.get("code") or "").strip().upper()
    if code and code in codes:
        return True
    name = str(item.get("name") or "")
    # "tin of salve" is called the tin or the salve.
    tail = _item_head(re.sub(r"^.*\s(?:of|with)\s+", "", name.lower())) if re.search(r"\s(?:of|with)\s", name.lower()) else ""
    return any(h and h in words for h in (_item_head(name), tail))


def entity_roster(
    context: dict[str, Any],
    draft: dict[str, Any] | None = None,
    *,
    player_input: str = "",
    ops_summary: str = "",
) -> list[dict[str, Any]]:
    """
    code -> name and kind for every entity the writer may tag.

    A bare code list (playtest #3) let the writer put an item code on a place
    it had just invented; a code it cannot read is a code it will misuse.
    Entries without a name are left out.

    The player's items are offered only when the draft, the player's input or
    the ops name them, and their kind says they are on the player (playtest
    #35: every inventory row rode on every beat as "item the player carries",
    and the 8B put the player's work gloves on the nurse in the paragraph).
    """
    rows: list[dict[str, Any]] = []
    index: dict[str, dict[str, Any]] = {}

    def add(code: Any, name: Any, kind: str, role: Any = "") -> None:
        c = str(code or "").strip()
        n = str(name or "").strip()
        r = str(role or "").strip()
        if not c or not n or n.upper() == c.upper():
            return
        key = c.upper()
        row = index.get(key)
        if row is not None:
            if r and not row.get("role"):
                row["role"] = r
            return
        row = {"code": c, "name": n, "kind": kind}
        if r:
            row["role"] = r
        index[key] = row
        rows.append(row)

    for npc in collect_local_npcs(context):
        add(npc.get("code"), npc.get("name"), "person", npc.get("role"))
    draft = draft if isinstance(draft, dict) else {}
    for npc in draft.get("npcs") or []:
        if isinstance(npc, dict):
            add(npc.get("code"), npc.get("name"), "person", npc.get("role"))
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    add(loc.get("code"), loc.get("name"), "place (where the player is)")
    for place in context.get("locations") or []:
        if isinstance(place, dict):
            add(place.get("code"), place.get("name"), "place")
    for place in draft.get("locations") or []:
        if isinstance(place, dict):
            add(place.get("code"), place.get("name"), "place")
    draft_text = draft_narration_text(draft) if draft else ""
    own = re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0]
    if own.startswith("__"):
        own = ""
    words = _text_words(" ".join((draft_text, own, str(ops_summary or ""))))
    codes = {c.upper() for c in re.findall(r"\b[A-Za-z]{1,3}\d{1,4}\b", f"{ops_summary} {own} {draft_text}")}
    for item in collect_inventory(context):
        if not _item_in_play(item, words, codes):
            continue
        worn = str(item.get("equipped_slot") or "").strip()
        add(item.get("code"), item.get("name"), "worn by the player (you)" if worn else "carried by the player (you)")
    for event in collect_relevant_events(context):
        add(event.get("code"), event.get("title") or event.get("name"), "event")
    return rows


# Engine text the draft copied into its prose (Stell's play1 T7, row 184): "[[L4]]Ruined Tower" and
# "[[Cbandit_1]]A bandit emerges ...". Two classes, by shape:
#  * a reference handle, a kind letter and a slug ("@Cbandit_1", from the engine's "Resolved player references"
#    note), bracketed, bare, or unwrapped by the label repair ("Cbandit_1"). No word of prose has an underscore.
#  * a line that holds a code and no sentence (a heading: "[[L4]]Ruined Tower"), or a code glued to the start of a
#    line's text with no space (op style). The heading goes; a glued code before a sentence goes, the sentence stays.
_REF_HANDLE_RE = re.compile(r"(?<!\w)(?:\[\[|@)?[A-Z][a-z0-9]*(?:_[a-z0-9]+)+(?![a-z0-9_])(?:\]\])?")
_DRAFT_CODE_RE = re.compile(r"\[\[(?:[A-Z]{1,3}\d{0,3}|L\d+|I\d+|E\d+|Q\d+)\]\]")
_GLUED_LINE_CODE_RE = re.compile(r"^([ \t]*)\[\[(?:[A-Z]{1,3}\d{0,3}|L\d+|I\d+|E\d+|Q\d+)\]\](?=\S)", re.MULTILINE)
_LABEL_LINE_WORDS_MAX = 6


def clean_draft_engine_text(text: str) -> tuple[str, list[str]]:
    """The draft's prose without engine handles and op-style code lines; and what was cut, for the ledger."""
    cut: list[str] = []
    out_lines: list[str] = []
    for line in str(text or "").split("\n"):
        handles = _REF_HANDLE_RE.findall(line)
        if handles:
            cut.extend(handles)
            line = _REF_HANDLE_RE.sub("", line)
            line = re.sub(r"[ \t]{2,}", " ", line)
            line = re.sub(r"[ \t]+([,.;:!?])", r"\1", line)
        if _DRAFT_CODE_RE.search(line):
            plain = _DRAFT_CODE_RE.sub(" ", line).strip()
            if plain and not re.search(r"[.!?\"”]", plain) and len(plain.split()) <= _LABEL_LINE_WORDS_MAX:
                # A heading: a code and a name, no sentence. Nothing to tell.
                cut.append(line.strip())
                continue
            glued = _GLUED_LINE_CODE_RE.match(line)
            if glued:
                cut.append(line[glued.end(1):glued.end()].strip())
                line = _GLUED_LINE_CODE_RE.sub(r"\1", line, count=1)
        out_lines.append(line)
    return "\n".join(out_lines), cut


def draft_narration_text(draft: dict[str, Any] | None, player_input: str = "", *, note: bool = False) -> str:
    if not isinstance(draft, dict):
        return ""
    text = str(draft.get("narration") or "").strip()
    if not text:
        segments = draft.get("narration_segments") or []
        text = "\n\n".join(
            str(seg.get("text") or "") for seg in segments if isinstance(seg, dict)
        ).strip()
    text = _DSL_DIRECTIVE_LINE_RE.sub("", text)
    text, cut = clean_draft_engine_text(text)
    if cut and note:
        try:
            from app import turn_ledger

            turn_ledger.note("prose", "draft_engine_text_cut", cut=[c[:80] for c in cut[:8]],
                             why="engine handles and op-style code lines are not prose for the beats")
        except Exception:
            pass
    if player_input:
        # Lines the draft wrote for the player never reach the beat writer
        # (playtest #30). Checked before the collapse, while dialogue
        # paragraphs still show who speaks.
        kept, _dropped = drop_invented_player_speech([text], player_input)
        text = kept[0] if kept else text
    return _collapse_ws(text)


def draft_slices(text: str, count: int) -> list[str]:
    """Cut the draft into `count` consecutive slices, one per beat, never inside a quotation."""
    count = max(1, int(count or 1))
    units: list[str] = []
    for block in _BLOCK_SPLIT_RE.split(str(text or "")):
        units.extend(speech_units(block))
    units = [u for u in units if u.strip()]
    if not units:
        return [""] * count
    total = sum(len(u) for u in units)
    slices: list[list[str]] = [[] for _ in range(count)]
    running = 0
    for unit in units:
        # Assign by where the unit starts in the draft, so slices follow its order.
        slot = min(count - 1, int(running * count / max(1, total)))
        slices[slot].append(unit)
        running += len(unit)
    return [" ".join(part).strip() for part in slices]


def fight_slices(text: str, parts: list[str], player_input: str = "") -> list[str]:
    """
    The draft cut at the player's attempt, one slice per fight part (see fight_beat_parts).

    The attempt's slice runs to the sentence where the player attacks (app/attack_line.players_attack_sentence) or
    does the line's one act (act_told_in), and takes the sentences after it that still tell what the blow did
    ("Your fist connects ..."); the reaction's slice is the rest. A part before the attempt (an event) gets what came
    before the attack. With no such sentence, or no attempt this turn, the cut is by length (draft_slices).
    """
    count = len(parts)
    if "attempt" not in parts:
        return draft_slices(text, count)
    from app import attack_line

    units: list[str] = []
    for block in _BLOCK_SPLIT_RE.split(str(text or "")):
        units.extend(speech_units(block))
    units = [u for u in units if u.strip()]
    act = typed_act(player_input)
    start = next((i for i, u in enumerate(units)
                  if attack_line.players_attack_sentence(u) or act_told_in(u, act)), None)
    if start is None:
        return draft_slices(text, count)
    end = start + 1
    # The attack's passage, as attack_line reads it: at most PASSAGE_SENTENCES sentences that still tell the blow.
    while end < len(units) and end - start < attack_line.PASSAGE_SENTENCES and attack_line.is_attack_sentence(units[end]):
        end += 1
    pieces: dict[str, list[str]] = {"attempt": units[:end] if parts[0] == "attempt" else units[start:end],
                                    "reaction": units[end:]}
    if parts[0] != "attempt":
        pieces[parts[0]] = units[:start]
    return [" ".join(pieces.get(p) or []).strip() for p in parts]


def scene_facts(
    context: dict[str, Any],
    draft: dict[str, Any] | None,
    player_input: str,
    roster: list[dict[str, Any]],
) -> dict[str, Any]:
    """Who is who, where, and who said what: the draft's facts, for every beat."""
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    facts: dict[str, Any] = {"where": str(loc.get("name") or "")}
    keeper = loc.get("keeper") if isinstance(loc.get("keeper"), dict) else {}
    if loc.get("inside_venue") and keeper.get("name"):
        facts["keeper"] = str(keeper["name"])
    # Whose place is whose (playtest #16): Aria the baker sold the herbs in
    # Elara's shop. The engine's workplace record rides on each cast entry.
    here_id = int(loc.get("id") or 0)
    workplaces = {
        str(npc.get("code") or "").upper(): npc
        for npc in collect_local_npcs(context)
        if isinstance(npc, dict) and npc.get("code")
    }
    cast: list[dict[str, Any]] = []
    seen: set[str] = set()
    low_draft = draft_narration_text(draft).lower()
    for row in roster:
        # With a draft, the cast is who the draft put in the scene; a bystander
        # on the location record is not handed to the writer to stage.
        if row.get("kind") == "person" and (not low_draft or row["name"].lower() in low_draft):
            entry = {"name": row["name"], "code": row["code"]}
            if row.get("role"):
                entry["role"] = row["role"]
            record = workplaces.get(str(row["code"]).upper()) or {}
            # On or off duty right now (playtest #83): the role is the job.
            if isinstance(record.get("duty"), dict):
                from app.shifts import job_of, working_fields

                entry["role"] = job_of(entry.get("role") or record.get("role"))
                entry.update(working_fields(record["duty"]))
            workplace_id = int(record.get("workplace_id") or 0)
            if workplace_id and workplace_id == here_id:
                entry["works_here"] = True
            elif record.get("workplace"):
                entry["works_at"] = str(record["workplace"])
            cast.append(entry)
            seen.add(row["name"].lower())
    draft = draft if isinstance(draft, dict) else {}
    # With the census on the model never makes a person: a name its op made up
    # is not handed to every beat as cast (play1 T5, row 175).
    known = _known_person_names(context) if _census_on() else None
    for npc in draft.get("npcs") or []:
        if not isinstance(npc, dict):
            continue
        name = str(npc.get("name") or "").strip()
        if known is not None and name.lower() not in known:
            continue
        if name and name.lower() not in seen:
            entry = {"name": name}
            if npc.get("role"):
                entry["role"] = str(npc.get("role"))
            cast.append(entry)
            seen.add(name.lower())
    if cast:
        facts["cast"] = cast[:8]
    draft_player = draft.get("player") if isinstance(draft.get("player"), dict) else {}
    if draft_player.get("move_to_location"):
        facts["player_moves_to"] = str(draft_player["move_to_location"])
    else:
        inside = _draft_goes_inside(context, draft)
        stays = "" if inside else _player_stays_in(context, draft, player_input)
        if inside:
            facts["player_goes_inside"] = inside
        if stays:
            facts["player_stays_in"] = stays
    spoken: list[dict[str, str]] = [
        {"speaker": "player", "words": _trim(q, 300)} for q in player_quotes(player_input)
    ]
    names = {row["code"].upper(): row["name"] for row in roster}
    names.update({row["name"].upper(): row["name"] for row in roster})
    for convo in draft.get("conversations") or []:
        if not isinstance(convo, dict):
            continue
        words = str(convo.get("topic") or convo.get("summary") or "").strip()
        code = str(convo.get("npc_code") or "").strip().upper()
        speaker = names.get(code) or str(convo.get("npc_name") or "").strip()
        if words and speaker:
            spoken.append({"speaker": speaker, "words": _trim(words, 300)})
    if spoken:
        facts["spoken"] = spoken[:8]
    return facts


def _draft_goes_inside(context: dict[str, Any], draft: dict[str, Any]) -> str:
    """
    "the shop" when the draft's prose takes the player into a building with no MOVE, else "".

    Playtest #16: the draft walked the player into a herb shop without a MOVE.
    The engine makes that building a place from the final prose
    (app/world.py _venue_shown_in_prose), so the writer keeps the player going
    inside instead of being told they stay in the street.
    """
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    if loc.get("inside_venue"):
        return ""
    try:
        from app.venues import entry_in_prose

        shown = entry_in_prose(draft_narration_text(draft))
    except Exception:
        return ""
    return f"the {shown['noun']}" if shown else ""


def _player_stays_in(context: dict[str, Any], draft: dict[str, Any], player_input: str) -> str:
    """
    The place the player is still in when this turn ends, or "" when the turn may move them.

    Playtest #20: a travel-shaped line with no MOVE and no place the engine
    could resolve left the player standing in Eldoria's Edge while the prose
    walked them down an alley and into a shop. The engine keeps them here
    unless the draft moves them, the line names a known place, or the line
    walks through a doorway (app/world.py resolve_movement), so the writer
    is told the same.
    """
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    name = str(loc.get("name") or "").strip()
    if not name:
        return ""
    player = draft.get("player") if isinstance(draft.get("player"), dict) else {}
    if player.get("move_to_location") or player.get("move_to_location_code") or draft.get("map_walk"):
        return ""
    if any(isinstance(row, dict) and row.get("name") for row in draft.get("locations") or []):
        return ""
    text = re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0].lower()
    if str(player_input or "").startswith("__"):
        return ""
    try:
        from app.world import venue_move_intent

        if venue_move_intent(text):
            return ""
    except Exception:
        return ""
    contract = context.get("movement_contract") if isinstance(context.get("movement_contract"), dict) else {}
    places = [str(p) for p in contract.get("known_places") or [] if str(p or "").strip()]
    places += [str(v.get("name") or "") for v in contract.get("venues_here") or [] if isinstance(v, dict)]
    # In a plotted town the buildings beside the player (docs/TownGrid.md 5.3).
    town = contract.get("town") if isinstance(contract.get("town"), dict) else {}
    places += [str(v.get("name") or "") for v in town.get("places_here") or [] if isinstance(v, dict)]
    if any(len(p) >= 3 and p.lower() in text for p in places):
        return ""
    return name


def build_paragraph_briefs(
    budget: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    ledger: NarrationLedger,
    ops_summary: str = "",
    draft: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    roles = list(budget.get("beat_roles") or _beat_roles(int(budget.get("paragraphs") or 1)))
    loc = ""
    current = context.get("current_location")
    if isinstance(current, dict):
        loc = str(current.get("name") or current.get("code") or "")
    draft_text = draft_narration_text(draft, player_input, note=True)
    state_ops = _state_ops_only(ops_summary)
    must_pool = _must_cover_candidates(context, player_input, state_ops, draft_text, draft)
    own_line = player_own_line(player_input)
    roster = entity_roster(context, draft, player_input=player_input, ops_summary=state_ops)
    may_mention = roster[:14]
    facts = scene_facts(context, draft, player_input, roster)
    parts = [str(p) for p in budget.get("beat_parts") or []] if len(budget.get("beat_parts") or []) == len(roles) else []
    if parts and draft_text:
        slices = fight_slices(draft_text, parts, player_input)
    else:
        slices = draft_slices(draft_text, len(roles)) if draft_text else [""] * len(roles)
    quotes = player_quotes(player_input)
    real_input = bool(player_input) and not str(player_input).startswith("__")
    # An event turn hands the event to one beat (Stell, 2026-12-15); a fight's attempt is told in its own beat.
    event_index = event_beat_index(roles, parts) if is_event_turn(player_input) else None
    attempt_index = parts.index("attempt") if "attempt" in parts else None
    if parts:
        from app import turn_ledger

        turn_ledger.note("narration", "fight_beats", parts=parts,
                         slices=[len(s) for s in slices], why="one paragraph per event, attempt and reaction")
    # The beat that answers the player: the first slice where someone other
    # than the player speaks, else the first beat.
    answer_index = 0
    if attempt_index is not None:
        answer_index = attempt_index
    elif real_input:
        npc_lines = [i for i, piece in enumerate(slices) if _slice_has_npc_speech(piece, quotes)]
        player_line = [i for i, piece in enumerate(slices) if any(_is_player_line(s, quotes) for s in quoted_spans(piece))]
        if npc_lines:
            answer_index = npc_lines[0]
        elif player_line:
            # Nobody answers aloud: the beat after the player's line carries the reaction.
            answer_index = min(len(roles) - 1, player_line[0] + 1)
    spoke = player_spoke(player_input)
    # Who the player is talking to, decided by the engine (app/conversation.py).
    from app.conversation import writer_view

    talk = writer_view(context.get("conversation_turn"))
    answerers = ", ".join((talk or {}).get("who_answers") or [])
    # What the player is in the middle of (app/scene_thread.py, playtest #20).
    from app.scene_thread import writer_view as thread_writer_view

    thread = thread_writer_view(context.get("scene_thread"))
    briefs: list[dict[str, Any]] = []
    for index, role in enumerate(roles):
        cover = []
        if real_input and index == answer_index:
            to = f" (the player is talking to {answerers}; {answerers} answers)" if answerers else ""
            cover.append(f"Respond to player intent{to}: {_trim(player_input, 160)}")
        if must_pool:
            cover.append(must_pool[index % len(must_pool)])
        if role in {"pressure", "hook"} and real_input:
            cover.append(
                "End on a consequence, new pressure, or concrete detail. "
                "Do not restate the player's options as a menu, and do not decide anything for the player: "
                "end on the situation as it stands."
            )
        brief: dict[str, Any] = {
            "beat_index": index + 1,
            "beat_count": len(roles),
            "beat_role": role,
            "must_cover": cover,
            "may_mention": may_mention,
            "scene_facts": facts,
            "forbidden_repeat": ledger.forbidden_repeats()[-20:],
            "previous_attempt_texts": ledger.previously_attempted_texts(index)[:4],
            "player_intent": _trim(player_input, 400),
            "location_now": loc,
            "model_limits": {
                "max_tokens": int(budget.get("max_tokens_per_paragraph") or 200),
                "max_chars": int((budget.get("chars_per_paragraph") or {}).get("max") or 420),
                "min_chars": int((budget.get("chars_per_paragraph") or {}).get("min") or 200),
            },
        }
        if draft_text:
            brief["scene_draft"] = _trim(draft_text, 1400)
            brief["draft_slice"] = slices[index]
        if quotes:
            brief["player_speech"] = [{"speaker": "player", "words": _trim(q, 300)} for q in quotes]
        if own_line:
            # Everything the player says and does this turn (playtest #30).
            brief["player_line"] = _trim(own_line, 400)
            # The hands-on act the player declared, which only "you" do (playtest #77).
            from app.prose_state import declared_act

            act = declared_act(own_line)
            if act:
                brief["player_act"] = act["phrase"]
                # And how the dice decided it (playtest #85a): the writer keeps it.
                mech = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
                if isinstance(mech.get("act_outcome"), dict):
                    brief["act_outcome"] = mech["act_outcome"]
            # How the last rolled act went, so a writer does not redo or undo
            # it from recall (playtest #85a, T8 "already polished"; #85 review:
            # only the draft had it).
            mech = context.get("mechanics_context") if isinstance(context.get("mechanics_context"), dict) else {}
            if isinstance(mech.get("previous_act"), dict) and mech["previous_act"].get("outcome"):
                brief["previous_act"] = mech["previous_act"]
        if talk:
            brief["conversation"] = talk
        if thread:
            brief["scene_thread"] = thread
        if spoke and index > answer_index:
            brief["reply_status"] = REPLY_GIVEN_NOTE
            brief["player_intent"] = "Already answered above: " + _trim(player_input, 200)
        # The one beat that tells the event or the attempt; the others are handed only their own part.
        told_index = event_index if event_index is not None else attempt_index
        if told_index is not None and index != told_index:
            if index < told_index:
                # Before it: the lead-up. The event has not happened yet in this paragraph.
                brief["player_intent"] = ""
            else:
                brief["reply_status"] = REPLY_GIVEN_NOTE
                brief["player_intent"] = "Already answered above: " + _trim(player_input, 200)
            if attempt_index is not None:
                for key in ("player_act", "act_outcome", "previous_act"):
                    brief.pop(key, None)
                brief["must_cover"] = [c for c in brief.get("must_cover") or []
                                       if not str(c).startswith("Respond to player intent")]
        briefs.append(brief)
    # An unnamed figure is shown as what it is, not by its number (app/unnamed.py).
    from app.unnamed import story_names, story_view

    return story_view(briefs, story_names(context))


def _state_ops_only(ops_summary: str) -> str:
    """The ops summary minus its turn_summary echo, which is prose and not an op."""
    parts = [p.strip() for p in str(ops_summary or "").split("; ")]
    return "; ".join(p for p in parts if p and not p.startswith("summary:"))


def _must_cover_candidates(
    context: dict[str, Any],
    player_input: str,
    ops_summary: str,
    draft_text: str = "",
    draft: dict[str, Any] | None = None,
) -> list[str]:
    # The draft's ops reach a beat as the facts themselves, in the shape of the
    # items below. They used to ride as one "Honor state ops: npc:Name" line, and
    # the 8B told the label as a fact: "Oddny Steinarsdottir, an agent of the
    # Honor state ops" (Stell's play1 T5, row 175).
    items: list[str] = []
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    if loc.get("name"):
        items.append(f"Ground the scene in {loc.get('name')}.")
    low_draft = draft_text.lower()
    for npc in collect_local_npcs(context)[:4]:
        name = str(npc.get("name") or "").strip()
        # With a draft, only people the draft put in this scene: a bystander on
        # the location record is not a beat the writer has to stage.
        if name and (not draft_text or name.lower() in low_draft):
            items.append(f"NPC presence: {name}")
    for name in draft_people_to_stage(context, draft, draft_text):
        line = f"NPC presence: {name}"
        if line not in items:
            items.append(line)
    for event in collect_relevant_events(context)[:4]:
        if event.get("title"):
            items.append(f"Event pressure: {event.get('title')}")
    draft = draft if isinstance(draft, dict) else {}
    for event in (draft.get("events") or [])[:4]:
        title = str(event.get("title") or "").strip() if isinstance(event, dict) else ""
        line = f"Event pressure: {title}"
        if title and line not in items:
            items.append(line)
    return items


def _known_person_names(context: dict[str, Any]) -> set[str]:
    """Lower-cased names of the people the engine holds in this turn's context."""
    names = {str(n.get("name") or "").strip().lower() for n in collect_local_npcs(context)}
    for key in ("npcs", "known_npcs"):
        for row in context.get(key) or []:
            if isinstance(row, dict) and row.get("name"):
                names.add(str(row["name"]).strip().lower())
    for place in context.get("locations") or []:
        for row in (place.get("npcs") if isinstance(place, dict) else None) or []:
            if isinstance(row, dict) and row.get("name"):
                names.add(str(row["name"]).strip().lower())
    names.discard("")
    return names


def draft_people_to_stage(
    context: dict[str, Any], draft: dict[str, Any] | None, draft_text: str = ""
) -> list[str]:
    """
    The people a draft's NPC ops name that a beat may be told to stage.

    Only people the engine will keep: the draft's prose shows them (an op for a
    person the prose never shows is not filed: unshown_person_not_filed, play1
    T4 "Helga Ragnarsdottir"), and, with the census on, the engine already holds
    them (the model never makes a person: figure_left_in_prose, play1 T5
    "Oddny Steinarsdottir").
    """
    draft = draft if isinstance(draft, dict) else {}
    low_draft = str(draft_text or "").lower()
    census_on = _census_on()
    known = _known_person_names(context) if census_on else set()
    out: list[str] = []
    for npc in (draft.get("npcs") or [])[:4]:
        name = str(npc.get("name") or "").strip() if isinstance(npc, dict) else ""
        if not name or name in out:
            continue
        if low_draft and name.lower() not in low_draft:
            continue
        if census_on and name.lower() not in known:
            continue
        out.append(name)
    return out


def _census_on() -> bool:
    try:
        from app import census

        return census.enabled()
    except Exception:
        return False


def _entity_codes(context: dict[str, Any]) -> list[str]:
    codes: list[str] = []
    for npc in collect_local_npcs(context):
        if npc.get("code"):
            codes.append(str(npc["code"]))
    for place in context.get("locations") or []:
        if isinstance(place, dict) and place.get("code"):
            codes.append(str(place["code"]))
    loc = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
    if loc.get("code"):
        codes.append(str(loc["code"]))
    for item in collect_inventory(context):
        if item.get("code"):
            codes.append(str(item["code"]))
    for event in collect_relevant_events(context):
        if event.get("code"):
            codes.append(str(event["code"]))
    # de-dupe preserve order
    seen: set[str] = set()
    out: list[str] = []
    for code in codes:
        if code not in seen:
            seen.add(code)
            out.append(code)
    return out


def default_paragraph_writer(brief: dict[str, Any], previous_paragraph: str, ledger: NarrationLedger) -> str:
    """
    Deterministic placeholder writer used when no LLM callback is supplied.
    Real wiring will pass an LLM writer; tests and dual-role benches can use this.
    """
    role = str(brief.get("beat_role") or "act")
    loc = str(brief.get("location_now") or "the area")
    intent = str(brief.get("player_intent") or "").strip()
    cover = "; ".join(str(x) for x in (brief.get("must_cover") or [])[:2])
    forbidden = ledger.forbidden_repeats()
    max_chars = int((brief.get("model_limits") or {}).get("max_chars") or 420)

    templates = {
        "establish": f"At {loc}, the immediate scene settles into usable detail—routes, watchers, and pressure the player can act on.",
        "act": f"Action takes hold in {loc}." + (f" Intent: {intent}." if intent and not intent.startswith("__") else ""),
        "react": f"The place answers: a shift in posture, a sound, or an NPC response that confirms the world noticed.",
        "consequence": f"A concrete consequence lands without undoing prior facts—cost, opportunity, or a new constraint.",
        "pressure": f"Pressure tightens around {loc}: time, witnesses, or a new constraint lands.",
        "hook": f"A concrete detail in {loc} remains unresolved — not a menu of options, a fact the player can act on.",
        "choice": f"A concrete detail in {loc} remains unresolved — not a menu of options, a fact the player can act on.",
    }
    text = templates.get(role, templates["act"])
    if cover:
        text += f" Focus: {cover}."
    if previous_paragraph:
        # avoid starting with same 6 words
        prev_start = " ".join(previous_paragraph.split()[:6]).lower()
        if " ".join(text.split()[:6]).lower() == prev_start:
            text = "Then " + text[0].lower() + text[1:] if text else text
    for fact in forbidden:
        # crude de-dupe: if a full forbidden sentence fragment appears, drop a clause
        frag = fact[:48]
        if frag and frag.lower() in text.lower():
            text = text.replace(frag, "").replace(frag.lower(), "")
    text = _collapse_ws(text)
    return text[:max_chars]


def run_narration_pipeline(
    context: dict[str, Any],
    player_input: str,
    *,
    config: dict[str, Any] | None = None,
    ops_summary: str = "",
    turn_number: int = 0,
    writer: Callable[[dict[str, Any], str, NarrationLedger], str] | None = None,
    consolidator: Callable[[list[str], NarrationLedger], list[str]] | None = None,
    ledger_path: Path | None = None,
    draft: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Build narration_segments via adaptive budget + cascade checks + ledger.

    `writer(brief, previous_paragraph, ledger) -> text`
    When writer is None, uses deterministic default_paragraph_writer (no LLM).
    """
    budget = plan_paragraph_budget(context, player_input, config)
    # Prefer caller turn_number; if missing, infer from context history.
    resolved_turn = int(turn_number or 0) or infer_turn_number(context)
    ledger = NarrationLedger(turn=resolved_turn, player_input=player_input, budget=budget)
    briefs = build_paragraph_briefs(budget, context, player_input, ledger, ops_summary, draft=draft)
    quotes = player_quotes(player_input)
    # The turn's one hands-on act, and the beat that has told it (Stell's play1 T7: "i punch the bandit"
    # was told in beats 1 and 3, a road paragraph between). Once told, later beats get the reply-given
    # status the spoken case already has, and a later beat that tells it again is the "double" below.
    act = typed_act(player_input)
    act_told_at: int | None = None
    act_told_text = ""
    write = writer or default_paragraph_writer
    max_edits = _env_int("AI_RPG_NARRATION_PIPELINE_MAX_EDITS", DEFAULT_MAX_PAIR_EDITS)
    use_consolidator = consolidator is not None and not budget.get("skip_consolidator")
    max_chars = int((budget.get("chars_per_paragraph") or {}).get("max") or 480)

    try:
        from app.generation_progress import set_preview, update as progress_update
    except Exception:  # pragma: no cover
        def progress_update(*_a: Any, **_k: Any) -> None:
            return None

        def set_preview(*_a: Any, **_k: Any) -> None:
            return None

    total_beats = max(1, len(briefs))
    progress_update(
        "narration",
        f"Writing scene in {total_beats} paragraph beat(s)…",
        step=0,
        total_steps=total_beats + 1,
        line=f"Narration pipeline: {total_beats} beats ({budget.get('tier')})",
    )

    paragraphs: list[str] = []
    for brief in briefs:
        index = int(brief["beat_index"]) - 1
        role = str(brief.get("beat_role") or "act")
        previous = paragraphs[-1] if paragraphs else ""
        # refresh forbidden from ledger
        brief["forbidden_repeat"] = ledger.forbidden_repeats()[-20:]
        if act_told_at is not None and index > act_told_at:
            brief["must_cover"] = [c for c in brief.get("must_cover") or []
                                   if not str(c).startswith("Respond to player intent")]
            brief["reply_status"] = REPLY_GIVEN_NOTE
            brief["player_intent"] = "Already answered above: " + _trim(player_input, 200)
        # The writer gets the previous paragraph's last line once, from its own
        # payload. A 400-character tail here as well was most of a 480-character
        # paragraph, twice, and the beat opened by restating it (playtest #29).
        progress_update(
            "narration_write",
            f"Drafting paragraph {index + 1}/{total_beats} ({role})…",
            step=index + 1,
            total_steps=total_beats + 1,
            line=f"Writing beat {index + 1}/{total_beats}: {role}",
        )

        text = polish_paragraph(write(brief, previous, ledger), max_chars=max_chars)
        ledger.record_attempt("write", index, brief, text, "proposed")

        # Truncated / garbage first drafts: one rewrite with a stronger finish rule.
        if not text or looks_garbage_fragment(text) or looks_truncated(text):
            rewrite_brief = dict(brief)
            rewrite_brief["rules_extra"] = [
                "Finish every sentence with period/question/exclamation.",
                "Do not cut off mid-word.",
                "Write complete prose only.",
            ]
            retry = polish_paragraph(write(rewrite_brief, previous, ledger), max_chars=max_chars)
            ledger.record_attempt("write_retry_truncated", index, rewrite_brief, retry, "proposed")
            if retry and not looks_garbage_fragment(retry):
                text = retry

        # Speaker and re-answer checks (playtest #5, #6). One rewrite with the
        # problem named; a second failure loses the beat, never the turn.
        problems = _beat_speech_problems(paragraphs, text, quotes)
        if problems and text:
            rewrite_brief = dict(brief)
            rewrite_brief["rules_extra"] = list(brief.get("rules_extra") or []) + problems
            retry = polish_paragraph(write(rewrite_brief, previous, ledger), max_chars=max_chars)
            ledger.record_attempt(
                "write_retry_speech", index, rewrite_brief, retry, "proposed", issues=problems
            )
            if retry and not looks_garbage_fragment(retry) and not _beat_speech_problems(paragraphs, retry, quotes):
                text = retry
            elif quotes and player_words_misattributed(text, quotes):
                ledger.record_attempt(
                    "drop_beat", index, {"role": role}, text, "rejected",
                    issues=["player_words_given_to_another_speaker"],
                )
                continue
            # A re-answer that survives the retry is trimmed by the speech pass
            # below and again on the assembled turn.

        # The player's act told again after an earlier beat told it: one rewrite as for a double,
        # then the beat goes (never the turn).
        if act_told_at is not None and text and act_told_in(text, act):
            again = act_told_in(text, act)
            rewrite_brief = dict(brief)
            rewrite_brief["forbidden_repeat"] = list(brief.get("forbidden_repeat") or [])[:20] + [
                s[:160] for s in act_told_in(act_told_text, act)
            ] + [s[:160] for s in again]
            rewrite_brief["rules_extra"] = [
                "Do not restate the previous paragraph.",
                "Advance the scene with new sensory detail or consequence.",
                "Finish every sentence cleanly.",
            ]
            retry = polish_paragraph(write(rewrite_brief, previous, ledger), max_chars=max_chars)
            ledger.record_attempt("write_retry_act_told_again", index, rewrite_brief, retry, "proposed",
                                  issues=["player_act_told_again"])
            if retry and not looks_garbage_fragment(retry) and not act_told_in(retry, act):
                text = retry
            else:
                ledger.record_attempt("drop_beat", index, {"role": role}, text, "rejected",
                                      issues=["player_act_told_again"])
                try:
                    from app import turn_ledger

                    turn_ledger.note("prose", "player_act_retold_beat_dropped", beat=index + 1,
                                     act=str(act.get("verb") if act else ""), sentences=[s[:120] for s in again[:3]])
                except Exception:
                    pass
                continue

        if paragraphs:
            edits = 0
            while edits <= max_edits:
                check = check_adjacent_paragraphs(paragraphs[-1], text)
                ledger.record_attempt(
                    "adjacent_check",
                    index,
                    {"earlier_tail": paragraphs[-1][-200:], "later": text},
                    json.dumps(check.get("issues") or [], ensure_ascii=True),
                    "accepted" if check.get("pass") else "rejected",
                    issues=[i.get("detail", "") for i in check.get("issues") or [] if isinstance(i, dict)],
                    edit_ops=list(check.get("edit_ops") or []),
                )
                if check.get("pass"):
                    break
                issue_types = {
                    str(i.get("type") or "")
                    for i in (check.get("issues") or [])
                    if isinstance(i, dict)
                }
                ops = [op for op in check.get("edit_ops") or [] if str(op.get("target") or "later") == "later"]
                needs_rewrite = "double" in issue_types or "truncated" in issue_types or any(
                    str(op.get("op") or "").lower() in {"rewrite", "drop", "reject"} for op in ops
                )
                if needs_rewrite:
                    # Full rewrite instead of delete_span shredding.
                    rewrite_brief = dict(brief)
                    rewrite_brief["forbidden_repeat"] = (
                        list(ledger.forbidden_repeats())[:20]
                        + [paragraphs[-1][:160], text[:160]]
                    )
                    rewrite_brief["rules_extra"] = [
                        "Do not restate the previous paragraph.",
                        "Advance the scene with new sensory detail or consequence.",
                        "Finish every sentence cleanly.",
                    ]
                    rewritten = polish_paragraph(
                        write(rewrite_brief, paragraphs[-1], ledger),
                        max_chars=max_chars,
                    )
                    ledger.record_attempt(
                        "rewrite",
                        index,
                        {"reason": sorted(issue_types), "ops": ops},
                        rewritten,
                        "proposed",
                        edit_ops=ops,
                    )
                    if rewritten and not looks_garbage_fragment(rewritten):
                        # Accept rewrite only if overlap improved or unique enough
                        ov = jaccard(token_set(paragraphs[-1]), token_set(rewritten))
                        if ov < OVERLAP_DROP and rewritten != text:
                            text = rewritten
                            edits += 1
                            continue
                    # Cannot salvage: skip this beat rather than publish shreds
                    text = ""
                    break
                if not ops:
                    break
                edited = apply_edit_ops(text, ops)
                ledger.record_attempt("edit", index, ops, edited, "proposed", edit_ops=ops)
                if not edited or looks_garbage_fragment(edited):
                    text = ""
                    break
                text = edited
                edits += 1

        text = polish_paragraph(text, max_chars=max_chars)
        if not text or looks_garbage_fragment(text):
            ledger.record_attempt(
                "drop_beat",
                index,
                {"role": role},
                text or "",
                "rejected",
                issues=["unusable_after_checks"],
            )
            progress_update(
                "narration_drop",
                f"Dropped weak beat {index + 1}; continuing…",
                step=index + 1,
                line=f"Dropped unusable beat {index + 1} ({role})",
            )
            continue

        # Final overlap guard before commit
        if paragraphs:
            ov = jaccard(token_set(paragraphs[-1]), token_set(text))
            if ov >= OVERLAP_DROP:
                ledger.record_attempt(
                    "drop_overlap",
                    index,
                    {"overlap": round(ov, 3)},
                    text,
                    "rejected",
                    issues=[f"overlap={ov:.0%}"],
                )
                continue

        if paragraphs:
            trimmed, echo_dropped = drop_tail_echo_openers([paragraphs[-1], text])
            if echo_dropped:
                ledger.record_attempt(
                    "drop_tail_echo", index, {"dropped": echo_dropped[:2]}, trimmed[-1], "accepted",
                    issues=["opened_on_previous_last_line"],
                )
                text = polish_paragraph(trimmed[-1], max_chars=max_chars)
                if not text or looks_garbage_fragment(text):
                    continue
            trimmed, speech_dropped = drop_repeated_speech(paragraphs + [text])
            if speech_dropped:
                ledger.record_attempt(
                    "drop_repeated_speech", index, {"dropped": speech_dropped[:4]}, trimmed[-1], "accepted",
                    issues=["spoken_line_already_said"],
                )
                text = polish_paragraph(trimmed[-1], max_chars=max_chars)
                if not text or looks_garbage_fragment(text):
                    continue

        paragraphs.append(text)
        if act is not None and act_told_at is None and act_told_in(text, act):
            act_told_at, act_told_text = index, text
        first = re.split(r"(?<=[.!?])\s+", text.strip())[0] if text.strip() else ""
        if first and not looks_truncated(first):
            ledger.add_said_fact(first, index)
        # Spoken lines too: with only first sentences on the list, the writer
        # never saw that it had already given the reply (playtest #5).
        for spoken in quoted_spans(text):
            if len(spoken.split()) >= 3:
                ledger.add_said_fact(f'"{spoken}"', index)
        set_preview(text, append_paragraph=True)
        progress_update(
            "narration_accept",
            f"Accepted paragraph {len(paragraphs)} ({role}).",
            step=index + 1,
            line=f"Accepted beat {index + 1}: {_trim(text, 96)}",
        )

        # cascade: re-check pairs; drop garbage after cascade edits
        if len(paragraphs) >= 2:
            paragraphs, pair_reports = cascade_fix_pairs(paragraphs, max_edits=max_edits)
            paragraphs = [
                p
                for p in (polish_paragraph(x, max_chars=max_chars) for x in paragraphs)
                if p and not looks_garbage_fragment(p)
            ]
            for report in pair_reports[-3:]:
                ledger.record_attempt(
                    "cascade",
                    (report.get("pair") or [None, None])[-1],
                    report,
                    "",
                    "accepted" if report.get("pass") else "rejected",
                    issues=[i.get("detail", "") for i in report.get("issues") or [] if isinstance(i, dict)],
                )

    progress_update(
        "narration_consolidate",
        "Polishing scene continuity…",
        step=total_beats + 1,
        total_steps=total_beats + 1,
        line="Consolidating paragraphs…",
    )
    if use_consolidator:
        beats = list(paragraphs)
        paragraphs = consolidator(paragraphs, ledger)  # type: ignore[misc]
        paragraphs, reordered = keep_beat_order(beats, list(paragraphs))
        if reordered:
            ledger.record_attempt("consolidate_order", None, {"mode": "beat_order"}, "", "accepted",
                                  issues=["consolidator_reordered_beats"])
            try:
                from app import turn_ledger

                turn_ledger.note("prose", "consolidator_order_restored", paragraphs=len(paragraphs))
            except Exception:
                pass
        ledger.record_attempt("consolidate", None, {"mode": "callback"}, "\n\n".join(paragraphs)[:500], "accepted")
        paragraphs = consolidate_scene_heuristic(paragraphs, ledger)
    elif budget.get("skip_consolidator"):
        ledger.record_attempt(
            "consolidate",
            None,
            {"skipped": True, "reason": "low_density_or_two_para", "paragraphs": len(paragraphs), "density": (budget.get("density") or {}).get("score")},
            "",
            "accepted",
            issues=["consolidator_skipped"],
        )
        paragraphs = consolidate_scene_heuristic(paragraphs, ledger)
    elif _env_bool("AI_RPG_NARRATION_PIPELINE_CONSOLIDATE", True):
        paragraphs = consolidate_scene_heuristic(paragraphs, ledger)

    paragraphs = [
        p
        for p in (polish_paragraph(x, max_chars=max_chars) for x in paragraphs)
        if p and not looks_garbage_fragment(p)
    ]
    if not paragraphs:
        paragraphs = ["The scene holds, waiting for the next clear choice."]

    set_preview("\n\n".join(paragraphs), append_paragraph=False)
    ledger.final_paragraphs = paragraphs
    ledger.final_narration = "\n\n".join(paragraphs)
    for attempt in ledger.attempts:
        if attempt.kind == "write" and attempt.status == "proposed":
            # mark last write per para as accepted if present in final
            if any(_norm(attempt.output_text[:80]) in _norm(p) or _norm(p[:80]) in _norm(attempt.output_text) for p in paragraphs):
                attempt.status = "accepted"
            else:
                attempt.status = "superseded"

    if ledger_path is None:
        trace_dir = Path(os.getenv("AI_RPG_MODEL_TRACE_DIR") or (Path("data") / "model_traces"))
        ledger_path = trace_dir / ledger_file_name(resolved_turn)
    save_ledger(ledger, Path(ledger_path))

    segments = [{"label": "paragraph", "text": p} for p in paragraphs]
    return {
        "narration_segments": segments,
        "narration": ledger.final_narration,
        "budget": budget,
        "ledger_path": str(ledger_path),
        "ledger": ledger.to_dict(),
        "pipeline_version": PIPELINE_VERSION,
        "consolidator_skipped": bool(budget.get("skip_consolidator")),
    }


# Verbs that are talk, not a hands-on act; and verbs of going, which a scene tells
# beat after beat without retelling anything ("you walk on").
_TALK_VERBS = frozenset({
    "say", "ask", "tell", "reply", "answer", "call", "shout", "yell", "whisper", "greet", "introduce", "speak",
    "talk", "thank", "explain", "mention", "chat", "respond", "nod", "try", "want", "wish", "think", "wonder",
})
_GOING_VERBS = frozenset({
    "walk", "go", "head", "run", "travel", "ride", "move", "step", "follow", "enter", "leave", "climb", "return",
    "continue", "approach", "wander", "sail", "swim", "drive", "march", "hurry", "wait", "rest", "sleep", "look",
    "watch", "listen", "search", "explore",
})
# A blow told as a thing thrown: "You throw a powerful punch" for "i punch the bandit".
_ACT_AS_NOUN_VERBS = r"(?:throw|throws|land|lands|deliver|delivers|swing|swings|aim|aims)"


def typed_act(player_input: str) -> dict[str, Any] | None:
    """
    The turn's one hands-on act from the player's own line: {"verb", "stems"}, or None.

    Only a line with exactly one first-person act clause ("i punch the bandit"); talk
    and going are left out (a scene tells walking in several beats and is right to).
    """
    own = player_own_line(player_input)
    if not own:
        return None
    text = _QUOTE_SPAN_RE.sub(" ", own)
    acts: list[tuple[str, set[str]]] = []
    for clause in re.split(r"[.!?;,]|\band\b|\bthen\b", text):
        m = re.match(r"\s*I\s+(?:\w+ly\s+)?([a-z]{3,})\b(.*)$", clause.strip(), re.I)
        if m:
            acts.append((m.group(1).lower(), content_stems(m.group(2))))
    if len(acts) != 1:
        return None
    verb, stems = acts[0]
    if verb in _TALK_VERBS or verb in _GOING_VERBS:
        return None
    return {"verb": verb, "stems": stems}


def act_told_in(text: str, act: dict[str, Any] | None) -> list[str]:
    """The sentences of ``text`` (outside quotes) that tell the player doing ``act`` ("You punch the bandit ...")."""
    if not act or not str(text or "").strip():
        return []
    from app.prose_state import _verb_forms

    forms = _verb_forms(str(act["verb"]))
    told = re.compile(
        rf"\b[Yy]ou\s+(?:\w+ly\s+)?(?:{forms}|{_ACT_AS_NOUN_VERBS}\s+(?:a|an|the|your)\s+(?:[a-z]+\s+)?{forms})\b"
    )
    plain = _QUOTE_SPAN_RE.sub(" ", str(text))
    stems = set(act.get("stems") or ())
    out: list[str] = []
    for sentence in re.split(r"(?<=[.!?])\s+", plain):
        if told.search(sentence) and (not stems or content_stems(sentence) & stems):
            out.append(sentence.strip())
    return out


def keep_beat_order(source: list[str], consolidated: list[str]) -> tuple[list[str], bool]:
    """
    The consolidator's paragraphs put back in the order of the beats they came from.

    Stell's play1 T6: the beats were bandits, the traveler's warning, his leaving, the
    walk to the ruins; the consolidator returned bandits, the walk, the warning, the
    leaving. Each returned paragraph is matched to the beat it shares most words
    with; when the matches run backwards they are sorted back (stable; a paragraph
    matching no beat stays after the one before it). The words are the
    consolidator's; only the order is the beats'.
    """
    if len(source) < 2 or len(consolidated) < 2:
        return consolidated, False
    src = [content_stems(p) for p in source]
    marks: list[int] = []
    last = -1
    for para in consolidated:
        stems = content_stems(para)
        best, score = -1, 0.0
        for i, s in enumerate(src):
            if stems and s:
                share = len(stems & s) / len(stems)
                if share > score:
                    best, score = i, share
        last = best if score >= 0.5 else last
        marks.append(last)
    if all(a <= b for a, b in zip(marks, marks[1:])):
        return consolidated, False
    order = sorted(range(len(consolidated)), key=lambda k: (marks[k], k))
    return [consolidated[k] for k in order], True


def _beat_speech_problems(paragraphs: list[str], text: str, quotes: list[str]) -> list[str]:
    """Rules to add on a rewrite when a beat misplaces or repeats speech."""
    problems: list[str] = []
    if quotes and player_words_misattributed(text, quotes):
        problems.append(
            "The words in player_speech are the player's own. Only the player (you) says them; "
            "no other character speaks them."
        )
    if paragraphs:
        earlier = [s for p in paragraphs for s in quoted_spans(p)]
        if earlier and any(speech_repeats(earlier, " ".join(quoted_spans(u))) for u in speech_units(text) if quoted_spans(u)):
            problems.append(
                "A spoken line here restates one from an earlier paragraph. "
                "Do not answer the same thing again; move the scene forward."
            )
    return problems


def infer_turn_number(context: dict[str, Any]) -> int:
    """Next turn index for ledger naming: max known turn in context + 1 (min 1)."""
    best = 0
    for key in ("turn", "current_turn"):
        try:
            best = max(best, int(context.get(key)))  # type: ignore[arg-type]
        except (TypeError, ValueError):
            pass
    pacing = context.get("pacing")
    if isinstance(pacing, dict):
        try:
            best = max(best, int(pacing.get("turn") or 0))
        except (TypeError, ValueError):
            pass
    for collection_key in ("turn_summaries", "model_logs", "history", "journal"):
        for row in context.get(collection_key) or []:
            if isinstance(row, dict):
                try:
                    best = max(best, int(row.get("turn") or 0))
                except (TypeError, ValueError):
                    pass
    plan = context.get("turn_plan") if isinstance(context.get("turn_plan"), dict) else {}
    try:
        best = max(best, int(plan.get("turn") or 0))
    except (TypeError, ValueError):
        pass
    return max(1, best + 1)


# --- small utils -------------------------------------------------------------


def _digest(payload: Any) -> str:
    raw = json.dumps(payload, ensure_ascii=True, sort_keys=True, default=str)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _trim(text: str, n: int) -> str:
    text = str(text or "")
    return text if len(text) <= n else text[: max(0, n - 1)].rstrip() + "…"


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _collapse_ws(text: str) -> str:
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text or "")).strip()


def ops_summary_from_turn(turn: dict[str, Any] | None) -> str:
    """Compact non-prose summary of state deltas for paragraph briefs."""
    if not isinstance(turn, dict):
        return ""
    parts: list[str] = []
    player = turn.get("player") if isinstance(turn.get("player"), dict) else {}
    if player.get("move_to_location"):
        parts.append(f"move:{player.get('move_to_location')}")
    for key in ("health_delta", "xp_delta", "gold_delta", "karma_delta"):
        try:
            val = int(player.get(key) or 0)
        except (TypeError, ValueError):
            val = 0
        if val:
            parts.append(f"{key}={val}")
    for item in (turn.get("inventory_changes") or [])[:6]:
        if isinstance(item, dict) and item.get("name"):
            qty = item.get("quantity_delta", item.get("quantity"))
            parts.append(f"item:{item.get('name')}*{qty}")
    for npc in (turn.get("npcs") or [])[:4]:
        if isinstance(npc, dict) and npc.get("name"):
            parts.append(f"npc:{npc.get('name')}")
    for event in (turn.get("events") or [])[:4]:
        if isinstance(event, dict) and event.get("title"):
            parts.append(f"event:{event.get('title')}")
    if turn.get("turn_summary"):
        parts.append(f"summary:{_trim(str(turn.get('turn_summary')), 120)}")
    return "; ".join(parts)[:500]


def parse_consolidated_paragraphs(raw: str, expected: int) -> list[str]:
    """Parse consolidator output: ===P1=== blocks or blank-line paragraphs."""
    text = (raw or "").strip()
    if not text:
        return []
    blocks = re.split(r"\n\s*===P\d+===\s*\n", "\n" + text)
    blocks = [_collapse_ws(b) for b in blocks if _collapse_ws(b)]
    if len(blocks) >= 2:
        return blocks[: max(1, expected + 1)]
    # labeled lines fallback
    labeled = re.findall(r"===P\d+===\s*(.*?)(?=\n===P\d+===|\Z)", text, flags=re.S | re.I)
    labeled = [_collapse_ws(b) for b in labeled if _collapse_ws(b)]
    if labeled:
        return labeled[: max(1, expected + 1)]
    paras = [_collapse_ws(p) for p in re.split(r"\n\s*\n", text) if _collapse_ws(p)]
    return paras[: max(1, expected + 1)] if paras else [text[:800]]
