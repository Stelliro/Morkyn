from __future__ import annotations

import json
import os
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Iterator

from app import ability_growth, ability_library
from app.db import connect
from app.example_pools import (
    EXAMPLES_RULE,
    ROLLED_RULE as EXAMPLE_ROLLED_RULE,
    apply_rolled_values,
    draw_names,
    examples_rule,
    recent_player_names,
    roll_setup_values,
    setup_context,
    setup_examples,
)
from app.idea_bank import idea_sparks_for_prompt, prompt_sparks
from app.setup_coherence import (
    align_backstory_arrival,
    binary_sex,
    name_sex,
    pronouns_for_setup,
)
from app.setup_composer import (
    COMPOSER_FIELD_ORDER,
    CUSTOM_SKILLS_SHAPE,
    dependency_sorted,
    field_dependencies,
    OVERUSED_SEED_DOMAINS,
    SEED_SKILL_DOMAIN_POOL,
    apply_keyword_intent,
    coerce_setup_bool,
    coerce_typed_setup_fields,
    empty_intent,
    field_contamination_reasons,
    field_contract,
    field_is_contaminated,
    intent_slice_for_field,
    is_instruction_echo,
    is_overused_seed_domain,
    merge_intent_plans,
    normalize_look_fields,
    normalize_magic_level,
    opening_feel_prompt_block,
    pick_seed_skill_domain,
    sanitize_setup_fields,
    session_theme_from_intent,
    structural_fallback,
    theme_prompt_block,
)
from app.gear import (
    REQUIRED_GEAR_SLOTS,
    gear_context_from_setup,
    gear_from_legacy_text,
    gear_names,
    gear_prompt_contract,
    normalize_gear_item,
    normalize_gear_list,
    required_gear_defaults,
    slot_for_name,
)
import functools

from app.prompts import (
    PROSE_REPAIR_SYSTEM_PROMPT,
    COMPACT_SYSTEM_PROMPT,
    COMPACT_VERIFY_PROMPT,
    SYSTEM_PROMPT,
    VERIFY_PROMPT,
    anti_repetition_block,
    build_user_prompt,
    build_verify_prompt,
)
from app.turn_dsl import (
    DSL_SYSTEM_PROMPT,
    act_outcome_of,
    dsl_system_prompt_for,
    TurnDslError,
    build_dsl_user_prompt,
    draft_mode_enabled,
    narration_depth_floor,
    parse_dsl_turn,
    player_line_of,
    previous_act_of,
)
from app.narration_pipeline import (
    drop_repeated_sentences,
    ops_summary_from_turn,
    player_quotes,
    parse_consolidated_paragraphs,
    pipeline_enabled,
    run_narration_pipeline,
)


class LlmError(RuntimeError):
    pass


class MalformedJsonError(LlmError):
    def __init__(self, message: str, content: str = "", repair_error: str = "") -> None:
        super().__init__(message)
        self.content = content
        self.repair_error = repair_error


_managed_llama_process: subprocess.Popen | None = None
_managed_llama_base_url = ""
_managed_llama_logs: dict[str, str] = {}
# Set after successful start; used to detect base-model / LoRA swaps.
_managed_llama_signature = ""
# LLM-only lifecycle (web app never restarts for LoRA/theme swaps).
_llm_runtime: dict[str, Any] = {
    "phase": "offline",  # offline | starting | switching | ready | error
    "method": "none",  # none | hot_swap | soft_recycle | already_ready
    "message": "LLM not started yet.",
    "detail": "",
    "signature": "",
    "lora_path": "",
    "base_model": "",
    "updated_at": 0.0,
    "error": "",
}
_llm_runtime_lock = __import__("threading").Lock()


DEFAULT_GGUF_MODEL = ""
# 8192 could not hold SYSTEM_PROMPT (~9100 tokens), so a default launch fell back
# to deterministic prose on every turn. 32768 matches the context the README
# benchmarks and the playtest tools in tools/ already use.
DEFAULT_CONTEXT_TOKENS = 32768
DEFAULT_RESPONSE_TOKEN_CAP = 1500
DEFAULT_RESPONSE_HARD_CAP = 2000
# Local check budgets (7B/8B and other on-device models) stay at the table below.
# API hosts need a higher ceiling: a rich verify of 1300 tokens cut grok-4.7 off
# mid-JSON, and the repair then dropped the state operations.
API_RESPONSE_HARD_CAP_TOKENS = 4800
# The verifier answers with a verdict (pass or revise), the issues it found and
# a patch of only the turn keys it replaces; it does not re-emit the turn. A
# full-turn verify reply overran its cap at 5,224 characters and took 71% of a
# 107 s cloud turn, mostly narration the draft already had. These caps leave
# room for a few replaced ops and, in the rare case, one replacement narration.
LOCAL_VERIFY_TOKENS = {
    "concise": 500,
    "balanced": 650,
    "rich": 800,
    "expansive": 1000,
}
API_VERIFY_TOKENS = {
    "concise": 900,
    "balanced": 1200,
    "rich": 1500,
    "expansive": 1900,
}
# Size token that is not the tail of a larger count ("7b" yes, "70b"/"14b" no).
_SMALL_LOCAL_MODEL_RE = re.compile(r"(?<![\d.])(?:0\.5|1\.5|[1-8])b\b", re.IGNORECASE)
_SMALL_LOCAL_HINT_RE = re.compile(r"\b(?:tiny|phi-?3)\b", re.IGNORECASE)
# The writer-on depth floor. With the paragraph writer off (the default) the
# floor comes from AI_RPG_MIN_NARRATION_CHARS instead: see _depth_floor().
MIN_TURN_NARRATION_CHARS = 1000
TARGET_TURN_NARRATION_CHARS = 1500
# The menu and option-list trims keep at least this much scene. Their own
# number, so moving the depth floor never loosens or tightens menu trimming.
MENU_TRIM_FLOOR_CHARS = 400
MAX_TURN_NARRATION_CHARS = 2400
VERIFICATION_POLICY_VERSION = "V0.1.0"
DEFAULT_VERIFY_SKIP_CERTAINTY = 0.88
DEFAULT_VERIFY_MEMORY_CERTAINTY = 0.86
SUGGESTION_TARGET_CHARS = 100
SUGGESTION_MAX_CHARS = 120
# "Deeper idea": one action plus a one-line why, about 250 characters together.
SUGGESTION_DEEPER_ACTION_CHARS = 170
SUGGESTION_DEEPER_WHY_CHARS = 90
SUGGESTION_SCENE_CHARS = 900
OPTIONAL_IDENTITY_FIELDS = {"player_public_name", "player_title"}
REFERENCE_CODE_PATTERN = re.compile(r"\[\[([A-Z]{1,3}|L\d+|I\d+|E\d+)\]\]", re.IGNORECASE)
# The engine's reference handle in brackets: a kind letter and a slug with an underscore, "[[Cbandit_1]]".
_BRACKETED_HANDLE_RE = re.compile(r"\[\[[A-Z][a-z0-9]*(?:_[a-z0-9]+)+\]\]")
HIGH_RISK_TURN_CHANGE_KEYS = {
    "skill_changes",
    "inventory_changes",
    "equipment_slots",
    "equipment_changes",
    "inventory_capacity_modifiers",
    "locations",
    "npcs",
    "relationships",
    "events",
    "response_drafts",
    "index_updates",
    "ability_updates",
}

# --- verifier circuit breaker ------------------------------------------------
#
# Small local models cannot do the verify pass. Measured on qwen2.5:7b-instruct:
# `verify` returned an echo of the input world_state on 42/42 turns, then
# `verify_repair` failed on all 42 too — ~26s per turn spent producing nothing.
#
# Rather than a per-model config flag nobody will set, watch the pass and stop
# calling it once it has clearly proven itself useless on this machine. On a
# model where verification works, the breaker never trips and nothing changes.
_VERIFY_FAILURE_STREAK = 0
_VERIFY_DISABLED_REASON = ""


def _verify_breaker_limit() -> int:
    try:
        return max(0, int(os.getenv("AI_RPG_VERIFY_FAILURE_LIMIT", "3")))
    except (TypeError, ValueError):
        return 3


def verifier_is_disabled() -> bool:
    """True once the verify pass has failed enough times to stop trying."""
    limit = _verify_breaker_limit()
    return bool(limit) and _VERIFY_FAILURE_STREAK >= limit


def _note_verify_outcome(ok: bool, reason: str = "") -> None:
    global _VERIFY_FAILURE_STREAK, _VERIFY_DISABLED_REASON
    if ok:
        _VERIFY_FAILURE_STREAK = 0
        _VERIFY_DISABLED_REASON = ""
        return
    _VERIFY_FAILURE_STREAK += 1
    if verifier_is_disabled() and not _VERIFY_DISABLED_REASON:
        _VERIFY_DISABLED_REASON = (
            f"Model verifier failed {_VERIFY_FAILURE_STREAK} times in a row "
            f"({reason or 'unusable output'}); skipping it for this session. "
            f"Set AI_RPG_VERIFY_FAILURE_LIMIT=0 to always retry."
        )


VERIFY_VERDICT_PASS = {"pass", "passed", "ok", "accept", "accepted", "approve", "approved", "consistent"}
VERIFY_VERDICT_REVISE = {
    "revise", "revised", "revision", "patch", "patched", "fix", "fixed",
    "correct", "corrected", "fail", "failed", "reject", "rejected",
}


def _unwrap_verifier_verdict(verified: Any) -> dict[str, Any] | None:
    """The verdict object itself, also when a model wrapped it in a result key."""
    if not isinstance(verified, dict):
        return None
    if isinstance(verified.get("verdict"), str):
        return verified
    for key in TURN_WRAPPER_KEYS:
        inner = verified.get(key)
        if isinstance(inner, dict) and isinstance(inner.get("verdict"), str):
            return inner
    return None


def _verify_reply_kind(verified: Any) -> str:
    """
    What the verifier sent back: ``verdict`` (the current contract), ``legacy``
    (a whole turn, which the older prompt asked for and some models still send),
    ``echo`` (the input world_state or draft_turn handed back) or ``invalid``.
    """
    if not isinstance(verified, dict):
        return "invalid"
    # Echoing the prompt back: the reply carries the input wrapper keys.
    if "world_state" in verified or "draft_turn" in verified:
        return "echo"
    if _unwrap_verifier_verdict(verified) is not None:
        return "verdict"
    if TURN_SHAPE_KEYS.intersection(_turn_payload(verified)):
        return "legacy"
    return "invalid"


def _verified_output_is_useful(verified: Any, draft: dict[str, Any]) -> bool:
    """
    Did the verifier actually return a verdict or a corrected turn?

    The characteristic small-model failure is regurgitation: it echoes the
    ``world_state`` it was given back as its answer. That parses as JSON and
    looks like success, so check the reply's shape instead of its validity.
    A verdict object is useful however short it is; a legacy full turn is
    useful when it carries prose.
    """
    kind = _verify_reply_kind(verified)
    if kind == "verdict":
        return True
    if kind != "legacy":
        return False
    # A verifier that returns nothing but an empty shell is not useful either.
    return bool(_narration_char_count(_coerce_turn_shape(verified)) or verified.get("narration_segments"))


def _coerce_turn_shape(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def verifier_breaker_status() -> dict[str, Any]:
    return {
        "failure_streak": _VERIFY_FAILURE_STREAK,
        "disabled": verifier_is_disabled(),
        "reason": _VERIFY_DISABLED_REASON,
        "limit": _verify_breaker_limit(),
    }


def reset_verifier_breaker() -> None:
    """Clear the breaker — used by tests and when model config changes."""
    global _VERIFY_FAILURE_STREAK, _VERIFY_DISABLED_REASON
    _VERIFY_FAILURE_STREAK = 0
    _VERIFY_DISABLED_REASON = ""


# Recording that a conversation happened is not a risky state change — it
# writes a topic and a summary, mints nothing, and cannot unbalance a run.
# It was the single most common reason verification could not be skipped
# (fired on most talk turns), so it now carries only a small certainty cost.
LOW_RISK_TURN_CHANGE_KEYS = {"conversations"}
VERIFY_REQUIRED_INTENTS = {"opening_scene", "continue_scene", "conversation", "claim_check", "inventory", "trade", "ability", "training"}
LOW_RISK_SKIP_INTENTS = {"general", "investigation", "rest", "travel", "combat"}
TURN_WRAPPER_KEYS = ("turn", "result", "response", "output")
TURN_NARRATION_KEYS = ("narration", "narrative", "story", "scene_text", "scene", "response", "text", "content", "message", "description", "prose")
TURN_SEGMENT_KEYS = ("narration_segments", "segments", "scene_segments", "response_segments")
TURN_SEGMENT_TEXT_KEYS = ("text", "content", "narration", "narrative", "description", "prose", "body", "scene")
TURN_SEGMENT_LABEL_KEYS = ("label", "title", "name", "type", "kind")
TURN_SHAPE_KEYS = {
    "scene_plan",
    "narration_segments",
    "narration",
    "player",
    "self_check",
    "turn_summary",
    "scene_focus",
    "skill_changes",
    "inventory_changes",
    "equipment_slots",
    "equipment_changes",
    "inventory_capacity_modifiers",
    "locations",
    "npcs",
    "relationships",
    "events",
    "conversations",
    "response_drafts",
    "index_updates",
    "ability_updates",
    "gm_events",
    "journal",
    "map_walk",
    "scene_cast",
    # Narrator marks (DSL QUEST / QUEST_DONE) and the parser's proposals that
    # world.apply_turn validates and instates. See app/quest_parser.py.
    "quest_marks",
    "quest_changes",
}
TURN_SHAPE_ORDER = (
    "scene_plan",
    "narration_segments",
    "narration",
    "player",
    "self_check",
    "turn_summary",
    "scene_focus",
    "skill_changes",
    "inventory_changes",
    "equipment_slots",
    "equipment_changes",
    "inventory_capacity_modifiers",
    "locations",
    "npcs",
    "relationships",
    "events",
    "conversations",
    "response_drafts",
    "index_updates",
    "ability_updates",
    "gm_events",
    "journal",
    "map_walk",
    "scene_cast",
    "quest_marks",
    "quest_changes",
)
HANDOFF_BASE_CONTEXT_KEYS = {
    "settings",
    "gm_notes",
    "player",
    # The system prompt says "Honor world_state.world_time. Do not change
    # day/hour unless the turn is a wait/travel..." -- and world_time was not
    # in this set, so build_prompt_context built the clock, the handoff filter
    # dropped it, and the packet carried `"world_time": null` on every path
    # while the rule about it went out every turn. `turn` was lost the same
    # way. Both are small: a flat seven-key dict and an int, roughly 140 bytes
    # together, which is not where packet size goes.
    "world_time",
    "turn",
    # Who the interpreter recorded dead and what destroyed (app/interpreter.py,
    # #154): read by facts_to_keep; prompts.py does not show the key itself.
    "the_dead",
    "current_location",
    "mechanics_context",
    "verification_policy",
    "turn_plan",
    "action_context",
    "working_set",
    "event_lifecycle",
    # Server-stated contracts. Omitting a key here nulls it out of the packet
    # silently — the same failure that stripped the band fields off `player`.
    "movement_contract",
    "map_space",
    "direction_hint",
    "open_offers",
    # Walk-with offers waiting for Go with / Stay (TODO n21, app/turn_prompts.py).
    "open_leads",
    # The player's quests and their current step. prompts.py shows them every
    # turn; this key was missing, so that view never fired.
    "active_quests",
    "narrative_voice",
    "naming_contract",
    "recall_contract",
    "equipment_effects",
    "inventory_summary",
    "active_player_alias",
    "relevant_sources",
    "retrieval",
    "relevant_asks",
    # Built in play_turn / build_prompt_context and consumed by the prompt
    # view. Both were produced on every turn and dropped here: the hidden NPC
    # psychology block (grudges, agendas) never reached the narrator, and the
    # per-action skill search replaced a catalog that then shipped nowhere.
    "npc_psychology_context",
    "skill_check_context",
    # Who the player is talking to (app/conversation.py). The draft, verify
    # and paragraph passes all read it from the handed-off context.
    "conversation_turn",
    # What the player is in the middle of (app/scene_thread.py, playtest #20).
    "scene_thread",
    # Budgeted race and lore rows for this turn (app/world_facts.py).
    "world_facts",
    # Names, jobs and venue names drawn for this turn (app/example_pools.py).
    "cast_options",
    # Lines people said in the last scenes and who knows the player's name
    # (world._speech_memory, playtest #78): the prompt's already_said and the
    # final-prose speech gates read it.
    "speech_memory",
}
HANDOFF_OPTIONAL_CONTEXT_KEYS = {
    "gm_events",
    "skills",
    "abilities",
    "player_aliases",
    "inventory",
    "equipment_slots",
    "inventory_capacity_modifiers",
    "locations",
    "recognition",
    "relationships",
    "events",
    "conversations",
    "response_drafts",
    "karma_history",
    "turn_summaries",
}
HANDOFF_CONTEXT_LIST_LIMITS = {
    "gm_events": 8,
    "skills": 12,
    "abilities": 12,
    "player_aliases": 6,
    "inventory": 18,
    "equipment_slots": 16,
    "inventory_capacity_modifiers": 10,
    "locations": 6,
    "recognition": 4,
    "relationships": 12,
    "events": 10,
    "conversations": 10,
    "response_drafts": 6,
    "karma_history": 4,
    "relevant_sources": 8,
    "turn_summaries": 8,
}
HANDOFF_TURN_LIST_LIMITS = {
    "narration_segments": 8,
    "skill_changes": 8,
    "inventory_changes": 12,
    "equipment_slots": 8,
    "equipment_changes": 12,
    "inventory_capacity_modifiers": 8,
    "locations": 6,
    "npcs": 10,
    "quest_marks": 6,
    "relationships": 12,
    "events": 12,
    "conversations": 8,
    "response_drafts": 8,
    "index_updates": 12,
    "ability_updates": 8,
    "gm_events": 8,
    "journal": 8,
}
HANDOFF_PLAYER_FIELDS = {
    "health_delta",
    "max_health_delta",
    "xp_delta",
    "gold_delta",
    "level_delta",
    "move_to_location",
    "move_to_location_code",
    "karma_delta",
    "karma_reason",
    "karma_visibility",
    # Band forms of the amounts above. This is an allowlist: anything missing
    # here is silently stripped during handoff cleanup, so omitting the bands
    # made the model's amounts vanish before world.apply_turn could roll them.
    "health_band",
    "xp_band",
    "gold_band",
    "karma_band",
}
MISSING_NARRATION_MESSAGE = "Model JSON did not include usable narration text."
PREVIOUS_LIFE_IDENTITY_FIELDS = {"previous_life_age", "previous_life_sex"}
SETUP_RANDOMIZER_FIELD_GROUPS = {
    "character": [
        "backstory_mode",
        "memory_policy",
        "character_backstory",
        "player_name",
        "player_public_name",
        "player_title",
        "player_age",
        "player_sex",
        "hair",
        "facial_features",
        "appearance",
        "starter_gear",
        "previous_life_age",
        "previous_life_sex",
        "special_abilities",
    ],
    "world": [
        "world_style",
        "magic_level",
        "world_races",
        "race_magic_enabled",
        "race_magic_rarity",
        "tech_level",
        "tone",
        "economy",
        "start_location",
        "custom_style",
        "race_magic_rules",
        "race_ability_rules",
    ],
    "people": ["npc_density", "quest_style", "faction_pressure", "npc_stat_scaling", "npc_skill_frequency", "rank_scale"],
    "rules": [
        "difficulty",
        "death_rules",
        "narration_detail",
        "loot_rarity",
        "inventory_weight_limit",
        "inventory_slot_limit",
        "inventory_rules",
        "leveling_system",
        "xp_growth_speed",
        "game_system",
        "system_style",
        "proficiency_system",
        "skill_levels_enabled",
        "skill_style",
        "proficiency_access",
        "new_skill_frequency",
        "skill_growth_speed",
        "proficiency_growth_speed",
        "custom_skills",
    ],
}
# Shared with frontend via /api/setup/composer — dependency-safe load order.
SETUP_RANDOMIZER_ALL_FIELD_ORDER = list(COMPOSER_FIELD_ORDER)
SETUP_RANDOMIZER_FALLBACKS = {
    # Legal/given names (or given + family). Not handles, street nicknames, or epithets.
    "player_name": [
        "Mara Ellison",
        "Corvin Hale",
        "Iris Vale",
        "Tamsin Reed",
        "Kael Morin",
        "Elena Croft",
        "Jonas Pike",
        "Sable Quinn",
        "Ren Ashford",
        "Liora Dane",
        "Marcus Bell",
        "Nadia Voss",
        "Tobias Wren",
        "Helena Kade",
        "Darius Cole",
        "Miriam Shaw",
        "Owen Graves",
        "Celia Thorn",
        "Felix Rourke",
        "Ava Mercer",
    ],
    # Handles / nicknames / public aliases only (usually blank).
    "player_public_name": ["", "Ash", "River", "Patch", "Northlight", "Second Bell"],
    "player_title": ["", "the Weatherwise", "of Kiln Street", "the Long Listener", "the Spare Key"],
    "player_age": ["17", "19", "24", "31", "middle-aged", "appears 30", "adult"],
    # Sex uses weighted picker in _fallback_sex_value (male/female majority).
    "player_sex": ["female", "male", "", "intersex", "sexless or constructed", "varies by form"],
    "previous_life_age": ["19", "27", "34", "46", "elderly", "unknown"],
    "previous_life_sex": ["female", "male", "", "intersex", "sexless or constructed", "varies by form"],
    "backstory_mode": ["known", "hidden", "fragmented memories", "reincarnated", "transmigrated", "nameless drifter"],
    "memory_policy": ["known", "ordinary memory", "details emerge through choices", "rumors may be wrong", "private details stay private", "remembers former life"],
    "hair": [
        "short brown hair",
        "long black braid",
        "messy copper curls",
        "cropped black hair",
        "shoulder-length ash blonde",
        "tight cornrows",
        "bald with stubble shadow",
        "white undercut",
        "wavy auburn hair",
        "chin-length dark hair",
        "high ponytail, black",
        "salt-and-pepper buzz cut",
        "long red waves",
        "short green-dyed tips",
        "neat side part, brown",
        "messy silver fringe",
    ],
    "facial_features": [
        "green eyes, light freckles, soft jaw",
        "dark brown eyes, thin scar on left cheek",
        "amber eyes, high cheekbones, crooked smile",
        "blue-grey eyes, deep-set, narrow nose",
        "black eyes, round face, small burn near temple",
        "hazel eyes, faint laugh lines, straight nose",
        "pale blue eyes, freckled bridge, soft mouth",
        "gold-flecked brown eyes, thick brows, cleft chin",
        "one cloudy eye, sharp cheekbones, thin lips",
        "warm brown eyes, full cheeks, broken nose healed",
        "violet contacts, painted freckles, pointed chin",
        "green-brown eyes, deep laugh creases, strong brow",
    ],
    "appearance": list(
        # Filled from setup_composer seed pool at import end if available; keep local fallbacks:
        [
            "torso: plain travel clothes; feet: practical shoes; bag: thin shoulder bag",
            "torso: secondhand work shirt; feet: scuffed shoes; hands: cheap gloves",
            "torso: light jacket over tee; feet: sneakers; bag: small daypack",
            "torso: rain-damp hoodie; feet: wet sneakers",
            "torso: hospital scrub top under coat; feet: soft shoes; neck: badge lanyard",
            "torso: kitchen apron over street clothes; feet: non-slip shoes",
            "torso: delivery jacket; hands: bike gloves; feet: trail shoes",
            "torso: teacher cardigan over blouse; feet: flats; bag: tote",
            "torso: patched canvas vest; hands: work gloves; feet: worn boots",
            "torso: coarse hooded tunic; feet: scuffed leather shoes; bag: worn satchel",
            "torso: travel cloak; legs: patched trousers; feet: dusty boots",
            "torso: plain work tunic; waist: rope belt; feet: practical boots",
            "torso: oilcloth rain cloak; legs: tough trousers; bag: waterproof wrap",
            "torso: simple robes; feet: cloth shoes",
            "torso: ferry-hand jacket; feet: salt-stained boots; bag: net pouch",
            "torso: market stall apron; feet: soft shoes; bag: coin purse",
            "torso: quilted work vest; hands: fingerless gloves; feet: trail boots",
            "torso: formal vest over shirt; feet: cracked shoes",
        ]
    ),
    "starter_equipment": [
        "worn coat, coiled rope, pocket knife, dusty boots, water skin, 3 days rations",
        "plain clothes, work gloves, small tool pouch, practical boots",
        "travel cloak, empty satchel, wooden charm, heel of bread",
        "secondhand jacket, notebook stub, stub of chalk, water flask",
        "canvas bag, multi-tool, duct tape roll, cheap flashlight, snacks",
        "rain cloak, fishing line, tin cup, flint kit, dried fish",
        "cracked phone, house keys, transit card, light jacket, half-empty water bottle",
        "hospital badge on a lanyard, soft shoes, zip hoodie, folded scrub top, cheap earbuds",
        "bike gloves, delivery bag, rain poncho, dead phone, protein bar",
        "teacher's tote, red pen, lesson notes, cardigan, bus pass",
        "hotel keycard, pressed shirt, small umbrella, mints, spare name tag",
        "kitchen apron, burn cream tube, non-slip shoes, spare hair tie, street wallet",
        "folding knife, tin cup, wool scarf, oilcloth wrap, day of hard bread",
        "sewing kit, scrap cloth, wooden needle case, soft shoes, dried fruit",
        "fishing hooks, line spool, tin cup, straw hat, smoked fish",
        "ledger stub, charcoal pencil, plain tunic, belt pouch, water skin",
        "dead phone, wallet with useless cards, apartment keys, light jacket",
        "ID badge, lanyard, soft shoes, hoodie, half pack of mints",
        "messenger bag, cracked earbuds, bus pass, secondhand jacket",
        "work gloves, repair pouch, patched vest, worn boots, water skin",
    ],
    "character_backstory": [
        "Born in a canal district where freight crews raised children as extra hands, they grew up reading cargo marks, weather signs, and people's excuses. Before the story begins, they worked as a route clerk who kept small settlements supplied, and they reached the starting area carrying one delayed delivery, two unpaid favors, and a fear that their last ledger was altered.",
        "Born in a hill village that treated old ruins as common landmarks, they spent most of their life repairing tools, copying maps, and guiding travelers through roads locals considered ordinary. They left after a winter landslide exposed sealed stonework under the village shrine, bringing practical skills, a few local contacts, and one question their elders refused to answer.",
        "They taught evening classes in a rented room above a laundry, grading papers until the building fire alarm failed. Smoke and a wrong turn on the stair took them; they woke under open sky beside a timber gate, still clutching a red pen and a bus pass that means nothing here.",
        "A ride-share driver chasing surge pay died when a truck jumped a curb. They opened their eyes on a muddy road outside a walled settlement, phone dead, only street clothes and ordinary driving habits left.",
        "Hospital admissions night shift ended mid-code when the power cut and something else cut through. They came to on stone steps above foreign rooftops with a lanyard badge and soft shoes, no free power — only crisis habits.",
        "A failed outer-court ritual yanked them out of a rainy city street and into a sect compound still wearing street clothes. They remember the summon circle, the smell of burnt paper, and the awkward silence of disciples who expected a legendary spirit instead of a confused outsider.",
        "Reborn into a canal village as a child years ago, they grew up hauling water and copying notice-board marks while half-remembering glass towers and night traffic from a life that no longer has a body. Locals know them only as a quiet apprentice, not as anyone from another world.",
        "They cooked line food until a kitchen gas blast blacked them out. Next breath was cold air and rope smells in a low-tech alley; apron gone, only burns and street clothes remaining.",
    ],
    "skill_style": ["standard", "generous", "training-heavy", "strict"],
    "proficiency_access": ["learned", "familiar actions free", "only expert tasks require training"],
    "new_skill_frequency": ["normal", "very rare", "rare", "frequent", "very frequent"],
    "world_style": ["frontier dark fantasy", "wuxia sect politics", "system apocalypse", "post-collapse settlement", "mage academy intrigue", "low magic mercantile city", "space frontier salvage"],
    "start_location": [
        "Mosswake Gate",
        "Blackwater Relay",
        "The Ninth Stair",
        "Cinder Market Edge",
        "Ashford Clinic Gate",
        "Red Lantern Dock",
        "Saint Vale Station",
        "Outer Compound Yard",
        "Ash Road Cut",
        "Ferry Landing Stone",
        "Low Gate Timber Arch",
        "Saltwind Pier",
        "Iron Bell Crossroads",
        "Pale Bridge Footing",
        "Sect Outer Court Gate",
        "Ration Yard Post",
    ],
    "tone": ["grounded adventure", "survival pressure", "political intrigue", "mythic progression", "grim road story"],
    "economy": ["scarce", "barter-heavy", "coin-driven", "guild-controlled"],
    "loot_rarity": ["earned and uncommon", "scarce mundane", "generous adventuring", "high-magic loot"],
    "inventory_weight_limit": [45, 60, 80, 120],
    "inventory_slot_limit": [18, 24, 32, 40],
    "inventory_rules": [
        "Backpacks add organization more than strength; magic storage is rare and carries risks.",
        "Accessory slots follow anatomy unless an ability, spell, or special item creates more room.",
        "Superhuman stacks require clear stats, magic, or container support.",
    ],
    "magic_level": ["rare", "forbidden", "common utility", "cultivation", "none"],
    "world_races": ["human", "human, elf, dwarf", "human, beastfolk", "human, riverfolk, stonekin"],
    "race_magic_rarity": ["same as world magic", "rare except gifted races", "common for specific races", "bloodline locked", "cultural training based"],
    "race_magic_rules": [
        "Humans need formal training, elves inherit low magic, dwarves specialize in rune craft, and beastfolk rarely cast spells but sense spirits.",
        "Magic is learned culturally: each people has different schools, taboos, and costs rather than equal access.",
        "Only a few bloodlines can cast, but every race has at least one rare path into magic through training, vows, or relics.",
    ],
    "race_ability_rules": [
        "Humans have broad training access, elves can sense old growth and glamour, dwarves learn craft-oaths, and beastfolk inherit heightened senses.",
        "Racial abilities are social and biological rather than class powers; they should help in scenes without replacing skills.",
        "Innate gifts are modest at the start and stronger racial arts require culture, mentors, rites, or long practice.",
    ],
    "custom_skills": [
        "Do not seed starting skills; discover skill names only after repeated use, training, or clear milestones.",
        "Specialized proficiencies require mentors or manuals, ordinary attempts are allowed, mastery needs downtime.",
        "Combat, social, craft, and survival skills appear only after the player actually practices or earns them in play.",
        "Seed skill Digging rank F; track ranks in subtle system UI; practice/risk/mentor XP in prose; no free second combat toolkit at Start",
        "Seed skill Coin Ring rank F; compounds via careful market work; passives OK later; opening kit thin",
        "Seed skill Residue Glow rank F; unreliable magic sense; ranks through risky attunement; more powers unlock later",
    ],
    "tech_level": ["iron age", "medieval", "early industrial", "near future", "spacefaring salvage"],
    "custom_style": ["", "Keep the opening local and personal before revealing larger threats.", "Every settlement should have at least one practical reason to exist.", "Avoid chosen-one framing; make reputation earned through visible choices."],
    "npc_density": ["moderate", "sparse", "dense", "faction-heavy"],
    "quest_style": ["emergent", "job board", "faction chains", "personal mysteries"],
    "faction_pressure": ["local disputes", "sect hierarchy", "guild control", "military occupation", "hidden cults"],
    "npc_stat_scaling": ["relative ranks", "mostly weaker", "near player", "swingy ranks", "elite-heavy"],
    "npc_skill_frequency": ["some trained NPCs", "no special NPC skills", "rare specialists", "many trained NPCs", "almost everyone has skills"],
    "rank_scale": ["F,E,D,C,B,A,S,SS,SSS", "D,C,B,A,S", "Common,Trained,Veteran,Elite,Mythic"],
    "difficulty": ["normal", "easy", "hard", "brutal"],
    "narration_detail": ["balanced", "rich", "expansive", "concise"],
    "skill_growth_speed": ["normal", "very slow", "slow", "fast", "very fast"],
    "proficiency_growth_speed": ["normal", "very slow", "slow", "fast", "very fast"],
    "xp_growth_speed": ["normal", "very slow", "slow", "fast", "very fast"],
    "death_rules": ["downed, not deleted", "lasting injuries", "permadeath threat", "narrative setback"],
    "system_style": ["subtle blue-window system", "cold quest-log interface", "cultivation status pane", "diegetic omen prompts"],
}
SETUP_RANDOMIZER_BOOLEAN_FALLBACKS = {
    "race_magic_enabled": [False, True],
    "leveling_system": [True, False],
    "game_system": [False, True],
    "proficiency_system": [True, False],
    "skill_levels_enabled": [True, False],
}
GROWTH_MATH_SAMPLES = [
    "OP seed: F→E@60 E→D@140 D→C@320 C→B@700 B→A@1500 A→S@3200 S→SS@7000 SS→SSS@15000; use 6-14 XP × risk (1/2/3/5); XP_to_next = 40 * rank_index^1.55; soft caps after each band ×0.55 until contested breakthrough; effect mult ≈ 1.22^ranks_above_F; +1 domain check/rank; S+ may unlock passives",
    "levels 1-10; XP_to_next = 30 + 12*level; successful use grants 3-8 XP; crit success ×2; soft cap at L6 (XP ×0.6 until setback recovery); effect magnitude +8% per level",
    "thresholds F0 E100 D250 C500 B1000 A2000 S4000 SS9000 SSS20000; practice 5 XP, contested 12, mentor 18, life-risk 25; rank +1 check / +12–20% compound; breakthrough after B and A before S-tier; passives at C/A/S",
    "XP_to_next = 36 * rank_index^1.58 (F=1); use 5-11 XP × risk (1/2/3/4); soft cap after C ×0.55 until breakthrough; ladder F…S/SS/SSS; each rank +1 check / +14–22% effect",
]

SETUP_RANDOMIZER_ABILITY_FALLBACKS = [
    {
        "name": "Echo Step",
        "description": "A short burst of awkward repositioning — half a pace that should not fit, useful only for clumsy escapes.",
        "lane": "arcane",
        "locked": False,
        "prerequisites": "",
        "cost": "brief fatigue after repeated use",
        "growth_math": GROWTH_MATH_SAMPLES[0],
    },
    {
        "name": "Ashen Oath",
        "description": "Can sense when someone nearby is hiding a binding promise or unpaid debt — a pressure, not a transcript.",
        "lane": "arcane",
        "locked": True,
        "prerequisites": "Awakens after witnessing a broken oath with real consequences.",
        "cost": "mental strain when pushed",
        "growth_math": GROWTH_MATH_SAMPLES[1],
    },
    {
        "name": "Rust Touch",
        "description": "Slightly accelerates wear on a single tool or lock with prolonged contact—barely useful at first.",
        "lane": "hybrid",
        "locked": True,
        "prerequisites": "Needs a full night of handling scrap metal without rest.",
        "cost": "numb fingers for hours",
        "growth_math": GROWTH_MATH_SAMPLES[0],
    },
    {
        "name": "Second Breath",
        "description": "Once per hard day, recovers a single exhausted breath mid-sprint or mid-climb.",
        "locked": False,
        "prerequisites": "",
        "cost": "deep hunger afterward",
        "growth_math": GROWTH_MATH_SAMPLES[1],
    },
    {
        "name": "Ink Memory",
        "description": "Perfectly recalls one short written passage seen in the last day, nothing more.",
        "locked": False,
        "prerequisites": "",
        "cost": "mild headache when forced twice in a row",
        "growth_math": GROWTH_MATH_SAMPLES[2],
    },
    {
        "name": "False Stillness",
        "description": "Can hold perfectly still for a short count, enough to avoid a casual glance—not true stealth magic.",
        "locked": True,
        "prerequisites": "Unlocks after a failed escape that cost something real.",
        "cost": "muscle cramps",
        "growth_math": GROWTH_MATH_SAMPLES[3],
    },
    {
        "name": "Coin Ring",
        "description": "Tap-tests cheap coin forgeries; misses good fakes and cannot price goods.",
        "locked": False,
        "prerequisites": "",
        "cost": "sore fingers after long market days",
        "growth_math": GROWTH_MATH_SAMPLES[0],
    },
    {
        "name": "Camp Ash",
        "description": "Judges roughly how old a cold fire is — hours vs days, not exact times.",
        "locked": False,
        "prerequisites": "",
        "cost": "soot in the lungs if sniffed too close",
        "growth_math": GROWTH_MATH_SAMPLES[1],
    },
    {
        "name": "Draft Feel",
        "description": "Skin prickles near air leaks, open flues, or poorly sealed doors.",
        "locked": True,
        "prerequisites": "Unlocks after sleeping in a drafty ruin without a fire.",
        "cost": "chills and distraction in wind",
        "growth_math": GROWTH_MATH_SAMPLES[2],
    },
    {
        "name": "Residue Glow",
        "description": "Faint unreliable sense of spent magic on objects — often wrong at F rank.",
        "lane": "arcane",
        "locked": True,
        "prerequisites": "Awakens after touching a spent ward or failed charm.",
        "cost": "migraine after forced use",
        "growth_math": GROWTH_MATH_SAMPLES[3],
    },
    {
        "name": "Hauling",
        "description": "Awkward loads ride a little better — fewer dropped crates, not superhuman strength.",
        "locked": False,
        "prerequisites": "",
        "cost": "back ache that lingers",
        "growth_math": GROWTH_MATH_SAMPLES[0],
    },
    {
        "name": "Ward Itch",
        "description": "Skin itches near crude wards and hex-lines; sophisticated magic feels like nothing yet.",
        "lane": "arcane",
        "locked": True,
        "prerequisites": "Needs a night sleeping against a marked threshold.",
        "cost": "rash if pushed",
        "growth_math": GROWTH_MATH_SAMPLES[1],
    },
    {
        "name": "Throw Line",
        "description": "Lobs a small object closer to the intended mark — stones, keys, bottles; not weapons mastery.",
        "locked": False,
        "prerequisites": "",
        "cost": "shoulder strain after repeats",
        "growth_math": GROWTH_MATH_SAMPLES[2],
    },
    {
        "name": "Spoilage Nose",
        "description": "Smells food going bad a day early; cannot identify poison reliably.",
        "locked": False,
        "prerequisites": "",
        "cost": "nausea in crowded kitchens",
        "growth_math": GROWTH_MATH_SAMPLES[3],
    },
]


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _env_bool(name: str, default: bool = True) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int_value(value: Any, default: int) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def context_window_tokens(config: dict[str, Any] | None = None) -> int:
    model_config = config or get_model_config()
    # The window follows the model: explicit env, else the player's saved
    # number for this model, else what the GGUF header and the GPU allow
    # (app/model_limits.py). get_model_config() already resolved it into
    # context_window; a bare config dict resolves here.
    window = _int_value(model_config.get("context_window"), 0)
    source = str((((model_config.get("model_limits") or {}).get("source") or {}).get("context_tokens")) or "")
    if window > 0 and not source:
        # A caller's own number with no record of where it came from: a cap.
        source = "explicit"
    if window <= 0:
        try:
            from app.model_limits import resolve_limits

            limits = resolve_limits(model_config, with_facts=False)
            window = int(limits["context_tokens"])
            source = str((limits.get("source") or {}).get("context_tokens") or "auto")
        except Exception:
            window = 0
    if window <= 0:
        if model_config.get("provider") == "llama_cpp":
            return _env_int("AI_RPG_LLAMA_CPP_CONTEXT", _env_int("AI_RPG_CONTEXT_TOKENS", DEFAULT_CONTEXT_TOKENS))
        window = _env_int("AI_RPG_CONTEXT_TOKENS", DEFAULT_CONTEXT_TOKENS)
    if model_config.get("provider") == "mle":
        # After the loader fell back to its smaller context, the env value
        # still named the one that did not fit. Every budget (contract
        # choice, packet pruning, response cap) must use the window the
        # model really has, or each turn overflows llama_cpp.
        try:
            from app.mle import loaded_context

            loaded = int(loaded_context() or 0)
        except Exception:
            loaded = 0
        if loaded > 0:
            # The loaded window is the truth. An automatic number is never
            # allowed to shrink it: a re-fit after the load read the memory the
            # model's own buffers took and said 8,192 for a model opened at
            # 14,336. A number someone set (env, the player's custom value, a
            # caller's config) stays a cap; the loader reopens at it anyway.
            if window <= 0 or source == "auto":
                return loaded
            return min(window, loaded)
    return window


# Room a turn needs beyond the fixed system contract: the world packet plus the
# reserved output. If the system prompt cannot leave this much, it does not fit.
MIN_TURN_HEADROOM_TOKENS = 2048


def fitting_system_prompts(config: dict[str, Any] | None = None) -> tuple[str, str, bool]:
    """Pick the largest system contract that actually fits the context window.

    Returns ``(system_prompt, verify_prompt, degraded)``.

    A default local launch ran with ``context_window=8192`` while
    ``SYSTEM_PROMPT`` alone estimates ~9100 tokens. ``enforce_token_budget``
    then raised "system prompt alone is ~N tokens", every turn fell back to
    deterministic prose, and the player got canned narration with no obvious
    cause. Degrading to the compact contract keeps the model in the loop; the
    caller reports ``degraded`` so the reason is visible instead of silent.
    """
    model_config = config or get_model_config()
    # The llama.cpp server used to be handed the compact contract at every
    # window size, a leftover from when that provider meant a small GGUF at
    # 8192. With the window resolved per model it is judged like MLE: the
    # full contract when it fits, the compact one when it does not.
    # context_window_tokens reads the config's window first and, for MLE,
    # answers with the window the model really loaded.
    window = int(context_window_tokens(model_config) or DEFAULT_CONTEXT_TOKENS)
    if estimated_tokens(SYSTEM_PROMPT) + MIN_TURN_HEADROOM_TOKENS > window:
        return COMPACT_SYSTEM_PROMPT, COMPACT_VERIFY_PROMPT, True
    return SYSTEM_PROMPT, VERIFY_PROMPT, False


# Providers that run the model locally and reuse the KV cache for an identical
# token prefix: MLE (llama-cpp-python in-process) and the llama.cpp server. The
# openai provider bills every token and caches nothing.
PREFIX_CACHED_PROVIDERS = frozenset({"mle", "llama_cpp"})

# Post-draft phases that carry their own task contract.
SHARED_PREFIX_PHASES = ("verify", "prose_repair", "json_depth")

SHARED_PREFIX_BRIDGE = (
    "The contract above governed the draft call for this turn and is repeated here "
    "unchanged so the model can reuse its cached prefix. For this call, follow only "
    "the contract below."
)


def shares_prompt_prefix(config: dict[str, Any] | None = None) -> bool:
    """True when the configured provider reuses its KV cache for an identical prompt prefix."""
    model_config = config or get_model_config()
    return _normalize_provider(str(model_config.get("provider") or "")) in PREFIX_CACHED_PROVIDERS


def _phase_contract(config: dict[str, Any] | None, phase: str) -> str:
    """The bare contract a post-draft phase sends on its own, sized to the window like the draft's."""
    json_contract, verify_contract, _degraded = fitting_system_prompts(config)
    if phase == "verify":
        return verify_contract
    if phase == "prose_repair":
        return PROSE_REPAIR_SYSTEM_PROMPT
    if phase == "json_depth":
        return json_contract
    raise ValueError(f"unknown turn phase for a system prompt: {phase!r}")


def system_prompt_for_phase(
    config: dict[str, Any] | None,
    draft_system_prompt: str,
    phase: str,
    task_prompt: str,
) -> str:
    """System prompt for one post-draft phase of a turn whose draft sent ``draft_system_prompt``.

    A turn used to send three or four unrelated system prompts: the DSL or JSON
    draft contract, ``VERIFY_PROMPT``, ``PROSE_REPAIR_SYSTEM_PROMPT`` for the
    prose repairs, and the JSON contract again for the depth fallback. A local
    provider reuses its KV cache only for an identical token prefix, so every
    call after the draft re-read a fresh prefix. For a local provider every
    later call now starts with the draft's exact system prompt, per-turn blocks
    included, and carries the phase's bare contract after it, so the prefix is
    identical across the turn's calls. The draft call itself is unchanged, and
    the JSON draft that runs when a DSL draft cannot be read keeps its own
    contract.

    ``task_prompt`` is what the phase sends on its own. The openai provider
    keeps it: its tokens are billed and no prefix is cached.
    """
    if not shares_prompt_prefix(config):
        return task_prompt
    contract = _phase_contract(config, phase)
    if draft_system_prompt.startswith(contract.rstrip()):
        # The draft already sent this contract (a JSON draft and its depth fallback).
        return draft_system_prompt
    separator = "\n" if draft_system_prompt.endswith("\n") else "\n\n"
    return f"{draft_system_prompt}{separator}{SHARED_PREFIX_BRIDGE}\n\n{contract}"


_WARNED_COMPACT_CONTRACT = False


def context_contract_notice(config: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """A runtime notice when the window cannot hold the full contract, else None.

    Same test as fitting_system_prompts, surfaced to the browser through
    /api/llm-runtime and /api/model-status. Only the in-process engine: the
    llama.cpp server path always uses the compact contract by design, and a
    cloud API has no small-window mode.
    """
    model_config = config or get_model_config()
    if _normalize_provider(str(model_config.get("provider") or "")) != "mle":
        return None
    # The automatic size had to open above what free GPU memory fits (8B #62).
    try:
        from app.model_limits import resolve_limits

        limits = resolve_limits(with_facts=False)
        short = (limits.get("auto") or {}).get("short_of_memory")
        if short and (limits.get("source") or {}).get("context_tokens") == "auto":
            from app.failsafe import context_memory_notice

            return context_memory_notice(int(short["fits"]), int(short["opened"]), provider="mle")
    except Exception:
        pass
    window = int(context_window_tokens(model_config) or 0)
    needed = estimated_tokens(SYSTEM_PROMPT) + MIN_TURN_HEADROOM_TOKENS
    if window <= 0 or window >= needed:
        return None
    from app.failsafe import context_notice

    return context_notice(window, needed, provider="mle")


def _warn_compact_contract_once(window: int) -> None:
    """Say once, on the server console, why the compact contract is in use.

    Silent degradation is what made this hard to diagnose in the first place:
    the player saw flat narration with nothing anywhere explaining that the
    context window could not hold the full contract.
    """
    global _WARNED_COMPACT_CONTRACT
    if _WARNED_COMPACT_CONTRACT:
        return
    _WARNED_COMPACT_CONTRACT = True
    contract = estimated_tokens(SYSTEM_PROMPT)
    loaded = 0
    try:
        from app.mle import loaded_context

        loaded = int(loaded_context() or 0)
    except Exception:
        loaded = 0
    opened = f" (the model opened with {loaded})" if loaded and loaded != window else ""
    print(
        f"[morkyn] context window {window}{opened} is too small for the full system contract "
        f"(~{contract} tokens + {MIN_TURN_HEADROOM_TOKENS} for the turn = {contract + MIN_TURN_HEADROOM_TOKENS}). "
        f"Using the compact contract. "
        f"Raise the context size in the launcher (Advanced -> context) for richer turns.",
        file=sys.stderr,
        flush=True,
    )


def _response_token_settings(config: dict[str, Any] | None = None) -> tuple[int, int]:
    model_config = config or get_model_config()
    soft_default = _env_int("AI_RPG_MAX_RESPONSE_TOKENS", DEFAULT_RESPONSE_TOKEN_CAP)
    hard_default = _env_int("AI_RPG_RESPONSE_HARD_CAP_TOKENS", _env_int("AI_RPG_MAX_RESPONSE_HARD_CAP_TOKENS", DEFAULT_RESPONSE_HARD_CAP))
    soft_cap = max(64, _int_value(model_config.get("response_token_cap"), soft_default))
    hard_cap = max(soft_cap, _int_value(model_config.get("response_token_hard_cap"), hard_default))
    return soft_cap, hard_cap


def model_check_profile(config: dict[str, Any] | None = None) -> str:
    """Which check budget a model uses: api, local_small, or local.

    OpenAI-compatible hosts (xAI / Grok included) are ``api`` even when the
    model name says mini. A local 7B/8B name, including a GGUF path, is
    ``local_small``. Other on-device models are ``local`` and share the small
    check budget; they do not inherit the API ceiling.
    """
    cfg = config if config is not None else get_model_config()
    if _normalize_provider(cfg.get("provider")) == "openai":
        return "api"
    blob = " ".join(
        str(cfg.get(key) or "")
        for key in ("mle_model", "gguf_model_path", "model", "model_name")
    )
    if _SMALL_LOCAL_MODEL_RE.search(blob) or _SMALL_LOCAL_HINT_RE.search(blob):
        return "local_small"
    return "local"


def _profile_response_ceiling(config: dict[str, Any], configured_hard_cap: int) -> int:
    """Hard cap actually applied to a completion.

    The shipped local cap is 2000. That is what clipped API checks. An explicit
    hard cap (env, or any saved value other than the default) is left alone.
    """
    if model_check_profile(config) != "api":
        return configured_hard_cap
    if os.getenv("AI_RPG_API_RESPONSE_HARD_CAP_TOKENS"):
        return max(64, _env_int("AI_RPG_API_RESPONSE_HARD_CAP_TOKENS", API_RESPONSE_HARD_CAP_TOKENS))
    if os.getenv("AI_RPG_RESPONSE_HARD_CAP_TOKENS") or os.getenv("AI_RPG_MAX_RESPONSE_HARD_CAP_TOKENS"):
        return configured_hard_cap
    if configured_hard_cap != DEFAULT_RESPONSE_HARD_CAP:
        return configured_hard_cap
    return API_RESPONSE_HARD_CAP_TOKENS


def _configured_response_tokens(config: dict[str, Any], max_tokens: int | None) -> int:
    soft_cap, hard_cap = _response_token_settings(config)
    ceiling = _profile_response_ceiling(config, hard_cap)
    requested = _int_value(max_tokens, soft_cap) if max_tokens is not None else soft_cap
    return max(1, min(requested, ceiling))


def _response_token_cap(config: dict[str, Any], system_prompt: str, user_prompt: str, max_tokens: int | None) -> int:
    requested_tokens = _configured_response_tokens(config, max_tokens)
    context_window = max(512, context_window_tokens(config))
    reserve_tokens = max(0, _env_int("AI_RPG_CONTEXT_RESERVE_TOKENS", 96))
    available_tokens = context_window - estimated_tokens(f"{system_prompt}\n{user_prompt}") - reserve_tokens
    if available_tokens <= 0:
        return min(requested_tokens, max(64, _env_int("AI_RPG_MIN_RESPONSE_TOKENS", 160)))
    return max(1, min(requested_tokens, available_tokens))


def _json_repair_token_cap(config: dict[str, Any], max_tokens: int | None) -> int:
    soft_cap, hard_cap = _response_token_settings(config)
    ceiling = _profile_response_ceiling(config, hard_cap)
    requested = max(_int_value(max_tokens, soft_cap) if max_tokens is not None else soft_cap, soft_cap, 700)
    repair_hard_cap = _env_int("AI_RPG_JSON_REPAIR_TOKENS", ceiling)
    return max(1, min(requested, ceiling, repair_hard_cap))


def _is_context_length_error(exc: Exception) -> bool:
    text = str(exc).lower()
    markers = (
        "context_length_exceeded",
        "maximum context length",
        "context length",
        "reduce the length of the messages",
        "requested too many tokens",
        "num_ctx",
        "n_ctx",
        # llama_cpp in-process (MLE): "Requested tokens (N) exceed context window of M"
        "exceed context window",
        "context window of",
        # native llama-server wording
        "exceeds the available context",
    )
    return any(marker in text for marker in markers)


def _is_timeout_error(exc: Exception) -> bool:
    text = str(exc).lower()
    reason = getattr(exc, "reason", None)
    if reason is not None:
        text = f"{text} {reason}".lower()
    return "timed out" in text or "timeout" in text


def _is_connection_refused_error(exc: Any) -> bool:
    text = str(exc).lower()
    reason = getattr(exc, "reason", None)
    if reason is not None:
        text = f"{text} {reason}".lower()
    markers = (
        "winerror 10061",
        "errno 111",
        "connection refused",
        "refused connection",
        "refused the connection",
        "actively refused",
        "no connection could be made",
        "failed to establish a new connection",
    )
    return any(marker in text for marker in markers)


_MODEL_UNAVAILABLE_MARKERS = (
    "no gguf model path",
    "gguf model file was not found",
    "lora adapter file was not found",
    "has no model loaded",
    "could not load",
    "could not import llama_cpp",
    "needs an api key",
    "could not start managed",
)


def _is_model_unavailable_error(exc: Any) -> bool:
    """Nothing about the prompt caused this: the model is unreachable, missing, or unconfigured.

    A second call with the same configuration cannot succeed, so callers must
    not fall through to another draft form or a retry. Measured on a turn with
    no GGUF path saved: the DSL draft failed, the JSON draft ran anyway, then
    the JSON retry ran too -- three calls and 24 seconds for an error that was
    known before the first one.
    """
    if _is_connection_refused_error(exc) or _is_timeout_error(exc):
        return True
    text = str(exc).lower()
    return any(marker in text for marker in _MODEL_UNAVAILABLE_MARKERS)


def _failed_pass_usage(phase: str, exc: Exception) -> dict[str, Any]:
    """The usage row for a failed prose pass.

    A timeout or a refused connection is flagged ``model_unavailable`` so the
    passes that follow in the same turn skip their own call: each of them
    would otherwise wait the full draft timeout against the same dead model.
    """
    entry: dict[str, Any] = {"phase": phase, "error": _trim_text(str(exc), 500)}
    if _is_model_unavailable_error(exc):
        entry["model_unavailable"] = True
    return entry


def _model_unavailable_noted(usage: list[dict[str, Any]] | None) -> bool:
    """True once a pass in this turn found the model unreachable."""
    return any(isinstance(entry, dict) and entry.get("model_unavailable") for entry in (usage or ()))


def _transport_error_message(exc: Exception, timeout: int) -> str:
    if _is_timeout_error(exc):
        return f"timed out after {timeout}s"
    if _is_connection_refused_error(exc):
        text = str(exc) or exc.__class__.__name__
        if " server refused connection at " in text:
            return text
        return "model server refused the connection; start the configured local LLM server or update the model server URL"
    return str(exc) or exc.__class__.__name__


def _connection_refused_message(provider: str, url: str) -> str:
    return f"{provider} server refused connection at {url}; start that server or update Model settings to a running local LLM endpoint"


def _prompt_size_message(total_prompt: str, label: str = "prompt") -> str:
    return f"{label} estimate ~{estimated_tokens(total_prompt)} tokens from {len(total_prompt)} chars"


def _chat_error_message(phase: str, reason: str, total_prompt: str, response_cap: int, hard_cap: int) -> str:
    if _is_connection_refused_error(reason):
        return f"{phase} {reason} ({_prompt_size_message(total_prompt)}; no model response was generated, so no token cap was hit)"
    return f"{phase} {reason} ({_prompt_size_message(total_prompt)}, configured soft response target {response_cap}, configured hard cap {hard_cap})"


def _repair_error_message(phase: str, reason: str, total_prompt: str, repair_cap: int, hard_cap: int) -> str:
    if _is_connection_refused_error(reason):
        return f"{phase}_repair {reason} after malformed JSON ({_prompt_size_message(total_prompt, 'repair prompt')}; no repair response was generated, so no token cap was hit)"
    return f"{phase}_repair {reason} after malformed JSON ({_prompt_size_message(total_prompt, 'repair prompt')}, configured repair cap {repair_cap}, configured hard cap {hard_cap})"


def _trace_limit() -> int:
    return max(1000, _env_int("AI_RPG_TRACE_VALUE_LIMIT", 200_000))


def _append_trace(trace: list[dict[str, Any]] | None, entry: dict[str, Any]) -> None:
    if trace is None:
        return
    trace.append(_trim_strings({"recorded_at": round(time.time(), 3), **entry}, _trace_limit()))


def _attach_model_usage(exc: LlmError, usage: list[dict[str, Any]], trace: list[dict[str, Any]] | None = None) -> LlmError:
    exc.model_usage = list(usage)
    if trace is not None:
        exc.model_trace = list(trace)
    return exc


def _trim_text(text: str, limit: int) -> str:
    value = str(text or "")
    if len(value) <= limit:
        return value
    return value[:limit].rstrip() + "..."


def _trim_strings(value: Any, limit: int) -> Any:
    if isinstance(value, str):
        return _trim_text(value, limit)
    if isinstance(value, list):
        return [_trim_strings(item, limit) for item in value]
    if isinstance(value, dict):
        return {key: _trim_strings(item, limit) for key, item in value.items()}
    return value


def _decode_jsonish_string(raw: str) -> str:
    candidate = str(raw or "").replace("\r", "\\r").replace("\n", "\\n")
    try:
        return str(json.loads(f'"{candidate}"'))
    except json.JSONDecodeError:
        return str(raw or "").replace("\\n", "\n").replace("\\r", "\r").replace('\\"', '"')


def _jsonish_strings_for_key(text: str, key: str, limit: int = 6) -> list[str]:
    matches: list[str] = []
    pattern = re.compile(rf'"{re.escape(key)}"\s*:\s*"', re.IGNORECASE)
    for match in pattern.finditer(str(text or "")):
        start = match.end()
        escaped = False
        chars: list[str] = []
        for char in text[start:]:
            if escaped:
                chars.append(f"\\{char}")
                escaped = False
                continue
            if char == "\\":
                escaped = True
                continue
            if char == '"':
                break
            chars.append(char)
        value = _decode_jsonish_string("".join(chars)).strip()
        if value:
            matches.append(value)
        if len(matches) >= limit:
            break
    return matches


def _salvage_narration_from_text(content: str) -> str:
    text = str(content or "").strip()
    if not text:
        return ""
    candidates: list[str] = []
    for key in TURN_NARRATION_KEYS:
        candidates.extend(_jsonish_strings_for_key(text, key, 2))
    if not candidates:
        for key in ("text", "prose", "body", "scene"):
            candidates.extend(_jsonish_strings_for_key(text, key, 6))
            if candidates:
                break
    if not candidates and not text.startswith(("{", "[")):
        candidates.append(text)

    cleaned: list[str] = []
    seen: set[str] = set()
    for candidate in candidates:
        value = candidate.strip().strip("`").strip()
        if value.lower().startswith("json"):
            value = value[4:].strip()
        value = re.sub(r"[ \t]+", " ", value)
        value = re.sub(r"\n{3,}", "\n\n", value).strip()
        key = value.lower()
        if len(value) < 40 or key in seen:
            continue
        if value.count("{") + value.count("}") > max(4, len(value) // 90):
            continue
        seen.add(key)
        cleaned.append(value)
        if len(cleaned) >= 5:
            break
    return "\n\n".join(cleaned).strip()[:5600]


def _recovered_summary(narration: str) -> str:
    try:
        from app.interpreter import summary

        return summary([], narration)[:700]
    except Exception:
        return ""


def _narration_only_turn_from_text(content: str, context: dict[str, Any], reason: str) -> dict[str, Any]:
    narration = _salvage_narration_from_text(content)
    if not narration:
        raise LlmError("Malformed draft JSON did not contain readable narration to salvage.")
    location = str((context.get("current_location") or {}).get("name") or "the current location")
    return {
        "scene_plan": {
            "goal": "Keep the current scene playable without committing unverified world changes.",
            "focus_points": [
                {
                    "kind": "scene",
                    "summary": f"Hold the immediate scene around {location} while preserving only visible narration.",
                    "event_worthy": False,
                    "persistence": "temporary",
                }
            ],
        },
        "narration_segments": [{"label": "paragraph", "text": narration}],
        "narration": narration,
        "player": {
            "health_delta": 0,
            "max_health_delta": 0,
            "xp_delta": 0,
            "gold_delta": 0,
            "level_delta": 0,
            "move_to_location": None,
            "move_to_location_code": None,
            "karma_delta": 0,
            "karma_reason": "",
            "karma_visibility": "private",
        },
        "inventory_changes": [],
        "skill_changes": [],
        "locations": [],
        "npcs": [],
        "relationships": [],
        "events": [],
        "conversations": [],
        "response_drafts": [],
        "index_updates": [],
        "ability_updates": [],
        "gm_events": [],
        "self_check": {
            "passed": False,
            "issues_found": [
                "Draft JSON was malformed; recovered narration only.",
                _trim_text(reason, 220),
            ],
            "corrections_made": ["Ignored unparseable model-proposed state changes."],
            "reference_check": "not verified",
            "consistency_check": "not verified",
        },
        # A line from the recovered prose, never a note about the recovery: that
        # note became the story T3 and T5 remembered (#157 a).
        "turn_summary": _recovered_summary(narration),
        "journal": [],
        "scene_focus": "filler",
    }


def _comma_separated_phrases(value: Any, limit: int = 1200) -> str:
    if isinstance(value, list):
        raw = ",".join(str(item or "") for item in value)
    else:
        raw = str(value or "")
    for separator in ("\r", "\n", ";", "|"):
        raw = raw.replace(separator, ",")
    parts: list[str] = []
    seen: set[str] = set()
    # Split at top-level commas only (playtest #22, live roll): splitting inside
    # "(D, tracked by miles poled, hard limit S)" deduped the repeated
    # "hard limit S)" out of every phrase after the first and left the
    # parentheses open.
    pieces: list[str] = []
    depth = 0
    current = ""
    for char in raw:
        if char == "(":
            depth += 1
        elif char == ")":
            depth = max(0, depth - 1)
        if char == "," and depth == 0:
            pieces.append(current)
            current = ""
            continue
        current += char
    pieces.append(current)
    for part in pieces:
        clean = part.strip()
        if clean.startswith(("- ", "* ")):
            clean = clean[2:].strip()
        marker, _, rest = clean.partition(" ")
        if marker.rstrip(".)").isdigit() and marker.endswith((".", ")")):
            clean = rest.strip()
        key = clean.lower()
        if not clean:
            continue
        # A lone short token ("F") is a rank or code that belongs to the phrase
        # before it; dropping its repeat moved "Scar Library, F" to no rank.
        if key in seen and len(clean) > 3:
            continue
        seen.add(key)
        parts.append(clean)
    return ", ".join(parts)[:limit]


def _compact_list(value: Any, limit: int, string_limit: int) -> list[Any]:
    if not isinstance(value, list):
        return []
    return [_trim_strings(item, string_limit) for item in value[:limit]]


def _compact_locations(value: Any) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    if not isinstance(value, list):
        return locations
    for location in value[:4]:
        if not isinstance(location, dict):
            continue
        compact_location = {
            "code": location.get("code"),
            "name": location.get("name"),
            "summary": location.get("summary"),
            "visit_count": location.get("visit_count"),
            "npcs": _compact_list(location.get("npcs"), 5, 360),
            "events": _compact_list(location.get("events"), 4, 360),
        }
        locations.append(_trim_strings(compact_location, 500))
    return locations


def _compact_turn_context(context: dict[str, Any]) -> dict[str, Any]:
    compact = dict(context)
    compact.pop("history", None)
    compact["settings"] = _trim_strings(context.get("settings"), 700)
    compact["gm_notes"] = _trim_strings(context.get("gm_notes"), 900)
    compact["gm_events"] = _compact_list(context.get("gm_events"), 8, 360)
    compact["player"] = _trim_strings(context.get("player"), 500)
    compact["current_location"] = _trim_strings(context.get("current_location"), 500)
    compact["mechanics_context"] = _trim_strings(context.get("mechanics_context"), 900)
    compact["verification_policy"] = _trim_strings(context.get("verification_policy"), 900)
    compact["action_context"] = _trim_strings(context.get("action_context"), 700)
    compact["skills"] = _compact_list(context.get("skills"), 12, 360)
    # growth_math is the engine's full table; the story only needs growth_now (rank, progress, strength).
    compact["abilities"] = _compact_list(
        [
            {k: v for k, v in a.items() if k not in {"growth_math", "growth_state", "growth"}} if isinstance(a, dict) else a
            for a in (context.get("abilities") or [])
        ]
        if isinstance(context.get("abilities"), list)
        else [],
        10,
        420,
    )
    compact["player_aliases"] = _compact_list(context.get("player_aliases"), 6, 360)
    compact["active_player_alias"] = _trim_strings(context.get("active_player_alias"), 360)
    compact["inventory"] = _compact_list(context.get("inventory"), 18, 360)
    compact["equipment_slots"] = _compact_list(context.get("equipment_slots"), 16, 320)
    compact["equipment_effects"] = _trim_strings(context.get("equipment_effects"), 520)
    compact["inventory_capacity_modifiers"] = _compact_list(context.get("inventory_capacity_modifiers"), 12, 320)
    compact["inventory_summary"] = _trim_strings(context.get("inventory_summary"), 420)
    compact["locations"] = _compact_locations(context.get("locations"))
    compact["recognition"] = _compact_list(context.get("recognition"), 4, 360)
    compact["relationships"] = _compact_list(context.get("relationships"), 12, 320)
    compact["events"] = _compact_list(context.get("events"), 8, 360)
    compact["conversations"] = _compact_list(context.get("conversations"), 8, 360)
    compact["response_drafts"] = _compact_list(context.get("response_drafts"), 4, 320)
    compact["karma_history"] = _compact_list(context.get("karma_history"), 4, 320)
    compact["relevant_sources"] = _compact_list(context.get("relevant_sources"), 6, 320)
    compact["retrieval"] = _trim_strings(context.get("retrieval"), 360)
    compact["turn_summaries"] = _compact_list(context.get("turn_summaries"), 6, 260)
    return compact


def _json_size(value: Any) -> tuple[int, int]:
    try:
        text = json.dumps(value, ensure_ascii=True, default=str, separators=(",", ":"))
    except (TypeError, ValueError):
        text = str(value)
    return len(text), estimated_tokens(text)


def _handoff_source_slices(context: dict[str, Any]) -> list[str]:
    action_context = context.get("action_context") or {}
    slices: list[str] = []
    for segment in action_context.get("priority_segments") or []:
        if not isinstance(segment, dict):
            continue
        for source_slice in segment.get("source_slices") or []:
            value = str(source_slice or "").strip()
            if value and value not in slices:
                slices.append(value)
    return slices


def _handoff_context_roots(context: dict[str, Any]) -> set[str]:
    roots = set(HANDOFF_BASE_CONTEXT_KEYS)
    for source_slice in _handoff_source_slices(context):
        root = source_slice.split(".", 1)[0]
        if root == "explicit_references":
            roots.add("turn_plan")
        elif root in HANDOFF_OPTIONAL_CONTEXT_KEYS or root in HANDOFF_BASE_CONTEXT_KEYS:
            roots.add(root)
    turn_plan = context.get("turn_plan") or {}
    refs = turn_plan.get("explicit_references") or {}
    if refs.get("items"):
        roots.update({"inventory", "equipment_slots", "inventory_capacity_modifiers", "inventory_summary", "equipment_effects"})
    if refs.get("npcs"):
        roots.update({"locations", "relationships", "conversations", "recognition", "response_drafts"})
    if refs.get("events"):
        roots.update({"events", "locations", "gm_events", "turn_summaries"})
    if refs.get("locations"):
        roots.update({"locations", "events", "turn_summaries"})
    return roots


def _clean_context_locations(value: Any, limit: int) -> list[dict[str, Any]]:
    locations: list[dict[str, Any]] = []
    if not isinstance(value, list):
        return locations
    for location in value[:limit]:
        if not isinstance(location, dict):
            continue
        cleaned_location = dict(location)
        cleaned_location["npcs"] = _compact_list(location.get("npcs"), 8, 420)
        cleaned_location["events"] = _compact_list(location.get("events"), 6, 420)
        locations.append(_trim_strings(cleaned_location, 700))
    return locations


def _clean_context_value_for_handoff(key: str, value: Any, broad_context: bool) -> Any:
    if key == "history":
        return []
    if key == "locations":
        return _clean_context_locations(value, 8 if broad_context else HANDOFF_CONTEXT_LIST_LIMITS["locations"])
    if isinstance(value, list):
        limit = HANDOFF_CONTEXT_LIST_LIMITS.get(key, 8)
        if broad_context and key in {"inventory", "events", "conversations", "turn_summaries", "locations"}:
            limit = min(limit + 4, 24)
        return _compact_list(value, limit, 520 if broad_context else 420)
    string_limit = 900 if key in {"settings", "gm_notes", "player", "current_location", "mechanics_context", "verification_policy", "turn_plan", "action_context"} else 620
    return _trim_strings(value, string_limit)


def _clean_context_for_handoff(context: dict[str, Any], phase: str, trace: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if not isinstance(context, dict):
        return {}
    turn_plan = context.get("turn_plan") or {}
    action_context = context.get("action_context") or {}
    broad_context = bool(action_context.get("broad_context_allowed")) or str(turn_plan.get("turn_kind") or "") == "opening_scene"
    kept_keys = _handoff_context_roots(context)
    if broad_context:
        kept_keys.update(HANDOFF_OPTIONAL_CONTEXT_KEYS)
    cleaned: dict[str, Any] = {}
    for key in sorted(kept_keys):
        if key in context:
            cleaned[key] = _clean_context_value_for_handoff(key, context.get(key), broad_context)
    cleaned["history"] = []
    retrieval = dict(cleaned.get("retrieval") or {})
    retrieval["handoff_cleanup"] = {
        "phase": phase,
        "mode": "broad" if broad_context else "focused",
        "kept_keys": sorted(key for key in kept_keys if key in context),
        "dropped_keys": sorted(key for key in context.keys() if key not in kept_keys and key != "history"),
    }
    cleaned["retrieval"] = retrieval
    before_chars, before_tokens = _json_size(context)
    after_chars, after_tokens = _json_size(cleaned)
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "handoff_context_cleanup",
            "cleanup_agent": "deterministic_context_steward",
            "mode": "broad" if broad_context else "focused",
            "source_slices": _handoff_source_slices(context),
            "kept_keys": retrieval["handoff_cleanup"]["kept_keys"],
            "dropped_keys": retrieval["handoff_cleanup"]["dropped_keys"],
            "before_chars": before_chars,
            "after_chars": after_chars,
            "before_estimated_tokens": before_tokens,
            "after_estimated_tokens": after_tokens,
        },
    )
    return cleaned


def _turn_max_tokens(context: dict[str, Any], phase: str, compact: bool = False, config: dict[str, Any] | None = None) -> int:
    env_name = "AI_RPG_TURN_VERIFY_TOKENS" if phase == "verify" else "AI_RPG_TURN_DRAFT_TOKENS"
    requested_tokens = _env_int(env_name, _turn_token_default(context, phase, config))
    if not compact:
        return requested_tokens
    compact_default = 500 if phase == "verify" else 900
    compact_env = "AI_RPG_TURN_COMPACT_VERIFY_TOKENS" if phase == "verify" else "AI_RPG_TURN_COMPACT_DRAFT_TOKENS"
    return min(requested_tokens, _env_int(compact_env, compact_default))


def _model_timeout(default_mle: int, default_llama_cpp: int, env_name: str = "") -> int:
    config = get_model_config()
    default = default_llama_cpp if config.get("provider") == "llama_cpp" else default_mle
    if env_name and os.getenv(env_name):
        return _env_int(env_name, default)
    if config.get("provider") == "llama_cpp":
        return _env_int("AI_RPG_LLAMA_CPP_TIMEOUT", default_llama_cpp)
    return _env_int("AI_RPG_MLE_TIMEOUT", default_mle)


# OpenAI-compatible cloud / agent backends (xAI Grok, OpenAI, custom gateways).
API_PROVIDER_ALIASES = {
    "openai": "openai",
    "openai_compat": "openai",
    "api": "openai",
    "xai": "openai",
    "grok": "openai",
    "spacexai": "openai",
}
API_PRESETS = {
    "xai": {
        "api_base_url": "https://api.x.ai/v1",
        "api_model": "grok-4.5",
        "label": "xAI / Grok",
        "key_env": "XAI_API_KEY",
    },
    "openai": {
        "api_base_url": "https://api.openai.com/v1",
        "api_model": "gpt-4.1-mini",
        "label": "OpenAI",
        "key_env": "OPENAI_API_KEY",
    },
    "custom": {
        "api_base_url": "http://127.0.0.1:4000/v1",
        "api_model": "local-agent",
        "label": "Custom OpenAI-compatible",
        "key_env": "AI_RPG_API_KEY",
    },
}


def _normalize_provider(name: str) -> str:
    raw = str(name or "").strip().lower()
    if raw in API_PROVIDER_ALIASES:
        return API_PROVIDER_ALIASES[raw]
    if raw in {"mle", "llama_cpp", "openai"}:
        return raw
    # A removed local engine name, or a blank, is MLE.
    return "mle"


def resolve_api_key(config: dict[str, Any] | None = None) -> str:
    """API key from config, then common env vars. Never log this value."""
    cfg = config or get_model_config()
    stored = str(cfg.get("api_key") or "").strip()
    if stored:
        return stored
    for env_name in (
        "AI_RPG_API_KEY",
        "XAI_API_KEY",
        "OPENAI_API_KEY",
        "OPENROUTER_API_KEY",
    ):
        value = os.getenv(env_name)
        if value and str(value).strip():
            return str(value).strip()
    return ""


def api_address_is_local(base_url: str) -> bool:
    """An address on this machine or the home network: a server the player runs
    themselves (KoboldCpp, LM Studio, a gateway), which takes no key."""
    import ipaddress

    text = str(base_url or "").strip()
    if not text:
        return False
    host = (urllib.parse.urlparse(text if "://" in text else f"http://{text}").hostname or "").lower()
    if host == "localhost" or host.endswith((".localhost", ".local")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_loopback or ip.is_private or ip.is_link_local


def api_can_connect(config: dict[str, Any] | None = None) -> bool:
    """The API provider has what it needs to call out: a key, or a local address that takes none."""
    cfg = config or get_model_config()
    return bool(resolve_api_key(cfg)) or api_address_is_local(str(cfg.get("api_base_url") or ""))


# Known session_theme.adapter_hint values from setup_composer. Empty map values = use base model.
THEME_ADAPTER_HINTS: tuple[str, ...] = (
    "isekai_rpg",
    "system_rpg",
    "grimdark",
    "mundane",
    "default",
)

# Per-request model config override (theme routing during generate_turn).
_model_config_override: ContextVar[dict[str, Any] | None] = ContextVar("model_config_override", default=None)


def default_theme_adapter_map() -> dict[str, str]:
    return {hint: "" for hint in THEME_ADAPTER_HINTS}


def normalize_theme_adapter_map(raw: Any) -> dict[str, str]:
    """Merge user map onto known hints; allow extra custom adapter keys."""
    out = default_theme_adapter_map()
    if not isinstance(raw, dict):
        return out
    for key, value in raw.items():
        hint = str(key or "").strip()[:80]
        if not hint:
            continue
        out[hint] = str(value or "").strip()[:200]
    return out


def default_theme_llm_lora_map() -> dict[str, dict[str, Any]]:
    """Per-theme LLM LoRA (GGUF adapter) paths for llama.cpp. Empty path = base model only."""
    return {hint: {"path": "", "scale": 1.0, "note": ""} for hint in THEME_ADAPTER_HINTS}


def normalize_theme_llm_lora_map(raw: Any) -> dict[str, dict[str, Any]]:
    """
    Normalize theme → LLM LoRA map.
    Accepts:
      { "isekai_rpg": "D:/loras/isekai.gguf" }
      { "isekai_rpg": { "path": "...", "scale": 0.8, "note": "..." } }
    Multiple simultaneous LoRAs are not supported by llama-cpp-python server (one lora_path);
    use one adapter per theme, or a model that already bakes the adapter weights.
    """
    out = default_theme_llm_lora_map()
    if not isinstance(raw, dict):
        return out
    for key, value in raw.items():
        hint = str(key or "").strip()[:80]
        if not hint:
            continue
        entry: dict[str, Any] = {"path": "", "scale": 1.0, "note": ""}
        if isinstance(value, str):
            entry["path"] = value.strip()[:1000]
        elif isinstance(value, dict):
            entry["path"] = str(value.get("path") or value.get("lora_path") or "").strip()[:1000]
            try:
                entry["scale"] = max(0.0, min(2.0, float(value.get("scale") if value.get("scale") is not None else 1.0)))
            except (TypeError, ValueError):
                entry["scale"] = 1.0
            entry["note"] = str(value.get("note") or value.get("label") or "").strip()[:120]
        out[hint] = entry
    return out


def resolve_theme_model_override(
    session_theme: dict[str, Any] | None,
    adapter_map: dict[str, str] | None = None,
) -> tuple[str, str]:
    """
    Pick optional model override for this session.
    Priority: session_theme.theme_model → theme_adapter_map[adapter_hint].
    Returns (source_label, model_name) or ("", "") when no override.
    """
    if not isinstance(session_theme, dict) or not session_theme:
        return "", ""
    explicit = str(session_theme.get("theme_model") or "").strip()
    if explicit:
        return "session_theme.theme_model", explicit[:200]
    amap = normalize_theme_adapter_map(adapter_map)
    hint = str(session_theme.get("adapter_hint") or "default").strip() or "default"
    mapped = str(amap.get(hint) or "").strip()
    if mapped:
        return f"theme_adapter_map[{hint}]", mapped[:200]
    return "", ""


def resolve_theme_llm_lora(
    session_theme: dict[str, Any] | None,
    lora_map: dict[str, Any] | None = None,
) -> tuple[str, str, float]:
    """
    Pick LLM LoRA path for this session theme.
    Priority: session_theme.theme_lora_path → theme_llm_lora_map[adapter_hint] → map[default].
    Returns (source_label, path, scale).
    """
    lmap = normalize_theme_llm_lora_map(lora_map)
    if isinstance(session_theme, dict) and session_theme:
        explicit = str(session_theme.get("theme_lora_path") or session_theme.get("llm_lora_path") or "").strip()
        if explicit:
            try:
                scale = float(session_theme.get("theme_lora_scale") if session_theme.get("theme_lora_scale") is not None else 1.0)
            except (TypeError, ValueError):
                scale = 1.0
            return "session_theme.theme_lora_path", explicit[:1000], max(0.0, min(2.0, scale))
        hint = str(session_theme.get("adapter_hint") or "default").strip() or "default"
        entry = lmap.get(hint) or {}
        path = str(entry.get("path") or "").strip()
        if path:
            try:
                scale = float(entry.get("scale") if entry.get("scale") is not None else 1.0)
            except (TypeError, ValueError):
                scale = 1.0
            return f"theme_llm_lora_map[{hint}]", path[:1000], max(0.0, min(2.0, scale))
    # Fallback default pack even without a session theme (optional base style LoRA).
    default_entry = lmap.get("default") or {}
    path = str(default_entry.get("path") or "").strip()
    if path:
        try:
            scale = float(default_entry.get("scale") if default_entry.get("scale") is not None else 1.0)
        except (TypeError, ValueError):
            scale = 1.0
        return "theme_llm_lora_map[default]", path[:1000], max(0.0, min(2.0, scale))
    return "", "", 1.0


def apply_theme_model_routing(
    config: dict[str, Any],
    session_theme: dict[str, Any] | None,
) -> dict[str, Any]:
    """
    Return a copy of model config with theme-based model + LLM LoRA applied (turn-time only).
    MLE → mle_model; OpenAI-compatible → api_model; llama.cpp path-like → gguf_model_path.
    LLM LoRA (GGUF adapter) → lora_path for managed llama.cpp server.
    """
    out = dict(config or {})
    adapter_map = normalize_theme_adapter_map(out.get("theme_adapter_map"))
    lora_map = normalize_theme_llm_lora_map(out.get("theme_llm_lora_map"))
    out["theme_adapter_map"] = adapter_map
    out["theme_llm_lora_map"] = lora_map
    source, model = resolve_theme_model_override(
        session_theme if isinstance(session_theme, dict) else None,
        adapter_map,
    )
    out["theme_model_source"] = source
    out["theme_model_active"] = model
    lora_source, lora_path, lora_scale = resolve_theme_llm_lora(
        session_theme if isinstance(session_theme, dict) else None,
        lora_map,
    )
    out["theme_lora_source"] = lora_source
    out["theme_lora_active"] = lora_path
    provider = _normalize_provider(out.get("provider"))
    # Theme-resolved LoRA wins; otherwise keep always-on lora_path from model settings.
    if lora_path:
        out["lora_path"] = lora_path
        out["lora_scale"] = lora_scale
    else:
        out["lora_path"] = str(out.get("lora_path") or "").strip()
        try:
            out["lora_scale"] = max(0.0, min(2.0, float(out.get("lora_scale") if out.get("lora_scale") is not None else 1.0)))
        except (TypeError, ValueError):
            out["lora_scale"] = 1.0
    # MLE does not load a GGUF adapter mid-request. theme_adapter_map names the
    # model the engine should already be running.
    if provider != "llama_cpp":
        # Still record intent for UI/traces, but do not force a GGUF path onto non-llama providers.
        pass
    if model:
        if provider == "mle":
            out["mle_model"] = model
        elif provider == "openai":
            out["api_model"] = model
        else:
            # llama.cpp: path-like values swap the managed GGUF; otherwise label only
            # (server may already host a themed merge — Morkyn still records the intent).
            lowered = model.lower()
            if ".gguf" in lowered or "/" in model or "\\" in model:
                out["gguf_model_path"] = model
            out["model"] = model
    return out


@contextmanager
def model_config_scope(config: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Force get_model_config() to return this config for nested chat calls (theme routing)."""
    token = _model_config_override.set(dict(config))
    try:
        yield config
    finally:
        _model_config_override.reset(token)


def public_model_config(config: dict[str, Any] | None = None) -> dict[str, Any]:
    """Safe config for UI/API responses — never includes raw secrets."""
    cfg = dict(config or get_model_config(ignore_override=True))
    key = resolve_api_key(cfg)
    cfg["api_key"] = ""
    cfg["api_key_set"] = bool(key)
    cfg["api_key_hint"] = ("••••" + key[-4:]) if len(key) >= 4 else ("" if not key else "••••")
    cfg["theme_adapter_map"] = normalize_theme_adapter_map(cfg.get("theme_adapter_map"))
    cfg["theme_llm_lora_map"] = normalize_theme_llm_lora_map(cfg.get("theme_llm_lora_map"))
    cfg["theme_adapter_hints"] = list(THEME_ADAPTER_HINTS)
    cfg["lora_path"] = str(cfg.get("lora_path") or "").strip()
    try:
        cfg["lora_scale"] = max(0.0, min(2.0, float(cfg.get("lora_scale") if cfg.get("lora_scale") is not None else 1.0)))
    except (TypeError, ValueError):
        cfg["lora_scale"] = 1.0
    cfg["api_presets"] = {
        name: {"api_base_url": meta["api_base_url"], "api_model": meta["api_model"], "label": meta["label"], "key_env": meta["key_env"]}
        for name, meta in API_PRESETS.items()
    }
    cfg["theme_adapter_map"] = normalize_theme_adapter_map(cfg.get("theme_adapter_map"))
    cfg["theme_adapter_hints"] = list(THEME_ADAPTER_HINTS)
    # Ephemeral routing fields are turn-only; strip from public settings blob.
    cfg.pop("theme_model_source", None)
    cfg.pop("theme_model_active", None)
    try:
        from app.model_limits import resolve_limits

        cfg["limits"] = resolve_limits(cfg)
    except Exception:
        cfg["limits"] = None
    return cfg


def _overlay_model_limits(cfg: dict[str, Any]) -> dict[str, Any]:
    """Fold the per-model token limits into a config: caps, context_window, and their sources.

    Precedence inside resolve_limits is explicit env > the player's saved
    numbers for this model > automatic from the model's own header and the
    GPU. A failure here must never take the config down with it.
    """
    try:
        from app.model_limits import resolve_limits

        limits = resolve_limits(cfg, with_facts=False)
    except Exception:
        return cfg
    cfg["response_token_cap"] = int(limits["response_token_cap"])
    cfg["response_token_hard_cap"] = int(limits["response_token_hard_cap"])
    cfg["context_window"] = int(limits["context_tokens"])
    cfg["model_limits"] = {
        "model_key": limits.get("model_key") or "",
        "label": limits.get("label") or "",
        "mode": limits.get("mode") or "auto",
        "source": limits.get("source") or {},
    }
    return cfg


def get_model_config(*, ignore_override: bool = False, resolve_limits: bool = True) -> dict[str, Any]:
    if not ignore_override:
        override = _model_config_override.get()
        if override is not None:
            return dict(override)
    default = {
        "provider": os.getenv("AI_RPG_MODEL_PROVIDER", "llama_cpp"),
        "mle_model": os.getenv("MLE_MODEL", "qwen3:8b"),
        "llama_cpp_base_url": os.getenv("LLAMA_CPP_BASE_URL", "http://localhost:8080"),
        "gguf_model_path": os.getenv("AI_RPG_GGUF_MODEL", DEFAULT_GGUF_MODEL),
        "api_base_url": os.getenv("AI_RPG_API_BASE_URL", os.getenv("OPENAI_BASE_URL", "https://api.x.ai/v1")),
        "api_model": os.getenv("AI_RPG_API_MODEL", os.getenv("OPENAI_MODEL", "grok-4.5")),
        "api_key": os.getenv("AI_RPG_API_KEY", ""),
        "api_preset": os.getenv("AI_RPG_API_PRESET", "xai"),
        "response_token_cap": _env_int("AI_RPG_MAX_RESPONSE_TOKENS", DEFAULT_RESPONSE_TOKEN_CAP),
        "response_token_hard_cap": _env_int("AI_RPG_RESPONSE_HARD_CAP_TOKENS", _env_int("AI_RPG_MAX_RESPONSE_HARD_CAP_TOKENS", DEFAULT_RESPONSE_HARD_CAP)),
        "theme_adapter_map": default_theme_adapter_map(),
        "theme_llm_lora_map": default_theme_llm_lora_map(),
        # Optional always-on LLM LoRA (overridden by theme map when a theme path resolves).
        "lora_path": os.getenv("AI_RPG_LLM_LORA_PATH", ""),
        "lora_scale": 1.0,
    }
    try:
        with connect().closing() as conn:
            row = conn.execute("SELECT value FROM settings WHERE key = 'model_config'").fetchone()
    except Exception:
        row = None
    try:
        stored = json.loads(row["value"]) if row else {}
    except json.JSONDecodeError:
        stored = {}
    stored = stored if isinstance(stored, dict) else {}
    # The player's own settings and key live per user, not per save (app/user_store):
    # they win over what an older save's database still holds.
    from app import user_store

    user = user_store.load_settings()
    legacy_key = str(stored.pop("api_key", "") or "").strip()
    merged = {**default, **stored, **user}
    try:
        secret = user_store.get_secret("api_key")
        if not secret and legacy_key:
            # A key an older build kept in plain text in the save moves to the encrypted store.
            user_store.set_secret("api_key", legacy_key)
            secret = legacy_key
    except Exception:
        secret = legacy_key
    if secret:
        merged["api_key"] = secret
    explicit_env = {
        "provider": "AI_RPG_MODEL_PROVIDER",
        "mle_model": "MLE_MODEL",
        "llama_cpp_base_url": "LLAMA_CPP_BASE_URL",
        "gguf_model_path": "AI_RPG_GGUF_MODEL",
        "api_base_url": "AI_RPG_API_BASE_URL",
        "api_model": "AI_RPG_API_MODEL",
        "api_key": "AI_RPG_API_KEY",
        "api_preset": "AI_RPG_API_PRESET",
    }
    for key, env_name in explicit_env.items():
        value = os.getenv(env_name)
        if value is not None and str(value).strip():
            merged[key] = str(value).strip()
    # Prefer dedicated cloud keys when api_key empty
    if not str(merged.get("api_key") or "").strip():
        for env_name in ("XAI_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY"):
            value = os.getenv(env_name)
            if value and str(value).strip():
                merged["api_key"] = str(value).strip()
                break
    if os.getenv("AI_RPG_MAX_RESPONSE_TOKENS"):
        merged["response_token_cap"] = _env_int("AI_RPG_MAX_RESPONSE_TOKENS", DEFAULT_RESPONSE_TOKEN_CAP)
    if os.getenv("AI_RPG_RESPONSE_HARD_CAP_TOKENS") or os.getenv("AI_RPG_MAX_RESPONSE_HARD_CAP_TOKENS"):
        merged["response_token_hard_cap"] = _env_int("AI_RPG_RESPONSE_HARD_CAP_TOKENS", _env_int("AI_RPG_MAX_RESPONSE_HARD_CAP_TOKENS", DEFAULT_RESPONSE_HARD_CAP))
    merged["provider"] = _normalize_provider(merged.get("provider"))
    if not str(merged.get("mle_model") or "").strip():
        retired_model = str(merged.get("ollama_model") or "").strip()
        if retired_model:
            merged["mle_model"] = retired_model
    merged.pop("ollama_model", None)
    merged.pop("ollama_base_url", None)
    merged["theme_adapter_map"] = normalize_theme_adapter_map(merged.get("theme_adapter_map"))
    merged["theme_llm_lora_map"] = normalize_theme_llm_lora_map(merged.get("theme_llm_lora_map"))
    merged["lora_path"] = str(merged.get("lora_path") or "").strip()
    try:
        merged["lora_scale"] = max(0.0, min(2.0, float(merged.get("lora_scale") if merged.get("lora_scale") is not None else 1.0)))
    except (TypeError, ValueError):
        merged["lora_scale"] = 1.0
    if os.getenv("AI_RPG_LLM_LORA_PATH"):
        merged["lora_path"] = str(os.getenv("AI_RPG_LLM_LORA_PATH") or "").strip()
    return _overlay_model_limits(merged) if resolve_limits else merged


def _preset_for_key(key: str) -> str:
    """The API preset a key's own prefix names ("xai-" is xAI, "sk-" OpenAI), or ""."""
    low = str(key or "").strip().lower()
    if low.startswith("xai-") and "xai" in API_PRESETS:
        return "xai"
    # Only OpenAI's own key shapes. A plain "sk-" is shared (OpenRouter "sk-or-",
    # DeepSeek, gateways), so it guesses nothing and the chosen provider stands.
    if low.startswith(("sk-proj-", "sk-svcacct-", "sk-admin-")) and "openai" in API_PRESETS:
        return "openai"
    return ""


def update_model_config(config: dict[str, Any]) -> dict[str, Any]:
    current = get_model_config(ignore_override=True, resolve_limits=False)
    allowed = {
        "provider",
        "mle_model",
        "llama_cpp_base_url",
        "gguf_model_path",
        "api_base_url",
        "api_model",
        "api_key",
        "api_preset",
        "lora_path",
    }
    next_config = {**current}
    for key in allowed:
        if key not in config:
            continue
        # Empty api_key in POST means "keep existing" so the UI never has to re-send secrets.
        if key == "api_key" and not str(config.get(key) or "").strip():
            continue
        next_config[key] = str(config.get(key) or "").strip()
    if "theme_adapter_map" in config:
        next_config["theme_adapter_map"] = normalize_theme_adapter_map(config.get("theme_adapter_map"))
    if "theme_llm_lora_map" in config:
        next_config["theme_llm_lora_map"] = normalize_theme_llm_lora_map(config.get("theme_llm_lora_map"))
    if "lora_scale" in config:
        try:
            next_config["lora_scale"] = max(0.0, min(2.0, float(config.get("lora_scale"))))
        except (TypeError, ValueError):
            next_config["lora_scale"] = 1.0
    if "response_token_cap" in config:
        next_config["response_token_cap"] = max(64, min(100_000, _int_value(config.get("response_token_cap"), DEFAULT_RESPONSE_TOKEN_CAP)))
    if "response_token_hard_cap" in config:
        next_config["response_token_hard_cap"] = max(64, min(100_000, _int_value(config.get("response_token_hard_cap"), DEFAULT_RESPONSE_HARD_CAP)))
    soft_cap, hard_cap = _response_token_settings(next_config)
    next_config["response_token_cap"] = soft_cap
    next_config["response_token_hard_cap"] = hard_cap
    next_config["provider"] = _normalize_provider(next_config.get("provider"))
    next_config["theme_adapter_map"] = normalize_theme_adapter_map(next_config.get("theme_adapter_map"))
    next_config["theme_llm_lora_map"] = normalize_theme_llm_lora_map(next_config.get("theme_llm_lora_map"))
    next_config["lora_path"] = str(next_config.get("lora_path") or "").strip()
    # The key is all a player should need (Stell, 2026-10-22: "no model or link
    # should be required for an api"). A new key names its provider by its
    # prefix; the address and model then come from that preset unless the
    # player typed their own (anything that is not another preset's default).
    new_key = str(config.get("api_key") or "").strip()
    keyed = _preset_for_key(new_key) if new_key else ""
    # The custom preset's address is a gateway the player runs: never replaced.
    defaults = {p.get("api_base_url") for n, p in API_PRESETS.items() if n != "custom"} | {""}
    models = {p.get("api_model") for n, p in API_PRESETS.items() if n != "custom"} | {""}
    # A typed address (a gateway, a custom service) is the player's: the key's
    # provider only replaces a preset's own default.
    if keyed and str(next_config.get("api_base_url") or "") in defaults:
        next_config["api_preset"] = keyed
        if str(next_config.get("api_base_url") or "") in defaults:
            next_config["api_base_url"] = API_PRESETS[keyed]["api_base_url"]
        if str(next_config.get("api_model") or "") in models:
            next_config["api_model"] = API_PRESETS[keyed]["api_model"]
    # Apply preset defaults when switching to openai without custom URL
    preset_name = str(next_config.get("api_preset") or "xai").strip().lower()
    if next_config["provider"] == "openai" and preset_name in API_PRESETS:
        preset = API_PRESETS[preset_name]
        if not next_config.get("api_base_url"):
            next_config["api_base_url"] = preset["api_base_url"]
        if not next_config.get("api_model"):
            next_config["api_model"] = preset["api_model"]
    # Never persist ephemeral routing diagnostics or the per-model overlay.
    next_config.pop("theme_model_source", None)
    next_config.pop("theme_model_active", None)
    next_config.pop("context_window", None)
    next_config.pop("model_limits", None)
    # The key goes to the encrypted per-user store and the settings to the
    # per-user file (app/user_store); the save's copy keeps no key.
    from app import user_store

    if new_key:
        user_store.set_secret("api_key", new_key)
    stored_config = {k: v for k, v in next_config.items() if k != "api_key"}
    user_store.save_settings(stored_config)
    with connect().closing() as conn:
        conn.execute(
            "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            ("model_config", json.dumps(stored_config, ensure_ascii=True)),
        )
    # The settings form says whether its numbers are the player's own for
    # this model or the automatic ones. Stored per model, so switching to
    # another model brings that model's numbers, and switching back restores these.
    limits_mode = str(config.get("limits_mode") or "").strip().lower()
    if limits_mode in {"auto", "custom"}:
        try:
            from app.model_limits import model_facts, set_limits

            key = str(model_facts(next_config).get("key") or "")
            if limits_mode == "custom":
                set_limits(
                    key,
                    {
                        "context_tokens": config.get("context_tokens"),
                        "response_token_cap": config.get("response_token_cap"),
                        "response_token_hard_cap": config.get("response_token_hard_cap"),
                    },
                )
            else:
                set_limits(key, None)
        except Exception:
            pass
    return public_model_config(get_model_config(ignore_override=True))


def _read_models_url(url: str, timeout: int = 5) -> dict[str, Any]:
    with urllib.request.urlopen(url, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list):
        return {"data": payload}
    return {"data": []}


def _tail_text(path: str, limit: int = 1600) -> str:
    if not path:
        return ""
    try:
        file_path = Path(path)
        if not file_path.is_file():
            return ""
        text = file_path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[-limit:].strip()


def _managed_log_tail() -> dict[str, str]:
    _ensure_managed_llama_state()
    return {
        "stdout_tail": _tail_text(_managed_llama_logs.get("stdout", "")),
        "stderr_tail": _tail_text(_managed_llama_logs.get("stderr", "")),
    }


def _llama_cpp_host_port(base_url: str) -> tuple[str, int]:
    parsed = urllib.parse.urlparse(base_url if "://" in base_url else f"http://{base_url}")
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or 8080
    if host.lower() == "localhost":
        host = "127.0.0.1"
    return host, port


def _llama_cpp_gpu_layers() -> int:
    requested = _env_int("AI_RPG_LLAMA_CPP_GPU_LAYERS", -1)
    if requested == 0:
        return 0
    try:
        from llama_cpp import llama_cpp as llama_cpp_bindings

        if not llama_cpp_bindings.llama_supports_gpu_offload():
            return 0
    except Exception:
        return requested
    return requested


def _managed_process_running(base_url: str) -> bool:
    _ensure_managed_llama_state()
    return bool(
        _managed_llama_process
        and _managed_llama_base_url == base_url
        and _managed_llama_process.poll() is None
    )


def _ensure_managed_llama_state() -> None:
    global _managed_llama_base_url, _managed_llama_logs, _managed_llama_process
    if "_managed_llama_process" not in globals():
        _managed_llama_process = None
    if "_managed_llama_base_url" not in globals():
        _managed_llama_base_url = ""
    if "_managed_llama_logs" not in globals() or not isinstance(_managed_llama_logs, dict):
        _managed_llama_logs = {}


def _managed_llama_config_signature(config: dict[str, Any]) -> str:
    """Identity of the loaded base GGUF + optional LLM LoRA."""
    model_path = str(config.get("gguf_model_path") or "").strip()
    lora_path = str(config.get("lora_path") or "").strip()
    return f"{model_path}||{lora_path}"


def _set_llm_runtime(**kwargs: Any) -> dict[str, Any]:
    """Update LLM runtime phase for UI polling (web app stays up during switches)."""
    with _llm_runtime_lock:
        _llm_runtime.update(kwargs)
        _llm_runtime["updated_at"] = time.time()
        return dict(_llm_runtime)


def get_llm_runtime() -> dict[str, Any]:
    """Public snapshot: website always works; phase describes LLM backend only."""
    with _llm_runtime_lock:
        snap = dict(_llm_runtime)
    snap["web_ok"] = True
    snap["llm_ok"] = snap.get("phase") == "ready"
    snap["busy"] = snap.get("phase") in {"starting", "switching"}
    # Friendly copy for banner
    phase = str(snap.get("phase") or "offline")
    if phase == "switching":
        snap.setdefault(
            "user_message",
            "Website stays online — swapping LLM adapter. Wait a moment before the next turn.",
        )
    elif phase == "starting":
        snap.setdefault(
            "user_message",
            "Website stays online — starting the local LLM. Generation waits until it is ready.",
        )
    elif phase == "ready":
        snap.setdefault("user_message", "LLM ready.")
    elif phase == "error":
        snap.setdefault("user_message", snap.get("error") or "LLM backend error.")
    else:
        snap.setdefault("user_message", "LLM offline (site still works).")
    return snap


def _list_native_lora_adapters(base_url: str, timeout: int = 3) -> list[dict[str, Any]] | None:
    """
    Native llama-server exposes GET /lora-adapters for multi-LoRA hot-swap.
    llama-cpp-python's OpenAI server does not — returns None when unavailable.
    """
    url = f"{base_url.rstrip('/')}/lora-adapters"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except Exception:
        return None
    if isinstance(payload, list):
        return [row for row in payload if isinstance(row, dict)]
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        return [row for row in payload["data"] if isinstance(row, dict)]
    return None


def try_hot_swap_llm_lora(
    base_url: str,
    *,
    lora_path: str = "",
    scale: float = 1.0,
) -> dict[str, Any]:
    """
    Prefer true hot-swap when the LLM server already loaded adapters (native llama-server).
    Does not restart the web app or the LLM process.
    """
    adapters = _list_native_lora_adapters(base_url)
    if adapters is None:
        return {
            "ok": False,
            "method": "hot_swap",
            "error": "Server has no /lora-adapters endpoint (typical for llama-cpp-python). Soft-recycle will be used instead.",
        }
    wanted = str(lora_path or "").strip()
    wanted_name = Path(wanted).name.lower() if wanted else ""
    body: list[dict[str, Any]] = []
    matched = False
    for row in adapters:
        aid = row.get("id")
        if aid is None:
            continue
        path = str(row.get("path") or row.get("name") or "")
        name = Path(path).name.lower() if path else ""
        if not wanted:
            # Clear all adapters
            body.append({"id": aid, "scale": 0.0})
            continue
        if path == wanted or name == wanted_name or wanted.lower() in path.lower():
            body.append({"id": aid, "scale": max(0.0, min(2.0, float(scale)))})
            matched = True
        else:
            body.append({"id": aid, "scale": 0.0})
    if wanted and not matched:
        return {
            "ok": False,
            "method": "hot_swap",
            "error": (
                f"LoRA not preloaded on server: {wanted_name or wanted}. "
                "Start native llama-server with --lora for each theme adapter and --lora-init-without-apply, "
                "or use soft-recycle (managed llama-cpp-python)."
            ),
            "adapters": adapters,
        }
    if not body and not wanted:
        return {"ok": True, "method": "hot_swap", "message": "No adapters to clear.", "adapters": adapters}
    url = f"{base_url.rstrip('/')}/lora-adapters"
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=30) as response:
            raw = response.read().decode("utf-8", errors="replace")
        try:
            result = json.loads(raw) if raw.strip() else {"ok": True}
        except json.JSONDecodeError:
            result = {"ok": True, "raw": raw[:200]}
        return {
            "ok": True,
            "method": "hot_swap",
            "message": f"Hot-swapped LLM LoRA scales ({len(body)} adapter slot(s)).",
            "applied": body,
            "server": result,
            "adapters": adapters,
        }
    except Exception as exc:
        return {"ok": False, "method": "hot_swap", "error": f"Hot-swap POST failed: {exc}", "adapters": adapters}


def _stop_managed_llama_cpp() -> None:
    """Stop only the managed LLM process. Web/API process is untouched."""
    global _managed_llama_process, _managed_llama_base_url, _managed_llama_signature
    proc = _managed_llama_process
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            try:
                proc.wait(timeout=8)
            except Exception:
                proc.kill()
        except Exception:
            pass
    _managed_llama_process = None
    _managed_llama_base_url = ""
    _managed_llama_signature = ""


def soft_recycle_llm_backend(config: dict[str, Any], base_url: str) -> dict[str, Any]:
    """
    Soft-recycle: stop and restart only the managed LLM process.
    The Mørkyn web frontend/backend keep running; the user waits for LLM ready.
    """
    model_path = str(config.get("gguf_model_path") or "").strip()
    lora_path = str(config.get("lora_path") or "").strip()
    wanted = _managed_llama_config_signature(config)
    _set_llm_runtime(
        phase="switching",
        method="soft_recycle",
        message="Recycling LLM process for new base model / LoRA…",
        detail="Web UI stays online. Turns wait until the local model is ready.",
        signature=wanted,
        lora_path=lora_path,
        base_model=model_path,
        error="",
    )
    if _managed_process_running(base_url):
        _stop_managed_llama_cpp()
        # Brief pause so the port is released before rebind.
        time.sleep(0.6)
    result = _start_managed_llama_cpp(config, base_url, force_new=True)
    if result.get("error"):
        _set_llm_runtime(
            phase="error",
            method="soft_recycle",
            message="LLM recycle failed.",
            error=str(result.get("error") or "unknown"),
            signature="",
            lora_path=lora_path,
            base_model=model_path,
        )
        return result
    models_url = f"{base_url.rstrip('/')}/v1/models"
    payload, wait_error = _wait_for_models(
        models_url,
        _managed_llama_process,
        _env_int("AI_RPG_LLM_STARTUP_TIMEOUT", 180),
    )
    if payload is None:
        _set_llm_runtime(
            phase="error",
            method="soft_recycle",
            message="LLM did not become ready after recycle.",
            error=wait_error,
            signature="",
            lora_path=lora_path,
            base_model=model_path,
        )
        result["error"] = wait_error
        result["ok"] = False
        return result
    _set_llm_runtime(
        phase="ready",
        method="soft_recycle",
        message=result.get("message") or "LLM ready after soft recycle.",
        detail="Adapter/base loaded. Website never stopped.",
        signature=wanted,
        lora_path=lora_path,
        base_model=model_path,
        error="",
    )
    result["ok"] = True
    result["method"] = "soft_recycle"
    result["runtime"] = get_llm_runtime()
    return result


def ensure_llm_adapter_ready(config: dict[str, Any]) -> dict[str, Any]:
    """
    Make sure the running LLM matches config's base + LoRA.
    Order: already ready → native hot-swap → soft-recycle managed process.
    Never restarts the FastAPI/web process.
    """
    global _managed_llama_signature

    provider = _normalize_provider(config.get("provider"))
    if provider != "llama_cpp":
        _set_llm_runtime(
            phase="ready",
            method="none",
            message=f"Provider {provider} — no GGUF LoRA process to manage.",
            error="",
        )
        return {"ok": True, "method": "none", "provider": provider, "runtime": get_llm_runtime()}

    base_url = str(config.get("llama_cpp_base_url") or "http://localhost:8080").rstrip("/")
    wanted = _managed_llama_config_signature(config)
    lora_path = str(config.get("lora_path") or "").strip()
    scale = 1.0
    try:
        scale = float(config.get("lora_scale") if config.get("lora_scale") is not None else 1.0)
    except (TypeError, ValueError):
        scale = 1.0

    # Already on the right signature with our managed process.
    if _managed_process_running(base_url) and _managed_llama_signature == wanted:
        _set_llm_runtime(
            phase="ready",
            method="already_ready",
            message="LLM already running with the requested base/LoRA.",
            signature=wanted,
            lora_path=lora_path,
            base_model=str(config.get("gguf_model_path") or ""),
            error="",
        )
        return {"ok": True, "method": "already_ready", "runtime": get_llm_runtime()}

    # Same base model already up: try hot-swap first (native llama-server multi-LoRA).
    models_alive = False
    try:
        _read_models_url(f"{base_url}/v1/models", timeout=2)
        models_alive = True
    except Exception:
        models_alive = False

    if models_alive:
        hot = try_hot_swap_llm_lora(base_url, lora_path=lora_path, scale=scale)
        if hot.get("ok"):
            # Hot-swap only changes adapter scales; track signature if we own process or trust external.
            if _managed_process_running(base_url) or not _managed_llama_process:
                _managed_llama_signature = wanted
            _set_llm_runtime(
                phase="ready",
                method="hot_swap",
                message=str(hot.get("message") or "Hot-swapped LLM LoRA."),
                signature=wanted,
                lora_path=lora_path,
                base_model=str(config.get("gguf_model_path") or ""),
                error="",
            )
            return {**hot, "runtime": get_llm_runtime()}

    # Soft-recycle managed LLM only (or start fresh).
    return soft_recycle_llm_backend(config, base_url)


def _start_managed_llama_cpp(
    config: dict[str, Any],
    base_url: str,
    *,
    force_new: bool = False,
) -> dict[str, Any]:
    global _managed_llama_base_url, _managed_llama_logs, _managed_llama_process, _managed_llama_signature

    model_path = str(config.get("gguf_model_path") or "").strip()
    if not model_path:
        return {"started": False, "managed": False, "error": "No GGUF model path is saved. Select a GGUF model file, save the model settings, then test again."}
    if not Path(model_path).is_file():
        return {"started": False, "managed": False, "error": f"Saved GGUF model file was not found: {model_path}"}

    lora_path = str(config.get("lora_path") or "").strip()
    if lora_path and not Path(lora_path).is_file():
        return {
            "started": False,
            "managed": False,
            "error": f"LLM LoRA adapter file was not found: {lora_path}",
        }

    wanted = _managed_llama_config_signature(config)
    if not force_new and _managed_process_running(base_url):
        if _managed_llama_signature == wanted or (not _managed_llama_signature and not lora_path):
            _set_llm_runtime(
                phase="ready",
                method="already_ready",
                message="Managed llama.cpp already running.",
                signature=_managed_llama_signature or wanted,
                lora_path=lora_path,
                base_model=model_path,
                error="",
            )
            return {
                "started": False,
                "managed": True,
                "message": "Managed llama.cpp server is already starting or running.",
                "logs": _managed_llama_logs,
                "signature": _managed_llama_signature or wanted,
            }
        # Theme/base LoRA changed — soft-recycle LLM only (web stays up).
        return soft_recycle_llm_backend(config, base_url)

    _set_llm_runtime(
        phase="starting",
        method="soft_recycle" if force_new else "none",
        message="Starting managed LLM process…",
        detail="Web UI stays online.",
        signature=wanted,
        lora_path=lora_path,
        base_model=model_path,
        error="",
    )

    host, port = _llama_cpp_host_port(base_url)
    context_tokens = context_window_tokens(config)
    gpu_layers = _llama_cpp_gpu_layers()
    flash_attention = os.getenv("AI_RPG_LLAMA_CPP_FLASH_ATTN", "True")
    log_mode = os.getenv("AI_RPG_LLM_LOG_MODE", "quiet").strip().lower()
    stdout_handle = None
    stderr_handle = None
    stdout_path = ""
    stderr_path = ""
    if log_mode != "console":
        log_dir = Path(tempfile.gettempdir()) / "ai-rpg-logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        stdout_path = str(log_dir / f"llama-ui-{stamp}.out.log")
        stderr_path = str(log_dir / f"llama-ui-{stamp}.err.log")
        stdout_handle = open(stdout_path, "a", encoding="utf-8")
        stderr_handle = open(stderr_path, "a", encoding="utf-8")

    from app.launcher import module_command

    # The packaged exe runs the module itself; `Morkyn.exe -m ...` would open a
    # second Mørkyn (the same fault as the speech install, 2026-10-22).
    args = [
        *module_command("llama_cpp.server"),
        "--model",
        model_path,
        "--model_alias",
        "ai-rpg-local",
        "--host",
        host,
        "--port",
        str(port),
        "--n_ctx",
        str(context_tokens),
        "--n_gpu_layers",
        str(gpu_layers),
        "--flash_attn",
        flash_attention,
        "--verbose",
        "False",
    ]
    # llama-cpp-python server: single LoRA adapter (GGUF LoRA from convert_lora_to_gguf / GGUF-my-LoRA).
    # Multi-theme: soft-recycle with a different --lora_path, or use native llama-server + hot-swap.
    if lora_path:
        args.extend(["--lora_path", lora_path])
    try:
        _managed_llama_process = subprocess.Popen(args, stdout=stdout_handle or subprocess.DEVNULL, stderr=stderr_handle or subprocess.DEVNULL)
    except Exception as exc:
        if stdout_handle:
            stdout_handle.close()
        if stderr_handle:
            stderr_handle.close()
        _set_llm_runtime(phase="error", message="Could not start LLM.", error=str(exc))
        return {"started": False, "managed": False, "error": f"Could not start llama.cpp server: {exc}"}

    if stdout_handle:
        stdout_handle.close()
    if stderr_handle:
        stderr_handle.close()
    _managed_llama_base_url = base_url
    _managed_llama_signature = wanted
    _managed_llama_logs = {"stdout": stdout_path, "stderr": stderr_path}
    lora_note = f" + LoRA {Path(lora_path).name}" if lora_path else ""
    return {
        "started": True,
        "managed": True,
        "message": f"Started managed llama.cpp server from saved GGUF model path{lora_note}.",
        "pid": _managed_llama_process.pid,
        "logs": _managed_llama_logs,
        "signature": wanted,
        "lora_path": lora_path,
        "web_unaffected": True,
    }


def _wait_for_models(url: str, process: subprocess.Popen | None, timeout_seconds: int) -> tuple[dict[str, Any] | None, str]:
    deadline = time.monotonic() + max(1, timeout_seconds)
    last_error = ""
    while time.monotonic() < deadline:
        if process is not None and process.poll() is not None:
            tails = _managed_log_tail()
            detail = tails.get("stderr_tail") or tails.get("stdout_tail")
            suffix = f" Log tail: {detail}" if detail else ""
            return None, f"Managed llama.cpp server stopped before it became ready.{suffix}"
        try:
            return _read_models_url(url, timeout=2), ""
        except Exception as exc:
            last_error = str(exc)
            time.sleep(1)
    return None, f"Timed out waiting {timeout_seconds}s for llama.cpp server readiness at {url}. Last error: {last_error}"


def _ensure_llama_cpp_ready_for_generation(config: dict[str, Any], base_url: str) -> None:
    """
    Ensure the LLM process matches this config's base + LoRA.
    Prefer hot-swap; otherwise soft-recycle only the LLM (website stays up).
    """
    ensure = ensure_llm_adapter_ready(config)
    if ensure.get("ok") is False and ensure.get("error"):
        raise LlmError(str(ensure.get("error")))
    if ensure.get("method") in {"hot_swap", "already_ready", "none"}:
        # Confirm /v1/models still answers
        try:
            _read_models_url(f"{base_url.rstrip('/')}/v1/models", timeout=4)
            return
        except Exception:
            pass
    # Soft-recycle path already waited, but double-check if process just started without wait.
    if ensure.get("method") == "soft_recycle" and ensure.get("ok"):
        return
    models_url = f"{base_url.rstrip('/')}/v1/models"
    if _managed_process_running(base_url.rstrip("/")):
        payload, wait_error = _wait_for_models(
            models_url,
            _managed_llama_process,
            _env_int("AI_RPG_LLM_STARTUP_TIMEOUT", 180),
        )
        if payload is None:
            raise LlmError(wait_error)
        _set_llm_runtime(
            phase="ready",
            method=str(ensure.get("method") or "soft_recycle"),
            message="LLM ready.",
            signature=_managed_llama_signature,
            error="",
        )
        return
    # Cold start
    start_result = _start_managed_llama_cpp(config, base_url.rstrip("/"))
    if not (start_result.get("started") or start_result.get("managed")):
        raise LlmError(str(start_result.get("error") or "Could not start managed llama.cpp server."))
    payload, wait_error = _wait_for_models(
        models_url,
        _managed_llama_process,
        _env_int("AI_RPG_LLM_STARTUP_TIMEOUT", 180),
    )
    if payload is None:
        _set_llm_runtime(phase="error", error=wait_error, message="LLM failed to start.")
        raise LlmError(wait_error)
    _set_llm_runtime(
        phase="ready",
        method="soft_recycle",
        message=str(start_result.get("message") or "LLM ready."),
        signature=_managed_llama_signature,
        lora_path=str(config.get("lora_path") or ""),
        base_model=str(config.get("gguf_model_path") or ""),
        error="",
    )


def _urlopen_json(req: urllib.request.Request, timeout: int) -> dict[str, Any]:
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return payload if isinstance(payload, dict) else {}


def _read_models_url_auth(url: str, api_key: str = "", timeout: int = 8) -> dict[str, Any]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    req = urllib.request.Request(url, headers=headers, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as response:
        payload = json.loads(response.read().decode("utf-8"))
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list):
        return {"data": payload}
    return {"data": []}


def test_model_connection() -> dict[str, Any]:
    config = get_model_config()
    provider = _normalize_provider(config.get("provider") or "llama_cpp")
    base_url = ""
    url = ""
    try:
        if provider == "llama_cpp":
            base_url = str(config.get("llama_cpp_base_url") or "http://localhost:8080").rstrip("/")
            url = f"{base_url}/v1/models"
        elif provider == "openai":
            base_url = str(config.get("api_base_url") or "https://api.x.ai/v1").rstrip("/")
            url = _join_openai_v1(base_url, "/models")
            api_key = resolve_api_key(config)
            if not api_key and not api_address_is_local(base_url):
                return {
                    "ok": False,
                    "provider": provider,
                    "url": url,
                    "error": "No API key set. Use XAI_API_KEY / OPENAI_API_KEY / AI_RPG_API_KEY or LLM Settings.",
                    "config": public_model_config(config),
                    "managed_start": None,
                }
            try:
                payload = _read_models_url_auth(url, api_key=api_key, timeout=10)
            except Exception as exc:
                # Some gateways only expose chat; treat key+base as ok if models list fails with 404.
                err = str(exc)
                if "404" in err:
                    return {
                        "ok": True,
                        "provider": provider,
                        "url": url,
                        "models": [str(config.get("api_model") or "configured-model")],
                        "config": public_model_config(config),
                        "managed_start": None,
                        "note": "Models list unavailable; using configured api_model.",
                    }
                return {
                    "ok": False,
                    "provider": provider,
                    "url": url,
                    "error": err,
                    "config": public_model_config(config),
                    "managed_start": None,
                }
            return _model_status_payload(provider, url, payload, config)
        else:
            from app.mle import status as mle_status

            report = mle_status(str(config.get("mle_model") or ""))
            return {
                "ok": bool(report.get("ok")),
                "provider": "mle",
                "url": "",
                "error": "" if report.get("ok") else str(report.get("detail") or "MLE has no model loaded."),
                "config": public_model_config(config),
                "managed_start": None,
            }

        try:
            payload = _read_models_url(url, timeout=5)
        except Exception as exc:
            start_result: dict[str, Any] | None = None
            if provider == "llama_cpp" and _is_connection_refused_error(exc):
                start_result = _start_managed_llama_cpp(config, base_url)
                if start_result.get("started") or start_result.get("managed"):
                    payload, wait_error = _wait_for_models(url, _managed_llama_process, _env_int("AI_RPG_LLM_STARTUP_TIMEOUT", 180))
                    if payload is not None:
                        return _model_status_payload(provider, url, payload, config, start_result)
                    return {
                        "ok": False,
                        "provider": provider,
                        "url": url,
                        "error": wait_error,
                        "config": public_model_config(config),
                        "managed_start": start_result,
                    }
            provider_name = "llama.cpp" if provider == "llama_cpp" else "MLE"
            error = _connection_refused_message(provider_name, url) if _is_connection_refused_error(exc) else str(exc)
            if start_result and start_result.get("error"):
                error = f"{error}. {start_result['error']}"
            return {
                "ok": False,
                "provider": provider,
                "url": url,
                "error": error,
                "config": public_model_config(config),
                "managed_start": start_result,
            }

        return _model_status_payload(provider, url, payload, config)
    except Exception as exc:
        return {
            "ok": False,
            "provider": provider,
            "url": url or base_url,
            "error": f"Model status check failed: {exc}",
            "config": public_model_config(config),
            "managed_start": None,
        }


def _model_status_payload(provider: str, url: str, payload: dict[str, Any], config: dict[str, Any], managed_start: dict[str, Any] | None = None) -> dict[str, Any]:

    if not isinstance(payload, dict):
        payload = {"data": payload if isinstance(payload, list) else []}
    models = payload.get("data") or payload.get("models") or []
    if not isinstance(models, list):
        models = []
    model_names = []
    for model in models[:8]:
        if isinstance(model, dict):
            model_names.append(str(model.get("id") or model.get("name") or model.get("model") or "unknown"))
        else:
            model_names.append(str(model))
    return {
        "ok": True,
        "provider": provider,
        "url": url,
        "models": model_names,
        "config": public_model_config(config),
        "managed_start": managed_start,
    }


# Field kinds that may see idea-bank sparks: the ones answered in sentences.
SPARK_FIELD_KINDS = frozenset({"prose", "list_custom", "list_struct", "abilities"})


def _setup_randomizer_return_fields(group: str, current_setup: dict[str, Any], text_mode: bool = False) -> list[str]:
    locked_fields = set(current_setup.get("_locked_fields") or [])
    if text_mode:
        return [group.split(":", 1)[1]]
    if group.startswith("field:"):
        # A direct per-field button is an explicit request: the client already
        # decided to override the section lock, so the lock must not empty the
        # request here (an empty return used to send the UI straight to its
        # local fallback pool without a word).
        return [group.split(":", 1)[1]]
    elif group == "all":
        return_fields = SETUP_RANDOMIZER_ALL_FIELD_ORDER
    elif group == "special_abilities":
        # Critical: must be ONLY special_abilities. Defaulting to the character group
        # silently skips the ability quality gate and ships name=description junk from 8B models.
        return_fields = ["special_abilities"]
    elif group in SETUP_RANDOMIZER_FIELD_GROUPS:
        return_fields = SETUP_RANDOMIZER_FIELD_GROUPS[group]
    elif group in SETUP_RANDOMIZER_ALL_FIELD_ORDER or group in {
        "special_abilities",
        "custom_skills",
    }:
        # Single known field name (not a group key)
        return_fields = [group]
    else:
        # Unknown group — do NOT default to the entire character block (that was a real bug).
        return_fields = SETUP_RANDOMIZER_FIELD_GROUPS.get(group, [])
    # Parents before children: the group lists were hand-ordered and rolled the
    # name before the sex. The contract's depends_on decides now.
    return dependency_sorted([field for field in return_fields if field not in locked_fields])


def _world_supports_exotic_sex(current_setup: dict[str, Any]) -> bool:
    """True when races/style clearly support constructs, spirits, shapeshifters, etc."""
    blob = " ".join(
        str(current_setup.get(key) or "")
        for key in (
            "world_races",
            "world_style",
            "custom_style",
            "race_ability_rules",
            "character_backstory",
            "tech_level",
        )
    ).lower()
    # Word-ish markers only — avoid substring traps like "ai" inside "isekai".
    if re.search(
        r"\b("
        r"constructs?|golems?|androids?|robots?|spirits?|undead|"
        r"shapeshift(?:er|ing)?s?|slimes?|elementals?|"
        r"homunculi|homunculus|dolls?|genderless|sexless|"
        r"machine(?:s|folk|race)?|synthetic|cyborgs?"
        r")\b",
        blob,
    ):
        return True
    if "varies by form" in blob or "fluid form" in blob:
        return True
    # Standalone AI as a people/body type, not the "ai" letters in isekai.
    if re.search(r"(?<![a-z])ai(?![a-z])", blob) or "a.i." in blob:
        return True
    return False


def _fallback_sex_value(field: str, current_setup: dict[str, Any]) -> str:
    """Prefer male/female (~80–90%) over blank/unsexed/exotic categories."""
    exotic_ok = _world_supports_exotic_sex(current_setup)
    if exotic_ok:
        weighted = [
            ("female", 38),
            ("male", 38),
            ("", 8),
            ("intersex", 6),
            ("sexless or constructed", 5),
            ("varies by form", 5),
        ]
    else:
        # Ordinary humanoid / human-leaning worlds: almost always male or female.
        weighted = [
            ("female", 44),
            ("male", 44),
            ("", 7),
            ("intersex", 3),
            ("sexless or constructed", 1),
            ("varies by form", 1),
        ]
    population = [value for value, weight in weighted for _ in range(max(1, int(weight)))]
    return random.choice(population)


# Single-token handles / nature-noun nicknames that belong in public_name, not player_name.
_PLAYER_NAME_NICKNAME_BLOCKLIST = frozenset(
    {
        "ash",
        "river",
        "patch",
        "vellum",
        "thorn",
        "spark",
        "shadow",
        "ghost",
        "fox",
        "wolf",
        "raven",
        "crow",
        "blade",
        "storm",
        "ember",
        "cinder",
        "northlight",
        "second bell",
        "wanderer",
        "stranger",
        "traveler",
        "traveller",
        "drifter",
        "nameless",
        "hero",
        "protagonist",
        "player",
        "mc",
    }
)


def _is_nickname_style_player_name(name: str) -> bool:
    """True for handles, epithets, compound shell-nicknames — not a real personal name."""
    raw = re.sub(r"\s+", " ", str(name or "").strip())
    if not raw:
        return True
    low = raw.lower()
    if low in _PLAYER_NAME_NICKNAME_BLOCKLIST:
        return True
    # "the Red", "of Kiln Street", title-style
    if re.match(r"^(the|of)\s+", low):
        return True
    # Quoted handles / code-like
    if raw.startswith('"') or raw.startswith("'") or re.fullmatch(r"[A-Za-z]{1,3}\d+", raw):
        return True
    # Compound shell nicknames: Ashwalker, Reedwick, Mossgate (nature+job/place stem)
    if re.fullmatch(
        r"[A-Za-z]+(?:walker|wick|well|bin|line|post|cut|mark|field|row|gate|path|coil|hook|rest|lane|drift|watch|keep)",
        raw,
        re.I,
    ):
        return True
    # Single evocative noun without a capital surname pattern (Patch, River) already blocked;
    # multi-word with only lowercase is not a proper name
    words = raw.split()
    if len(words) == 1 and len(words[0]) <= 4 and words[0].lower() in _PLAYER_NAME_NICKNAME_BLOCKLIST:
        return True
    return False


# Stock starter kits the 8B model welds into every isekai roll.
_STARTER_STOCK_MARKERS = (
    "rusted wrench",
    "copper coins",
    "worn satchel",
    "rain-slicked hoodie",
    "scuffed sneakers",
    "half-eaten bento",
    "faded id badge",
)


def _diversify_starter_equipment(value: Any) -> str:
    """
    Break the set-in-stone isekai pocket kit (wrench + copper coins + satchel + hoodie…).
    If the roll is a stock clone, replace with a random varied fallback.
    """
    raw = str(value or "").strip()
    if isinstance(value, list):
        raw = ", ".join(str(x).strip() for x in value if str(x or "").strip())
    # Flatten list-as-string junk
    low = raw.lower()
    stock_hits = sum(1 for m in _STARTER_STOCK_MARKERS if m in low)
    # Always-on coins + wrench is the worst clone
    if stock_hits >= 3 or ("wrench" in low and "copper" in low and "satchel" in low):
        try:
            from app.setup_composer import pick_starter_kit_seed

            return pick_starter_kit_seed(modern_arrival=True)[:500]
        except Exception:
            pool = list(SETUP_RANDOMIZER_FALLBACKS.get("starter_equipment") or [])
            random.shuffle(pool)
            for cand in pool:
                cl = str(cand).lower()
                if sum(1 for m in _STARTER_STOCK_MARKERS if m in cl) < 2:
                    return str(cand)[:500]
            return "cracked phone, house keys, light jacket, transit card, half-empty water bottle"
    # Soft-remove overused copper coins when the kit already has 4+ items
    parts = [p.strip() for p in re.split(r"[,;]+", raw) if p.strip()]
    if len(parts) >= 4:
        parts = [p for p in parts if not re.fullmatch(r"(a\s+)?(few\s+)?copper coins?", p, flags=re.I)]
    # Cap duplicate tool spam
    seen: set[str] = set()
    cleaned: list[str] = []
    for p in parts:
        key = re.sub(r"\s+", " ", p.lower())
        # Collapse wrench variants
        if "wrench" in key or "spanner" in key:
            key_stem = "wrench"
        elif "copper coin" in key:
            key_stem = "coins"
        else:
            key_stem = key
        if key_stem in seen:
            continue
        seen.add(key_stem)
        cleaned.append(p)
    return ", ".join(cleaned)[:500] if cleaned else raw[:500]


def _sanitize_player_name(value: Any, *, forbidden: str = "", setup: dict[str, Any] | None = None) -> str:
    """
    player_name = personal/legal name NPCs would put on a record.
    Nicknames, street handles, and epithets belong in player_public_name / player_title.

    A name that has to be replaced (a nickname, or a re-roll that came back
    unchanged) gets a name drawn for this world, sex and the recent games,
    not one off a fixed list: that list's "Miriam Shaw" was the character in
    two saves running (playtest #21, review).
    """
    name = re.sub(r"\s+", " ", str(value or "").strip())[:80]
    forbid = re.sub(r"\s+", " ", str(forbidden or "").strip()).lower()
    if name and not _is_nickname_style_player_name(name) and name.lower() != forbid:
        # Prefer Title Case for display (keep short particles if any)
        parts = []
        for w in name.split():
            if w.lower() in {"de", "del", "van", "von", "of", "da", "di"}:
                parts.append(w.lower())
            else:
                parts.append(w[:1].upper() + w[1:] if w else w)
        return " ".join(parts)[:80]
    drawn = _drawn_player_names({**(setup or {}), "player_name": str(forbidden or (setup or {}).get("player_name") or "")})
    for candidate in drawn:
        if candidate.strip().lower() != forbid and not _is_nickname_style_player_name(candidate):
            return candidate[:80]
    # Last resort only (the pools failed to load).
    pool = list(SETUP_RANDOMIZER_FALLBACKS.get("player_name") or ["Mara Ellison"])
    random.shuffle(pool)
    for candidate in pool:
        c = str(candidate).strip()
        if c.lower() != forbid and not _is_nickname_style_player_name(c):
            return c[:80]
    return "Mara Ellison"


_TECH_BY_GENRE: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    (("space", "star", "orbital", "galactic", "void", "salvage"), ("spacefaring salvage",)),
    (("cyber", "neon", "near future", "near-future", "corporate", "megacity", "modern", "urban", "contemporary"), ("near future",)),
    (("steam", "industrial", "noir", "gaslight", "clockwork", "iron front", "trench", "rail"), ("early industrial",)),
    (("wasteland", "apocalypse", "post-apocalyptic", "ruin"), ("early industrial", "near future")),
    (("bronze", "ancient", "tribal", "stone"), ("iron age",)),
    (("fantasy", "sword", "sect", "wuxia", "xianxia", "cultivation", "kingdom", "court", "gothic", "frontier", "medieval"), ("medieval", "iron age")),
)


def _fallback_tech_level(setup: dict[str, Any], intent: dict[str, Any] | None) -> str:
    """A tech level that fits the world's genre; the pool used to hand a frontier fantasy 'spacefaring salvage'."""
    blob = " ".join(
        str(x or "")
        for x in (
            setup.get("world_style"),
            (intent or {}).get("genre") if isinstance(intent, dict) else "",
            setup.get("custom_style"),
        )
    ).lower()
    for words, choices in _TECH_BY_GENRE:
        if any(word in blob for word in words):
            return random.choice(choices)
    current = str(setup.get("tech_level") or "").strip()
    return current or "medieval"


def _intent_is_progression(intent: dict[str, Any] | None) -> bool:
    pf = (intent or {}).get("power_fantasy") if isinstance(intent, dict) else None
    pf = pf if isinstance(pf, dict) else {}
    return str(pf.get("growth") or "").lower() == "compounding" or str(pf.get("start_power") or "").lower() in {"near_useless", "weak"}


def _fallback_progression_skills(setup: dict[str, Any]) -> str:
    """custom_skills for a progression idea when the model is down: name the seed, never 'do not seed skills'."""
    abilities = setup.get("special_abilities") if isinstance(setup.get("special_abilities"), list) else []
    seed = next((str(a.get("name") or "").strip() for a in abilities if isinstance(a, dict) and str(a.get("name") or "").strip()), "")
    lead = f"weak seed skill: {seed}" if seed else "one weak seed skill, named when it first shows"
    return _comma_separated_phrases(
        f"{lead}, rank F at the start, grows with practice, risk and training toward high ranks, "
        "breakthroughs at rank thresholds, more skills unlock through play"
    )


# Which fallback names read as which sex. The offline fallback picked from the
# whole pool, so a character with player_sex "male" came back "Nadia Voss".
FALLBACK_NAME_SEX = {
    "female": {
        "Mara Ellison", "Iris Vale", "Tamsin Reed", "Elena Croft", "Liora Dane",
        "Nadia Voss", "Helena Kade", "Miriam Shaw", "Celia Thorn", "Ava Mercer",
    },
    "male": {
        "Corvin Hale", "Kael Morin", "Jonas Pike", "Marcus Bell", "Tobias Wren",
        "Darius Cole", "Owen Graves", "Felix Rourke",
    },
}


def _drawn_player_names(setup: dict[str, Any] | None) -> list[str]:
    try:
        return [str(n) for n in (_player_name_options(setup).get("name_options") or []) if str(n).strip()]
    except Exception:
        return []


def draw_player_name(setup: dict[str, Any] | None) -> dict[str, Any]:
    """A fresh player name for this world and sex, never a recent game's (no model).

    The setup page's offline fallback asks for this instead of picking from
    its own fixed list.
    """
    setup = setup if isinstance(setup, dict) else {}
    options = _player_name_options(setup)
    names = [str(n) for n in options.get("name_options") or [] if str(n).strip()]
    current = str(setup.get("player_name") or "").strip().lower()
    name = next((n for n in names if n.lower() != current and not _is_nickname_style_player_name(n)), "")
    return {"name": name, "options": names}


def _fallback_names_for_sex(sex: str) -> list[str]:
    """The pool narrowed to names that read as ``sex``; the whole pool when sex is open."""
    pool = list(SETUP_RANDOMIZER_FALLBACKS.get("player_name") or [])
    key = str(sex or "").strip().lower()
    if key not in FALLBACK_NAME_SEX:
        return pool
    other = set().union(*(names for k, names in FALLBACK_NAME_SEX.items() if k != key))
    return [name for name in pool if name not in other] or pool


def _fallback_setup_value(field: str, current_setup: dict[str, Any]) -> Any:
    if field in PREVIOUS_LIFE_IDENTITY_FIELDS and not _setup_has_former_life_identity(current_setup):
        return ""
    if field in OPTIONAL_IDENTITY_FIELDS:
        chance = _optional_identity_fill_chance(field, current_setup)
        if random.random() > chance:
            return ""
    if field in ("player_sex", "previous_life_sex"):
        return _fallback_sex_value(field, current_setup)
    if field in SETUP_RANDOMIZER_BOOLEAN_FALLBACKS:
        return random.choice(SETUP_RANDOMIZER_BOOLEAN_FALLBACKS[field])
    if field == "special_abilities":
        return _fallback_special_abilities(current_setup)
    if field == "starter_gear":
        return _fallback_starter_gear(current_setup)
    if field == "player_name":
        forbid = str(current_setup.get("player_name") or "")
        values = list(_player_name_options(current_setup).get("name_options") or [])
        if not values:
            values = _fallback_names_for_sex(str(current_setup.get("player_sex") or ""))
            random.shuffle(values)
        for value in values:
            cleaned = _sanitize_player_name(value, forbidden=forbid)
            if cleaned.lower() != forbid.strip().lower():
                return cleaned
        return _sanitize_player_name("", forbidden=forbid, setup=current_setup)
    if field == "start_location":
        # SETUP_RANDOMIZER_FALLBACKS["start_location"] is one flat fantasy-leaning
        # list, so the LLM-unavailable path handed a space opera "Mosswake Gate"
        # or "Sect Outer Court Gate". Draw from this world's own theme bank
        # instead -- the same picker the normal path uses.
        try:
            from app.setup_composer import pick_isekai_arrival_location

            return pick_isekai_arrival_location(
                world_style=str(current_setup.get("world_style") or ""),
                genre=str(current_setup.get("world_style") or ""),
                idea=str(current_setup.get("custom_style") or ""),
                session_theme=(
                    current_setup.get("session_theme")
                    if isinstance(current_setup.get("session_theme"), dict)
                    else None
                ),
            )
        except Exception:
            pass
    values = SETUP_RANDOMIZER_FALLBACKS.get(field)
    if values:
        value = random.choice(values)
        if field == "custom_skills":
            return _comma_separated_phrases(value)
        return value
    return current_setup.get(field)


# Starting letters common across naming cultures; rare ones (Q, X, Z, U, Y, I)
# would push the model toward invented-sounding names.
_NAME_INITIALS = "ABCDEFGHJKLMNOPRSTW"


def _name_initials_hint(rng: random.Random | None = None) -> dict[str, str]:
    """
    A random starting letter for the given and the family name.

    Shown instead of example names: a 7B/8B pastes examples, and unsteered it
    returns its house names (four Qwen3 8B rolls in a row ended in "Voss").
    """
    rng = rng or random
    given = rng.choice(_NAME_INITIALS)
    family = rng.choice(_NAME_INITIALS.replace(given, "") or _NAME_INITIALS)
    return {
        "given_name_starts_with": given,
        "family_name_starts_with": family,
        "rule": "Start the given name with given_name_starts_with and any family name with family_name_starts_with, unless a locked or former-world name says otherwise.",
    }


def _ability_fingerprint(ability: dict[str, Any] | None) -> str:
    if not isinstance(ability, dict):
        return ""
    name = str(ability.get("name") or "").strip().lower()
    desc = str(ability.get("description") or "").strip().lower()
    return f"{name}||{desc}"


# Near-duplicate ability cross-check (batch + vs existing).
ABILITY_DEDUPE_MAX_ROUNDS = 4
ABILITY_NEAR_DUP_THRESHOLD = 0.45

# Fiction synonym clusters (shared cluster ⇒ near-dup signal).
_ABILITY_NAME_SYNONYM_CLUSTERS: tuple[frozenset[str], ...] = (
    frozenset({"veil", "shroud", "cloak", "mantle", "curtain", "cover", "mask"}),
    frozenset({"echo", "mimic", "copy", "recall", "resound", "reverberate"}),
    frozenset({"ward", "barrier", "shield", "aegis", "bulwark", "guard"}),
    frozenset({"bolt", "blast", "strike", "slash", "shot", "lance"}),
    frozenset({"whisper", "murmur", "listen", "hear", "eavesdrop"}),
    frozenset({"mend", "heal", "salve", "knit", "restore"}),
    frozenset({"summon", "call", "conjure", "manifest", "spawn"}),
    frozenset({"boost", "enhance", "overclock", "empower", "amplify", "synergy"}),
)

_ABILITY_STOPWORDS = frozenset(
    """
    a an the and or but if to of in on at by for with from as is are was were be been being
    you your yours they their them he she it its this that these those can may might will
    would should could into onto over under after before while when where which who whom
    not no nor only just also more most less least very into across through during
    ability power skill effect use used using once per day hour scene rest week rank
    level xp small brief briefly minor slightly short long temporary
    """.split()
)

# Coarse mechanical lanes — shared lane + high token overlap ⇒ near-duplicate.
_ABILITY_EFFECT_LANES: dict[str, tuple[str, ...]] = {
    "summon": ("summon", "construct", "create a", "spawn", "call forth", "manifest a creature"),
    "shield": ("shield", "barrier", "deflect", "block attack", "ward", "aegis", "protect"),
    "heal": ("heal", "mend", "restore health", "regenerat", "salve", "cure wound"),
    "sense": ("sense", "detect", "perceive", "read emotion", "read intent", "scry", "hear whisper"),
    "distract": ("distract", "mimic", "echo sound", "noise", "disrupt focus", "feint"),
    "stealth": ("veil", "obscure", "hide", "invisible", "cloak", "shadow", "silent"),
    "time": ("time", "chrono", "rewind", "duplicate of yourself", "past action", "echo of yourself"),
    "buff": ("boost", "enhance", "synergy", "overclock", "empower", "amplify", "strengthen"),
    "strike": ("strike", "slash", "blast", "damage", "kill", "sever", "impale", "burn"),
    "control": ("control", "bind", "root", "stun", "paralyze", "dominate", "charm", "fear"),
    "craft": ("craft", "repair", "forge", "tool", "build", "solder", "stitch"),
    "social": ("persuade", "lie", "bargain", "intimidate", "face", "reputation", "rumor"),
}


def _ability_content_tokens(ability: dict[str, Any] | None) -> set[str]:
    if not isinstance(ability, dict):
        return set()
    blob = " ".join(
        [
            str(ability.get("name") or ""),
            str(ability.get("description") or ""),
            str(ability.get("power_type") or ""),
        ]
    ).lower()
    words = re.findall(r"[a-z][a-z0-9'-]{2,}", blob)
    return {w for w in words if w not in _ABILITY_STOPWORDS and len(w) > 2}


def _ability_effect_lanes(ability: dict[str, Any] | None) -> set[str]:
    if not isinstance(ability, dict):
        return set()
    blob = f"{ability.get('name') or ''} {ability.get('description') or ''}".lower()
    hits: set[str] = set()
    for lane, markers in _ABILITY_EFFECT_LANES.items():
        if any(m in blob for m in markers):
            hits.add(lane)
    return hits


def _ability_synonym_cluster_hits(text: str) -> set[int]:
    words = set(re.findall(r"[a-z][a-z0-9'-]{2,}", (text or "").lower()))
    hits: set[int] = set()
    for idx, cluster in enumerate(_ABILITY_NAME_SYNONYM_CLUSTERS):
        if words & cluster:
            hits.add(idx)
    return hits


def ability_similarity_score(a: dict[str, Any] | None, b: dict[str, Any] | None) -> float:
    """0..1 similarity. High means near-duplicate fiction/mechanics."""
    if not isinstance(a, dict) or not isinstance(b, dict):
        return 0.0
    na = re.sub(r"\s+", " ", str(a.get("name") or "").strip().lower())
    nb = re.sub(r"\s+", " ", str(b.get("name") or "").strip().lower())
    if not na or not nb:
        return 0.0
    if na == nb:
        return 1.0
    # Substring / shared multiword name stem
    if na in nb or nb in na:
        name_score = 0.92
    else:
        ta = set(na.replace("-", " ").split())
        tb = set(nb.replace("-", " ").split())
        if ta and tb:
            name_score = len(ta & tb) / max(1, len(ta | tb))
        else:
            name_score = 0.0
        # Soft stem: first token match (Veil of X / Veil of Y)
        if ta and tb and next(iter(sorted(ta))) == next(iter(sorted(tb))):
            name_score = max(name_score, 0.55)
        # Synonym clusters in names (Veil vs Shroud)
        ca = _ability_synonym_cluster_hits(na)
        cb = _ability_synonym_cluster_hits(nb)
        if ca and cb and ca & cb:
            name_score = max(name_score, 0.72)

    da = re.sub(r"\s+", " ", str(a.get("description") or "").strip().lower())[:400]
    db = re.sub(r"\s+", " ", str(b.get("description") or "").strip().lower())[:400]
    if da and db and da == db:
        return 1.0
    if da and db and (da[:60] == db[:60] and len(da) > 40):
        desc_prefix = 0.85
    else:
        desc_prefix = 0.0

    tok_a = _ability_content_tokens(a)
    tok_b = _ability_content_tokens(b)
    if tok_a and tok_b:
        jacc = len(tok_a & tok_b) / max(1, len(tok_a | tok_b))
    else:
        jacc = 0.0

    # Expand jaccard with synonym clusters present in full text
    full_a = f"{na} {da}"
    full_b = f"{nb} {db}"
    syn_a = _ability_synonym_cluster_hits(full_a)
    syn_b = _ability_synonym_cluster_hits(full_b)
    syn_overlap = 0.0
    if syn_a and syn_b:
        syn_overlap = len(syn_a & syn_b) / max(1, len(syn_a | syn_b))

    lanes_a = _ability_effect_lanes(a)
    lanes_b = _ability_effect_lanes(b)
    if lanes_a and lanes_b:
        lane_overlap = len(lanes_a & lanes_b) / max(1, len(lanes_a | lanes_b))
    else:
        lane_overlap = 0.0

    # Weighted blend
    score = (
        0.30 * name_score
        + 0.24 * jacc
        + 0.24 * lane_overlap
        + 0.12 * syn_overlap
        + 0.10 * desc_prefix
    )
    # Shared stealth/shield/etc + overlapping fiction words
    shared_lanes = lanes_a & lanes_b
    if shared_lanes and (jacc >= 0.18 or syn_overlap >= 0.34 or name_score >= 0.5):
        score = max(score, 0.50)
    # Same lanes exactly
    if lanes_a and lanes_a == lanes_b and (jacc >= 0.2 or syn_overlap >= 0.3):
        score = max(score, 0.58)
    if name_score >= 0.7 and (jacc >= 0.18 or syn_overlap >= 0.3):
        score = max(score, 0.62)
    # Synonym names in same mechanical story (veil/shroud hide/obscure)
    if syn_overlap >= 0.5 and (lane_overlap >= 0.34 or jacc >= 0.15):
        score = max(score, 0.56)
    return round(min(1.0, score), 3)


def find_near_duplicate_pairs(
    abilities: list[Any],
    *,
    existing: list[Any] | None = None,
    threshold: float = ABILITY_NEAR_DUP_THRESHOLD,
) -> list[dict[str, Any]]:
    """Return near-dup pairs: {i, j, score, weaker_index, stronger_index, against_existing?}."""
    items = [a for a in abilities if isinstance(a, dict)]
    pairs: list[dict[str, Any]] = []
    for i in range(len(items)):
        for j in range(i + 1, len(items)):
            sc = ability_similarity_score(items[i], items[j])
            if sc >= threshold:
                weaker = pick_weaker_ability_index(items, i, j)
                stronger = j if weaker == i else i
                pairs.append(
                    {
                        "i": i,
                        "j": j,
                        "score": sc,
                        "weaker_index": weaker,
                        "stronger_index": stronger,
                        "against_existing": False,
                        "names": [
                            str(items[i].get("name") or ""),
                            str(items[j].get("name") or ""),
                        ],
                    }
                )
    # Also vs existing form abilities
    for ei, ex in enumerate(existing or []):
        if not isinstance(ex, dict):
            continue
        for i, ab in enumerate(items):
            sc = ability_similarity_score(ab, ex)
            if sc >= threshold:
                pairs.append(
                    {
                        "i": i,
                        "j": None,
                        "existing_index": ei,
                        "score": sc,
                        "weaker_index": i,  # always rework the new one
                        "stronger_index": None,
                        "against_existing": True,
                        "names": [str(ab.get("name") or ""), str(ex.get("name") or "")],
                    }
                )
    # Highest similarity first
    pairs.sort(key=lambda p: float(p.get("score") or 0), reverse=True)
    return pairs


def pick_weaker_ability_index(items: list[dict[str, Any]], i: int, j: int) -> int:
    """Prefer reworking the thinner / milder / lower-quality entry."""
    a, b = items[i], items[j]
    ra = evaluate_ability_quality(a, require_strong_math=False, one_skillish=False)
    rb = evaluate_ability_quality(b, require_strong_math=False, one_skillish=False)
    sa, sb = int(ra.get("score") or 0), int(rb.get("score") or 0)
    if sa != sb:
        return i if sa < sb else j
    la = len(str(a.get("description") or ""))
    lb = len(str(b.get("description") or ""))
    if la != lb:
        return i if la < lb else j
    # Mild utility loses to a more distinct combat fantasy when scores tie
    strength_rank = {"mild": 0, "moderate": 1, "strong": 2}
    sta = strength_rank.get(estimate_ability_opening_strength(a), 1)
    stb = strength_rank.get(estimate_ability_opening_strength(b), 1)
    if sta != stb:
        return i if sta < stb else j
    return j  # default: rework the later card


def _abilities_match_existing(new_list: list[Any], existing: list[Any]) -> bool:
    """True if the new roll is effectively the same set as what the player already has."""
    if not isinstance(new_list, list) or not isinstance(existing, list):
        return False
    if not existing or not new_list:
        return False
    new_fps = {_ability_fingerprint(a) for a in new_list if isinstance(a, dict) and _ability_fingerprint(a)}
    old_fps = {_ability_fingerprint(a) for a in existing if isinstance(a, dict) and _ability_fingerprint(a)}
    if not new_fps or not old_fps:
        return False
    # Same single ability, or full set overlap
    if len(new_fps) == 1 and len(old_fps) == 1 and new_fps == old_fps:
        return True
    return new_fps == old_fps


def _ability_count_bounds(field_context: dict[str, Any]) -> tuple[int, int]:
    """Shared 1–4 ability count range for Simple + Advanced randomize."""
    try:
        count_min = int(field_context.get("count_min") if field_context.get("count_min") is not None else 1)
    except (TypeError, ValueError):
        count_min = 1
    try:
        count_max = int(field_context.get("count_max") if field_context.get("count_max") is not None else 4)
    except (TypeError, ValueError):
        count_max = 4
    count_min = max(1, min(4, count_min))
    count_max = max(1, min(4, count_max))
    if count_min > count_max:
        count_min, count_max = count_max, count_min
    return count_min, count_max


def _roll_ability_count(field_context: dict[str, Any], *, one_skillish: bool = False) -> int:
    """
    Ability slot count for this randomize.

    - Quantity locked → fixed slot count (existing cards or min).
    - Otherwise pure RNG: uniform random integer in [count_min, count_max].
    - If the client already rolled (`count_rolled` + `requested_count`/`target_count`), honor that roll.
    """
    _ = one_skillish  # kept for call-site compat; count is no longer biased by OP-MC intent
    quantity_locked = bool(field_context.get("quantity_locked"))
    count_min, count_max = _ability_count_bounds(field_context)
    try:
        requested_count = max(
            0,
            min(
                4,
                int(
                    field_context.get("target_count")
                    if field_context.get("target_count") is not None
                    else field_context.get("requested_count")
                    if field_context.get("requested_count") is not None
                    else 0
                ),
            ),
        )
    except (TypeError, ValueError):
        requested_count = 0

    if quantity_locked:
        if requested_count:
            return max(1, min(4, requested_count))
        try:
            existing = max(0, min(4, int(field_context.get("existing_count") or 0)))
        except (TypeError, ValueError):
            existing = 0
        if existing:
            return max(1, existing)
        return count_min

    # Client already rolled once for this request — do not re-roll.
    if field_context.get("count_rolled") and requested_count:
        return max(count_min, min(count_max, requested_count))

    # Pure RNG between the user's min and max (inclusive).
    return random.randint(count_min, count_max)


def _enforce_ability_count(
    abilities: list[Any] | None,
    target: int,
    *,
    current_setup: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Slice or pad the ability list to exactly `target` entries."""
    target = max(0, min(4, int(target or 0)))
    clean = [dict(a) for a in (abilities or []) if isinstance(a, dict)]
    if target <= 0:
        return []
    if len(clean) > target:
        return clean[:target]
    if len(clean) < target:
        # Pad from fallback seeds so the rolled count is honored even if the model shorted
        try:
            setup = dict(current_setup or {})
            fc = setup.get("_field_context") if isinstance(setup.get("_field_context"), dict) else {}
            fc = dict(fc)
            fc["target_count"] = target
            fc["requested_count"] = target
            fc["count_rolled"] = True
            fc["quantity_locked"] = True  # force exact fill from roll
            setup["_field_context"] = fc
            pad = _fallback_special_abilities(setup)
            names = {str(a.get("name") or "").lower() for a in clean}
            for ab in pad:
                if len(clean) >= target:
                    break
                if not isinstance(ab, dict):
                    continue
                n = str(ab.get("name") or "").lower()
                if n and n in names:
                    continue
                clean.append(dict(ab))
                names.add(n)
        except Exception:
            pass
        # Last resort: pad with a distinct seed-domain ability (never "Power (2)" / "Name 52")
        while len(clean) < target:
            try:
                pad_one = _local_remake_ability(
                    forbidden_names=names,
                    origin=str((current_setup or {}).get("special_ability_origin") or "both"),
                    world_style=str((current_setup or {}).get("world_style") or ""),
                    magic_level=str((current_setup or {}).get("magic_level") or ""),
                    race_magic_enabled=(current_setup or {}).get("race_magic_enabled"),
                )
                n = sanitize_ability_name(pad_one.get("name")) or "Quiet Craft"
                pad_one["name"] = n
                if n.lower() in names:
                    n = _unique_ability_display_name(n, names, salt=f"pad|{len(clean)}")
                    pad_one["name"] = n
                clean.append(pad_one)
                names.add(n.lower())
            except Exception:
                # Absolute last resort: word-only unique name, not a number
                extra = dict(clean[-1]) if clean else {"name": "Quiet Craft", "description": "A thin practical edge."}
                extra = dict(extra)
                extra["name"] = _unique_ability_display_name(
                    str(extra.get("name") or "Quiet Craft"),
                    names,
                    salt=f"pad_fallback|{len(clean)}",
                )
                clean.append(extra)
                names.add(str(extra.get("name") or "").lower())
                if len(clean) >= target:
                    break
    return clean[:target]


def _merge_starter_gear(generated: list[dict[str, Any]], current_setup: dict[str, Any] | None) -> list[dict[str, Any]]:
    """
    A rolled kit with the player's locked cards put back verbatim.

    A locked card wins by name, or by slot when it is one of the three required
    basics (the model rewrote FEET; the player had pinned their boots). The
    result goes through normalize_gear_list once more so slots stay unique and
    the kit's stat total stays under the start-power cap; nothing is re-rolled.
    """
    setup = current_setup if isinstance(current_setup, dict) else {}
    ctx = gear_context_from_setup(setup)
    existing = setup.get("starter_gear") if isinstance(setup.get("starter_gear"), list) else []
    kept: list[tuple[int, dict[str, Any]]] = []
    for index, card in enumerate(existing):
        if not isinstance(card, dict) or not card.get("keep"):
            continue
        # Verbatim where the player wrote something; a blank item_stats block is
        # still filled from the world (a form card always carries a stats key,
        # so no bonus is rolled onto a locked card).
        item = normalize_gear_item(card, context=ctx, roll_missing=True)
        if not item:
            continue
        item["keep"] = True
        kept.append((index, item))
    if not kept:
        return generated
    kept_names = {item["name"].lower() for _i, item in kept}
    kept_slots = {item["slot"] for _i, item in kept if item["required"] and item["slot"] in REQUIRED_GEAR_SLOTS}
    merged: list[dict[str, Any]] = [
        item
        for item in generated
        if isinstance(item, dict)
        and item.get("name", "").lower() not in kept_names
        and not (item.get("slot") in kept_slots and item.get("slot") in REQUIRED_GEAR_SLOTS)
    ]
    for index, item in kept:
        merged.insert(min(index, len(merged)), item)
    return normalize_gear_list(merged, context=ctx, roll_missing=False)


def _fallback_starter_gear(current_setup: dict[str, Any]) -> list[dict[str, Any]]:
    """
    The engine's kit when the model cannot answer: the three basics for this
    world plus two or three carried extras from the seed pool. Locked cards
    from the form are preserved.
    """
    setup = current_setup if isinstance(current_setup, dict) else {}
    ctx = gear_context_from_setup(setup)
    rng = random.Random()
    basics = required_gear_defaults(ctx, rng)
    modern_arrival = bool(ctx.get("isekai")) or "transmigrat" in str(ctx.get("backstory_mode") or "")
    world_blob = f"{ctx.get('tech_level', '')} {ctx.get('world_style', '')}".lower()
    modern_world = any(k in world_blob for k in ("modern", "near future", "near-future", "cyber", "urban", "contemporary", "sci-fi", "space", "industrial"))
    modern_markers = ("phone", "badge", "earbud", "keycard", "transit", "hoodie", "sneaker", "scrub", "lanyard", "wallet", "flashlight", "duct tape", "bus pass", "umbrella")
    extras: list[dict[str, Any]] = []
    try:
        from app.setup_composer import pick_starter_kit_seed

        # The seed pool mixes modern pocket kits with local ones; a medieval
        # native does not carry earbuds. Draw until the kit fits the world.
        for _draw in range(8):
            seed_kit = pick_starter_kit_seed(modern_arrival=modern_arrival)
            if not (modern_arrival or modern_world) and any(m in seed_kit.lower() for m in modern_markers):
                continue
            extras = [
                entry
                for entry in gear_from_legacy_text(seed_kit)
                if slot_for_name(str(entry.get("name") or "")) not in REQUIRED_GEAR_SLOTS
            ][:3]
            break
    except Exception:
        extras = []
    items = normalize_gear_list(basics + extras, context=ctx, rng=rng)
    return _merge_starter_gear(items, setup)


def _fallback_special_abilities(current_setup: dict[str, Any]) -> list[dict[str, Any]]:
    field_context = current_setup.get("_field_context") if isinstance(current_setup.get("_field_context"), dict) else {}
    # Origin UI removed — locks are per ability; default batch policy is "both".
    origin = str(
        field_context.get("ability_origin") or current_setup.get("special_ability_origin") or "both"
    ).strip().lower()
    if origin in {"none", "off", "no", ""}:
        origin = "both"
    # One-skill / near-useless intents → single seed ability when range allows
    intent = _resolve_setup_intent(current_setup)
    pf = intent.get("power_fantasy") if isinstance(intent.get("power_fantasy"), dict) else {}
    one_skillish = str(pf.get("growth") or "").lower() == "compounding" or str(pf.get("start_power") or "").lower() in {
        "near_useless",
        "weak",
    }
    count = _roll_ability_count(field_context, one_skillish=one_skillish)
    from app.setup_composer import SUPERNATURAL_LANES, magic_lane_stance

    magic_level = str(current_setup.get("magic_level") or "")
    race_magic = current_setup.get("race_magic_enabled")
    stance = magic_lane_stance(magic_level, race_magic)
    pool = list(SETUP_RANDOMIZER_ABILITY_FALLBACKS)
    if stance == "off":
        # No ambient magic and no racial access: the supernatural entries are off the table.
        grounded = [a for a in pool if str(a.get("lane") or "").lower() not in SUPERNATURAL_LANES]
        if grounded:
            pool = grounded
    random.shuffle(pool)
    # Avoid reusing whatever is already on the form when possible
    existing = current_setup.get("special_abilities") if isinstance(current_setup.get("special_abilities"), list) else []
    existing_fps = {_ability_fingerprint(a) for a in existing if isinstance(a, dict)}
    ordered = [a for a in pool if _ability_fingerprint(a) not in existing_fps] + [
        a for a in pool if _ability_fingerprint(a) in existing_fps
    ]
    # Inject fresh domain-driven seeds (quality-gate fallback after LLM denials).
    from app.setup_composer import player_facing_domain_description

    cost_options = [
        "A brief headache and ringing in the ears",
        "One point of fatigue until you rest or eat",
        "Numb fingers / shaky hands for a few minutes",
        "A nosebleed or iron taste if pushed twice in a row",
        "Drains a small personal focus (candle, salt, named tool) when used",
        "Leaves you socially flat — harder to charm for a short while",
    ]
    prereq_options = list(ABILITY_PREREQ_VARIETY_POOL)
    for _ in range(min(4, max(1, count + 1))):
        dom = pick_seed_skill_domain(
            avoid=[str(a.get("name") or "") for a in ordered if isinstance(a, dict)],
            world_style=str(current_setup.get("world_style") or ""),
            magic_level=magic_level,
            race_magic_enabled=race_magic,
            salt=f"fallback|{time.time_ns()}|{random.randint(1, 1_000_000)}",
        )
        ordered.insert(
            0,
            {
                "name": dom["name"],
                "description": player_facing_domain_description(dom),
                "locked": True,
                "prerequisites": random.choice(prereq_options),
                "cost": random.choice(cost_options),
                "growth_math": random.choice(GROWTH_MATH_SAMPLES),
                "power_type": "compounding",
                "_fallback_source": "seed_domain_pool",
            },
        )
    # Theme templates ahead of the generic domain seeds: a fallback should still fit the world.
    try:
        taken = [str(a.get("name") or "") for a in existing if isinstance(a, dict)]
        for t in reversed(ability_library.sample(current_setup, max(4, count + 1), exclude_names=taken)):
            ordered.insert(0, {
                "name": t["name"],
                "description": t.get("description") or "",
                "locked": False,
                "prerequisites": "",
                "cost": t.get("cost") or "",
                "power_type": t.get("power_type") or "linear",
                "growth": dict(t.get("growth") or {}),
                "template_id": t["id"],
                "_fallback_source": "theme_library",
            })
    except Exception:
        pass
    power_types = ["compounding", "passive", "linear", "soft_cap", "breakthrough", "flat", "item_bound"]
    abilities: list[dict[str, Any]] = []
    for index in range(count):
        ability = dict(ordered[index % len(ordered)])
        # Locks assigned after the full batch exists (see assign_ability_locks_after_creation).
        ability["locked"] = False
        ability["prerequisites"] = ""
        if one_skillish:
            if index == 0:
                ability["power_type"] = "compounding"
            else:
                ability["power_type"] = ability.get("power_type") if ability.get("power_type") == "passive" else "passive"
        if not ability.get("power_type"):
            ability["power_type"] = random.choice(power_types)
        if not str(ability.get("growth_math") or "").strip():
            ability["growth_math"] = random.choice(GROWTH_MATH_SAMPLES)
        elif one_skillish:
            # Always ensure OP-MC fallbacks carry concrete late-game math
            ability["growth_math"] = str(ability.get("growth_math") or random.choice(GROWTH_MATH_SAMPLES))[:800]
        # Not the model's invention: never learned, always counted as pool cards.
        ability["_seed_pool"] = True
        abilities.append(ability)
    # Create → score power → roll how many locked → lock strongest + fair prereqs
    return assign_ability_locks_after_creation(abilities, origin=origin)


def _engine_grown(ability: Any) -> bool:
    """growth_math written by app/ability_growth.py from the model's seed: no model math to check or rewrite."""
    return isinstance(ability, dict) and isinstance(ability.get("growth"), dict) and bool(ability["growth"].get("template"))


def engine_ability_growth(abilities: list[Any], setup: dict[str, Any] | None) -> list[Any]:
    """Seed -> engine growth on every ability card (the second half of the two-part system).

    The model gives power_type + growth {pace, start, grows}; the engine writes growth_math
    from the world's rank_scale and difficulty. Defaults come from the setup when the model
    leaves a word out: a weak or near-useless start, the skill growth speed for pace.
    """
    setup = setup if isinstance(setup, dict) else {}
    intent = setup.get("_compose_intent") if isinstance(setup.get("_compose_intent"), dict) else {}
    pf = intent.get("power_fantasy") if isinstance(intent.get("power_fantasy"), dict) else {}
    start_power = str(pf.get("start_power") or "").lower()
    default_start = "weak" if start_power in {"near_useless", "weak"} else "strong" if start_power == "strong" else ""
    speed = str(setup.get("skill_growth_speed") or "").lower()
    default_pace = "slow" if "slow" in speed else "fast" if "fast" in speed else ""
    out: list[Any] = []
    for ability in abilities or []:
        if not isinstance(ability, dict):
            out.append(ability)
            continue
        built = ability_growth.build(
            ability,
            rank_scale=setup.get("rank_scale"),
            difficulty=str(setup.get("difficulty") or "normal"),
            default_pace=default_pace,
            default_start=default_start,
        )
        built.pop("growth_spec", None)  # recomputed at Start from the seed; the card carries the seed
        out.append(built)
    return out


def _ability_has_calculable_math(text: str) -> bool:
    raw = str(text or "").strip().lower()
    if len(raw) < 24:
        return False
    markers = (
        "xp",
        "rank",
        "threshold",
        "level",
        "×",
        "x0.",
        "x1",
        "x2",
        "x3",
        "*",
        "^",
        "%",
        "bonus",
        "soft cap",
        "per-use",
        "per use",
        "multiplier",
        "formula",
        "to_next",
        "to next",
    )
    digit = any(ch.isdigit() for ch in raw)
    return digit and any(marker in raw for marker in markers)


# Vague / unusable ability prose the quality gate rejects.
_ABILITY_VAGUE_DESC = re.compile(
    r"\b("
    r"mysterious power|unknown force|special ability|does something cool|"
    r"to be determined|tbd|as the dm decides|whatever feels right|"
    r"grows stronger somehow|vaguely powerful|ultimate power|"
    r"chosen one|destiny itself"
    r")\b",
    re.I,
)
# Design-meta that must never appear on a player-facing ability card.
_ABILITY_META_LEAK = re.compile(
    r"("
    r"compounds toward\s*:|"
    r"\b(?:advanced|simple)\s+tier\b|"
    r"\b(?:arcane|mundane|tool|weapon|support|summon|necro|hybrid|tech)\s+lane\b|"
    r"\bdesign tier\b|\bdesign lane\b|"
    r"when you try,\s*|"
    r"prompt_hint"
    r")",
    re.I,
)
_ABILITY_ACTION_HINT = re.compile(
    r"\b("
    r"can |may |when |once |briefly |slightly |touch|speak|hold|draw|strike|"
    r"sense|see|hear|smell|call|summon|heal|bind|cut|block|read|write|brew|"
    r"require|needs |with a |using |costs? |until |after |before |if |"
    r"generat|knock|blast|push|pull|create|release|fire|cast|channel|"
    r"shield|slash|dash|cloak|veil|wave|force|project|emit|throw|hurl"
    r")\b",
    re.I,
)
_ABILITY_FREE_GOD = re.compile(
    r"\b("
    r"unlimited|no limit|infinite|instantly win|auto[- ]?win|always succeed|"
    r"omnipotent|invincible|no cost ever|free forever"
    r")\b",
    re.I,
)
# Model collapse: every power costs "1 hour each day/dawn in [biome] to maintain".
_ABILITY_MAINTENANCE_HOUR_TEMPLATE = re.compile(
    r"\b("
    r"spend\s+\d+\s*hours?\s+each\s+(?:day|dawn|dusk|night|morning)|"
    r"must\s+spend\s+\d+\s*hours?\s+each\s+(?:day|dawn|dusk|night|morning)|"
    r"\d+\s*hours?\s+(?:each|every)\s+(?:day|dawn|dusk|night)\s+(?:in|near|at)\b|"
    r"to\s+maintain\s+this\s+ability|"
    r"maintain\s+this\s+(?:ability|power|gift)"
    r")\b",
    re.I,
)


def _cost_structure_fingerprint(text: str) -> str:
    """Normalize cost prose so copy-paste recharge/maintenance clones collide.

    Important: classify *before* stripping digits/punctuation. A prior bug lowercased
    then deleted 'N' placeholders, so "1 hour of meditation to recharge" never
    collapsed to one fingerprint — every ability could ship the same cost.
    """
    raw = str(text or "").strip()
    if not raw:
        return ""
    low = re.sub(r"\s+", " ", raw.lower())

    # High-signal templates first (match original text shapes).
    if _ABILITY_MAINTENANCE_HOUR_TEMPLATE.search(raw):
        return "MAINTAIN_HOUR_ENV_DAILY"
    if re.search(r"\b\d+\s*hours?\b.*\b(meditat|recharge|recover)\b", low) or re.search(
        r"\b(meditat|recharge|recover)\b.*\b\d+\s*hours?\b", low
    ):
        # "Once per rank/day; 1 hour of meditation to recharge after use"
        if re.search(r"\bonce per (day|rank|scene|hour|use|rest|week)\b", low):
            return "ONCE_PER_X_PLUS_HOUR_MEDITATION_RECHARGE"
        return "HOUR_MEDITATION_RECHARGE"
    if re.search(r"\bhour of meditation\b", low) or re.search(r"\bmeditation to recharge\b", low):
        return "HOUR_MEDITATION_RECHARGE"
    if re.search(r"\bonce per day\b", low) and re.search(r"\bhour\b", low):
        return "ONCE_DAY_PLUS_HOUR"
    if re.search(r"\bonce per rank\b", low):
        if re.search(r"\b(breath\s*control|stamina\s*drain|\d+%\s*stamina)\b", low):
            return "ONCE_PER_RANK_BREATH_STAMINA"
        if re.search(r"\b\d+[-–]?\s*(minute|second)s?\s+cooldown\b", low):
            return "ONCE_PER_RANK_PLUS_SHORT_CD"
        return "ONCE_PER_RANK"
    if re.search(r"\b\d+\s*(minute|second)s?\s+of\s+breath\s*control\b", low) or re.search(
        r"\bbreath\s*control\b.*\b\d+%\s*stamina", low
    ):
        return "BREATH_CONTROL_STAMINA_DRAIN"
    if re.search(r"\bonce per (day|scene|encounter|rest|week|hour)\b", low) and len(low) < 48:
        return "ONCE_PER_" + re.search(r"\bonce per (day|scene|encounter|rest|week|hour)\b", low).group(1).upper()

    # Drop biome/place nouns so only the cost *shape* remains.
    shaped = re.sub(
        r"\b(with|in|near|at|under|inside|within)\s+[a-z0-9 ,/+\-]{3,80}?(?=\s+to\s+maintain|\s*$|[.])",
        " in ENV",
        low,
    )
    shaped = re.sub(r"\b\d+\b", "n", shaped)
    shaped = re.sub(
        r"\b(natural light|heavy ash|smoke|dust|water|swamp|forest|mountain|cave|city|desert|snow|blood|salt|fire)\b",
        "env",
        shaped,
    )
    shaped = re.sub(r"[^a-z ]+", " ", shaped)
    shaped = re.sub(r"\s+", " ", shaped).strip()
    if re.search(r"\bn hour\b.*\b(recharge|recover|meditat)", shaped):
        return "HOUR_MEDITATION_RECHARGE"
    return shaped[:90]
_VALID_POWER_TYPES = frozenset(
    {
        "compounding",
        "passive",
        "linear",
        "soft_cap",
        "breakthrough",
        "flat",
        "item_bound",
    }
)
# Max quality-denied rolls before seed-pool fallback (initial + retries).
ABILITY_QUALITY_MAX_ATTEMPTS = 3
BACKSTORY_QUALITY_MAX_ATTEMPTS = 3

# Duration / recharge units → minutes for cross-field fact-check.
_TIME_UNIT_MINUTES = {
    "sec": 1 / 60,
    "secs": 1 / 60,
    "second": 1 / 60,
    "seconds": 1 / 60,
    "min": 1.0,
    "mins": 1.0,
    "minute": 1.0,
    "minutes": 1.0,
    "hr": 60.0,
    "hrs": 60.0,
    "hour": 60.0,
    "hours": 60.0,
    "day": 24 * 60.0,
    "days": 24 * 60.0,
    "week": 7 * 24 * 60.0,
    "weeks": 7 * 24 * 60.0,
}


def _parse_time_to_minutes(num: str | float, unit: str) -> float | None:
    try:
        n = float(num)
    except (TypeError, ValueError):
        return None
    u = (unit or "").strip().lower()
    mult = _TIME_UNIT_MINUTES.get(u)
    if mult is None:
        return None
    return n * mult


def extract_ability_timing_facts(text: str) -> dict[str, Any]:
    """Pull use frequency, recharge, and duration numbers from free text."""
    raw = str(text or "")
    low = raw.lower()
    facts: dict[str, Any] = {
        "use_period_minutes": None,  # minimum gap between uses implied by "once per X"
        "uses_per_period": None,
        "recharge_minutes": None,
        "duration_minutes": None,
        "uses_per_day": None,
        "once_per_rank": False,
        "stamina_pct": None,
        "has_usage_limit_language": False,
        "raw_hits": [],
    }
    # once per day / scene / rest / hour / long rest / rank
    m = re.search(
        r"\b(?:once|1\s*time|one\s+time)\s+per\s+(day|daily|hour|hr|scene|encounter|rest|long\s+rest|short\s+rest|week|rank|level|use)\b",
        low,
    )
    if m:
        period = m.group(1).replace(" ", "_")
        period_map = {
            "day": 24 * 60.0,
            "daily": 24 * 60.0,
            "hour": 60.0,
            "hr": 60.0,
            "scene": 30.0,  # soft tabletop scene ≈ half hour for compare
            "encounter": 15.0,
            "rest": 8 * 60.0,
            "long_rest": 8 * 60.0,
            "short_rest": 60.0,
            "week": 7 * 24 * 60.0,
            # Rank/level caps are not pure time; mark separately (no period minutes)
            "rank": None,
            "level": None,
            "use": None,
        }
        if period in {"rank", "level"}:
            facts["once_per_rank"] = True
            facts["has_usage_limit_language"] = True
            facts["raw_hits"].append("once_per_rank")
        elif period == "use":
            facts["has_usage_limit_language"] = True
            facts["raw_hits"].append("once_per_use")
        else:
            facts["use_period_minutes"] = period_map.get(period)
            facts["uses_per_period"] = 1
            if period in {"day", "daily"}:
                facts["uses_per_day"] = 1
            facts["has_usage_limit_language"] = True
            facts["raw_hits"].append(f"once_per_{period}")

    m = re.search(r"\b(\d+)\s*times?\s+per\s+(day|hour|scene|encounter|rank)\b", low)
    if m:
        n = int(m.group(1))
        period = m.group(2)
        facts["uses_per_period"] = n
        facts["has_usage_limit_language"] = True
        if period == "day":
            facts["uses_per_day"] = n
            facts["use_period_minutes"] = (24 * 60.0) / max(1, n)
        elif period == "hour":
            facts["use_period_minutes"] = 60.0 / max(1, n)
        elif period == "rank":
            facts["once_per_rank"] = True
        facts["raw_hits"].append(f"{n}_per_{period}")

    # daily / each day without "once"
    if facts["uses_per_day"] is None and re.search(r"\b(once\s+a\s+day|daily\s+use|per\s+day)\b", low):
        facts["uses_per_day"] = 1
        facts["use_period_minutes"] = facts["use_period_minutes"] or 24 * 60.0
        facts["has_usage_limit_language"] = True
        facts["raw_hits"].append("daily_use")

    # "with a 1-minute cooldown after each use" / "1-minute cooldown"
    for m in re.finditer(
        r"\b(\d+(?:\.\d+)?)\s*[-–]?\s*(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h)\s+"
        r"(?:cooldown|cool\s*down)\b",
        low,
    ):
        unit = m.group(2)
        unit_norm = {
            "s": "seconds",
            "sec": "seconds",
            "secs": "seconds",
            "m": "minutes",
            "min": "minutes",
            "mins": "minutes",
            "h": "hours",
            "hr": "hours",
            "hrs": "hours",
        }.get(unit, unit)
        mins = _parse_time_to_minutes(m.group(1), unit_norm)
        if mins is not None:
            facts["recharge_minutes"] = mins
            facts["has_usage_limit_language"] = True
            facts["raw_hits"].append(f"cooldown_{mins}m")
            break
    if facts["recharge_minutes"] is None:
        for m in re.finditer(
            r"\b(?:a\s+)?(\d+(?:\.\d+)?)\s*[-–]?\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?)\s+"
            r"cooldown\s+after\b",
            low,
        ):
            mins = _parse_time_to_minutes(m.group(1), m.group(2))
            if mins is not None:
                facts["recharge_minutes"] = mins
                facts["has_usage_limit_language"] = True
                facts["raw_hits"].append(f"cooldown_after_{mins}m")
                break

    # recharge / recover / cooldown: "1 hour of meditation to recharge"
    if facts["recharge_minutes"] is None:
        for m in re.finditer(
            r"\b(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b"
            r"[^.\n]{0,40}\b(recharge|recover|recovery|cooldown|cool\s*down|rest\s+to|to\s+recharge|to\s+recover|before\s+(?:you\s+)?(?:can\s+)?use\s+again)\b",
            low,
        ):
            mins = _parse_time_to_minutes(m.group(1), m.group(2))
            if mins is not None:
                facts["recharge_minutes"] = mins
                facts["has_usage_limit_language"] = True
                facts["raw_hits"].append(f"recharge_{mins}m")
                break
    if facts["recharge_minutes"] is None:
        for m in re.finditer(
            r"\b(recharge|recover|recovery|cooldown|cool\s*down)\b[^.\n]{0,40}"
            r"\b(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|weeks?)\b",
            low,
        ):
            mins = _parse_time_to_minutes(m.group(2), m.group(3))
            if mins is not None:
                facts["recharge_minutes"] = mins
                facts["has_usage_limit_language"] = True
                facts["raw_hits"].append(f"recharge_{mins}m")
                break
    # "1 hour of meditation" / "1 minute of breath control" (cost fields often omit "recharge")
    if facts["recharge_minutes"] is None and re.search(
        r"\b(meditat|breath\s*control|breathing|rest|sleep|pray|ritual|channel)\b", low
    ):
        m = re.search(
            r"\b(\d+(?:\.\d+)?)\s*(seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)\b",
            low,
        )
        if m:
            mins = _parse_time_to_minutes(m.group(1), m.group(2))
            if mins is not None and mins >= 1:
                facts["recharge_minutes"] = mins
                facts["has_usage_limit_language"] = True
                facts["raw_hits"].append(f"implied_recharge_{mins}m")

    # Stamina / energy percent drains (cost side)
    m = re.search(r"\b(\d{1,3})\s*%\s*(stamina|energy|fatigue)\b", low)
    if m:
        facts["stamina_pct"] = max(0, min(100, int(m.group(1))))
        facts["raw_hits"].append(f"stamina_pct_{facts['stamina_pct']}")
    elif re.search(r"\b(stamina|energy)\s+drain\b", low):
        facts["stamina_pct"] = facts["stamina_pct"] or 10
        facts["raw_hits"].append("stamina_drain")

    # duration: lasts for 10 seconds
    m = re.search(
        r"\b(?:lasts?(?:\s+for)?|duration(?:\s+of)?|for\s+up\s+to)\s+(\d+(?:\.\d+)?)\s*"
        r"(seconds?|secs?|minutes?|mins?|hours?|hrs?)\b",
        low,
    )
    if m:
        mins = _parse_time_to_minutes(m.group(1), m.group(2))
        if mins is not None:
            facts["duration_minutes"] = mins
            facts["raw_hits"].append(f"duration_{mins}m")
    # math-side max duration 25s
    if facts["duration_minutes"] is None:
        m = re.search(r"\bmax\s+duration\s+(\d+(?:\.\d+)?)\s*(s|sec|secs|seconds?|m|min|minutes?|h|hours?)?\b", low)
        if m:
            unit = m.group(2) or "s"
            unit_map = {"s": "seconds", "sec": "seconds", "secs": "seconds", "m": "minutes", "min": "minutes", "h": "hours"}
            u = unit_map.get(unit, unit)
            mins = _parse_time_to_minutes(m.group(1), u if u.endswith("s") or u in _TIME_UNIT_MINUTES else "seconds")
            if mins is not None:
                facts["duration_minutes"] = mins
                facts["raw_hits"].append(f"max_duration_{mins}m")

    if re.search(
        r"\b(once\s+per|times?\s+per|cooldown|cool\s*down|can\s+be\s+used\s+once|recharge\s+after)\b",
        low,
    ):
        facts["has_usage_limit_language"] = True

    return facts


def ability_cross_field_fact_check(ability: dict[str, Any]) -> dict[str, Any]:
    """Fact-check description vs cost vs growth_math for timing contradictions.

    Classic fail: description 'once per day' + cost '1 hour meditation to recharge'.
    """
    if not isinstance(ability, dict):
        return {"ok": False, "hard_fail": ["not_an_object"], "soft": [], "details": {}}

    desc = str(ability.get("description") or "")
    cost = str(ability.get("cost") or "")
    math_text = str(ability.get("growth_math") or "")
    prereq = str(ability.get("prerequisites") or "")

    d_facts = extract_ability_timing_facts(desc)
    c_facts = extract_ability_timing_facts(cost)
    m_facts = extract_ability_timing_facts(math_text)
    p_facts = extract_ability_timing_facts(prereq)

    hard: list[str] = []
    soft: list[str] = []
    details: dict[str, Any] = {
        "description": d_facts,
        "cost": c_facts,
        "growth_math": m_facts,
        "prerequisites": p_facts,
    }

    def _period(facts: dict[str, Any]) -> float | None:
        if facts.get("use_period_minutes") is not None:
            return float(facts["use_period_minutes"])
        if facts.get("uses_per_day") is not None:
            return (24 * 60.0) / max(1, int(facts["uses_per_day"]))
        return None

    # Description once/day vs cost short recharge (e.g. 1 hour)
    d_period = _period(d_facts)
    c_recharge = c_facts.get("recharge_minutes")
    c_period = _period(c_facts)
    if d_period is not None and c_recharge is not None:
        # Conflict if cost recharge is meaningfully shorter than stated use period
        # and cost does not also state the same period.
        if c_period is None and c_recharge < d_period * 0.5:
            hard.append("use_limit_vs_recharge_mismatch")
        elif c_period is not None and abs(c_period - d_period) / max(d_period, 1) > 0.35:
            # once per day in desc, once per hour in cost
            hard.append("use_period_conflict_desc_vs_cost")

    # Two different use periods stated in desc vs cost
    if d_period is not None and c_period is not None:
        ratio = max(d_period, c_period) / max(min(d_period, c_period), 1e-6)
        if ratio >= 2.0:
            hard.append("conflicting_use_frequency_desc_vs_cost")

    # Duration contradiction: desc 10s vs math max duration 25s is OK (growth).
    # But desc "lasts 1 hour" vs math "max duration 10s" is a problem at F rank.
    d_dur = d_facts.get("duration_minutes")
    m_dur = m_facts.get("duration_minutes")
    if d_dur is not None and m_dur is not None:
        # If math max is far below starting description duration
        if m_dur < d_dur * 0.5 and d_dur >= (10 / 60):  # ignore tiny noise
            soft.append("duration_desc_exceeds_math_max")
        # If description duration wildly longer than cost recharge (effect outlasts recharge)
        if c_recharge is not None and d_dur > c_recharge * 1.05:
            hard.append("duration_longer_than_recharge")

    # Cost says once/day but description says once/hour (or vice versa) already handled.
    # Description packs frequency into effect while cost packs different frequency.
    if d_facts.get("uses_per_day") and c_facts.get("uses_per_day"):
        if int(d_facts["uses_per_day"]) != int(c_facts["uses_per_day"]):
            hard.append("uses_per_day_conflict")

    # Recharge stated in both desc and cost with different values
    d_rech = d_facts.get("recharge_minutes")
    if d_rech is not None and c_recharge is not None:
        ratio = max(d_rech, c_recharge) / max(min(d_rech, c_recharge), 1e-6)
        if ratio >= 1.5:
            hard.append("recharge_conflict_desc_vs_cost")

    # Description embeds use-frequency / cooldown while cost carries a different strain story.
    # Classic fail: desc "once per rank + 1-minute cooldown" vs cost "breath control; 10% stamina".
    if d_facts.get("has_usage_limit_language") and (
        d_facts.get("once_per_rank")
        or d_facts.get("use_period_minutes") is not None
        or d_facts.get("recharge_minutes") is not None
        or d_facts.get("uses_per_day") is not None
    ):
        # Always prefer limits in cost only — hard fail so repair runs.
        hard.append("usage_limits_embedded_in_description")

    # once per rank in desc but cost never mentions rank/limit
    if d_facts.get("once_per_rank") and not c_facts.get("once_per_rank"):
        if not re.search(r"\bonce per rank\b", cost, re.I):
            hard.append("once_per_rank_missing_from_cost")

    # Desc cooldown vs cost breath-control recharge mismatch already partially covered;
    # if desc has short CD and cost has different recharge, flag when both present and diverge.
    if d_rech is not None and c_recharge is not None and abs(float(d_rech) - float(c_recharge)) >= 0.5:
        if "recharge_conflict_desc_vs_cost" not in hard:
            # Same axis, different numbers (e.g. 1m CD vs 1m breath is OK if equal)
            ratio = max(d_rech, c_recharge) / max(min(d_rech, c_recharge), 1e-6)
            if ratio >= 1.5:
                hard.append("recharge_conflict_desc_vs_cost")

    return {
        "ok": not hard,
        "hard_fail": hard,
        "soft": soft,
        "details": details,
    }


# Fair unlock lines — rotated so multi-ability batches are not clones.
ABILITY_PREREQ_VARIETY_POOL: tuple[str, ...] = (
    "Unlocks after deliberate practice under real risk — not safe drills alone.",
    "Unlocks when a mentor names the limit once, then leaves you to hold it alone.",
    "Unlocks after a costly field discovery tied to this aptitude (tool, scar, or debt).",
    "Unlocks after you fail a related check publicly and recover without quitting.",
    "Unlocks after a night of focused practice with no audience and no shortcuts.",
    "Unlocks when a rival or ally forces the half-formed version into play once.",
    "Unlocks after studying a worn manual, mural, or scrap that matches the domain.",
    "Unlocks after paying a real price (time, favor, or coin) to learn the first form.",
    "Unlocks after surviving a setback that would have been easier with this already known.",
    "Unlocks after you teach someone the outline — and realize what you still lack.",
    "Unlocks at a marked place of practice (range, shrine, yard, workshop) after repeated visits.",
    "Unlocks after a witnessed oath or contract about using this carefully.",
    "Unlocks after you trade a comfort or privilege for focused training time.",
    "Unlocks after a near-miss where instinct almost fires this power untrained.",
    "Held until a campaign scene makes the unlock feel earned (mentor, trial, or discovery).",
)

_GENERIC_PREREQ_NORMALIZED: frozenset[str] = frozenset(
    {
        "unlocks through training, a mentor, or a costly field discovery.",
        "unlocks through training, a mentor, or a costly field discovery",
        "barely usable seed; deepens only through repeated risky practice.",
        "barely usable seed; deepens only through repeated risky practice",
        "held for later: the dm may unlock this when the fiction supports it (mid/late campaign event, mentor, or costly breakthrough) — not free at start.",
        "held for later: unlocks through a hard-earned breakthrough, mentor, or campaign event.",
        "held for later: unlocks through a hard-earned breakthrough, mentor, or campaign event",
    }
)


def _prereq_fingerprint(text: str) -> str:
    low = re.sub(r"\s+", " ", str(text or "").strip().lower())
    if not low:
        return ""
    if low in _GENERIC_PREREQ_NORMALIZED or low.startswith("unlocks through training, a mentor"):
        return "GENERIC_TRAINING_MENTOR_FIELD"
    if low.startswith("held for later"):
        return "GENERIC_HELD_FOR_LATER"
    if low.startswith("barely usable seed"):
        return "GENERIC_BARELY_USABLE_SEED"
    # Collapse near-identical mentor/field wording
    shaped = re.sub(r"\b(mentor|trainer|teacher|master)\b", "mentor", low)
    shaped = re.sub(r"\b(field discovery|discovery|find)\b", "discovery", shaped)
    shaped = re.sub(r"\b(train|training|practice|drill)\b", "train", shaped)
    return shaped[:80]


def is_generic_prereq(text: str) -> bool:
    fp = _prereq_fingerprint(text)
    return fp.startswith("GENERIC_") or fp in {
        "GENERIC_TRAINING_MENTOR_FIELD",
        "GENERIC_HELD_FOR_LATER",
        "GENERIC_BARELY_USABLE_SEED",
    }


def pick_default_prereq(
    ability: dict[str, Any] | None = None,
    *,
    index: int = 0,
    strength: str = "",
    origin: str = "",
) -> str:
    """Pick a fair, non-identical unlock sentence (stable-ish from name + index)."""
    name = str((ability or {}).get("name") or "")
    blob = f"{name}|{index}|{strength}|{origin}"
    h = sum(ord(c) for c in blob) + index * 17
    pool = ABILITY_PREREQ_VARIETY_POOL
    # Strong openers prefer "held until scene" flavors at end of pool
    if (strength or "").lower() == "strong":
        strong_pool = [p for p in pool if p.lower().startswith("held") or "campaign" in p.lower() or "setback" in p.lower()]
        if not strong_pool:
            strong_pool = list(pool[-4:])
        return strong_pool[h % len(strong_pool)]
    return pool[h % len(pool)]


def ability_power_lock_score(ability: dict[str, Any] | None) -> tuple[int, str]:
    """
    Rank powers for post-creation lock assignment.
    Higher score → more likely locked (stronger / costlier).
    Returns (score, strength_label).
    """
    if not isinstance(ability, dict):
        return (1, "moderate")
    strength = estimate_ability_opening_strength(ability)
    base = {"mild": 0, "moderate": 10, "strong": 30}.get(strength, 10)
    blob = f"{ability.get('name') or ''} {ability.get('description') or ''} {ability.get('cost') or ''}".lower()
    # Structured resource costs when already stamped
    rc = ability.get("resource_cost")
    if isinstance(rc, str) and rc.strip():
        try:
            rc = json.loads(rc)
        except Exception:
            rc = {}
    if isinstance(rc, dict):
        try:
            base += min(12, int(rc.get("energy") or 0))
            base += min(16, int(rc.get("mana") or 0) * 2)
            base += min(8, int(rc.get("fatigue") or 0) * 2)
            base += min(10, int(rc.get("health") or 0) * 3)
            cd = int(rc.get("cooldown_minutes") or 0)
            if cd >= 60:
                base += 8
            elif cd >= 15:
                base += 4
        except (TypeError, ValueError):
            pass
    # Fiction weight
    if any(w in blob for w in ("battlefield", "army", "mass ", "dominate", "annihilat", "kill", "slay")):
        base += 8
    if any(w in blob for w in ("minor", "briefly", "tiny", "whisper", "distract", "utility", "hint")):
        base -= 4
    if str(ability.get("power_type") or "").lower() == "passive" and strength != "strong":
        base += 2  # passives often delayed for acquired kits
    return (max(0, base), strength)


def roll_lock_count_for_batch(n: int, *, origin: str = "acquired") -> int:
    """
    Pure RNG: how many of the N created powers should be locked.
    Origin shapes the range; stronger powers are chosen later for those slots.
    """
    n = max(0, int(n or 0))
    if n <= 0:
        return 0
    origin_l = str(origin or "acquired").strip().lower()
    if origin_l in {"none", "innate"}:
        return 0
    if origin_l == "both":
        # Mix: 0..n with soft bias toward ~40% locked
        return sum(1 for _ in range(n) if random.random() < 0.4)
    # acquired: roll k in [0, n] with light bias away from all-unlocked when n>=2
    # Uniform first, then nudge if everyone open on multi-power kits
    k = random.randint(0, n)
    if n >= 2 and k == 0 and random.random() < 0.55:
        k = random.randint(1, max(1, n // 2 + 1))
    if n >= 3 and k == n and random.random() < 0.45:
        # Avoid locking the entire batch too often
        k = random.randint(max(1, n - 2), n - 1)
    return max(0, min(n, k))


def ensure_an_opening_power(abilities: list[Any] | None, *, progression: bool) -> list[dict[str, Any]]:
    """
    A progression start has a seed power the player can use on turn one.

    The Overpowered preset came back with its only power locked behind "a
    rival or ally forces the half-formed version into play once", so the climb
    started with nothing to climb with. When every power is locked, the first
    one opens and loses its prerequisite.
    """
    out = [dict(a) for a in (abilities or []) if isinstance(a, dict)]
    if progression and out and all(bool(a.get("locked")) for a in out):
        out[0]["locked"] = False
        out[0]["prerequisites"] = ""
    return out


def assign_ability_locks_after_creation(
    abilities: list[Any] | None,
    *,
    origin: str = "acquired",
) -> list[dict[str, Any]]:
    """
    After powers exist: roll how many are locked, then lock the *strongest* ones
    and attach fair prerequisites only to those. Weaker powers stay usable at Start.

    Order of operations (caller):
      1) roll quantity
      2) create abilities
      3) this function
      4) diversify costs/prereqs if needed
    """
    if not isinstance(abilities, list) or not abilities:
        return []
    origin_l = str(origin or "acquired").strip().lower()
    out: list[dict[str, Any]] = [dict(a) for a in abilities if isinstance(a, dict)]
    if not out:
        return []

    if origin_l in {"none"}:
        return out

    # Score every power now that fiction/cost exist
    scored: list[tuple[int, int, str, dict[str, Any]]] = []
    for i, ab in enumerate(out):
        score, strength = ability_power_lock_score(ab)
        ab["_opening_strength"] = strength
        ab["_lock_score"] = score
        scored.append((score, i, strength, ab))

    if origin_l == "innate":
        for ab in out:
            ab["locked"] = False
            ab["prerequisites"] = ""
        return out

    n = len(out)
    lock_count = roll_lock_count_for_batch(n, origin=origin_l)

    # Always lock "strong" powers when acquired/both — raise floor
    strong_idxs = [i for _s, i, strength, _ab in scored if strength == "strong"]
    if origin_l in {"acquired", "both"} and strong_idxs:
        lock_count = max(lock_count, len(strong_idxs))
        lock_count = min(n, lock_count)

    # Prefer keeping pure mild open: if all mild and lock_count high, reduce
    mild_n = sum(1 for _s, _i, strength, _ab in scored if strength == "mild")
    if mild_n == n and lock_count > 0 and n >= 2:
        # At most one mild can be held back
        lock_count = min(lock_count, 1) if random.random() < 0.35 else 0
    elif mild_n > 0 and lock_count > (n - mild_n):
        # Don't lock more than non-mild + maybe one mild
        lock_count = min(lock_count, (n - mild_n) + (1 if random.random() < 0.25 else 0))

    # Rank strongest first; tie-break random
    ranked = sorted(scored, key=lambda t: (t[0], random.random()), reverse=True)
    locked_indices = {t[1] for t in ranked[:lock_count]}

    for i, ab in enumerate(out):
        strength = str(ab.get("_opening_strength") or "moderate")
        if i in locked_indices:
            ab["locked"] = True
            existing_p = normalize_ability_prerequisites(ab.get("prerequisites") or ab.get("prerequisite"))
            if not existing_p or is_generic_prereq(existing_p):
                ab["prerequisites"] = pick_default_prereq(
                    ab, index=i, strength=strength, origin=origin_l
                )
            else:
                ab["prerequisites"] = existing_p
        else:
            ab["locked"] = False
            ab["prerequisites"] = ""

    # Distinct unlock paths for the locked subset
    out = diversify_ability_prerequisites(out, force=False, origin=origin_l)
    for ab in out:
        if not ab.get("locked"):
            ab["prerequisites"] = ""
    return out


def diversify_ability_prerequisites(
    abilities: list[Any] | None,
    *,
    force: bool = False,
    origin: str = "",
) -> list[dict[str, Any]]:
    """
    Ensure locked abilities do not all share the same mentor/training boilerplate.
    Unlocked/empty prereqs stay empty. Deterministic pool rotation.
    """
    if not isinstance(abilities, list):
        return []
    out: list[dict[str, Any]] = []
    seen_fps: list[str] = []
    pool_i = 0
    generic_hits = 0
    for ab in abilities:
        if isinstance(ab, dict):
            p = str(ab.get("prerequisites") or "").strip()
            if p and is_generic_prereq(p):
                generic_hits += 1
    identical_batch = False
    fps_all = [
        _prereq_fingerprint(str(a.get("prerequisites") or ""))
        for a in abilities
        if isinstance(a, dict) and str(a.get("prerequisites") or "").strip()
    ]
    if len(fps_all) >= 2 and len(set(fps_all)) == 1:
        identical_batch = True

    for idx, ab in enumerate(abilities):
        if not isinstance(ab, dict):
            continue
        next_ab = dict(ab)
        prereq = normalize_ability_prerequisites(next_ab.get("prerequisites") or next_ab.get("prerequisite"))
        locked = bool(next_ab.get("locked"))
        # Unlocked mild powers keep empty prereq
        if not locked and not prereq:
            next_ab["prerequisites"] = ""
            out.append(next_ab)
            continue
        if not prereq and not locked:
            next_ab["prerequisites"] = ""
            out.append(next_ab)
            continue

        fp = _prereq_fingerprint(prereq)
        must_replace = False
        if not prereq and locked:
            must_replace = True
        if is_generic_prereq(prereq) and (force or generic_hits >= 2 or identical_batch or fp in seen_fps):
            must_replace = True
        if fp and fp in seen_fps and (force or identical_batch or len(seen_fps) >= 1):
            must_replace = True
        if must_replace:
            used = {str(x.get("prerequisites") or "").strip().lower() for x in out}
            used.update(seen_fps)
            pick = None
            strength = str(next_ab.get("_opening_strength") or "")
            for _ in range(len(ABILITY_PREREQ_VARIETY_POOL) + 3):
                cand = ABILITY_PREREQ_VARIETY_POOL[pool_i % len(ABILITY_PREREQ_VARIETY_POOL)]
                pool_i += 1
                # Prefer name-tinted default first attempt
                if pick is None and pool_i == 1:
                    cand = pick_default_prereq(next_ab, index=idx, strength=strength, origin=origin)
                cfp = _prereq_fingerprint(cand)
                if cand.lower() not in used and cfp not in seen_fps:
                    pick = cand
                    fp = cfp
                    break
            if pick is None:
                pick = pick_default_prereq(next_ab, index=idx + pool_i, strength=strength, origin=origin)
                # Force uniqueness with light suffix if still colliding
                if _prereq_fingerprint(pick) in seen_fps:
                    pick = f"{pick.rstrip('.')} — specific to {str(next_ab.get('name') or 'this power')[:40]}."
                fp = _prereq_fingerprint(pick)
            next_ab["prerequisites"] = pick[:500]
            next_ab["_prereq_diversified"] = True
        else:
            next_ab["prerequisites"] = prereq
        if fp:
            seen_fps.append(fp)
        out.append(next_ab)
    return out


def normalize_ability_prerequisites(value: Any) -> str:
    """Coerce list/JSON leftovers into a clean human prereq string (never '[]')."""
    if value is None:
        return ""
    if isinstance(value, (list, tuple, set)):
        parts = [str(x).strip() for x in value if str(x).strip()]
        return "; ".join(parts)[:500]
    if isinstance(value, dict):
        # Model sometimes returns {"condition": "..."} or empty {}
        for key in ("text", "condition", "prerequisites", "prerequisite", "unlock"):
            if value.get(key):
                return normalize_ability_prerequisites(value.get(key))
        return ""
    text = str(value).strip()
    if not text:
        return ""
    # Empty JSON / placeholder forms that leak into the UI
    if text.lower() in {
        "[]",
        "{}",
        "null",
        "none",
        "nil",
        "n/a",
        "na",
        "-",
        "—",
        "undefined",
        "false",
        "true",
        "0",
        "1",
        "locked",
        "unlocked",
        "locked=true",
        "locked=false",
        "locked:true",
        "locked:false",
        "yes",
        "no",
    }:
        return ""
    # Model dumps field-control junk into prereq (e.g. "locked=true")
    if re.fullmatch(r"locked\s*[=:]\s*(true|false|yes|no|1|0)", text, flags=re.I):
        return ""
    if re.fullmatch(r"(true|false)\s*[=:]\s*locked", text, flags=re.I):
        return ""
    # Stringified empty list with spaces
    if re.fullmatch(r"\[\s*\]", text) or re.fullmatch(r"\{\s*\}", text):
        return ""
    # Accidental JSON array of strings
    if text.startswith("[") and text.endswith("]"):
        try:
            import json

            parsed = json.loads(text)
            return normalize_ability_prerequisites(parsed)
        except Exception:
            pass
    return text[:500]


def estimate_ability_opening_strength(ability: dict[str, Any] | None) -> str:
    """
    Classify opening strength for lock policy.

    - mild: small utility / distraction / once-per-day soft effects → usable at Start
    - strong: combat-winning / always-on heavy powers → may stay locked for later DM unlock
    - moderate: everything else
    """
    if not isinstance(ability, dict):
        return "moderate"
    blob = " ".join(
        [
            str(ability.get("name") or ""),
            str(ability.get("description") or ""),
            str(ability.get("cost") or ""),
        ]
    ).lower()
    strong_markers = (
        "invulnerab",
        "instant kill",
        "one-shot",
        "oneshot",
        "mind control",
        "time stop",
        "omnipoten",
        "always on",
        "permanently",
        "no cooldown",
        "unlimited",
        "annihilat",
        "god-slay",
        "erase from existence",
        "dominate all",
        " SSS",
        "sss-rank",
        "auto-win",
        "cannot miss",
        "ignore all defenses",
        "mass death",
        "level drain",
        "absolute defense",
        "absolute attack",
    )
    mild_markers = (
        "minor distraction",
        "briefly",
        "small ",
        "tiny ",
        "mimic the sound",
        "replicate its effect in a pinch",
        "distract",
        "disrupt an enemy's focus",
        "remember the exact sound",
        "hint of",
        "faint ",
        "whisper",
        "notice",
        "sense a",
        "once per day",
        "once a day",
        "short moment",
        "momentary",
        "mild ",
        "slight ",
        "flavor",
        "utility",
        "flavorful",
    )
    combat_weight = sum(
        1
        for w in (
            "damage",
            "kill",
            "slay",
            "blast",
            "strike down",
            "overwhelm",
            "dominate",
            "control minds",
            "summon army",
            "immune to",
        )
        if w in blob
    )
    if any(m in blob for m in strong_markers) or combat_weight >= 2:
        return "strong"
    mild_hits = sum(1 for m in mild_markers if m in blob)
    # Classic "once per day minor distraction" pattern
    if mild_hits >= 2 or (
        mild_hits >= 1
        and combat_weight == 0
        and any(x in blob for x in ("distract", "mimic", "sound", "whisper", "sense", "notice", "remember"))
    ):
        return "mild"
    if combat_weight == 0 and re.search(r"\bonce per (day|scene|rest)\b", blob) and len(blob) < 420:
        # Bounded soft actives default mild unless wording is heavy
        if not any(w in blob for w in ("devastate", "destroy", "execute", "slaughter", "obliterate")):
            return "mild"
    return "moderate"


def normalize_ability_lock_and_prerequisites(
    ability: dict[str, Any] | None,
    *,
    origin: str = "",
) -> dict[str, Any]:
    """
    Clean prereq placeholders and apply strength-based lock policy.

    - Never leave prerequisites as '[]' / null-ish.
    - Mild powers: unlocked at Start with empty prereq (usable off the bat).
    - Strong powers: may stay locked for later DM unlock, but need a real unlock sentence.
    - Acquired origin no longer forces every mild utility behind a fake lock.
    """
    if not isinstance(ability, dict):
        return {}
    out = dict(ability)
    prereq = normalize_ability_prerequisites(
        out.get("prerequisites") if "prerequisites" in out else out.get("prerequisite")
    )
    out["prerequisites"] = prereq
    if "prerequisite" in out:
        out["prerequisite"] = prereq

    # Coerce messy locked flags (None / "true" / "locked=true")
    raw_locked = out.get("locked")
    if isinstance(raw_locked, str):
        low_l = raw_locked.strip().lower()
        if low_l in {"", "false", "0", "no", "none", "null", "unlocked"}:
            out["locked"] = False
        elif low_l in {"true", "1", "yes", "locked", "locked=true"}:
            out["locked"] = True
        else:
            out["locked"] = False
    elif raw_locked is None:
        out["locked"] = False
    else:
        out["locked"] = bool(raw_locked)

    locked = bool(out.get("locked"))
    strength = estimate_ability_opening_strength(out)
    out["_opening_strength"] = strength
    origin_l = str(origin or "").strip().lower()

    empty_prereq = not prereq

    if strength == "mild":
        # Soft powers should be playable immediately; empty "[]" lock is never correct.
        if locked and empty_prereq:
            out["locked"] = False
            out["prerequisites"] = ""
        elif locked and prereq and prereq.lower() in {
            "unlocks through training, a mentor, or a costly field discovery.",
            "barely usable seed; deepens only through repeated risky practice.",
        }:
            # Generic acquired lock boilerplate on a mild utility → unlock
            out["locked"] = False
            out["prerequisites"] = ""
        else:
            # Mild with a specific story prereq can stay locked (player chose a condition).
            out["locked"] = locked
    elif strength == "strong":
        # Strong openers may be held for DM/play unlock — but never with blank/[] prereq.
        if locked and empty_prereq:
            out["prerequisites"] = pick_default_prereq(out, index=0, strength="strong", origin=origin_l)
        elif not locked and origin_l == "acquired" and empty_prereq:
            # Acquired + strong: prefer locked until earned
            out["locked"] = True
            out["prerequisites"] = pick_default_prereq(out, index=1, strength="strong", origin=origin_l)
    else:
        # moderate
        if locked and empty_prereq:
            if origin_l == "innate":
                out["locked"] = False
                out["prerequisites"] = ""
            else:
                out["prerequisites"] = pick_default_prereq(out, index=2, strength="moderate", origin=origin_l)

    # Final sanitization
    out["prerequisites"] = normalize_ability_prerequisites(out.get("prerequisites"))
    if not out["prerequisites"]:
        # Empty prereq implies usable unless explicitly locked with a real reason (shouldn't happen)
        if out.get("locked") and not out["prerequisites"]:
            out["locked"] = False
    return out


def _strip_usage_limits_from_description(desc: str) -> str:
    """Remove frequency/cooldown clauses; keep pure effect + duration."""
    cleaned = str(desc or "")
    patterns = (
        # Can be used once per rank/day/..., with a 1-minute cooldown...
        r"\s*(?:,|;|\.)?\s*(?:and\s+)?(?:can\s+be\s+)?used\s+once\s+per\s+(?:day|hour|scene|encounter|rest|long\s+rest|week|rank|level|use)\b"
        r"(?:\s*,?\s*with\s+(?:a\s+)?\d+[-–]?\s*(?:second|minute|hour)s?\s+cooldown(?:\s+after(?:\s+each\s+use)?)?)?",
        r"\s*(?:,|;|\.)?\s*(?:once|1\s*time|one\s+time)\s+per\s+(?:day|hour|scene|encounter|rest|long\s+rest|week|rank|level|use)\b"
        r"(?:\s*,?\s*with\s+(?:a\s+)?\d+[-–]?\s*(?:second|minute|hour)s?\s+cooldown(?:\s+after(?:\s+each\s+use)?)?)?",
        r"\s*(?:,|;|\.)?\s*\d+\s*times?\s+per\s+(?:day|hour|scene|encounter|rank)\b",
        r"\s*(?:,|;|\.)?\s*(?:once\s+a\s+day|daily\s+use)\b",
        r"\s*(?:,|;|\.)?\s*with\s+(?:a\s+)?\d+[-–]?\s*(?:second|minute|hour|min|sec)s?\s+cooldown(?:\s+after(?:\s+each\s+use)?)?\b",
        r"\s*(?:,|;|\.)?\s*\d+[-–]?\s*(?:second|minute|hour)s?\s+cooldown(?:\s+after(?:\s+each\s+use)?)?\b",
        r"\s*(?:,|;|\.)?\s*(?:recharges?|recovers?)\s+after\s+\d+[-–]?\s*(?:second|minute|hour)s?\b",
    )
    for pat in patterns:
        cleaned = re.sub(pat, "", cleaned, flags=re.I)
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip(" ,;.")
    # Fix trailing fragments
    cleaned = re.sub(r"\s+\.\s*$", ".", cleaned)
    if cleaned and not cleaned.endswith("."):
        cleaned += "."
    return cleaned


def _unified_cost_from_desc_and_cost(desc: str, cost: str, d_facts: dict[str, Any], c_facts: dict[str, Any]) -> str:
    """Merge frequency + recharge + strain into one cost string."""
    freq_bits: list[str] = []
    if d_facts.get("once_per_rank") or c_facts.get("once_per_rank") or re.search(r"\bonce per rank\b", cost, re.I):
        freq_bits.append("Once per rank")
    elif d_facts.get("uses_per_day") == 1 or (
        d_facts.get("use_period_minutes") and abs(float(d_facts["use_period_minutes"]) - 24 * 60) < 1
    ):
        freq_bits.append("Once per day")
    elif d_facts.get("uses_per_day"):
        freq_bits.append(f"{int(d_facts['uses_per_day'])} times per day")
    elif d_facts.get("use_period_minutes"):
        mins = float(d_facts["use_period_minutes"])
        if abs(mins - 60) < 0.5:
            freq_bits.append("Once per hour")
        elif abs(mins - 30) < 0.5:
            freq_bits.append("Once per scene")
        elif abs(mins - 24 * 60) < 1:
            freq_bits.append("Once per day")
        else:
            freq_bits.append(f"At most once every {mins:g} minutes")

    # Prefer shorter of desc/cost recharge when both set (CD is the mechanical gate)
    rech = None
    for src in (d_facts.get("recharge_minutes"), c_facts.get("recharge_minutes")):
        if src is not None:
            rech = float(src) if rech is None else min(rech, float(src))
    cd_bit = ""
    if rech is not None and rech > 0:
        if rech < 1:
            secs = max(1, int(round(rech * 60)))
            cd_bit = f"{secs}-second cooldown"
        elif abs(rech - int(rech)) < 0.05:
            mins_i = int(round(rech))
            cd_bit = f"{mins_i}-minute cooldown" if mins_i != 60 else "1-hour cooldown"
        else:
            cd_bit = f"{rech:g}-minute cooldown"

    cost_core = str(cost or "").strip()
    if cost_core.lower() in {"", "no cost", "none", "free", "model decides", "[]"}:
        cost_core = ""

    # Drop clone-y breath/meditation-only openers if we have a real CD + frequency
    # Keep stamina/energy drain fragments.
    strain_bits: list[str] = []
    m_pct = re.search(r"(\d{1,3})\s*%\s*(stamina|energy|fatigue)", cost_core, re.I)
    if m_pct:
        strain_bits.append(f"{m_pct.group(1)}% {m_pct.group(2).lower()} drain")
    elif re.search(r"\b(stamina|energy)\s+drain\b", cost_core, re.I):
        strain_bits.append("stamina drain")
    # Other non-timing cost text (noise, debt, reagent…) keep if not pure breath/meditation filler
    residual = cost_core
    residual = re.sub(r"\b\d+\s*(second|minute|hour)s?\s+of\s+(breath\s*control|meditation|breathing)\b[;,]?", "", residual, flags=re.I)
    residual = re.sub(r"\b\d+\s*%\s*(stamina|energy|fatigue)\s*drain\b[;,]?", "", residual, flags=re.I)
    residual = re.sub(r"\bonce\s+per\s+(rank|day|hour|scene|use)\b[;,]?", "", residual, flags=re.I)
    residual = re.sub(r"\d+[-–]?\s*(second|minute|hour)s?\s+cooldown\b[;,]?", "", residual, flags=re.I)
    residual = re.sub(r"\s{2,}", " ", residual).strip(" .;,")
    if residual and len(residual) > 8 and not re.search(
        r"^(breath\s*control|meditation to recharge|1 hour of meditation)\b", residual, re.I
    ):
        if residual.lower() not in {s.lower() for s in strain_bits}:
            strain_bits.append(residual.rstrip("."))

    pieces: list[str] = []
    for bit in freq_bits:
        if not any(bit.lower() in p.lower() for p in pieces):
            pieces.append(bit)
    if cd_bit and not any("cooldown" in p.lower() for p in pieces):
        pieces.append(cd_bit)
    for s in strain_bits:
        if s and not any(s.lower() in p.lower() for p in pieces):
            pieces.append(s)
    if not pieces and cost_core:
        return cost_core if cost_core.endswith(".") else cost_core + "."
    if not pieces:
        return "Short recovery after use."
    return "; ".join(pieces) + "."


def repair_ability_cross_field_consistency(ability: dict[str, Any]) -> dict[str, Any]:
    """Auto-fix common timing contradictions on a single ability.

    Preference when description has use frequency and cost has a shorter recharge:
    - Keep effect + duration in description
    - Move frequency + recharge together into cost (player-readable, one place of truth)
    """
    if not isinstance(ability, dict):
        return {}
    out = normalize_ability_lock_and_prerequisites(ability)
    desc = str(out.get("description") or "").strip()
    cost = str(out.get("cost") or "").strip()
    check = ability_cross_field_fact_check(out)
    d_facts = extract_ability_timing_facts(desc)
    c_facts = extract_ability_timing_facts(cost)

    fails = set(check.get("hard_fail") or [])
    # Always strip usage limits from description when present (even if check somehow passed)
    needs_strip = bool(d_facts.get("has_usage_limit_language")) or bool(
        fails
        & {
            "use_limit_vs_recharge_mismatch",
            "use_period_conflict_desc_vs_cost",
            "conflicting_use_frequency_desc_vs_cost",
            "uses_per_day_conflict",
            "recharge_conflict_desc_vs_cost",
            "usage_limits_embedded_in_description",
            "once_per_rank_missing_from_cost",
        }
    )

    if needs_strip:
        cleaned = _strip_usage_limits_from_description(desc)
        if cleaned and cleaned != desc:
            out["description"] = cleaned
        out["cost"] = _unified_cost_from_desc_and_cost(
            desc, cost, d_facts, c_facts
        )
        if out.get("cost") and str(out.get("cost")).lower() not in {"no cost", "model decides"}:
            out["cost_mode"] = "custom"

        # Sync structured resource_cost from unified timing + stamina %
        try:
            from app.player_resources import merge_text_cost

            # The unified cost text's stated amounts ("2 energy; 3 mana") go
            # into the structured cost too, not just its cooldown, so the card
            # and the charge agree from the start (playtest #80).
            rc = merge_text_cost(out.get("resource_cost"), out.get("cost"))
            rech = d_facts.get("recharge_minutes")
            if rech is None:
                rech = c_facts.get("recharge_minutes")
            # Re-read after unify
            u_facts = extract_ability_timing_facts(str(out.get("cost") or ""))
            if u_facts.get("recharge_minutes") is not None:
                rech = u_facts["recharge_minutes"]
            if rech is not None and _int_safe(rc.get("cooldown_minutes"), 0) == 0:
                rc["cooldown_minutes"] = max(0, int(round(float(rech))))
            pct = u_facts.get("stamina_pct") or d_facts.get("stamina_pct") or c_facts.get("stamina_pct")
            if pct and _int_safe(rc.get("energy"), 0) == 0:
                # Map % of a 20 baseline pool → absolute energy cost (min 1)
                rc["energy"] = max(1, int(round(20 * float(pct) / 100.0)))
            out["resource_cost"] = rc
        except Exception:
            pass

    # Duration longer than recharge: shorten description duration note is risky;
    # instead append clarification to cost that recharge starts after the effect ends.
    if "duration_longer_than_recharge" in fails:
        c = str(out.get("cost") or "").rstrip(".")
        if c and "after the effect ends" not in c.lower():
            out["cost"] = c + ". Recharge begins after the effect ends."
        # Soft: also strip nothing; if still failing, quality gate will deny for LLM rewrite.

    return out


def _int_safe(v: Any, default: int = 0) -> int:
    try:
        return int(float(v))
    except (TypeError, ValueError):
        return default


def evaluate_ability_quality(
    ability: dict[str, Any] | None,
    *,
    existing: list[dict[str, Any]] | None = None,
    sibling_names: set[str] | None = None,
    one_skillish: bool = False,
    origin: str = "",
    require_strong_math: bool = True,
) -> dict[str, Any]:
    """Score one power for playability + stability. ok=False means quality-deny."""
    hard: list[str] = []
    soft: list[str] = []
    score = 100
    if not isinstance(ability, dict):
        return {"ok": False, "score": 0, "hard_fail": ["not_an_object"], "soft": [], "ability": {}}

    name = str(ability.get("name") or "").strip()
    desc = str(ability.get("description") or "").strip()
    cost = str(ability.get("cost") or "").strip()
    prereq = str(ability.get("prerequisites") or ability.get("prerequisite") or "").strip()
    math_text = str(ability.get("growth_math") or "").strip()
    power_type = str(ability.get("power_type") or "").strip().lower()
    locked = bool(ability.get("locked"))

    # --- name ---
    if len(name) < 2:
        hard.append("name_missing")
        score -= 40
    elif len(name) > 80:
        hard.append("name_too_long")
        score -= 15
    elif name.lower() in {"ability", "power", "skill", "special ability", "seed", "passive", "active"}:
        hard.append("name_generic")
        score -= 35
    if name and ability_name_has_numeric_junk(name):
        hard.append("name_numeric_suffix")
        score -= 30
    if name and is_overused_seed_domain(name):
        hard.append("name_overused_domain")
        score -= 30
    sib = sibling_names or set()
    if name and name.lower() in {s.lower() for s in sib if s}:
        hard.append("name_duplicate_in_batch")
        score -= 25
    for ex in existing or []:
        if isinstance(ex, dict) and str(ex.get("name") or "").strip().lower() == name.lower() and name:
            hard.append("name_matches_existing")
            score -= 25
            break

    # --- description ---
    if len(desc) < 36:
        hard.append("description_too_short")
        score -= 30
    elif len(desc) < 55:
        soft.append("description_thin")
        score -= 8
    # 8B failure mode: description is a copy of the name (or a keyword dump)
    name_key = re.sub(r"\s+", " ", name).strip().lower()
    desc_key = re.sub(r"\s+", " ", desc).strip().lower()
    if name_key and desc_key and name_key == desc_key:
        hard.append("description_equals_name")
        score -= 40
    if name and ("," in name or ";" in name) and len(name) > 28:
        hard.append("name_looks_like_keyword_dump")
        score -= 20
    if desc and len(desc.split()) <= 6 and len(desc) < 48:
        hard.append("description_keyword_stub")
        score -= 25
    if _ABILITY_VAGUE_DESC.search(desc):
        hard.append("description_vague_cliche")
        score -= 25
    if _ABILITY_META_LEAK.search(desc):
        hard.append("description_leaks_design_meta")
        score -= 35
    if desc and not _ABILITY_ACTION_HINT.search(desc):
        hard.append("description_no_playable_hook")
        score -= 20
    if _ABILITY_FREE_GOD.search(desc) or _ABILITY_FREE_GOD.search(cost):
        hard.append("description_or_cost_unstable_godmode")
        score -= 40
    # Generic template leftovers
    if re.search(r"barely useful at f rank;\s*practice and risk compound", desc, re.I):
        hard.append("description_template_boilerplate")
        score -= 20
    if re.search(r"fatigue,\s*strain,\s*or a short aftereffect when forced", cost, re.I):
        soft.append("cost_generic_template")
        score -= 8
    # Banned: "spend 1 hour each day/dawn in [place] to maintain this ability"
    if _ABILITY_MAINTENANCE_HOUR_TEMPLATE.search(cost) or _ABILITY_MAINTENANCE_HOUR_TEMPLATE.search(desc):
        hard.append("cost_maintenance_hour_template")
        score -= 35
    if re.search(
        r"\byou must spend\s+\d+\s*hours?\s+each\s+(day|dawn|dusk|night)\b",
        cost,
        re.I,
    ):
        hard.append("cost_must_spend_hours_each_day")
        score -= 30
    # Obscure is fine; pure nonsense with no who/what/when fails above.

    # --- growth math ---
    if _engine_grown(ability):
        pass  # written by app/ability_growth.py from the seed; consistent by construction
    elif require_strong_math or one_skillish or power_type in {"compounding", "soft_cap", "breakthrough"}:
        if not _ability_has_calculable_math(math_text):
            hard.append("growth_math_not_calculable")
            score -= 35
        else:
            # Soft stability: should mention rank path or XP somehow for compounding
            low = math_text.lower()
            if one_skillish or power_type == "compounding":
                if not any(k in low for k in ("rank", "xp", "level", "threshold")):
                    soft.append("growth_math_missing_rank_or_xp_path")
                    score -= 10
                if not any(k in low for k in ("soft", "break", "cap", "s/ss", "sss", "late")):
                    soft.append("growth_math_weak_late_game_path")
                    score -= 6
    elif math_text and not _ability_has_calculable_math(math_text):
        soft.append("growth_math_weak")
        score -= 12

    # --- cost ---
    cost_l = cost.lower()
    freeish = (not cost) or cost_l in {"none", "no cost", "free", "n/a", "-", "0"}
    if power_type == "passive":
        if not cost:
            # Passiveives may omit cost; stamp a stable default later if needed
            soft.append("passive_cost_empty_ok")
        elif freeish:
            soft.append("passive_no_cost")
    else:
        if freeish and one_skillish:
            soft.append("active_seed_should_have_strain_cost")
            score -= 8
        if freeish and not one_skillish and power_type not in {"flat", ""}:
            soft.append("active_missing_meaningful_cost")
            score -= 10
        if not cost:
            hard.append("cost_missing")
            score -= 15
    if cost and len(cost) > 280:
        soft.append("cost_too_long")
        score -= 5

    # --- prerequisites vs locked / origin ---
    origin_l = (origin or "").lower()
    prereq_norm = normalize_ability_prerequisites(prereq)
    if prereq_norm != prereq:
        soft.append("prereq_placeholder_form")
        score -= 4
        prereq = prereq_norm
    # Literal "[]" / empty JSON must never ship as a prerequisite
    if prereq.strip() in {"[]", "{}"} or re.fullmatch(r"\[\s*\]", prereq or ""):
        hard.append("prereq_json_placeholder")
        score -= 25
    if locked and len(prereq) < 8:
        hard.append("locked_without_prerequisites")
        score -= 20
    if origin_l == "acquired" and locked and len(prereq) < 8:
        hard.append("acquired_locked_needs_prereq")
        score -= 10
    if origin_l == "innate" and locked and "remnant" not in prereq.lower() and "awaken" not in prereq.lower():
        soft.append("innate_locked_odd")
        score -= 5
    # Mild utility powers should not be locked behind empty/placeholder prereqs
    strength = estimate_ability_opening_strength(ability)
    if strength == "mild" and locked and len(prereq) < 8:
        hard.append("mild_power_locked_without_real_prereq")
        score -= 18
    if prereq and len(prereq) > 480:
        soft.append("prereq_too_long")
        score -= 4

    # --- power_type ---
    if power_type and power_type not in _VALID_POWER_TYPES:
        soft.append("power_type_unknown")
        score -= 6
    if one_skillish and power_type and power_type not in {"compounding", "passive", "soft_cap", "breakthrough", ""}:
        soft.append("power_type_odd_for_seed")
        score -= 4

    # --- cross-field fact check (description ↔ cost ↔ math) ---
    xf = ability_cross_field_fact_check(ability)
    for fail in xf.get("hard_fail") or []:
        hard.append(str(fail))
        score -= 22
    for warn in xf.get("soft") or []:
        soft.append(str(warn))
        score -= 6

    score = max(0, min(100, score))
    # Hard fails always deny; otherwise require a solid score.
    ok = not hard and score >= 62
    return {
        "ok": ok,
        "score": score,
        "hard_fail": hard,
        "soft": soft,
        "name": name,
        "ability": ability,
        "cross_field": xf.get("details") or {},
    }


def quality_gate_abilities(
    abilities: list[Any] | None,
    *,
    existing: list[Any] | None = None,
    one_skillish: bool = False,
    origin: str = "",
    require_strong_math: bool = True,
    auto_repair: bool = True,
) -> dict[str, Any]:
    """Verify a whole ability batch. All entries must pass for ok=True."""
    existing_clean = [a for a in (existing or []) if isinstance(a, dict)]
    raw_list = [a for a in (abilities or []) if isinstance(a, dict)]
    if not raw_list:
        return {
            "ok": False,
            "score": 0,
            "abilities": [],
            "reports": [],
            "denial_summary": ["empty_ability_list"],
        }
    reports: list[dict[str, Any]] = []
    names_seen: set[str] = set()
    denial_summary: list[str] = []
    scores: list[int] = []
    repaired_list: list[dict[str, Any]] = []
    for ab in raw_list:
        candidate = dict(ab)
        # Strip "Salt Circle 52" style junk before quality scoring
        if candidate.get("name"):
            cleaned_name = sanitize_ability_name(candidate.get("name"))
            if cleaned_name:
                candidate["name"] = cleaned_name
        if auto_repair:
            candidate = normalize_ability_lock_and_prerequisites(candidate, origin=origin)
            candidate = repair_ability_cross_field_consistency(candidate)
            # Repair already calls normalize, but re-apply origin-aware lock policy after timing fixes
            candidate = normalize_ability_lock_and_prerequisites(candidate, origin=origin)
        else:
            candidate["prerequisites"] = normalize_ability_prerequisites(
                candidate.get("prerequisites") or candidate.get("prerequisite")
            )
        rep = evaluate_ability_quality(
            candidate,
            existing=existing_clean,
            sibling_names=names_seen,
            one_skillish=one_skillish,
            origin=origin,
            require_strong_math=require_strong_math,
        )
        # If still failing only on cross-field, keep repaired text for retry prompts.
        reports.append(rep)
        scores.append(int(rep.get("score") or 0))
        repaired_list.append(candidate if rep.get("ok") else candidate)
        n = str(candidate.get("name") or ab.get("name") or "").strip()
        if n:
            names_seen.add(n)
        if not rep.get("ok"):
            denial_summary.append(
                f"{n or '?'}: " + ", ".join(rep.get("hard_fail") or rep.get("soft") or ["low_score"])
            )
    avg = int(round(sum(scores) / max(1, len(scores))))
    all_ok = all(r.get("ok") for r in reports)
    # Batch variety: two near-identical descriptions fail the gate.
    descs = [
        re.sub(r"\s+", " ", str(a.get("description") or "").lower())[:80]
        for a in repaired_list
    ]
    if len(descs) >= 2 and len(set(descs)) < len(descs):
        all_ok = False
        denial_summary.append("batch_duplicate_descriptions")
    # Near-duplicates (same lane / similar fiction) — not only exact string clones
    near_pairs = find_near_duplicate_pairs(repaired_list, existing=existing_clean)
    if near_pairs:
        all_ok = False
        top = near_pairs[0]
        denial_summary.append(
            "batch_near_duplicate_abilities:"
            f"{top.get('names')}:{top.get('score')}"
        )
    # Batch cost variety: reject clone costs (meditation-hour spam, identical shapes).
    cost_fps = [_cost_structure_fingerprint(str(a.get("cost") or "")) for a in repaired_list]
    cost_fps_nonzero = [fp for fp in cost_fps if fp]
    if len(cost_fps_nonzero) >= 2:
        unique_costs = set(cost_fps_nonzero)
        if len(unique_costs) == 1:
            all_ok = False
            denial_summary.append("batch_identical_cost_structure")
        elif len(repaired_list) >= 3 and len(unique_costs) < max(2, (len(repaired_list) + 1) // 2):
            all_ok = False
            denial_summary.append("batch_low_cost_variety")
        # Specific ban: 2+ maintenance-hour templates in one roll
        maint_hits = sum(1 for fp in cost_fps_nonzero if fp == "MAINTAIN_HOUR_ENV_DAILY")
        if maint_hits >= 2:
            all_ok = False
            denial_summary.append("batch_maintenance_hour_spam")
        # Specific ban: 2+ "1 hour meditation to recharge" (with or without once-per-X)
        med_hits = sum(
            1
            for fp in cost_fps_nonzero
            if fp
            in {
                "HOUR_MEDITATION_RECHARGE",
                "ONCE_PER_X_PLUS_HOUR_MEDITATION_RECHARGE",
                "HOUR_RITUAL_RECHARGE",
                "ONCE_DAY_PLUS_HOUR",
            }
        )
        if med_hits >= 2:
            all_ok = False
            denial_summary.append("batch_meditation_hour_recharge_spam")
    # Prerequisite variety (same "mentor or field discovery" on every card is weak)
    prereq_fps = [
        _prereq_fingerprint(str(a.get("prerequisites") or ""))
        for a in repaired_list
        if str(a.get("prerequisites") or "").strip()
    ]
    generic_prereq_hits = sum(1 for fp in prereq_fps if str(fp).startswith("GENERIC_"))
    if len(prereq_fps) >= 2 and (len(set(prereq_fps)) == 1 or generic_prereq_hits >= 2):
        try:
            repaired_list = diversify_ability_prerequisites(repaired_list, force=True, origin=origin)
            prereq_fps = [
                _prereq_fingerprint(str(a.get("prerequisites") or ""))
                for a in repaired_list
                if str(a.get("prerequisites") or "").strip()
            ]
        except Exception:
            pass
        if len(prereq_fps) >= 2 and len(set(prereq_fps)) == 1:
            all_ok = False
            denial_summary.append("batch_identical_prerequisites")
        elif generic_prereq_hits >= 2 and sum(
            1 for fp in prereq_fps if str(fp).startswith("GENERIC_")
        ) >= 2:
            # Diversify failed to break generics — soft deny for retry
            all_ok = False
            denial_summary.append("batch_generic_prerequisite_spam")
    return {
        "ok": all_ok,
        "score": avg,
        # Prefer auto-repaired text (unified cost/use limits) even when later denials remain.
        "abilities": repaired_list,
        "reports": reports,
        "denial_summary": denial_summary,
        "auto_repaired": auto_repair,
        "near_duplicate_pairs": near_pairs[:8] if near_pairs else [],
    }


# Word-only name variants when a seed domain collides — never bare integers (no "Salt Circle 52").
_ABILITY_NAME_PREFIXES = (
    "Deep",
    "Quiet",
    "Ashen",
    "Iron",
    "Pale",
    "Hollow",
    "Bright",
    "Rough",
    "Still",
    "Cold",
    "Soft",
    "Wild",
)
_ABILITY_NAME_SUFFIXES = (
    "Mark",
    "Craft",
    "Edge",
    "Rite",
    "Sense",
    "Thread",
    "Ward",
    "Hand",
    "Step",
    "Breath",
    "Line",
    "Knack",
)


def sanitize_ability_name(name: Any) -> str:
    """Strip accidental numeric suffixes from ability names (e.g. 'Salt Circle 52' → 'Salt Circle')."""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    if not text:
        return ""
    # Order matters: strip "Variant 7" / "(2)" before bare trailing digits.
    text = re.sub(r"\s+Variant\s+\d{1,3}$", "", text, flags=re.I)
    text = re.sub(r"\s*\(\d{1,3}\)\s*$", "", text)
    # Retry wording the model copies into the name: "Eclipse Sigil (Reinvented)".
    text = re.sub(
        r"\s*[\(\[](?:re-?invented|revised|reworked|new|alt(?:ernate)?|v\d+|version \d+|remix|updated|variant)[\)\]]\s*$",
        "",
        text,
        flags=re.I,
    )
    # "Salt Circle 52", "Name Whisper 40", "Lamp Glare 87"
    text = re.sub(r"\s+\d{1,3}$", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:100]


def ability_name_has_numeric_junk(name: str) -> bool:
    """True if the display name ends with a bare number / Variant N / (N)."""
    text = re.sub(r"\s+", " ", str(name or "").strip())
    if re.search(r"\s+\d{1,3}$", text):
        return True
    if re.search(r"\s+Variant\s+\d{1,3}$", text, re.I):
        return True
    if re.search(r"\s*\(\d{1,3}\)\s*$", text):
        return True
    return False


def _unique_ability_display_name(
    base: str,
    forbidden_names: set[str] | list[str] | None,
    *,
    world_style: str = "",
    salt: str = "",
) -> str:
    """
    Return a player-facing ability name that is not in forbidden_names.
    Never appends bare integers. Prefers alternate seed domains, then word variants.
    """
    from app.setup_composer import pick_seed_skill_domain, seed_skill_domain_names

    forbidden = {
        re.sub(r"\s+", " ", str(f or "").strip().lower())
        for f in (forbidden_names or [])
        if str(f or "").strip()
    }
    # Also treat numbered clones of a base as taken (Salt Circle 12 blocks Salt Circle)
    forbidden_bases = {re.sub(r"\s+\d{1,3}$", "", f).strip() for f in forbidden if f}

    def _taken(n: str) -> bool:
        key = re.sub(r"\s+", " ", str(n or "").strip().lower())
        if not key:
            return True
        if key in forbidden or key in forbidden_bases:
            return True
        # Exact match only — do not use substring "name in forbidden" (false positives)
        return False

    clean_base = sanitize_ability_name(base) or "Quiet Craft"
    if not _taken(clean_base):
        return clean_base[:100]

    # Try several fresh seed domains
    avoid = list(forbidden) + [clean_base]
    for i in range(12):
        dom = pick_seed_skill_domain(
            avoid=avoid,
            world_style=world_style,
            salt=f"{salt}|uniq|{i}|{time.time_ns()}",
        )
        cand = sanitize_ability_name(str(dom.get("name") or ""))
        if cand and not _taken(cand):
            return cand[:100]
        if cand:
            avoid.append(cand)

    # Word-only variants of the cleaned base
    words = clean_base.split()
    short = " ".join(words[:2]) if words else clean_base
    for prefix in random.sample(list(_ABILITY_NAME_PREFIXES), k=len(_ABILITY_NAME_PREFIXES)):
        cand = f"{prefix} {short}".strip()
        if not _taken(cand):
            return cand[:100]
    for suffix in random.sample(list(_ABILITY_NAME_SUFFIXES), k=len(_ABILITY_NAME_SUFFIXES)):
        cand = f"{short} {suffix}".strip()
        if not _taken(cand):
            return cand[:100]

    # Last resort: uncommon two-word combo from seed name halves (still no digits)
    pool_names = [n for n in seed_skill_domain_names() if n and not _taken(n)]
    if pool_names:
        return random.choice(pool_names)[:100]
    # Extremely rare full exhaustion
    return f"{random.choice(_ABILITY_NAME_PREFIXES)} {random.choice(_ABILITY_NAME_SUFFIXES)}"[:100]


def _local_remake_ability(
    *,
    forbidden_names: set[str],
    origin: str = "",
    world_style: str = "",
    magic_level: str = "",
    race_magic_enabled: Any = None,
) -> dict[str, Any]:
    """Deterministic distinct ability when LLM rework/remake fails."""
    from app.setup_composer import player_facing_domain_description, pick_seed_skill_domain

    avoid = [n for n in forbidden_names if n]
    dom = pick_seed_skill_domain(
        avoid=avoid,
        world_style=world_style,
        magic_level=magic_level,
        race_magic_enabled=race_magic_enabled,
        salt=f"dedupe_remake|{time.time_ns()}|{random.randint(1, 99999)}",
    )
    name = _unique_ability_display_name(
        str(dom.get("name") or "Quiet Craft"),
        forbidden_names,
        world_style=world_style,
        salt=f"local_remake|{time.time_ns()}",
    )
    # If we had to rename away from the domain, keep description from domain but name unique
    desc = player_facing_domain_description(dom)
    ab = {
        "name": name,
        "description": desc,
        "locked": origin == "acquired",
        "prerequisites": (
            pick_default_prereq({"name": name}, index=random.randint(0, 20), origin=origin)
            if origin == "acquired"
            else ""
        ),
        "cost": random.choice(
            [
                "A brief headache and ringing in the ears",
                "One point of fatigue until you rest or eat",
                "Numb fingers / shaky hands for a few minutes",
                "Leaves you socially flat — harder to charm for a short while",
            ]
        ),
        "growth_math": random.choice(GROWTH_MATH_SAMPLES),
        "power_type": "compounding" if origin == "acquired" else "linear",
        "_seed_pool": True,  # from the domain pool, not the model: never learned
        "_dedupe_source": "local_remake",
    }
    return normalize_ability_lock_and_prerequisites(ab, origin=origin)


def _llm_rework_or_remake_ability(
    *,
    weaker: dict[str, Any],
    keepers: list[dict[str, Any]],
    mode: str,
    origin: str = "",
    world_style: str = "",
    one_skillish: bool = False,
) -> dict[str, Any] | None:
    """Ask the model to rework (modify) or fully remake a near-duplicate ability."""
    mode_l = "remake" if str(mode).lower().startswith("remake") else "rework"
    forbidden = [str(k.get("name") or "").strip() for k in keepers if isinstance(k, dict)]
    forbidden = [n for n in forbidden if n]
    prompt = {
        "task": (
            f"{'REMAKE' if mode_l == 'remake' else 'REWORK'} one special ability so it is not a near-duplicate "
            "of the keepers. Output must feel mechanically and fictionally distinct."
        ),
        "mode": mode_l,
        "weaker_ability": {
            "name": weaker.get("name"),
            "description": weaker.get("description"),
            "cost": weaker.get("cost"),
            "prerequisites": weaker.get("prerequisites"),
            "growth_math": weaker.get("growth_math"),
            "power_type": weaker.get("power_type"),
            "locked": weaker.get("locked"),
        },
        "keepers_do_not_copy": [
            {
                "name": k.get("name"),
                "description": str(k.get("description") or "")[:220],
                "power_type": k.get("power_type"),
                "effect_lanes": sorted(_ability_effect_lanes(k)),
            }
            for k in keepers
            if isinstance(k, dict)
        ],
        "forbidden_names": forbidden,
        "ability_origin": origin,
        "world_style": world_style,
        "rules": [
            "Return JSON only: {\"ability\": {name, description, locked, prerequisites, cost, power_type, growth: {pace, start, grows}}}.",
            "Change the core action and domain — not just rename synonyms of the same power.",
            "If mode is rework: keep a thin thematic link if possible, but different verb, limit, and payoff.",
            "If mode is remake: invent a wholly new power in a different effect lane than keepers.",
            "Description must be concrete playable prose (≥1 clear action), not equal to the name.",
            "power_type is a growth type; growth is words only (pace slow|steady|fast, start weak|ordinary|strong, grows). Never write growth math.",
            "Cost must be real and not clone keeper cost structures.",
            "Never reuse forbidden_names or paraphrase keeper descriptions.",
        ],
        "preferred_lanes_if_remake": [
            lane
            for lane in _ABILITY_EFFECT_LANES
            if lane not in set().union(*(_ability_effect_lanes(k) for k in keepers if isinstance(k, dict)))
        ][:6],
    }
    try:
        raw = _chat_json(
            "Return JSON only. One distinct ability. No explanations.",
            json.dumps(prompt, ensure_ascii=True),
            timeout=_model_timeout(30, 150, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
            phase=f"setup_ability_dedupe_{mode_l}",
            max_tokens=500,
        )
    except Exception:
        return None
    ab = None
    if isinstance(raw, dict):
        if isinstance(raw.get("ability"), dict):
            ab = raw["ability"]
        elif isinstance(raw.get("special_abilities"), list) and raw["special_abilities"]:
            cand = raw["special_abilities"][0]
            if isinstance(cand, dict):
                ab = cand
        elif raw.get("name") or raw.get("description"):
            ab = raw
    if not isinstance(ab, dict):
        return None
    cleaned = normalize_ability_lock_and_prerequisites(dict(ab), origin=origin)
    cleaned = repair_ability_cross_field_consistency(cleaned)
    cleaned = normalize_ability_lock_and_prerequisites(cleaned, origin=origin)
    # Engine growth from the seed; the branch re-renders with the world's rank_scale at the end.
    cleaned = engine_ability_growth([cleaned], {})[0]
    # Quality solo check (soft math for non-seed unless one_skillish)
    rep = evaluate_ability_quality(
        cleaned,
        existing=keepers,
        sibling_names={str(k.get("name") or "") for k in keepers if isinstance(k, dict)},
        one_skillish=one_skillish,
        origin=origin,
        require_strong_math=bool(one_skillish),
    )
    if not rep.get("ok"):
        return None
    # Must be distinct from keepers
    for k in keepers:
        if ability_similarity_score(cleaned, k) >= ABILITY_NEAR_DUP_THRESHOLD:
            return None
    cleaned["_dedupe_source"] = mode_l
    return cleaned


def ensure_distinct_abilities(
    abilities: list[Any] | None,
    *,
    existing: list[Any] | None = None,
    origin: str = "",
    one_skillish: bool = False,
    world_style: str = "",
    magic_level: str = "",
    race_magic_enabled: Any = None,
    max_rounds: int = ABILITY_DEDUPE_MAX_ROUNDS,
    use_llm: bool = True,
) -> dict[str, Any]:
    """
    Cross-check a batch for duplicates / near-duplicates.

    For each near-pair: rework the weaker ability; if still similar, remake entirely;
    re-check against the full set; rinse and repeat until clean or rounds exhausted.
    """
    items: list[dict[str, Any]] = [dict(a) for a in (abilities or []) if isinstance(a, dict)]
    existing_clean = [a for a in (existing or []) if isinstance(a, dict)]
    log: list[dict[str, Any]] = []
    if len(items) + len(existing_clean) < 2:
        return {"abilities": items, "ok": True, "rounds": 0, "log": log, "pairs_remaining": []}

    for round_i in range(1, max(1, max_rounds) + 1):
        pairs = find_near_duplicate_pairs(items, existing=existing_clean)
        if not pairs:
            return {
                "abilities": items,
                "ok": True,
                "rounds": round_i - 1,
                "log": log,
                "pairs_remaining": [],
            }
        pair = pairs[0]
        weaker_i = int(pair["weaker_index"])
        if weaker_i < 0 or weaker_i >= len(items):
            break
        weaker = items[weaker_i]
        keepers = [ab for idx, ab in enumerate(items) if idx != weaker_i] + existing_clean
        forbidden = {str(k.get("name") or "").strip() for k in keepers if str(k.get("name") or "").strip()}
        forbidden.add(str(weaker.get("name") or "").strip())

        entry: dict[str, Any] = {
            "round": round_i,
            "pair": pair.get("names"),
            "score": pair.get("score"),
            "weaker": weaker.get("name"),
            "actions": [],
        }

        replacement: dict[str, Any] | None = None
        if use_llm:
            replacement = _llm_rework_or_remake_ability(
                weaker=weaker,
                keepers=keepers,
                mode="rework",
                origin=origin,
                world_style=world_style,
                one_skillish=one_skillish,
            )
            entry["actions"].append("llm_rework" if replacement else "llm_rework_failed")
            if replacement:
                # still similar?
                still = any(
                    ability_similarity_score(replacement, k) >= ABILITY_NEAR_DUP_THRESHOLD for k in keepers
                )
                if still:
                    entry["actions"].append("rework_still_similar")
                    replacement = None

        if replacement is None and use_llm:
            replacement = _llm_rework_or_remake_ability(
                weaker=weaker,
                keepers=keepers,
                mode="remake",
                origin=origin,
                world_style=world_style,
                one_skillish=one_skillish,
            )
            entry["actions"].append("llm_remake" if replacement else "llm_remake_failed")
            if replacement and any(
                ability_similarity_score(replacement, k) >= ABILITY_NEAR_DUP_THRESHOLD for k in keepers
            ):
                entry["actions"].append("remake_still_similar")
                replacement = None

        if replacement is None:
            replacement = _local_remake_ability(
                forbidden_names=forbidden,
                origin=origin,
                world_style=world_style,
                magic_level=magic_level,
                race_magic_enabled=race_magic_enabled,
            )
            entry["actions"].append("local_remake")
            # Still colliding: draw other seeds. This used to rename the card
            # after a different seed and append "Focuses on a different
            # practical niche than the character's other powers." -- Academy got
            # "Salt Taste" that writes a clean line and "Heat Tolerance" that
            # angles a mirror. A name always stays with its own description.
            tried = set(forbidden) | {str(replacement.get("name") or "")}
            for _attempt in range(6):
                if not any(ability_similarity_score(replacement, k) >= ABILITY_NEAR_DUP_THRESHOLD for k in keepers):
                    break
                replacement = _local_remake_ability(
                    forbidden_names=tried,
                    origin=origin,
                    world_style=world_style,
                    magic_level=magic_level,
                    race_magic_enabled=race_magic_enabled,
                )
                tried.add(str(replacement.get("name") or ""))
                entry["actions"].append("local_remake_redraw")

        # Always sanitize numeric junk on the way out of a remake
        if isinstance(replacement, dict):
            replacement["name"] = sanitize_ability_name(replacement.get("name")) or str(
                replacement.get("name") or "Quiet Craft"
            )[:100]
        items[weaker_i] = replacement
        entry["result_name"] = replacement.get("name")
        log.append(entry)

    pairs_left = find_near_duplicate_pairs(items, existing=existing_clean)
    return {
        "abilities": items,
        "ok": not pairs_left,
        "rounds": max_rounds,
        "log": log,
        "pairs_remaining": pairs_left[:6],
    }


def evaluate_custom_skills_quality(
    text: str,
    *,
    abilities: list[Any] | None = None,
    one_skillish: bool = False,
) -> dict[str, Any]:
    """Quality-check custom_skills prose (especially weak-seed / OP frames)."""
    raw = str(text or "").strip()
    hard: list[str] = []
    soft: list[str] = []
    score = 100
    if not raw:
        return {"ok": False, "score": 0, "hard_fail": ["empty"], "soft": []}
    low = raw.lower()
    # Still a skeleton frame — not expanded fiction.
    if "op_mc_frame" in low or "one_skill_frame" in low:
        if len(raw) < 160 or "weak seed skill:" not in low:
            hard.append("still_skeleton_frame")
            score -= 40
    if one_skillish:
        if "weak seed skill:" not in low and "seed skill" not in low:
            # Align with first ability name if present
            a0 = ""
            if isinstance(abilities, list) and abilities and isinstance(abilities[0], dict):
                a0 = str(abilities[0].get("name") or "").strip()
            if not a0 or a0.lower() not in low:
                hard.append("missing_named_seed")
                score -= 25
        if is_overused_seed_domain(raw[:80]) or any(
            bad in low for bad in ("observation", "ropework", "knot-work", "lie detection", "barter")
        ):
            # Only hard-fail if the *seed name* is overused, not if banned words appear in ban list
            m = re.search(r"weak\s+seed\s+skill\s*:\s*([A-Za-z][A-Za-z0-9 \-]{1,40})", raw, re.I)
            if m and is_overused_seed_domain(m.group(1)):
                hard.append("seed_overused_domain")
                score -= 30
        if len(raw) < 100:
            hard.append("custom_skills_too_thin")
            score -= 20
    if len(raw) > 4000:
        soft.append("custom_skills_very_long")
        score -= 5
    score = max(0, min(100, score))
    return {"ok": not hard and score >= 60, "score": score, "hard_fail": hard, "soft": soft}


def _fallback_custom_skills_from_domain(
    current_setup: dict[str, Any],
    *,
    domain: dict[str, str] | None = None,
) -> str:
    """Last-resort custom_skills string after quality denials — uses seed pool."""
    abilities = current_setup.get("special_abilities") if isinstance(current_setup.get("special_abilities"), list) else []
    name = ""
    if abilities and isinstance(abilities[0], dict):
        name = str(abilities[0].get("name") or "").strip()
    if not name or is_overused_seed_domain(name):
        dom = domain or pick_seed_skill_domain(
            world_style=str(current_setup.get("world_style") or ""),
            magic_level=str(current_setup.get("magic_level") or ""),
            race_magic_enabled=current_setup.get("race_magic_enabled"),
            salt=f"cs_fallback|{time.time_ns()}",
        )
        name = str(dom.get("name") or "Digging")
        # Use clean hint only (never prompt_hint with tier/lane tags).
        hint = str(dom.get("hint") or "a thin practical edge").strip().rstrip(".")
        req = str(dom.get("requires") or "")
        late = str(dom.get("compounds_to") or "late-domain mastery")
    else:
        hint = "weak practical expression of the seed ability"
        req = ""
        late = "late compounding mastery of this domain"
    parts = [
        f"weak seed skill: {name}",
        "near-useless rank F / level 1",
        hint,
        f"works best with {req}" if req else "no free combat kit at Start",
        "track ranks via system UI if on else DM notes",
        "XP from practice, mentors, risk, and breakthroughs",
        f"late path: {late}",
        "passives OK as domain expressions later",
        "more powers may unlock in play not at Start",
    ]
    return ", ".join(p for p in parts if p)[:1200]


def _ability_quality_retry_prompt(
    *,
    denied: dict[str, Any],
    existing: list[Any],
    origin: str,
    intent_plan: dict[str, Any],
    attempt: int,
    count_min: int,
    count_max: int,
) -> dict[str, Any]:
    """Prompt the model to invent again after a quality denial (not copy the pool)."""
    return {
        "task": (
            f"QUALITY DENIAL #{attempt}: previous special_abilities failed the quality gate. "
            "Invent NEW original powers — exhaust fresh ideas. Do not copy catalog seed names "
            "unless you truly cannot invent (even then, reinvent the fiction)."
        ),
        "denial_summary": denied.get("denial_summary") or [],
        "failed_reports": [
            {
                "name": r.get("name"),
                "score": r.get("score"),
                "hard_fail": r.get("hard_fail"),
                "soft": r.get("soft"),
            }
            for r in (denied.get("reports") or [])[:6]
        ],
        "forbidden_abilities": existing,
        "ability_origin": origin,
        "count_min": count_min,
        "count_max": count_max,
        "field_intent": intent_slice_for_field(intent_plan, "special_abilities"),
        "quality_bar": {
            "name": "evocative, specific, not generic Ability/Power, not overused cliché domains",
            "description": "≥1 concrete playable hook (what you do / when / limit); no vague mystery power",
            "growth": "power_type growth type + growth {pace, start, grows} in words; the game computes the numbers",
            "cost": "meaningful strain/resource for actives; passives may be always-on with a drawback",
            "prerequisites": "required when locked=true; concrete unlock path",
            "stability": "no unlimited/omnipotent/auto-win wording",
            "cross_field_consistency": (
                "Description, cost and prerequisites must agree on use limits. "
                "Never say 'once per day' in description while cost says '1 hour to recharge' — "
                "put frequency + recharge together in cost, or use the same period in both fields."
            ),
        },
        "ban_overused_domains": sorted(OVERUSED_SEED_DOMAINS),
        "return_shape": {
            "special_abilities": [
                {
                    "name": "original ability name",
                    "description": "concrete playable base description",
                    "locked": False,
                    "prerequisites": "",
                    "cost": "concrete cost or drawback",
                    "power_type": "compounding|passive|linear|soft_cap|breakthrough|flat|item_bound",
                    "growth": {"pace": "slow|steady|fast", "start": "weak|ordinary|strong", "grows": "what gets stronger, a few words"},
                }
            ]
        },
        "rules": [
            "Return JSON only with special_abilities.",
            "Fix every hard_fail from failed_reports.",
            "Do not reuse forbidden_abilities names or paraphrase their descriptions.",
            "Invent domains freely (summon, necro, heal support, weapon-bound, tool rites, weird hybrid) — original first.",
            "Seed catalog names are last-resort inspiration only, not a menu to pick from.",
            "Never write growth math, ranks or XP numbers: give power_type and growth in words; the game computes them.",
            "If locked, prerequisites must be a real unlock sentence.",
            "FACT-CHECK TIMING: description and cost must agree on use limits. Prefer effect+duration in description; "
            "put frequency in cost when needed. Do NOT stamp every ability with the same meditation-hour recharge.",
            "If hard_fail includes use_limit_vs_recharge_mismatch, unify frequency and recharge for THAT ability only.",
            "If denial mentions batch_maintenance_hour_spam / batch_identical_cost_structure / batch_meditation_hour_recharge_spam: "
            "each ability MUST get a DIFFERENT cost shape. BANNED clone: 'Once per rank/day; 1 hour of meditation to recharge after use' on more than one power. "
            "Use varied costs: fatigue, reagent, social debt, tool wear, noise, once-per-scene breathlessness, nosebleed, heat drain — not identical meditation rituals.",
            "Across a multi-ability batch, costs and prerequisites must not be the same sentence with one noun swapped.",
        ],
    }


# Distinct cost shapes for batch diversification (never all meditation-hour clones).
_ABILITY_COST_VARIETY_POOL = (
    "A brief headache and ringing in the ears after use.",
    "One point of fatigue until you rest or eat.",
    "Numb fingers / shaky hands for a few minutes.",
    "Spends a small personal focus (candle, salt pinch, named tool scrap) when used.",
    "Leaves you socially flat — harder to charm for a short while.",
    "A nosebleed or iron taste if forced twice in a row.",
    "Makes a noticeable noise or scent; nearby people may investigate.",
    "Tool or cloth wear: one piece of gear frays or dulls slightly.",
    "Once per scene; short breathlessness after.",
    "Once per day; mild mental fog for ten minutes after.",
    "Costs a favor, coin, or small social debt when used in public.",
    "Drains body heat; you shiver until warmed.",
)


def diversify_ability_costs(
    abilities: list[Any] | None,
    *,
    force: bool = False,
    magic_ok: bool = True,
) -> list[dict[str, Any]]:
    """
    If two or more abilities share the same cost *structure* (especially the
    'Once per X; 1 hour meditation to recharge' clone), rewrite later costs
    to distinct pool entries. Deterministic — no LLM required.
    """
    if not isinstance(abilities, list):
        return []
    out: list[dict[str, Any]] = []
    seen_fps: list[str] = []
    pool_i = 0
    clone_templates = {
        "HOUR_MEDITATION_RECHARGE",
        "ONCE_PER_X_PLUS_HOUR_MEDITATION_RECHARGE",
        "HOUR_RITUAL_RECHARGE",
        "ONCE_DAY_PLUS_HOUR",
        "MAINTAIN_HOUR_ENV_DAILY",
        "ONCE_PER_RANK",
        "ONCE_PER_RANK_BREATH_STAMINA",
        "ONCE_PER_RANK_PLUS_SHORT_CD",
        "BREATH_CONTROL_STAMINA_DRAIN",
    }
    # Count meditation-family hits to know if we must diversify
    fps_all = [_cost_structure_fingerprint(str(a.get("cost") or "")) for a in abilities if isinstance(a, dict)]
    med_count = sum(1 for fp in fps_all if fp in clone_templates)
    identical = len(set(fp for fp in fps_all if fp)) <= 1 and len(fps_all) >= 2

    for ab in abilities:
        if not isinstance(ab, dict):
            continue
        next_ab = dict(ab)
        cost = str(next_ab.get("cost") or "").strip()
        fp = _cost_structure_fingerprint(cost)
        must_replace = False
        if force and fp in seen_fps and fp:
            must_replace = True
        if fp in seen_fps and fp:
            must_replace = True
        if med_count >= 2 and fp in clone_templates and seen_fps and any(s in clone_templates for s in seen_fps):
            # Keep first meditation cost; diversify the rest
            must_replace = True
        if identical and seen_fps:
            must_replace = True
        if must_replace or (not cost and str(next_ab.get("power_type") or "").lower() != "passive"):
            # Pick a pool cost not already used
            used_text = {str(x.get("cost") or "").strip().lower() for x in out}
            pick = None
            for _ in range(len(_ABILITY_COST_VARIETY_POOL)):
                cand = _ABILITY_COST_VARIETY_POOL[pool_i % len(_ABILITY_COST_VARIETY_POOL)]
                pool_i += 1
                if cand.lower() not in used_text:
                    pick = cand
                    break
            if pick is None:
                pick = f"{_ABILITY_COST_VARIETY_POOL[pool_i % len(_ABILITY_COST_VARIETY_POOL)]} (variant {pool_i})."
                pool_i += 1
            next_ab["cost"] = pick
            next_ab["_cost_diversified"] = True
            fp = _cost_structure_fingerprint(pick)
        if fp:
            seen_fps.append(fp)
        out.append(next_ab)
    # Also diversify structured resource_cost shapes (mana/energy/fatigue/CD)
    try:
        from app.player_resources import diversify_resource_costs

        # magic_ok arrives from the caller's setup. This used to read a per-ability
        # "_magic_level" key that nothing has ever written, so it evaluated False in
        # every world and the call compensated by passing a hardcoded True — which
        # left mana costs on abilities in worlds with magic switched off.
        out = diversify_resource_costs(out, magic_ok=magic_ok, force=force)
    except Exception:
        pass
    # Prerequisite variety (same mentor/field line on every card)
    try:
        out = diversify_ability_prerequisites(out, force=force)
    except Exception:
        pass
    return out


def _ensure_ability_growth_math(
    abilities: list[dict[str, Any]] | None,
    *,
    force_fill: bool = False,
) -> list[dict[str, Any]]:
    if not isinstance(abilities, list):
        return []
    out: list[dict[str, Any]] = []
    for ability in abilities:
        if not isinstance(ability, dict):
            continue
        next_ability = dict(ability)
        math_text = str(next_ability.get("growth_math") or "").strip()
        if _engine_grown(next_ability):
            next_ability["growth_math"] = math_text[:800]  # the engine's text; a flat gift has no digits
        elif force_fill or not _ability_has_calculable_math(math_text):
            next_ability["growth_math"] = random.choice(GROWTH_MATH_SAMPLES)
        else:
            next_ability["growth_math"] = math_text[:800]
        # Keep other string fields bounded
        for key, limit in (
            ("name", 100),
            ("description", 800),
            ("prerequisites", 500),
            ("cost", 300),
            ("growth_math", 800),
        ):
            if key in next_ability and next_ability[key] is not None:
                next_ability[key] = str(next_ability[key])[:limit]
        out.append(next_ability)
    return out


def _maybe_optimize_ability_growth_math(
    abilities: list[dict[str, Any]],
    *,
    intent_plan: dict[str, Any],
    current_setup: dict[str, Any],
) -> list[dict[str, Any]]:
    """Kept for its callers; growth math is the engine's (app/ability_growth.py), never a model rewrite."""
    ensured = _ensure_ability_growth_math(abilities, force_fill=False)
    # Growth is engine output now: the end of the ability branch re-derives every card's
    # growth_math from its seed (engine_ability_growth), so a model rewrite here would be
    # thrown away. This call used to run on every compounding roll; it no longer runs at all.
    return ensured


def fallback_setup_randomization(group: str, current: dict[str, Any] | None = None, reason: str = "") -> dict[str, Any] | None:
    if group.startswith(("text:", "optimize:")):
        return None
    current_setup = current or {}
    return_fields = _setup_randomizer_return_fields(group, current_setup)
    if not return_fields:
        return {"fields": {}, "fallback_used": True, "fallback_reason": _trim_text(reason, 240) if reason else "No unlocked setup fields were requested."}
    fields: dict[str, Any] = {}
    intent_plan = _resolve_setup_intent(current_setup)
    idea = str(current_setup.get("_randomize_idea") or intent_plan.get("raw_idea") or "")
    # What the idea already decided. The fallback used to roll every field from
    # a flat pool, so the Overpowered preset came back with levelling off and
    # magic "forbidden" while its seed power cost mana.
    try:
        from app.setup_composer import intent_to_field_overrides

        intent_fields = intent_to_field_overrides(
            intent_plan, set(current_setup.get("_locked_fields") or [])
        )
    except Exception:
        intent_fields = {}
    # The custom_skills override is a skeleton the model is meant to expand.
    intent_fields.pop("custom_skills", None)
    for field in return_fields:
        so_far = {**current_setup, **fields}
        if field in intent_fields:
            value = intent_fields[field]
        elif field == "custom_style":
            value = structural_fallback(field, {**so_far, "_compose_intent": intent_plan})
        elif field == "tech_level":
            value = _fallback_tech_level(so_far, intent_plan)
        elif field == "custom_skills" and _intent_is_progression(intent_plan):
            value = _fallback_progression_skills(so_far)
        else:
            value = _fallback_setup_value(field, so_far)
        if value is None:
            continue
        if field_is_contaminated(field, value, idea):
            clean = structural_fallback(field, {**current_setup, **fields, "_compose_intent": intent_plan})
            if clean is not None:
                value = clean
        fields[field] = value
    if isinstance(fields.get("special_abilities"), list):
        fields["special_abilities"] = ensure_an_opening_power(
            fields["special_abilities"], progression=_intent_is_progression(intent_plan)
        )
    # No world magic means no racial casting either; the random pair
    # ("forbidden", true) let a seed power charge mana.
    magic_now = str(fields.get("magic_level") or current_setup.get("magic_level") or "").strip().lower()
    if magic_now in {"none", "forbidden"} and "race_magic_enabled" in return_fields:
        fields["race_magic_enabled"] = False
    if "custom_skills" in fields:
        fields["custom_skills"] = _comma_separated_phrases(fields.get("custom_skills"))
    fields, _dirty = sanitize_setup_fields(
        fields,
        idea=idea,
        context={**current_setup, **fields, "_compose_intent": intent_plan},
    )
    if isinstance(fields.get("starter_gear"), list):
        fields["starter_equipment"] = gear_names(fields["starter_gear"])
    # Answer only what was asked. sanitize_setup_fields returns the fields it
    # cross-checked from context too (backstory_mode, world_style, tone, ...),
    # many of them defaulted because the browser snapshot holds only the fields
    # before the active one, and the page applied every one: a transmigrated
    # start flipped to "known" on Start. The model path already answers narrowly.
    allowed = set(return_fields)
    if "starter_gear" in allowed:
        allowed.add("starter_equipment")
    fields = {key: value for key, value in fields.items() if key in allowed}
    return {
        "fields": fields,
        "fallback_used": True,
        "fallback_reason": _trim_text(reason, 240) if reason else "Model randomizer failed; deterministic setup fallback was used.",
    }


def coherence_review_setup(
    current: dict[str, Any] | None = None,
    *,
    locked_fields: list[str] | None = None,
    intent: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Full-setup coherence pass after field-by-field Randomize.

    Reviews filled form values for tacky/cheesy/AI-generic prose and mis-slotted
    power fantasy. Never overwrites locked fields or empty user blanks that were
    intentionally left empty for optional identity. Returns patches only.
    """
    current_setup = dict(current or {})
    locked = set(locked_fields or current_setup.get("_locked_fields") or [])
    intent_plan = intent if isinstance(intent, dict) else _resolve_setup_intent(current_setup)
    idea = str(
        current_setup.get("_randomize_idea") or intent_plan.get("raw_idea") or ""
    ).strip()[:400]

    # Only review free-text / list-ish fields that tend to go cheesy.
    review_keys = [
        "character_backstory",
        "custom_style",
        "custom_skills",
        "race_magic_rules",
        "race_ability_rules",
        "inventory_rules",
        "start_location",
        "world_style",
        "tone",
        "quest_style",
        "faction_pressure",
        "system_style",
        "player_title",
        "player_public_name",
        "special_abilities",
        "starter_equipment",
        "appearance",
        "backstory_mode",
        "memory_policy",
    ]
    snapshot = {
        k: current_setup.get(k)
        for k in review_keys
        if k not in locked and current_setup.get(k) not in (None, "", [], {})
    }
    if not snapshot:
        return {
            "fields": {},
            "special_abilities": None,
            "notes": "Nothing to review (locked or empty).",
            "changed": [],
        }

    pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
    prompt = {
        "task": (
            "Review this RPG setup package for coherence. Keep the same game concept, "
            "but rewrite only values that are tacky, cheesy, cliché, AI-generic, "
            "or inconsistent with the rest of the package. Prefer sparse, concrete "
            "tabletop language over purple prose."
        ),
        "player_idea": idea,
        "intent_plan": {
            "genre": intent_plan.get("genre"),
            "isekai": intent_plan.get("isekai"),
            "difficulty": intent_plan.get("difficulty"),
            "dm_stance": intent_plan.get("dm_stance"),
            "power_fantasy": pf,
            "keywords": intent_plan.get("keywords"),
        },
        "locked_fields": sorted(locked),
        "setup_snapshot": snapshot,
        "return_shape": {
            "field_patches": {
                "any_reviewed_field": "rewritten value or omit if fine as-is",
            },
            "special_abilities": "optional full replacement list only if abilities need rewrite; else omit",
            "notes": "one short line on what you fixed",
        },
        "rules": [
            "Return JSON only.",
            "Only include fields you actually change in field_patches.",
            "Never invent locked_fields keys.",
            "Do not dilute an OP MC / compounding fantasy: if intent says a weak compounding seed, "
            "custom_skills must encode seed name/domain, start rank, tracking style, XP sources, "
            "and start-kit limits — not a permanent ban on later powers. The seed power is power_type "
            "compounding with growth.start weak; the game computes its ranks and numbers.",
            "Never write ability growth math: power_type and growth {pace, start, grows} in words are the whole input.",
            "If special_abilities are present and OP MC fantasy, keep a thin opening kit (usually one compounding "
            "seed; optional locked passive); do not invent a free second combat toolkit at Start. "
            "Fiction may allow more powers later through play.",
            "When rewriting special_abilities, keep each power_type and growth seed unless the power itself changes.",
            "Prefer concrete nouns and limits over adjectives like 'mysterious', 'ancient destiny', 'chosen'.",
            "Keep custom_skills as one comma-separated string (no bullets). When you rewrite it, use this "
            "shape: " + CUSTOM_SKILLS_SHAPE,
            "STARTER GEAR + ORIGIN LOGIC: starter_equipment is what the player owns the instant Start is pressed. "
            "Origin, character_backstory, clothes, and kit must match world vibe as one package. "
            "If the destination is low-tech/fantasy isekai and the origin is modern/near-future tech life, "
            "rewrite origin/backstory into a local vocation (optional faint otherworld memory) and localize gear — "
            "do not leave a near-future maintenance tech hanging in a compound fantasy world. "
            "Pure isekai/summon with explicit just-arrived Earth life may keep Earth origin, but kit is thin "
            "(clothes + tiny pockets only — no free trade pack, no fantasy arsenal). "
            "Reincarnated/grew-up-here → this-life gear only. Native life → gear must fit their job/life. "
            "God gifts, quest rewards, system packages happen AFTER Start in play — never pre-seed them. "
            "If illogical, rewrite character_backstory and/or starter_equipment/appearance together.",
            "If everything is already solid, return empty field_patches and omit special_abilities.",
            "User-facing names/titles already filled should only change if clearly cheesy.",
            "start_location is where character_backstory arrives: if you change one, change the other to the same place.",
        ],
    }
    try:
        raw = _chat_json(
            "Return JSON only. Coherence edit of RPG setup fields. Prefer omit over rewrite.",
            json.dumps(prompt, ensure_ascii=True),
            timeout=_model_timeout(45, 240, "AI_RPG_SETUP_COHERENCE_TIMEOUT"),
            phase="setup_coherence_review",
            max_tokens=700,
        )
    except Exception as exc:
        return {
            "fields": {},
            "special_abilities": None,
            "notes": f"Coherence pass skipped: {exc}",
            "changed": [],
            "fallback_used": True,
        }

    patches = raw.get("field_patches") if isinstance(raw.get("field_patches"), dict) else {}
    if not patches and isinstance(raw, dict):
        # Allow model to return flat field map
        patches = {
            k: v
            for k, v in raw.items()
            if k in review_keys and k not in locked and v not in (None, "", [], {})
        }
    fields: dict[str, Any] = {}
    for key, value in patches.items():
        if key in locked or key not in review_keys:
            continue
        if value in (None, "", [], {}):
            continue
        if key == "special_abilities":
            continue
        if key == "starter_equipment" and isinstance(current_setup.get("starter_gear"), list):
            # The string is gear_names() of the cards; a patch here would be dropped by the form.
            continue
        fields[key] = value

    abilities = raw.get("special_abilities")
    if "special_abilities" in locked:
        abilities = None
    elif not isinstance(abilities, list):
        abilities = None

    if "custom_skills" in fields:
        fields["custom_skills"] = _comma_separated_phrases(fields.get("custom_skills"))

    fields, _dirty = sanitize_setup_fields(
        fields,
        idea=idea,
        context={**current_setup, **fields, "_compose_intent": intent_plan},
    )
    fields = _cohere_reviewed_arrival(current_setup, fields, locked)
    changed = list(fields.keys())
    if abilities is not None:
        abilities = engine_ability_growth(abilities if isinstance(abilities, list) else [], {**current_setup, **fields})
        changed.append("special_abilities")
    return {
        "fields": fields,
        "special_abilities": abilities,
        "notes": str(raw.get("notes") or "").strip()[:300],
        "changed": changed,
        "fallback_used": False,
    }


def _cohere_reviewed_arrival(
    current_setup: dict[str, Any],
    fields: dict[str, Any],
    locked: set[str],
) -> dict[str, Any]:
    """The coherence pass may rename start_location; the backstory's arrival follows it.

    Playtest #21: game 2's backstory arrived at "The Empty Lot" and play began
    at Eldoria's Edge. This pass is the one step that changes start_location
    after the backstory is written, and it patched the place alone. A locked
    backstory keeps its place: the start_location patch is dropped instead.
    """
    out = dict(fields)
    old_loc = str(current_setup.get("start_location") or "").strip()
    new_loc = str(out.get("start_location") or old_loc).strip()
    story = str(out.get("character_backstory") or current_setup.get("character_backstory") or "")
    if not new_loc or not story.strip():
        return out
    aligned, changed = align_backstory_arrival(story, new_loc, previous=old_loc)
    if not changed:
        return out
    if "character_backstory" in locked:
        out.pop("start_location", None)
        return out
    out["character_backstory"] = aligned
    return out


def _setup_intent_prompt_shape() -> dict[str, Any]:
    """The static half of the compose_setup_intent prompt: return_shape + rules.

    Extracted so the shape can be asserted without a model call -- specifically
    that `location_theme` is asked as a closed enum listing every legal id.

    `location_theme` is a twelve-value enum and used to be inferred from the
    free-text `genre` answer via the keyword table, which structurally cannot
    reach a setting that describes a genre without naming it ("a generation
    ship three hundred years from landfall"). The precedent for asking it
    directly is `_field_contracts_for_prompt`, added because `magic_level` --
    also an enum -- was asked an open question and came back as "low", "Low",
    "low-magic", "post" and "Limited to arcane crafters and guilds", every one
    of which fell through to the default.

    `genre` stays: it is free text on purpose and feeds theme_prompt_block and
    the session theme display. This adds a field, it does not replace one.
    """
    from app.setup_composer import LOCATION_THEME_IDS

    theme_enum = " | ".join(LOCATION_THEME_IDS)
    return {
        "return_shape": {
            "genre": "short genre/setting phrase",
            "location_theme": theme_enum,
            "isekai": False,
            "portal_or_rebirth": "other_world | same_world_rebirth | ambiguous",
            "difficulty": "easy | normal | hard | brutal",
            "edge": "short edge/injury/loot pressure note",
            "power_fantasy": {
                "start_power": "near_useless | ordinary | strong",
                "growth": "steady | compounding",
                "system_ui": False,
                "skill_summary": "optional short skill fantasy note",
            },
            "tone": "short tone phrase",
            "keywords": ["up to 8 content keywords"],
            "adapter_hint": "isekai_rpg | system_rpg | grimdark | default",
            "dm_stance": "always keep fair DM player-agency stance",
            "style_notes": "optional short style note",
        },
        "rules": [
            "Return JSON only matching return_shape.",
            "difficulty must be one of easy, normal, hard, brutal — never a slogan.",
            f"location_theme must be exactly one of: {theme_enum}. It describes where a "
            "traveller would first set foot in this setting, not its mood. Answer "
            "'generic' when none of the others fits — that is a correct answer, not a "
            "failure, and it is better than a confident wrong one.",
            "isekai true when the idea implies another world, transmigration, reincarnation into fantasy, or isekai.",
            "system_ui true when status windows, skill UI, levels, or game-system framing is requested.",
            "dm_stance must always prioritize fair pressure and player agency over genre pastiche.",
            "Do not write character backstory or ability lists here.",
            "idea_sparks are optional cold-storage wording ideas only — not weighted training; borrow flavor words, do not copy titles as genre slogans.",
        ],
    }


def compose_setup_intent(idea: str, current: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compile Randomize idea into a structured intent plan (keyword + optional LLM refine)."""
    idea_text = str(idea or "").strip()[:400]
    keyword_plan = apply_keyword_intent(idea_text)
    if not idea_text:
        theme = session_theme_from_intent(keyword_plan)
        return {"intent": keyword_plan, "session_theme": theme, "source": "empty"}

    llm_plan: dict[str, Any] | None = None
    try:
        try:
            compose_sparks = idea_sparks_for_prompt(
                {"_randomize_idea": idea_text},
                fields=["world_style", "tone", "custom_skills"],
                intent=keyword_plan,
                limit=3,
            )
        except Exception:
            compose_sparks = None
        prompt = {
            "task": "Compile a short structured setup intent plan for an endless AI RPG from the player's idea.",
            "idea": idea_text,
            "current_locked_hints": {
                k: (current or {}).get(k)
                for k in ("world_style", "difficulty", "game_system", "backstory_mode")
                if current and k in current
            },
            "idea_sparks": prompt_sparks(compose_sparks),
            **_setup_intent_prompt_shape(),
        }
        llm_plan = _chat_json(
            "Return JSON only. Compile setup intent. Do not explain.",
            json.dumps(prompt, ensure_ascii=True),
            timeout=_model_timeout(30, 90, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
            phase="setup_compose_intent",
            max_tokens=320,
        )
    except LlmError:
        llm_plan = None
    except Exception:
        llm_plan = None

    plan = merge_intent_plans(keyword_plan, llm_plan if isinstance(llm_plan, dict) else None)
    # Optional: attach cold-storage idea hits for UI / downstream rolls (never trained weights).
    try:
        sparks = idea_sparks_for_prompt(
            {"_randomize_idea": idea_text},
            fields=["world_style", "tone", "custom_skills", "special_abilities"],
            intent=plan,
            limit=4,
        )
    except Exception:
        sparks = None
    return {
        "intent": plan,
        "session_theme": session_theme_from_intent(plan),
        "source": "llm+keywords" if llm_plan else "keywords",
        "idea_sparks": sparks,
    }


def _resolve_setup_intent(current_setup: dict[str, Any]) -> dict[str, Any]:
    raw = current_setup.get("_compose_intent") or current_setup.get("_intent")
    if isinstance(raw, dict) and (raw.get("genre") is not None or raw.get("raw_idea") or raw.get("isekai") is not None):
        return apply_keyword_intent(str(raw.get("raw_idea") or current_setup.get("_randomize_idea") or ""), raw)
    idea = str(current_setup.get("_randomize_idea") or "").strip()[:400]
    if idea:
        return apply_keyword_intent(idea)
    return empty_intent()


def _field_dependency_context(
    field: str,
    current_setup: dict[str, Any] | None,
    locked_fields: set[str] | None = None,
) -> dict[str, Any]:
    """The settings this field must agree with, as the model should see them.

    agree_with holds every parent that already has a value (locked, filled by
    the player, or rolled earlier in this walk); locked_parents names the ones
    the player pinned, which are immutable. A parent still unset is listed so
    the model decides it first when both are requested.
    """
    parents = field_dependencies(field)
    if not parents:
        return {}
    setup = current_setup or {}
    locked = set(locked_fields or [])
    raw_locked_values = setup.get("_locked_values") if isinstance(setup.get("_locked_values"), dict) else {}
    agree: dict[str, Any] = {}
    unset: list[str] = []
    locked_parents: list[str] = []
    for parent in parents:
        value = raw_locked_values.get(parent) if parent in locked and parent in raw_locked_values else setup.get(parent)
        if value in (None, "", [], {}):
            unset.append(parent)
            continue
        agree[parent] = value if isinstance(value, (bool, int, float)) else str(value)[:160]
        if parent in locked:
            locked_parents.append(parent)
    out: dict[str, Any] = {"depends_on": parents}
    if agree:
        out["agree_with"] = agree
    if locked_parents:
        out["locked_parents"] = locked_parents
    if unset:
        out["decide_first"] = unset
    return out


def _field_contracts_for_prompt(
    return_fields: list[str],
    current_setup: dict[str, Any] | None = None,
    locked_fields: set[str] | None = None,
    rolls: dict[str, dict[str, str]] | None = None,
) -> dict[str, Any]:
    """
    The typed contract for each requested field, small enough to send.

    A multi-field group roll used to ship `return_fields` as a bare name list
    with no shape at all -- no return_shape, no contracts, nothing saying which
    fields are closed enums. Measured live over eight rolls, the model answered
    magic_level with "low", "Low", "low-magic", "post", and "Limited to arcane
    crafters and guilds"; every one of those falls through
    normalize_magic_level to its default, so the stored value was "rare" 12
    times out of 12 and race_magic_enabled barely moved off False.

    The contracts already existed and were already sent on the single-field and
    repair paths. This just stops the group path from being the one caller that
    asks a five-value enum an open question.
    """
    out: dict[str, Any] = {}
    for field in return_fields:
        try:
            contract = field_contract(field)
        except Exception:
            continue
        if not isinstance(contract, dict):
            continue
        slim = {"kind": contract.get("kind")}
        allowed = contract.get("allowed_values")
        if allowed:
            slim["allowed_values"] = list(allowed)
        forbidden = str(contract.get("forbidden") or "").strip()
        if forbidden:
            slim["forbidden"] = forbidden[:320]
        shape = str(contract.get("shape") or "").strip()
        if shape:
            slim["shape"] = shape
        if rolls and rolls.get(field):
            slim["engine_rolled"] = dict(rolls[field])
            slim["engine_rolled_rule"] = EXAMPLE_ROLLED_RULE
        if field == "player_name":
            # Same draw as the single-field roll: the group (identity) roll
            # used to name the character with nothing to steer it off the
            # model's house names or the last games' characters.
            try:
                slim.update(_player_name_options(current_setup))
            except Exception:
                pass
            slim["name_options_rule"] = (
                "name_options were drawn for this roll: take one, or write a name in the same style. "
                "Never use a name in avoid_names, given or family part."
            )
        if field == "custom_skills":
            # The group roll (the powers phase) shows the name form too,
            # drawn for this call (playtest #22).
            try:
                shapes = setup_examples(field, current_setup)
            except Exception:
                shapes = []
            if shapes:
                slim["examples"] = shapes
                slim["examples_rule"] = examples_rule(field)
        slim.update(_field_dependency_context(field, current_setup, locked_fields))
        if field == "starter_gear":
            gear_contract = gear_prompt_contract()
            slim["return_shape"] = gear_contract["return_shape"]["starter_gear"]
            slim["slot_codes"] = gear_contract["slot_codes"]
            slim["required_slots"] = gear_contract["required_slots"]
            slim["rules"] = gear_contract["rules"]
        out[field] = slim
    return out


def generate_setup_randomization(group: str, current: dict[str, Any] | None = None) -> dict[str, Any]:
    current_setup = current or {}
    locked_fields = set(current_setup.get("_locked_fields") or [])
    raw_locked_values = current_setup.get("_locked_values") if isinstance(current_setup.get("_locked_values"), dict) else {}
    locked_setup = {field: raw_locked_values.get(field) for field in locked_fields if field in raw_locked_values}
    optimize_mode = group.startswith("optimize:")
    text_fill_mode = group.startswith("text:")
    text_mode = optimize_mode or text_fill_mode
    intent_plan = _resolve_setup_intent(current_setup)

    return_fields = _setup_randomizer_return_fields(group, current_setup, text_mode)
    if not return_fields:
        return {}
    # Hard appearance facts (hair colour and length, eye colour, a notable
    # mark, the clothes' colour) are rolled by the engine; the model writes
    # the field around them (playtest #26). Text-assist rewrites the player's
    # own words and rolls nothing.
    setup_rolls: dict[str, dict[str, str]] = {}
    if not text_mode:
        try:
            setup_rolls = roll_setup_values(return_fields, current_setup, locked_fields)
        except Exception:
            setup_rolls = {}
    # Ability origin UI removed — special_abilities always generate when requested.

    base_rules = [
        "Return one JSON object only.",
        "Do not include task, rules, return_fields, current_setup, output_shape, or placeholder values.",
        "Do not return the current field value unchanged unless it is the only coherent option.",
        "Only include generated values for return_fields, plus notes if useful.",
        "Use concise values that fit form fields.",
        "Use only the supplied setup context and broad RPG playability; do not assume a default genre, species, class, moral alignment, tragic past, hidden past, amnesia, destiny, noble bloodline, revenge motive, or combat role unless the context supports it.",
        "Treat current_setup as the already-filled setup only. Do not use, infer, or depend on later fields that are not present in current_setup.",
        "locked_setup contains user-locked immutable settings, including possible later fields. Use locked_setup as compatibility constraints, but never regenerate, overwrite, or return those locked fields.",
        "Aim for a fresh playable concept with one concrete hook rather than a familiar template.",
        "Never paste the player's full idea slogan into enum, short_phrase, rank_scale, quest_style, difficulty, or economy fields.",
        "Stay in DM/setup-form mindset: each field is a typed game setting, not a free-form story dump.",
    ]
    # Structured intent (preferred) or loose idea string.
    randomize_idea = str(current_setup.get("_randomize_idea") or intent_plan.get("raw_idea") or "").strip()[:400]
    intent_for_fields = {
        field: intent_slice_for_field(intent_plan, field) for field in return_fields if field in COMPOSER_FIELD_ORDER
    }
    if randomize_idea or any(intent_for_fields.values()):
        base_rules.extend(
            [
                "A compiled intent_plan guides this roll. Prefer field_intent (keys allowed for this field) over the raw idea.",
                "Do not ignore locked_setup or already-filled current_setup just to force the idea; fold the idea into what remains coherent.",
                "If the idea is vague, pick one concrete interpretation and stay consistent across fields.",
            ]
        )
        if randomize_idea:
            base_rules.append(f"Raw player idea (background only): {randomize_idea}")
    # Cold-storage idea bank: keyword sparks only (not weights / not training data).
    # Prose fields only. A spark is a sentence, and a short field answered with
    # one verbatim on Qwen3 8B: tone came back "Witty, tired, and allergic to
    # corporate hope slogans; still capable of small loyalties." and
    # faction_pressure "Corporate security that smiles with non-lethal policies
    # and lethal exceptions." -- both lines straight out of config/idea_bank.
    idea_sparks_pkg: dict[str, Any] | None = None
    try:
        if not any(field_contract(field).get("kind") in SPARK_FIELD_KINDS for field in return_fields):
            raise LookupError("no prose field in this roll")
        idea_sparks_pkg = idea_sparks_for_prompt(
            current_setup,
            fields=return_fields,
            intent=intent_plan,
            limit=5 if return_fields == ["special_abilities"] else 4,
        )
        if idea_sparks_pkg.get("sparks"):
            base_rules.append(
                "idea_sparks are cold-storage keyword hits for wider wording — inspiration only, not a ranked model."
            )
    except Exception:
        idea_sparks_pkg = None
    prompt: dict[str, Any]
    if text_mode:
        field = return_fields[0]
        source_text = str(current_setup.get("_optimize_text") or current_setup.get(field) or "").strip()
        user_prompt = str(current_setup.get("_user_prompt") or "").strip()[:700]
        text_options = current_setup.get("_text_ai_options") if isinstance(current_setup.get("_text_ai_options"), dict) else {}
        stage = str(current_setup.get("_text_ai_stage") or ("optimize" if optimize_mode else "draft"))
        field_context = current_setup.get("_field_context") or {}
        context_keys = [
            "backstory_mode",
            "world_style",
            "magic_level",
            "world_races",
            "race_magic_enabled",
            "race_magic_rarity",
            "tech_level",
            "tone",
            "economy",
            "difficulty",
            "death_rules",
            "narration_detail",
            "loot_rarity",
            "inventory_weight_limit",
            "inventory_slot_limit",
            "inventory_rules",
            "leveling_system",
            "game_system",
            "system_style",
            "proficiency_system",
            "skill_levels_enabled",
            "skill_style",
            "proficiency_access",
            "new_skill_frequency",
            "xp_growth_speed",
            "skill_growth_speed",
            "proficiency_growth_speed",
            "memory_policy",
            "start_location",
            "custom_style",
            "race_magic_rules",
            "race_ability_rules",
            "npc_density",
            "quest_style",
            "faction_pressure",
            "npc_stat_scaling",
            "npc_skill_frequency",
            "rank_scale",
            "player_name",
            "player_public_name",
            "player_title",
            "player_age",
            "player_sex",
            "previous_life_age",
            "previous_life_sex",
            "character_backstory",
            "hair",
            "facial_features",
            "appearance",
            "starter_equipment",
            "starter_gear",
            "custom_skills",
            "special_abilities",
        ]
        nearby_setup = {key: current_setup.get(key) for key in context_keys if key in current_setup}
        optimize_notes = {
            "character_backstory": "Keep this as concrete character history. Preserve the user's facts, but improve clarity, specificity, and playable hooks.",
            "hair": "Keep as short hair length/color/style only.",
            "facial_features": "Keep as face-only portrait cues (eyes, scars, freckles). No clothes.",
            "appearance": "Keep clothing zone tags only (torso/feet…). No hair or face details here.",
            "starter_equipment": "Keep as comma-separated mundane starting items; align with appearance; no legendaries.",
            "custom_style": "Keep this as setting constraints, themes, bans, and must-have world details.",
            "race_magic_rules": "Keep this as clear per-race magic access rules. Preserve which races can cast, need training, or use alternate traditions.",
            "race_ability_rules": "Keep this as clear per-race innate or learned ability rules. Preserve limits and starting strength.",
            "custom_skills": (
                "Rewrite into this shape: " + CUSTOM_SKILLS_SHAPE + " "
                "Keep every proficiency name, rank and limit the text already gives; add a start rank, "
                "tracking or limit only where a named proficiency lacks one, and turn a phrase that names "
                "no skill into the training rule it implies. Add no new starting proficiencies."
            ),
            "ability_description": "Rewrite only the ability's immutable base description. Preserve scope and avoid adding broad new powers unless the user asked for them.",
            "ability_prerequisites": "Rewrite only the unlock condition, training need, item, oath, event, or other prerequisite.",
            "ability_cost": "Rewrite only the cost, cooldown, limit, injury, resource, debt, or drawback.",
            "ability_growth_math": (
                "Rewrite only the calculable growth rules for this power: XP curves, rank thresholds, "
                "per-use XP with risk multipliers, soft caps, rank→bonus formulas. Invent balanced numbers."
            ),
            "xp_growth_speed_note": "Rewrite only the custom XP gain rule.",
            "skill_growth_speed_note": "Rewrite only the custom skill gain rule.",
            "proficiency_growth_speed_note": "Rewrite only the custom proficiency gain rule.",
        }
        prompt = {
            "task": f"{'Optimize the draft for' if optimize_mode else 'Write text for'} the setup field {field}.",
            "field": field,
            "field_label": current_setup.get("_field_label") or field,
            "stage": stage,
            "user_prompt": user_prompt,
            "user_text": source_text,
            "options": {
                "optimize_after_draft": bool(text_options.get("optimize")),
                "simplify_language": bool(text_options.get("simplify")),
                "add_detail": bool(text_options.get("expand")),
                "preserve_key_phrases": bool(text_options.get("preserve_phrases")),
            },
            "nearby_setup": nearby_setup,
            "locked_setup": locked_setup,
            "ability_context": current_setup.get("_ability_context"),
            "field_context": field_context,
            "field_note": optimize_notes.get(field, "Improve clarity, specificity, and usefulness while preserving the user's intent."),
            "return_shape": {field: "generated text for this same field"},
            "rules": base_rules
            + [
                "The user_prompt is the player's instruction for this exact field. Follow it directly while keeping the field type in mind.",
                "Use field_label, field_context.related_name, and ability_context.name when present so the text fits the named thing being filled.",
                "Preserve the user's meaning, constraints, tone, named facts, limits, costs, training paths, and boundaries unless they are contradictory.",
                "Do not replace the idea with an unrelated random concept or generic RPG template.",
                "If preserve_key_phrases is true, keep distinctive phrases and named terms unless the optimize pass can clearly compress them without losing meaning.",
                "If simplify_language is true, use simpler grammar and fewer clauses without deleting important constraints.",
                "If add_detail is true, add practical boundaries, examples, unlock paths, or scene-usable specifics that fit the user's prompt.",
                "If optimize_after_draft is true and this is the draft stage, include the full idea and all important details; a later optimization pass may compact the wording.",
                "If this is the optimize stage, rewrite the draft to be cleaner and tighter while preserving all important information from user_prompt and user_text. Compact phrases are allowed when meaning survives, such as changing 'unfathomed knowledge' to a precise shorter term only if it still matches the requested power.",
                "If user_prompt and user_text are both empty, create one concise useful value for this field from nearby_setup.",
                "Fit the field_context.max_length when supplied.",
                "Return only the generated field value in JSON.",
            ],
        }
        if field == "character_backstory":
            prompt["pronouns"] = pronouns_for_setup(current_setup)
            prompt["rules"].append(
                "Refer to the character with the pronouns in `pronouns` (they follow player_sex); "
                "change any other pronouns for the character to these."
            )
    elif return_fields == ["player_name"]:
        prompt = {
            "task": (
                "Generate one personal/legal character name for the player character "
                "(what goes on papers and in formal address)."
            ),
            "forbidden_name": current_setup.get("player_name") or "Wanderer",
            "context": {
                "world_style": current_setup.get("world_style"),
                "player_sex": current_setup.get("player_sex"),
                "backstory_mode": current_setup.get("backstory_mode"),
            },
            # The parents this name must agree with, locked ones marked. The
            # example names that used to sit in name_rules are gone: a locked
            # male character was handed a feminine name, and one of the
            # examples was feminine.
            "depends_on": _field_dependency_context("player_name", current_setup, locked_fields),
            # Drawn for this call from the pool for this world's naming
            # culture and the character's sex, minus the names of recent games
            # (two games in a row were "Miriam Shaw"). Options, never a list
            # every roll sees.
            **_player_name_options(current_setup),
            "return_shape": {"player_name": "Given name, or Given + family name"},
            "name_rules": [
                "player_name is a real personal name: a given name alone, or a given name plus a family name.",
                "The name must read as the character's player_sex in context (or depends_on.agree_with). A locked player_sex is immutable; a blank one means choose a name whose sex reads clearly either way.",
                "Prefer two-part names about half the time; single given names are fine when they sound like names, not handles.",
                "NOT a nickname, street handle, callsign, epithet, title, or compound fantasy moniker.",
                "Not a single nature noun, a colour word, a bell or landmark, 'the' plus an adjective, or a walker/seeker/wanderer compound. Those belong in player_public_name or player_title, never here.",
                "No quotes, no ranks, no 'the ...'.",
                "Match world_style lightly (modern vs fantasy surnames) without becoming a joke name; a transmigrated or reincarnated character may keep a former-world name.",
                "Must differ from forbidden_name.",
                "name_options were drawn for this roll: take one, or write a name in the same style. Never use a name in avoid_names, given or family part.",
            ],
            "rules": base_rules
            + [
                "Return only player_name in the JSON object.",
                "Use ordinary personal-name shape, not a nickname.",
            ],
        }
    elif return_fields == ["special_abilities"]:
        field_context = current_setup.get("_field_context") if isinstance(current_setup.get("_field_context"), dict) else {}
        field_context = dict(field_context or {})
        quantity_locked = bool(field_context.get("quantity_locked"))
        count_min, count_max = _ability_count_bounds(field_context)
        pf_early = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
        one_skillish_early = str(pf_early.get("growth") or "").lower() == "compounding" or str(
            pf_early.get("start_power") or ""
        ).lower() in {"near_useless", "weak"}
        # Roll target count once (or honor client roll) before asking the model.
        target_count = _roll_ability_count(field_context, one_skillish=one_skillish_early)
        field_context["target_count"] = target_count
        field_context["requested_count"] = target_count
        field_context["count_rolled"] = True
        current_setup["_field_context"] = field_context
        requested_count = target_count
        existing_abilities = (
            current_setup.get("special_abilities")
            if isinstance(current_setup.get("special_abilities"), list)
            else []
        )
        forbid_names = [
            str(a.get("name") or "").strip()
            for a in existing_abilities
            if isinstance(a, dict) and str(a.get("name") or "").strip()
        ]
        forbid_descs = [
            str(a.get("description") or "").strip()[:160]
            for a in existing_abilities
            if isinstance(a, dict) and str(a.get("description") or "").strip()
        ]
        pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
        one_skillish = str(pf.get("growth") or "").lower() == "compounding" or str(
            pf.get("start_power") or ""
        ).lower() in {"near_useless", "weak"}
        diversity_seed = random.randint(1000, 999999)
        # Theme templates (app/ability_library.py): a fresh handful per call from the setup's
        # theme mix, least-used first, built-in plus what this player's games have taught it.
        # The model adapts one (template_id) or invents a new power (template_id "new");
        # new ones that verify are stored for later calls.
        offered_templates = ability_library.sample(current_setup, 8, exclude_names=forbid_names)
        current_setup["_offered_template_ids"] = [t["id"] for t in offered_templates]
        prompt = {
            "task": (
                "Generate setup special abilities for this world. "
                "Base each ability on one of theme_templates (use it, or adapt its name and details to this world) "
                "or invent a new one in the same spirit. "
                f"Diversity seed {diversity_seed}. "
                "Outputs pass a quality gate (name, description, cost, prerequisites). "
                "Do not write growth math: pick a growth type and a seed, and the game computes every rank and number."
            ),
            "theme_templates": ability_library.prompt_view(offered_templates),
            "template_policy": (
                "Set template_id on every ability: the template's template_id when you used or adapted one, "
                "or \"new\" when you invented it. When you return two or more abilities, make at least one new. "
                "A new ability must fit this world as well as the templates do."
            ),
            "ban_overused_domains": sorted(OVERUSED_SEED_DOMAINS),
            "quality_bar": {
                "name": "specific evocative name; not Ability/Power; not banned cliché domains",
                "description": "concrete playable hook (action + duration); put use-frequency in cost when a recharge also exists",
                "growth": "a growth type from growth_seed_contract.growth_types and a seed of plain words; no numbers",
                "cost": "real strain/resource; include once/day or recharge here consistently — no mismatch with description",
                "prerequisites": "required when locked=true",
                "stability": "no unlimited/omnipotent/auto-win",
                "cross_field": "description/cost timing facts must agree",
            },
            "quantity_locked": quantity_locked,
            # Server/client already rolled — model must return this exact count.
            "target_count": target_count,
            "requested_count": target_count,
            "count_min": count_min,
            "count_max": count_max,
            "must_not_reuse": {
                "names": forbid_names,
                "description_prefixes": forbid_descs,
            },
            "current_setup": {
                "player_name": current_setup.get("player_name"),
                "player_public_name": current_setup.get("player_public_name"),
                "player_title": current_setup.get("player_title"),
                "player_age": current_setup.get("player_age"),
                "player_sex": current_setup.get("player_sex"),
                "previous_life_age": current_setup.get("previous_life_age"),
                "previous_life_sex": current_setup.get("previous_life_sex"),
                "backstory_mode": current_setup.get("backstory_mode"),
                "memory_policy": current_setup.get("memory_policy"),
                "character_backstory": current_setup.get("character_backstory"),
                "world_style": current_setup.get("world_style"),
                "magic_level": current_setup.get("magic_level"),
                "world_races": current_setup.get("world_races"),
                "race_magic_enabled": current_setup.get("race_magic_enabled"),
                "race_magic_rules": current_setup.get("race_magic_rules"),
                "race_ability_rules": current_setup.get("race_ability_rules"),
                "difficulty": current_setup.get("difficulty"),
                "death_rules": current_setup.get("death_rules"),
                "loot_rarity": current_setup.get("loot_rarity"),
                "inventory_weight_limit": current_setup.get("inventory_weight_limit"),
                "inventory_slot_limit": current_setup.get("inventory_slot_limit"),
                "inventory_rules": current_setup.get("inventory_rules"),
                "game_system": current_setup.get("game_system"),
                "system_style": current_setup.get("system_style"),
                "skill_style": current_setup.get("skill_style"),
                "custom_skills_hint": current_setup.get("custom_skills"),
            },
            "locked_setup": locked_setup,
            "return_shape": {
                "special_abilities": [
                    {
                        "name": "original ability name",
                        "description": "one concrete immutable base description with playable hook",
                        "locked": False,
                        "prerequisites": "unlock path when locked; else empty",
                        "cost": "concrete cost or drawback (not empty free god-mode)",
                        "power_type": "one growth type from growth_seed_contract.growth_types",
                        "growth": {"pace": "slow|steady|fast", "start": "weak|ordinary|strong", "grows": "what gets stronger, a few words"},
                        "template_id": "a template_id from theme_templates, or new",
                    }
                ]
            },
            # Two parts: the model chooses, the engine computes (app/ability_growth.py).
            # Model-written math copied the prompt's examples and contradicted itself.
            "growth_seed_contract": {
                "growth_types": {key: spec["summary"] for key, spec in ability_growth.TEMPLATES.items()},
                "pace": "slow, steady or fast: how quickly ranks come",
                "start": "weak, ordinary or strong: where on the rank ladder the power begins",
                "grows": "a few plain words for what gets stronger as it ranks up (reach, duration, how many targets, how much it hides). No numbers.",
                "the_game_computes": "rank ladder, XP per rank, XP per use, risk, soft caps, breakthroughs and the effect multiplier. Never write these.",
            },
            "field_intent": intent_slice_for_field(intent_plan, "special_abilities"),
            "field_contract": field_contract("special_abilities"),
            "idea_sparks": prompt_sparks(idea_sparks_pkg),
            "rules": base_rules
            + [
                "Do not return the current abilities unchanged. Invent new names and descriptions.",
                "Never reuse must_not_reuse.names or paraphrase must_not_reuse.description_prefixes.",
                "Templates fit this world: adapt them freely (rename, re-flavor, change the limit) but keep each power playable.",
                "A new ability needs its own core action, not a template with a new name.",
                "NEVER put design meta in description: no 'advanced tier', 'arcane lane', 'compounds toward:', 'When you try,'. Write fiction the player reads in play.",
                "Description = what the character can do now (weak/limited). Late payoff belongs in growth.grows, not as labeled meta tags.",
                "FACT-CHECK across description, cost and prerequisites: use limits must not contradict. "
                "Description = effect + duration; cost = that ability's own drawback or frequency — not a shared stamp.",
                "COST VARIETY (critical when returning 2+ abilities): each ability needs a DIFFERENT cost shape. "
                "BANNED clone spam: the same 'Once per rank/day; 1 hour of meditation to recharge after use' on every power. "
                "BANNED: 'You must spend 1 hour each day/dawn in [biome] to maintain this ability' with only the place swapped. "
                "At most ONE ability in a batch may use a long meditation recharge. Others must use different costs: "
                "short fatigue, scarce reagent, social debt, tool wear, noise, once-per-scene breathlessness, nosebleed, heat drain, attention cost.",
                "NO NEAR-DUPLICATES: each ability must use a different core action and effect lane "
                "(e.g. not two shields, two veil/stealth cloaks, two echo/distract sounds, or two generic buffs). "
                "If two powers would feel the same in play, replace the weaker one with a distinct domain.",
                "Do not use banned overused domains (Observation, knots/ropework, fabric/thread sense, barter, lie detection, footstep tracking, weather/sandstorm defaults).",
                "Obscure is good; unusable is not. Every ability needs a concrete turn-1 action or always-on effect with a limit.",
                "Write effects as what happens in the story. This game has no armor class, saving throws, advantage, or damage types: never write AC, saves, advantage/disadvantage, d20, or 'resistance to bludgeoning'. Numbers are for duration, size or count only; never write ranks, XP or multipliers.",
                "One cost per ability, stated once. Do not repeat a cooldown, and do not let the description name a different frequency than the cost.",
                "Spectrum is allowed: simple practical powers AND advanced lanes (summoning, necromancy, healing/support, weapon-bound arts, tool rites).",
                "If a power needs a tool/weapon/focus, state that in description or cost; F-rank clumsy, high ranks make the item legendary-adjacent.",
                "Focus on inventing distinct powers (name, description, cost, growth seed). Mix inherent and trained-feeling fiction as fits the world. The app assigns locked/prerequisites AFTER generation: stronger powers are more likely locked with unlock paths; weaker ones stay usable at Start. You may still set locked as a hint, but power level of the fiction matters more.",
                "When you set locked=true, prerequisites must be a real unlock path — but prefer leaving lock decisions to strength of the power text.",
                "Set power_type on each ability to one of: compounding, passive, linear, soft_cap, breakthrough, flat, item_bound.",
                "Passive = always-on (may omit activate cost but should note a drawback or rank limit); it still ranks up, slowly.",
                "Let backstory_mode and character_backstory decide ability source; do not force former-life power without support.",
                "If field_intent.power_fantasy.start_power is near_useless or weak, abilities should start locked or extremely modest; compounding toward late OP belongs to later play, not opening god-mode.",
                "If growth is compounding / OP MC fantasy and quantity is not locked: prefer ONE weak seed ability when count_min allows 1; if count_max≥2 you may add one locked passive domain expression. Never exceed count_max. Opening kit is thin — more powers may unlock later in play, not at Start.",
                "Give every ability power_type (a growth type) and growth {pace, start, grows}. Words only: the game turns them into the rank ladder and every number. "
                "OP / compounding fantasy: the seed power is power_type compounding with start weak. Fixed gifts are flat.",
                "Cost and prerequisites will be quality-checked for stability — no unlimited free power.",
                "If custom_skills_hint names a seed, you may align — still invent original fiction, do not paste slogans.",
            ],
        }
        # Count is decided by RNG (or quantity lock) before this prompt — never "pick 4 because max is 4".
        prompt["rules"] = prompt["rules"] + [
            f"Return exactly {max(1, int(target_count))} special_abilities entries, no more and no fewer. "
            f"That count was rolled randomly in [{count_min}, {count_max}]"
            + (" (quantity lock)" if quantity_locked else " (RNG)")
            + ". Do not invent a different count."
        ]
        if one_skillish:
            prompt["rules"] = prompt["rules"] + [
                "This is an OP MC / weak-start run: keep the opening kit modest in power "
                f"even though you must still return exactly {max(1, int(target_count))} abilities."
            ]
    elif return_fields == ["starter_gear"]:
        # The structured kit. Like the abilities branch: the current cards go
        # in with their flags, locked cards are immutable, and the engine's
        # shape (slots, stat keys) is the return shape. No example item names:
        # a 7B pastes them.
        gear_contract = gear_prompt_contract()
        existing_gear = current_setup.get("starter_gear") if isinstance(current_setup.get("starter_gear"), list) else []
        current_cards = [
            {
                "name": str(card.get("name") or ""),
                "slot": str(card.get("slot") or ""),
                "required": bool(card.get("required")),
                "locked": bool(card.get("keep")),
                "description": str(card.get("description") or "")[:160],
            }
            for card in existing_gear
            if isinstance(card, dict) and str(card.get("name") or "").strip()
        ]
        locked_gear = [card for card in current_cards if card["locked"]]
        gear_context_keys = (
            "world_style",
            "custom_style",
            "tech_level",
            "magic_level",
            "economy",
            "loot_rarity",
            "difficulty",
            "player_sex",
            "player_age",
            "world_races",
            "backstory_mode",
            "memory_policy",
            "character_backstory",
            "appearance",
            "start_location",
            "inventory_rules",
        )
        prompt = {
            "task": (
                "Write the character's starting gear for an endless AI RPG: what they wear and carry the instant "
                "Start is pressed, as items of this world. Return JSON only."
            ),
            "current_gear": current_cards,
            "locked_gear": locked_gear,
            "depends_on": _field_dependency_context("starter_gear", current_setup, locked_fields),
            "setup_context": {
                key: current_setup.get(key)
                for key in gear_context_keys
                if current_setup.get(key) not in (None, "", [], {})
            },
            "locked_setup": locked_setup,
            "return_shape": gear_contract["return_shape"],
            "slot_codes": gear_contract["slot_codes"],
            "required_slots": gear_contract["required_slots"],
            "stat_keys": gear_contract["stat_keys"],
            "item_stat_keys": gear_contract["item_stat_keys"],
            "field_intent": intent_slice_for_field(intent_plan, "starter_gear"),
            "field_contract": {"kind": "list_struct", "forbidden": field_contract("starter_gear").get("forbidden", "")},
            "idea_sparks": prompt_sparks(idea_sparks_pkg),
            "rules": base_rules
            + list(gear_contract["rules"])
            + [
                "Return the whole kit under starter_gear: the three required cards (FEET, TORSO, LEGS) rewritten for this world unless they appear in locked_gear, then zero to four more items.",
                "Cards in locked_gear are immutable: return each with the same name and slot, unchanged.",
                "Read depends_on.agree_with: the kit must fit player_sex, world_races, world_style, tech_level, backstory_mode, character_backstory, appearance and start_location. Clothes named in appearance are the same clothes here, not a second set.",
                "Do not return current_gear unchanged unless it is locked; name things as this world names them.",
            ],
        }
    elif len(return_fields) == 1:
        field = return_fields[0]
        field_context = current_setup.get("_field_context") or {}
        is_multi_select = field_context.get("type") == "multi_select"
        context_keys = [
            "backstory_mode",
            "world_style",
            "magic_level",
            "world_races",
            "race_magic_enabled",
            "race_magic_rarity",
            "tech_level",
            "tone",
            "economy",
            "difficulty",
            "death_rules",
            "narration_detail",
            "loot_rarity",
            "inventory_weight_limit",
            "inventory_slot_limit",
            "inventory_rules",
            "leveling_system",
            "game_system",
            "system_style",
            "proficiency_system",
            "skill_levels_enabled",
            "skill_style",
            "proficiency_access",
            "new_skill_frequency",
            "xp_growth_speed",
            "skill_growth_speed",
            "proficiency_growth_speed",
            "memory_policy",
            "start_location",
            "custom_style",
            "race_magic_rules",
            "race_ability_rules",
            "npc_density",
            "quest_style",
            "faction_pressure",
            "npc_stat_scaling",
            "npc_skill_frequency",
            "rank_scale",
            "player_name",
            "player_public_name",
            "player_title",
            "player_age",
            "player_sex",
            "previous_life_age",
            "previous_life_sex",
            "character_backstory",
            "hair",
            "facial_features",
            "appearance",
            "starter_equipment",
            "starter_gear",
            "custom_skills",
            "special_abilities",
        ]
        nearby_setup = {key: current_setup.get(key) for key in context_keys if key in current_setup and key != field}
        field_notes = {
            "player_name": (
                "Generate the character's personal/legal name: a given name, or given name plus family name. "
                "It must read as the character's player_sex (see depends_on.agree_with) and fit the culture of world_style; "
                "a transmigrated or reincarnated character may keep a former-world name. Not a nickname, handle, or epithet."
            ),
            "player_public_name": "Usually return a blank string. Generate an alias, public name, or nickname only when character_backstory and backstory_mode make it useful, such as a reincarnated former identity, a hidden local alias, a nameless drifter's handle, or a name NPCs would plausibly know.",
            "player_title": "Usually return a blank string. Generate a concise title or epithet only when character_backstory and backstory_mode justify reputation, former status, high power, formal office, infamous deeds, reincarnation from strength, or a title NPCs would plausibly use.",
            "player_age": "Generate the character's current age or apparent age in this life. Text is allowed for unusual species, constructs, or immortal starts. Do not use age to force personality or stereotypes.",
            "player_sex": (
                "Prefer female or male for ordinary humanoid characters (about 80-90% of rolls). "
                "Blank/unspecified is occasional. Intersex is uncommon. "
                "Sexless/constructed or varies-by-form only when world_races, custom_style, race rules, or backstory clearly support constructs, spirits, shapeshifters, or similar. "
                "Do not default to sexless or constructed for mundane humans or office-worker isekai. "
                "Sex is a descriptive identity fact only — not a personality stereotype."
            ),
            "previous_life_age": "Return a former-life remembered age only for reincarnated, transmigrated, reborn, or former-life starts. Otherwise return a blank string.",
            "previous_life_sex": (
                "Former-life sex only for reincarnated/transmigrated/former-life starts; otherwise blank. "
                "Prefer female or male for ordinary former lives. Sexless/constructed or varies-by-form only when the former-world body is clearly nonstandard. "
                "Blank is fine when former sex does not matter."
            ),
            "backstory_mode": (
                "Return ONLY one short label from: known, hidden, fragmented memories, reincarnated, transmigrated, "
                "nameless drifter, amnesia. Never write a sentence here. "
                "Use reincarnated when they grew up in this world after rebirth. "
                "Use transmigrated for same-day portal/summon/truck/body-drop into this world. "
                "Do not default to tragedy, destiny, noble bloodline, or revenge."
            ),
            "memory_policy": (
                "Return ONLY one short phrase from: ordinary memory, remembers former life, former life fragments, "
                "details emerge through choices, rumors may be wrong, private details stay private. "
                "For transmigrated same-day drops, prefer remembers former life or former life fragments. "
                "For reincarnated childhood, prefer former life fragments."
            ),
            "character_backstory": (
                "Generate 2-4 concise third-person sentences of actual character history, never I/my. "
                "Refer to the character with the pronouns in `pronouns` (they follow player_sex). "
                "If start_location is set, the last sentence leaves the character at start_location. "
                "INVENT a FRESH job, city, death/transport method, and arrival detail every roll — do NOT reuse stock clones. "
                "BANNED stock motifs (never use): Seoul warehouse, expired coffee, half-eaten bento, coin that always lands heads, "
                "collapsing ceiling + blue light, dust-covered alley + rusted wrench, Neo-Silicon, Iron Spire, night-shift forklift clones, "
                "freight and labels, schedules and sore feet, bent pair of glasses, 'no free hero kit', "
                "'not as a native already living a local plot', work-yard fence line, dirt-road-at-the-edge clones. "
                "Only for transmigrated or reincarnated starts: give the former life a job and a way of crossing over that fit that former world, "
                "a different one each roll. For every other backstory_mode the whole history happens in this world: a life that fits "
                "world_style, tech_level and start_location, with no other-world office work, screens or neon unless this world has them. "
                "IMPORTANT: backstory_mode 'transmigrated' means TRANSPORT from another life/world — not a native fantasy biography. "
                "For transmigrated REQUIRED structure: (1) concrete life BEFORE transport (job, place, ordinary stakes in the former world); "
                "(2) HOW they were transported (death, truck, summon ritual, portal, body-drop); "
                "(3) start at the moment of arrival or the hours just before — not already living as a local merchant/exile mid-plot. "
                "Do NOT write disgraced nobles, festival guests, or local coup exiles as if they were always from this world. "
                "Do NOT paste skill names, weak-seed blurbs, compounding, or ability rules into the backstory. "
                "ONE coherent stance on magic. Match world_style. No chosen-one, free hero kit, or revenge-by-default. "
                "Return a single prose string (not a JSON list of sentences)."
            ),
            "hair": (
                "Hair ONLY: length + color + style in one short phrase, keeping engine_rolled's colour and length. "
                "No eyes, jaw, freckles, scars, or clothes. "
                "Do NOT reuse current_setup.hair if present — invent a different look. "
                "Avoid always defaulting to silver/cropped/grey tired face tropes."
            ),
            "facial_features": (
                "Face ONLY: eyes, freckles, scars, jaw, brows, marks — 2–5 short phrases. "
                "NEVER include hair (no 'cropped silver hair', braids, ponytails). "
                "No clothing. No personality essays. "
                "Do NOT return the overused stack 'grey eyes, tired lids, square jaw'. "
                "Do NOT reuse current_setup.facial_features — pick a fresh face."
            ),
            "appearance": (
                "Clothing / worn gear ONLY. Prefer zone tags in the form '<zone>: <item>; <zone>: <item>', "
                "in engine_rolled's colour and condition. "
                "Do NOT put hair or facial features here. "
                "Do NOT reuse current_setup.appearance if present. "
                "Portraits only use upper-body zones. Weak starts: ordinary clothes."
            ),
            "starter_gear": (
                "Return starter_gear as a list of item objects (see field_contract and depends_on): the three worn "
                "basics in FEET, TORSO and LEGS rewritten for this world unless locked, plus a few extras that fit "
                "the character's sex, race, origin, backstory, clothes in appearance and start_location. Mundane at Start."
            ),
            "starter_equipment": (
                "Comma-separated mundane starting items at Start (inventory). "
                "3–6 items matching THIS character's job/arrival — invent a fresh kit every roll, with tools, bags and "
                "clothes that follow the job. "
                "An isekai or modern arrival may keep dead pocket things from the former world; fantasy natives carry "
                "this world's own tools and no modern devices. Near-useless starts: no combat kit/legendaries. Match appearance."
            ),
            "world_races": "Generate a concise comma-separated list of peoples/species only. Include human unless excluded. Never power labels like Low-Power Human, and never skill/growth slogans.",
            "tech_level": (
                "The level of technology people live with, as an era of technology: stone, bronze, iron, medieval, renaissance, "
                "early industrial, industrial, modern, near future, far future or spacefaring, optionally with one qualifier. "
                "It must fit world_style. Not a mood, a genre, or a magic word."
            ),
            "race_magic_rules": "Generate clear per-race magic access rules only. State who can cast, training vs innate, taboos. Do NOT paste global skill compounding delays, cooldowns, or player power fantasy.",
            "race_ability_rules": (
                "Describe, for each people in world_races, their non-spell gifts and learned racial arts as they are for that people as a whole: "
                "modest innate senses or knacks, and what training can add. Plain prose, one or two sentences per people. "
                "It is about the peoples, not the player character, and it uses words, not tabletop shorthand (no d20, 1d6, long rest, feet ranges)."
            ),
            "narration_detail": "Generate one prose-detail preference such as concise, balanced, rich, expansive, or a short custom rule for how much scene text each turn should include.",
            "loot_rarity": "Generate one loot rarity policy. It should control how often mundane, rare, enchanted, unique, or legendary items appear.",
            "inventory_weight_limit": "Generate a practical base carry weight limit as a number. Low-powered starts should be modest; superhuman starts can be higher if supported.",
            "inventory_slot_limit": "Generate a practical packed inventory slot limit as a number. Backpacks and containers can change slots later, but base slots should stay understandable.",
            "inventory_rules": (
                "Describe how carrying and equipment work in this world for everyone: how much a person can haul, whether packs, carts, "
                "pack animals, magic or tech storage exist and how common they are, and what wearing many accessories costs. "
                "It is a world rule, not tied to the player's skills or rank, and it fits magic_level and tech_level."
            ),
            "custom_skills": (
                "Write custom_skills in field_contract.shape from nearby_setup. Two to five phrases: one to "
                "three proficiencies this character learned in the life character_backstory describes, one "
                "sharing the first special ability's domain when there is one, then one or two training rules "
                "for this world. For a weak-seed or compounding start, lead with the seed proficiency at the "
                "lowest rank. User-locked custom_skills must not be rewritten."
            ),
            "quest_style": "Quest STRUCTURE only: how hooks arrive (emergent, job board, faction chains, personal mysteries). Never describe player skills, compounding, near-useless abilities, or power fantasy.",
            "faction_pressure": "Who squeezes the setting socially/politically (guilds, cults, military, local disputes). Never player skill growth or delayed compounding slogans.",
            "economy": "How goods and money move (scarce, coin-driven, barter, guild markets). Never skills, abilities, or compounding.",
            "npc_stat_scaling": "NPC rank pressure vs the player only (mostly weaker, near player, relative ranks, elite-heavy). Never level-delay timers or player skill compounding.",
            "npc_skill_frequency": "How often NPCs have special skills (rare specialists, some trained). Not player growth rules.",
            "npc_density": "How crowded scenes feel (sparse, moderate, dense, faction patrols). No skill slogans.",
            "rank_scale": "A rank ladder string only such as F,E,D,C,B,A,S,SS,SSS.",
            "skill_style": "Short skill-learning policy only (standard, generous, training-heavy, strict). Put long compounding essays in custom_skills instead.",
            "custom_style": (
                "Describe the world in one to three sentences, using depends_on.agree_with (world_style, tone, tech_level, "
                "magic_level) and field_intent as the context: what the land and its climate are like, who lives there and "
                "who holds power, how magic or technology sits in daily life, how power is earned by anyone who has it, and "
                "the mood of play. Write about the place and its people. Power and growth rules belong in custom_skills."
            ),
            "world_style": "Setting/genre phrase only: a few words naming the era, the genre and the kind of place. Not an ability description.",
        }
        contract = field_contract(field)
        field_intent = intent_slice_for_field(intent_plan, field)
        contract_rules = [
            f"Field kind: {contract.get('kind') or 'short_phrase'}.",
            str(contract.get("forbidden") or ""),
            "depends_on.agree_with lists the settings this value must fit; locked_parents are immutable.",
        ]
        if contract.get("allowed_values"):
            contract_rules.append(
                "Allowed values (pick one exactly unless custom is clearly required by field_context): "
                + ", ".join(str(v) for v in contract["allowed_values"])
            )
        # Fresh examples for this call only (playtest #26). The contract's
        # fixed list went out on every roll and was pasted back.
        try:
            drawn_examples = setup_examples(field, current_setup, rolled=setup_rolls.get(field))
        except Exception:
            drawn_examples = []
        if drawn_examples:
            contract_rules.append(examples_rule(field) + " " + " | ".join(drawn_examples))
        if contract.get("ban_growth_slogans") or contract.get("ban_growth_timers"):
            contract_rules.append(
                "Reject any answer about compounding skills, near-useless skills, level delays, or cooldowns for this field. "
                "Those belong in custom_skills / growth speed fields only."
            )
        prompt = {
            "task": f"Generate one setup value for {field}.",
            "field": field,
            "current_value": current_setup.get(field),
            "nearby_setup": nearby_setup,
            "locked_setup": locked_setup,
            "field_context": field_context,
            "field_contract": {key: value for key, value in contract.items() if key not in {"examples", "fallback"}},
            "depends_on": _field_dependency_context(field, current_setup, locked_fields),
            "field_intent": field_intent,
            "intent_plan_summary": {
                "genre": intent_plan.get("genre"),
                "isekai": intent_plan.get("isekai"),
                "difficulty": intent_plan.get("difficulty"),
                "adapter_hint": intent_plan.get("adapter_hint"),
                "dm_stance": intent_plan.get("dm_stance"),
            }
            if intent_plan.get("raw_idea") or intent_plan.get("genre") or intent_plan.get("isekai")
            else {},
            "field_note": field_notes.get(field, ""),
            "return_shape": {field: "one generated custom phrase for the Custom box" if is_multi_select else "generated value"},
            "rules": base_rules
            + [r for r in contract_rules if r]
            + [
                "If field_intent is present, use only those intent keys for this field; do not invent values from unrelated idea words.",
                "If field_context.random_selected is true, use field_context.selected_values as weighted inspiration, not as the final output.",
                "For multi_select fields, always return one generated custom phrase. Do not return existing option labels as the final value.",
                "For multi_select fields, checked options are weights/inspiration only. The UI will always place your result under Custom.",
                "For world_races, include human unless the concept strongly excludes humans.",
                "For player_public_name and player_title, blank is the normal result; only fill these rare fields when the existing backstory makes them clearly useful.",
                "For previous_life_age and previous_life_sex, blank is the normal result unless the setup clearly includes reincarnation, transmigration, rebirth, or remembered former life.",
            ],
        }
        if setup_rolls.get(field):
            prompt["engine_rolled"] = dict(setup_rolls[field])
            prompt["rules"] = list(prompt.get("rules") or []) + [EXAMPLE_ROLLED_RULE]
        # Diversity seeds stop 8B from welding one stock clone across re-rolls
        if field == "character_backstory":
            prompt["pronouns"] = pronouns_for_setup(current_setup)
            prompt["diversity_seed"] = random.randint(1000, 999999)
            prompt["ban_stock_motifs"] = [
                "Seoul warehouse",
                "expired coffee",
                "half-eaten bento",
                "coin that always lands heads",
                "collapsing ceiling + blue light",
                "dust-covered alley + rusted wrench",
            ]
            prompt["rules"] = list(prompt.get("rules") or []) + [
                f"Diversity seed {prompt['diversity_seed']}: invent a NEW job/city/transport/arrival — never the banned stock motifs.",
                "Return one prose string, not a list of sentences.",
            ]
            mode_l = str(current_setup.get("backstory_mode") or "").lower()
            if "transmigrat" in mode_l or bool(intent_plan.get("isekai")):
                prompt["rules"] = list(prompt.get("rules") or []) + [
                    "End the backstory at NEW-WORLD arrival (or hours just before). "
                    "Do not leave the character still living their Earth job as the playable present.",
                    "start_location (if known) is the arrival site — match the final sentence to that place type.",
                    "Play Start = moment of teleport/death-wake in the new world — never previous-life workplace.",
                ]
        if field == "starter_equipment":
            prompt["diversity_seed"] = random.randint(1000, 999999)
            prompt["ban_default_kit"] = [
                "rusted wrench",
                "copper coins always",
                "worn satchel + rain-slicked hoodie + scuffed sneakers stack",
            ]
            # `kit_seeds_inspiration_only` used to ship four real entries out of
            # STARTER_KIT_SEED_POOL, labelled "inspiration only". Measured on
            # qwen3:8b over 6 rolls: 4 came back a VERBATIM copy of a shown
            # seed, and span overlap with the seeds shown was 80.6% against
            # 7.2% for the seeds not shown -- an 11x control ratio, so this was
            # copying and not just what a kit looks like. Two rolls returned
            # the identical kit, which is the thing the rule below spent its
            # words asking the model not to do.
            #
            # The pool stays: pick_starter_kit_seed still draws from it on the
            # LLM-unavailable path, where a repeated kit beats no kit.
            prompt["rules"] = list(prompt.get("rules") or []) + [
                f"Diversity seed {prompt['diversity_seed']}: fresh mundane kit matching role; phones/keys/ID ok for modern isekai.",
                "Build the kit from this character's own role and setting: three to six "
                "ordinary things they would actually be carrying, and nothing generically "
                "adventurous.",
            ]
        if field == "start_location":
            mode_l = str(current_setup.get("backstory_mode") or "").lower()
            idea_l = str(current_setup.get("_randomize_idea") or intent_plan.get("raw_idea") or "").lower()
            isekaiish = (
                "transmigrat" in mode_l
                or bool(intent_plan.get("isekai"))
                or any(m in idea_l for m in ("isekai", "transmigrat", "truck", "another world"))
            )
            if isekaiish:
                try:
                    from app.setup_composer import (
                        detect_location_theme,
                        pick_isekai_arrival_location,
                    )

                    prompt["diversity_seed"] = random.randint(1000, 999999)
                    theme_id = detect_location_theme(
                        world_style=str(current_setup.get("world_style") or ""),
                        genre=str(intent_plan.get("genre") or current_setup.get("world_style") or ""),
                        idea=str(idea_l or ""),
                        session_theme=intent_plan if isinstance(intent_plan, dict) else None,
                    )
                    # A theme id is a label, not a name to copy. The arrival
                    # BANK deliberately does not ship: six real entries used to
                    # go out as `arrival_location_seeds`, and ~44% of live
                    # arrival names came back a verbatim member of the list the
                    # model had just been shown. theme_hint below carries the
                    # shape without naming a single place, and the banks stay
                    # where they are load-bearing -- the offline floor below.
                    prompt["arrival_location_theme"] = theme_id
                    theme_hint = {
                        # "prison of light" was spelled out here and is itself a
                        # literal entry in the celestial bank -- the hint was
                        # leaking a name while the seeds key was being removed.
                        "celestial": "heavens/afterlife names for a place of confinement, blank map, no free movement",
                        "cyberpunk": "neon megacity / corpo / undercity arrival names",
                        "steampunk": "brass, airship, gaslamp, clockwork arrival names",
                        "wasteland": "scrap, ash, bunker, radiation-fence arrival names",
                        "space": "station airlock / hab / docking ring arrival names",
                        "noir": "rainy city crime-scene arrival names",
                        "undersea": "pressure lock / coral / trench arrival names",
                        "arctic": "ice road / glacier outpost arrival names",
                        "desert": "dune / oasis / caravanserai arrival names",
                        "gothic": "manor / crypt / chapel arrival names",
                        "fantasy": "gate / yard / pier / road-cut arrival names",
                        # No theme matched the setting. Do NOT hand this world a
                        # fantasy hint -- that default is what opened superhero
                        # and heist games at a gate-town. Ask for a name built
                        # from the setting the player actually described.
                        "generic": (
                            "a plain threshold drawn from THIS setting's own vocabulary — "
                            "wherever someone would first set foot in it"
                        ),
                    }.get(theme_id, "arrival names that fit the setting described")
                    prompt["rules"] = list(prompt.get("rules") or []) + [
                        "Isekai/transmigrated: start_location MUST be the NEW-WORLD arrival site "
                        f"matching theme '{theme_id}' ({theme_hint}) — NEVER Seoul/warehouse/office/"
                        "apartment/hospital on Earth.",
                        "Play begins the moment they arrive/die-and-wake — not mid previous-life shift.",
                        "Build the arrival name out of this setting's own vocabulary: two to four "
                        "words naming a threshold someone could stand in. Do not reuse a name from "
                        "any other world you have seen.",
                    ]
                    if theme_id == "celestial":
                        prompt["rules"].append(
                            "Celestial/heavens starts: the player is confined — map is blank and "
                            "they cannot walk free until the story changes confinement."
                        )
                    # There used to be a `prompt["_fallback_arrival_location"]`
                    # here holding one real bank entry. Nothing ever read it --
                    # grep found the write and no consumer anywhere in app/,
                    # static/, tools/ or tests/. Its only effect was to put a
                    # bank name in front of the model on every isekai roll. The
                    # genuine offline floors are elsewhere and do not go through
                    # the prompt at all: `_setup_field_fallback` (llm.py, the
                    # LLM-unavailable path) and `resolve_start_location`
                    # (setup_composer.py), both calling the same picker.
                except Exception:
                    pass
        if field == "appearance":
            # Same removal as the kit above, on its own evidence rather than by
            # analogy: 2 of 6 rolls came back a verbatim copy of a shown seed,
            # with 36.4% span overlap against 13.6% for the seeds not shown.
            # A weaker signal than the kit's, but two verbatim copies is not
            # ambiguous, and "inspiration_only is optional spice not a required
            # menu" is another instruction arguing with its own contents.
            #
            # APPEARANCE_SEED_POOL stays for pick_appearance_seed.
            prompt["diversity_seed"] = random.randint(1000, 999999)
            prompt["rules"] = list(prompt.get("rules") or []) + [
                f"Diversity seed {prompt['diversity_seed']}: invent a fresh clothing set "
                "from this character's own role, climate and means; use zone tags.",
            ]
    else:
        prompt_current_setup = current_setup
        if group == "character":
            prompt_current_setup = {
                "player_name": current_setup.get("player_name"),
                "player_public_name": current_setup.get("player_public_name"),
                "player_title": current_setup.get("player_title"),
                "player_age": current_setup.get("player_age"),
                "player_sex": current_setup.get("player_sex"),
                "previous_life_age": current_setup.get("previous_life_age"),
                "previous_life_sex": current_setup.get("previous_life_sex"),
                "backstory_mode": current_setup.get("backstory_mode"),
                "memory_policy": current_setup.get("memory_policy"),
                "character_backstory": current_setup.get("character_backstory"),
                "special_abilities": current_setup.get("special_abilities"),
                "starter_gear": current_setup.get("starter_gear"),
            }
        prompt = {
            "task": "Generate playable setup values for an endless AI RPG. Return the generated JSON object only.",
            "group": group,
            "current_setup": prompt_current_setup,
            "locked_setup": locked_setup,
            "return_fields": return_fields,
            "field_contracts": _field_contracts_for_prompt(return_fields, current_setup, locked_fields, setup_rolls),
            "character_identity_rules": [
                "player_name is the character's personal/legal name: a given name, or a given name plus a family name. Not a nickname, handle, callsign, epithet, role word, or a byname built from an adjective and a noun.",
                "player_name must read as the character's player_sex (locked_setup or current_setup wins; otherwise decide player_sex first) and fit the culture of world_style. A transmigrated or reincarnated character may keep a former-world name.",
                "player_public_name is rare. Leave it blank by default; fill it only when the backstory implies an alias, public handle, former-world name, or name strangers would plausibly know. Nicknames and street names go here, not in player_name.",
                "player_title is rare. Leave it blank by default; fill it only when reputation, formal office, reincarnated former power, high strength, infamous deeds, or local rumors make a title more playable.",
                "player_age and player_sex are current-life descriptive identity fields. Prefer male/female for ordinary humanoids; rare exotic sex categories only when the world supports them. Keep them concise, and do not make them behavior constraints or stereotypes.",
                "previous_life_age and previous_life_sex are only for reincarnated, transmigrated, reborn, or former-life starts. Leave them blank for ordinary known, hidden, or nameless starts without former-life memory.",
                "Backstory mode affects both optional identity fields: reincarnated/transmigrated characters may carry former-world names or former-rank titles, while hidden/amnesia/nameless starts often stay blank unless the backstory gives NPC-facing clues.",
                "backstory_mode must be a short label (known/transmigrated/reincarnated/...), never a prose sentence.",
                "memory_policy must be a short phrase (ordinary memory / remembers former life / former life fragments/...), never a menu dump.",
                "character_backstory: third person only; 2-4 sentences. Refer to the character with the pronouns of player_sex: she/her for female, he/him for male, they/them otherwise.",
                "transmigrated = former-world life + transport method + start at arrival (or just before). Never a native-only fantasy plot with a bolted-on 'woke in another world' sentence.",
                "reincarnated = grew up in this world + former-life fragments. body transmigration = old mind in a local body.",
                "Prefer the word transmigrated for the mode; do not confuse the AI with using 'isekai' as the backstory_mode label.",
                "Do not write first-person diary voice (I/my). Do not invent chosen-one destiny or paste skill/compounding text into backstory.",
                "custom_skills and special_abilities should fit the concrete backstory, race rules, world rules, and any optional identity fields already generated.",
                "custom_skills follows field_contracts.custom_skills.shape: named proficiencies with start rank, tracking and hard limit, and training rules, one comma-separated string.",
                "special_abilities: use each card's locked + prerequisites for learned vs starting powers. Empty list means no special powers.",
            ],
            "rules": base_rules
            + [
                "Generate fields one at a time in the order requested. Later fields must fit earlier current_setup values.",
                "field_contracts[field].agree_with lists the settings that field must fit; locked_parents are immutable; decide_first names a parent not set yet, so decide it before the child and keep the child consistent with it.",
                "world_style names the setting in a phrase. custom_style describes the world: the land and its climate, who lives there and who holds power, how magic or technology sits in daily life, how power is earned by anyone who has it, and the mood of play. It is about the place and its people.",
                "field_contracts is binding. When a field lists allowed_values, return one of those strings EXACTLY as written -- lowercase, no synonyms, no free text. 'low', 'low-magic', and 'limited to guilds' are all wrong for a field whose allowed_values are rare/forbidden/common utility/cultivation/none; pick the closest listed value instead.",
                "Boolean fields take true or false, not a label.",
            ],
        }
    if text_mode:
        source_length = len(str(current_setup.get("_optimize_text") or ""))
        prompt_length = len(str(current_setup.get("_user_prompt") or ""))
        token_cap = max(220, min(620, (source_length + prompt_length) // 3 + 180))
    elif return_fields == ["player_name"]:
        token_cap = 80
    elif return_fields == ["special_abilities"]:
        token_cap = 700
    elif return_fields == ["starter_gear"]:
        token_cap = 700
    elif not text_mode and return_fields == ["character_backstory"]:
        token_cap = 360
    elif not text_mode and return_fields == ["custom_skills"]:
        token_cap = 640
    elif not text_mode and len(return_fields) == 1:
        token_cap = 180
    else:
        token_cap = _env_int("AI_RPG_RANDOMIZER_TOKENS", 520)

    # Expand OP_MC_FRAME / legacy ONE_SKILL_FRAME when rolling custom_skills
    if not text_mode and return_fields == ["custom_skills"]:
        cur_skills = str(current_setup.get("custom_skills") or "")
        pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
        one_skillish = (
            "OP_MC_FRAME" in cur_skills
            or "ONE_SKILL_FRAME" in cur_skills
            or str(pf.get("growth") or "").lower() == "compounding"
            or str(pf.get("start_power") or "").lower() in {"near_useless", "weak"}
        )
        if one_skillish and isinstance(prompt, dict):
            abilities = current_setup.get("special_abilities")
            ability_hint = ""
            ability_name = ""
            if isinstance(abilities, list) and abilities:
                a0 = abilities[0] if isinstance(abilities[0], dict) else {}
                ability_name = str(a0.get("name") or "").strip()
                ability_hint = f"{ability_name}: {str(a0.get('description') or '')[:120]}"
            # Align with ability if present; otherwise invent — catalog is inspiration only.
            inspire = pick_seed_skill_domain(
                avoid=[ability_name] if ability_name else None,
                world_style=str(current_setup.get("world_style") or ""),
                genre=str((intent_plan.get("genre") if isinstance(intent_plan, dict) else "") or ""),
                magic_level=str(current_setup.get("magic_level") or ""),
                race_magic_enabled=current_setup.get("race_magic_enabled"),
                salt=f"custom_skills|{time.time_ns()}|{current_setup.get('player_name') or ''}",
            )
            prompt["task"] = (
                "Expand skill fiction rules for an OP MC / compounding seed run into a rich custom_skills string. "
                "Invent original skill fiction first. Leave long XP formulas for ability growth_math. "
                "If a seed ability already exists, align the skill name with it."
            )
            prompt["invention_first"] = True
            prompt["inspiration_only"] = [inspire] if inspire else []
            prompt["ban_overused_domains"] = sorted(OVERUSED_SEED_DOMAINS)
            prompt["quality_bar"] = {
                "lead": "weak seed skill: <Name>",
                "must_not": "OP_MC_FRAME skeleton alone; Observation/knots/barter clichés",
                "must_include": "rank F start, tracking style, XP sources in prose, late compounding path",
            }
            prompt["one_skill_expansion"] = {
                "seed_ability_if_any": ability_hint,
                "must_include": [
                    "exact seed skill/domain name (original, or aligned to seed ability)",
                    "starting rank/power (near-useless / F / level 1)",
                    "how compounding evolves toward late OP in fiction (not permanently weak)",
                    "how the DM or system tracks rank/level",
                    "how XP or progress is earned (practice, mentors, risk, breakthroughs) — prose, not formula tables",
                    "passives allowed (always-on ranks) as domain expressions",
                    "opening kit is thin (no free second combat toolkit at Start); more powers may unlock later in play",
                ],
                "math_home": "Put calculable XP/rank/OP-snowball formulas on special_abilities[].growth_math when abilities are rolled, not here.",
            }
            prompt["rules"] = list(prompt.get("rules") or []) + [
                "Output a single comma-separated custom_skills string (no bullets).",
                "Lead with 'weak seed skill: <Name>' using an original or ability-aligned name.",
                "Invent first; inspiration_only is optional spice if stuck — not a required menu.",
                "Never use banned overused domains from ban_overused_domains as the seed name.",
                "Do not invent a free multi-skill combat kit at Start; later unlocks are fine to foreshadow.",
                "Be concrete and tabletop-playable.",
            ]

    if idea_sparks_pkg and isinstance(prompt, dict) and idea_sparks_pkg.get("sparks"):
        # Inject once for all field groups (abilities already set earlier; others get it here).
        prompt.setdefault("idea_sparks", prompt_sparks(idea_sparks_pkg))
    # Why the abilities came from the seed pool instead of the model, if they did.
    # The UI shows this; a silent swap looked like "randomize always falls back".
    ability_fallback_reason = ""
    # custom_skills now answers with named proficiencies, each with rank,
    # tracking and limit (playtest #1). On Qwen3 8B that roll measured 39-43s
    # against the 45s default, so it gets the longer budget the other long
    # fields' retries already have.
    roll_timeout = (
        _model_timeout(90, 240, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT")
        if not text_mode and return_fields == ["custom_skills"]
        else _model_timeout(45, 240, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT")
    )
    try:
        result = _chat_json(
            "Return JSON only. Generate direct values. Do not explain. Do not echo the request.",
            json.dumps(prompt, ensure_ascii=True),
            timeout=roll_timeout,
            phase="setup_randomize",
            max_tokens=token_cap,
        )
        validated = _validate_setup_randomization(group, result, current_setup)
    except Exception as first_exc:
        # Small local models often break ability JSON shape — fall back instead of hard-failing setup.
        if return_fields == ["special_abilities"]:
            ability_fallback_reason = _trim_text(str(first_exc) or first_exc.__class__.__name__, 240)
            validated = {"special_abilities": _fallback_special_abilities(current_setup)}
        elif return_fields == ["starter_gear"]:
            validated = {
                "starter_gear": _fallback_starter_gear(current_setup),
                "fallback_used": True,
                "fallback_reason": _trim_text(str(first_exc) or first_exc.__class__.__name__, 240),
            }
            validated["starter_equipment"] = gear_names(validated["starter_gear"])
        else:
            raise first_exc
    if not text_mode and return_fields == ["player_name"]:
        current_name = str(current_setup.get("player_name") or "").strip().lower()
        generated_name = str(validated.get("player_name") or "").strip()
        if current_name and generated_name.lower() == current_name:
            retry_prompt = {
                "task": "Generate one new personal/legal RPG character name (Given or Given + family).",
                "forbidden_name": current_setup.get("player_name"),
                "return_shape": {"player_name": "new personal name that is not a nickname"},
                "name_rules": [
                    "Not a nickname, handle or epithet: a given name, optionally with a family name.",
                    "Make it fit the character's world, people and sex.",
                ],
            }
            validated = _validate_setup_randomization(
                group,
                _chat_json(
                    "Return JSON only. Create a different personal name, not a nickname. Do not explain.",
                    json.dumps(retry_prompt, ensure_ascii=True),
                    timeout=_model_timeout(30, 120, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                    phase="setup_randomize_name_retry",
                    max_tokens=80,
                ),
            )
        # Always clamp nickname-style model output to a real personal name.
        validated["player_name"] = _sanitize_player_name(
            validated.get("player_name"),
            forbidden=str(current_setup.get("player_name") or ""),
            setup=current_setup,
        )
    elif not text_mode and return_fields == ["character_backstory"]:
        # Quality gate: invent → verify → retry on deny → diversified bank fallback
        # (same shape as special_abilities quality_gate_abilities).
        from app.setup_composer import (
            _normalize_backstory_prose,
            quality_gate_backstory,
        )

        mode_for_story = str(
            current_setup.get("backstory_mode") or validated.get("backstory_mode") or ""
        )
        idea_s = str(
            current_setup.get("_randomize_idea")
            or (intent_plan or {}).get("raw_idea")
            or ""
        )
        world_s = str(current_setup.get("world_style") or "")
        mem_s = str(current_setup.get("memory_policy") or validated.get("memory_policy") or "")
        transmig = "transmigrat" in mode_for_story.lower() or bool(
            (intent_plan or {}).get("isekai")
        )
        denials: list[dict[str, Any]] = []
        quality_source = "llm"
        diversity_seed = random.randint(1000, 999999)
        current_story = _normalize_backstory_prose(validated.get("character_backstory"))
        validated["character_backstory"] = current_story

        for attempt in range(1, BACKSTORY_QUALITY_MAX_ATTEMPTS + 1):
            gate = quality_gate_backstory(
                current_story,
                mode=mode_for_story,
                idea=idea_s,
                world_style=world_s,
                memory_policy=mem_s,
                rejected="" if attempt == 1 else current_story,
                auto_repair=False,  # invent-first; fallback only after max attempts
                seed=diversity_seed + attempt,
            )
            if gate.get("ok"):
                quality_source = "llm" if attempt == 1 else f"llm_retry_{attempt}"
                validated["character_backstory"] = _normalize_backstory_prose(
                    gate.get("story") or current_story
                )
                validated["quality_gate"] = {
                    "ok": True,
                    "source": quality_source,
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "denials": denials,
                    "kind": "character_backstory",
                }
                break
            rep = gate.get("report") if isinstance(gate.get("report"), dict) else {}
            denials.append(
                {
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "denial_summary": gate.get("denial_summary") or [],
                    "hard_fail": rep.get("hard_fail") or [],
                    "soft": rep.get("soft") or [],
                }
            )
            if attempt >= BACKSTORY_QUALITY_MAX_ATTEMPTS:
                # Exhausted invent/retry — diversified bank / repair fallback (like ability seed pool).
                final_gate = quality_gate_backstory(
                    current_story,
                    mode=mode_for_story or ("transmigrated" if transmig else "known"),
                    idea=idea_s,
                    world_style=world_s,
                    memory_policy=mem_s,
                    rejected=current_story,
                    auto_repair=True,
                    seed=diversity_seed + 99,
                )
                validated["character_backstory"] = _normalize_backstory_prose(
                    final_gate.get("story") or current_story
                )
                validated["quality_gate"] = {
                    "ok": bool(final_gate.get("ok")),
                    "source": final_gate.get("source") or "fallback_transmigration_bank",
                    "attempt": attempt,
                    "score": final_gate.get("score"),
                    "denials": denials,
                    "reason": "quality_denied_max_attempts",
                    "kind": "character_backstory",
                    "denial_summary": final_gate.get("denial_summary") or [],
                }
                quality_source = str(final_gate.get("source") or "fallback")
                break
            # Another invent pass with concrete denial feedback
            retry_prompt = _backstory_quality_retry_prompt(
                denied=gate,
                mode=mode_for_story,
                idea=idea_s,
                world_style=world_s,
                rejected=current_story,
                attempt=attempt,
                transmig=transmig,
                nearby_setup=prompt.get("nearby_setup") if isinstance(prompt, dict) else current_setup,
                pronouns=pronouns_for_setup(current_setup),
            )
            try:
                retried = _validate_setup_randomization(
                    group,
                    _chat_json(
                        "Return JSON only. Create a fresh concrete character history that passes the quality gate — not a synonym of the rejected clone.",
                        json.dumps(retry_prompt, ensure_ascii=True),
                        timeout=_model_timeout(30, 180, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                        phase="setup_randomize_backstory_retry",
                        max_tokens=360,
                    ),
                    current_setup,
                )
                current_story = _normalize_backstory_prose(
                    retried.get("character_backstory") or current_story
                )
                validated["character_backstory"] = current_story
            except Exception:
                # Keep current_story; next loop may fallback
                pass
        else:
            # for-else: loop completed without break (shouldn't with range max)
            pass
    elif not text_mode and (
        return_fields == ["special_abilities"]
        or group == "special_abilities"
        or (len(return_fields) == 1 and return_fields[0] == "special_abilities")
    ):
        existing = (
            current_setup.get("special_abilities")
            if isinstance(current_setup.get("special_abilities"), list)
            else []
        )
        fc = current_setup.get("_field_context") if isinstance(current_setup.get("_field_context"), dict) else {}
        origin = "both"
        pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
        one_skillish = str(pf.get("growth") or "").lower() == "compounding" or str(
            pf.get("start_power") or ""
        ).lower() in {"near_useless", "weak"}
        count_min, count_max = _ability_count_bounds(fc)
        target_count = _roll_ability_count(fc, one_skillish=one_skillish)
        # Persist roll so retries / fallback / validate all share the same target.
        fc = dict(fc)
        fc["target_count"] = target_count
        fc["requested_count"] = target_count
        fc["count_rolled"] = True
        current_setup["_field_context"] = fc
        denials: list[dict[str, Any]] = []
        quality_source = "llm"
        from app.player_resources import magic_allows_mana as _gate_magic_allows_mana

        _gate_magic_ok = _gate_magic_allows_mana(str(current_setup.get("magic_level") or ""), current_setup)
        # Quality gate: invent → verify → retry on deny → seed-pool fallback after 2–3 denials.
        for attempt in range(1, ABILITY_QUALITY_MAX_ATTEMPTS + 1):
            generated = validated.get("special_abilities")
            gen_list = generated if isinstance(generated, list) else []
            gen_list = _enforce_ability_count(gen_list, target_count, current_setup=current_setup)
            # Clone costs (the same meditation-hour recharge on every card) have a deterministic
            # repair. Run it before the gate: a batch denial for it cost a model retry that the 8B
            # answered by echoing the prompt, and the empty reply was padded from the seed pool.
            gen_list = diversify_ability_costs(gen_list, force=False, magic_ok=_gate_magic_ok)
            validated["special_abilities"] = gen_list
            # Duplicate of current form is an automatic quality deny.
            if _abilities_match_existing(gen_list, existing):
                gate = {
                    "ok": False,
                    "score": 0,
                    "abilities": gen_list,
                    "reports": [],
                    "denial_summary": ["duplicate_of_existing_abilities"],
                }
            else:
                gate = quality_gate_abilities(
                    gen_list,
                    existing=existing,
                    one_skillish=one_skillish,
                    origin=origin,
                    require_strong_math=True,
                )
            if gate.get("ok"):
                quality_source = "llm" if attempt == 1 else f"llm_retry_{attempt}"
                validated["special_abilities"] = gate.get("abilities") or gen_list
                validated["quality_gate"] = {
                    "ok": True,
                    "source": quality_source,
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "denials": denials,
                }
                break
            denials.append(
                {
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "denial_summary": gate.get("denial_summary") or [],
                    "reports": [
                        {
                            "name": r.get("name"),
                            "score": r.get("score"),
                            "hard_fail": r.get("hard_fail"),
                            "soft": r.get("soft"),
                        }
                        for r in (gate.get("reports") or [])[:6]
                    ],
                }
            )
            if attempt >= ABILITY_QUALITY_MAX_ATTEMPTS:
                # Prefer keeping individually-passing inventions over wiping the whole batch.
                salvaged: list[dict[str, Any]] = []
                for rep in gate.get("reports") or []:
                    if not rep.get("ok"):
                        continue
                    ab = rep.get("ability")
                    if isinstance(ab, dict) and str(ab.get("name") or "").strip():
                        salvaged.append(dict(ab))
                # Also accept repaired list entries that pass a solo re-check
                if not salvaged:
                    for ab in gate.get("abilities") or gen_list:
                        if not isinstance(ab, dict):
                            continue
                        solo = evaluate_ability_quality(
                            ab,
                            existing=existing,
                            one_skillish=one_skillish,
                            origin=origin,
                            require_strong_math=True,
                        )
                        if solo.get("ok"):
                            salvaged.append(dict(ab))
                if salvaged:
                    validated = {
                        "special_abilities": _enforce_ability_count(
                            salvaged, target_count, current_setup=current_setup
                        ),
                        "quality_gate": {
                            "ok": True,
                            "source": f"llm_salvage_after_{attempt}",
                            "attempt": attempt,
                            "denials": denials,
                            "reason": "salvaged_passing_abilities",
                            "score": gate.get("score"),
                            "target_count": target_count,
                        },
                    }
                    quality_source = "llm_salvage"
                else:
                    # Exhausted invent/retry budget — curated seed-pool fallbacks.
                    validated = {
                        "special_abilities": _enforce_ability_count(
                            _fallback_special_abilities(current_setup),
                            target_count,
                            current_setup=current_setup,
                        ),
                        "quality_gate": {
                            "ok": True,
                            "source": "fallback_seed_pool",
                            "attempt": attempt,
                            "denials": denials,
                            "reason": "quality_denied_max_attempts",
                            "target_count": target_count,
                        },
                    }
                    quality_source = "fallback_seed_pool"
                break
            # Another invent pass with concrete denial feedback (not fallback yet).
            retry_prompt = _ability_quality_retry_prompt(
                denied=gate,
                existing=existing,
                origin=origin,
                intent_plan=intent_plan,
                attempt=attempt,
                count_min=target_count,
                count_max=target_count,
            )
            if isinstance(retry_prompt, dict):
                retry_prompt["target_count"] = target_count
                retry_prompt["rules"] = list(retry_prompt.get("rules") or []) + [
                    f"Return exactly {target_count} special_abilities — count was pre-rolled; do not change it."
                ]
            try:
                validated = _validate_setup_randomization(
                    group,
                    _chat_json(
                        "Return JSON only. Fix quality denials with original inventions.",
                        json.dumps(retry_prompt, ensure_ascii=True),
                        timeout=_model_timeout(30, 180, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                        phase="setup_randomize_abilities_quality_retry",
                        max_tokens=700,
                    ),
                    current_setup,
                )
            except Exception:
                # Model failed mid-retry (an 8B often echoes the retry prompt back).
                validated = {"special_abilities": []}
            if not validated.get("special_abilities"):
                # Keep the model's own last batch rather than an empty list the next pass pads from
                # the seed pool and scores as "llm_retry". If it still fails, the last attempt's
                # salvage keeps whichever cards pass alone; the pool is only the final fallback.
                validated = {"special_abilities": [dict(a) for a in gen_list if isinstance(a, dict)]}
        if ability_fallback_reason or quality_source == "fallback_seed_pool":
            # The gate above re-scores whatever list it was handed, so a seed-pool
            # list passes as source "llm". Say where the cards really came from.
            reason = ability_fallback_reason or (
                f"the model's abilities failed the quality gate {ABILITY_QUALITY_MAX_ATTEMPTS} times"
            )
            validated["fallback_used"] = True
            validated["fallback_reason"] = reason
            if isinstance(validated.get("quality_gate"), dict):
                validated["quality_gate"]["source"] = (
                    "fallback_model_error" if ability_fallback_reason else "fallback_seed_pool"
                )
                validated["quality_gate"]["reason"] = reason
        # Soft polish only after quality pass / fallback (never mask a failed gate).
        abilities_out = validated.get("special_abilities")
        if isinstance(abilities_out, list):
            # Always break clone costs (meditation-hour spam) before further polish.
            from app.player_resources import magic_allows_mana as _magic_allows_mana

            abilities_out = diversify_ability_costs(
                abilities_out,
                force=False,
                magic_ok=_magic_allows_mana(str(current_setup.get("magic_level") or ""), current_setup),
            )
            # Fallback path may already have math; LLM path must already be calculable.
            force_fill = quality_source == "fallback_seed_pool"
            polished = _ensure_ability_growth_math(abilities_out, force_fill=force_fill)
            if quality_source != "fallback_seed_pool":
                polished = _maybe_optimize_ability_growth_math(
                    polished,
                    intent_plan=intent_plan,
                    current_setup=current_setup,
                )
                # Re-check once after optimize — if polish broke quality, keep pre-optimize.
                re_gate = quality_gate_abilities(
                    polished,
                    existing=existing,
                    one_skillish=one_skillish,
                    origin=origin,
                    require_strong_math=True,
                )
                if re_gate.get("ok"):
                    validated["special_abilities"] = re_gate.get("abilities") or polished
                else:
                    validated["special_abilities"] = abilities_out
            else:
                validated["special_abilities"] = polished

            # Cross-check: near-duplicates → rework weaker → remake → re-check (rinse/repeat).
            try:
                dedupe = ensure_distinct_abilities(
                    validated.get("special_abilities") if isinstance(validated.get("special_abilities"), list) else [],
                    existing=existing,
                    origin=origin,
                    one_skillish=one_skillish,
                    world_style=str(current_setup.get("world_style") or ""),
                    magic_level=str(current_setup.get("magic_level") or ""),
                    race_magic_enabled=current_setup.get("race_magic_enabled"),
                    max_rounds=ABILITY_DEDUPE_MAX_ROUNDS,
                    use_llm=True,
                )
                if isinstance(dedupe.get("abilities"), list) and dedupe["abilities"]:
                    # Final quality pass after dedupe swaps
                    post = quality_gate_abilities(
                        dedupe["abilities"],
                        existing=existing,
                        one_skillish=one_skillish,
                        origin=origin,
                        require_strong_math=True,
                        auto_repair=True,
                    )
                    if post.get("ok"):
                        validated["special_abilities"] = post.get("abilities") or dedupe["abilities"]
                    else:
                        # Keep distinct set even if soft quality dips; avoid reintroducing near-dups
                        validated["special_abilities"] = dedupe["abilities"]
                    if isinstance(validated.get("quality_gate"), dict):
                        validated["quality_gate"]["dedupe"] = {
                            "ok": bool(dedupe.get("ok")),
                            "rounds": dedupe.get("rounds"),
                            "log": dedupe.get("log") or [],
                            "pairs_remaining": dedupe.get("pairs_remaining") or [],
                        }
            except Exception as dedupe_exc:
                if isinstance(validated.get("quality_gate"), dict):
                    validated["quality_gate"]["dedupe_error"] = str(dedupe_exc)[:200]

            # Final hard enforce of the pre-rolled count
            validated["special_abilities"] = _enforce_ability_count(
                validated.get("special_abilities") if isinstance(validated.get("special_abilities"), list) else [],
                target_count,
                current_setup=current_setup,
            )
            # After powers exist: roll lock count, lock strongest, set prereqs only on those
            try:
                validated["special_abilities"] = assign_ability_locks_after_creation(
                    validated.get("special_abilities") if isinstance(validated.get("special_abilities"), list) else [],
                    origin=origin,
                )
            except Exception:
                pass
            validated["special_abilities"] = ensure_an_opening_power(
                validated.get("special_abilities"), progression=one_skillish
            )
            # Last word on growth: every card (model, fallback, rework) gets engine math from its seed.
            validated["special_abilities"] = engine_ability_growth(validated.get("special_abilities") or [], current_setup)
            # Theme library: what was offered and used, and new model-made powers that verify
            # join the library for later calls. Never from a fallback; never fatal.
            try:
                offered_ids = list(current_setup.get("_offered_template_ids") or [])
                final = [a for a in validated.get("special_abilities") or [] if isinstance(a, dict)]
                used_ids = [str(a.get("template_id")) for a in final if str(a.get("template_id") or "new") not in {"", "new"}]
                ability_library.record_offered([{"id": i} for i in offered_ids])
                ability_library.record_used(used_ids)
                learned = []
                if not validated.get("fallback_used") and str(quality_source).startswith("llm"):
                    learned = ability_library.learn(final, current_setup)
                validated["ability_library"] = {
                    "themes": ability_library.theme_mix(current_setup),
                    "offered": len(offered_ids),
                    "from_templates": len(used_ids),
                    "learned": [e["name"] for e in learned],
                    "pool_cards": sum(1 for a in final if a.get("_seed_pool")),
                }
            except Exception as library_exc:
                validated["ability_library"] = {"error": str(library_exc)[:200]}
            if isinstance(validated.get("quality_gate"), dict):
                validated["quality_gate"]["final_count"] = len(validated["special_abilities"] or [])
                validated["quality_gate"]["target_count"] = target_count
                locked_n = sum(
                    1
                    for a in (validated.get("special_abilities") or [])
                    if isinstance(a, dict) and a.get("locked")
                )
                validated["quality_gate"]["locked_count"] = locked_n
            validated["ability_count_roll"] = {
                "target": target_count,
                "min": count_min,
                "max": count_max,
                "quantity_locked": bool(fc.get("quantity_locked")),
                "locked_count": sum(
                    1
                    for a in (validated.get("special_abilities") or [])
                    if isinstance(a, dict) and a.get("locked")
                ),
            }

    elif not text_mode and return_fields == ["custom_skills"]:
        # Quality-ensure expanded skill fiction; fall back to seed-pool prose after denials.
        pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
        one_skillish = (
            str(pf.get("growth") or "").lower() == "compounding"
            or str(pf.get("start_power") or "").lower() in {"near_useless", "weak"}
            or "op_mc_frame" in str(current_setup.get("custom_skills") or "").lower()
            or "one_skill_frame" in str(current_setup.get("custom_skills") or "").lower()
        )
        abilities = (
            current_setup.get("special_abilities")
            if isinstance(current_setup.get("special_abilities"), list)
            else []
        )
        denials_cs: list[dict[str, Any]] = []
        for attempt in range(1, ABILITY_QUALITY_MAX_ATTEMPTS + 1):
            text = str(validated.get("custom_skills") or "").strip()
            gate = evaluate_custom_skills_quality(text, abilities=abilities, one_skillish=one_skillish)
            # Always enforce a minimum quality bar (not only OP-MC frames).
            thin_non_seed = (not one_skillish) and (len(text) < 80 or text.count(",") >= 5 and len(text) < 160)
            if gate.get("ok") and not thin_non_seed:
                validated["quality_gate"] = {
                    "ok": True,
                    "source": "llm" if attempt == 1 else f"llm_retry_{attempt}",
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "denials": denials_cs,
                }
                break
            denials_cs.append(
                {
                    "attempt": attempt,
                    "score": gate.get("score"),
                    "hard_fail": list(gate.get("hard_fail") or []) + (["custom_skills_thin_keyword_dump"] if thin_non_seed else []),
                    "soft": gate.get("soft"),
                }
            )
            if attempt >= ABILITY_QUALITY_MAX_ATTEMPTS:
                if one_skillish or not text or thin_non_seed:
                    validated["custom_skills"] = _fallback_custom_skills_from_domain(current_setup)
                    validated["quality_gate"] = {
                        "ok": True,
                        "source": "fallback_seed_pool",
                        "attempt": attempt,
                        "denials": denials_cs,
                        "reason": "quality_denied_max_attempts",
                    }
                else:
                    validated["quality_gate"] = {
                        "ok": True,
                        "source": "llm_kept_after_denials",
                        "attempt": attempt,
                        "denials": denials_cs,
                        "score": gate.get("score"),
                    }
                break
            retry_cs = {
                "task": (
                    f"QUALITY DENIAL #{attempt} for custom_skills. Expand into concrete skill fiction. "
                    + (
                        "Invent first; do not leave OP_MC_FRAME skeleton."
                        if one_skillish
                        else "Write playable skill rules as a readable comma-separated string (not a keyword dump)."
                    )
                ),
                "failed": gate,
                "seed_ability_if_any": (
                    f"{abilities[0].get('name')}: {str(abilities[0].get('description') or '')[:120]}"
                    if abilities and isinstance(abilities[0], dict)
                    else ""
                ),
                "ban_overused_domains": sorted(OVERUSED_SEED_DOMAINS),
                "return_shape": {"custom_skills": "comma-separated proficiency and training-rule phrases"},
                "context": {
                    key: current_setup.get(key)
                    for key in (
                        "character_backstory", "world_style", "tech_level", "magic_level",
                        "rank_scale", "skill_style", "proficiency_access",
                    )
                    if current_setup.get(key) not in (None, "", [], {})
                },
                "rules": (
                    [
                        "Lead with 'weak seed skill: <OriginalName>'.",
                        "Include F-rank start, tracking style, XP sources in prose, late compounding path.",
                        "No Observation/knots/barter/lie-detect seed names.",
                        "Output custom_skills only as one string.",
                    ]
                    if one_skillish
                    else [
                        "Shape: " + CUSTOM_SKILLS_SHAPE,
                        "Each named proficiency states its start rank, how its progress is tracked and its hard limit; "
                        "build them from context.",
                        "Output custom_skills only as one string.",
                    ]
                ),
            }
            try:
                validated = _validate_setup_randomization(
                    group,
                    _chat_json(
                        "Return JSON only. Fix custom_skills quality denials.",
                        json.dumps(retry_cs, ensure_ascii=True),
                        timeout=_model_timeout(30, 180, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                        phase="setup_randomize_custom_skills_quality_retry",
                        max_tokens=640,
                    ),
                    current_setup,
                )
            except Exception:
                validated = {"custom_skills": ""}
    elif not text_mode and len(return_fields) == 1:
        field = return_fields[0]
        field_context = current_setup.get("_field_context") or {}
        if field_context.get("random_selected"):
            selected = [str(value).strip() for value in field_context.get("selected_values") or [] if str(value).strip()]
            selected_joined = ", ".join(selected).lower()
            current_value = str(current_setup.get(field) or "").strip().lower()
            generated_raw = validated.get(field)
            if isinstance(generated_raw, list):
                generated_value = ", ".join(str(value).strip() for value in generated_raw if str(value).strip()).lower()
            else:
                generated_value = str(generated_raw or "").strip().lower()
            if generated_value and generated_value in {selected_joined, current_value}:
                retry_prompt = {
                    "task": f"Create one generated custom setup value for {field}.",
                    "selected_weights": selected,
                    "world_style": current_setup.get("world_style"),
                    "rule": "Use selected_weights as inspiration, but do not return the weights unchanged. Combine, expand, or reinterpret them into one coherent setting phrase.",
                    "return_shape": {field: "generated custom value"},
                }
                validated = _validate_setup_randomization(
                    group,
                    _chat_json(
                        "Return JSON only. Create a generated custom value, not the selected option list.",
                        json.dumps(retry_prompt, ensure_ascii=True),
                        timeout=_model_timeout(30, 120, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                        phase="setup_randomize_weight_retry",
                        max_tokens=min(token_cap, 180),
                    ),
                )
    normalized = _normalize_previous_life_identity_fields(return_fields, current_setup, validated)
    normalized = _thin_optional_identity_fields(return_fields, current_setup, normalized)
    if not text_mode:
        normalized = _drop_echoed_custom_style(return_fields, current_setup, intent_plan, normalized)
    if "custom_skills" in normalized:
        normalized["custom_skills"] = _comma_separated_phrases(normalized.get("custom_skills"))
    if isinstance(normalized.get("special_abilities"), list):
        # If abilities arrived via a multi-field group path, still guarantee math exists.
        if return_fields != ["special_abilities"]:
            pf = intent_plan.get("power_fantasy") if isinstance(intent_plan.get("power_fantasy"), dict) else {}
            one_skillish = str(pf.get("growth") or "").lower() == "compounding" or str(
                pf.get("start_power") or ""
            ).lower() in {"near_useless", "weak"}
            if one_skillish or random.random() < 0.35:
                normalized["special_abilities"] = _maybe_optimize_ability_growth_math(
                    normalized["special_abilities"],
                    intent_plan=intent_plan,
                    current_setup=current_setup,
                )
            else:
                normalized["special_abilities"] = _ensure_ability_growth_math(normalized["special_abilities"])
        else:
            normalized["special_abilities"] = _ensure_ability_growth_math(normalized["special_abilities"])
    # Prefer realistic male/female distribution unless the world supports exotic sexes.
    if not text_mode:
        normalized = _normalize_sex_fields(return_fields, current_setup, normalized)
    # Post-lint: reject growth slogans in structure fields; one repair attempt then deterministic clean.
    if not text_mode:
        normalized = _lint_and_repair_setup_fields(
            group=group,
            return_fields=return_fields,
            current_setup=current_setup,
            intent_plan=intent_plan,
            result=normalized,
            randomize_idea=randomize_idea,
        )
    if "custom_skills" in normalized:
        normalized["custom_skills"] = align_seed_skill_with_abilities(
            normalized.get("custom_skills"), current_setup.get("special_abilities")
        )
        if "custom_skills" in return_fields and "custom_skills" not in locked_fields:
            normalized["custom_skills"] = _settle_custom_skills_names(
                normalized.get("custom_skills"), current_setup, intent_plan
            )
    for rolled_field, rolled in setup_rolls.items():
        if rolled_field in normalized:
            normalized[rolled_field] = apply_rolled_values(rolled_field, normalized[rolled_field], rolled)
    if not text_mode:
        normalized = _cohere_identity_fields(current_setup, normalized, locked_fields)
    return normalized


def _cohere_identity_fields(
    current_setup: dict[str, Any],
    result: dict[str, Any],
    locked_fields: set[str] | None = None,
) -> dict[str, Any]:
    """Engine coherence on a roll (playtest #21).

    * A rolled backstory arrives at start_location. Game 2's backstory arrived
      at "The Empty Lot" while play began at Eldoria's Edge.
    * A rolled player_name reads as player_sex. When the engine's name pools
      know the name as the other sex, the first freshly drawn name for this sex
      replaces it.
    """
    out = dict(result)
    locked = set(locked_fields or ())
    merged = {**current_setup, **out}
    story = out.get("character_backstory")
    location = str(merged.get("start_location") or "").strip()
    if isinstance(story, str) and story.strip() and location:
        aligned, changed = align_backstory_arrival(story, location)
        if changed:
            out["character_backstory"] = aligned
    sex = binary_sex(merged.get("player_sex"))
    name = out.get("player_name")
    if sex and isinstance(name, str) and name.strip() and "player_name" not in locked:
        named = name_sex(name)
        if named and named != sex:
            options = _player_name_options({**current_setup, **out, "player_sex": sex}).get("name_options") or []
            fits = [n for n in options if name_sex(n) in ("", sex)]
            if fits:
                out["player_name"] = fits[0]
    name = out.get("player_name")
    if sex and isinstance(name, str) and name.strip() and "player_name" not in locked:
        # The second name in this sex's form, by the name registry of the world's culture: a woman rolled
        # "Hild Sigrunarson" in a Norse world whose census women are all -dottir (Stell's play1, row 174).
        fitted = _second_name_for_sex(merged, name, sex)
        if fitted != name:
            out["player_name"] = fitted
    name = out.get("player_name")
    if isinstance(name, str) and name.strip() and "player_name" not in locked:
        # A recent game's character name is never handed back (playtest #21:
        # "Miriam Shaw" twice running). The player can still type it.
        try:
            recent = {n.strip().lower() for n in recent_player_names()}
        except Exception:
            recent = set()
        if name.strip().lower() in recent:
            options = _drawn_player_names({**current_setup, **out})
            fits = [n for n in options if not sex or name_sex(n) in ("", sex)]
            if fits:
                out["player_name"] = fits[0]
    return out


def _second_name_for_sex(setup: dict[str, Any], name: str, sex: str) -> str:
    """``name`` with its second name in the form the setup's naming registry gives ``sex`` (app/name_registry.py).

    The registry is the one the census names this world's people from: the setup's culture and era
    (example_pools.world_context, as app/census.py reads them) through cast.base_registry.
    """
    try:
        from app import cast as _cast
        from app import name_registry as _nr
        from app.example_pools import world_context

        ctx = world_context(setup if isinstance(setup, dict) else {})
        era_word = _cast.name_era(str(ctx.get("era") or ""), "", _cast.naming_setting(setup))
        reg = _nr.registry(_cast.base_registry(str(ctx.get("culture") or "common"), era_word))
        return _nr.second_name_for_sex(reg, name, sex) if reg else name
    except Exception:
        return name


def _safe_setup_examples(field: str, setup: dict[str, Any] | None) -> list[str]:
    try:
        return setup_examples(field, setup)
    except Exception:
        return []


def _player_name_options(setup: dict[str, Any] | None) -> dict[str, Any]:
    """3-5 fresh names for this roll, and the recent games' names to avoid."""
    setup = setup if isinstance(setup, dict) else {}
    try:
        avoid = recent_player_names()
    except Exception:
        avoid = []
    current = str(setup.get("player_name") or "").strip()
    if current and current not in avoid:
        avoid = [current, *avoid]
    try:
        options = draw_names(setup_context(setup), random.randint(3, 5), random.Random(), avoid)
    except Exception:
        options = []
    out: dict[str, Any] = {}
    if options:
        out["name_options"] = options
    if avoid:
        out["avoid_names"] = avoid[:12]
    return out


def _settle_custom_skills_names(text: Any, current_setup: dict[str, Any], intent_plan: dict[str, Any]) -> str:
    """Noun names and in-cap ranks for a rolled custom_skills string (playtest #22).

    Game 2 rolled "master the dance of shadows (E), learn from the ancients
    (C), forge unbreakable bonds (D)" for a one-weak-seed start. A verb-led
    name becomes its noun form when the object is the skill, the rest get one
    re-ask together and are dropped if still nameless; ranks above this
    start's cap are lowered.
    """
    from app.proficiencies import settle_setup_text

    value = str(text or "")
    if not value.strip():
        return value
    pf = intent_plan.get("power_fantasy") if isinstance(intent_plan, dict) and isinstance(intent_plan.get("power_fantasy"), dict) else None
    idea = str(current_setup.get("_randomize_idea") or (intent_plan or {}).get("raw_idea") or "")
    try:
        settled, _report = settle_setup_text(value, current_setup, power_fantasy=pf, idea=idea)
    except Exception:
        return value
    return settled


def align_seed_skill_with_abilities(text: Any, abilities: Any) -> str:
    """
    The seed named in custom_skills is one of the powers on the cards.

    The engine decides the name; the model only phrases the rule. Shown the
    cards, Qwen3 8B still wrote "weak seed skill: Ember Resolve" beside a kit
    whose powers were Sigil Smudge, Rattle Command, Mana Sip and Spear Line.
    """
    value = str(text or "")
    cards = [a for a in (abilities or []) if isinstance(a, dict) and str(a.get("name") or "").strip()]
    # The name stops at a parenthesis too: "Luminous Weaving (F, ...)" lost
    # its "(F," when the name ran to the first comma (playtest #22, live roll).
    match = re.search(r"(weak seed skill:\s*)([^,;(]*[^,;(\s])", value, flags=re.I)
    if not cards or not match:
        return value
    named = match.group(2).strip().lower()
    if any(named == str(card["name"]).strip().lower() for card in cards):
        return value
    seed = next((card for card in cards if not card.get("locked")), cards[0])
    return value[: match.start(2)] + str(seed["name"]).strip() + value[match.end(2):]


def _normalize_sex_fields(
    return_fields: list[str],
    current_setup: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """Nudge exotic sex rolls toward male/female when the world is ordinary humanoid."""
    next_result = dict(result)
    exotic_ok = _world_supports_exotic_sex({**current_setup, **next_result})
    exotic_values = {"sexless or constructed", "varies by form"}
    rare_values = {"intersex"}
    for field in ("player_sex", "previous_life_sex"):
        if field not in return_fields or field not in next_result:
            continue
        value = str(next_result.get(field) or "").strip().lower()
        if not value:
            continue
        if value in exotic_values and not exotic_ok:
            # ~95% remap to male/female; tiny chance keep blank
            next_result[field] = random.choice(["female", "male", "female", "male", "female", "male", ""])
        elif value in rare_values and not exotic_ok and random.random() < 0.55:
            # Soften intersex frequency on mundane worlds
            next_result[field] = random.choice(["female", "male"])
    return next_result


def _drop_echoed_custom_style(
    return_fields: list[str],
    current_setup: dict[str, Any],
    intent_plan: dict[str, Any],
    result: dict[str, Any],
) -> dict[str, Any]:
    """
    custom_style must add something world_style did not already say.

    Twice in twelve measured rolls the model put one idea-card title in both
    slots -- world_style AND custom_style were each "Grimdark mud calculus",
    then each "system-apocalypse UI weather". custom_style is the prose field
    for world constraints and DM stance, so a verbatim restatement of the genre
    phrase leaves the setup with nothing where its stance should be.

    The structural fallback is a real improvement here rather than a downgrade:
    it keeps the style as the setting frame and appends the stance the field
    exists to carry.
    """
    if "custom_style" not in result:
        return result
    style = str(result.get("world_style") or current_setup.get("world_style") or "").strip().lower()
    custom = str(result.get("custom_style") or "").strip().lower()
    if not style or not custom or custom != style:
        return result
    context = {**current_setup, **result, "_compose_intent": intent_plan}
    replacement = structural_fallback("custom_style", context)
    if not replacement:
        return result
    return {**result, "custom_style": replacement}


def _lint_and_repair_setup_fields(
    *,
    group: str,
    return_fields: list[str],
    current_setup: dict[str, Any],
    intent_plan: dict[str, Any],
    result: dict[str, Any],
    randomize_idea: str,
) -> dict[str, Any]:
    """Strip mis-slotted power-fantasy slogans from structure fields."""
    idea = randomize_idea or str(intent_plan.get("raw_idea") or "")
    context = {**current_setup, **result, "_compose_intent": intent_plan}
    dirty_fields = [
        field
        for field in return_fields
        if field in result and field_is_contaminated(field, result.get(field), idea)
    ]
    if not dirty_fields:
        return result

    repaired = dict(result)
    # One LLM repair pass for single-field requests (cheap, targeted).
    if len(return_fields) == 1 and dirty_fields == return_fields:
        field = return_fields[0]
        contract = field_contract(field)
        reasons = field_contamination_reasons(field, result.get(field), idea)
        try:
            repair_prompt = {
                "task": f"Repair the setup value for {field}; the previous value was rejected.",
                "field": field,
                "rejected_value": result.get(field),
                "reject_reasons": reasons,
                "field_contract": {key: value for key, value in contract.items() if key not in {"examples", "fallback"}},
                "examples": _safe_setup_examples(field, current_setup),
                "nearby_setup": {
                    k: current_setup.get(k)
                    for k in (
                        "world_style",
                        "tone",
                        "start_location",
                        "difficulty",
                        "game_system",
                        "custom_skills",
                    )
                    if k in current_setup
                },
                "intent_summary": {
                    "genre": intent_plan.get("genre"),
                    "isekai": intent_plan.get("isekai"),
                    "keywords": intent_plan.get("keywords"),
                },
                "return_shape": {field: "clean value matching field_contract only"},
                "rules": [
                    "Return JSON only with the repaired field.",
                    str(contract.get("forbidden") or ""),
                    "Do not mention compounding, near-useless skills, level delays, or cooldowns unless this field is custom_skills or skill growth.",
                    (
                        "Describe the world: the land and its climate, who lives there and who holds power, how power is earned by anyone who has it, and the mood of play."
                        if contract.get("world_scope")
                        else ""
                    ),
                    "Match examples' shape: short structural phrase for structure fields.",
                ],
            }
            repaired_raw = _validate_setup_randomization(
                group,
                _chat_json(
                    "Return JSON only. Repair the contaminated setup field.",
                    json.dumps(repair_prompt, ensure_ascii=True),
                    timeout=_model_timeout(20, 90, "AI_RPG_SETUP_RANDOMIZER_TIMEOUT"),
                    phase="setup_randomize_field_lint_repair",
                    max_tokens=160,
                ),
            )
            candidate = repaired_raw.get(field)
            if candidate is not None and not field_is_contaminated(field, candidate, idea):
                repaired[field] = candidate
                return repaired
        except Exception:
            pass

    # Deterministic sanitize for anything still dirty (or multi-field batches).
    cleaned, _dirty = sanitize_setup_fields(repaired, idea=idea, context=context)
    for field in dirty_fields:
        if field in cleaned:
            repaired[field] = cleaned[field]
        elif field in return_fields:
            fallback = structural_fallback(field, context)
            if fallback is not None:
                repaired[field] = fallback
    return repaired


def _thin_optional_identity_fields(return_fields: list[str], current_setup: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    next_result = dict(result)
    requested_fields = set(return_fields)
    for field in OPTIONAL_IDENTITY_FIELDS.intersection(next_result).intersection(requested_fields):
        value = str(next_result.get(field) or "").strip()
        if not value:
            next_result[field] = ""
            continue
        if random.random() > _optional_identity_fill_chance(field, current_setup):
            next_result[field] = ""
        else:
            next_result[field] = value
    return next_result


def _normalize_previous_life_identity_fields(return_fields: list[str], current_setup: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    next_result = dict(result)
    requested_fields = set(return_fields)
    if _setup_has_former_life_identity({**current_setup, **next_result}):
        for field in PREVIOUS_LIFE_IDENTITY_FIELDS.intersection(next_result).intersection(requested_fields):
            next_result[field] = str(next_result.get(field) or "").strip()
        return next_result
    for field in PREVIOUS_LIFE_IDENTITY_FIELDS.intersection(requested_fields):
        next_result[field] = ""
    return next_result


def _setup_has_former_life_identity(setup: dict[str, Any]) -> bool:
    context_text = " ".join(
        str(setup.get(key) or "")
        for key in ("backstory_mode", "memory_policy", "character_backstory")
    ).lower()
    return any(marker in context_text for marker in ("reincarnated", "transmigrated", "former life", "former-life", "reborn"))


def _optional_identity_fill_chance(field: str, current_setup: dict[str, Any]) -> float:
    backstory_mode = str(current_setup.get("backstory_mode") or "").lower()
    memory_policy = str(current_setup.get("memory_policy") or "").lower()
    backstory = str(current_setup.get("character_backstory") or "").lower()
    context_text = " ".join([backstory_mode, memory_policy, backstory])
    chance = 0.22 if field == "player_public_name" else 0.14

    if any(marker in context_text for marker in ("reincarnated", "transmigrated", "former life", "another world", "reborn")):
        chance += 0.12 if field == "player_public_name" else 0.16
    if any(marker in context_text for marker in ("hidden", "amnesia", "fragment", "nameless", "unknown")):
        chance += 0.10 if field == "player_public_name" else 0.06

    if field == "player_public_name":
        alias_markers = ("known as", "called", "alias", "nickname", "public name", "handle", "street name", "false name")
        if any(marker in context_text for marker in alias_markers):
            chance += 0.24
    else:
        title_markers = (
            "title",
            "rank",
            "emperor",
            "empress",
            "king",
            "queen",
            "lord",
            "lady",
            "general",
            "commander",
            "champion",
            "hero",
            "saint",
            "archmage",
            "sect master",
            "elder",
            "ascendant",
            "s-rank",
            "mythic",
        )
        if any(marker in context_text for marker in title_markers):
            chance += 0.32

    return min(chance, 0.68)


def _backstory_quality_retry_prompt(
    *,
    denied: dict[str, Any],
    mode: str,
    idea: str,
    world_style: str,
    rejected: str,
    attempt: int,
    transmig: bool,
    nearby_setup: Any = None,
    pronouns: str = "they/them",
) -> dict[str, Any]:
    """Prompt the model to invent again after a backstory quality denial (not stamp the freight template)."""
    rep = denied.get("report") if isinstance(denied.get("report"), dict) else {}
    hard = list(rep.get("hard_fail") or denied.get("denial_summary") or [])
    soft = list(rep.get("soft") or [])
    ban = list(
        {
            "Seoul warehouse",
            "expired coffee",
            "half-eaten bento",
            "coin that always lands heads",
            "collapsing ceiling",
            "blue light",
            "dust-covered alley",
            "rusted wrench",
            "freight and labels",
            "bent pair of glasses",
            "no free hero kit",
            "schedules and sore feet",
            "work-yard fence line",
            "night shifts moving freight",
            "not as a native already living a local plot",
            "which rules of this world can kill them",
            *list(rep.get("stock_motifs") or []),
        }
    )
    return {
        "task": (
            f"QUALITY DENIAL #{attempt}: previous character_backstory failed the quality gate. "
            "Invent a FRESH concrete life — different job, transport, arrival place, and pocket props. "
            "Do NOT paraphrase the rejected_backstory or stamp the freight/truck/dirt-road template."
        ),
        "denial_summary": denied.get("denial_summary") or hard,
        "hard_fail": hard,
        "soft": soft,
        "diversity_seed": random.randint(1000, 999999),
        "backstory_mode": mode or ("transmigrated" if transmig else "known"),
        "rejected_backstory": str(rejected or "")[:500],
        "ban_motifs": ban,
        "idea": str(idea or "")[:400],
        "world_style": str(world_style or "")[:200],
        "nearby_setup": nearby_setup,
        "return_shape": {"character_backstory": "2-4 concise third-person sentences as ONE string"},
        "required_details": (
            [
                "a concrete former-world job NEVER used in rejected_backstory, chosen for this character",
                "HOW they were transported, a way that fits the former world and is not truck/freight",
                "start at NEW-WORLD arrival with different pocket props",
                "no skill names, compounding, weak seed, or ability rules",
                "no 'no free hero kit' / 'freight and labels' / 'bent pair of glasses' boilerplate",
            ]
            if transmig
            else [
                "fresh birthplace and livelihood",
                "why they are near the starting point",
                "no banned stock motifs",
            ]
        ),
        "quality_bar": {
            "person": f"third person, {pronouns} for the character",
            "length": "2-4 sentences, ≥140 characters",
            "transmigrated": "former life + transport + arrival place required",
            "forbidden": "stock clones, skill meta, first person, native fantasy plot for isekai",
        },
        "rules": [
            f"Third person only; refer to the character as {pronouns}.",
            "Do NOT paraphrase rejected_backstory with synonym swaps.",
            "Return prose string only, not a JSON list of sentences.",
            "Fix every hard_fail from the denial.",
        ],
    }


def _backstory_is_too_vague(backstory: str, *, mode: str = "") -> bool:
    text = backstory.strip().lower()
    if len(text) < 140:
        return True
    # Skill / progression dumps are not character history
    if any(
        m in text
        for m in (
            "weak seed",
            "seed skill",
            "compounding",
            "growth math",
            "guest right",
            "xp_to_next",
            "rank f",
        )
    ):
        return True
    # Internal stance clashes fail quality (magic tool vs not wizardry, etc.)
    try:
        from app.setup_composer import backstory_self_contradictions

        if not bool(backstory_self_contradictions(backstory).get("ok")):
            return True
    except Exception:
        pass
    mode_l = str(mode or "").lower()
    if "transmigrat" in mode_l:
        try:
            from app.setup_composer import transmigration_story_score

            return not bool(transmigration_story_score(backstory).get("ok"))
        except Exception:
            pass
    origin_markers = {
        "born",
        "raised",
        "grew up",
        "from ",
        "village",
        "town",
        "city",
        "district",
        "settlement",
        "world",
        "former life",
        "woke",
        "reincarnated",
        "transmigrated",
    }
    life_markers = {
        "worked",
        "trained",
        "apprentice",
        "family",
        "parent",
        "crew",
        "guild",
        "duty",
        "debt",
        "job",
        "trade",
        "lived",
        "served",
        "studied",
        "kept",
        "career",
        "profession",
        "technician",
        "student",
        "office",
        "years as",
        "spent years",
    }
    transition_markers = {"arrived", "left", "sent", "reached", "came", "fled", "returned", "woke", "now", "died", "summon"}
    has_origin = any(marker in text for marker in origin_markers)
    has_prior_life = any(marker in text for marker in life_markers)
    has_transition = any(marker in text for marker in transition_markers)
    return not (has_origin and has_prior_life and has_transition)


def _validate_setup_randomization(
    group: str,
    result: dict[str, Any],
    current_setup: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise LlmError("Randomizer returned a non-object JSON value.")

    echoed_prompt_keys = {"task", "allowed_groups", "output_shape", "rules", "current_setup", "locked_setup", "return_fields"}
    if len(echoed_prompt_keys.intersection(result)) >= 2:
        raise LlmError("Randomizer echoed the setup schema instead of generating playable values.")

    placeholder_values = {
        "string",
        "boolean",
        "string or comma-separated list",
        "immutable base description",
        "no cost/model decides/custom cost text",
    }
    generated_keys = {
        key
        for key, value in result.items()
        if key not in {"notes", "locked_setup", "current_setup", "return_fields", "rules", "task"}
        and value not in (None, "", [], {})
        and str(value).strip().lower() not in placeholder_values
    }
    requested_field = group.split(":", 1)[1] if group.startswith(("field:", "optimize:", "text:")) else ""
    if requested_field in OPTIONAL_IDENTITY_FIELDS and requested_field in result:
        generated_keys.add(requested_field)
    if requested_field == "special_abilities" and "special_abilities" in result:
        generated_keys.add("special_abilities")
    if requested_field == "starter_gear" and "starter_gear" in result:
        generated_keys.add("starter_gear")
    if not generated_keys:
        raise LlmError("Randomizer returned no usable setup values.")

    if group.startswith(("field:", "optimize:", "text:")):
        requested = requested_field
        if requested not in generated_keys:
            raise LlmError(f"Randomizer did not return the requested field: {requested}.")

    if "special_abilities" in result:
        abilities = result["special_abilities"]
        # Small models often return one ability object instead of a list — coerce.
        if isinstance(abilities, dict):
            abilities = [abilities]
            result["special_abilities"] = abilities
        elif isinstance(abilities, str) and abilities.strip():
            # Rare: model dumps a single ability name/description string
            abilities = [{"name": abilities.strip()[:100], "description": abilities.strip()[:400]}]
            result["special_abilities"] = abilities
        if not isinstance(abilities, list):
            raise LlmError("Randomizer returned special_abilities, but it was not a list.")
        allowed_power_types = {
            "compounding",
            "passive",
            "linear",
            "soft_cap",
            "breakthrough",
            "flat",
            "item_bound",
        }
        cleaned_abilities: list[dict[str, Any]] = []
        for ability in abilities:
            if isinstance(ability, str) and ability.strip():
                ability = {"name": ability.strip()[:100], "description": ability.strip()[:400]}
            if not isinstance(ability, dict):
                raise LlmError("Randomizer returned a malformed special ability.")
            name = str(ability.get("name") or "").strip().lower()
            description = str(ability.get("description") or "").strip().lower()
            if name in placeholder_values or description in placeholder_values:
                raise LlmError("Randomizer returned placeholder special ability values.")
            power_type = str(ability.get("power_type") or "").strip().lower().replace("-", "_").replace(" ", "_")
            if power_type in {"softcap", "soft_capped"}:
                power_type = "soft_cap"
            if power_type in {"item", "itembound", "gear_bound", "gear"}:
                power_type = "item_bound"
            if power_type in {"one_skill", "oneskill", "compound", "op_mc", "opmc"}:
                power_type = "compounding"
            if power_type in {"aura", "always_on", "always-on", "passive_aura"}:
                power_type = "passive"
            if power_type not in allowed_power_types:
                power_type = "linear"
            ability["power_type"] = power_type
            # Theme template the model built on (app/ability_library.py); only an id it was offered counts.
            offered_ids = set((current_setup or {}).get("_offered_template_ids") or [])
            template_id = str(ability.get("template_id") or "").strip()
            ability["template_id"] = template_id if template_id in offered_ids else "new"
            clean_name = sanitize_ability_name(ability.get("name"))
            if clean_name:
                ability["name"] = clean_name
            cleaned_abilities.append(ability)
        # Clamp to the same 1–4 range / lock policy the UI uses (Simple + Advanced).
        setup = current_setup if isinstance(current_setup, dict) else {}
        field_context = setup.get("_field_context") if isinstance(setup.get("_field_context"), dict) else {}
        # Honor pre-rolled target (RNG min–max or quantity lock). Never leave "always max".
        target = _roll_ability_count(field_context, one_skillish=False)
        cleaned_abilities = _enforce_ability_count(
            cleaned_abilities,
            target,
            current_setup=setup,
        )
        # Before any quality gate: the seed becomes engine math, so no gate grades model arithmetic.
        cleaned_abilities = engine_ability_growth(cleaned_abilities, setup)
        result["ability_count_roll"] = {
            "target": target,
            "min": _ability_count_bounds(field_context)[0],
            "max": _ability_count_bounds(field_context)[1],
            "quantity_locked": bool(field_context.get("quantity_locked")),
        }
        result["special_abilities"] = cleaned_abilities

    if "starter_gear" in result:
        raw_gear = result["starter_gear"]
        if isinstance(raw_gear, dict):
            raw_gear = [raw_gear]
        elif isinstance(raw_gear, str):
            raw_gear = gear_from_legacy_text(raw_gear)
        if not isinstance(raw_gear, list):
            raise LlmError("Randomizer returned starter_gear, but it was not a list.")
        gear_setup = current_setup if isinstance(current_setup, dict) else {}
        # Model output: the item name outranks a wrong slot; absurd weights are re-estimated.
        items = normalize_gear_list(raw_gear, context=gear_context_from_setup(gear_setup), trust=False)
        result["starter_gear"] = _merge_starter_gear(items, gear_setup)
        result["starter_equipment"] = gear_names(result["starter_gear"])

    # Drop legacy special_ability_origin if a model still returns it.
    result.pop("special_ability_origin", None)

    result = _sanitize_setup_randomization_values(result)
    # Hair / face / clothes: strip cross-field contamination and overused stacks.
    if any(k in result for k in ("hair", "facial_features", "appearance")):
        look_ctx = dict(current_setup or {})
        look_ctx.update({k: result.get(k) for k in ("hair", "facial_features", "appearance") if k in result})
        look_out, _look_dirty = normalize_look_fields(
            {k: result[k] for k in ("hair", "facial_features", "appearance") if k in result},
            context=look_ctx,
        )
        result.update(look_out)
        # If model echoed the current face/hair, force a different fallback pool pick.
        for look_key in ("hair", "facial_features", "appearance"):
            if look_key not in result:
                continue
            cur = str((current_setup or {}).get(look_key) or "").strip().lower()
            got = str(result.get(look_key) or "").strip().lower()
            if cur and got and cur == got:
                pool = list(SETUP_RANDOMIZER_FALLBACKS.get(look_key) or [])
                alt = [p for p in pool if str(p).strip().lower() != cur]
                if alt:
                    result[look_key] = random.choice(alt)
            # Ban the classic collapse face
            if look_key == "facial_features" and "grey eyes, tired lids, square jaw" in got:
                pool = list(SETUP_RANDOMIZER_FALLBACKS.get("facial_features") or [])
                alt = [p for p in pool if "tired lids" not in str(p).lower()]
                result[look_key] = random.choice(alt) if alt else "hazel eyes, faint laugh lines, straight nose"
    return result


def _sanitize_setup_randomization_values(result: dict[str, Any]) -> dict[str, Any]:
    """Clamp 8B slop: bools-as-strings, enums, instruction echoes, growth slogans in structure fields."""
    if not isinstance(result, dict):
        return result
    out = dict(result)

    # player_name: personal/legal name only — not handles/nicknames/epithets
    if "player_name" in out:
        out["player_name"] = _sanitize_player_name(out.get("player_name"))

    # character_backstory: join list dumps + kill stock Seoul/warehouse clones
    if "character_backstory" in out:
        try:
            from app.setup_composer import (
                _normalize_backstory_prose,
                backstory_has_overused_motifs,
                build_transmigration_backstory,
            )

            story = _normalize_backstory_prose(out.get("character_backstory"))
            # The rebuild is a transmigration template. Applied to any origin, it
            # turned a "fragmented memories" native into a hotel clerk who
            # drowned and woke at "The Empty Lot" (start_location was elsewhere).
            # A single-field roll carries no backstory_mode here; the backstory
            # quality gate, which knows the mode, handles stock motifs there.
            mode_here = str(out.get("backstory_mode") or "").lower()
            if backstory_has_overused_motifs(story) and "transmigrat" in mode_here:
                story = build_transmigration_backstory(
                    old_story="",
                    idea=str(out.get("_randomize_idea") or ""),
                    world_style=str(out.get("world_style") or ""),
                    seed=random.randint(1, 10**9),
                )
            out["character_backstory"] = story
        except Exception:
            pass

    # starter_equipment: the names of the cards when there are cards; otherwise
    # break the wrench+coins+satchel+hoodie stone kit of the legacy string.
    if isinstance(out.get("starter_gear"), list):
        out["starter_equipment"] = gear_names(out["starter_gear"])
    elif "starter_equipment" in out:
        out["starter_equipment"] = _diversify_starter_equipment(out.get("starter_equipment"))

    # start_location: never previous-life workplace for isekai/transmigrated
    if "start_location" in out or "backstory_mode" in out or "character_backstory" in out:
        try:
            from app.setup_composer import ensure_isekai_start_location

            loc_in = str(out.get("start_location") or "")
            loc_fixed, changed = ensure_isekai_start_location(
                loc_in,
                backstory_mode=str(out.get("backstory_mode") or ""),
                idea=str(out.get("_randomize_idea") or ""),
                world_style=str(out.get("world_style") or ""),
                genre=str(out.get("world_style") or ""),
                character_backstory=str(out.get("character_backstory") or ""),
                session_theme=out.get("session_theme") if isinstance(out.get("session_theme"), dict) else None,
            )
            if changed or (loc_fixed and "start_location" in out):
                out["start_location"] = loc_fixed
        except Exception:
            pass

    # Shared type coercion (bools, magic_level, difficulty, growth speeds, instruction echoes).
    out, _typed = coerce_typed_setup_fields(out)

    # Extra bool defaults if coercion saw UI labels without a contract hit.
    for bkey in (
        "leveling_system",
        "game_system",
        "proficiency_system",
        "skill_levels_enabled",
        "race_magic_enabled",
    ):
        if bkey in out and not isinstance(out[bkey], bool):
            out[bkey] = coerce_setup_bool(out[bkey], default=False)

    if "magic_level" in out:
        out["magic_level"] = normalize_magic_level(out.get("magic_level"), default="rare")

    # memory_policy: one phrase, not a menu dump
    if "memory_policy" in out:
        mp = str(out["memory_policy"] or "").strip()
        if is_instruction_echo(mp) or mp.count(",") >= 3 or mp.count(";") >= 2 or len(mp) > 100:
            out["memory_policy"] = "known"

    # death_rules slogans / instruction echo
    if "death_rules" in out:
        dr = str(out["death_rules"] or "")
        low = dr.lower()
        if is_instruction_echo(dr) or "scar economy" in low or "compound" in low:
            out["death_rules"] = "downed, not deleted"

    # system_style: bool echoes or slogan paste
    if "system_style" in out:
        ss = str(out.get("system_style") or "").strip()
        if is_instruction_echo(ss) or ss.lower() in {"true", "false", "yes", "no", "on", "off"}:
            out["system_style"] = "subtle blue-window system" if out.get("game_system") else ""

    # special abilities: keep model lock flags; batch lock assignment runs elsewhere
    if isinstance(out.get("special_abilities"), list):
        cleaned = [dict(ab) for ab in out["special_abilities"] if isinstance(ab, dict)]
        out["special_abilities"] = cleaned

    # Align custom_skills weakly with first ability name if empty/slogan (g14 soft)
    if isinstance(out.get("special_abilities"), list) and out["special_abilities"]:
        first = out["special_abilities"][0]
        aname = str(first.get("name") or "").strip()
        cs = str(out.get("custom_skills") or "").strip()
        if aname and (
            not cs
            or is_instruction_echo(cs)
            or any(m in cs.lower() for m in ("one-skill", "compounding", "seed frame"))
        ):
            out["custom_skills"] = f"{aname} practice, modest seed, ranks through use"[:200]

    return out


def _extract_json(text: str) -> dict[str, Any]:
    stripped = text.strip()
    if stripped.startswith("```"):
        stripped = stripped.strip("`")
        if stripped.lower().startswith("json"):
            stripped = stripped[4:].strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        first_object = _first_json_object(stripped)
        if first_object:
            return json.loads(first_object)
        closed = _close_truncated_json(stripped)
        if closed is not None:
            # Marked, so a reader can tell the last value it holds was cut.
            closed["_cut_by_cap"] = True
            return closed
        raise


_DANGLING_KEY_RE = re.compile(r'([{,])\s*"(?:[^"\\]|\\.)*"\s*$')


def _json_closers(head: str) -> str:
    """The quote and brackets that would finish `head`, innermost first."""
    stack: list[str] = []
    quoted = False
    escaped = False
    for char in head:
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char in "{[":
            stack.append("}" if char == "{" else "]")
        elif char in "}]" and stack:
            stack.pop()
    return ('"' if quoted else "") + "".join(reversed(stack))


def _close_truncated_json(text: str) -> dict[str, Any] | None:
    """Finish an object the response cap cut off, without a model call.

    A verify pass that overran its token cap came back as 5,224 characters
    ending mid-string; the repair call that followed took 26 seconds to send
    those same characters back with the quotes closed. The cut is mechanical,
    so the fix is too: close the cut string, drop a dangling separator or a
    key that never got its value, then close every open array and object in
    order. Only the tail is touched. The longest readable prefix is tried
    first, so a value cut mid-string is kept as far as it got; if nothing
    parses, the caller falls through to the model repair as before.
    """
    start = text.find("{")
    if start < 0:
        return None
    body = text[start:]
    boundaries: list[int] = []
    in_string = False
    escaped = False
    for index, char in enumerate(body):
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char in ",{[}]":
            boundaries.append(index + 1)
    if in_string:
        # Cut mid-string: the text so far is real prose, keep it.
        boundaries.append(len(body))
    for cut in sorted(set(boundaries), reverse=True)[:6]:
        head = body[:cut]
        head += _json_closers(head)[:1] if _json_closers(head).startswith('"') else ""
        for _ in range(3):
            head = re.sub(r"[\s,:]+$", "", head)
            dangling = _DANGLING_KEY_RE.search(head)
            if dangling:
                head = head[: dangling.start() + 1]
        head = re.sub(r"[\s,:]+$", "", head)
        if not head:
            continue
        try:
            parsed = json.loads(head + _json_closers(head))
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, dict) and parsed:
            return parsed
    return None


def _first_json_object(text: str) -> str:
    start = text.find("{")
    if start < 0:
        return ""
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(text)):
        char = text[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start : index + 1]
    return ""


def fallback_turn(context: dict[str, Any], player_input: str) -> dict[str, Any]:
    location = context.get("current_location", {}).get("name", "the road")
    is_opening_scene = str(player_input).startswith("__opening_scene_request__")
    is_continue_scene = str(player_input).startswith("__continue_scene_request__")
    opts = ((context.get("settings") or {}).get("playthrough_options") or {}) if isinstance(context, dict) else {}
    opts = opts if isinstance(opts, dict) else {}
    if is_opening_scene:
        difficulty = str(opts.get("difficulty") or "normal").lower()
        pressure = {
            "easy": "The pressure is light but real — a missed chance more than a killing blow.",
            "normal": "The place has enough pressure to make standing still feel like a decision.",
            "hard": "The air already feels tight: scarce help, sharp eyes, and little room for loud mistakes.",
            "brutal": "Nothing here is soft. The first wrong step could cost blood, coin, or a name.",
        }.get(difficulty, "The place has enough pressure to make standing still feel like a decision.")
        # Prefer coded entity refs so the UI can make them clickable (Name [[L1]] / Name [[I2]])
        loc_obj = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
        loc_name = str(loc_obj.get("name") or location or "the road").strip()
        loc_code = str(loc_obj.get("code") or "L1").strip().upper() or "L1"
        place_ref = f"{loc_name} [[{loc_code}]]" if loc_name else f"[[{loc_code}]]"
        named_items = [
            it
            for it in (context.get("inventory") or [])
            if isinstance(it, dict) and str(it.get("name") or "").strip()
        ]
        inv_bits: list[str] = []
        for it in named_items[:6]:
            iname = str(it.get("name") or "").strip()
            icode = str(it.get("code") or "").strip().upper()
            inv_bits.append(f"{iname} [[{icode}]]" if icode else iname)
        gear_bit = ""
        if inv_bits:
            # "is plain" tells the player this is the whole pack. The cap above
            # exists to keep the sentence readable, not to describe the pack, so
            # only make the claim when the list really is all of it.
            lead = (
                " What you still carry is plain: "
                if len(inv_bits) == len(named_items)
                else " Among what you still carry: "
            )
            if len(inv_bits) == 1:
                gear_bit = f"{lead}{inv_bits[0]}."
            else:
                gear_bit = lead + ", ".join(inv_bits[:-1]) + f", and {inv_bits[-1]}."
        npc_bits: list[str] = []
        for npc in (context.get("npcs") or [])[:4]:
            if not isinstance(npc, dict):
                continue
            nname = str(npc.get("name") or "").strip()
            ncode = str(npc.get("code") or "").strip().upper()
            if nname and ncode and re.fullmatch(r"[A-Z]{1,3}", ncode):
                npc_bits.append(f"{nname} [[{ncode}]]")
            elif nname:
                npc_bits.append(nname)
        # Also scan nested location cast
        for loc in context.get("locations") or []:
            if not isinstance(loc, dict):
                continue
            for npc in loc.get("npcs") or []:
                if not isinstance(npc, dict) or len(npc_bits) >= 4:
                    continue
                nname = str(npc.get("name") or "").strip()
                ncode = str(npc.get("code") or "").strip().upper()
                label = f"{nname} [[{ncode}]]" if nname and ncode else nname
                if label and label not in npc_bits:
                    npc_bits.append(label)
        people_bit = ""
        if npc_bits:
            people_bit = (
                " Nearby faces or voices you can already pin to a name: "
                + ", ".join(npc_bits[:3])
                + "."
            )
        system_bit = ""
        if opts.get("game_system"):
            style = str(opts.get("system_style") or "subtle blue-window system")
            seed = opts.get("weak_skill_seed") if isinstance(opts.get("weak_skill_seed"), dict) else {}
            seed_name = str(seed.get("name") or pick_seed_skill_domain(salt=f"open|{location}").get("name") or "Digging")
            seed_val = seed.get("value", 1)
            system_bit = (
                f"\n\nFor a heartbeat the world overlays a thin {style} edge — nothing loud, only readable:\n"
                f"[ STATUS ] Location: {place_ref}\n"
                f"[ SKILL  ] {seed_name} … rank F / value {seed_val} (nearly useless)\n"
                "[ NOTE   ] No combat suite. Grow through practice and risk.\n"
                "The window fades as quickly as it arrived, leaving only the ordinary street and that one thin promise of growth."
            )
        elif isinstance(opts.get("weak_skill_seed"), dict):
            seed = opts["weak_skill_seed"]
            seed_name = str(seed.get("name") or pick_seed_skill_domain(salt=f"open2|{location}").get("name") or "Digging")
            system_bit = (
                f"\n\nSomething in you recognizes a faint aptitude — {seed_name} — "
                "so slight it barely counts, a thin practical habit rather than a power."
            )
        narration = (
            f"{place_ref} comes into focus without waiting for a command. Damp air gathers at the edges of the street, "
            "voices move behind closed doors, and something nearby is just unresolved enough to invite a first choice. "
            "The first details are practical rather than grand: where the ground is slick, where the nearest shelter or exit might be, "
            "who seems busy enough to ignore trouble, and which small sound keeps tugging attention back toward the center of the scene. "
            f"{pressure}"
            f"{gear_bit}{people_bit}"
            f"{system_bit}\n\n"
            "A few possible openings sit close together. You could listen before anyone notices you listening, approach the nearest sign of activity, "
            "inspect the odd detail that does not quite belong, ask a passerby for the local shape of things, or move on before the moment chooses a shape for you. "
            "The world offers a modest opening instead of a grand revelation, with room for caution, curiosity, conversation, or immediate motion. "
            "Whatever you choose first will give the scene its sharper edge."
        )
        event_summary = f"The opening scene settled around {location} before the player acted."
        event_title = "Opening scene"
        turn_summary = f"opening: established the first playable moment at {location}."
        journal_content = event_summary
    elif is_continue_scene:
        narration = (
            f"The moment in {location} keeps moving. A nearby sound sharpens, someone shifts where they thought they were hidden, "
            "and the scene offers a little more shape without forcing your hand. The air has the patient tension of a place deciding whether it is ordinary or dangerous: "
            "a pause in conversation, a scrape of movement, a glance that lingers too long, or a route that suddenly seems more important than it did a breath ago. "
            "None of it declares an answer by itself, but together it gives the current situation more weight.\n\n"
            "You still have room to approach, wait, speak, investigate, prepare, or walk away. Waiting may reveal who is involved, acting may seize the initiative, "
            "and leaving may avoid a problem before it grows teeth. The scene advances only a step, enough to keep the world alive while preserving your next choice. "
            "There is still useful information in the texture around you: where attention gathers, where the safest retreat might be, who benefits if no one interferes, "
            "and which detail feels newly urgent now that the silence has had time to stretch."
        )
        event_summary = f"The scene at {location} advanced slightly while the player waited for more context."
        event_title = "Scene pressure"
        turn_summary = f"continue: advanced the current scene around {location} without a player action."
        journal_content = event_summary
    else:
        # Quoting the player's line here made a failed call look like the action
        # happened ("take off my shoes", "punch them") while state did not follow.
        from app.world import player_fallback_narration

        narration = player_fallback_narration(context, player_input, location)
        if "not worn" in narration:
            event_title = "Gear removed"
            event_summary = "Worn gear the player took off was packed. The model did not resolve anything else."
        elif "server roll" in narration:
            event_title = "Server combat roll"
            event_summary = "The model wrote no scene. Only the server combat roll was applied."
        else:
            event_title = "Action not resolved"
            event_summary = "The model did not resolve the player action, so it was not treated as a success."
        turn_summary = event_summary
        journal_content = event_summary
    return {
        "scene_plan": {
            "goal": "Keep the current location playable without forcing a player action.",
            "focus_points": [
                {
                    "kind": "location",
                    "summary": f"Ground the scene around {location} with one immediate choice opening.",
                    "event_worthy": False,
                    "persistence": "temporary",
                }
            ],
        },
        "narration_segments": [{"label": "fallback", "text": narration}],
        "narration": narration,
        "player": {
            "health_delta": 0,
            "max_health_delta": 0,
            "xp_delta": 0,
            "gold_delta": 0,
            "level_delta": 0,
            "move_to_location": None,
            "move_to_location_code": None,
            "karma_delta": 0,
            "karma_reason": "",
            "karma_visibility": "private",
        },
        "inventory_changes": [],
        "skill_changes": [],
        "locations": [],
        "npcs": [],
        "relationships": [],
        "events": [
            {
                "title": event_title,
                "location": location,
                "summary": event_summary,
                "status": "background",
                "persistence": "background",
                "disappear_chance": 0,
                "respawn_chance": 0,
            }
        ],
        "conversations": [],
        "response_drafts": [],
        "index_updates": [],
        "gm_events": [],
        "self_check": {
            "passed": True,
            "issues_found": [],
            "corrections_made": [],
            "reference_check": "Fallback used no indexed references.",
            "consistency_check": "Fallback states only a server-applied gear or combat result. It does not invent a scene success.",
        },
        "turn_summary": turn_summary,
        "journal": [{"kind": "event", "content": journal_content}],
        "scene_focus": "filler",
    }


def _suggestion_plain(text: Any, limit: int = 0) -> str:
    """Prose without [[code]] marks, on one line, cut at a word when over limit."""
    cleaned = REFERENCE_CODE_PATTERN.sub("", str(text or ""))
    cleaned = re.sub(r"\[\[(.*?)\]\]", r"\1", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    cleaned = re.sub(r"\s+([,.;:!?])", r"\1", cleaned)
    cleaned = re.sub(r"\s+'s\b", "'s", cleaned)
    if limit and len(cleaned) > limit:
        cleaned = cleaned[:limit].rsplit(" ", 1)[0].rstrip(" ,;:-") + "..."
    return cleaned


def _suggestion_scene(context: dict[str, Any]) -> dict[str, Any]:
    """The last scene and its open hooks, for the suggestion ask (playtest #4).

    The old packet was world lists with no scene text, so the model could only
    offer moves that fit anywhere. This carries the end of the last narration,
    the questions it left hanging, the people in it with what they care about,
    who the player is facing, and the quests and offers still open.
    """
    narration = _suggestion_plain(context.get("last_narration"))
    tail = narration
    if len(tail) > SUGGESTION_SCENE_CHARS:
        tail = tail[-SUGGESTION_SCENE_CHARS:]
        boundary = re.search(r"[.!?][\"\u201d']?\s+", tail)
        if boundary and boundary.end() < len(tail) // 2:
            tail = tail[boundary.end():]
        tail = "..." + tail.lstrip()
    questions: list[str] = []
    for found in re.findall(r"[^.!?\"\u201c\u201d]{6,}\?", narration):
        line = found.strip(" '")
        if line and line not in questions:
            questions.append(line[:160])
    view = context.get("conversation") if isinstance(context.get("conversation"), dict) else {}
    facing = {str(row.get("code") or "").upper() for row in view.get("target") or [] if isinstance(row, dict)}
    here: set[str] = {str(row.get("code") or "").upper() for row in view.get("present") or [] if isinstance(row, dict)}
    try:
        from app.conversation import roster

        here |= {row["code"] for row in roster(context)}
    except Exception:
        pass
    lowered = narration.lower()
    people: list[dict[str, Any]] = []
    seen: set[str] = set()
    for location in context.get("locations") or []:
        for npc in (location.get("npcs") or []) if isinstance(location, dict) else []:
            if not isinstance(npc, dict):
                continue
            code = str(npc.get("code") or "").upper()
            name = str(npc.get("name") or "").strip()
            if not name or code in seen:
                continue
            named = bool(re.search(rf"\b{re.escape(name.lower())}\b", lowered))
            if code not in here and not named:
                continue
            seen.add(code)
            facts = npc.get("known_facts")
            if isinstance(facts, str):
                try:
                    facts = json.loads(facts)
                except ValueError:
                    facts = [facts]
            known = [_suggestion_plain(fact, 140) for fact in (facts or []) if str(fact or "").strip()][:2]
            cares = "; ".join(
                part for part in (_suggestion_plain(npc.get(key), 100) for key in ("likes", "principles", "dislikes")) if part
            )
            row = {
                "name": name,
                "role": str(npc.get("role") or "").strip(),
                "here": code in here,
                "facing_player": code in facing,
                "attitude": str(npc.get("attitude") or "").strip(),
                "cares_about": cares,
                "known": known or [_suggestion_plain(npc.get("summary"), 160)],
            }
            people.append({key: value for key, value in row.items() if value not in ("", [], [""])})
    people.sort(key=lambda row: (not row.get("facing_player"), not row.get("here")))
    quests = [
        {"title": _suggestion_plain(q.get("title"), 80), "objective": _suggestion_plain(q.get("current_objective"), 140)}
        for q in (context.get("active_quests") or [])[:3]
        if isinstance(q, dict)
    ]
    offers = [
        {
            "title": _suggestion_plain(q.get("title"), 80),
            "giver": str(q.get("giver") or ""),
            "objective": _suggestion_plain(q.get("current_objective"), 140),
        }
        for q in (context.get("open_quest_offers") or [])[:3]
        if isinstance(q, dict)
    ]
    try:
        from app.scene_thread import suggestion_view

        thread = suggestion_view(context.get("scene_thread"))
    except Exception:
        thread = None
    # What the player already tried (playtest #88): the idea model had no
    # memory of its own ideas, so "ask Vael about the Irond" came back 20
    # times. The last lines, newest first, so the next one is a new move.
    recent_inputs = [
        _suggestion_plain(line, 160)
        for line in (context.get("recent_player_inputs") or [])
        if isinstance(line, str) and line.strip()
    ][:6]
    scene = {
        "place": (context.get("current_location") or {}).get("name"),
        # What the player is in the middle of (playtest #20).
        "thread": thread,
        "last_scene": tail,
        "questions_left_open": questions[-3:],
        "people": people[:5],
        "active_quests": quests,
        "open_offers": offers,
        "recent_player_inputs": recent_inputs,
    }
    return {key: value for key, value in scene.items() if value not in (None, "", [])}


def _suggestion_world(context: dict[str, Any]) -> dict[str, Any]:
    """Who the player is and what they carry, trimmed to what a next move can use."""
    settings = context.get("settings") or {}
    options = settings.get("playthrough_options") if isinstance(settings.get("playthrough_options"), dict) else {}
    player = context.get("player") if isinstance(context.get("player"), dict) else {}
    keep_player = ("name", "public_name", "title", "race", "level", "health", "max_health", "gold", "purse")
    carried = context.get("carried_items")
    if not isinstance(carried, list):
        carried = [
            {"name": item.get("name"), "qty": item.get("quantity")}
            for item in context.get("inventory") or []
            if isinstance(item, dict) and item.get("name")
        ][:12]
    player_view = {key: player.get(key) for key in keep_player if player.get(key) not in (None, "")}
    # The body as the engine has it (playtest #88): health 0 sat in the packet
    # with no word for it, and the ideas kept asking questions.
    try:
        hp = int(player.get("health") or 0)
        max_hp = int(player.get("max_health") or 0)
    except (TypeError, ValueError):
        hp, max_hp = 0, 0
    if max_hp > 0:
        ratio = hp / max_hp
        player_view["condition"] = (
            "down, unconscious" if hp <= 0 else "critical: badly hurt" if ratio <= 0.25 else "hurt" if ratio <= 0.5 else "bruised" if ratio < 0.75 else "fine"
        )
    injuries = [
        str(row.get("name")) for row in context.get("conditions") or [] if isinstance(row, dict) and row.get("name")
    ]
    if injuries:
        player_view["injuries"] = sorted(set(injuries))[:6]
    world = {
        "tone": {
            "world_style": options.get("world_style"),
            "custom_style": _suggestion_plain(options.get("custom_style"), 300),
            "magic_level": options.get("magic_level"),
            "difficulty": options.get("difficulty"),
        },
        "player": player_view,
        "active_player_alias": context.get("active_player_alias"),
        # Names, counts and worn slots; the capacity summary is item codes and weights.
        "carried_items": carried,
        "skills": context.get("skills"),
        "abilities": [
            {"name": ability.get("name"), "what": _suggestion_plain(ability.get("description") or ability.get("summary"), 100)}
            for ability in context.get("abilities") or []
            if isinstance(ability, dict) and ability.get("name")
        ][:8],
        "nearby_places": [location.get("name") for location in context.get("locations") or [] if isinstance(location, dict)][:5],
        "events": context.get("events", [])[:4],
        "conversations": context.get("conversations", [])[:3],
        "relevant_sources": context.get("relevant_sources", [])[:3],
        "turn_summaries": context.get("turn_summaries", [])[:3],
    }
    return {key: value for key, value in world.items() if value not in (None, "", [], {})}


def generate_input_suggestions(context: dict[str, Any], instruction: str = "", deeper: bool = False) -> dict[str, Any]:
    suggestion_instruction = str(instruction or "").strip()[:500]
    shared_rules = [
        "Return JSON only.",
        "Read scene first. A suggestion answers the moment scene.last_scene ends on; one that would fit any scene is wrong.",
        "Name a person, thing or place from scene or carried_items by its name, and do one concrete thing with or about it.",
        "Write names as plain words, never [[codes]].",
        "If user_instruction is present, use it to steer the suggestions while staying consistent with the scene.",
        "Use the current scene and known indexed facts; do not reveal hidden information or future outcomes.",
        "Do not continue the story, narrate results, or decide that the player already chose an option.",
        # Playtest #88: 20 of 59 ideas were the previous one again, and a player
        # at 0 health kept asking questions.
        "scene.recent_player_inputs is what the player already tried, newest first. Do not repeat or rephrase "
        "any of them: a question already asked is answered or refused; move to a different person, place, "
        "item or approach.",
        "If world_state.player.condition says hurt, critical or down, the move answers the body first: rest, "
        "treat a wound, find help or shelter, or leave the danger. Nothing idle while bleeding.",
    ]
    if context.get("scene_thread"):
        shared_rules.append(
            "scene.thread is what the player is in the middle of. A side errand does not replace it."
        )
    if deeper:
        prompt = {
            "task": "Suggest ONE well-considered next player input for this RPG turn, with the reason it is worth trying.",
            "scene": _suggestion_scene(context),
            "world_state": _suggestion_world(context),
            "user_instruction": suggestion_instruction,
            "return_shape": {"action": "what the player does or says", "why": "one line: why it could pay off here"},
            "rules": [
                *shared_rules,
                "Build the action from two or more facts in scene and world_state: a person's want or attitude, an open question, a quest or offer, a carried item or ability.",
                "If scene.thread is present, the action carries it on.",
                f"action: one direct action or spoken line the player could submit, at most {SUGGESTION_DEEPER_ACTION_CHARS} characters.",
                f"why: one line, at most {SUGGESTION_DEEPER_WHY_CHARS} characters, naming the fact it builds on. No outcome is promised.",
            ],
        }
        result = _chat_json(
            "Return JSON only. Suggest one considered RPG player input with its reason. Do not explain beyond the why field.",
            json.dumps(prompt, ensure_ascii=True),
            timeout=_model_timeout(45, 240, "AI_RPG_SUGGESTION_TIMEOUT"),
            phase="input_suggestion_deeper",
            max_tokens=_env_int("AI_RPG_SUGGESTION_DEEPER_TOKENS", 160),
        )
        raw = result.get("deeper") if isinstance(result.get("deeper"), dict) else result
        action = _clip_suggestion_text(
            str(raw.get("action") or raw.get("suggestion") or raw.get("text") or "").strip(), SUGGESTION_DEEPER_ACTION_CHARS
        )
        why = _clip_suggestion_text(str(raw.get("why") or raw.get("reason") or "").strip(), SUGGESTION_DEEPER_WHY_CHARS)
        if not action:
            raise LlmError("Model did not return a usable deeper suggestion.")
        return {"deeper": {"action": action, "why": why}}
    prompt = {
        "task": "Generate exactly 3 recommended player inputs for the next RPG turn.",
        "scene": _suggestion_scene(context),
        "world_state": _suggestion_world(context),
        "user_instruction": suggestion_instruction,
        "return_shape": {"suggestions": ["player input option", "player input option", "player input option"]},
        "rules": [
            *shared_rules,
            "If scene.thread is present, at least one suggestion carries it on: goes after what it is after, "
            "takes its next step, or works with the people in it.",
            "If scene.questions_left_open has a question, one suggestion answers or turns it aside in the player's own words.",
            "If a person in scene cares about something, or a quest or offer is open, one suggestion works with or against it.",
            "Use a carried item or ability when it fits the moment.",
            f"Keep each suggestion concise, specific, and playable. Aim for about {SUGGESTION_TARGET_CHARS} visible characters and never exceed {SUGGESTION_MAX_CHARS} characters.",
            "The three take different approaches to the scene, when it allows them.",
        ],
    }
    result = _chat_json(
        "Return JSON only. Create concise RPG player input suggestions for this exact scene. Do not explain.",
        json.dumps(prompt, ensure_ascii=True),
        timeout=_model_timeout(45, 240, "AI_RPG_SUGGESTION_TIMEOUT"),
        phase="input_suggestions",
        max_tokens=_env_int("AI_RPG_SUGGESTION_TOKENS", 180),
    )
    raw_suggestions = result.get("suggestions") or result.get("options") or []
    suggestions: list[str] = []
    if isinstance(raw_suggestions, list):
        for item in raw_suggestions:
            if isinstance(item, dict):
                text = str(item.get("text") or item.get("input") or item.get("suggestion") or "").strip()
            else:
                text = str(item or "").strip()
            text = _clip_suggestion_text(text)
            if text and text not in suggestions:
                suggestions.append(text)
            if len(suggestions) == 3:
                break
    if len(suggestions) != 3:
        raise LlmError("Model did not return exactly 3 usable input suggestions.")
    return {"suggestions": suggestions}


def _clip_suggestion_text(text: str, limit: int = SUGGESTION_MAX_CHARS) -> str:
    cleaned = re.sub(r"\s+", " ", str(text or "").strip("-0123456789. )\t"))
    cleaned = _suggestion_plain(cleaned)
    if len(cleaned) <= limit:
        return cleaned
    clipped = cleaned[:limit].rsplit(" ", 1)[0].rstrip(" ,.;:-")
    return clipped or cleaned[:limit].rstrip()


def ambient_llm_enabled(settings: dict[str, Any] | None = None) -> bool:
    """
    Optional short ambient LLM for free map steps.
    Off by default — enable with AI_RPG_AMBIENT_LLM=1 or settings.ambient_llm=true.
    """
    if _env_bool("AI_RPG_AMBIENT_LLM", False):
        return True
    if isinstance(settings, dict):
        raw = settings.get("ambient_llm")
        if isinstance(raw, bool):
            return raw
        if isinstance(raw, (int, float)):
            return bool(raw)
        if isinstance(raw, str) and raw.strip().lower() in {"1", "true", "yes", "on"}:
            return True
    return False


def generate_ambient_move_line(
    template: str,
    *,
    travel: dict[str, Any] | None = None,
    weather: dict[str, Any] | None = None,
    settings: dict[str, Any] | None = None,
) -> str:
    """
    Optional micro-narration for free walking. Returns plain text (no JSON).
    Fails soft: returns the template on any error or when disabled.
    Never invents combat, loot, inventory, or blocking scenes.
    """
    base = re.sub(r"\s+", " ", str(template or "").strip())
    if not ambient_llm_enabled(settings):
        return base
    travel = travel if isinstance(travel, dict) else {}
    weather = weather if isinstance(weather, dict) else {}
    facts = {
        "template_facts": base,
        "terrain": travel.get("terrain") or "",
        "from_terrain": travel.get("from_terrain") or "",
        "minutes": int(travel.get("minutes") or 0),
        "settlement": (travel.get("settlement") or {}).get("name")
        if isinstance(travel.get("settlement"), dict)
        else "",
        "weather": weather.get("label") or weather.get("kind") or "",
        "base_discovered": bool(travel.get("base_discovered")),
    }
    system = (
        "You write one short ambient DM line for free map movement in a tabletop RPG. "
        "Plain text only. One or two sentences, under 220 characters. "
        "Ground the line in the provided facts. Do not invent combat, loot, inventory, "
        "quest outcomes, blocking scenes, or new named NPCs. No JSON, no quotes wrapper."
    )
    user = json.dumps({"task": "ambient_move_line", "facts": facts}, ensure_ascii=True)
    try:
        raw = _chat_text(
            system,
            user,
            timeout=_model_timeout(20, 60, "AI_RPG_AMBIENT_TIMEOUT"),
            phase="ambient_move",
            max_tokens=_env_int("AI_RPG_AMBIENT_TOKENS", 90),
            temperature=0.65,
        )
    except Exception:
        return base
    line = re.sub(r"\s+", " ", str(raw or "").strip().strip("\"'"))
    # Strip accidental labels / JSON wrappers
    if line.startswith("{") and "ambient" in line.lower():
        try:
            parsed = json.loads(line)
            if isinstance(parsed, dict):
                line = str(parsed.get("ambient") or parsed.get("text") or parsed.get("line") or line)
                line = re.sub(r"\s+", " ", line.strip().strip("\"'"))
        except Exception:
            pass
    for prefix in ("Ambient:", "DM:", "Narration:", "Line:"):
        if line.lower().startswith(prefix.lower()):
            line = line[len(prefix) :].strip()
    if len(line) > 280:
        line = line[:280].rsplit(" ", 1)[0].rstrip(" ,.;:-") or line[:280]
    # Reject empty, combat-y, or inventory hallucinations vs empty template
    if not line or len(line) < 8:
        return base
    lower = line.lower()
    banned = (
        "you draw",
        "you attack",
        "you kill",
        "you fight",
        "in your inventory",
        "you gain",
        "loot:",
        "quest complete",
        "level up",
        "[[",
    )
    if any(b in lower for b in banned):
        return base
    return line


def estimated_tokens(text: str) -> int:
    return max(1, (len(text) + 3) // 4)


# JSON-aware pruning for an over-budget user packet (`build_user_prompt`,
# `build_verify_prompt`, `build_dsl_user_prompt` all send one JSON object).
# A middle cut turns that object into invalid JSON; dropping keys keeps it
# parseable. `world_state` keys are dropped in this order, first to last.
# A `world_state` key not listed here is dropped before any listed key.
# The last eight are the keys a turn cannot run without; they go only when
# everything else has gone. The packet's own fields (instruction,
# player_input, turn_kind, output_contract, instructions, draft_turn) are
# never dropped: when they alone overflow, the middle cut runs as before.
WORLD_STATE_DROP_ORDER: tuple[str, ...] = (
    "npc_psychology_context",
    "conversations",
    "world_facts",
    "named",
    "relevant_asks",
    "open_offers",
    "open_leads",
    "active_quests",
    # The one job sum the player asked for this turn (7B run 30, T5); tiny.
    "pay_asked",
    "narrative_voice",
    "skill_check_context",
    "map_space",
    "settings",
    "direction_hint",
    # The plotted town around the player (docs/TownGrid.md 5.3).
    "town",
    # Kept until last, in this order.
    "mechanics_context",
    "recall_contract",
    "naming_contract",
    "movement_contract",
    "turn",
    "world_time",
    "current_location",
    "player",
)
# Longest string value kept under `world_state` once the packet is over budget.
WORLD_STATE_STRING_CAP = 400
_PRUNE_JSON_SEPARATORS = (",", ":")


def _parse_json_packet(text: str) -> dict[str, Any] | None:
    stripped = text.lstrip()
    if not stripped.startswith("{"):
        return None
    try:
        parsed = json.loads(text)
    except Exception:
        return None
    return parsed if isinstance(parsed, dict) else None


def _shorten_strings(value: Any, cap: int) -> tuple[Any, int]:
    """Cut every string longer than `cap` under `value`; returns (new_value, count)."""
    if isinstance(value, str):
        if len(value) > cap:
            return value[:cap].rstrip() + "\u2026", 1
        return value, 0
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        count = 0
        for key, item in value.items():
            new_item, n = _shorten_strings(item, cap)
            out[key] = new_item
            count += n
        return out, count
    if isinstance(value, list):
        rows = []
        count = 0
        for item in value:
            new_item, n = _shorten_strings(item, cap)
            rows.append(new_item)
            count += n
        return rows, count
    return value, 0


def _prune_json_packet(
    packet: dict[str, Any],
    *,
    fits: Any,
    diagnostics: dict[str, Any],
) -> str:
    """
    Shrink a JSON packet by shortening long `world_state` strings, then dropping
    `world_state` keys in WORLD_STATE_DROP_ORDER until `fits(serialized)` is true
    or nothing is left to drop. Always returns valid JSON.
    """

    def dump(obj: Any) -> str:
        return json.dumps(obj, ensure_ascii=True, separators=_PRUNE_JSON_SEPARATORS)

    world = packet.get("world_state")
    if not isinstance(world, dict):
        return dump(packet)
    world = dict(world)
    packet = dict(packet)
    packet["world_state"] = world

    shortened, count = _shorten_strings(world, WORLD_STATE_STRING_CAP)
    if count:
        world.clear()
        world.update(shortened)
        diagnostics["strings_shortened"] = int(diagnostics.get("strings_shortened") or 0) + count
        diagnostics["pruned"] = True
    text = dump(packet)
    if fits(text):
        return text

    rank = {key: index for index, key in enumerate(WORLD_STATE_DROP_ORDER)}
    unknown = [key for key in world if key not in rank]
    order = unknown + [key for key in WORLD_STATE_DROP_ORDER if key in world]
    for key in order:
        world.pop(key, None)
        diagnostics.setdefault("keys_dropped", []).append(key)
        diagnostics["pruned"] = True
        text = dump(packet)
        if fits(text):
            return text
    return text


def enforce_token_budget(
    system_prompt: str,
    user_prompt: str,
    *,
    max_input_tokens: int | None = None,
    reserve_output_tokens: int | None = None,
) -> tuple[str, str, dict[str, Any]]:
    """
    Pre-call estimation and pruning so prompt input stays under a safe budget.
    Prefer truncating the user prompt body (world packet) while preserving the system prompt.
    """
    config = get_model_config()
    context_window = int(config.get("context_window") or context_window_tokens() or DEFAULT_CONTEXT_TOKENS)
    soft_cap, hard_cap = _response_token_settings(config)
    requested_reserve = int(
        reserve_output_tokens if reserve_output_tokens is not None else (hard_cap or soft_cap or DEFAULT_RESPONSE_HARD_CAP)
    )
    # Never reserve so much that the system prompt alone cannot fit.
    system = str(system_prompt or "")
    user = str(user_prompt or "")
    system_tokens = estimated_tokens(system)
    # Keep at least ~20% of context for output, but leave headroom for system + a usable user packet.
    reserve = min(requested_reserve, max(256, context_window // 5))
    budget = int(max_input_tokens if max_input_tokens is not None else max(1024, context_window - reserve))
    if system_tokens + 512 > budget:
        # Expand effective input budget when the fixed system contract is large (common for this game).
        budget = min(context_window - 256, system_tokens + max(1500, context_window // 3))
        reserve = max(0, context_window - budget)
    total = system_tokens + estimated_tokens(user)
    diagnostics: dict[str, Any] = {
        "enabled": True,
        "context_window": context_window,
        "reserve_output_tokens": reserve,
        "effective_input_budget": budget,
        "before_estimated_tokens": total,
        "pruned": False,
        "truncated_chars": 0,
        "soft_pass": False,
        "keys_dropped": [],
        "strings_shortened": 0,
    }
    if total <= budget:
        diagnostics["after_estimated_tokens"] = total
        diagnostics["within_budget"] = True
        return system, user, diagnostics

    original_user_len = len(user)
    # A JSON packet is pruned by key so it stays valid JSON; a middle cut
    # would leave the model an unparseable object.
    packet = _parse_json_packet(user)
    if packet is not None:
        user = _prune_json_packet(
            packet,
            fits=lambda text: system_tokens + estimated_tokens(text) <= budget,
            diagnostics=diagnostics,
        )

    # Keep system intact; shrink user prompt from the middle until under budget.
    allowed_user = max(256, budget - system_tokens - 16)
    max_user_chars = max(600, allowed_user * 4 - 96)
    attempts = 0
    while estimated_tokens(system) + estimated_tokens(user) > budget and attempts < 8:
        attempts += 1
        if len(user) <= 500:
            break
        target_chars = min(len(user) - 250, max_user_chars)
        target_chars = max(500, target_chars)
        head = int(target_chars * 0.55)
        tail = max(160, target_chars - head - 80)
        user = (
            user[:head]
            + "\n…[truncated by enforce_token_budget for input token limit]…\n"
            + user[-tail:]
        )
        max_user_chars = max(500, int(max_user_chars * 0.8))
        diagnostics["pruned"] = True
    diagnostics["truncated_chars"] = max(0, original_user_len - len(user))
    total_after = estimated_tokens(system) + estimated_tokens(user)
    diagnostics["after_estimated_tokens"] = total_after
    diagnostics["within_budget"] = total_after <= budget
    if not diagnostics["within_budget"]:
        # Soft-pass rather than killing the turn: still send the pruned packet.
        # Hard-fail only if the system prompt alone cannot fit the context window.
        if system_tokens >= context_window - 128:
            raise LlmError(
                f"Token budget exceeded: system prompt alone is ~{system_tokens} tokens "
                f"for context_window={context_window}."
            )
        diagnostics["soft_pass"] = True
        diagnostics["within_budget"] = False
    return system, user, diagnostics


def _turn_token_default(context: dict[str, Any], phase: str, config: dict[str, Any] | None = None) -> int:
    options = (context.get("settings") or {}).get("playthrough_options") or {}
    detail = str(options.get("narration_detail") or "rich").strip().lower()
    draft_defaults = {
        "concise": 900,
        "balanced": DEFAULT_RESPONSE_TOKEN_CAP,
        "rich": 1700,
        "expansive": 2400,
    }
    if phase == "verify":
        profile = model_check_profile(config)
        defaults = API_VERIFY_TOKENS if profile == "api" else LOCAL_VERIFY_TOKENS
    else:
        defaults = draft_defaults
    return defaults.get(detail, defaults["rich"])



_DRAFT_KEY_WORD_RE = re.compile(r"[A-Za-z][A-Za-z'-]*")
_DRAFT_JSON_KEYS = (
    *TURN_SHAPE_KEYS,
    "goal", "focus_points", "kind", "summary", "event_worthy", "persistence",
    "label", "text", "health_band", "xp_band", "gold_band", "karma_band",
    "move_to_location", "move_to_location_code", "karma_reason", "karma_visibility",
    "name", "delta_band", "notes", "description", "quantity_band", "weight",
    "slot_size", "item_type", "rarity", "enchantments", "stat_modifiers",
    "granted_abilities", "stack_limit", "carry_modifier", "container_bonus_weight",
    "container_bonus_slots", "dimensional_space", "code", "category", "capacity",
    "accepts", "source_item_code", "item_name", "item_code", "slot_code",
    "slot_name", "equip", "source", "weight_bonus", "slot_bonus", "active",
    "race", "location", "role", "attitude", "personality", "likes", "principles",
    "dislikes", "rank", "stat_profile", "strength", "speed", "endurance",
    "threat", "skill_profile", "combat", "social", "special", "trust_band",
    "known_fact", "mentioned_by", "source_code", "target_code", "weight_delta",
    "title", "location_code", "npc_code", "status", "disappear_chance",
    "respawn_chance", "fame_band", "fame_scope", "rumor_summary", "trigger",
    "priority", "event_code", "topic", "player_claims", "claim", "verdict",
    "skill", "difficulty_class", "result", "entity_type", "summary_append",
    "addition", "cost", "prerequisites", "growth_math", "passed",
    "issues_found", "corrections_made", "reference_check", "consistency_check",
    "content",
)


def _draft_json_keep_words() -> set[str]:
    words: set[str] = set()
    for key in _DRAFT_JSON_KEYS:
        for match in _DRAFT_KEY_WORD_RE.finditer(str(key)):
            word = match.group(0).lower()
            if len(word) >= 2:
                words.add(word)
    return words


def _recent_narration_texts(context: dict[str, Any] | None) -> list[str]:
    # Journal narrations when readable. Otherwise the packet.
    from app.narration_pipeline import WORD_COUNT_LOOKBACK

    lookback = WORD_COUNT_LOOKBACK
    try:
        conn = connect()
        try:
            rows = conn.execute(
                "SELECT content FROM journal WHERE kind = 'narration' ORDER BY id DESC LIMIT ?",
                (lookback,),
            ).fetchall()
        finally:
            conn.close()
        texts = [str(row["content"] or "").strip() for row in rows]
        texts = [text for text in texts if text]
        if texts:
            return texts[:lookback]
    except Exception:
        pass
    packet = context if isinstance(context, dict) else {}
    found: list[str] = []

    def add(value: Any) -> None:
        text = str(value or "").strip()
        if text and text not in found:
            found.append(text)

    add(packet.get("last_narration"))
    add(packet.get("previous_narration"))
    for row in packet.get("history") or []:
        if len(found) >= lookback:
            break
        if not isinstance(row, dict) or str(row.get("kind") or "") != "narration":
            continue
        add(row.get("content") or row.get("text"))
    return found[:lookback]


def _narration_sample_cover(context: dict[str, Any] | None) -> tuple[list[str], list[str]]:
    # Hide list for one narration draft, plus words that stay choosable.
    from app.narration_pipeline import count_content_words, narration_keep_words, words_past_cap

    texts = _recent_narration_texts(context)
    names, titles = narration_keep_words(context if isinstance(context, dict) else None)
    hide = words_past_cap(count_content_words(texts), names=names, titles=titles)
    keep = set(names) | set(titles) | _draft_json_keep_words()
    return list(hide), sorted(keep)


# A degenerate reply: the model falls into one short unit over and over
# (cheat100 T71: the 8B draft wrote "discerning" 645 times in a row until the
# 1400-token cap, cut mid-word, and 2225 characters of it reached the player).
# Measured, not listed: the longest run of one 1-3-word unit repeated in a row.
# A run is a loop at DEGENERATE_MIN_REPEATS repeats spanning at least
# DEGENERATE_MIN_CHARS characters, so "No. No. No." or a chant of three stays.
# Over 213 recorded turns of four runs, the T71 draft is the only reply with
# even four repeats of a 1-8-word unit in a row.
DEGENERATE_MAX_UNIT = 3
DEGENERATE_MIN_REPEATS = 6
DEGENERATE_MIN_CHARS = 80
# Less sound prose than this left after the cut and the reply counts as failed:
# the depth floor (or the JSON fallback for an empty draft) takes it from there.
DEGENERATE_USABLE_CHARS = 200
_DEGEN_WORD_RE = re.compile(r"\S+")
_DEGEN_SENTENCE_END_RE = re.compile(r"[.!?][\"'”’)]*(?=\s)|\n")


def degenerate_run(text: str) -> tuple[int, int, str] | None:
    """(start, end, unit) of the longest loop in text, by character offsets, or None."""
    words = list(_DEGEN_WORD_RE.finditer(str(text or "")))
    norm = [re.sub(r"[^\w']", "", m.group(0).lower()) or m.group(0) for m in words]
    best: tuple[int, int, str] | None = None
    for n in range(1, DEGENERATE_MAX_UNIT + 1):
        i = 0
        while i + n <= len(norm):
            unit = norm[i:i + n]
            k = 1
            while norm[i + k * n:i + (k + 1) * n] == unit:
                k += 1
            if k >= DEGENERATE_MIN_REPEATS:
                start, end = words[i].start(), words[i + k * n - 1].end()
                if end - start >= DEGENERATE_MIN_CHARS and (best is None or end - start > best[1] - best[0]):
                    best = (start, end, " ".join(unit), words[i + n].start())
                i += k * n
            else:
                i += 1
    if best is None:
        return None
    start, end, unit, second = best
    # A loop that ran to the token cap ends on a piece of its word ("discern").
    tail = re.match(r"[ \t]*(\S+)[ \t]*(?=\n|$)", text[end:])
    if tail:
        piece = re.sub(r"[^\w']", "", tail.group(1).lower())
        if piece and unit.split()[0].startswith(piece):
            end += tail.end()
    return start, end, unit, second


def cut_degenerate_loop(text: str, *, keep_sentence: bool = True) -> tuple[str, dict[str, Any] | None]:
    """The text with its loop cut out, and what was cut (None when there is no loop).

    Prose (``keep_sentence``): the sentence the loop broke goes with it, back to
    the last sentence end before the loop and on to the next one after it; the
    sound prose on both sides stays, and so does a section after it (===OPS===).
    Otherwise (a JSON reply) only the run itself goes, so the JSON around it is
    left as it was.
    """
    text = str(text or "")
    ops_at = text.find("\n===OPS")
    scan = text if ops_at < 0 else text[:ops_at]
    run = degenerate_run(scan)
    if run is None:
        return text, None
    start, end, unit, second = run
    limit = len(scan)
    if keep_sentence:
        closed = bool(re.search(r"[.!?][\"'”’)]*\s*$", scan[start:end]))
        ends = [m.end() for m in _DEGEN_SENTENCE_END_RE.finditer(scan, 0, start)]
        start = ends[-1] if ends else 0
        if not closed:  # the run ended its own sentence ("nothing nothing nothing.")
            after = _DEGEN_SENTENCE_END_RE.search(scan, end, limit)
            end = (after.start() if after and after.group(0) == "\n" else after.end()) if after else limit
    else:
        start = second  # one telling of the unit stays
    before, rest = text[:start].rstrip(" \t"), text[end:].lstrip(" \t")
    joined = before + ("" if not before or not rest or rest[0] == "\n" or before[-1] == "\n" else " ") + rest
    prose = re.sub(r"===[A-Z]+===", " ", joined.split("\n===OPS", 1)[0])
    info = {
        "unit": unit,
        "chars_cut": len(text) - len(joined),
        "kept_chars": len(prose.strip()),
        "usable": len(prose.strip()) >= DEGENERATE_USABLE_CHARS,
    }
    return joined, info


def _cut_degenerate_reply(
    content: str, phase: str, trace: list[dict[str, Any]] | None, *, keep_sentence: bool = True
) -> str:
    """A degenerate reply is cut back to its sound prose before anything reads it (cheat100 T71), noted."""
    cut, info = cut_degenerate_loop(content, keep_sentence=keep_sentence)
    if info is None:
        return content
    for _ in range(2):  # a second loop further on in the same reply
        again, more = cut_degenerate_loop(cut, keep_sentence=keep_sentence)
        if more is None:
            break
        cut = again
        info = {**more, "chars_cut": len(content) - len(cut), "units": [info["unit"], more["unit"]]}
    decision = "degenerate_tail_cut" if info["usable"] else "degenerate_reply_dropped"
    _append_trace(trace, {"phase": phase, "event": decision, **info})
    try:
        from app import turn_ledger

        turn_ledger.note("prose", decision, phase=phase, **info)
    except Exception:
        pass
    return cut


def _narrator_view(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """What the narrator may be handed (app/narrator_view.py): unknown people under their labels. Never raises."""
    try:
        from app import narrator_view

        return narrator_view.apply(system_prompt, user_prompt)
    except Exception:
        return system_prompt, user_prompt


def _chat_text(
    system_prompt: str,
    user_prompt: str,
    timeout: int = 90,
    usage: list[dict[str, Any]] | None = None,
    phase: str = "draft_dsl",
    max_tokens: int | None = None,
    trace: list[dict[str, Any]] | None = None,
    temperature: float = 0.7,
    hide_words: list[str] | None = None,
    keep_words: list[str] | None = None,
) -> str:
    """Plain-text model call (no JSON response_format). Used for NAR+OPS drafts."""
    started_at = time.time()
    system_prompt, user_prompt = _narrator_view(system_prompt, user_prompt)
    system_prompt, user_prompt, budget_diag = enforce_token_budget(system_prompt, user_prompt)
    total = f"{system_prompt}\n{user_prompt}"
    if usage is not None:
        entry = {"phase": phase, "chars": len(total), "estimated_tokens": estimated_tokens(total)}
        if budget_diag.get("pruned"):
            entry["token_budget"] = budget_diag
        usage.append(entry)
    config = get_model_config()
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "request",
            "provider": config.get("provider"),
            "timeout_seconds": timeout,
            "requested_max_tokens": max_tokens,
            "prompt_chars": len(total),
            "prompt_estimated_tokens": estimated_tokens(total),
            "token_budget": budget_diag,
            "response_format": "text",
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
        },
    )
    try:
        content = _chat_content(
            system_prompt,
            user_prompt,
            timeout=timeout,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=None,
            hide_words=hide_words,
            keep_words=keep_words,
        )
    except LlmError as exc:
        _append_trace(
            trace,
            {
                "phase": phase,
                "event": "transport_error",
                "duration_seconds": round(time.time() - started_at, 3),
                "error": str(exc),
            },
        )
        raise
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "response",
            "duration_seconds": round(time.time() - started_at, 3),
            "response_chars": len(content),
            "raw_content": content,
            **_script_repair_trace(),
        },
    )
    return _cut_degenerate_reply(content, phase, trace)


def _chat_json(
    system_prompt: str,
    user_prompt: str,
    timeout: int = 90,
    usage: list[dict[str, Any]] | None = None,
    phase: str = "draft",
    max_tokens: int | None = None,
    trace: list[dict[str, Any]] | None = None,
    hide_words: list[str] | None = None,
    keep_words: list[str] | None = None,
) -> dict[str, Any]:
    started_at = time.time()
    system_prompt, user_prompt = _narrator_view(system_prompt, user_prompt)
    system_prompt, user_prompt, budget_diag = enforce_token_budget(system_prompt, user_prompt)
    total = f"{system_prompt}\n{user_prompt}"
    if usage is not None:
        entry = {"phase": phase, "chars": len(total), "estimated_tokens": estimated_tokens(total)}
        if budget_diag.get("pruned"):
            entry["token_budget"] = budget_diag
        usage.append(entry)
    config = get_model_config()
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "request",
            "provider": config.get("provider"),
            "timeout_seconds": timeout,
            "requested_max_tokens": max_tokens,
            "prompt_chars": len(total),
            "prompt_estimated_tokens": estimated_tokens(total),
            "token_budget": budget_diag,
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
        },
    )
    try:
        content = _chat_content(
            system_prompt,
            user_prompt,
            timeout=timeout,
            max_tokens=max_tokens,
            hide_words=hide_words,
            keep_words=keep_words,
        )
    except LlmError as exc:
        response_cap = _response_token_cap(config, system_prompt, user_prompt, max_tokens)
        _, hard_cap = _response_token_settings(config)
        reason = _transport_error_message(exc, timeout)
        _append_trace(
            trace,
            {
                "phase": phase,
                "event": "transport_error",
                "duration_seconds": round(time.time() - started_at, 3),
                "error": reason,
                "soft_response_target": response_cap,
                "hard_cap": hard_cap,
            },
        )
        raise LlmError(_chat_error_message(phase, reason, total, response_cap, hard_cap)) from exc
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "raw_response",
            "duration_seconds": round(time.time() - started_at, 3),
            "response_chars": len(content),
            "raw_content": content,
            **_script_repair_trace(),
        },
    )
    content = _cut_degenerate_reply(content, phase, trace, keep_sentence=False)
    try:
        parsed = _extract_json(content)
        _append_trace(
            trace,
            {
                "phase": phase,
                "event": "parsed_json",
                "keys": sorted(parsed.keys()) if isinstance(parsed, dict) else [],
                "parsed_json": parsed,
            },
        )
        return parsed
    except json.JSONDecodeError as parse_exc:
        _append_trace(
            trace,
            {
                "phase": phase,
                "event": "json_parse_error",
                "error": str(parse_exc),
                "raw_content": content,
            },
        )
        repair_tokens = _json_repair_token_cap(config, max_tokens)
        _, hard_cap = _response_token_settings(config)
        repair_system_prompt = "Return valid JSON only. Repair the malformed JSON without adding new content."
        repair_user_prompt = json.dumps({"malformed": content}, ensure_ascii=True)
        repair_timeout = _model_timeout(45, 120, "AI_RPG_JSON_REPAIR_TIMEOUT")
        repair_total = f"{repair_system_prompt}\n{repair_user_prompt}"
        if usage is not None:
            usage.append({"phase": f"{phase}_repair", "chars": len(repair_total), "estimated_tokens": estimated_tokens(repair_total)})
        repair_started_at = time.time()
        _append_trace(
            trace,
            {
                "phase": f"{phase}_repair",
                "event": "request",
                "provider": config.get("provider"),
                "timeout_seconds": repair_timeout,
                "requested_max_tokens": repair_tokens,
                "prompt_chars": len(repair_total),
                "prompt_estimated_tokens": estimated_tokens(repair_total),
                "system_prompt": repair_system_prompt,
                "user_prompt": repair_user_prompt,
            },
        )
        try:
            repaired = _chat_content(
                repair_system_prompt,
                repair_user_prompt,
                timeout=repair_timeout,
                temperature=0.0,
                max_tokens=repair_tokens,
            )
        except LlmError as repair_exc:
            reason = _transport_error_message(repair_exc, repair_timeout)
            _append_trace(
                trace,
                {
                    "phase": f"{phase}_repair",
                    "event": "transport_error",
                    "duration_seconds": round(time.time() - repair_started_at, 3),
                    "error": reason,
                    "repair_cap": repair_tokens,
                    "hard_cap": hard_cap,
                },
            )
            raise MalformedJsonError(
                _repair_error_message(phase, reason, repair_total, repair_tokens, hard_cap),
                content=content,
                repair_error=str(repair_exc),
            ) from repair_exc
        _append_trace(
            trace,
            {
                "phase": f"{phase}_repair",
                "event": "raw_response",
                "duration_seconds": round(time.time() - repair_started_at, 3),
                "response_chars": len(repaired),
                "raw_content": repaired,
            },
        )
        try:
            parsed = _extract_json(repaired)
            _append_trace(
                trace,
                {
                    "phase": f"{phase}_repair",
                    "event": "parsed_json",
                    "keys": sorted(parsed.keys()) if isinstance(parsed, dict) else [],
                    "parsed_json": parsed,
                },
            )
            return parsed
        except json.JSONDecodeError as exc:
            _append_trace(
                trace,
                {
                    "phase": f"{phase}_repair",
                    "event": "json_parse_error",
                    "error": str(exc),
                    "raw_content": repaired,
                },
            )
            raise MalformedJsonError(
                f"{phase}_repair returned invalid JSON after malformed JSON: {exc}",
                content=content,
                repair_error=str(exc),
            ) from exc


# Sampling seeds for setup-time model calls (playtest #53). One form and one
# campaign seed gave two different worlds because no call carried a seed.
# seeded_model_calls(campaign_seed, "phase") gives every model call inside the
# block its own seed, derived from the block and the call's place in it: the
# same setup asks the same things in the same order and gets the same answers,
# and a retry inside the block is still a fresh draw. Turn calls are outside
# any block and stay unseeded.
_CALL_SEED_BLOCK: ContextVar[dict[str, int] | None] = ContextVar(
    "ai_rpg_call_seed_block", default=None
)


@contextmanager
def seeded_model_calls(seed: int | None, tag: str = ""):
    if seed is None:
        yield
        return
    from app.rng import seed_from

    token = _CALL_SEED_BLOCK.set({"root": seed_from(int(seed), "model_calls", tag), "n": 0})
    try:
        yield
    finally:
        _CALL_SEED_BLOCK.reset(token)


def _next_call_seed() -> int | None:
    block = _CALL_SEED_BLOCK.get()
    if not block:
        return None
    from app.rng import seed_from

    block["n"] += 1
    # llama.cpp seeds are 32-bit and 0xFFFFFFFF means "random".
    return seed_from(block["root"], block["n"]) % 0xFFFFFFFE


def _chat_content(
    system_prompt: str,
    user_prompt: str,
    timeout: int = 90,
    temperature: float = 0.75,
    max_tokens: int | None = None,
    response_format: str | None = "json",
    hide_words: list[str] | None = None,
    keep_words: list[str] | None = None,
    seed: int | None = None,
) -> str:
    from app import turn_ledger
    from app.gpu_gate import gpu_session

    # A stranger's name is not handed to the narrator (app/narrator_view.py); a no-op outside a turn's draft.
    system_prompt, user_prompt = _narrator_view(system_prompt, user_prompt)
    # Wait for image jobs to finish unless VRAM headroom allows parallel use.
    wait_s = float(os.getenv("AI_RPG_GPU_WAIT_TIMEOUT", "900"))
    asked = time.time()
    started = asked
    reply = ""
    error = ""
    try:
        with gpu_session("llm", wait=True, timeout=wait_s):
            started = time.time()
            reply = _chat_content_unlocked(
                system_prompt,
                user_prompt,
                timeout=timeout,
                temperature=temperature,
                max_tokens=max_tokens,
                response_format=response_format,
                hide_words=hide_words,
                keep_words=keep_words,
                seed=seed,
            )
            try:
                from app import narrator_view

                if isinstance(reply, str):
                    # The handle the view handed out ("a woman (D)") comes back as that person's code form.
                    reply = narrator_view.read_back(reply)
                narrator_view.heard(reply)
            except Exception:
                pass
            return reply
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        raise
    finally:
        # Each call's seconds and GPU wait go into the turn's timing (app/turn_ledger.py).
        turn_ledger.model_call(
            time.time() - started,
            started - asked,
            len(system_prompt or "") + len(user_prompt or ""),
            len(reply or ""),
            error,
        )


# Reasoning models (Qwen3) wrap hidden thinking in <think>...</think>. On
# Qwen3 8B the prose-repair reply came back as "<think>\nOkay, the user wants me
# to rewrite the given scene..." and that text became the player's narration.
_THINK_BLOCK_RE = re.compile(r"<(think|thinking|reasoning)>.*?</\1>", re.I | re.S)
_THINK_OPEN_RE = re.compile(r"<(?:think|thinking|reasoning)>.*\Z", re.I | re.S)


def strip_reasoning(text: Any) -> str:
    """Remove reasoning blocks; an unclosed one (cut off by the token cap) runs to the end and goes too."""
    value = str(text or "")
    if "<" not in value:
        return value
    value = _THINK_BLOCK_RE.sub("", value)
    value = _THINK_OPEN_RE.sub("", value)
    value = re.sub(r"</(?:think|thinking|reasoning)>", "", value, flags=re.I)
    return value.strip()


def _model_is_qwen3(config: dict[str, Any]) -> bool:
    """True when the configured or resolved model is Qwen3, which honours /no_think."""
    names = [str(config.get(key) or "") for key in ("mle_model", "gguf_model_path", "api_model")]
    try:
        from app.mle import resolve_model_path

        if _normalize_provider(config.get("provider")) == "mle":
            path = resolve_model_path(str(config.get("mle_model") or ""))
            if path is not None:
                names.append(path.name)
    except Exception:
        pass
    return any("qwen3" in name.lower().replace("-", "").replace("_", "") or "qwen3" in name.lower() for name in names)


def _chat_content_unlocked(
    system_prompt: str,
    user_prompt: str,
    timeout: int = 90,
    temperature: float = 0.75,
    max_tokens: int | None = None,
    response_format: str | None = "json",
    hide_words: list[str] | None = None,
    keep_words: list[str] | None = None,
    seed: int | None = None,
) -> str:
    config = get_model_config()
    if seed is None:
        seed = _next_call_seed()
    if _model_is_qwen3(config) and "/no_think" not in user_prompt:
        # Qwen3's switch for this turn: answer directly, no hidden reasoning.
        # Thinking spent the token budget and the time of every call.
        user_prompt = f"{user_prompt}\n/no_think"
    content = strip_reasoning(
        _chat_content_dispatch(
            config,
            system_prompt,
            user_prompt,
            timeout=timeout,
            temperature=temperature,
            max_tokens=max_tokens,
            response_format=response_format,
            hide_words=hide_words,
            keep_words=keep_words,
            seed=seed,
        )
    )
    # Out-of-script runs (playtest #49: "the stale, warm\u7a7a\u6c14"). The in-process
    # provider masks them at sample time; this catches every other provider.
    from app.script_guard import guard_enabled, repair_out_of_script

    if guard_enabled():
        content, hits = repair_out_of_script(content)
        _script_repair_state.hits = [
            {"run": hit["run"], "replacement": hit["replacement"]} for hit in hits[:12]
        ]
    return content


import threading as _threading

_script_repair_state = _threading.local()


def _script_repair_trace() -> dict[str, Any]:
    """The last call's out-of-script repairs, for its trace entry; cleared once read."""
    hits = getattr(_script_repair_state, "hits", None) or []
    _script_repair_state.hits = []
    return {"script_repair": hits} if hits else {}


def _chat_content_dispatch(
    config: dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    *,
    timeout: int = 90,
    temperature: float = 0.75,
    max_tokens: int | None = None,
    response_format: str | None = "json",
    hide_words: list[str] | None = None,
    keep_words: list[str] | None = None,
    seed: int | None = None,
) -> str:
    response_tokens = _response_token_cap(config, system_prompt, user_prompt, max_tokens)
    provider = _normalize_provider(config.get("provider"))
    if seed is None:
        seed = _next_call_seed()
    # Passed only when set, so a call outside a seeded block reaches the
    # provider exactly as before.
    seeded = {"seed": seed} if seed is not None else {}
    if provider in {"llama_cpp", "openai"}:
        return _chat_content_openai_compatible(
            config,
            system_prompt,
            user_prompt,
            timeout,
            temperature,
            response_tokens,
            response_format=response_format,
            managed_llama=(provider == "llama_cpp"),
            **seeded,
        )

    from app.mle import MleNotReady, chat as mle_chat

    model = str(config.get("mle_model") or "qwen3:8b")
    try:
        return mle_chat(
            system_prompt,
            user_prompt,
            model=model,
            timeout=timeout,
            temperature=temperature,
            max_tokens=response_tokens,
            response_format=response_format,
            hide_words=hide_words,
            keep_words=keep_words,
            **seeded,
        )
    except MleNotReady as exc:
        raise LlmError(str(exc)) from exc


def _join_openai_v1(base_url: str, path: str) -> str:
    """Join an OpenAI-compatible base with a /v1 resource without doubling /v1.

    Presets store ``https://api.x.ai/v1``. Appending ``/v1/chat/completions``
    requested ``https://api.x.ai/v1/v1/chat/completions``, which xAI answers
    with HTTP 404 and "check the URL". The models probe already uses the base
    as the /v1 root (``{base}/models``). Chat has to use that same root.
    A base that does not already end in ``/v1`` still gets one ``/v1`` inserted.
    """
    base = str(base_url or "").rstrip("/")
    rel = str(path or "").strip()
    if not rel.startswith("/"):
        rel = "/" + rel
    low_rel = rel.lower()
    if low_rel.startswith("/v1/"):
        resource = rel[3:]
    elif low_rel == "/v1":
        resource = ""
    else:
        resource = rel
    root = base if base.lower().endswith("/v1") else base + "/v1"
    return root + resource


def _chat_content_openai_compatible(
    config: dict[str, Any],
    system_prompt: str,
    user_prompt: str,
    timeout: int,
    temperature: float,
    max_tokens: int | None = None,
    response_format: str | None = "json",
    managed_llama: bool = True,
    seed: int | None = None,
) -> str:
    provider = _normalize_provider(config.get("provider"))
    if provider == "openai" or not managed_llama:
        base_url = str(config.get("api_base_url") or "https://api.x.ai/v1").rstrip("/")
        model = str(config.get("api_model") or config.get("model") or "grok-4.5")
        api_key = resolve_api_key(config)
        label = "OpenAI-compatible API"
    else:
        base_url = str(config.get("llama_cpp_base_url") or "http://localhost:8080").rstrip("/")
        model = str(config.get("model") or "ai-rpg-local")
        api_key = ""
        label = "llama.cpp"

    def post_json(path: str, body: dict[str, Any]) -> dict[str, Any]:
        url = _join_openai_v1(base_url, path)

        def make_request() -> urllib.request.Request:
            headers = {"Content-Type": "application/json"}
            if api_key:
                headers["Authorization"] = f"Bearer {api_key}"
            return urllib.request.Request(
                url,
                data=json.dumps(body).encode("utf-8"),
                headers=headers,
                method="POST",
            )

        try:
            return _urlopen_json(make_request(), timeout)
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LlmError(f"HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            if not _is_connection_refused_error(exc):
                raise LlmError(_transport_error_message(exc, timeout)) from exc
            if not managed_llama or provider == "openai":
                raise LlmError(_connection_refused_message(label, url)) from exc
            _ensure_llama_cpp_ready_for_generation(config, base_url)
            try:
                return _urlopen_json(make_request(), timeout)
            except urllib.error.HTTPError as retry_http_exc:
                detail = retry_http_exc.read().decode("utf-8", errors="replace")
                raise LlmError(f"HTTP {retry_http_exc.code}: {detail}") from retry_http_exc
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as retry_exc:
                if _is_connection_refused_error(retry_exc):
                    raise LlmError(_connection_refused_message("llama.cpp", url)) from retry_exc
                raise LlmError(_transport_error_message(retry_exc, timeout)) from retry_exc

    if (
        managed_llama
        and provider != "openai"
        and os.getenv("AI_RPG_LLAMA_CPP_CHAT_COMPLETIONS", "1").strip().lower() not in {"1", "true", "yes"}
    ):
        prompt = (
            "System:\n"
            f"{system_prompt.strip()}\n\n"
            "User:\n"
            f"{user_prompt.strip()}\n\n"
            "Return exactly one compact JSON object. Do not include markdown, comments, explanations, or additional JSON objects.\n"
            "JSON:\n"
        )
        body = {
            "model": model,
            "prompt": prompt,
            "temperature": temperature,
            "top_p": 0.9,
            "max_tokens": max_tokens or _env_int("AI_RPG_MAX_RESPONSE_TOKENS", DEFAULT_RESPONSE_TOKEN_CAP),
            "stream": False,
            "stop": ["<|im_end|>"],
        }
        payload = post_json("/v1/completions", body)
        content = payload.get("choices", [{}])[0].get("text", "")
        if not content:
            raise LlmError("llama.cpp compatible server returned an empty response.")
        return content

    if provider == "openai" and not api_key and not api_address_is_local(base_url):
        raise LlmError(
            "OpenAI-compatible provider needs an API key. Set XAI_API_KEY / OPENAI_API_KEY / AI_RPG_API_KEY "
            "or paste a key in LLM Settings (stored locally)."
        )

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "top_p": 0.9,
        "max_tokens": max_tokens or _env_int("AI_RPG_MAX_RESPONSE_TOKENS", DEFAULT_RESPONSE_TOKEN_CAP),
        "stream": False,
    }
    # grok-4.7 thinks at "high" unless told otherwise, which is most of the wait
    # before any narration appears. "low" is the latency setting xAI documents.
    effort = _grok_reasoning_effort(model) if provider == "openai" else None
    if effort:
        body["reasoning_effort"] = effort
    # Local llama often wants stop tokens; cloud APIs usually do not.
    if managed_llama and provider != "openai":
        body["stop"] = ["<|im_end|>"]
        # llama.cpp's server samples with this seed (playtest #53). Cloud APIs
        # are left as they were: not every one accepts the field.
        if seed is not None:
            body["seed"] = int(seed)
    use_json_format = response_format == "json" and (
        (provider == "openai" and os.getenv("AI_RPG_API_RESPONSE_FORMAT", "1").strip().lower() in {"1", "true", "yes", "on"})
        or (
            provider != "openai"
            and os.getenv("AI_RPG_LLAMA_CPP_RESPONSE_FORMAT", "1").strip().lower() in {"1", "true", "yes"}
        )
    )
    if use_json_format:
        body["response_format"] = {"type": "json_object"}
    try:
        payload = post_json("/v1/chat/completions", body)
    except LlmError as exc:
        if body.get("reasoning_effort") and "reasoning" in str(exc).lower():
            body.pop("reasoning_effort", None)
            payload = post_json("/v1/chat/completions", body)
        else:
            raise

    content = payload.get("choices", [{}])[0].get("message", {}).get("content", "")
    if isinstance(content, list):
        # Some OpenAI-compat APIs return content parts
        parts = []
        for part in content:
            if isinstance(part, dict):
                parts.append(str(part.get("text") or part.get("content") or ""))
            else:
                parts.append(str(part))
        content = "".join(parts)
    content = str(content or "").strip()
    if not content:
        raise LlmError(f"{label} returned an empty chat completion.")
    return content


def _turn_payload(result: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(result, dict):
        raise LlmError("Model returned a non-object turn JSON value.")
    for key in TURN_WRAPPER_KEYS:
        wrapped = result.get(key)
        if isinstance(wrapped, dict) and TURN_SHAPE_KEYS.intersection(wrapped):
            outer = {outer_key: outer_value for outer_key, outer_value in result.items() if outer_key not in TURN_WRAPPER_KEYS}
            return {**outer, **wrapped}
    return dict(result)


def _narration_value_text(value: Any) -> str:
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return "\n\n".join(_narration_value_text(item) for item in value).strip()
    if isinstance(value, dict):
        for key in TURN_SEGMENT_TEXT_KEYS:
            text = _narration_value_text(value.get(key))
            if text:
                return text
    return ""


def _segment_label(segment: dict[str, Any], fallback: str) -> str:
    for key in TURN_SEGMENT_LABEL_KEYS:
        label = str(segment.get(key) or "").strip()
        if label:
            return label
    return fallback


def _segment_text(segment: dict[str, Any]) -> str:
    for key in TURN_SEGMENT_TEXT_KEYS:
        text = _narration_value_text(segment.get(key))
        if text:
            return text
    return ""


def _coerce_segments(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        if any(key in value for key in TURN_SEGMENT_TEXT_KEYS):
            return [value]
        return [{"label": key, "text": item} for key, item in value.items()]
    text = _narration_value_text(value)
    return [text] if text else []


def _narration_segments_from_result(result: dict[str, Any]) -> list[Any]:
    for key in TURN_SEGMENT_KEYS:
        segments = _coerce_segments(result.get(key))
        if segments:
            return segments
    for key in TURN_NARRATION_KEYS:
        text = _narration_value_text(result.get(key))
        if text:
            return [{"label": "scene", "text": text}]
    return []


def _is_missing_narration_error(exc: Exception) -> bool:
    return MISSING_NARRATION_MESSAGE.lower() in str(exc).lower()


def _entity_code_name_map(context: dict[str, Any] | None, turn: dict[str, Any] | None = None) -> dict[str, str]:
    """code -> display name for NPCs/locations/items/events (world + this turn's creates)."""
    out: dict[str, str] = {}

    def add(code: Any, name: Any, title: Any = None) -> None:
        c = str(code or "").strip().upper()
        # A name standing in a code slot (an NPC_NOTE by name) is not a code:
        # mapped, it tagged the prose "Linnet Eastlake [[LINNET EASTLAKE]]"
        # (7B run 8, T0).
        if not c or re.search(r"\s", c):
            return
        label = str(name or title or "").strip()
        if not label:
            return
        # Prefer first non-empty name; don't overwrite with empties
        if c not in out:
            out[c] = label

    ctx = context if isinstance(context, dict) else {}
    for loc in ctx.get("locations") or []:
        if not isinstance(loc, dict):
            continue
        add(loc.get("code"), loc.get("name"))
        for npc in loc.get("npcs") or []:
            if isinstance(npc, dict):
                add(npc.get("code"), npc.get("name"))
        for ev in loc.get("events") or []:
            if isinstance(ev, dict):
                add(ev.get("code"), ev.get("title") or ev.get("name"))
    cur = ctx.get("current_location")
    if isinstance(cur, dict):
        add(cur.get("code"), cur.get("name"))
    for key in ("inventory", "events", "npcs"):
        for item in ctx.get(key) or []:
            if not isinstance(item, dict):
                continue
            add(item.get("code"), item.get("name") or item.get("title"))
    # Working set / shells often carry the live cast for this beat
    for key in ("nearby_npcs", "shells", "npcs"):
        bucket = (ctx.get("working_set") or {}).get(key) if isinstance(ctx.get("working_set"), dict) else None
        if not isinstance(bucket, list):
            bucket = ctx.get(key) if key in {"shells", "npcs"} else None
        for item in bucket or []:
            if isinstance(item, dict):
                add(item.get("code"), item.get("name") or item.get("title"))
    draft = turn if isinstance(turn, dict) else {}
    for key in ("locations", "npcs", "events", "index_updates"):
        for item in draft.get(key) or []:
            if not isinstance(item, dict):
                continue
            add(item.get("code"), item.get("name") or item.get("title"))
            # index_updates use entity fields
            add(item.get("code"), item.get("name") or item.get("summary"))
    return out


def _strip_leaked_entity_html(text: str) -> str:
    """Remove accidental entity-button HTML that leaked into plain narration."""
    if not text:
        return text or ""
    # Fragments may lack '<' (broken mid-tag paste) — still clean type="button"
    if "<" not in text and "type=" not in text.lower() and "button" not in text.lower():
        return text
    out = text
    out = re.sub(
        r"<button\b[^>]*\bentityLink\b[^>]*>(.*?)</button>",
        r"\1",
        out,
        flags=re.I | re.S,
    )
    out = re.sub(
        r'([A-Za-z][A-Za-z0-9\' .\-]{1,60}?)\s+\1"\s*type="button">\1',
        r"\1",
        out,
        flags=re.I,
    )
    out = re.sub(r'["\']\s*type\s*=\s*["\']button["\']\s*>', " ", out, flags=re.I)
    out = re.sub(r"</?button\b[^>]*>", " ", out, flags=re.I)
    out = re.sub(r"\s{2,}", " ", out)
    return out.strip()


def _collapse_repeated_entity_names(text: str, names: list[str]) -> str:
    """Collapse consecutive repeated entity labels."""
    out = text or ""
    for name in sorted({str(n).strip() for n in names if str(n or "").strip()}, key=len, reverse=True):
        if len(name) < 3:
            continue
        out = re.sub(
            rf"(?<![\w])(?:{re.escape(name)}\s+){{1,4}}{re.escape(name)}(?=[\w]*'s|[^\w]|$)",
            name,
            out,
            flags=re.IGNORECASE,
        )
    return out


# A capitalised name joined to a known place by "at/of/on/upon": "the Badger
# at", "Anchor and Ox of". Needs "the" or a second capitalised word before it,
# so a sentence opening ("Back in Saltmarrow") still links the town.
_PLACE_NAME_TAIL_RE = re.compile(
    r"(?:\b(?:the|The)\s+|\b[A-Z][\w'’-]+\s+(?:and\s+)?)[A-Z][\w'’-]+\s+(?:at|of|on|upon)\s+$"
)


def _inject_entity_codes_for_known_names(text: str, code_to_name: dict[str, str]) -> str:
    """
    When prose names a known place/NPC/item without [[code]], append the code once
    after each occurrence so the UI can link it:  Low Gate Timber Arch → … [[L1]]

    Longest names first. Skips very short / generic labels.
    """
    if not text or not code_to_name:
        return text or ""
    # Prefer first code for a given display name
    name_to_code: dict[str, str] = {}
    for code, name in code_to_name.items():
        c = str(code or "").strip().upper()
        n = str(name or "").strip()
        if not c or not n or len(n) < 3:
            continue
        # Playtest #28: a save holding a place named "The" tagged every "the"
        # in the prose as [[L4]]. A name made only of function words or with
        # a stray bracket is a fragment, never linked (same rule as minting).
        from app.world import is_fragment_place_name

        if is_fragment_place_name(n):
            continue
        if n.lower() in {
            "the street",
            "the road",
            "the room",
            "someone",
            "stranger",
            "unknown",
            "nearby street",
            "a worn item",
        }:
            continue
        key = n.lower()
        if key not in name_to_code:
            name_to_code[key] = c
    if not name_to_code:
        return text
    out = text
    # "Aria's [[A]] story": the writer tagged the possessive. The name is
    # already there, so the code moves in front of the "'s" once. Left alone,
    # the pass below tagged "Aria" again and it read "Aria [[A]]'s [[A]] story"
    # (playtest #15).
    for name_l, code in name_to_code.items():
        out = re.sub(
            rf"(?<!\[\[)\b({re.escape(name_l)})(['\u2019]s)\s*\[\[{re.escape(code)}\]\]",
            rf"\1 [[{code}]]\2",
            out,
            flags=re.IGNORECASE,
        )
    ordered_names = sorted(name_to_code.items(), key=lambda kv: -len(kv[0]))
    # "charred ledger [[I4]] satchel [[I5]]": a tag that landed inside a longer
    # tagged name is dropped so the longer name reads whole again (playtest #40).
    for name_l, code in ordered_names:
        words = name_l.split()
        if len(words) < 2:
            continue
        inner = r"(?:\s*\[\[(?:[A-Z]{1,3}|L\d+|I\d+|E\d+)\]\])?\s+"
        split_name = re.compile(
            r"\b" + inner.join(re.escape(word) for word in words) + rf"\s*\[\[{re.escape(code)}\]\]",
            flags=re.IGNORECASE,
        )

        def _rejoin(m: re.Match[str], _code: str = code) -> str:
            whole = m.group(0)
            body = REFERENCE_CODE_PATTERN.sub("", whole[: whole.rfind("[[")])
            body = re.sub(r"\s+", " ", body).strip()
            return f"{body} [[{_code}]]"

        out = split_name.sub(_rejoin, out)
    # Longest names first. Each tagged span is held out of the text until the
    # end, so a shorter name never matches inside a longer one already tagged
    # (playtest #40: "charred ledger" inside "charred ledger satchel [[I5]]"
    # became "charred ledger [[I4]] satchel [[I5]]").
    held: list[str] = []

    def _hold(piece: str) -> str:
        held.append(piece)
        return f"\x00{len(held) - 1}\x00"

    # Speech is what someone says aloud: no code is added inside a quotation
    # (7B run 6, T4/T9/T10: the player's own "..., Oldfield." came back as
    # "..., Oldfield [[B]]." after their words had been restored as typed).
    out = re.sub(r'"[^"\n]+"|“[^”\n]+”', lambda m: _hold(m.group(0)), out)
    # A known name followed by a code nothing holds carries the wrong tag:
    # "Hereward Treloar [[H1]]" for the man coded A (7B run 17, T0).
    known_codes = {str(c).upper() for c in code_to_name}

    def _code_kind(c: str) -> str:
        c = c.upper()
        return "person" if re.fullmatch(r"[A-Z]{1,3}", c) else c[:1]

    def _retag(m: re.Match[str], _code: str) -> str:
        tag = m.group(2).upper()
        # The tag's own name ends here ("The Mira [[L2]]", a boat named for Mira;
        # "Outside Cyberforge Landing [[L3]]" holding the town's name): the tag is right.
        # Not when the written name is the longer one: "Outside Cyberforge Landing [[L1]]"
        # names the road, and the town's code inside it is the wrong tag.
        own = str(code_to_name.get(tag) or code_to_name.get(tag.lower()) or "").strip()
        if (own and len(own) >= len(m.group(1))
                and re.search(rf"{re.escape(own)}\s*$", m.string[: m.end(1)], re.IGNORECASE)):
            return m.group(0)
        # A code of another kind on a known name is the wrong tag too: a person
        # linked with a place code, "Jonah [[L1]]" (Hermes 3 8B, cc87dd29 T14),
        # or a place with a person's code. The name keeps its own code.
        # Another place's code on a known place's name is wrong as well: the
        # expand pass wrote "Cyberforge Landing [[L3]]" (the town's name, the
        # road's code), the code was kept, the name was tagged [[L1]] beside it
        # and [[L3]] was then given its own name: "Cyberforge Landing [[L1]]
        # Outside Cyberforge Landing [[L3]]" (Stell's play1 T4, row 176). The
        # written name keeps its own code; one reference, never two.
        if tag in known_codes and _code_kind(tag) == _code_kind(_code) and _code_kind(tag) != "L":
            return m.group(0)
        if tag in known_codes and tag != _code.upper():
            from app import turn_ledger

            decision = "wrong_place_code" if _code_kind(tag) == _code_kind(_code) else "wrong_kind_code"
            turn_ledger.note("prose", decision, name=m.group(1), code=tag, now=_code)
        return f"{m.group(1)} [[{_code}]]"

    for name_l, code in ordered_names:
        out = re.sub(
            rf"(?<!\[\[)\b({re.escape(name_l)})\s*\[\[([A-Z]{{1,3}}\d{{0,3}})\]\]",
            lambda m, _code=code: _retag(m, _code),
            out,
            flags=re.IGNORECASE,
        )
    for name_l, code in ordered_names:
        pattern = re.compile(
            rf"(?<!\[\[)\b({re.escape(name_l)})\b(\s*\[\[{re.escape(code)}\]\])?",
            flags=re.IGNORECASE,
        )

        def _repl(m: re.Match[str], _code: str = code) -> str:
            if m.group(2):
                return _hold(m.group(0))
            # "Philippa Kemp's General Store" is the name of a place the
            # engine does not hold; a tag inside it read "Philippa Kemp
            # [[A]]'s General Store" (Saltmarrow #109). A known place of that
            # name was held whole above, longest first.
            if re.match(r"['’]s\s+[A-Z][a-z]", m.string[m.end():]):
                return _hold(m.group(1))
            # A plural possessive: "back to the Flats' surface" read "The Flats
            # [[L2]]' surface" (7B run 34, T2). "Aria [[A]]'s story" keeps its
            # code (#15); a lone apostrophe after a code reads broken.
            if re.match(r"['’](?!s\b)\s*[a-z]", m.string[m.end():]):
                return _hold(m.group(1))
            # "the Badger at Saltmarrow" is an inn's name that ends in the
            # town's; a town code there read as the inn's (7B run 6, T0).
            if re.fullmatch(r"L\d+", _code) and _PLACE_NAME_TAIL_RE.search(m.string[: m.start()]):
                return _hold(m.group(1))
            # "The Saltmarrow Stables" starts with the town's name; a town code
            # there read "The Saltmarrow [[L1]] Stables" (7B run 11, T0). A
            # known longer name was held whole above, longest first.
            if re.fullmatch(r"L\d+", _code) and re.match(
                r"\s+(?:Stables?|Inn|Tavern|Forge|Smithy|Market|Square|Harbou?r|Docks?|Yard|Hall|House|Gate|Road|"
                r"Street|Lane|Mill|Bakery|Chandlery|Store|Shop|Wharf|Quay|Church|Chapel|Temple|Keep|Tower|Bridge)\b",
                m.string[m.end():],
            ):
                return _hold(m.group(1))
            # Any capitalised word after a place's name continues a longer name
            # ("The Harbour Reeve's desk" read "The Harbour [[L3]] Reeve's",
            # 8B run 152e, T4), and a person or part noun makes it a compound
            # ("the dock hand" read "The Dock [[L2]] hand", T7).
            if re.fullmatch(r"L\d+", _code) and re.match(
                r"\s+(?:(?-i:[A-Z][a-z])|(?:hand|hands|worker|workers|master|masters|keeper|keepers|rat|rats|boy|boys|"
                r"man|men|folk|side|ward|wards|hound|hounds|crew|crews|watch|guard|guards|boss|front|road|gate)\b)",
                m.string[m.end():],
            ):
                return _hold(m.group(1))
            # An item code is the player's thing: "She wears a patched tunic
            # [[I2]], the same as yours" linked her tunic to the player's (8B
            # run 4, T0). Another's (his/her/their/a/an X) gets no code.
            if re.fullmatch(r"I\d+", _code) and re.search(
                r"(?:\b(?:(?i:his|her|their|its|another|someone's)|[A-Z][a-z]+['’]s)\s+(?:[\w'’-]+\s+){0,2}"
                r"|\b(?:he|she|they|[A-Z][a-z]+)\s+(?:\w+ly\s+)?(?:wears|wore|holds|held|carries|carried|has|clutches|grips|"
                r"sells|offers)\s+(?:a|an|the)\s+(?:[\w'’-]+\s+){0,2}"
                # Worn by someone else: "a woman in a patched tunic [[I2]]" (8B run 36, T0).
                r"|\b(?:in|wearing|dressed\s+in|clad\s+in|wrapped\s+in)\s+(?:a|an)\s+(?:[\w'’-]+\s+){0,2})$",
                m.string[: m.start()],
            ):
                return _hold(m.group(1))
            return _hold(f"{m.group(1)} [[{_code}]]")

        out = pattern.sub(_repl, out)
    out = re.sub(r"\x00(\d+)\x00", lambda m: held[int(m.group(1))], out)
    # Collapse accidental "Name [[L1]] [[L1]]"
    out = re.sub(r"(\[\[(?:[A-Z]{1,3}|L\d+|I\d+|E\d+)\]\])(?:\s+\1)+", r"\1", out, flags=re.I)
    return out


_LABEL_GLUE_WORDS = frozenset({
    "a", "an", "the", "and", "but", "or", "then", "so", "as", "at", "in", "on", "to",
    "of", "for", "with", "from", "by", "into", "toward", "towards", "near", "past",
    "you", "your", "he", "she", "they", "it", "his", "her", "their", "its", "him", "them",
    "this", "that", "these", "those", "there", "here", "when", "while", "after", "before",
    "i", "we", "my", "our",
})
_LABEL_DETERMINERS = frozenset({
    "the", "a", "an", "this", "that", "your", "his", "her", "their", "its", "my", "our",
})


def _code_follows_other_label(before: str, name: str, *, is_person: bool = False) -> str:
    """
    What the words right before a [[code]] are: "" when they are not a label
    (glue, a verb, nothing), "partial" when they share a word with the
    entity's name ("the boots [[I1]]"), "other" when they name something else
    ("Inkwell Inn [[I1]]", "the inn [[I1]]").

    A role in front of a person's code ("the baker [[A]]") is not "other":
    expanding it reads "the baker Aria", which is right.
    """
    tail = re.sub(r"[\s,]+$", "", before or "")
    words = re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", tail[-80:])
    if not words or not re.search(r"[A-Za-z'\u2019-]$", tail):
        return ""
    name_words = {w.lower() for w in re.findall(r"[A-Za-z][A-Za-z'\u2019-]*", name)}
    # Title-case run directly before the code: a proper name.
    run: list[str] = []
    for word in reversed(words):
        if word[0].isupper() and word.lower() not in _LABEL_GLUE_WORDS:
            run.append(word)
            if len(run) >= 5:
                break
        else:
            break
    if run:
        if any(w.lower() in name_words for w in run):
            return "partial"
        return "other"
    # Lowercase noun after a determiner: "the inn", "a small cart".
    last = words[-1].lower()
    if last in _LABEL_GLUE_WORDS:
        return ""
    recent = [w.lower() for w in words[-4:-1]]
    if not any(w in _LABEL_DETERMINERS for w in recent):
        return ""
    if last in name_words or any(w in name_words for w in recent):
        return "partial"
    return "" if is_person else "other"


_UNNAMED_PERSON_BEFORE_RE = re.compile(
    r"\b(?:a|an|some|another)\s+(?:[\w'’-]+\s+){0,3}?"
    r"(?:woman|man|girl|boy|child|figure|shape|stranger|person|fellow|lad|lass|youth|crone|hag|elder|sailor|"
    r"fisher\w*|someone|somebody|voice|silhouette|form|hand|thief|cutpurse|runner|porter|labourer|laborer|"
    r"worker|traveller|traveler|beggar|guard|soldier|clerk|merchant|trader)\b"
    r"(?:\s+(?:in|with|at|by|from|of|wearing|carrying|holding)\s+[^.!?,;:\"“”\[]{0,60})?\s*$",
    re.IGNORECASE,
)


def _join_split_names(text: str, code_to_name: dict[str, str]) -> str:
    """
    "Linnet [[B]] Eastlake" is Linnet Eastlake (7B run 8, T0): a person tag
    inside a known full name split it. The tag goes after the whole name, as
    the code whose name it is.
    """
    for code, name in code_to_name.items():
        parts = str(name or "").split()
        if len(parts) < 2 or not re.fullmatch(r"[A-Z]{1,3}", str(code)):
            continue
        for cut in range(1, len(parts)):
            head = r"\s+".join(re.escape(p) for p in parts[:cut])
            tail = r"\s+".join(re.escape(p) for p in parts[cut:])
            pattern = rf"\b{head}\s*\[\[[A-Z]{{1,3}}\]\]\s+{tail}\b(?:\s*\[\[{re.escape(str(code))}\]\])?"
            text = re.sub(pattern, lambda _m, n=name, c=code: f"{n} [[{c}]]", text)
    return text


_APPOSITIVE_CODE_RE = re.compile(r",\s*\[\[([A-Z]{1,3}\d{0,3})\]\]\s*(,|(?=[.;:!?]))")


def _attach_appositive_codes(text: str, code_to_name: dict[str, str]) -> str:
    def fix(match: re.Match[str]) -> str:
        code = match.group(1).upper()
        name = code_to_name.get(code, "")
        before = text[max(0, match.start() - len(name) - 2): match.start()] if name else ""
        if name and re.search(rf"\b{re.escape(name)}\s*$", before, re.I):
            return f" [[{code}]]"
        return ""

    return _APPOSITIVE_CODE_RE.sub(fix, text)


def _repair_prose_entity_labels(text: str, code_to_name: dict[str, str]) -> str:
    """
    Fix common LLM naming holes:
    - bare [[A]] without a readable name -> Name [[A]]
    - known names without codes -> Name [[code]] (UI clickability)
    - blank subjects / possessives using ordered cast names

    Conservative: do NOT inject names before every mid-sentence stands/leans
    (that caused Name Name stands spam when a scenery label was cast as an NPC).
    """
    if not text or not isinstance(text, str):
        return text or ""
    code_to_name = {str(k).upper(): str(v).strip() for k, v in (code_to_name or {}).items() if str(v or "").strip()}

    repaired = _strip_leaked_entity_html(text)
    # A name written as a link, "[[Bertram Yates]]", is a name (7B Saltmarrow
    # T0): left bracketed it shipped as markup, and the person was seeded under
    # another name. A race or fact code ("a [[R1]] human") is not prose.
    repaired = re.sub(r"\s*\[\[(?:R|F)\d+\]\]", "", repaired)
    # An engine handle, "[[Cbandit_1]]" (a kind letter and a slug, copied from the "@Cbandit_1" of the resolved
    # references), is no name: it goes, never unwrapped below into "Cbandit_1A bandit" (Stell's play1 T7, row 184).
    handles = _BRACKETED_HANDLE_RE.findall(repaired)
    if handles:
        repaired = _BRACKETED_HANDLE_RE.sub("", repaired)
        from app import turn_ledger

        turn_ledger.note("prose", "engine_handle_dropped", handles=handles[:6])
    repaired = re.sub(
        # "[[Quarrel and Sons]]" too: joined by and/of/the (7B run 16, T0).
        r"\[\[([A-Z][\w'’-]*(?:\s+(?:(?:and|of|the|at|in|on|by|&)\s+)?[A-Z][\w'’-]*)+|[A-Z][a-z][\w'’-]{2,})\]\]",
        lambda m: m.group(0) if REFERENCE_CODE_PATTERN.fullmatch(m.group(0))
        else ("" if re.search(rf"{re.escape(m.group(1))}\s*$", m.string[: m.start()]) else m.group(1)),
        repaired,
    )
    # A code set off by commas after a name, "Saltmarrow, [[L1]], is a ghost
    # town", is that name's tag; expanded on its own it read "Saltmarrow [[L1]],
    # Saltmarrow [[L1]], is" (7B runs 10-11, T0). After words naming something
    # else ("The Saltmarrow Stables, [[L1]], stands") the stray tag goes.
    repaired = _attach_appositive_codes(repaired, code_to_name)
    # Names known to the world but written without codes (opening often does this)
    repaired = _inject_entity_codes_for_known_names(repaired, code_to_name)

    def expand_code(match: re.Match[str]) -> str:
        full = match.group(0)
        code = match.group(1).upper()
        name = code_to_name.get(code, "")
        if not name:
            return full
        start = match.start()
        window = repaired[max(0, start - (len(name) + 8)) : start]
        if re.search(rf"{re.escape(name)}\s*$", window, flags=re.IGNORECASE):
            return full
        # The name with another tag inside it is still the name (playtest #40).
        wide = REFERENCE_CODE_PATTERN.sub("", repaired[max(0, start - (len(name) + 48)) : start])
        if re.search(rf"{re.escape(name)}\s*$", re.sub(r"\s+", " ", wide), flags=re.IGNORECASE):
            return full
        # "a woman in a fish-scaled apron [[O]] comes in": the prose describes
        # someone it has not named, and the name the record holds was never
        # said. Writing it in read "a woman in a fish-scaled apron Ursula comes
        # in" (Saltmarrow #109, T77/T87). The description stays; the tag goes.
        if re.fullmatch(r"[A-Z]{1,3}", code) and _UNNAMED_PERSON_BEFORE_RE.search(repaired[max(0, start - 90) : start]):
            return ""
        label = _code_follows_other_label(repaired[:start], name, is_person=bool(re.fullmatch(r"[A-Z]{1,3}", code)))
        if label == "other":
            # The code sits on words naming something else -- an item code on a
            # place the writer invented came out as "Inkwell Inn Well-Worn
            # Boots" (playtest #3). Keep the words, drop the tag.
            return ""
        if label == "partial":
            return full
        return f"{name} [[{code}]]"

    repaired = REFERENCE_CODE_PATTERN.sub(expand_code, repaired)
    # A code nothing holds, right after a known name's own tag, is noise:
    # "Dunstan Upcott [[A]] [[D1]]" (7B run 16, T0).
    repaired = re.sub(
        r"(\[\[[A-Z]{1,3}\d{0,3}\]\])\s*\[\[([A-Z]{1,3}\d{0,3})\]\]",
        lambda m: m.group(0) if m.group(2).upper() in code_to_name else m.group(1),
        repaired,
    )
    repaired = _join_split_names(repaired, code_to_name)

    npc_names = [
        code_to_name[c]
        for c in sorted(code_to_name.keys(), key=lambda x: (len(x), x))
        if re.fullmatch(r"[A-Z]{1,3}", c)
    ]
    ordered: list[str] = []
    for m in REFERENCE_CODE_PATTERN.finditer(repaired):
        n = code_to_name.get(m.group(1).upper(), "")
        if n and n not in ordered:
            ordered.append(n)
    for n in npc_names:
        if n not in ordered:
            ordered.append(n)

    name_i = 0

    def next_name() -> str:
        nonlocal name_i
        if name_i >= len(ordered):
            return ordered[0] if ordered else ""
        n = ordered[name_i]
        name_i += 1
        return n

    # A hole is a sentence the name fell out of: "— leans against", ". nods at
    # you", always a lowercase verb. A capital is a real sentence: an order
    # ("Turn and wedge."), a quoted line ("Ask her."), or "H. says" after an
    # initial; filling those wrote "Tam Kemp [[H]] Turn and wedge" and turned
    # "H. says" into another person's name (Saltmarrow run, playtest #107).
    spoken = [s.span() for s in re.finditer(r'"[^"]*"|“[^”]*”', repaired)]

    def fill_subject(match: re.Match[str]) -> str:
        prefix = match.group(1) or ""
        verb = match.group(2)
        if any(start <= match.start(2) < end for start, end in spoken):
            return match.group(0)
        # "H. says": the full stop ends an initial, not a sentence.
        if re.search(r"(?:^|[\s(])[A-Z]\.\s*$", repaired[: match.start(2)]):
            return match.group(0)
        n = next_name()
        if not n:
            return match.group(0)
        if prefix.endswith("—") or prefix.endswith("–") or prefix.endswith("-"):
            return f"{prefix} {n} {verb}"
        return f"{prefix}{n} {verb}"

    repaired = re.sub(
        # A dash only opens a hole at the start of a sentence or line: inside a
        # sentence it is an aside, and "worth a coin—are there" became "worth a
        # coin— Salvage Guild Hall [[L2]] are there" (8B run 6, T2).
        r"((?:(?<=^)|(?<=\n)|(?<=[.!?:]\s)|(?<=[.!?:]))\s*[—–]\s*|(?<=[.!?]\s)|^\s*)"
        r"(is|was|are|were|leans?|stands?|flicks?|watches?|glances?|smirks?|"
        r"grunts?|nods?|shakes?|steps?|moves?|turns?|says?|asks?|whispers?|"
        r"crosses|parts?|twitches?|darts?)\b",
        fill_subject,
        repaired,
        flags=re.MULTILINE,
    )

    def fill_possessive(match: re.Match[str]) -> str:
        prefix = match.group(1) or ""
        n = next_name()
        if not n:
            return match.group(0)
        return f"{prefix}{n}'s"

    repaired = re.sub(
        r"([—–,\(]|(?<=\s\s)|^)(?:\s*)'s\b",
        fill_possessive,
        repaired,
        flags=re.MULTILINE,
    )
    repaired = _collapse_repeated_entity_names(repaired, ordered + list(code_to_name.values()))
    repaired = re.sub(r"[ \t]{2,}", " ", repaired)
    repaired = re.sub(r" +([,.;:!?])", r"\1", repaired)
    return repaired

def _repair_bare_code_possessives(
    text: str,
    *,
    code_map: dict[str, str] | None = None,
    item_codes: set[str] | None = None,
    place_codes: set[str] | None = None,
) -> str:
    """
    Models often dump bare codes as people: \"L1's allies or I1's rebels\".
    Expand place codes to names; never treat item codes as faction agents.
    """
    out = text or ""
    if not out:
        return out
    cmap = {str(k).upper(): str(v).strip() for k, v in (code_map or {}).items() if str(v or "").strip()}
    items = {str(c).upper() for c in (item_codes or set())}
    places = {str(c).upper() for c in (place_codes or set())}
    group_noun = (
        r"allies|rebels|men|women|crew|gang|forces|soldiers|band|faction|enemies|"
        r"friends|followers|people|side|sides|camp|company|party"
    )

    def repl(m: re.Match[str]) -> str:
        code = m.group(1).upper()
        group = m.group(2)
        # Item code used as faction head → drop code, keep group
        if code in items or re.fullmatch(r"I\d+", code):
            return f"the {group}"
        name = cmap.get(code, "")
        if name:
            # Places may keep a light possessive when they are locales
            if code in places or re.fullmatch(r"L\d+", code):
                return f"{name}'s {group}"
            # NPC codes: proper Name's group
            if re.fullmatch(r"[A-Z]{1,3}", code):
                return f"{name}'s {group}"
            return f"{name}'s {group}"
        # Unknown L# → soft place phrase
        if re.fullmatch(r"L\d+", code):
            return f"the inn's {group}" if group else m.group(0)
        if re.fullmatch(r"I\d+", code):
            return f"the {group}"
        return m.group(0)

    out = re.sub(
        rf"\b([A-Z]{{1,3}}|L\d+|I\d+|E\d+)(?:'s|’s)\s+({group_noun})\b",
        repl,
        out,
        flags=re.I,
    )
    # Bare place/item codes used as subjects (not inside [[ ]]) — expand or neutralize
    def bare_place_item(m: re.Match[str]) -> str:
        code = m.group(1).upper()
        start = m.start()
        window = out[max(0, start - 2) : start + len(m.group(0)) + 2]
        if "[[" in window or "]]" in window:
            return m.group(0)
        name = cmap.get(code, "")
        if re.fullmatch(r"L\d+", code):
            return f"{name} [[{code}]]" if name else m.group(0)
        if re.fullmatch(r"I\d+", code):
            return name if name else "a worn item"
        return m.group(0)

    out = re.sub(r"(?<!\[\[)\b(L\d+|I\d+)\b(?!\]\])", bare_place_item, out)
    return out


# Capitals that are words, not codes. NPC codes run A..Z, AA..AZ, so the 34th
# person is AH and the 379th is NO; a shouted "AH!" or a king's "IV" must not
# turn into that person's name.
_BARE_CODE_WORDS = frozenset({
    "AH", "AW", "AY", "EH", "HA", "HM", "OH", "OI", "OK", "OW", "UH", "UM", "YO", "SH", "ER",
    "AM", "AN", "AS", "AT", "BE", "BY", "DO", "GO", "HE", "IF", "IN", "IS", "IT", "ME", "MY",
    "NO", "OF", "ON", "OR", "SO", "TO", "UP", "US", "WE", "YE",
    "II", "III", "IV", "VI", "VII", "IX", "XI", "XII", "XIV", "XV", "XVI", "XIX", "XX", "XXI",
    "ALL", "AND", "ARE", "BUT", "CAN", "FOR", "GET", "HER", "HEY", "HIM", "HIS", "HOW", "NOT",
    "NOW", "OFF", "OUT", "RUN", "SHE", "THE", "TOO", "WAY", "WHO", "WHY", "YES", "YOU",
})


def _repair_bare_entity_codes(
    text: str,
    *,
    code_map: dict[str, str] | None = None,
    referenced_codes: set[str] | None = None,
) -> str:
    """
    Bare multi-letter NPC codes outside [[ ]] are not prose.

    Reported from play (issue #9): "The baker at CAR certainly knows his craft."
    CAR was a misread of the mention "@Caria", handed to the paragraph writer as
    a cast code, and the writer used it as a word. A code the engine knows is
    rendered as "Name [[CODE]]"; a code this turn referenced that names nothing
    is removed, together with the preposition that introduced it. Single-letter
    codes are left alone: "A" and "I" are English words.
    """
    out = text or ""
    if not out:
        return out
    cmap = {
        str(k).upper(): str(v).strip()
        for k, v in (code_map or {}).items()
        if str(v or "").strip() and str(v).strip().upper() != str(k).upper()
    }
    known = {c for c in cmap if re.fullmatch(r"[A-Z]{2,3}", c) and c not in _BARE_CODE_WORDS}
    dangling = {
        str(c).upper() for c in (referenced_codes or set())
        if re.fullmatch(r"[A-Z]{2,3}", str(c).upper()) and str(c).upper() not in cmap
    }
    if not known and not dangling:
        return out
    bare = r"(?<!\[\[)(?<![\w@#!&])\b({codes})\b(?!\]\])(?!\s*\[\[)"
    if dangling:
        alt = "|".join(re.escape(c) for c in sorted(dangling, key=len, reverse=True))
        out = re.sub(
            r"\s*\b(?:at|in|from|of|to|near|by|with|for)\s+" + bare.format(codes=alt),
            "",
            out,
        )
        source = out

        def drop(m: re.Match[str]) -> str:
            # As a sentence subject the code stands for a person; keep one.
            if re.search(r"(?:^|[.!?\"\u201c]\s*)$", source[: m.start()]):
                return "Someone"
            return ""

        out = re.sub(bare.format(codes=alt), drop, source)
    if known:
        alt = "|".join(re.escape(c) for c in sorted(known, key=len, reverse=True))

        spoken = [s.span() for s in re.finditer(r'"[^"]*"|\u201c[^\u201d]*\u201d', out)]

        def named(m: re.Match[str]) -> str:
            code = m.group(1)
            name = cmap[code]
            # Capitals inside a spoken line are shouting, not a code.
            if any(start < m.start() < end for start, end in spoken):
                return code
            before = out[max(0, m.start() - len(name) - 2): m.start()]
            if re.search(rf"{re.escape(name)}\s*$", before, flags=re.I):
                return f"[[{code}]]"
            return f"{name} [[{code}]]"

        out = re.sub(bare.format(codes=alt), named, out)
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r" +([,.;:!?])", r"\1", out)
    return out


def _repair_gear_as_agent_prose(text: str, *, inventory_names: list[str] | None = None) -> str:
    """
    Fix classic 8B failures where wardrobe / gear is treated as a person or faction:
      "travel-stained coat's rebels" → "the rebels"
      "worn tool satchel's allies" → "the allies"
    Also rejoin split weapons: "cross, bow" / "cross bow" → "crossbow".
    """
    out = text or ""
    if not out:
        return out

    # Split compound weapons (common "cross, bow" → "crossbow")
    out = re.sub(r"\bcross\s*[,/]\s*bow\b", "crossbow", out, flags=re.I)
    out = re.sub(r"\bcross\s+bow\b", "crossbow", out, flags=re.I)
    out = re.sub(r"\bhilt of a\s+cross\b(?!\s*bow)", "hilt of a crossbow", out, flags=re.I)

    gear_head = (
        r"coat|cloaks?|jackets?|robes?|tunics?|vests?|shirts?|boots?|shoes?|gloves?|"
        r"hats?|hoods?|satchels?|bags?|packs?|pouches?|belts?|scabbards?|sheaths?|"
        r"swords?|daggers?|blades?|bows?|crossbows?|armor|armour|helms?|helmets?|"
        r"shields?|staves|staffs?|wands?|tankards?|mugs?|scrolls?|maps?"
    )
    group_noun = (
        r"allies|rebels|men|women|crew|gang|forces|soldiers|band|faction|enemies|"
        r"friends|followers|people|side|sides|camp|company|party"
    )
    # Multi-word gear phrase ending in a gear head noun, possessive + group
    # e.g. "travel-stained coat's rebels", "the frayed cloak's men"
    out = re.sub(
        rf"\b(?:the\s+|a\s+|an\s+)?"
        rf"(?:[\w\-]+[\s\-]+){{0,3}}(?:{gear_head})"
        rf"(?:'s|’s)\s+({group_noun})\b",
        r"the \1",
        out,
        flags=re.I,
    )
    # Bare "coat's rebels" without modifiers
    out = re.sub(
        rf"\b(?:{gear_head})(?:'s|’s)\s+({group_noun})\b",
        r"the \1",
        out,
        flags=re.I,
    )

    # Inventory item names used as agents: "Rusty Knife says" / "Rusty Knife's voice"
    for iname in sorted({str(n).strip() for n in (inventory_names or []) if str(n or "").strip()}, key=len, reverse=True):
        if len(iname) < 4:
            continue
        # Only rewrite when the item name looks like gear, not a proper person-like title
        try:
            from app.world import is_plausible_person_name

            if is_plausible_person_name(iname) and not re.search(
                r"\b(coat|cloak|boots?|satchel|sword|dagger|knife|bow)\b", iname, re.I
            ):
                continue
        except Exception:
            pass
        # Possessive group / voice / hand as if person
        out = re.sub(
            rf"(?<![\w]){re.escape(iname)}(?:'s|’s)\s+({group_noun}|voice|hand|eyes?|gaze|boot|bootheel)\b",
            lambda m, _n=iname: (
                f"the {m.group(1)}"
                if re.fullmatch(group_noun, m.group(1), flags=re.I)
                else f"its {m.group(1)}"
            ),
            out,
            flags=re.I,
        )
        # Agent verbs on pure gear names
        out = re.sub(
            rf"(?<![\w]){re.escape(iname)}(?=\s+(?:stands?|leans?|says?|asks?|watches?|glances?|"
            rf"smirks?|grunts?|nods?|whispers?|shouts?)\b)",
            "Someone",
            out,
            flags=re.I,
        )

    # "Choose your side—X's allies or Y's rebels" with gear already cleaned → tidy double "the"
    out = re.sub(r"\bthe\s+the\b", "the", out, flags=re.I)
    out = re.sub(r"[ \t]{2,}", " ", out)
    return out


def _entity_code_role_map(context: dict[str, Any] | None, turn: dict[str, Any] | None = None) -> dict[str, str]:
    """NPC code -> stored role, from the world and this turn's new people."""
    out: dict[str, str] = {}

    def add(npc: Any) -> None:
        if not isinstance(npc, dict):
            return
        code = str(npc.get("code") or "").strip().upper()
        role = str(npc.get("role") or "").strip()
        if re.fullmatch(r"[A-Z]{1,3}", code) and role and role.lower() not in {"local", "unknown"}:
            out.setdefault(code, role)

    ctx = context if isinstance(context, dict) else {}
    for loc in ctx.get("locations") or []:
        if isinstance(loc, dict):
            for npc in loc.get("npcs") or []:
                add(npc)
    for npc in ctx.get("npcs") or []:
        add(npc)
    for npc in (turn or {}).get("npcs") or [] if isinstance(turn, dict) else []:
        add(npc)
    return out


# "a cartter [[C]]" / "a cartter Hearthbin [[C]]": an article and a job word
# standing in front of a person's tag. Lower-case words only, so a name or a
# title is never read as the job.
_ROLE_BEFORE_TAG_RE = re.compile(
    r"\b(?P<art>[Aa]n?|[Tt]he)\s+(?P<desc>[a-z][a-z'-]*(?:\s+[a-z][a-z'-]*)?)\s+"
    r"(?:(?P<name>[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?)\s+)?\[\[(?P<code>[A-Z]{1,3})\]\]"
)
# "Hearthbin [[C]], the carter," -- read, not rewritten: an appositive can be
# any description, so a different one is only reported.
_ROLE_AFTER_TAG_RE = re.compile(
    r"\[\[(?P<code>[A-Z]{1,3})\]\],\s+(?:the|a|an)\s+(?P<desc>[a-z][a-z'-]*(?:\s+[a-z][a-z'-]*){0,2})\s*[,.]"
)


def _same_job(desc: str, role: str) -> bool:
    d, r = desc.lower().strip(), role.lower().strip()
    return bool(d and r) and (r in d or d in r)


# Review of playtest #16: the article-and-words pattern also matches "a nod to
# Aria [[A]]", "the loaf to Aria [[A]]" and "a smiling Aria [[A]]", and the
# rewrite turned them into "a baker Aria [[A]]". Only words shaped like a job
# are a job: a trade suffix or a known trade, with no preposition among them.
_NOT_JOB_DESC_WORDS = frozenset({
    "to", "for", "from", "with", "beside", "behind", "near", "by", "at", "on", "in", "into", "onto", "of",
    "toward", "towards", "past", "before", "after", "around", "about", "under", "over", "between", "among",
    "like", "than", "as", "and", "or", "but", "nor", "against", "beyond", "across", "upon", "without",
    "other", "another", "elder", "older", "younger", "former", "latter", "stranger", "eager", "sober",
    "clever", "bitter", "tender", "proper", "slender", "river", "corner", "danger", "anger", "silver",
})
_JOB_SUFFIX_RE = re.compile(r"(?:er|or|ist|man|woman|smith|keeper|keep|wright|monger|hand|maid|herd|ess)$")
_PLAIN_JOB_WORDS = frozenset({
    "merchant", "guard", "cook", "scout", "priest", "monk", "nun", "clerk", "page", "squire", "knight",
    "soldier", "mage", "scribe", "thief", "vendor", "smith", "tanner", "cooper", "mason", "groom",
    "steward", "bard", "physician", "apprentice", "servant", "courier", "envoy", "sentry", "beggar",
})


def _job_shaped(desc: str) -> bool:
    words = [w for w in re.findall(r"[a-z][a-z'-]*", str(desc or "").lower())]
    if not words or any(w in _NOT_JOB_DESC_WORDS for w in words):
        return False
    last = words[-1]
    if last.endswith(("ing", "ed", "ly")) and last not in _PLAIN_JOB_WORDS:
        return False
    if last in _PLAIN_JOB_WORDS or _JOB_SUFFIX_RE.search(last):
        return True
    try:
        from app.venues import workplace_kind_for_role

        return bool(workplace_kind_for_role(" ".join(words)))
    except Exception:
        return False


def _prefer_stored_roles(text: str, code_to_name: dict[str, str], code_to_role: dict[str, str]) -> str:
    """Put the stored job in front of a person's tag where the prose gave them another.

    Playtest #16: the depth retry wrote "a cartter [[C]]"; the engine had
    already filed C as Hearthbin the message runner, and the name repair made
    it "a cartter Hearthbin [[C]]". The record is the truth the next turn
    builds on, so the job in front of the tag becomes the stored one.
    """
    if not text or not code_to_role:
        return text or ""

    def fix(match: re.Match[str]) -> str:
        code = match.group("code")
        role = code_to_role.get(code, "")
        name = code_to_name.get(code, "")
        said = match.group("name") or ""
        if not role or not name or (said and said.lower() != name.lower()):
            return match.group(0)
        if _same_job(match.group("desc"), role) or not _job_shaped(match.group("desc")):
            return match.group(0)
        art = match.group("art")
        if art.lower() != "the":
            art = ("An" if art[0].isupper() else "an") if role[:1].lower() in "aeiou" else ("A" if art[0].isupper() else "a")
        return f"{art} {role} {name} [[{code}]]"

    return _ROLE_BEFORE_TAG_RE.sub(fix, text)


# "A net mender named Aria": a job, then a name given as an introduction.
_NAMED_INTRO_RE = re.compile(
    r"\b(?P<art>[Aa]n?|[Aa]nother)\s+(?P<desc>[a-z][a-z'-]*(?:\s+[a-z][a-z'-]*){0,2})\s+"
    r"(?P<verb>named|called)\s+(?P<name>[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)?)"
    r"(?:\s+\[\[(?P<code>[A-Z]{1,3})\]\])?"
)

_NOT_A_JOB_WORDS = frozenset({
    "man", "woman", "men", "women", "girl", "boy", "child", "kid", "lad", "lass", "person",
    "figure", "stranger", "local", "one", "someone", "fellow", "elder", "youth", "traveler",
    "traveller", "newcomer", "friend", "sister", "brother", "mother", "father", "daughter", "son",
})


def _drop_reused_names(
    text: str,
    code_to_name: dict[str, str],
    code_to_role: dict[str, str],
    new_roles: dict[str, str] | None = None,
) -> tuple[str, list[dict[str, str]]]:
    """Take a known person's name off an introduction of somebody else.

    Playtest #14: the opening filed Aria as the baker, and the same prose went
    on "A net mender named Aria weaves a new net". The record already says who
    Aria is, so a different job introduced under her name is a second person
    wearing it; the name comes off that introduction ("A net mender weaves")
    and the reuse is returned for the turn trace.

    ``new_roles`` holds this turn's new people by name: in game 2 that was the
    opening itself, where Aria had no code yet when the prose was repaired.
    """
    found: list[dict[str, str]] = []
    new_roles = {str(k).strip().lower(): str(v) for k, v in (new_roles or {}).items() if str(k).strip() and v}
    if not text or not (code_to_role or new_roles):
        return text or "", found
    by_name = {
        str(name).strip().lower(): code
        for code, name in code_to_name.items()
        if re.fullmatch(r"[A-Z]{1,3}", str(code)) and str(name or "").strip()
    }

    def fix(match: re.Match[str]) -> str:
        name = match.group("name")
        code = by_name.get(name.lower(), "")
        tagged = match.group("code")
        if (not code and name.lower() not in new_roles) or (tagged and tagged != code):
            return match.group(0)
        # "a woman named Aria" says nothing about a job; it may be her.
        if match.group("desc").split()[-1] in _NOT_A_JOB_WORDS or not _job_shaped(match.group("desc")):
            return match.group(0)
        role = code_to_role.get(code, "") if code else new_roles.get(name.lower(), "")
        if not role or _same_job(match.group("desc"), role):
            return match.group(0)
        found.append({"code": code, "name": name, "stored": role, "prose": match.group("desc")})
        return f"{match.group('art')} {match.group('desc')}"

    return _NAMED_INTRO_RE.sub(fix, text), found


def _role_mismatches(text: str, code_to_role: dict[str, str]) -> list[dict[str, str]]:
    """Appositive jobs that differ from the stored role, for the turn trace."""
    out: list[dict[str, str]] = []
    for match in _ROLE_AFTER_TAG_RE.finditer(str(text or "")):
        code = match.group("code")
        role = code_to_role.get(code, "")
        if role and not _same_job(match.group("desc"), role):
            out.append({"code": code, "stored": role, "prose": match.group("desc")})
    return out[:6]


def _coded_names_in_stored_case(text: str, code_map: dict[str, str]) -> str:
    """A known name written just before its own code takes the stored casing.

    7B run 9, T3: "The wind whips through the old tideside [[L3]]" for the
    place stored as "Old Tideside". Only the words right before the code, and
    only when they are that name in another case.
    """
    out = text or ""
    for code, name in (code_map or {}).items():
        name = str(name or "").strip()
        if not name or not re.fullmatch(r"[A-Z]{1,2}\d{0,3}", str(code or "")):
            continue
        pattern = re.compile(rf"(?<![\w]){re.escape(name)}(?=\s*\[\[{re.escape(str(code))}\]\])", re.IGNORECASE)
        out = pattern.sub(lambda m, _n=name: _n if m.group(0) != _n else m.group(0), out)
    return out


def _person_on_record(name: str, code_map: dict[str, str]) -> bool:
    """The name is a person's in the code map (a person's code: one to three capitals), in full or as one of its
    words written with its capital: "Efa" for Efa Knight."""
    want = str(name or "").strip()
    if not want or " " in want and not want.replace(" ", "").isalpha():
        return False
    for code, full in (code_map or {}).items():
        if not re.fullmatch(r"[A-Z]{1,3}", str(code or "")):
            continue
        full = str(full or "").strip()
        if not full:
            continue
        if want.lower() == full.lower() or (" " not in want and len(want) >= 2 and want in full.split()):
            return True
    return False


def _repair_entity_names_in_turn(result: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    """Deterministic name/code repair on narration after model output."""
    if not isinstance(result, dict):
        return result
    try:
        from app.world import invent_person_name, is_plausible_person_name, is_plausible_place_name, name_seed
    except Exception:
        invent_person_name = None  # type: ignore
        is_plausible_person_name = lambda n: bool(str(n or "").strip())  # type: ignore
        is_plausible_place_name = lambda n: bool(str(n or "").strip())  # type: ignore
        import hashlib as _hl
        # Still blake2b, not hash(): the fallback must stay reproducible too.
        name_seed = lambda *parts: int.from_bytes(  # type: ignore
            _hl.blake2b("|".join(str(p) for p in parts).encode("utf-8", "replace"), digest_size=8).digest(),
            "big",
        ) & 0x7FFFFFFFFFFFFFFF

    code_map = _entity_code_name_map(context, result)
    # The people on record before this turn (never the turn's own proposals, whose names are what is checked).
    record_map = _entity_code_name_map(context)
    # Bad → good renames so we can rewrite prose (e.g. "System pings a local job" → "Ashwalker")
    rename_pairs: list[tuple[str, str]] = []

    inv_names: list[str] = []
    if isinstance(context, dict):
        for it in context.get("inventory") or []:
            if isinstance(it, dict) and it.get("name"):
                inv_names.append(str(it.get("name")))
    for ch in result.get("inventory_changes") or []:
        if isinstance(ch, dict) and ch.get("name"):
            inv_names.append(str(ch.get("name")))

    # The people whose name the player does not know (census on; app/narrator_view.py). The narrator is handed them
    # as "a man (A)"; that handle written back is their reference, never a bad name to replace.
    try:
        from app.narrator_view import stranger_codes

        strangers = stranger_codes()
    except Exception:
        strangers = set()

    # Ensure draft NPCs always have a non-empty *plausible* person name.
    # Strip location/item codes (L1/I1) — those must never be people.
    cleaned_npcs: list[dict[str, Any]] = []
    for npc in result.get("npcs") or []:
        if not isinstance(npc, dict):
            continue
        npc = dict(npc)
        name = str(npc.get("name") or "").strip()
        code = str(npc.get("code") or "").strip().upper()
        handle = re.fullmatch(r"(?:(?:an?|the)\s+)?[A-Za-z][\w'’ -]*?\s*(?:\(([A-Z]{1,3})\)|\[\[([A-Z]{1,3})\]\])",
                              name) if strangers and name else None
        handle_code = (handle.group(1) or handle.group(2)) if handle else ""
        if handle_code in strangers and (not code or code == handle_code):
            # a-101 T1: NPC "a man (A)" was read as a non-person label, renamed to a drawn "Emery" and every "a man
            # (A)" in the prose became "Emery". It is the stranger A: the op refers to them, the prose keeps it.
            npc["code"] = handle_code
            npc["name"] = record_map.get(handle_code) or code_map.get(handle_code) or name
            try:
                from app import turn_ledger as _tl

                _tl.note("census", "handle_as_reference", code=handle_code, was=name[:60],
                         why="the op named a stranger by the handle the narrator was handed")
            except Exception:
                pass
            cleaned_npcs.append(npc)
            continue
        if strangers and code in strangers and name and not is_plausible_person_name(name):
            # Any other wording for a stranger the op carries by code ("the shopkeeper"): their own row, no rename.
            npc["name"] = record_map.get(code) or code_map.get(code) or name
            cleaned_npcs.append(npc)
            continue
        role = str(npc.get("role") or "").strip().lower()
        # Misfiled place rows (common 8B bug: place lands in npcs[])
        if re.fullmatch(r"L\d+|I\d+|E\d+", code) and (
            not name
            or role in {"location", "place", "locale", "site", "inn", "gate", "road"}
            or not is_plausible_person_name(name)
        ):
            continue
        if re.fullmatch(r"L\d+|I\d+|E\d+", code):
            code = ""
            npc["code"] = ""
        if re.fullmatch(r"L\d+|I\d+|E\d+", name, re.I):
            name = ""
        # A kind the prose shows ("the larger bandit") is no one's name to replace: it stays for
        # the kind settle and the numbered rows (unnamed.take_op_figures). Drawing a name here
        # filed "Randolph" beside the two bandits and wrote "The larger Randolph" into the
        # story (staged full10, skills T18).
        if name and not code and not is_plausible_person_name(name):
            try:
                from app import unnamed as _unnamed_kind

                if _unnamed_kind.op_kind(name, str(result.get("narration") or "")):
                    cleaned_npcs.append(npc)
                    continue
            except Exception:
                pass
        if name and not is_plausible_person_name(name) and _person_on_record(name, record_map):
            # A person's own name, or their given name, is a name whatever the pools hold: "Efa" (Efa Knight, a
            # census smith; three letters and in no example pool) was read as a code, swapped for a drawn "Nesta"
            # in the prose and "That's Nesta Knight to you" stood (census run 12, T1).
            cleaned_npcs.append(npc)
            continue
        if not name or not is_plausible_person_name(name):
            fallback = ""
            if code and code_map.get(code) and is_plausible_person_name(code_map[code]):
                fallback = code_map[code]
            elif invent_person_name is not None:
                # Unique against live NPCs and places: this repair named a carter
                # "Dockwick" in a world that also had a place called Dockwick.
                try:
                    from app.db import connect as _connect
                    from app.world import unique_person_name as _unique_person_name

                    with _connect().closing() as _conn:
                        fallback = _unique_person_name(_conn, name_seed(code, name, npc.get("role") or ""))
                except Exception:
                    fallback = invent_person_name(seed=name_seed(code, name, npc.get("role") or ""))
            else:
                fallback = f"Stranger {code}" if code and re.fullmatch(r"[A-Z]{1,3}", code) else "Stranger"
            if name and name != fallback:
                rename_pairs.append((name, fallback))
            npc["name"] = fallback
            if code and re.fullmatch(r"[A-Z]{1,3}", code):
                code_map[code] = fallback
        elif code and re.fullmatch(r"[A-Z]{1,3}", code):
            code_map.setdefault(code, name)
        cleaned_npcs.append(npc)
    result["npcs"] = cleaned_npcs

    # Locations: drop sentence-like toponyms (often copied from event titles).
    # Dropped, not renamed: renaming to "Nearby street" minted a place nobody
    # asked for and rewrote the prose's own name for it (Saltmarrow #33/#76).
    if isinstance(result.get("locations"), list):
        result["locations"] = [
            loc
            for loc in result["locations"]
            if not (isinstance(loc, dict) and str(loc.get("name") or "").strip()
                    and not is_plausible_place_name(str(loc.get("name") or "").strip()))
        ]

    # Inventory rows: never keep outfit-prompt garbage as if it were a person (names stay as items)
    for ch in result.get("inventory_changes") or []:
        if not isinstance(ch, dict):
            continue
        iname = str(ch.get("name") or "").strip()
        # Underscore prompt tags → spaces for display items
        if "_" in iname and " " not in iname and not iname.startswith("<"):
            cleaned = iname.replace("_", " ")
            if cleaned != iname:
                rename_pairs.append((iname, cleaned))
                ch["name"] = cleaned
                inv_names.append(cleaned)

    item_codes: set[str] = set()
    place_codes: set[str] = set()
    if isinstance(context, dict):
        for it in context.get("inventory") or []:
            if isinstance(it, dict) and it.get("code"):
                item_codes.add(str(it.get("code")).upper())
        cl = context.get("current_location") if isinstance(context.get("current_location"), dict) else {}
        if cl.get("code"):
            place_codes.add(str(cl.get("code")).upper())
        for loc in context.get("locations") or []:
            if isinstance(loc, dict) and loc.get("code"):
                place_codes.add(str(loc.get("code")).upper())
    for loc in result.get("locations") or []:
        if isinstance(loc, dict) and loc.get("code"):
            place_codes.add(str(loc.get("code")).upper())
    for ch in result.get("inventory_changes") or []:
        if isinstance(ch, dict) and ch.get("code"):
            item_codes.add(str(ch.get("code")).upper())
    # Always treat I# pattern as items even without map
    item_codes |= {c for c in code_map if re.fullmatch(r"I\d+", c)}
    # Codes this turn pointed at (player refs, planner targets). One that names
    # nothing must not survive into the prose as a word.
    referenced_codes: set[str] = set()
    if isinstance(context, dict):
        plan = context.get("turn_plan") if isinstance(context.get("turn_plan"), dict) else {}
        refs = plan.get("explicit_references") if isinstance(plan.get("explicit_references"), dict) else {}
        referenced_codes.update(str(c) for c in refs.get("all") or [])
        action = context.get("action_context") if isinstance(context.get("action_context"), dict) else {}
        referenced_codes.update(str(c) for c in action.get("hard_reference_codes") or [])
        targets = action.get("target_codes") if isinstance(action.get("target_codes"), dict) else {}
        referenced_codes.update(str(c) for c in targets.get("npcs") or [])

    code_roles = _entity_code_role_map(context, result)
    # This turn's new people have no code until apply_turn files them.
    new_roles = {
        str(npc.get("name") or "").strip(): str(npc.get("role") or "").strip()
        for npc in result.get("npcs") or []
        if isinstance(npc, dict)
        and not str(npc.get("code") or "").strip()
        and str(npc.get("name") or "").strip()
        and str(npc.get("role") or "").strip().lower() not in {"", "local", "unknown"}
    }
    name_reuses: list[dict[str, str]] = []
    # The repairs below write a person's name into the prose. Someone whose name the player does not know is never
    # named by them (Stell, 2026-12-15: the name comes out when the person gives it; app/narrator_view.py): "a woman
    # [[B]]" stays the narrator's words, a bare [[B]] stays a tag the page shows as what can be seen. With the census
    # off nobody is left out (``strangers`` above).
    prose_map = {c: n for c, n in code_map.items() if c not in strangers} if strangers else code_map

    def rewrite_names(text: str) -> str:
        out = text or ""
        out, reused = _drop_reused_names(out, code_map, code_roles, new_roles)
        name_reuses.extend(r for r in reused if r not in name_reuses)
        out = _prefer_stored_roles(out, prose_map, code_roles)
        out = _repair_bare_code_possessives(
            out,
            code_map=prose_map,
            item_codes=item_codes,
            place_codes=place_codes,
        )
        out = _repair_gear_as_agent_prose(out, inventory_names=inv_names)
        # Longest first so multi-word bad names replace cleanly
        for old, new in sorted(rename_pairs, key=lambda p: len(p[0]), reverse=True):
            if not old or old == new:
                continue
            if re.fullmatch(r"[a-z]+", old) and len(old) <= 4:
                # A short plain word ("but", "and") is a parse slip, not a label
                # the prose used for someone: the row is renamed, the prose is
                # left alone (factions stage T2: every "but" became "Wulfstan").
                continue
            # 1) Agent uses: "Name stands/leans/says..."
            out = re.sub(
                rf"(?<![\w]){re.escape(old)}(?=\s+(?:stands?|leans?|says?|asks?|watches?|"
                rf"glances?|smirks?|grunts?|nods?|shakes?|steps?|moves?|turns?|"
                rf"crosses|walks?|runs?|offers?|appears?)\b)",
                new,
                out,
                flags=re.IGNORECASE,
            )
            # 2) Possessive: Name's
            out = re.sub(
                rf"(?<![\w]){re.escape(old)}('s)\b",
                rf"{new}\1",
                out,
                flags=re.IGNORECASE,
            )
            # 3) Remaining bare mentions — skip determiner+object ("the X is your only view")
            #    so physical props keep reading as objects after a person rename.
            def _bare_repl(m: re.Match[str], _new: str = new) -> str:
                start = m.start()
                prev = out[max(0, start - 5) : start].lower()
                if re.search(r"\b(the|a|an)\s+$", prev):
                    return m.group(0)
                return _new

            out = re.sub(
                rf"(?<![\w]){re.escape(old)}(?=[\w]*'s|[^\w]|$)",
                _bare_repl,
                out,
                flags=re.IGNORECASE,
            )
        out = _repair_gear_as_agent_prose(out, inventory_names=inv_names)
        out = _repair_bare_code_possessives(
            out,
            code_map=prose_map,
            item_codes=item_codes,
            place_codes=place_codes,
        )
        out = _repair_bare_entity_codes(out, code_map=prose_map, referenced_codes=referenced_codes - strangers)
        out = _coded_names_in_stored_case(out, prose_map)
        return out

    # An unnamed figure the repair writes in (a bare "[[B]]" filled with its
    # record's name) is written as what it is, "the ghoul [[B]]": "Ghoul 2" is
    # the engine's label for the save and the UI, never story (app/unnamed.py).
    try:
        from app.unnamed import prose_view, story_names

        story = story_names(context, definite=True)
    except Exception:
        story, prose_view = {}, None  # type: ignore[assignment]

    def as_story(text: str) -> str:
        return prose_view(text, story) if story and prose_view else text

    segments = result.get("narration_segments")
    if isinstance(segments, list) and segments:
        new_segments: list[Any] = []
        for seg in segments:
            if isinstance(seg, dict):
                text = rewrite_names(str(seg.get("text") or ""))
                text = as_story(_repair_prose_entity_labels(text, prose_map))
                new_segments.append({**seg, "text": text})
            else:
                new_segments.append(seg)
        result["narration_segments"] = new_segments
        joined = "\n\n".join(
            str(s.get("text") or "") for s in new_segments if isinstance(s, dict)
        ).strip()
        if joined:
            result["narration"] = joined[:5600]
    elif result.get("narration"):
        text = rewrite_names(str(result.get("narration") or ""))
        result["narration"] = as_story(_repair_prose_entity_labels(text, prose_map))[:5600]

    if result.get("turn_summary"):
        text = rewrite_names(str(result.get("turn_summary") or ""))
        result["turn_summary"] = as_story(_repair_prose_entity_labels(text, prose_map))[:700]

    mismatches = _role_mismatches(str(result.get("narration") or ""), code_roles)
    if mismatches:
        result["role_mismatches"] = mismatches
    if name_reuses:
        result["name_reuses"] = name_reuses[:6]

    # Scene plan event labels can keep system-job wording; clean NPC-looking entries only
    plan = result.get("scene_plan") if isinstance(result.get("scene_plan"), dict) else None
    if plan and rename_pairs:
        for key in ("focus_points", "events", "notes"):
            items = plan.get(key)
            if not isinstance(items, list):
                continue
            for item in items:
                if isinstance(item, dict):
                    for field in ("summary", "title", "label", "text", "content"):
                        if item.get(field):
                            item[field] = rewrite_names(str(item.get(field)))
                elif isinstance(item, str):
                    pass

    self_check = result.get("self_check") if isinstance(result.get("self_check"), dict) else None
    if self_check is not None:
        corrections = self_check.setdefault("corrections_made", [])
        if isinstance(corrections, list):
            note = "Deterministic entity name/code repair applied to narration."
            if rename_pairs:
                note += " Replaced non-person labels: " + ", ".join(
                    f"{a!r}→{b!r}" for a, b in rename_pairs[:4]
                )
            # _normalize_turn runs on every handoff, so without this guard the
            # same sentence landed five times in one turn's self_check.
            if rename_pairs or not any(str(item).startswith(note) for item in corrections):
                corrections.append(note)
    return result


def _drop_repeated_sentences_in_turn(result: dict[str, Any]) -> dict[str, Any]:
    """
    Strike sentences the turn has already said.

    Reported from play: a caravanserai scene wrote four paragraphs, and the last
    two were built almost entirely out of sentences already used above them --
    the same potboy, the same merchant's scales, the same clause about Darien at
    the hearth, word for word.

    Runs on the assembled turn rather than inside the pipeline, because the
    pipeline is opt-in and this failure is not.
    """
    segments = result.get("narration_segments")
    if isinstance(segments, list) and segments:
        texts = [str(seg.get("text") or "") if isinstance(seg, dict) else "" for seg in segments]
        kept, dropped = drop_repeated_sentences(texts)
        if not dropped:
            return result
        new_segments = [
            {**seg, "text": kept[index]}
            for index, seg in enumerate(segments)
            if isinstance(seg, dict) and kept[index].strip()
        ]
        joined = "\n\n".join(str(seg.get("text") or "") for seg in new_segments).strip()
        if not joined:
            # Never trade a repetitive turn for no turn at all.
            return result
        result["narration_segments"] = new_segments
        result["narration"] = joined[:5600]
    else:
        text = str(result.get("narration") or "")
        if not text.strip():
            return result
        kept, dropped = drop_repeated_sentences(text.split("\n\n"))
        if not dropped:
            return result
        joined = "\n\n".join(part for part in kept if part.strip()).strip()
        if not joined:
            return result
        result["narration"] = joined[:5600]

    # A silent rejection is as bad as the repetition it replaced.
    self_check = result.get("self_check")
    if isinstance(self_check, dict):
        corrections = self_check.setdefault("corrections_made", [])
        if isinstance(corrections, list):
            corrections.append(
                f"Dropped {len(dropped)} sentence(s) already said earlier this turn."
            )
    return result


def _normalize_turn(result: dict[str, Any], context: dict[str, Any] | None = None) -> dict[str, Any]:
    result = _turn_payload(result)
    segments = _narration_segments_from_result(result)
    result["narration_segments"] = segments
    normalized_segments: list[dict[str, str]] = []
    for index, segment in enumerate(segments):
        if isinstance(segment, dict):
            text = _segment_text(segment)
            label = _segment_label(segment, "scene" if index == 0 else "result")
        else:
            text = _narration_value_text(segment)
            label = "scene" if index == 0 else "result"
        if text:
            # A verifier writing its JSON put the dialogue in single quotes
            # (7B run 35, T1), and every speech pass reads double ones.
            from app.turn_dsl import double_single_quoted_speech

            normalized_segments.append({"label": label[:40], "text": double_single_quoted_speech(text)})
    result["narration_segments"] = normalized_segments
    joined = "\n\n".join(segment["text"] for segment in normalized_segments).strip()
    if joined:
        result["narration"] = joined[:5600]
    else:
        raise LlmError(MISSING_NARRATION_MESSAGE)
    if "self_check" not in result:
        result["self_check"] = {
            "passed": False,
            "issues_found": ["Verifier did not return self_check."],
            "corrections_made": [],
            "reference_check": "unknown",
            "consistency_check": "unknown",
        }
    result.setdefault("index_updates", [])
    result.setdefault("turn_summary", "")
    # Always run name repair (uses draft npcs even without full context)
    result = _repair_entity_names_in_turn(result, context)
    # ...and always drop sentences the turn has already said. The pipeline has
    # its own repeat passes, but pipeline_enabled() is False unless the launcher
    # turns it on, so a player running the server directly had no repeat guard
    # at all. This one is deterministic and cheap, so it runs on every path.
    result = _drop_repeated_sentences_in_turn(result)
    return result


def _clean_scene_plan_for_handoff(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        text = _narration_value_text(value)
        return {"goal": _trim_text(text, 300), "focus_points": []} if text else {"goal": "", "focus_points": []}
    focus_points: list[dict[str, Any]] = []
    raw_focus_points = value.get("focus_points") or value.get("beats") or []
    if isinstance(raw_focus_points, dict):
        raw_focus_points = list(raw_focus_points.values())
    if isinstance(raw_focus_points, list):
        for point in raw_focus_points[:6]:
            if isinstance(point, dict):
                cleaned_point = {
                    "kind": _trim_text(str(point.get("kind") or point.get("type") or "scene"), 40),
                    "summary": _trim_text(str(point.get("summary") or point.get("text") or point.get("description") or ""), 320),
                    "event_worthy": bool(point.get("event_worthy")),
                    "persistence": _trim_text(str(point.get("persistence") or ""), 40),
                }
            else:
                cleaned_point = {
                    "kind": "scene",
                    "summary": _trim_text(str(point or ""), 320),
                    "event_worthy": False,
                    "persistence": "",
                }
            if cleaned_point["summary"]:
                focus_points.append(cleaned_point)
    return {
        "goal": _trim_text(str(value.get("goal") or value.get("summary") or ""), 360),
        "focus_points": focus_points,
    }


def _clean_narration_segments_for_handoff(value: Any) -> list[dict[str, str]]:
    segments = _coerce_segments(value)
    limit = HANDOFF_TURN_LIST_LIMITS["narration_segments"]
    if len(segments) > limit:
        # The DSL draft makes one segment per paragraph, so the cap used to drop
        # the ninth paragraph on: the closing beat of a long scene vanished with
        # no trace (Saltmarrow #110, T68/T69). The overflow joins the last kept
        # segment; the 5600-character ceiling below still bounds the whole.
        tail = [
            _segment_text(s) if isinstance(s, dict) else _narration_value_text(s) for s in segments[limit - 1 :]
        ]
        segments = list(segments[: limit - 1]) + [
            {"label": "paragraph", "text": "\n\n".join(str(t or "").strip() for t in tail if str(t or "").strip())}
        ]
    cleaned: list[dict[str, str]] = []
    for index, segment in enumerate(segments[:limit]):
        if isinstance(segment, dict):
            label = _segment_label(segment, "paragraph")
            text = _segment_text(segment)
        else:
            label = "paragraph"
            text = _narration_value_text(segment)
        text = re.sub(r"\n{3,}", "\n\n", str(text or "")).strip()
        if text:
            cleaned.append({"label": _trim_text(label or f"paragraph {index + 1}", 40), "text": _trim_text(text, 2800)})
    joined = "\n\n".join(segment["text"] for segment in cleaned).strip()
    if len(joined) > 5600:
        joined = _trim_text(joined, 5600)
        return [{"label": "paragraph", "text": joined}]
    return cleaned


def _clean_player_delta_for_handoff(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {}
    cleaned: dict[str, Any] = {}
    for key in HANDOFF_PLAYER_FIELDS:
        if key not in value:
            continue
        item = value.get(key)
        cleaned[key] = _trim_text(str(item), 260) if isinstance(item, str) else item
    return cleaned


def _clean_self_check_for_handoff(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        return {
            "passed": False,
            "issues_found": ["Cleanup stage received a non-object self_check."],
            "corrections_made": [],
            "reference_check": "unknown",
            "consistency_check": "unknown",
        }
    issues = value.get("issues_found") if isinstance(value.get("issues_found"), list) else []
    corrections = value.get("corrections_made") if isinstance(value.get("corrections_made"), list) else []
    return {
        "passed": bool(value.get("passed")),
        "issues_found": [_trim_text(str(item), 260) for item in issues[:8]],
        "corrections_made": [_trim_text(str(item), 260) for item in corrections[:8]],
        "reference_check": _trim_text(str(value.get("reference_check") or "unknown"), 500),
        "consistency_check": _trim_text(str(value.get("consistency_check") or "unknown"), 500),
    }


def _clean_turn_list_for_handoff(value: Any, limit: int) -> list[Any]:
    if not isinstance(value, list):
        return []
    cleaned: list[Any] = []
    for item in value[:limit]:
        if isinstance(item, dict):
            cleaned.append(_trim_strings(item, 520))
        elif isinstance(item, str):
            text = _trim_text(item, 520)
            if text:
                cleaned.append(text)
    return cleaned


def _keep_cleaned_turn_value(key: str, value: Any) -> bool:
    if key in {"scene_plan", "narration_segments", "narration", "player", "self_check", "turn_summary", "scene_focus"}:
        return True
    return key in TURN_SHAPE_KEYS and value not in (None, [], {})


def _clean_turn_for_handoff(turn: dict[str, Any], phase: str, trace: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    # Preserve pipeline debug meta across normalize/cleanup (not part of world schema).
    pipeline_meta = turn.get("_narration_pipeline") if isinstance(turn, dict) else None
    dsl_meta = turn.get("_dsl") if isinstance(turn, dict) else None
    normalized = _normalize_turn(turn)
    before_chars, before_tokens = _json_size(normalized)
    cleaned: dict[str, Any] = {}
    cleaned["scene_plan"] = _clean_scene_plan_for_handoff(normalized.get("scene_plan"))
    cleaned["narration_segments"] = _clean_narration_segments_for_handoff(normalized.get("narration_segments"))
    narration = "\n\n".join(segment["text"] for segment in cleaned["narration_segments"]).strip()
    cleaned["narration"] = narration or _trim_text(str(normalized.get("narration") or ""), 5600)
    cleaned["player"] = _clean_player_delta_for_handoff(normalized.get("player"))
    cleaned["self_check"] = _clean_self_check_for_handoff(normalized.get("self_check"))
    cleaned["turn_summary"] = _trim_text(str(normalized.get("turn_summary") or ""), 700)
    cleaned["scene_focus"] = _trim_text(str(normalized.get("scene_focus") or "filler"), 80)
    for key in TURN_SHAPE_ORDER:
        if key in cleaned or key not in normalized:
            continue
        if key in HANDOFF_TURN_LIST_LIMITS:
            cleaned[key] = _clean_turn_list_for_handoff(normalized.get(key), HANDOFF_TURN_LIST_LIMITS[key])
        else:
            cleaned[key] = _trim_strings(normalized.get(key), 520)
    cleaned = {key: value for key, value in cleaned.items() if _keep_cleaned_turn_value(key, value)}
    if pipeline_meta:
        cleaned["_narration_pipeline"] = pipeline_meta
    if isinstance(dsl_meta, dict) and dsl_meta:
        cleaned["_dsl"] = dsl_meta
    # The name repair's reports (playtest #14, #16): not world schema, but the
    # turn trace is where they are read. Without this the cleanup listed them
    # under removed_keys and the trace never showed a reuse.
    for key in ("name_reuses", "role_mismatches"):
        rows = turn.get(key) if isinstance(turn, dict) else None
        if isinstance(rows, list) and rows:
            cleaned[key] = [row for row in rows if isinstance(row, dict)][:6]
    after_chars, after_tokens = _json_size(cleaned)
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "handoff_turn_cleanup",
            "cleanup_agent": "deterministic_payload_steward",
            "before_chars": before_chars,
            "after_chars": after_chars,
            "before_estimated_tokens": before_tokens,
            "after_estimated_tokens": after_tokens,
            "removed_keys": sorted(key for key in normalized.keys() if key not in cleaned and not key.startswith("_")),
            "narration_chars": _narration_char_count(cleaned),
            "list_counts": {key: len(value) for key, value in cleaned.items() if isinstance(value, list)},
            "narration_pipeline_preserved": bool(pipeline_meta),
        },
    )
    return cleaned


def _prompt_draft(draft: dict[str, Any]) -> dict[str, Any]:
    """The draft as the verifier sees it: engine meta (underscore keys) stays home."""
    if not isinstance(draft, dict):
        return draft
    return {key: value for key, value in draft.items() if not str(key).startswith("_")}


def _merge_verified_with_draft_narration(verified: dict[str, Any], draft: dict[str, Any]) -> dict[str, Any]:
    """A legacy full-turn reply that carried no prose: its keys over the draft, draft narration kept."""
    merged = {**draft, **_turn_payload(verified)}
    merged["narration_segments"] = draft.get("narration_segments") or []
    merged["narration"] = draft.get("narration") or ""
    if not merged.get("turn_summary"):
        merged["turn_summary"] = draft.get("turn_summary") or ""
    return _normalize_turn(merged)


def _verdict_string_list(value: Any, limit: int = 8) -> list[str]:
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for item in value:
        if isinstance(item, dict):
            item = item.get("issue") or item.get("text") or item.get("summary") or json.dumps(item, ensure_ascii=True)
        text = _trim_text(str(item or ""), 260)
        if text:
            out.append(text)
        if len(out) >= limit:
            break
    return out


def _patch_prose_too_short(text: str, draft: dict[str, Any]) -> bool:
    """A patch that shrinks the scene to a fragment is no revision.

    A verifier's "revise" replaced a 709-character scene with "the hidden
    passage behind the tallest stacks, containing a rusted key" (70 chars), and
    the depth retry's expansion was then refused for adding the worker back, so
    the fragment shipped (8B run 150, T85). Under 300 characters and under
    two fifths of the draft's prose, the draft stays and the drop is noted.
    """
    draft_text = _narration_value_text(draft.get("narration")) or _narration_value_text(draft.get("narration_segments"))
    if not draft_text:
        return False
    # A draft that repeats itself is long in characters only: a short rewrite
    # of it is the revision, not a fragment.
    sentences = [s.strip().lower() for s in re.split(r"(?<=[.!?])\s+", draft_text) if s.strip()]
    if len(sentences) >= 4 and len(set(sentences)) * 2 <= len(sentences):
        return False
    short = len(text.strip()) < 300 and len(text.strip()) < 0.4 * len(draft_text.strip())
    if short:
        try:
            from app import turn_ledger

            turn_ledger.note("verify", "patch_prose_too_short_not_taken", patch_chars=len(text.strip()), draft_chars=len(draft_text.strip()))
        except Exception:
            pass
    return short


def _merge_verifier_verdict(
    verdict_object: dict[str, Any],
    draft: dict[str, Any],
    context: dict[str, Any] | None,
    trace: list[dict[str, Any]] | None = None,
    phase: str = "verify",
) -> dict[str, Any]:
    """
    Apply a verifier verdict to the draft.

    The verifier returns ``verdict`` (pass or revise), ``issues`` and a
    ``patch`` holding only the turn keys it replaces. Everything the patch
    does not name is kept from the draft, the draft narration included: prose
    is replaced only when the patch carries a non-empty ``narration`` or
    ``narration_segments``. ``self_check`` is written here from the verdict,
    so the verification memory and the UI see the same passed / issues_found /
    corrections_made shape a full-turn verifier produced.
    """
    verdict = str(verdict_object.get("verdict") or "").strip().lower()
    issues = _verdict_string_list(verdict_object.get("issues", verdict_object.get("issues_found")))
    corrections = _verdict_string_list(verdict_object.get("corrections", verdict_object.get("corrections_made")))
    patch = verdict_object.get("patch") if isinstance(verdict_object.get("patch"), dict) else {}
    # Turn keys set beside the verdict instead of inside patch are the patch too.
    stray = {key: value for key, value in verdict_object.items() if key in TURN_SHAPE_KEYS}
    patch = {**stray, **patch}
    merged = dict(draft)
    applied: list[str] = []
    ignored: list[str] = []
    kept_from_draft: list[dict[str, str]] = []
    narration_replaced = False
    # A reply its token cap cut off ends in a half-written value, and the prose
    # is the long one: a patch cut at "Emrys lifts his hat slightly, revealing"
    # replaced a 4,500-character draft with its first paragraph and the answer
    # to the player was lost (8B run 86, T3). The draft's prose stays.
    cut_by_cap = bool(verdict_object.get("_cut_by_cap"))
    for key, value in patch.items():
        if key not in TURN_SHAPE_KEYS or key == "self_check":
            ignored.append(key)
            continue
        if cut_by_cap and key in {"narration", "narration_segments"}:
            ignored.append(key)
            from app import turn_ledger

            turn_ledger.note("verify", "cut_patch_prose_not_taken", key=key)
            continue
        if key == "narration":
            text = _narration_value_text(value)
            if not text:
                ignored.append(key)
                continue
            if _patch_prose_too_short(text, draft):
                ignored.append(key)
                continue
            merged["narration"] = text
            merged["narration_segments"] = [{"label": "scene", "text": text}]
            narration_replaced = True
        elif key == "narration_segments":
            segments = _coerce_segments(value)
            if not segments or not _narration_value_text(segments):
                ignored.append(key)
                continue
            if _patch_prose_too_short(_narration_value_text(segments), draft):
                ignored.append(key)
                continue
            merged["narration_segments"] = segments
            merged.pop("narration", None)
            narration_replaced = True
        else:
            merged[key] = _keep_prose_backed_entries(value, draft.get(key), draft, kept_from_draft, key)
        applied.append(key)
    if verdict in VERIFY_VERDICT_PASS:
        passed = True
        reference = "Model verifier verdict: pass."
    elif verdict in VERIFY_VERDICT_REVISE:
        passed = bool(applied)
        reference = f"Model verifier verdict: revise; patched {', '.join(applied) if applied else 'nothing'}."
    else:
        passed = False
        reference = f"Model verifier returned an unrecognized verdict ({verdict or 'empty'})."
        issues = [*issues, "Verifier verdict was not pass or revise."]
    if passed and not applied:
        consistency = "Draft accepted as written."
    elif passed:
        consistency = "Draft consistent after the verifier patch."
    else:
        consistency = "Verifier found issues the patch did not resolve."
    merged["self_check"] = {
        "passed": passed,
        "issues_found": issues[:8],
        "corrections_made": [*corrections, *(f"Verifier replaced {key}." for key in applied)][:8],
        "reference_check": reference,
        "consistency_check": consistency,
    }
    if not merged.get("turn_summary"):
        merged["turn_summary"] = draft.get("turn_summary") or ""
    _append_trace(
        trace,
        {
            "phase": phase,
            "event": "verifier_verdict",
            "verdict": verdict,
            "passed": passed,
            "issues": issues[:8],
            "patched_keys": applied,
            "ignored_keys": ignored,
            "kept_from_draft": kept_from_draft,
            "narration_replaced": narration_replaced,
        },
    )
    return _normalize_turn(merged, context)


_ENTRY_NAME_STOPWORDS = {"the", "and", "with", "from", "for", "of", "a", "an", "some", "piece", "pieces", "bit", "bits"}


def _keep_prose_backed_entries(
    value: Any, draft_value: Any, draft: dict[str, Any], kept: list[dict[str, str]], key: str
) -> Any:
    """A patched list keeps the draft entries the patch leaves out when the prose names them.

    The verifier is asked for a key's complete value, but the 8B sends only the
    entry it fixed: a patch of the tide-reckoner alone wiped the draft's GRANT
    of the "broken wooden beam" the prose shows pulled from the mud (8B run 8,
    T2). An entry the prose does not name stays dropped, and an empty list
    still clears the key.
    """
    if not (isinstance(value, list) and value and isinstance(draft_value, list) and draft_value):
        return value
    if not all(isinstance(entry, dict) for entry in value):
        return value
    prose = str(draft.get("narration") or _narration_value_text(draft.get("narration_segments")) or "").lower()
    patched = {str(entry.get("name") or "").strip().lower() for entry in value}
    out = list(value)
    for entry in draft_value:
        if not isinstance(entry, dict):
            continue
        name = str(entry.get("name") or "").strip()
        if not name or name.lower() in patched:
            continue
        words = [w for w in re.findall(r"[a-z][a-z'’-]+", name.lower()) if len(w) >= 3 and w not in _ENTRY_NAME_STOPWORDS]
        if words and all(re.search(rf"\b{re.escape(w)}", prose) for w in words):
            out.append(entry)
            kept.append({"key": key, "name": name})
            from app import turn_ledger

            turn_ledger.note("verify", "patch_kept_prose_backed_entry", key=key, name=name)
    return out


def _resolve_verified_turn(
    verified: Any,
    draft: dict[str, Any],
    context: dict[str, Any] | None,
    trace: list[dict[str, Any]] | None = None,
    phase: str = "verify",
) -> dict[str, Any]:
    """
    Turn the verifier's reply into the turn the world applies.

    A verdict object is merged over the draft. A legacy full-turn reply (one
    carrying TURN_SHAPE_KEYS and no verdict) is normalized as it always was,
    and one that carries no prose takes the draft narration. An echo of the
    input falls through the legacy path and keeps the draft; the caller reports
    it to the breaker through ``_verified_output_is_useful``.
    """
    kind = _verify_reply_kind(verified)
    _append_trace(trace, {"phase": phase, "event": "verifier_reply", "kind": kind})
    if kind == "verdict":
        verdict_object = dict(_unwrap_verifier_verdict(verified) or {})
        if isinstance(verified, dict) and verified.get("_cut_by_cap"):
            verdict_object["_cut_by_cap"] = True
        return _merge_verifier_verdict(verdict_object, draft, context, trace, phase)
    try:
        resolved = _normalize_turn(verified, context)
    except LlmError as exc:
        if not _is_missing_narration_error(exc):
            raise
        resolved = _merge_verified_with_draft_narration(verified, draft)
    # The verifier never writes quest marks; a full-turn reply replaces the
    # draft, so carry the narrator's marks across.
    if isinstance(resolved, dict) and isinstance(draft, dict) and draft.get("quest_marks") and not resolved.get("quest_marks"):
        resolved["quest_marks"] = draft["quest_marks"]
    return resolved


def _broad_verifier_enabled() -> bool:
    """AI_RPG_BROAD_VERIFIER=1 brings back the one-verdict verifier (VERIFY_PROMPT), for comparing on a replay.

    Off by default since playtest #157 (b) / #77: the engine's own checks in
    app/turn_checks.py write self_check instead, with no model ask.
    """
    return _env_bool("AI_RPG_BROAD_VERIFIER", False)


def _run_turn_checks(
    result: dict[str, Any],
    policy: dict[str, Any] | None,
    trace: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """The engine's checks of the finished scene write self_check (app/turn_checks.py); no model call."""
    from app import turn_checks

    checked, report = turn_checks.check_turn(result, policy)
    _append_trace(trace, {"phase": "verify", "event": "engine_checks", **report})
    return checked


def _turn_for_depth_retry(turn: dict[str, Any]) -> dict[str, Any]:
    return _trim_strings({key: turn.get(key) for key in TURN_SHAPE_KEYS if key in turn}, MAX_TURN_NARRATION_CHARS)


def _narration_char_count(turn: dict[str, Any]) -> int:
    return len(str(turn.get("narration") or ""))


def _grok_reasoning_effort(model: str) -> str | None:
    """How hard grok-4 should think. Default low so a scene turn is not a math proof."""
    name = str(model or "").strip().lower()
    if not name.startswith("grok-4"):
        return None
    effort = os.getenv("AI_RPG_REASONING_EFFORT", "low").strip().lower()
    if effort in {"low", "medium", "high", "xhigh"}:
        return effort
    return "low"


def _is_light_question(player_input: str) -> bool:
    """A short ask that should not pay for a second full verifier call."""
    text = str(player_input or "").strip()
    # The resolver footer is for the model. It must not hide a trailing "?"
    # or push a short ask over the length cap.
    head, sep, _tail = text.partition("\n\nResolved player references:")
    if sep:
        text = head.strip()
    if not text or len(text) > 280:
        return False
    if re.search(
        r"\b(attack|hit|stab|shoot|cast|give|take|equip|unequip|drop|buy|sell|trade|kill|punch|strike)\b",
        text,
        re.IGNORECASE,
    ):
        return False
    if text.endswith("?"):
        return True
    return bool(
        re.match(
            r"^(who|what|where|when|why|how|which|do you|can you|could you|tell me|ask)\b",
            text,
            re.IGNORECASE,
        )
    )


def _turn_kind_from_player_input(player_input: str) -> str:
    if str(player_input).startswith("__opening_scene_request__"):
        return "opening_scene"
    if str(player_input).startswith("__continue_scene_request__"):
        return "continue_scene"
    return "player_action"


def _primary_intent(context: dict[str, Any], player_input: str) -> str:
    turn_plan = context.get("turn_plan") or {}
    intent = str(turn_plan.get("primary_intent") or "").strip()
    if intent:
        return intent
    return _turn_kind_from_player_input(player_input)


def _known_context_codes(context: dict[str, Any]) -> set[str]:
    codes: set[str] = set()
    for key in ("current_location",):
        value = context.get(key)
        if isinstance(value, dict) and value.get("code"):
            codes.add(str(value["code"]).upper())
    for location in context.get("locations") or []:
        if not isinstance(location, dict):
            continue
        if location.get("code"):
            codes.add(str(location["code"]).upper())
        for npc in location.get("npcs") or []:
            if isinstance(npc, dict) and npc.get("code"):
                codes.add(str(npc["code"]).upper())
        for event in location.get("events") or []:
            if isinstance(event, dict) and event.get("code"):
                codes.add(str(event["code"]).upper())
    for root in ("inventory", "events", "conversations", "relationships"):
        for item in context.get(root) or []:
            if not isinstance(item, dict):
                continue
            for key in ("code", "npc_code", "location_code", "source_code", "target_code", "event_code", "item_code"):
                if item.get(key):
                    codes.add(str(item[key]).upper())
    mechanics = context.get("mechanics_context") or {}
    combat = mechanics.get("combat") if isinstance(mechanics, dict) else {}
    if isinstance(combat, dict):
        for target_key in ("target",):
            target = combat.get(target_key)
            if isinstance(target, dict) and target.get("code"):
                codes.add(str(target["code"]).upper())
        for target in combat.get("target_candidates") or []:
            if isinstance(target, dict) and target.get("code"):
                codes.add(str(target["code"]).upper())
    return codes


def _created_draft_codes(turn: dict[str, Any]) -> set[str]:
    codes: set[str] = set()
    for key in ("locations", "npcs", "events", "index_updates"):
        for item in turn.get(key) or []:
            if isinstance(item, dict) and item.get("code"):
                codes.add(str(item["code"]).upper())
    return codes


def _referenced_turn_codes(turn: dict[str, Any]) -> set[str]:
    text = "\n".join(
        str(value or "")
        for value in (
            turn.get("narration"),
            turn.get("turn_summary"),
            json.dumps(turn.get("scene_plan") or {}, ensure_ascii=True, default=str),
        )
    )
    return {match.group(1).upper() for match in REFERENCE_CODE_PATTERN.finditer(text)}


def _scene_plan_is_valid(turn: dict[str, Any]) -> bool:
    plan = turn.get("scene_plan")
    if not isinstance(plan, dict):
        return False
    points = plan.get("focus_points") or []
    return isinstance(points, list) and 1 <= len(points) <= 6


def _has_meaningful_player_delta(turn: dict[str, Any]) -> bool:
    player = turn.get("player") or {}
    if not isinstance(player, dict):
        return False
    numeric_fields = ("health_delta", "max_health_delta", "xp_delta", "gold_delta", "level_delta", "karma_delta")
    if any(_int_value(player.get(field), 0) != 0 for field in numeric_fields):
        return True
    return bool(player.get("move_to_location") or player.get("move_to_location_code"))


def _nonempty_turn_keys(turn: dict[str, Any], keys: set[str]) -> list[str]:
    changed: list[str] = []
    for key in sorted(keys):
        value = turn.get(key)
        if value not in (None, [], {}, ""):
            changed.append(key)
    return changed


def _verification_memory_covered_checks(context: dict[str, Any], checks: list[str]) -> tuple[list[str], list[dict[str, Any]]]:
    if not _broad_verifier_enabled():
        # Rows are the broad verifier's (and its skip policy's); with it off no
        # model re-checks what a row would clear (#157 b, app/turn_checks.py).
        return [], []
    memory = context.get("verification_memory") or {}
    entries = memory.get("entries") if isinstance(memory, dict) else []
    if not isinstance(entries, list):
        return [], []
    threshold = max(0.0, min(1.0, _env_float("AI_RPG_VERIFY_MEMORY_CERTAINTY", DEFAULT_VERIFY_MEMORY_CERTAINTY)))
    planned_checks = {str(check) for check in checks}
    covered: list[str] = []
    hits: list[dict[str, Any]] = []
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        check_name = str(entry.get("check_name") or "")
        if check_name not in planned_checks:
            continue
        try:
            confidence = float(entry.get("confidence") or 0)
        except (TypeError, ValueError):
            confidence = 0
        if confidence < threshold:
            continue
        if check_name not in covered:
            covered.append(check_name)
        hits.append(
            {
                "check_name": check_name,
                "confidence": round(confidence, 3),
                "last_verified_turn": entry.get("last_verified_turn"),
                "source": entry.get("source"),
            }
        )
    return covered, hits[:12]


def _verification_policy(context: dict[str, Any], player_input: str, draft: dict[str, Any]) -> dict[str, Any]:
    turn_plan = context.get("turn_plan") or {}
    checks = [str(check) for check in turn_plan.get("verification_checks") or [] if str(check).strip()]
    intent = _primary_intent(context, player_input)
    turn_kind = str(turn_plan.get("turn_kind") or _turn_kind_from_player_input(player_input))
    deterministic: list[str] = []
    remaining: list[str] = []
    blockers: list[str] = []
    reasons: list[str] = []
    certainty = 0.45
    memory_verified, memory_hits = _verification_memory_covered_checks(context, checks)
    if memory_verified:
        deterministic.extend(memory_verified)
        certainty += min(0.18, 0.04 * len(memory_verified))
        reasons.append(f"Verification memory covered: {', '.join(memory_verified[:8])}")

    referenced = _referenced_turn_codes(draft)
    allowed_codes = _known_context_codes(context) | _created_draft_codes(draft)
    unresolved = sorted(code for code in referenced if code not in allowed_codes)
    if unresolved:
        blockers.append("unresolved_entity_references")
        remaining.append("entity_references")
        reasons.append(f"Unresolved refs: {', '.join(unresolved[:8])}")
        certainty -= 0.25
    else:
        deterministic.append("entity_references")
        deterministic.append("explicit_reference_resolution")
        certainty += 0.12

    if _scene_plan_is_valid(draft):
        deterministic.append("scene_plan_shape")
        certainty += 0.08
    else:
        blockers.append("scene_plan_shape")
        remaining.append("scene_plan")
        certainty -= 0.12

    # Length is not scored. It is the depth retry's job, and the retry runs
    # after this score: a draft is short here and full on screen. The
    # consistency verifier does not lengthen prose; on small models forcing it
    # cost ~26s per turn to produce nothing (measured on a 7B: verify and
    # verify_repair fired on 42/42 turns and never returned a usable object).
    # The -0.15 a short draft used to cost kept every live DSL turn under the
    # skip line (playtest #43).
    deterministic.append("narration_depth")
    if _narration_char_count(draft) < _depth_floor():
        reasons.append("Draft narration is short; depth retry handles length, not the verifier.")

    self_check = draft.get("self_check") if isinstance(draft.get("self_check"), dict) else {}
    if self_check.get("passed") is True:
        deterministic.append("draft_self_check")
        certainty += 0.1
    else:
        blockers.append("draft_self_check_not_passed")
        remaining.append("self_check")
        certainty -= 0.12

    low_risk_keys = _nonempty_turn_keys(draft, LOW_RISK_TURN_CHANGE_KEYS)
    if low_risk_keys:
        reasons.append(f"Low-risk records present (not a blocker): {', '.join(low_risk_keys[:6])}")
        certainty -= 0.04

    high_risk_keys = _nonempty_turn_keys(draft, HIGH_RISK_TURN_CHANGE_KEYS)
    if high_risk_keys:
        blockers.append("high_risk_state_changes")
        reasons.append(f"Draft changes require model verification: {', '.join(high_risk_keys[:12])}")
        remaining.extend(["state_delta_justification", "persistence_changes"])
        certainty -= min(0.35, 0.08 * len(high_risk_keys))
    elif _has_meaningful_player_delta(draft):
        blockers.append("player_state_delta")
        remaining.append("state_delta_justification")
        certainty -= 0.18
    else:
        deterministic.append("no_high_risk_state_delta")
        deterministic.append("state_delta_justification")
        deterministic.append("karma_visibility")
        certainty += 0.18

    mechanics = context.get("mechanics_context") or {}
    combat = mechanics.get("combat") if isinstance(mechanics, dict) else {}
    if isinstance(combat, dict) and combat.get("status") == "resolved_player_attack":
        deterministic.append("mechanics_combat_resolution")
        deterministic.append("damage_scale")
        deterministic.append("npc_stats")
        certainty += 0.08

    light_question = _is_light_question(player_input)
    safe_question = light_question and not any(
        name in blockers for name in ("high_risk_state_changes", "player_state_delta", "unresolved_entity_references")
    )
    if turn_kind in {"opening_scene", "continue_scene"} and not safe_question:
        blockers.append("intent_requires_model_verifier")
        remaining.extend(checks or ["intent_specific_consistency"])
        certainty -= 0.2
    elif intent in VERIFY_REQUIRED_INTENTS and not safe_question:
        required_remaining = [check for check in checks if check not in deterministic]
        if required_remaining:
            blockers.append("intent_requires_model_verifier")
            remaining.extend(required_remaining or ["intent_specific_consistency"])
            certainty -= 0.2
        else:
            deterministic.append("verification_memory_covers_required_intent")
            certainty += 0.06
    elif intent in LOW_RISK_SKIP_INTENTS:
        deterministic.append("low_risk_intent")
        certainty += 0.08

    if referenced:
        reasons.append(f"Referenced codes checked: {', '.join(sorted(referenced)[:10])}")
    if not reasons:
        reasons.append("Draft has stable shape, no risky state deltas, and only deterministic checks remain.")

    deterministic = list(dict.fromkeys(deterministic))
    remaining_checks = list(dict.fromkeys([check for check in [*checks, *remaining] if check not in deterministic]))
    blockers = list(dict.fromkeys(blockers))
    if safe_question:
        blockers = [name for name in blockers if name != "draft_self_check_not_passed"]
        remaining_checks = [
            name
            for name in remaining_checks
            if name
            not in {
                "self_check",
                "narration_depth",
                "npc_knowledge",
                "relationship_consistency",
                "intent_specific_consistency",
            }
        ]
        certainty = min(1.0, certainty + 0.5)
        reasons.append("Light question with no state change; skip the model verifier.")
    threshold = max(0.0, min(1.0, _env_float("AI_RPG_VERIFY_SKIP_CERTAINTY", DEFAULT_VERIFY_SKIP_CERTAINTY)))
    certainty = max(0.0, min(1.0, round(certainty, 3)))
    fast_enabled = _env_bool("AI_RPG_FAST_VERIFICATION", True)
    mode = "full_model_verifier"
    if fast_enabled and not blockers and not remaining_checks and certainty >= threshold:
        mode = "skip_model_verifier"
    elif deterministic and not safe_question:
        mode = "targeted_model_verifier"
    return {
        "version": VERIFICATION_POLICY_VERSION,
        "mode": mode,
        "certainty": certainty,
        "skip_threshold": threshold,
        "fast_verification_enabled": fast_enabled,
        "turn_kind": turn_kind,
        "primary_intent": intent,
        "deterministically_verified": deterministic,
        "memory_verified": memory_verified,
        "memory_hits": memory_hits,
        "remaining_checks": remaining_checks,
        "blockers": blockers,
        "reasons": reasons[:8],
    }


def _mark_draft_verified_by_policy(draft: dict[str, Any], policy: dict[str, Any]) -> dict[str, Any]:
    result = dict(draft)
    self_check = result.get("self_check") if isinstance(result.get("self_check"), dict) else {}
    issues = self_check.get("issues_found") if isinstance(self_check.get("issues_found"), list) else []
    corrections = self_check.get("corrections_made") if isinstance(self_check.get("corrections_made"), list) else []
    corrections = [*corrections, f"Skipped model verifier at certainty {policy.get('certainty')} after deterministic checks."]
    result["self_check"] = {
        "passed": True,
        "issues_found": issues,
        "corrections_made": corrections[:8],
        "reference_check": "Deterministic verification policy cleared entity references.",
        "consistency_check": "High-certainty draft accepted without model verifier; no risky state deltas were present.",
    }
    result["_verification_policy"] = policy
    return result


def _retry_narration_prose(
    context: dict[str, Any],
    player_input: str,
    turn: dict[str, Any],
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Ask only for longer prose, then splice it into the existing turn.

    The original depth retry asked for a complete replacement turn JSON. That
    had two failure modes, both observed on a 7B: the full turn schema does not
    fit in the response cap (it truncated mid-object every time, 18/18), and
    regenerating the whole turn risks losing the structured ops the draft had
    already produced.

    Prose is the smallest possible thing to ask for, cannot truncate into
    invalid JSON, and leaves every state change from the draft untouched.
    """
    existing = str(turn.get("narration") or "")
    floor = _depth_floor()
    target = _depth_target(floor)
    # Playtest #52: this ask used to demand 1500 characters, pass the planner's
    # "advance the scene" goal and the raw engine request ("include concrete
    # hooks") as the player's action. The 8B filled the gap with new people,
    # new speech and the player's own business. It now asks for a modest
    # growth, carries only the player's own line, and states the same player
    # boundary as the draft ask.
    own = player_line_of(player_input)
    # The rewrite keeps the dice's outcome (playtest #85a): the draft was told
    # it, and an expansion must not turn a failed act into a success.
    outcome_note = act_outcome_of(context)
    outcome_lines = (
        [
            f"act_outcome (decided by the dice, keep it): {outcome_note['act']} -> "
            f"{outcome_note['outcome']}; {outcome_note['means']}."
        ]
        if outcome_note
        else []
    )
    # And what that did for the quest (playtest #85b): a rewrite must not
    # finish a job the engine left open, or leave out the pay it named.
    quest_note = outcome_note.get("quest") if outcome_note else None
    if isinstance(quest_note, dict) and quest_note.get("result"):
        outcome_lines.append(f"quest (decided by the engine, keep it): {quest_note['result']}")
    # And how the last attempt went (#85 review: only the draft had it, so an
    # expansion could still write T8's "already polished" from recall).
    previous_note = previous_act_of(context)
    if previous_note:
        outcome_lines.append(
            f"previous_act (decided by the dice, keep it): {previous_note.get('act', '')} -> {previous_note['outcome']}"
            + (" (this turn's act_outcome is the new attempt and stands)" if outcome_note else "")
        )
    # The hour and what is open (#132, 7B run 8 T1): this pass adds "the light
    # and sound" and had no clock, so it wrote "as the night progresses" into a
    # scene at 08:20. Draft and verify already carry the same facts.
    try:
        from app.turn_dsl import facts_to_keep

        kept_facts = facts_to_keep(context)
    except Exception:
        kept_facts = []
    if kept_facts:
        from app.interpreter import DEAD_FLAG, DOWN_FLAG, flag_rules

        # A flagged death (#154) or knock-out reaches this pass too, so the same one line goes with it.
        rules = flag_rules(kept_facts)
        outcome_lines.append(
            "facts (true now; the light, sound and time words you add match them): "
            + " ".join(f"{fact}." if fact.endswith((DEAD_FLAG, DOWN_FLAG)) else fact for fact in kept_facts)
            + (" " + " ".join(rules) if rules else "")
        )
    instruction = "\n".join(
        [
            "Rewrite this scene as fuller prose. Return ONLY the prose.",
            "No JSON. No headers. No markdown fences. No commentary. Just the scene text.",
            "",
            f"Target about {target} characters, never below {floor}, never above {MAX_TURN_NARRATION_CHARS}.",
            "Keep every fact, name, line of speech and [[CODE]] reference from the draft, in the same order.",
            "Add only description of what the draft already shows: the place, the light and sound, and how",
            "the people already in it look and move.",
            "Nothing new happens: no new events, no new people, no new lines of speech, and nobody hands",
            "over, gives, sells or pays for anything the draft does not.",
            "The player does, says, thinks, feels and decides only what player_line says; add no thoughts,",
            "feelings, actions or decisions for them. End where the draft ends.",
            "",
            f"player_line: {own[:300]}" if own else "player_line: (none; no player action this turn)",
            *outcome_lines,
            "",
            "Draft scene to expand:",
            existing[:4000],
        ]
    )
    raw = _chat_text(
        system_prompt,
        instruction,
        timeout=timeout,
        usage=usage,
        phase=phase,
        max_tokens=max(_turn_max_tokens(context, "draft"), DEFAULT_RESPONSE_TOKEN_CAP),
        trace=trace,
    )
    prose = _clean_retry_prose(raw)
    if len(prose.strip()) <= len(existing.strip()):
        raise LlmError("Depth retry returned no additional prose.")
    return _splice_prose_into_turn(turn, prose)


def _splice_prose_into_turn(turn: dict[str, Any], prose: str) -> dict[str, Any]:
    """
    Replace only the narration on a turn, leaving every structured op intact.

    Honours the upper bound: asked for "longer", a 7B happily returned 3,351
    characters against a 2,400 ceiling, so trim on paragraph boundaries and the
    scene still ends on a complete beat rather than mid-sentence.
    """
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", str(prose or "").strip()) if p.strip()]
    kept: list[str] = []
    running = 0
    for para in paragraphs[:12]:
        if kept and running + len(para) > MAX_TURN_NARRATION_CHARS:
            break
        kept.append(para[:2800])
        running += len(para)
    if not kept:
        kept = [str(prose or "")[:MAX_TURN_NARRATION_CHARS]]

    expanded = dict(turn)
    expanded["narration"] = "\n\n".join(kept)[:MAX_TURN_NARRATION_CHARS]
    expanded["narration_segments"] = [{"label": "paragraph", "text": para} for para in kept]
    return expanded


def _clean_retry_prose(raw: str) -> str:
    """Strip anything the model wrapped around the prose despite being told not to."""
    text = str(raw or "").strip()
    if not text:
        return ""
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
    text = re.sub(r"\s*```$", "", text).strip()
    # Some models still emit the DSL markers or a JSON wrapper out of habit.
    for marker in ("===NAR===", "===NARRATION===", "@NAR"):
        if marker in text.upper():
            idx = text.upper().find(marker)
            text = text[idx + len(marker):]
    for marker in ("===OPS===", "@OPS"):
        idx = text.upper().find(marker)
        if idx >= 0:
            text = text[:idx]
    if text.lstrip().startswith("{"):
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return str(parsed.get("narration") or "").strip()
        except json.JSONDecodeError:
            pass
    return text.strip()


# Stock closers that hand the turn back to the player instead of resolving it.
# Deliberately narrow: only endings that carry no information, so deleting one
# can never lose a fact. Broader "you could X or Y" phrasings are left alone —
# those sometimes contain real detail, and a wrong cut costs more than a menu.
_MENU_CLOSER_RE = re.compile(
    r"^(?:"
    r"(?:the\s+)?(?:choice|decision|call)\s+is\s+yours\.?"
    r"|what\s+(?:will|do)\s+you\s+do(?:\s+next)?\??"
    # "Or do you continue your journey...?" — the second half of a two-part menu
    # arrives as its own sentence, so the leading conjunction must be allowed.
    r"|(?:(?:so|or|and)[,]?\s+)?(?:do|will|would)\s+you\s+\w+[^.?!]{0,200}\?"
    r"|which\s+(?:path|way|one)\s+(?:will|do)\s+you\s+\w+[^.?!]{0,80}\?"
    r"|the\s+choice\s+before\s+you[^.?!]{0,80}[.?!]"
    # The menu split across two sentences: "You could approach the group...
    # Or, you could continue down the road." Both halves are closers, and the
    # two-sentence cap in _trim_menu_ending removes exactly the pair.
    # "You could hear the mill wheel" is description; only offered *actions* count.
    r"|(?:or,?\s+)?you\s+(?:could|might)\s+"
    r"(?!hear|see|smell|feel|taste|sense|tell|make\s+out|swear|imagine|almost|just|well|barely)"
    r"[^.?!]{0,160}[.?!]"
    # "You have two choices: approach the refugees, or follow the lone figure."
    r"|you\s+have\s+(?:two|three|four|several|a\s+few|some|many)\s+(?:choices|options|paths)\b[^.?!]{0,200}[.?!]"
    r")$",
    re.I,
)
# The line a model tacks on after a menu: "Each path leads to something
# different, and both are fraught with risk." Only trimmed straight after a menu.
_MENU_SUMMARY_RE = re.compile(
    r"^(?:each|either|both|whichever|whatever|all)\b[^.?!]{0,40}\b(?:path|paths|choice|choices|option|options|way|ways|road|roads)\b"
    r"[^.?!]{0,200}[.?!]$"
    r"|^either\s+way\b[^.?!]{0,200}[.?!]$",
    re.I,
)


# "You could: \n- Follow the main road... \n- Head north..." — the same menu in
# list form, and also a plain formatting violation: the contract asks for
# continuous prose. Seen on 5/24 turns of a live run.
_OPTION_LIST_RE = re.compile(r"\n[ \t]*(?:[-*•–]|\d+[.)])[ \t]+\S", re.M)
# The sentence that introduces the list ("You could:", "Your options are:").
# Matched per-sentence, not per-line: the body is usually one long paragraph, so
# a line-anchored pattern never reached it.
_LIST_LEAD_IN_RE = re.compile(
    r"(?:you\s+(?:could|can|might|may)|your\s+options|choose\s+from|several\s+(?:paths?|options)|"
    r"the\s+following|options?\s+(?:are|before\s+you))",
    re.I,
)


def _trim_option_list(narration: str, *, floor: int = MENU_TRIM_FLOOR_CHARS) -> tuple[str, int]:
    """
    Cut a trailing bullet/numbered option list, plus the line that introduces it.

    Only trailing lists: a list in the middle of a scene is more likely to be
    something the player is reading in-world (a notice, a ledger) than a menu.
    """
    text = str(narration or "").rstrip()
    match = _OPTION_LIST_RE.search(text)
    if not match:
        return text, 0
    head = text[: match.start()].rstrip()
    # Everything after the first bullet must itself be list-shaped, otherwise
    # prose resumed below it and this is not a closing menu.
    tail = text[match.start():]
    tail_lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    if not tail_lines:
        return text, 0
    bulleted = sum(1 for ln in tail_lines if re.match(r"^(?:[-*•–]|\d+[.)])\s+", ln))
    # Every remaining line must be a bullet. If prose resumed under the list,
    # the list was something in the world (a notice, a ledger), not a menu.
    if bulleted < 2 or bulleted != len(tail_lines):
        return text, 0
    # Drop the sentence(s) that set the list up; a colon-terminated sentence
    # immediately above a bullet list is always the lead-in.
    for _ in range(2):
        # After a closing quote too: '... anything interesting today?"\n\nYou
        # could:' was one "sentence", and the question went with the lead-in,
        # leaving the line unclosed (7B run 38, T0).
        sentences = re.split(r"(?<=[.!?:])\s+|(?<=[.!?][\"”])\s+", head.strip())
        if len(sentences) < 2:
            break
        last = sentences[-1].strip()
        if not (last.endswith(":") or _LIST_LEAD_IN_RE.search(last)):
            break
        candidate = " ".join(sentences[:-1]).rstrip()
        if len(candidate) < floor:
            break
        head = candidate
    if len(head) < floor:
        return text, 0
    return head, bulleted


def _trim_menu_ending(narration: str, *, floor: int = MENU_TRIM_FLOOR_CHARS) -> tuple[str, int]:
    """
    Drop trailing "The choice is yours." style closers.

    A 7B restates the player's options as a menu on roughly a quarter of turns
    even when the system prompt forbids it; the behaviour did not move with
    prompting. Since the UI already asks the player what they want to do, these
    sentences are filler, and cutting them is cheaper and more reliable than
    another generation pass.

    Never trims below `floor` characters and never removes more than two
    sentences, so a short scene keeps its body even if the ending is weak.
    """
    text = str(narration or "").rstrip()
    if not text:
        return text, 0
    removed = 0
    # A two-way menu anywhere in the narration goes (7B runs 5, 29, 30): "You
    # can walk to the Ferret ..., or continue toward the flats."
    text, mid = _drop_menu_sentences(text, floor=floor)
    removed += mid
    # A summary line after a menu ("Each path leads somewhere different.") goes
    # with it; on its own it is description and stays.
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    if len(parts) >= 3 and _MENU_SUMMARY_RE.match(parts[-1].strip()) and _MENU_CLOSER_RE.match(parts[-2].strip()):
        candidate = _rejoin_kept_breaks(text, parts[:-2])
        if len(candidate) >= floor:
            return candidate, 2
        return text, 0
    for _ in range(2):
        # A closing quotation ends a sentence too (7B run 30, T1: '...worse than
        # usual." You could take him up on that offer, or you could continue on
        # your own.' never split off, so the menu stayed).
        parts = re.split(r"(?<=[.!?])\s+|(?<=[.!?][\"”])\s+(?=[A-Z])", text.strip())
        if len(parts) < 2:
            break
        last = parts[-1].strip()
        if not _MENU_CLOSER_RE.match(last) or re.search(r"[\"“”]", last):
            break
        candidate = " ".join(parts[:-1]).rstrip()
        if len(candidate) < floor:
            break
        text = candidate
        removed += 1
    return text, removed


# The player's options laid out in the narrator's voice: "You could take him up
# on that offer, or you could continue on your own." (7B run 30, T1), "You have
# a choice: you could head back to the ship, or you might explore a bit more."
# (run 5, T89). Only a sentence that opens on the offer and holds an "or";
# "a piece of salvage you can use or sell" and "You can see the quay or the
# flats" stay.
_MENU_TWO_WAY_RE = re.compile(
    r"^(?:you\s+have\s+a\s+choice\s*[:,]\s*)?(?:or,?\s+)?you\s+(?:could|can|might|may)\s+(?:either\s+)?"
    r"(?!hear|see|smell|feel|taste|sense|tell|make\s+out|swear|imagine|almost|just|well|barely|still|only|no\s+longer)"
    r"[^.?!\"“”]{2,200}?,?\s+or\s+[^.?!\"“”]{2,200}[.?!]$"
    r"|^you\s+have\s+a\s+choice\b[^.?!\"“”]{0,200}[.?!]$"
    # The menu written as an act: "You approach the Gilded Key Bakehouse, where
    # Elsabet and Jory work, or continue towards the Spindle's Rest to see if
    # it is open." (7B run 42, T0). A "you <verb>" with ", or <verb>" after it.
    r"|^you\s+(?:approach|head|go|walk|continue|make\s+your\s+way|step|turn|visit|enter|return|stay|wait|ask|seek)\b"
    r"[^.?!\"“”]{2,200}?,\s+or\s+(?:you\s+)?(?:approach|head|go|walk|continue|make|step|turn|visit|enter|return|stay|"
    r"wait|ask|seek|try|look|check|see|perhaps)\b[^.?!\"“”]{2,200}[.?!]$"
    # A closer that tells the player to act: "It's time to make a move." (7B
    # run 30, T7). The whole sentence only; "time to make a move on the
    # tide tables" says what, and stays.
    r"|^(?:now\s+)?(?:it['’]?s|it\s+is|now\s+is)\s+(?:the\s+)?time\s+(?:for\s+you\s+)?to\s+"
    r"(?:make\s+(?:a|your)\s+move|act|decide|choose)\s*[.!]$",
    re.I,
)
# Stock deliberation hung on the player's act: "You step back, pondering your
# next move." (7B run 30, T1). Only the clause goes; the act stays.
_PONDER_TAIL_RE = re.compile(
    r",\s+(?:pondering|considering|weighing|contemplating|deciding|mulling\s+over)\s+"
    r"(?:your\s+next\s+(?:move|step|steps)|your\s+options|what\s+to\s+do(?:\s+next)?|where\s+to\s+go(?:\s+next)?)"
    r"(?=[.!?])",
    re.I,
)


def _drop_menu_sentences(text: str, *, floor: int = MENU_TRIM_FLOOR_CHARS) -> tuple[str, int]:
    """Drop two-way menu sentences and stock deliberation clauses outside quotations."""
    from app.prose_state import sentence_spans

    removed = 0
    pieces = re.split(r"(\"[^\"\n]*\"|“[^”\n]*”)", str(text or ""))
    for index in range(0, len(pieces), 2):
        new, count = _PONDER_TAIL_RE.subn("", pieces[index])
        pieces[index] = new
        removed += count
    out = "".join(pieces)

    def _inside_quote(at: int) -> bool:
        before = out[:at]
        return bool(before.count('"') % 2) or before.count("“") > before.count("”")

    spans_all = sentence_spans(out)
    cuts = [
        (start, end, sentence)
        for start, end, sentence in spans_all
        if not re.search(r"[\"“”]", sentence)
        and not _inside_quote(start)
        and _MENU_TWO_WAY_RE.match(sentence.strip())
    ]
    # The menu split in two: "You could head to the flats now ..., but the risk
    # is not worth the reward. Or you might visit the inn for a cup of tea."
    # (7B run 32, T0).
    for i in range(len(spans_all) - 1):
        first, second = spans_all[i], spans_all[i + 1]
        if (
            re.match(r"^\W*You\s+(?:could|can|might|may)\b", first[2].strip())
            and re.match(r"^\W*Or\s+(?:you\s+)?(?:could|can|might|may)\b", second[2].strip())
            and not re.search(r"[\"“”]", first[2] + second[2])
            and not _inside_quote(first[0])
        ):
            for span in (first, second):
                if span not in cuts:
                    cuts.append(span)
    cuts.sort()
    dropped: list[str] = []
    if cuts:
        kept = out
        for start, end, sentence in reversed(cuts):
            kept = kept[:start] + kept[end:]
            dropped.append(sentence)
        kept = re.sub(r"[ \t]{2,}", " ", kept)
        kept = re.sub(r"[ \t]*\n[ \t]*", "\n", kept)
        kept = re.sub(r"\n{3,}", "\n\n", kept).strip()
        if len(kept) >= floor:
            out = kept
        else:
            dropped = []
    if removed or dropped:
        try:
            from app import turn_ledger

            turn_ledger.note("player_words", "menu_or_deliberation_dropped", sentences=[s[:160] for s in dropped],
                             clauses=removed)
        except Exception:
            pass
    return out, removed + len(dropped)


def _rejoin_kept_breaks(text: str, kept_parts: list[str]) -> str:
    """The text up to the end of the kept sentences, paragraph breaks intact."""
    if not kept_parts:
        return ""
    last = kept_parts[-1]
    pos = 0
    for part in kept_parts:
        found = text.find(part, pos)
        if found < 0:
            return " ".join(kept_parts).rstrip()
        pos = found + len(part)
    return text[:pos].rstrip()


def _apply_menu_trim(turn: dict[str, Any]) -> dict[str, Any]:
    """Strip trailing option lists and menu closers, rebuilding segments to match."""
    original = str(turn.get("narration") or "")
    listless, list_removed = _trim_option_list(original)
    trimmed, removed = _trim_menu_ending(listless)
    removed += list_removed
    if not removed:
        return turn
    turn["narration"] = trimmed
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments:
        rebuilt = [p.strip() for p in re.split(r"\n\s*\n", trimmed) if p.strip()]
        if rebuilt:
            turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in rebuilt]
    turn["_menu_trimmed"] = removed
    return turn


# "For now, you decide to leave the well repairs for later and focus on the
# herbs." (playtest #20, turn 4): the closing line made the player's choice.
# A decision the player did not state is narration error, like a menu closer,
# so the closing sentence goes; anything earlier in the scene is left alone.
_DECIDED_FOR_PLAYER_RE = re.compile(
    r"\byou\s+(?:\w+\s+){0,2}?"
    # "You agree to take the job" (8B run 66, T2) closed the scene on a yes.
    r"(?:decide[sd]?|choose|chose|opt(?:s|ed)?|resolve[sd]?|elect(?:s|ed)?|determine[sd]?|agree[sd]?)"
    r"\s+(?:to|that|against|not\s+to|instead)\b"
    # The "that" left out (integ-r4 T2: "You decide you need some bandages to
    # patch up that nasty cut on your arm"). Only "decide" and a "you" clause:
    # after the others the clause is what the player found ("You determine it
    # was forced open"), and "decide there is nothing more" is a search result.
    r"|\byou\s+(?:\w+\s+){0,2}?decide[sd]?\s+(?=you\b)"
    # Playtest #77 (T12): "You consider for a moment, then decide to help out."
    # A longer run of the player's own clause, joined by then/and, still makes
    # the choice. No other subject may stand in the gap ("you watch as she
    # decides" is hers), and only the base and past forms count.
    r"|\byou\s+(?:(?!(?:he|she|they|we|it)\b)[\w'\u2019]+,?\s+){1,6}?(?:then\s+|and\s+(?:then\s+)?)"
    r"(?:decide|decided|choose|chose|opt|opted|resolve|resolved|agree|agreed|settle\s+on|settled\s+on)"
    r"\s+(?:(?:to|that|against|not\s+to|instead|on)\b|(?<=decide\s)(?=you\b)|(?<=decided\s)(?=you\b))"
    r"|\byou\s+make\s+up\s+your\s+mind\b"
    # Picking one of the choices laid out: "You choose the first, the one that
    # offers the most chance to prove your worth." (8B run 60, T2).
    r"|\byou\s+(?:\w+ly\s+)?(?:choose|chose|select|selected|settle\s+on|settled\s+on)\s+"
    r"(?:the\s+(?:first|second|third|last|other|one)|one|this|that|it)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:pick|picked)\s+(?:the\s+(?:first|second|third|last|other|one)|one|this|that)\b(?!\s+up\b)"
    # Taking the offer: "You accept the offer. Lowen Thatcher gives you a map"
    # (8B run 66, T1) said yes for a player who had only asked what work there was.
    r"|(?P<accept>\byou\s+(?:\w+ly\s+)?(?:accept|accepted|take|took)\s+(?:the|his|her|their)\s+"
    r"(?:offer|job|deal|terms|work|contract|task|bargain)\b)",
    re.I,
)
# "Whatever you decide to do" is the situation, not a decision.
_DECISION_OPEN_RE = re.compile(r"\b(?:whatever|if|when|once|unless|until|before|whether|however|what)\s+$", re.I)
_DECISION_STOPWORDS = {
    "the", "and", "for", "now", "then", "with", "your", "you", "that", "this", "their", "them", "her", "his",
    "into", "onto", "from", "about", "later", "instead", "first", "more", "some", "back", "focus", "leave",
    "keep", "make", "take", "time", "moment", "matter", "rather", "while",
}


# Playtest #30, writer off: the draft's own prose acts, thinks and decides for
# the player ("You nod, your mind already racing", "you wonder if...", "And you
# have no choice but to follow.", "You pick it up ... You pocket it."). The
# ask states the boundary; this pass is the narrow structural check behind it.
# It reads only unquoted clauses whose subject is "you", at the start of a
# sentence or after a coordinator, and only these verb families. Perception
# ("you see", "you hear", "you feel the cold") and anything someone else does
# to the player ("she hands you") never match.
_PLAYER_CLAUSE_LEAD = (
    r"(?:(?:and|but|so|then|yet|still|now|instead|finally|slowly|for\s+now|for\s+a\s+moment|"
    # "But today, you're not here to beg." (8B run 2, T2)
    r"today|tonight|this\s+time|for\s+once|again|already|right\s+now|deep\s+down)\s*,?\s+)*"
)
# A contracted "you" starts a clause too: "You've heard the stories", "you're
# not ready to give in" (8B run 2, T2) were never read.
_PLAYER_CLAUSE_START_RE = re.compile(rf"^\s*{_PLAYER_CLAUSE_LEAD}you(?:\s+|(?=['’](?:ve|re|d|ll)\b))", re.I)
_PLAYER_CLAUSE_COORD_RE = re.compile(
    r"(?:,|;|\u2014|\u2013|\s-)\s*(?:(?:and|but|yet|so|then)\s+)?(?:[^,.;:!?\u2014\u201c\u201d\"]{0,30},\s*)?you\s+"
    # "The scent of bread wafts from the bakery as you make your way to the
    # general store" (playtest #76, T4): the player's half rides on "as".
    # "just as you asked" points back at what the player said; it is no new act.
    r"|\s+as\s+you\s+(?!(?:asked|requested|said|wished|wanted|suggested|instructed|ordered|described|promised|"
    r"expected|hoped|feared|thought|say|ask|wish|like|please)\b)",
    re.I,
)
_ACT_ADVERBS = r"(?:\w+ly\s+){0,2}"
_ACT_NEGATION = r"(?:(?:do\s+not|don'?t|can'?t|cannot|can\s+only|could\s+only|could\s+not|couldn'?t)\s+)?(?:help\s+but\s+)?"
_PLAYER_COGNITION_RE = re.compile(
    rf"^{_ACT_ADVERBS}{_ACT_NEGATION}(?P<v>"
    # "you think you see a flicker" is a hedged sighting, perception not thought.
    r"wonder(?:s|ed|ing)?|reali[sz]e[sd]?|know|knew|"
    r"(?:think|thought)(?!\s+(?:you|that\s+you)\s+(?:see|saw|hear|heard|notice|catch|caught|spot|glimpse|smell|make\s+out))|"
    r"suspect(?:s|ed)?|recall(?:s|ed)?|"
    r"remember(?:s|ed)?|understand(?:s)?|understood|"
    # Deliberating is the player's too (playtest #77, T6 "You consider,
    # weighing the options."; T12 "You consider for a moment").
    r"consider(?:s|ed)?|ponder(?:s|ed)?|hesitate[sd]?|mull(?:s|ed)?|deliberate[sd]?|contemplate[sd]?|"
    r"weigh(?:s|ed)?\s+(?:your|the|his|her|their|its)\s+(?:options|choices|offer|words|decision|chances)|"
    r"feel\s+(?:a\s+(?:pang|sense|surge|wave|flicker|twinge|rush|stab|knot|flash)\s+of|that|as\s+if|as\s+though|"
    r"sympathy|pity|relief|hope|dread|uneasy|uncertain|guilty|sure|certain)|"
    r"have\s+no\s+choice\s+but|had\s+no\s+choice\s+but|make\s+a\s+mental\s+note|"
    # Inner life the player never gave (8B run 2, T1-T7): a feeling as a
    # weight or a pull, not a touch ("You feel the weight of the debt", "You
    # could feel the weight of his words"); a memory ("You've heard the
    # stories", "You've been careful not to draw their attention"); a state
    # of mind ("you're not ready to give in", "you're not here to beg").
    # A weight held is a touch, not a feeling: "You feel the weight of the
    # coins in your palm", "of the crates as you lift them" stay. "You've
    # heard that the captain ... frequents the yard" is world news and stays.
    # "you feel a strange pull to examine it further" (8B run 3, T8): up to two words before the feeling.
    r"(?:could\s+|can\s+)?(?:feel|felt|sense|sensed)\s+(?:the\s+|a\s+|an\s+)?(?:[a-z]+\s+){0,2}?(?:weight|burden|pull|pressure|gravity|urgency|"
    r"sting|knot|chill\s+of\s+(?:fear|dread)|truth|fear|dread|resolve|anger|guilt|shame|hope|doubt)\b"
    r"(?![^.;!?]*\b(?:in\s+your\s+(?:hand|hands|palm|palms|arms|grip|pocket|pack|tunic|satchel|lap|muscles)|"
    r"as\s+you\s+(?:lift|carry|haul|heft|pick|hold|set)|"
    # The body the engine keeps: "the weight of your injuries from the previous day".
    r"(?:your\s+)?(?:injur\w*|wounds?|ribs?|bruises?|hurts?)|"
    # Being watched is in the world: "You feel the weight of unseen eyes" (#302).
    r"(?:unseen\s+|his\s+|her\s+|their\s+|watching\s+)?(?:eyes|gaze|stares?|glances?))\b)|"
    r"(?:have|had)\s+(?:been\s+careful|always\s+known)|"
    # "You can feel it in your bones: the pull of the flats" (8B run 7, T0).
    r"(?:could\s+|can\s+)?(?:feel|felt|sense|sensed|know|knew)\s+(?:it\s+)?in\s+your\s+(?:bones|gut|chest|heart|blood)\b|"
    # The narrator planning the player's next steps: "you'll need to tread
    # carefully", "you have to focus on the immediate task", "you might be able
    # to get ahead of the game" (8B run 4, T3).
    r"(?:will\s+|would\s+)?(?:need|have)\s+to\s+(?!be\s+(?:quick|careful)\s+(?:here|now)\b)|should\s+|must\s+|ought\s+to\s+|"
    r"might\s+be\s+able\s+to\b|"
    r"(?:are|were)\s+(?:not\s+|no\s+longer\s+)?(?:ready|here\s+to|determined|resolved|sure|certain|afraid|careful|"
    r"tired\s+of|done\s+with|no\s+stranger|unwilling|willing|going\s+to)"
    r")\b",
    re.I,
)
# The player's inner voice with another subject: "A part of you knows this is
# true" (8B run 2, T7).
_PLAYER_INNER_SUBJECT_RE = re.compile(
    r"^\W*(?:but\s+|and\s+)?(?:a\s+part\s+of\s+you|something\s+(?:in|inside|deep\s+in)\s+you|your\s+(?:mind|heart|gut|instinct|"
    r"instincts|thoughts?)\s+(?:tells?|says?|knows?|races?|is\s+already|already|whispers?|screams?|insists?))\b"
    # A thought as the subject: "The thought of leaving this place feels like
    # leaving a part of yourself behind" (8B run 4, T0).
    r"|^\W*(?:but\s+|and\s+)?the\s+(?:thought|idea|memory|knowledge|realization|realisation|prospect)\s+(?:of|that)\b"
    r"(?=[^.!?]*\b(?:you|your|yourself)\b)"
    # A weighing or a want with no one else's mind in it is the player's: "The
    # idea of dealing with them is both tempting and dangerous, but the need
    # for answers is stronger" (8B run 11, T3) decided for the player.
    r"|^\W*(?:but\s+|and\s+)?the\s+(?:(?:thought|idea|prospect)\s+of\s+\w+ing|(?:need|urge|temptation|desire|longing|pull)\s+"
    r"(?:for|to))\b(?![^.!?]*\b(?:he|she|they|his|their|for\s+(?:him|her|them))\b)",
    re.I,
)
_PLAYER_GESTURE_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>nod(?:s|ded)?|shrug(?:s|ged)?|smile[sd]?|grin(?:s|ned)?|sigh(?:s|ed)?|laugh(?:s|ed)?|"
    r"chuckle[sd]?|frown(?:s|ed)?|wince[sd]?|shake\s+your\s+head|shook\s+your\s+head|"
    # A look at oneself is a gesture too: '"What's on your hands?" she asks.
    # You glance down, noting the salt and grit on your palms' (8B run 15, T2).
    r"glance[sd]?\s+down|look(?:s|ed)?\s+down\s+at\s+your(?:self)?)\b",
    re.I,
)
_PLAYER_SPEECH_ACT_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?:(?:do\s+not|don'?t)\s+)?(?P<v>say|said|reply|replied|answer(?:ed)?|respond(?:ed)?|ask(?:ed)?|"
    r"tell|told|whisper(?:ed)?|murmur(?:ed)?|mutter(?:ed)?|agree[sd]?|thank(?:ed)?|promise[sd]?|call\s+out|"
    # Reported speech is speech (playtest #75, T8: "You explain that you are
    # looking for supplies" after "I go into Blind Owl Forge.").
    r"explain(?:s|ed)?|mention(?:s|ed)?|inquire[sd]?|enquire[sd]?|insist(?:s|ed)?|admit(?:s|ted)?|"
    r"confess(?:es|ed)?|introduce[sd]?\s+yourself|offer(?:s|ed)?\s+(?:to|him|her|them|your\s+thanks))\b",
    re.I,
)
# "take stock / take a look / take in" are perception, not pickup. Shared by
# prose grounding and player-input take intent; a bare \\btake\\b on
# "I take stock of my injuries" used to mark every named item as arrived.
_TAKE_PERCEPTION_TAIL = (
    r"(?:in|note|stock|care|aim|cover|"
    # "take a bite / a sip" eats or drinks on the spot; nothing goes in the pack.
    r"a\s+(?:look|gander|peek|moment|breath|step|bite|sip|swig|taste|mouthful|seat)|"
    r"your\s+time)"
)
# Every "take" that acquires nothing, for the act pass here and the grant
# gate's _ACQUIRE_PROSE_RE alike (playtest #75): one list, so "You take the
# opportunity to ask her" is neither an invented taking nor a gain.
_TAKE_NOT_ACQUIRE_TAIL = (
    rf"(?:{_TAKE_PERCEPTION_TAIL}|off|a\s+deep\s+breath|a\s+\w+\s+(?:look|breath|step)|"
    # "take it in" is looking; "take it in your hand" is a take.
    r"(?:it|them|this|that|everything)\s+in(?!\s+(?:your|my|his|her|both|one|hand))|"
    r"your\s+(?:leave|place|seat|turn)|a\s+seat|hold|heart|refuge|shelter|cover|"
    r"heed|aside|(?:him|her|them|me|us)\s+aside|(?:the|this|that|an?)\s+(?:opportunity|chance|moment)|"
    r"the\s+(?:lead|stairs|path|road|trail|street|turn|left|right|seat|chance)|over|part|charge|place|shape|root|"
    # A place in a boat or a post: "You take the stern" (Saltmarrow run, T95)
    # cut a whole crossing as an invented take (playtest #111).
    r"(?:the|an?|your|one)\s+(?:stern|bow|bows|helm|tiller|oars?|watch|rear|front|back|middle|wheel|ladder|rope\s+end|other\s+end|"
    r"other\s+oar|bow\s+oar|stern\s+oar|first\s+watch|second\s+watch|lookout|post|position|corner|bench|thwart|step|steps|stair)\b)"
)
# One take vocabulary with the grant gate (playtest #75): "You take the tools
# and leather" was kept here while the gate read it as a take the player never
# asked for and refused the items, so the prose showed goods the state did not
# have. A take, and a payment (#77, T6 "You thank him and pay 7 gold"), are the
# player's to make.
_PLAYER_ACQUIRE_ACT_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>pick(?:s|ed)?\s+(?:(?:it|them|\w+)\s+){{0,3}}?up|pocket(?:s|ed)?|grab(?:s|bed)?|"
    r"snatch(?:es|ed)?|accept(?:s|ed)?|buy|bought|purchase[sd]?|"
    rf"(?:take|takes|took)(?!\s+{_TAKE_NOT_ACQUIRE_TAIL}\b)|"
    r"(?:pay|pays|paid)(?!\s+(?:close\s+|careful\s+|little\s+|no\s+)?(?:attention|heed|mind|respects?|homage|tribute|a\s+visit))|"
    r"hand(?:s|ed)?\s+(?:over|him|her|them)|count(?:s|ed)?\s+out|"
    r"tuck(?:s|ed)?\s+[\w\s]{0,30}?into\s+your|slip(?:s|ped)?\s+[\w\s]{0,30}?into\s+your)\b",
    re.I,
)
_PAY_VERB_RE = re.compile(r"^(?:pay|pays|paid|hand|count)", re.I)
_INPUT_PAY_RE = re.compile(r"\b(?:pay\w*|paid|give|gives|giving|gave|offer\w*|hand\w*|buy\w*|bought|purchas\w*|trad\w*)\b", re.I)
# Money in a sentence, and a player line that spends it: "pay", "buy", or a
# give/offer/hand of coin ("I'll pay 2 gold", "I offer him three silver").
_COIN_CLAUSE_RE = re.compile(
    r"\b(?:coins?|gold|silver|copper|money|payment|purse|credits?|crowns?|scrip|cash)\b", re.I
)
_INPUT_SPEND_RE = re.compile(r"\b(?:pay\w*|paid|buy\w*|bought|purchas\w*)\b", re.I)
# A pay the line says it does not make: "without paying", "I don't pay", "instead of paying".
_NO_PAY_RE = re.compile(
    r"\b(?:without|not|never|no|instead\s+of|rather\s+than|refus\w*\s+to|don['’]t|won['’]t|didn['’]t)\s+"
    r"(?:\w+\s+)?(?:pay\w*|paid|buy\w*|bought|purchas\w*)\b",
    re.I,
)
# Movement the player did not state (playtest #76, T4: "as you make your way
# to the general store" after "Use your lantern to peer into the shadows").
_PLAYER_FOLLOW_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>follow(?:s|ed)?|make\s+your\s+way|made\s+your\s+way|"
    r"head(?:s|ed)?\s+(?:to|toward|towards|for|back|out|off|into|inside|down|up|over)|"
    r"walk(?:s|ed)?\s+(?:to|toward|towards|into|out|over|back|away|off|inside|through)|"
    # "You step toward the storage room" after Griselda's directions walked
    # the player on and met the guildmaster for them (8B run 148, T60).
    r"step(?:s|ped)?\s+(?:into|out|inside|outside|back\s+into|through|toward|towards|to|closer\s+to|up\s+to|over\s+to|across)|"
    r"leave|leaves|left\s+(?:the|for)|set(?:s)?\s+off|push(?:es|ed)?\s+(?:on|forward|onward|ahead)|"
    # "As you turn to leave, Hubert adds ..." (8B run 13, T2).
    r"(?:turn(?:s|ed)?|start(?:s|ed)?|begin|began)\s+to\s+(?:leave|go)|make\s+to\s+(?:leave|go)|made\s+to\s+(?:leave|go)|"
    r"go\s+(?:to|into|back|out|inside)|return(?:s|ed)?\s+to|cross(?:es|ed)?\s+(?:to|over|the)|"
    # 7B run 20, T4: "You thank her and move toward the Harbour Office".
    r"mov(?:e|es|ed)\s+(?:to|toward|towards|into|over|across|through|off)|"
    r"(?:stroll|wander|hurr(?:y|ies|ied)|amble|trudge|stride|strode)(?:s|ed)?\s+(?:to|toward|towards|into|over|across|off|down|up|back)|"
    r"make\s+for|made\s+for|go\s+over\s+to)\b",
    re.I,
)
# Live gate N1 (g2 t3): "You press your palm against it, and the ground beneath
# shudders" after "I crouch and examine the symbols". Working a mechanism, a
# door or a lever changes the world; the player chooses that. "You press on"
# is walking, not working anything.
_PLAYER_MANIPULATE_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>(?:press(?:es|ed)?|push(?:es|ed)?)"
    r"(?!\s+(?:on|onward|onwards|forward|ahead|through|deeper|further|past|your\s+way)\b)|"
    r"pull(?:s|ed)?|pr(?:y|ies|ied)|twist(?:s|ed)?|"
    r"yank(?:s|ed)?|insert(?:s|ed)?|wedge[sd]?|lever(?:s|ed)?|force[sd]?)\b",
    re.I,
)
# The player's line already works something: "I try to open the door" covers "You push the door".
_INPUT_MANIPULATE_RE = re.compile(
    r"\b(?:press\w*|push\w*|pull\w*|pr(?:y|ies|ied)|prise\w*|twist\w*|yank\w*|insert\w*|wedge\w*|lever\w*|"
    r"forc\w*|open\w*|use|uses|using|used|touch\w*|try|tries|tried|activat\w*|turn\w*|work\w*|operat\w*|"
    r"put|puts|place[sd]?|placing|lift\w*|tap|taps|tapp\w*|knock\w*|unlock\w*)\b",
    re.I,
)
_INPUT_SPEECH_RE = re.compile(
    r"[\"\u201c\u201d?]|\b(?:say|ask|tell|reply|answer|respond|shout|call|whisper|greet|thank|agree|promise|talk|speak)\w*\b"
    r"|^[A-Z][\w'\u2019-]*(?:\s+[A-Z][\w'\u2019-]*)?,",
)
_TAKE_PERCEPTION_RE = re.compile(
    rf"\b(?:take[sn]?|took|taking)\s+{_TAKE_PERCEPTION_TAIL}\b",
    re.I,
)
# One take vocabulary (review of #30/#42). The drop pass used to read "I forage
# for berries" as no take and delete "You pocket a handful of ripe berries",
# while the grant gate read the same line as a take and granted the berries:
# the item arrived and the prose that showed it was gone. Both now ask this.
_PLAYER_TAKE_INTENT_RE = re.compile(
    r"\b(?:buy|buys|buying|bought|purchas\w*|loot\w*|"
    r"pick(?:s|ed|ing)?\s+up|pick(?:s|ed|ing)?\s+(?:\w+\s+){1,3}up|"
    r"take|takes|taking|taken|took|steal|steals|stealing|stole|stolen|"
    r"craft\w*|forag\w*|harvest\w*|receiv\w*|accept\w*|gift\w*|reward\w*|claim\w*|trad(?:e|es|ed|ing)|"
    r"grab\w*|pocket\w*|gather\w*|collect\w*|scaveng\w*|(?:catch(?:es|ing)?|caught)\s+(?:the|a|an|it|them|that|this)\b(?!\s+(?:eye|eyes|glimpse|sight|look|whiff|scent|smell|hint|word|words|sound|drift|gist|name|breath|wind|tide|current|light|sun|edge|tail|end|mood|tone|attention|meaning|thread)\b)|(?<!the\s)(?<!['’]s\s)(?<![“\x22])(?<!of\s)(?<!some\s)(?<!any\s)(?<!no\s)salvag(?:e|es|ed|ing)\b(?![.!?])(?!\s+(?:guild|yard|crew|rights|contracts?|jobs?|work|boats?|hooks?|debts?|shares?|board|tally\w*|master|men|rats?))|snatch\w*|"
    # Keeping a duty or a state is no take: "I keep the lookout" let a GRANT
    # through as asked for (8B run 145, T41).
    r"keep(?:s|ing)?\s+(?:it|them|the|this|that|these|those)\b"
    r"(?!\s+(?:lookout|watch|guard|vigil|post|peace|faith|pace|time|course|distance|silence|calm|company|counsel|"
    r"word|promise|eye|eyes|head|quiet|temper|balance|footing|bearing|line\s+tight|rope\s+tight)\b)|"
    # Lifting a thing out of where it lies: "I reach into the hollow and lift
    # out whatever is glinting" refused the ring it lifted (8B run 57, T7).
    r"lift(?:s|ed|ing)?\s+(?:[\w'’-]+\s+){0,3}?out\b|fish(?:es|ed|ing)?\s+(?:[\w'’-]+\s+){0,3}?out\b|"
    r"pull(?:s|ed|ing)?\s+(?!(?:myself|me|ourselves|us)\b)(?:[\w'’-]+\s+){1,3}?(?:out|free)\s+(?:of|from)\b|"
    # Putting a thing away in one's own pack is taking it (8B run 18, T3: "I
    # coil the chain section and stow it in my pack" kept nothing).
    r"stow(?:s|ed|ing)?\b|(?:tuck|slip|put|place|drop|shove|stuff)(?:s|ed|ped|ing)?\s+(?:[\w'’-]+\s+){1,4}?"
    r"(?:in|into|inside)\s+my\s+(?:pack|bag|satchel|pouch|pocket|sack|coat|belt|tunic)\b|"
    # Holding a hand out for something is asking to be given it (7B run 32,
    # T3: "I hold out my hand for the tally sticks" and Maud "hands you the
    # sticks"; nothing reached the pack).
    r"(?:hold|holds|holding|held|put|puts|putting|stretch\w*|reach\w*)\s+out\s+(?:my|a|an|both)\s+(?:hand|hands|palm)\s+for\b|"
    # Asking to buy (playtest #96): "ask Finnian if he'd sell me a whetstone.
    # I'll pay 2 gold for it" asked for the whetstone, and the gain was refused.
    r"sell(?:s|ing)?\s+(?:me|us)\b|pay(?:s|ing)?\s+(?:[\w']+\s+){0,4}for\b|"
    # Searching for something to carry off asks for what turns up (7B run 7,
    # T6): "dig at the mud ... looking for anything metal worth hauling back"
    # refused the rusty tool handle the dig found (also run 5, T57).
    # "anything worth the haul" asks the same (8B run 24, T3).
    r"worth\s+(?:the\s+)?(?:haul|tak|keep|sell|salvag|carr|pocket|bring)\w*\b"
    r"(?!\s+(?:a\s+|the\s+)?(?:risk|chance|time|trouble|look|trip|walk|wait)s?\b)|"
    # 7B run 9, T2: "probing the mud ... looking for anything solid worth
    # digging out" was read as no take, and the finds were cut as decisions.
    r"worth\s+dig\w*\s+(?:out|up)\b|"
    r"haul(?:s|ed|ing)?\s+(?:[\w']+\s+){0,3}(?:back|home|off|away)\b|"
    # 7B run 17, T4: "working the rusted iron loose with both hands" refused the
    # iron as taken unasked; freeing a thing is taking it.
    r"(?:work|works|working|worked|pry|pries|prying|pried|prise|prising|prised|lever\w*|wrench\w*|"
    r"tug|tugs|tugging|tugged|yank\w*|pull|pulls|pulling|pulled)\s+"
    r"(?!(?:myself|yourself|himself|herself|themselves|ourselves)\b)(?:[\w']+\s+){1,5}?(?:loose|free)\b|"
    r"(?:dig|digs|digging|dug|search\w*|rummag\w*|root(?:s|ing)?\s+(?:around|about|through)|sift\w*|"
    r"prob(?:e|es|ed|ing)|pok(?:e|es|ed|ing)|scour\w*|"
    r"forag\w*|comb(?:s|ing)?\s+through)\b[^.!?\n]{0,60}?\bfor\s+(?:anything|something|whatever|any)\b|"
    # A search of a place asks for what it holds: "crawl into the hull ... and
    # search the hold the salvagers left alone" found a bundle of papers under a
    # beam, refused as taken unasked and cut from the prose (8B run 148, T54).
    r"(?:search|searches|searched|searching|sift|sifts|sifted|sifting|rummag\w*|scour\w*|comb(?:s|ed|ing)?\s+through|"
    r"dig|digs|digging|dug|ransack\w*|turn(?:s|ed|ing)?\s+(?:over|out))\s+"
    r"(?:through\s+|in\s+|under\s+|behind\s+|around\s+|about\s+|into\s+)?(?:the|this|that|each|every|its|their|his|her)\s+"
    r"(?!(?:crowd|faces|horizon|sky|skyline|street|streets|room\s+for)\b)[a-z][\w'’-]*\b|"
    # Bringing up or back whatever is there asks for what comes up: "bring up
    # whatever the guild's token was meant to open" found a box of coins, a
    # compass and an envelope, refused as taken unasked and cut from the prose
    # (8B run 149, T23).
    r"(?:bring|brings|bringing|brought|haul\w*|carry|carries|carrying|fetch\w*|retriev\w*|recover\w*|salvag\w*|raise|raises|raising)\s+"
    r"(?:up|out|back|ashore|to\s+the\s+surface)\s+(?:whatever|what|anything|something|any|all|everything)\b)",
    re.I,
)
# Not asking to buy: "a sunken cargo needs a crew I can't pay for" (7B run 7,
# T2) let a GRANT of "deck work" through as a purchase.
_NEGATED_PAY_RE = re.compile(
    r"\b(?:can['’]?t|cannot|won['’]?t|couldn['’]?t|don['’]?t|not|never)\s+(?:afford\s+to\s+)?"
    r"pay(?:s|ing)?\s+(?:[\w']+\s+){0,4}for\b",
    re.I,
)


def player_take_intent(player_text: str) -> bool:
    """True when the player's own words ask to take, buy, make or receive something."""
    text = _NEGATED_PAY_RE.sub(" ", _TAKE_PERCEPTION_RE.sub(" ", str(player_text or "")))
    text = _SOMEONE_ELSE_TAKES_RE.sub(" ", text)
    text = _IT_TAKES_RE.sub(" ", text)
    text = _ACCEPTS_AN_OFFER_RE.sub(" ", text)
    return bool(_PLAYER_TAKE_INTENT_RE.search(text))


# Agreeing to work is no take of things: "I accept the salvage run" read as
# asking to take, and a boat from the cut part of the scene went in the pack
# (8B run 98, T4).
_ACCEPTS_AN_OFFER_RE = re.compile(
    r"\b(?:accept|accepts|accepted|agree\s+to|take\s+on|took\s+on|taking\s+on)\s+(?:the|this|that|your|a|an)\s+"
    r"(?:[\w'’-]+\s+){0,3}?(?:job|work|run|offer|deal|terms|contract|task|errand|haul|bargain|price)s?\b",
    re.I,
)


# A thing or another person doing the verb is not the player taking (7B run 10,
# T5: "working each edge until it takes a hair off my arm" counted as asking to
# take, and the knives the player sharpened for Jehane went into the pack).
_IT_TAKES_RE = re.compile(
    r"\b(?i:it|he|she|they|that|this|which|each|one)\s+(?:\w+ly\s+)?"
    r"(?i:takes|took|buys|bought|steals|stole|grabs|grabbed|pockets|pocketed|collects|collected|gathers|gathered|"
    r"receives|received|accepts|accepted|trades|traded|claims|claimed)\b"
    # "what work he'll take against my debt" is the tallyman's taking (8B run
    # 81, T1: it read as the player's, and a second reckoner went in the pack).
    r"|\b(?i:he|she|they|you|it)(?:['’]ll|['’]d|\s+will|\s+would|\s+might|\s+may|\s+can|\s+could)\s+"
    r"(?i:take|buy|accept|claim|trade|collect)\b"
)


# Asking who else buys is not buying (7B run 9, T4: "Hal, who in Saltmarrow
# buys old coins - and who pays fair for them?" read as the player taking).
_SOMEONE_ELSE_TAKES_RE = re.compile(
    r"\b(?:who|whoever|anyone|anybody|someone|somebody|nobody|which\s+\w+)\s+(?:[\w'’]+\s+){0,3}?"
    r"(?:buys|takes|trades|collects|pays|deals\s+in|wants|would\s+(?:buy|take|pay))\b"
    # The one asked: "Do you ever buy old clay pots or jars out of the flats?"
    # put a clay pot in the pack (8B run 12, T1).
    r"|\b(?:do|does|did|would|will|can|could|might)\s+(?:you|he|she|they|your\s+\w+)\s+(?:\w+\s+)?"
    r"(?:buy|collect|want|deal\s+in)\b",
    re.I,
)


_INPUT_MOVE_RE = re.compile(
    r"\b(?:go|goes|went|head\w*|walk\w*|follow\w*|after|lead\w*|move\w*|travel\w*|run|ran|chase\w*|track\w*|"
    r"pursue\w*|come|came|leave|return\w*|enter\w*|cross\w*|climb\w*|hurry|press\s+on|continue\w*)\b",
    re.I,
)
_WORLD_TAIL_RE = re.compile(
    r",\s+(?:and|but)\s+(?P<tail>(?!you\b)(?:he|she|they|it|the|a|an|his|her|their|(?-i:[A-Z][\w'\u2019-]+))\b.*)$",
    re.I | re.S,
)
# Review of #30 (live B g1 t3): "You pick it up, turning it over in your hand,
# and notice the faint etching of a symbol on its shaft" after "I examine the
# cracked earth". The pickup was not asked for; the etching is what the search
# found, and the turn's claim and topic stand on it. When the player's half of
# a sentence goes, a perception half after it stays.
_PERCEPTION_TAIL_RE = re.compile(
    r"(?:,\s*|\s+)(?:and|then|before)\s+(?:you\s+)?(?P<tail>(?:notice[sd]?|see|saw|spot(?:s|ted)?|"
    r"find|finds|found|discover(?:s|ed)?|glimpse[sd]?|make\s+out|catch\s+sight\s+of|hear|heard|smell|smelled)\b.*)$",
    re.I | re.S,
)
# A perception or search act asks what the player learns. "You realize one of
# them is the innkeeper" after "I listen at the door" is the answer to that act,
# not a thought the draft invented for the player. Wondering, deciding and
# feelings stay the player's own whatever the act.
_INPUT_PERCEIVE_RE = re.compile(
    r"\b(?:listen\w*|examin\w*|read|reads|reading|search\w*|stud(?:y|ies|ied|ying)|watch\w*|look\w*|"
    r"inspect\w*|check\w*|peer\w*|observ\w*|investigat\w*|scan|scans|scann\w*|survey\w*|scrutini[sz]\w*|"
    r"eavesdrop\w*|overhear\w*|sniff\w*|smell\w*|explor\w*|decipher\w*|translat\w*|analy[sz]\w*|"
    r"spy|spies|spying|scout\w*|recall\w*|remember\w*|think\s+back)\b",
    re.I,
)
_ASKS_OWN_PAST_RE = re.compile(
    r"\b(?:what|where|who|when|how|which)\s+(?:did|had|was|were)\s+I\b|\b(?:do|can)\s+I\s+(?:remember|recall)\b|"
    r"\btry\s+to\s+(?:remember|recall)\b",
    re.I,
)
_PERCEPTION_PAYOFF_RE = re.compile(r"^(?:reali[sz]e|know|knew|understand|understood|remember|recall|suspect)", re.I)
# "As the cart rolls past, you nod" cut at the comma ships "As the cart rolls
# past." A head that opens on a subordinator has no main clause of its own.
_SUBORDINATE_HEAD_RE = re.compile(
    r"^\s*(?:as|when|whenever|while|whilst|before|after|if|though|although|even\s+though|once|until|till|"
    r"since|because|unless|as\s+soon\s+as)\b",
    re.I,
)
from app.narration_pipeline import NOT_AFTER_TITLE as _NOT_AFTER_TITLE  # "Dr. Beth" is one sentence (#29)

_ACT_SENTENCE_SPLIT_RE = re.compile(_NOT_AFTER_TITLE + r"(?:(?<=[.!?])|(?<=[.!?][\"\u201d\u2019]))\s+")


def _verb_in_input(verb: str, own: str) -> bool:
    word = re.findall(r"[a-z]+", verb.lower())
    if not word:
        return False
    lemma = word[0]
    if len(lemma) > 4:
        lemma = re.sub(r"(?:ded|ned|ged|bed|ted|ed|ing|es|s)$", "", lemma)
    stem = lemma[:5]
    return bool(re.search(rf"\b{re.escape(stem)}", own.lower()))


# Physical work the player's own line declares (Saltmarrow #97). The draft
# writes that work out in its own words: "ring it. Hard." becomes "You pull.
# You pull harder."; "haul Wat's cart up the stairs" becomes "You take the
# shafts."; "pin them up on the tally board" becomes "You take the nails out ...
# and put your mother's figures up". Those are the player's acts, not new ones.
_INPUT_WORK_RE = re.compile(
    r"\b(?:haul|lift|carr(?:y|ie)|wheel|push|pull|drag|tow|ring|row|climb|crawl|tie|tying|knot|feed|lower|hoist|"
    r"raise|pin|nail|hang|post|wedge|lever|dig|build|mend|fix|repair|hammer|lash|coil|untie|test|spread|swim|wade|"
    r"heave|brace|cut|saw|lay|put|place|hold|grip|grab|take|took|lean|limp|scrambl|stretch|bail|scrub|sweep|"
    r"chalk|write|mark|light|strike|stack|load|unload|drain|tip|turn|winch|crank|wind)\w*",
    re.I,
)
# Plain effort verbs: how any physical work gets done.
_EFFORT_VERBS = frozenset({
    "pull", "pulls", "push", "pushes", "heave", "heaves", "haul", "hauls", "lean", "leans", "twist", "twists",
    "strain", "strains", "brace", "braces", "grip", "grips", "crawl", "crawls", "inch", "inches", "feed", "feeds",
    "test", "tests", "work", "works", "wrestle", "wrestles", "shove", "shoves", "lift", "lifts", "drag", "drags",
})
# Taking hold of a part of the work is the work ("You take the shafts", "you take the other").
_WORK_PART_RE = re.compile(
    r"^(?:take|takes|grab|grabs|seize|seizes)\s+(?:the\s+|one\s+|a\s+)?(?:other|shafts?|oars?|rope|line|end|"
    r"handles?|rungs?|weight|strain|stern|bow|tiller|helm|pole|front|back|side|corner)\b",
    re.I,
)
# Doing the opposite of the stated work is still an invented act.
_CONTRARY_VERBS = frozenset({
    "leave", "leaves", "drop", "drops", "abandon", "abandons", "refuse", "refuses", "ignore", "ignores",
    "release", "releases", "throw", "throws", "toss", "tosses", "hide", "hides", "pocket", "pockets", "keep", "keeps",
})
_WORK_STOPWORDS = frozenset({
    "with", "from", "into", "onto", "over", "under", "that", "this", "then", "they", "them", "their", "there",
    "what", "when", "where", "your", "have", "just", "back", "down", "along", "around", "again", "before", "after",
    "until", "while", "each", "every", "other", "another", "toward", "towards", "through", "about", "like",
    "will", "would", "could", "should", "still", "only", "very", "hard", "yours", "mine", "here",
})


def _work_words(text: str) -> set[str]:
    return {w[:4] for w in re.findall(r"[a-z]+", str(text or "").lower()) if len(w) >= 4 and w not in _WORK_STOPWORDS}


def _carries_out_stated_work(rest: str, clause: str, own: str) -> bool:
    """`rest` ("pull harder.", "take the shafts.") does the physical work the player's line declares."""
    if not own or not _INPUT_WORK_RE.search(own):
        return False
    verb = (re.findall(r"[a-z]+", rest.lower()) or [""])[0]
    if not verb or verb in _CONTRARY_VERBS:
        return False
    if _WORK_PART_RE.match(rest.strip()):
        return True
    # "You pull harder" is the stated work; "you push the door open" after
    # "push the lantern into the passage" works another thing (7B #97, T81).
    if verb in _EFFORT_VERBS:
        return _works_what_player_named(rest, verb, own)
    return bool(_work_words(rest[len(verb):]) & _work_words(own))


# Work done for someone or on something the player never chose (7B Saltmarrow
# #97, T26: "You assist Hargrave in mending his net" after "I go down to the
# dock to find old Hargrave"). The world may ask for help; the player decides.
_PLAYER_LABOR_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>assist(?:s|ed)?|help(?:s|ed)?\s+(?!yourself\b)|aid(?:s|ed)?|lend(?:s)?\s+a\s+hand|lent\s+a\s+hand|"
    r"mend(?:s|ed)?|repair(?:s|ed)?|patch(?:es|ed)?|scrub(?:s|bed)?|polish(?:es|ed)?|clean(?:s|ed)?\s+(?:the|his|her|their|a)\b|"
    r"haul(?:s|ed)?|load(?:s|ed)?|unload(?:s|ed)?|cook(?:s|ed)?|tend(?:s|ed)?\s+(?:to\s+)?(?:the|his|her|their)\b|"
    r"gut(?:s|ted)?|row(?:s|ed)?\s+(?:the|out|across|toward|towards))",
    re.I,
)
# Setting to a job (7B run 7, T3: "You begin to gather debris and sweep the
# floor" after the player only asked what it paid). The player's own line
# starting work, or naming the work's verb, covers it.
_PLAYER_BEGIN_WORK_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?:begin|begins|began|start|starts|started|set\s+about|sets\s+about)\s+"
    r"(?:to\s+(?P<v>[a-z]+)|(?P<g>[a-z]+ing))\b"
    r"|^(?:set|sets|get|gets|got|go|goes|went)\s+to\s+work\b",
    re.I,
)
_INPUT_START_WORK_RE = re.compile(
    r"\b(?:start|starting|begin|beginning|get\s+to\s+work|set\s+to\s+work|work(?:ing)?\s+on|i'll\s+do\s+it|"
    r"i'll\s+take\s+(?:it|the\s+job|the\s+work))\b",
    re.I,
)
# Opening, lifting or unlocking a thing works it (T81: "You push the door open
# ... you lift the lid ... You open the journal" after squeezing through a passage).
_PLAYER_OPEN_RE = re.compile(
    rf"^{_ACT_ADVERBS}(?P<v>open(?:s|ed)?|lift(?:s|ed)?|unlock(?:s|ed)?|unlatch(?:es|ed)?|unwrap(?:s|ped)?|"
    r"unroll(?:s|ed)?|unfold(?:s|ed)?|untie[sd]?|unseal(?:s|ed)?|unbolt(?:s|ed)?)\s+(?=the|a|an|his|her|their|its|it|one|that|this)\b",
    re.I,
)
_RETURN_MOVE_RE = re.compile(
    r"^(?:\w+ly\s+){0,2}(?:return(?:s|ed)?|head(?:s|ed)?\s+back|walk(?:s|ed)?\s+back|go\s+back|went\s+back|turn(?:s|ed)?\s+back|"
    r"retrace[sd]?|make\s+your\s+exit|made\s+your\s+exit|take\s+your\s+leave|took\s+your\s+leave)\b",
    re.I,
)
_INPUT_RETURN_RE = re.compile(r"\b(?:back|return\w*|leave|leaving|exit\w*|home|retrac\w*|out\s+of)\b", re.I)
_OBJECT_GLUE = frozenset({"the", "a", "an", "his", "her", "their", "its", "it", "them", "one", "that", "this", "your", "my"})
_OBJECT_PREPOSITIONS = frozenset({
    "against", "across", "beside", "behind", "beneath", "below", "above", "upon", "inside", "outside", "off", "out",
    "for", "get", "got", "gets", "set", "make", "makes", "made", "keep", "free", "loose", "open", "shut", "up", "down",
})
_BODY_WORDS = frozenset({
    "hand", "hands", "palm", "palms", "fingers", "finger", "arm", "arms", "leg", "legs", "foot", "feet", "knee", "knees",
    "shoulder", "shoulders", "back", "side", "weight", "body", "head", "elbow", "elbows", "hip", "hips", "grip",
    "breath", "way", "footing", "balance", "good", "bad", "free", "left", "right", "whole",
})


def _object_words(rest: str, verb: str) -> set[str]:
    """Content words of the thing an act works, up to the clause end."""
    after = rest.strip()[len(verb):] if rest.strip().lower().startswith(verb.lower()) else rest
    after = re.split(r"[,.;:!?—]|\b(?:and|but|then|as|while|until|with)\b", after, maxsplit=1)[0]
    # Only a noun phrase is an object ("pull harder" works nothing new), and
    # the player's own body is not one ("press your palm against the
    # indentation" works the indentation; "get the other leg up" is the climb).
    low = after.lower()
    if not re.search(r"\b(?:the|a|an|his|her|their|its|one|that|this|your)\b", low):
        return set()
    return {
        w[:5]
        for w in re.findall(r"[a-z]+", low)
        if len(w) >= 3 and w not in _OBJECT_GLUE and w not in _WORK_STOPWORDS and w not in _BODY_WORDS
        and w not in _OBJECT_PREPOSITIONS
    }


def _works_what_player_named(rest: str, verb: str, own: str) -> bool:
    """The act's object is one the player's line names (or no object is named)."""
    words = _object_words(rest, verb)
    if not words:
        return True
    own_words = {w[:5] for w in re.findall(r"[a-z]+", own.lower()) if len(w) >= 3}
    return bool(words & own_words)


def _invented_thanks(rest: str, own: str) -> bool:
    """Thanks the player never gave, at the start of ``rest``: words put in their mouth.

    7B run 36, T2: "You thank Emrys for the information and continue to observe
    the boat" after a question.
    """
    return bool(re.match(r"^(?:\w+ly\s+)?thank(?:s|ed)?\s+(?!you\b)", rest, re.I)) and not re.search(
        r"\bthank|\bthanks\b|\bcheers\b|\bobliged\b|\bgrateful\b", str(own or ""), re.I
    )


def _player_clause_invented(rest: str, clause: str, own: str, player_input: str) -> str:
    """The family of an invented player act at the start of `rest`, or ""."""
    family = _player_clause_family(rest, clause, own, player_input)
    # A walk is not "the stated work" because it shares a word with the line
    # (7B run 11, T2: "The notice board by the inn" excused "You make your way
    # to the board" after the player said "I stay where I am"); _walk_asked
    # decides walks.
    if family in {"manipulation", "taking", "labor"} and _carries_out_stated_work(rest, clause, own):
        return ""
    return family


_RETURN_TO_WORK_RE = re.compile(
    r"^(?:\w+ly\s+){0,2}return(?:s|ed)?\s+to\s+(?:the|your|what)\s+(?:task|tasks|work|job|chore|sorting|count|"
    r"counting|ledger|business|matter|conversation|thoughts?|you\s+were)\b",
    re.I,
)
# The player's line says they stay put (7B run 11, T2: "I stay where I am by
# the stable"): any walk the prose gives them is its own.
_STAY_PUT_RE = re.compile(
    r"\b(?:i\s+)?(?:stay|stays|remain|remains|wait|waits)\s+(?:where\s+i\s+am|right\s+here|here|put|by|at|in|beside|on)\b"
    r"|\bi\s+(?:don'?t|do\s+not)\s+(?:move|go|leave)\b",
    re.I,
)
_WALK_FOLLOWS_SOMEONE_RE = re.compile(
    r"\b(?:follow\w*|after\s+(?:him|her|them)|with\s+(?:him|her|them)|alongside)\b", re.I
)
_WALK_LEAVES_RE = re.compile(r"^(?:\w+ly\s+){0,2}(?:leave|leaves|left|exit|exits|exited|step\s+out|head\s+out)\b", re.I)
# A destination naming a building or a proper name is a place someone chose.
# A board, a counter or an office inside the place the player went is not
# (run 7, T1: "head for the salvage yard to see what the overseer has posted",
# then "You head towards the notice board").
_WALK_PLACE_DEST_RE = re.compile(
    r"\b(?:inn|tavern|alehouse|pub|yard|hall|market|shop|store|forge|smithy|stable|stables|house|"
    r"temple|chapel|church|mill|bakery|chandlery|warehouse|dock|docks|harbou?r|quay|wharf|gate|square|keep|tower)s?\b"
    r"|(?<![.!?]\s)\b[A-Z][a-z]{2,}",
)


def _walk_asked(rest: str, own: str) -> bool:
    """The player's line asks for the walk in ``rest`` ("head towards the Leaning Spindle ...")."""
    narrated = _SCENE_QUOTE_RE.sub(" ", str(own or ""))
    if _STAY_PUT_RE.search(narrated):
        return False
    verb = (re.findall(r"[a-z]+", rest.lower()) or [""])[0]
    # The player's own walking verb ("I step outside", 7B run 5 T56).
    if verb and _verb_in_input(verb, narrated):
        return True
    if not _INPUT_MOVE_RE.search(narrated):
        return False
    if _WALK_FOLLOWS_SOMEONE_RE.search(narrated):
        return True
    # Leaving names where the player was, not where they go (run 5, T45:
    # "You leave the Salvage Yard and head north ... to the cottage").
    if _WALK_LEAVES_RE.match(rest):
        # Unless the place left is where the line goes: "walk up ... to the
        # salvage guild's tally house to ask" then "You leave the tally house"
        # (8B run 49, T1).
        left = re.split(r"[.,;:!?]", rest[_WALK_LEAVES_RE.match(rest).end():], maxsplit=1)[0]
        goes_to = " ".join(m.group(1) for m in re.finditer(
            r"\b(?:to|into|toward|towards|for)\s+(?:the\s+)?([^.,;:!?]{3,60}?)(?=\s+(?:to|and|before|so)\b|[.,;:!?]|$)",
            narrated, re.I))
        heads = [w for w in _cut_words(left) if len(w) >= 4]
        return not (heads and set(heads) <= _cut_words(goes_to))
    # Going somewhere is not going anywhere (7B run 11, T1): a walk to a place
    # the player never named, which someone else suggested, is the prose's.
    m = _PLAYER_FOLLOW_RE.match(rest)
    dest = re.split(r"[.,;:!?]", rest[m.end():] if m else rest, maxsplit=1)[0]
    if not _WALK_PLACE_DEST_RE.search(dest):
        return True
    # A place named only in the player's own speech is not a walk request (7B
    # run 20, T4: "Where do I find this Thaddeus, then - the harbour office?").
    return bool(_cut_words(dest) & _cut_words(narrated))


def _player_clause_family(rest: str, clause: str, own: str, player_input: str) -> str:
    # Curly apostrophes read as straight ones: "You don’t ask why he’s carrying
    # it" passed every "don'?t" pattern (8B run 3, T3; the 8B writes ’).
    rest, clause = rest.replace("’", "'"), clause.replace("’", "'")
    # "You've heard", "you're not ready": the contraction read as its words.
    rest = re.sub(r"^['’](ve|re|d|ll)\b", lambda m: {"ve": "have", "re": "are", "d": "would", "ll": "will"}[m.group(1).lower()],
                  rest, flags=re.I).lstrip()
    m = _PLAYER_COGNITION_RE.match(rest)
    if m:
        verb = m.group("v")
        if _verb_in_input(verb, own):
            return ""
        # The line asks about the player's own past: "What did I find down
        # there?" is answered by "You remember digging through the debris"
        # (7B run 5, T7).
        if re.match(r"(?:remember|recall)", verb, re.I) and _ASKS_OWN_PAST_RE.search(own):
            return ""
        if _PERCEPTION_PAYOFF_RE.match(verb) and _INPUT_PERCEIVE_RE.search(own):
            return ""
        return "thought"
    if _decided_for_player(clause, player_input):
        return "decision"
    m = _PLAYER_GESTURE_RE.match(rest)
    if m:
        return "" if _verb_in_input(m.group("v"), own) else "gesture"
    m = _PLAYER_SPEECH_ACT_RE.match(rest)
    if m:
        if not _INPUT_SPEECH_RE.search(own):
            return "speech"
        # Reporting the player's typed words is fine; a new question is not:
        # "You ask if it's dangerous, and she shrugs" after only "Where is the
        # guild digging?" (8B run 4, T4). With typed lines, the reported speech
        # has to share their words.
        typed = re.findall(r'["“]([^"”]+)["”]', str(player_input or ""))
        reported = re.match(r"^(?:\w+ly\s+)?(?:ask|asked|tell|told|say|said|mention|mentioned|explain|explained|add|added)\s+"
                            r"(?:\w+\s+)?(?:if|whether|about|that|why|how|what|where|when|who)\b(?P<what>.*)$", rest, re.I)
        if typed and reported:
            from app.narration_pipeline import content_stems

            # The whole line: "Then I ask her for a coil of rope" outside the quotes counts too.
            said = content_stems(str(player_input or ""))
            if len(content_stems(reported.group("what")) & said) < 2:
                return "speech"
        return ""
    m = _PLAYER_ACQUIRE_ACT_RE.match(rest)
    if m:
        if _PAY_VERB_RE.match(m.group("v")):
            return "" if (_INPUT_PAY_RE.search(own) or player_take_intent(own)) else "taking"
        return "" if player_take_intent(own) else "taking"
    # Going back from where the line went is a second journey (7B Saltmarrow
    # #97, T72: "set off there" also walked the player back to town).
    # "You return to the task at hand" goes back to work, not anywhere (7B run
    # 5, T55: cut there, the scene lost Warin handing over the agreed coin).
    if _RETURN_MOVE_RE.match(rest) and not _RETURN_TO_WORK_RE.match(rest):
        return "" if _INPUT_RETURN_RE.search(own) else "movement"
    m = _PLAYER_FOLLOW_RE.match(rest)
    if m and not _RETURN_TO_WORK_RE.match(rest):
        return "" if _walk_asked(rest, own) else "movement"
    m = _PLAYER_LABOR_RE.match(rest)
    if m:
        return "" if _verb_in_input(m.group("v"), own) else "labor"
    m = _PLAYER_BEGIN_WORK_RE.match(rest)
    if m:
        gerund = m.group("g") or ""
        verb = m.group("v") or (gerund[:-3] if len(gerund) > 5 else "")
        if (verb and _verb_in_input(verb, own)) or _INPUT_START_WORK_RE.search(own):
            return ""
        return "labor"
    m = _PLAYER_OPEN_RE.match(rest)
    if m:
        verb = m.group("v")
        if (_verb_in_input(verb, own) or _INPUT_MANIPULATE_RE.search(own)) and _works_what_player_named(rest, verb, own):
            return ""
        return "manipulation"
    # Playtest #97: "I'll pay 2 gold for it", then "You pull out two gold coins
    # and hand them over" is the payment the player offered, and the draft was
    # told to show it (trade_offer). Cutting it left "he takes the coins" with
    # no coins given.
    # "without paying" is no spend: the narrator then had the player hold up a
    # silver coin and pay for the loaf they took (staged full3, fighting T49).
    paying = _NO_PAY_RE.sub(" ", own)
    if _COIN_CLAUSE_RE.search(clause) and paying != own and not _INPUT_PAY_RE.search(paying):
        return "payment"
    if _COIN_CLAUSE_RE.search(clause) and (
        _INPUT_SPEND_RE.search(paying) or (_INPUT_PAY_RE.search(paying) and _COIN_CLAUSE_RE.search(paying))
    ):
        return ""
    m = _PLAYER_MANIPULATE_RE.match(rest)
    if m:
        # The line works something, so pressing or pulling that thing is its
        # act; working another thing is a new one (T81: "push the lantern into
        # the passage" did not cover "You push the door open").
        if (_verb_in_input(m.group("v"), own) or _INPUT_MANIPULATE_RE.search(own)) and _works_what_player_named(
            rest, m.group("v"), own
        ):
            return ""
        # "You press your palm against the archway, feeling the cold" while
        # examining it is the examining (review of #30). Only a press that
        # sets the world off in the same sentence is a new act.
        if _INPUT_PERCEIVE_RE.search(own) and not _WORLD_TAIL_RE.search(clause):
            return ""
        return "manipulation"
    return ""


_AS_YOU_LEAD_RE = re.compile(
    r"^\s*(?:as|when|while|just\s+as|once)\s+you\s+(?P<rest>[^,\"“”.!?]{3,80}),\s*"
    r"(?P<world>(?!you\b|your\b)[A-Za-z\"“].*)$",
    re.I | re.S,
)


def _tail_is_clause(tail: str) -> bool:
    """The world's half has its own subject and verb, not one more object of the
    player's cut verb: "You feel the pull of the water ..., and the knowledge
    that soon, the flats will flood again" left the sentence "The knowledge
    that soon, the flats will flood again." (8B run 11, T0)."""
    if re.match(r"(?:he|she|they|it)\b", tail, re.I):
        return True
    head = re.split(r"\b(?:that|which|who|whom|whose|where|of)\b", tail, maxsplit=1, flags=re.I)[0]
    # A relative clause without "that" ends the head for a guessed -s/-ed verb:
    # "the promise you made to the tides" has no verb of its own (8B run 40,
    # T1), while "The salvage you need to recover is deep" does.
    short = re.split(r"\b(?:you|we|I)\b", head, maxsplit=1, flags=re.I)[0]
    # "the brass tide-reckoner at your belt, its face never quite right" read
    # "its" as a verb (8B run 13, T0): function words ending in -s are not.
    not_verbs = {"its", "his", "hers", "this", "us", "as", "across", "perhaps", "towards", "always", "less", "unless",
                 "plus", "yes", "thus", "whereas", "besides", "afterwards", "sometimes"}
    words = re.findall(r"[A-Za-z'’-]+", head)[1:]
    guessed = re.findall(r"[A-Za-z'’-]+", short)[1:]
    return any(
        w.lower() in {"is", "are", "was", "were", "has", "have", "had", "will", "would", "can", "could", "does", "did"}
        for w in words
    ) or any(re.search(r"(?:[^s]s|ed)$", w.lower()) and w.lower() not in not_verbs for w in guessed)


def _strip_player_acts_from_sentence(sentence: str, own: str, player_input: str) -> tuple[str, str]:
    """(kept text, dropped text) for one sentence. Quoted sentences are never touched,
    except for an invented "As you ..." lead in front of the world's half."""
    # "As you turn to leave, Hubert adds, '...'" (8B run 13, T2): the player's
    # act rides in a lead clause; the world's half after it stays.
    lead = _AS_YOU_LEAD_RE.match(sentence)
    if lead and _player_clause_invented(lead.group("rest"), sentence, own, player_input):
        world = lead.group("world")
        return world[0].upper() + world[1:], sentence[: lead.start("world")].strip()
    if re.search(r'["\u201c\u201d]', sentence):
        return sentence, ""
    if _PLAYER_INNER_SUBJECT_RE.match(sentence):
        return "", sentence
    start = _PLAYER_CLAUSE_START_RE.match(sentence)
    family = _player_clause_invented(sentence[start.end():], sentence, own, player_input) if start else ""
    if not family and start and _invented_thanks(sentence[start.end():], own):
        family = "speech"
    if family == "speech":
        # Only the thanks goes: "You thank her and note the details: Madoc is
        # offering 50 copper" keeps the details (7B run 8, T3).
        # "and Percival" is a second person thanked, not a second act (run 13).
        joined = re.match(r"^(?:\w+ly\s+)?thank\w*\s+[^,;:]+?\s+and\s+(?:then\s+)?(?P<rest>(?-i:[a-z])[^\s]*\s.+)$",
                          sentence[start.end():], re.I | re.S)
        if joined:
            kept, gone = _strip_player_acts_from_sentence("You " + joined.group("rest"), own, player_input)
            return kept, (sentence[: start.end() + joined.start("rest")].strip() + " " + gone).strip()
        return "", sentence
    if family == "manipulation":
        # The world's half is what the invented press set off ("and the ground
        # beneath shudders"); it is not an answer to anything the player did.
        return "", sentence
    if family:
        # "You nod, and he gestures toward the shelves, where ..." : the
        # player's half goes, the world's answer stays.
        tail = _WORLD_TAIL_RE.search(sentence)
        if tail and len(tail.group("tail")) >= 25 and _tail_is_clause(tail.group("tail")):
            kept = tail.group("tail")
            return kept[0].upper() + kept[1:], sentence[: tail.start()].strip()
        seen = _PERCEPTION_TAIL_RE.search(sentence)
        if seen:
            kept, gone = _strip_player_acts_from_sentence("You " + seen.group("tail"), own, player_input)
            head = sentence[: seen.start()].strip()
            return kept, f"{head} {gone}".strip()
        return "", sentence
    for coord in _PLAYER_CLAUSE_COORD_RE.finditer(sentence):
        clause = sentence[coord.start():].lstrip(",;\u2014\u2013- ")
        rest = _pro_verb_as_asked(sentence[: coord.start()], sentence[coord.end():])
        if not _player_clause_invented(rest, clause, own, player_input):
            continue
        head = sentence[: coord.start()].rstrip(" ,;\u2014\u2013-")
        if len(head) < 20 or _SUBORDINATE_HEAD_RE.match(head):
            return "", sentence
        end = sentence.rstrip()[-1:]
        return head + (end if end in ".!?" else "."), sentence[coord.start():].strip()
    return sentence, ""


def _pro_verb_as_asked(head: str, rest: str) -> str:
    """ "and you do" read as the act it stands for: "He gestures for you to follow him, and
    you do" is the player following, which nobody asked for (8B run 55, T5)."""
    if not re.match(r"(?:do|did|comply|complied|obey|obeyed)\b", rest, re.I):
        return rest
    asked = re.search(r"\b(?:for|asks?|asked|tells?|told|motions?|motioned|beckons?|beckoned|waves?|waved|urges?|urged)"
                      r"\s+you\s+to\s+(?P<act>[a-z]+(?:\s+(?:him|her|them|me|it|the\s+\w+|inside|in|out|along|closer))?)",
                      head, re.I)
    if not asked:
        return rest
    tail = re.sub(r"^(?:do|did|comply|complied|obey|obeyed)\b", "", rest, flags=re.I)
    return asked.group("act") + tail


_KIN_NP_RE = re.compile(
    r"\byour\s+(?P<kin>mother|father|mum|mam|ma|da|dad|sister|brother|wife|husband|aunt|uncle|grandmother|grandfather|"
    r"daughter|son)\b",
    re.I,
)
_KIN_SHE = {"mother", "mum", "mam", "ma", "sister", "wife", "aunt", "grandmother", "daughter"}
_STRANDED_PRONOUN_RE = re.compile(r"\b(?P<p>she|he|her|him|his)\b(?P<after>\s+\S+)?", re.I)
_NOT_POSSESSED = {"as", "to", "and", "or", "in", "on", "at", "with", "for", "from", "into", "a", "an", "the", "away",
                  "back", "out", "up", "down", "off", "over", "that", "if", "again", "too", "alone"}


def _person_in_cut(cut: str) -> str:
    """The one person a wholly cut sentence held, "Name|she" style, or ""."""
    kin = _KIN_NP_RE.search(cut)
    if kin:
        word = kin.group("kin").lower()
        return f"your {word}|{'she' if word in _KIN_SHE else 'he'}"
    # "the Tally House" is a place, not a person (8B run 46, T2).
    cut = re.sub(r"\b[Tt]he\s+(?:[A-Z][\w'’]*\s*)+", "the place ", cut)
    names = [m.group(0) for m in re.finditer(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}(?:\s+[A-Z][a-z]{2,})?\b", cut)
             if m.group(0).split()[0].lower() not in {"you", "your", "the", "saltmarrow"}]
    return f"{names[0]}|" if len(set(names)) == 1 else ""


def _restore_stranded_referent(sentence: str, stranded: str) -> str:
    """The first he/she/her/him/his of the next kept sentence is the person the cut sentence held.

    8B run 15, T0: "You remember ... when your mother left ... and never
    returned" went as a thought, and "The salvage guild marked her as lost"
    was left pointing at no one (also run 4: "You turn back to Avelina ..."
    cut, then "... she says").
    """
    who, _, gender = stranded.partition("|")
    if not who or re.search(r"[\"“”]", sentence.split(" ", 1)[0]):
        return sentence
    m = _STRANDED_PRONOUN_RE.search(sentence)
    if not m:
        return sentence
    word = m.group("p").lower()
    if gender and ((gender == "she") != (word in {"she", "her"})):
        return sentence
    head = sentence[: m.start()]
    if re.search(r"[\"“]", head) and head.count('"') % 2 == 1:
        return sentence  # inside someone's line
    # Someone named before the pronoun is its referent: "Kael, the tallyman,
    # looks up from his ledger" became "from Tally House's ledger" (8B run 46, T2).
    if any(w not in {"The", "You", "Your", "A", "An", "It", "Its", "They", "Their", "He", "She", "His", "Her", "Then",
                     "But", "And", "As", "When", "Inside", "Outside"}
           for w in re.findall(r"\b[A-Z][a-z]{2,}\b", head)):
        return sentence
    after = (m.group("after") or "").strip().lower().strip(",.;:!?")
    if word == "his" or (word == "her" and after and after not in _NOT_POSSESSED):
        new = f"{who}'s"
    else:
        new = who
    if m.start() == 0 or re.search(r"[.!?]\s*$", head):
        new = new[0].upper() + new[1:]
    return sentence[: m.start()] + new + sentence[m.end("p"):]


def drop_invented_player_acts_text(text: str, player_input: str) -> tuple[str, list[str]]:
    """Remove unquoted clauses where "you" acts, thinks or decides beyond player_line.

    A decision that restates the player's own act with a reason they never
    gave ("You decide you need some bandages to patch up that nasty cut" on
    "i buy some bandages") goes, but only while the act it names is still told
    in the scene: never the only place the player's chosen act is shown.
    """
    own = player_line_of(player_input)
    kept, dropped = _drop_invented_player_acts_pass(text, player_input, own, frozenset())
    if not dropped:
        return kept, dropped
    said = _decision_words(own)
    left = _decision_words(kept)
    protect = frozenset(
        gone for gone in dropped
        if _decided_for_player(gone, player_input) and (_decision_words(gone) & said)
        and not (_decision_words(gone) & said & left)
    )
    if protect:
        kept, dropped = _drop_invented_player_acts_pass(text, player_input, own, protect)
    return kept, dropped


def _drop_invented_player_acts_pass(
    text: str, player_input: str, own: str, protect: frozenset[str]
) -> tuple[str, list[str]]:
    dropped: list[str] = []
    paragraphs = re.split(r"\n\s*\n", str(text or ""))
    out: list[str] = []
    for para in paragraphs:
        sentences = _ACT_SENTENCE_SPLIT_RE.split(para.strip())
        dropped_before = len(dropped)
        kept: list[str] = []
        stranded = ""  # the person a wholly cut sentence held
        # Inside someone's quotation across sentences: '"There's a job in the
        # docks. You'll need to recover a shipment ... The guild needs it by
        # midday."' lost its middle sentence as the player acting (8B run 127, T2).
        quote_open = False
        for sentence in sentences:
            if not sentence.strip():
                continue
            started_inside = quote_open
            marks = sentence.count('"') + sentence.count("“") + sentence.count("”")
            if marks % 2:
                quote_open = not quote_open
            if (started_inside and not re.search(r'["“”]', sentence)) or any(p in sentence for p in protect):
                kept.append(sentence.strip())
                stranded = ""
                continue
            keep, gone = _strip_player_acts_from_sentence(sentence, own, player_input)
            if gone:
                dropped.append(gone)
            if keep.strip():
                kept.append(_restore_stranded_referent(keep.strip(), stranded) if stranded else keep.strip())
                stranded = ""
            elif gone:
                stranded = _person_in_cut(gone)
        # An untouched paragraph keeps its own spacing.
        out.append(" ".join(kept) if len(dropped) > dropped_before else para.strip())
    return "\n\n".join(p for p in out if p.strip()), dropped


def _drop_invented_player_acts(turn: dict[str, Any], player_input: str, *, floor: int = 200) -> dict[str, Any]:
    """
    Apply drop_invented_player_acts_text to the narration (per segment when the
    turn has them), keep at least `floor` characters, and record the drop.
    """
    segments = turn.get("narration_segments")
    dropped: list[str] = []
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        new_segments = []
        for seg in segments:
            kept, gone = drop_invented_player_acts_text(str(seg.get("text") or ""), player_input)
            dropped.extend(gone)
            if kept.strip():
                new_segments.append({**seg, "text": kept})
        if not dropped:
            return turn
        joined = "\n\n".join(seg["text"] for seg in new_segments).strip()
        if len(joined) < floor:
            return turn
        turn["narration_segments"] = new_segments
        turn["narration"] = joined
    else:
        text = str(turn.get("narration") or "")
        kept, dropped = drop_invented_player_acts_text(text, player_input)
        if not dropped or len(kept.strip()) < floor:
            return turn
        turn["narration"] = kept.strip()
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [
            *made,
            f"Dropped {len(dropped)} sentence(s) or clause(s) where the narration acted, thought or decided for the player.",
        ]
    turn["_invented_player_acts"] = dropped
    return turn


def _decision_words(text: str) -> set[str]:
    return {
        w[:5]
        for w in re.findall(r"[a-z][a-z']+", str(text or "").lower())
        if len(w) > 2 and w not in _DECISION_STOPWORDS
    }


def _decided_for_player(sentence: str, player_input: str) -> bool:
    """True when the sentence commits the player to a choice their own line did not make."""
    if re.search(r'["\u201c\u201d]', sentence):
        return False
    match = _DECIDED_FOR_PLAYER_RE.search(sentence)
    if not match:
        return False
    if _DECISION_OPEN_RE.search(sentence[: match.start()]):
        return False
    own = re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0]
    if str(player_input or "").startswith("__"):
        own = ""
    if match.groupdict().get("accept"):
        # The player's own yes is theirs to see told: "I'll take it." then "You accept the offer."
        try:
            from app.quest_parser import player_accepts

            return not player_accepts(own)
        except Exception:
            return True
    chosen = _decision_words(sentence[match.end():])
    if not chosen:
        return True
    said = _decision_words(own)
    return len(chosen & said) * 2 < len(chosen)


def _decision_retells_own(sentence: str, player_input: str) -> bool:
    """A "you decide you ..." sentence (no "that") whose clause has words of the player's own line.

    The clause with its own "you" is the motive the narrator gave the act the
    player chose; it is decided for the player only in its reason.
    """
    if not _decided_for_player(sentence, player_input):
        return False
    match = _DECIDED_FOR_PLAYER_RE.search(sentence)
    if not match or not re.match(r"you\b", sentence[match.end():], re.I):
        return False
    own = "" if str(player_input or "").startswith("__") else re.split(r"\n\s*\n", str(player_input or ""), maxsplit=1)[0]
    return bool(_decision_words(sentence[match.end():]) & _decision_words(own))


def _drop_decided_choice(turn: dict[str, Any], player_input: str, *, floor: int = 200) -> dict[str, Any]:
    """Drop a closing sentence that decides for the player; segments follow the narration."""
    original = str(turn.get("narration") or "").rstrip()
    if not original:
        return turn
    text = original
    removed = 0
    for _ in range(2):
        starts = [m.end() for m in re.finditer(r"[.!?][\"\u201d')\]]*\s+", text)]
        if not starts:
            break
        cut = starts[-1]
        last = text[cut:].strip()
        if not last or not _decided_for_player(last, player_input):
            break
        candidate = text[:cut].rstrip()
        if len(candidate) < floor:
            break
        text = candidate
        removed += 1
    if not removed:
        return turn
    turn["narration"] = text
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments:
        rebuilt = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        if rebuilt:
            turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in rebuilt]
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [*made, "Dropped a closing sentence that made a choice for the player."]
    turn["_decision_trimmed"] = removed
    return turn


def _narration_voice_drift(turn: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    """Point-of-view check on a drafted turn. Returns the report, drift flag included."""
    try:
        from app.world import check_narrative_voice

        state = {
            "narrative_voice": context.get("narrative_voice"),
            "player": context.get("player") or {},
            "settings": context.get("settings") or {},
        }
        return check_narrative_voice(str(turn.get("narration") or ""), state)
    except Exception:
        return {"drift": False}


def _retry_narration_voice(
    context: dict[str, Any],
    player_input: str,
    turn: dict[str, Any],
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    Rewrite a third-person narration into second person, changing nothing else.

    Only fires on unambiguous drift (a full narration that never says "you"), so
    it costs one extra prose pass on the rare turn instead of every turn.
    """
    existing = str(turn.get("narration") or "")
    voice = context.get("narrative_voice") if isinstance(context.get("narrative_voice"), dict) else {}
    pronouns = voice.get("player_pronouns") if isinstance(voice.get("player_pronouns"), dict) else {}
    subject = str(pronouns.get("subject") or "they")
    obj = str(pronouns.get("object") or "them")
    possessive = str(pronouns.get("possessive") or "their")
    name = str(voice.get("player_name") or "").strip()
    instruction = "\n".join(
        [
            "Rewrite this scene in SECOND PERSON. Return ONLY the prose.",
            "No JSON. No headers. No markdown fences. No commentary. Just the scene text.",
            "",
            "The player character is addressed as \"you\" / \"your\" throughout.",
            (
                f"Replace every third-person reference to {name} with \"you\"."
                if name
                else "Replace every third-person reference to the player character with \"you\"."
            ),
            f"If another character speaks about the player, use {subject}/{obj}/{possessive}.",
            "Other characters keep their own names and pronouns exactly as written.",
            "",
            "Change nothing else: same events, same facts, same names, same [[CODE]] references,",
            "same order, same length. This is a person change, not a rewrite.",
            "",
            "Scene to convert:",
            existing[:4000],
        ]
    )
    raw = _chat_text(
        system_prompt,
        instruction,
        timeout=timeout,
        usage=usage,
        phase=phase,
        max_tokens=max(_turn_max_tokens(context, "draft"), DEFAULT_RESPONSE_TOKEN_CAP),
        trace=trace,
    )
    prose = _clean_retry_prose(raw)
    if len(prose.strip()) < max(200, int(len(existing.strip()) * 0.5)):
        raise LlmError("Voice retry returned too little prose to trust.")
    spliced = _splice_prose_into_turn(turn, prose)
    if _narration_voice_drift(spliced, context).get("drift"):
        raise LlmError("Voice retry came back in third person again.")
    return spliced


def _retry_short_narration(
    context: dict[str, Any],
    player_input: str,
    turn: dict[str, Any],
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cleaned_context = _clean_context_for_handoff(_compact_turn_context(context), f"{phase}_context_cleanup", trace)
    prompt = {
        "repair_task": "The previous turn JSON was valid but the player-visible narration was too short. Return a complete full turn JSON with deeper narration while preserving the same facts and state changes.",
        "current_narration_chars": _narration_char_count(turn),
        "minimum_narration_chars": _depth_floor(),
        "target_narration_chars": _depth_target(_depth_floor()),
        "maximum_narration_chars": MAX_TURN_NARRATION_CHARS,
        "world_turn_prompt": json.loads(build_user_prompt(cleaned_context, player_input)),
        "previous_turn": _turn_for_depth_retry(_clean_turn_for_handoff(turn, f"{phase}_previous_turn_cleanup", trace)),
        "rules": [
            "Return JSON only.",
            "Preserve scene_plan intent, existing entity references, player changes, inventory changes, events, gm_events, and turn_summary unless a contradiction must be corrected.",
            f"Expand narration_segments and narration to at least {_depth_floor()} visible characters, normally around {_depth_target(_depth_floor())}, and under {MAX_TURN_NARRATION_CHARS}.",
            "Add sensory detail, NPC reaction, immediate consequence, environmental pressure, and concrete choice context instead of padding or repeating text.",
            "For opening_scene or continue_scene, do not invent a player action.",
        ],
    }
    return _chat_json(
        system_prompt,
        json.dumps(prompt, ensure_ascii=True, separators=(",", ":")),
        timeout=timeout,
        usage=usage,
        phase=phase,
        max_tokens=max(_turn_max_tokens(context, "draft"), DEFAULT_RESPONSE_TOKEN_CAP),
        trace=trace,
    )


_HANDOVER_RE = re.compile(
    r"\b(?:hand(?:s|ed|ing)\s+(?:you|it|them|over)|give[sn]?\s+you|gave\s+you|giving\s+you|"
    r"offer(?:s|ed|ing)?\s+you|take\s+this|here,?\s+take|press(?:es|ed)?\s+[\w\s]{0,30}?into\s+your|"
    r"slip(?:s|ped)?\s+[\w\s]{0,30}?into\s+your|toss(?:es|ed)?\s+you|pays?\s+you|paid\s+you|"
    r"you\s+(?:take|accept|receive|pocket)\s+the|(?:sells?|sold)\s+you|in\s+exchange\s+for)\b",
    re.I,
)


def _expansion_adds_handover(original: str, expanded: str) -> list[str]:
    """Hand-over phrases in the expanded prose that the original prose did not contain."""
    before = {m.group(0).lower() for m in _HANDOVER_RE.finditer(str(original or ""))}
    added: list[str] = []
    for match in _HANDOVER_RE.finditer(str(expanded or "")):
        phrase = match.group(0).lower()
        if phrase not in before and phrase not in added:
            added.append(phrase)
    return added


_QUOTED_SPAN_RE = re.compile(r'\u201c([^\u201d]{2,})\u201d|"([^"]{2,})"')
_HUMAN_HEAD_NOUNS = (
    "man", "men", "woman", "women", "child", "children", "boy", "boys", "girl", "girls", "kid", "kids", "baby",
    "infant", "toddler", "leader", "elder", "elders", "stranger", "strangers", "guard", "guards", "soldier",
    "soldiers", "merchant", "merchants", "priest", "priestess", "mother", "father", "son", "daughter", "widow",
    "old-timer", "youth", "lad", "lass", "beggar", "beggars", "traveler", "traveller", "travelers", "travellers",
    "farmer", "farmers", "worker", "workers", "sailor", "sailors", "hunter", "hunters", "mercenary", "mercenaries",
    "officer", "officers", "clerk", "keeper", "innkeeper", "shopkeeper", "vendor", "vendors", "peddler",
)
_HUMAN_PLURALS = {"man": "men", "men": "man", "woman": "women", "women": "woman", "child": "children", "children": "child"}
# A NEW person arrives with an indefinite determiner: "One woman", "A child",
# "a man with a scar". "The shopkeeper" names someone already there under
# another word (live: the draft's "a man in his fifties ... the shop's owner").
_HUMAN_NOUN_RE = re.compile(
    r"\b(?:a|an|one|another|two|three|four|several|some)\s+(?:[\w'\u2019-]+\s+){0,2}?("
    + "|".join(re.escape(n) for n in _HUMAN_HEAD_NOUNS)
    + r")\b",
    re.I,
)
# A capital after a sentence end is not a name. The 8B prose ends sentences
# inside curly quotes ("Stay close." She turns) and joins them with ; : and
# dashes; each of those used to read the next "She" or "Somewhere" as a new name
# and threw the whole depth retry away.
_NAME_TOKEN_RE = re.compile(
    r"(?<![.!?\n\u201c\u201d\u2018\u2019\"'*;:\u2014\u2013)\]-]\s)(?<=\s)([A-Z][a-z][\w'\u2019-]+)"
)
# Closed-class words are never names, wherever a capital lands on them.
_NOT_NAME_WORDS = frozenset(
    "i you your yours he him his she her hers it its they them their theirs we us our ours "
    "this that these those there here then now when where while as and but or nor so yet for "
    "the a an some any no not one each every all both either neither "
    "somewhere somehow sometimes still even just only once again too also perhaps maybe".split()
)


def _speech_words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z']{3,}", text.lower())}


def _expansion_adds_people_or_speech(original: str, expanded: str) -> list[str]:
    """
    New lines of speech, people or names the depth retry added (playtest #52).
    A depth retry may describe; it may not add a speaker, a person or a line.
    A quoted line counts as old when most of its words are in one draft line.
    """
    before_text = str(original or "")
    after_text = str(expanded or "")
    added: list[str] = []
    old_lines = [_speech_words(a or b) for a, b in _QUOTED_SPAN_RE.findall(before_text)]
    for a, b in _QUOTED_SPAN_RE.findall(after_text):
        line = a or b
        words = _speech_words(line)
        if not words:
            continue
        if not any(len(words & old) * 2 >= len(words) for old in old_lines):
            added.append(f"speech: {line[:80]}")
    before_l = before_text.lower()
    for noun in sorted({m.group(1).lower() for m in _HUMAN_NOUN_RE.finditer(after_text)}):
        forms = {noun, _HUMAN_PLURALS.get(noun, noun)}
        forms |= {f[:-1] for f in list(forms) if f.endswith("s") and len(f) > 3}
        if not any(re.search(rf"\b{re.escape(f)}(?:s|es)?\b", before_l) for f in forms):
            added.append(f"person: {noun}")
    before_words = {re.sub(r"['\u2019]s$", "", w) for w in re.findall(r"[\w'\u2019-]+", before_text)}
    for name in sorted({re.sub(r"['\u2019]s$", "", m.group(1)) for m in _NAME_TOKEN_RE.finditer(after_text)}):
        if name not in before_words and name.lower() not in _NOT_NAME_WORDS:
            added.append(f"name: {name}")
    return added


# What the "skip verify on DSL turns" setting still sends to the verifier:
# changes to what the player owns, knows how to do, has done, or where they
# are. NPCs, events, conversations, response drafts and locations are records
# the engine validates on apply, so they do not count.
DSL_SKIP_RISKY_KEYS = (
    "inventory_changes",
    "equipment_slots",
    "equipment_changes",
    "inventory_capacity_modifiers",
    "quest_marks",
    "quest_changes",
    "skill_changes",
    "ability_updates",
    "map_walk",
)
DSL_SKIP_RISKY_PLAYER_KEYS = (
    "gold_delta",
    "gold_band",
    "xp_delta",
    "xp_band",
    "level_delta",
    "health_delta",
    "health_band",
    "max_health_delta",
    "karma_delta",
    "karma_band",
    "move_to_location",
    "move_to_location_code",
)
DSL_SKIP_RISKY_BLOCKERS = ("unresolved_entity_references",)


def _dsl_skip_risks(draft: dict[str, Any], policy: dict[str, Any] | None) -> list[str]:
    """The draft's changes that keep a DSL turn on the verifier, by name."""
    risks = [key for key in DSL_SKIP_RISKY_KEYS if draft.get(key) not in (None, [], {}, "")]
    player = draft.get("player") if isinstance(draft.get("player"), dict) else {}
    for key in DSL_SKIP_RISKY_PLAYER_KEYS:
        value = player.get(key)
        if value in (None, "", 0, 0.0):
            continue
        if key.endswith("_band") and str(value).strip().lower().lstrip("-") in {"", "none", "0"}:
            continue
        risks.append(f"player.{key}")
    blockers = (policy or {}).get("blockers") or []
    risks.extend(name for name in DSL_SKIP_RISKY_BLOCKERS if name in blockers)
    return risks


def _dsl_turn_safe_to_skip(draft: dict[str, Any], policy: dict[str, Any] | None) -> bool:
    """
    The "skip verify on DSL turns" setting is a speed shortcut, not a licence
    to skip the fact check on a turn that changes what the player owns.

    It used to skip unconditionally: a turn scored 0.24 certainty, with an
    item grant, an item take and a quest, went to the world unchecked and its
    self-check read "passed". Those changes are still verified.

    It then waited on the verifier's summed certainty (at least 0.6), which
    already subtracts for NPC and event records, short narration and talk
    intent. No live DSL turn reached it (33 of 33 went to verify, playtest
    #43), so the setting did nothing. The decision now reads only what the
    draft changes.
    """
    return not _dsl_skip_risks(draft, policy)


def _ensure_narration_depth(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
    prose_system_prompt: str | None = None,
    floor: int | None = None,
) -> dict[str, Any]:
    normalized = _normalize_turn(turn, context)
    original_chars = _narration_char_count(normalized)
    floor = int(floor or _depth_floor())
    if original_chars >= floor:
        return normalized

    # Prose-only first: it is the smallest thing to ask for, cannot truncate
    # into invalid JSON, and preserves the draft's structured ops. The
    # full-turn JSON retry stays as a fallback for models that handle it.
    for attempt, retry, contract in (
        ("prose", _retry_narration_prose, prose_system_prompt or system_prompt),
        ("json", _retry_short_narration, system_prompt),
    ):
        if _model_unavailable_noted(usage):
            # The prose retry (or an earlier pass) already waited out a dead
            # model; the JSON retry would wait the same timeout again.
            _append_trace(trace, {"phase": phase, "event": "depth_retry_skipped", "mode": attempt, "reason": "model_unavailable"})
            break
        try:
            expanded = _normalize_turn(
                retry(context, player_input, normalized, contract, timeout, usage, phase, trace),
                context,
            )
            expanded_chars = _narration_char_count(expanded)
            invented = _expansion_adds_handover(
                str(normalized.get("narration") or ""), str(expanded.get("narration") or "")
            )
            if invented:
                # The opening of one game grew from 470 to 2310 characters and
                # gained "Let me offer you a small map ... Take this", with no op
                # behind it: no item, no map reveal, and the next turn treated the
                # gift as a sale. A short true scene beats a long false one.
                _append_trace(
                    trace,
                    {
                        "phase": phase,
                        "event": "depth_retry_rejected",
                        "mode": attempt,
                        "reason": "expansion_adds_handover",
                        "phrases": invented[:4],
                        "before_chars": original_chars,
                        "after_chars": expanded_chars,
                    },
                )
                return normalized
            additions = _expansion_adds_people_or_speech(
                str(normalized.get("narration") or ""), str(expanded.get("narration") or "")
            )
            if additions:
                # Playtest #52: an opening grew from 812 to 1960 characters by
                # adding a woman at a stew pot, a child and a scarred leader, and
                # a talk turn gained a whole new line of warning, none with an op.
                _append_trace(
                    trace,
                    {
                        "phase": phase,
                        "event": "depth_retry_rejected",
                        "mode": attempt,
                        "reason": "expansion_adds_people_or_speech",
                        "phrases": additions[:6],
                        "before_chars": original_chars,
                        "after_chars": expanded_chars,
                    },
                )
                return normalized
            if expanded_chars >= floor or expanded_chars > original_chars:
                _append_trace(
                    trace,
                    {
                        "phase": phase,
                        "event": "depth_retry_ok",
                        "mode": attempt,
                        "before_chars": original_chars,
                        "after_chars": expanded_chars,
                    },
                )
                return expanded
        except LlmError as exc:
            usage.append(_failed_pass_usage(f"{phase}_{attempt}_failed", exc))
            _append_trace(
                trace,
                {"phase": phase, "event": "depth_retry_failed", "mode": attempt, "error": str(exc)},
            )
    self_check = normalized.get("self_check")
    if not isinstance(self_check, dict):
        self_check = {}
        normalized["self_check"] = self_check
    issues = self_check.setdefault("issues_found", [])
    if isinstance(issues, list):
        issues.append(f"Narration was shorter than {floor} characters after depth retry.")
    return normalized


def _depth_floor() -> int:
    """
    The prose depth floor. Writer on: MIN_TURN_NARRATION_CHARS, as before.
    Writer off (the default): AI_RPG_MIN_NARRATION_CHARS (default 600), the
    same number the draft's length ask is built from (playtest #52).
    """
    return MIN_TURN_NARRATION_CHARS if pipeline_enabled() else narration_depth_floor()


def _depth_target(floor: int) -> int:
    """What a depth retry aims for: a modest growth over the floor."""
    if floor >= MIN_TURN_NARRATION_CHARS:
        return TARGET_TURN_NARRATION_CHARS
    return min(MAX_TURN_NARRATION_CHARS, floor + 250)


def _turn_number_hint(context: dict[str, Any]) -> int:
    from app.narration_pipeline import infer_turn_number

    return infer_turn_number(context)


def _pipeline_config_snapshot() -> dict[str, Any]:
    config = get_model_config()
    return {
        **config,
        "context_window": context_window_tokens(config),
        "response_token_cap": config.get("response_token_cap"),
        "response_token_hard_cap": config.get("response_token_hard_cap"),
        "mle_model": config.get("mle_model"),
        "gguf_model_path": config.get("gguf_model_path"),
    }


def _make_pipeline_paragraph_writer(
    usage: list[dict[str, Any]],
    trace: list[dict[str, Any]] | None,
    timeout: int,
    context: dict[str, Any] | None = None,
):
    from app.narration_pipeline import last_line, polish_paragraph

    from app.prompts import PROSE_VOICE

    # The writer is one model call per beat. It used to get a 120-character op
    # summary and bare codes, and filled the gaps itself: an invented inn tagged
    # with an item code, a baker turned cartographer, the player's threat in an
    # NPC's mouth, one remark answered three times (playtest #3, #5, #6). It
    # now gets the draft and its facts, and writes texture for them.
    system = (
        "You write ONE playable RPG narration paragraph only. "
        "No headings, no bullet lists, no JSON, no OPS lines. "
        "The draft already decided what happens: who is present, their names and jobs, "
        "where it happens, and who said what (scene_facts, scene_draft). "
        "Your paragraph adds texture, pacing and detail to draft_slice, the part of the draft this beat covers. "
        "Never add a named place, a named person, or a job or title that scene_facts and scene_draft do not have, "
        "and never change anyone's job. "
        "may_mention lists each [[code]] with its name and kind. Put a code only right after that entity's own name. "
        "Items whose kind says worn by or carried by the player belong to the player (you) and no one else: "
        "no other character wears, holds or borrows them. "
        "Words under player_speech are the player's own: only the player (you) says them; no other character speaks them. "
        "player_line is the player's own input, and it is all that you (the player) say and do this turn. "
        "Narrate its action and what the world does back. When draft_slice gives you other words, a reply, "
        "a gesture or a memory that player_line does not, leave it out. When someone speaks to the player, "
        "do not write the player's answer: the player gives it next turn. "
        "The act player_line states is done by the player (you), with their own hands: others may help, watch, "
        "hinder or react, but nobody does it in the player's place (player_act names it when there is one). "
        "act_outcome, when present, is how the dice decided player_act: it turns out exactly so, never better or worse. "
        "act_outcome.quest.result, when present, is what the act did for a quest: done or not done exactly as it says. "
        "previous_act, when present, is how the player's last attempt turned out: failed work is still not done, "
        "finished work stays done (act_outcome, when also present, is the new attempt and stands). "
        "Nothing is paid, bought or handed over on a deal player_line has not agreed to; an offer stays an offer. "
        "conversation says who the player is talking to: only someone in who_answers answers the player; "
        "people in listening_only may react, but do not answer for them. "
        "When reply_status is present, the player's line was answered in an earlier paragraph: do not answer it again. "
        "scene_thread is what the player is in the middle of: this beat happens inside it. A side action does not "
        "end it; keep its target and the people with_the_player part of the scene. "
        "When scene_facts.player_stays_in is present, the player is still in that place when the turn ends: "
        "do not take them into another place or building. "
        "When scene_facts.player_goes_inside is present, the draft takes the player into that building: keep them going in. "
        "scene_facts.keeper keeps the place the player is inside. In scene_facts.cast, works_here marks someone who "
        "works in this place; works_at is that person's own workplace somewhere else, so here they are a visitor "
        "and do not sell, keep or own what is here. Everyone in scene_facts.cast is here; working says whether "
        "that person is at their job right now (working false: here as themselves, not at their job). "
        "The player makes their own choices: never write that they decide, choose or put something off; "
        "end on the situation, not on a decision made for them. "
        "Do not repeat facts or spoken lines listed under forbidden_repeat or already_said. "
        "last_line_already_written is the line the player has just read at the end of the previous paragraph. "
        "Open this beat on something new from draft_slice; never repeat or restate last_line_already_written. "
        "Always finish every sentence completely — never stop mid-word or mid-clause. "
        + PROSE_VOICE
    )

    hide_words, keep_words = _narration_sample_cover(context)

    def writer(brief: dict[str, Any], previous_paragraph: str, ledger: Any) -> str:
        limits = brief.get("model_limits") if isinstance(brief.get("model_limits"), dict) else {}
        # Give small models headroom so max_tokens does not cut mid-sentence.
        max_tokens = max(160, min(520, int(limits.get("max_tokens") or 200) + 80))
        max_chars = max(120, min(800, int(limits.get("max_chars") or 420)))
        rules = [
            f"Target about {limits.get('min_chars', 200)}-{max_chars} visible characters.",
            "One paragraph only.",
            "Do not restate the whole prior scene.",
            "If dual actions appear, sequence them with then/after/before.",
            "End on a complete sentence with . ! or ?",
            "Direct, readable sentences; varied plain vocabulary — no inverted poetic templates.",
        ]
        if "draft_slice" in brief:
            if str(brief.get("draft_slice") or "").strip():
                rules.append(
                    "Write what draft_slice says happens, in your own words; keep what the other characters say "
                    "and do, and its facts. What you (the player) say or do comes only from player_line."
                )
            else:
                rules.append("draft_slice is empty: deepen what is already established; no new event, place or person.")
        if brief.get("reply_status"):
            rules.append(str(brief["reply_status"]))
        for extra in brief.get("rules_extra") or []:
            if extra and str(extra) not in rules:
                rules.append(str(extra))
        payload = {
            "task": "Write exactly one paragraph for this beat.",
            "brief": brief,
            # Only the last sentence (playtest #29). The 400-character tail was
            # most of the previous paragraph, sent under "continue from", and the
            # beat opened by restating it.
            "last_line_already_written": last_line(previous_paragraph or ""),
            # Newest last: first sentences and spoken lines of earlier paragraphs.
            "already_said": list(ledger.forbidden_repeats())[-16:],
            "rejected_attempts": list(ledger.previously_attempted_texts(int(brief.get("beat_index") or 1) - 1))[:3],
            "rules": rules,
        }
        raw = _chat_text(
            system,
            json.dumps(payload, ensure_ascii=True, separators=(",", ":")),
            timeout=max(30, min(timeout, 180)),
            usage=usage,
            phase=f"narration_para_{brief.get('beat_index', 0)}",
            max_tokens=max_tokens,
            trace=trace,
            # Slightly warmer than rigid JSON calls so wording varies without chaos.
            temperature=0.82,
            hide_words=hide_words,
            keep_words=keep_words,
        )
        # Strip accidental multi-paragraph / fences
        text = raw.strip()
        if text.startswith("```"):
            text = re.sub(r"^```(?:\w+)?\s*", "", text)
            text = re.sub(r"\s*```$", "", text)
        # Keep first paragraph block if model spilled
        parts = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        text = parts[0] if parts else text
        text = re.sub(r"\s+", " ", text).strip()
        # Never hard-slice mid-word; polish to last complete sentence.
        return polish_paragraph(text, max_chars=max_chars)

    return writer


def _make_pipeline_consolidator(
    usage: list[dict[str, Any]],
    trace: list[dict[str, Any]] | None,
    timeout: int,
    context: dict[str, Any] | None = None,
):
    from app.conversation import writer_view
    from app.scene_thread import writer_view as thread_writer_view

    from app.unnamed import story_names, story_view

    # Who answers, as the scene knows them: "an unnamed ghoul [[B]]", never "Ghoul 2" (app/unnamed.py).
    story = story_names(context)
    talk = story_view(writer_view((context or {}).get("conversation_turn")), story)
    thread = story_view(thread_writer_view((context or {}).get("scene_thread")), story)
    system = (
        "You are the scene consolidator. Read all paragraphs together. "
        "Fix doubling, contradictions, and simultaneous dual intents. "
        "Prefer surgical rewrites of later paragraphs. "
        "Return the full scene only as labeled blocks, no commentary."
    )

    def consolidator(paragraphs: list[str], ledger: Any) -> list[str]:
        if len(paragraphs) <= 1:
            return paragraphs
        labeled = "\n".join(f"===P{i + 1}===\n{p}" for i, p in enumerate(paragraphs))
        payload = {
            "task": "Return cleaned paragraphs with the same count when possible.",
            "said_facts": [f.text for f in getattr(ledger, "said_facts", [])][-20:],
            "issues_to_watch": [
                "same fact twice",
                "the same reply or remark answered twice",
                "the player's own words spoken by anyone but the player",
                "entity present after removed",
                "two incompatible actions without sequence",
            ],
            "input": labeled,
            "output_format": "===P1===\\nparagraph\\n===P2===\\nparagraph",
        }
        quotes = player_quotes(str(getattr(ledger, "player_input", "") or ""))
        if quotes:
            payload["player_speech"] = [{"speaker": "player", "words": q} for q in quotes]
        if talk:
            payload["conversation"] = talk
            payload["issues_to_watch"].append("someone answering the player who is not in conversation.who_answers")
        if thread:
            payload["scene_thread"] = thread
            payload["issues_to_watch"].append("the scene forgetting scene_thread, or settling it for the player")
        try:
            raw = _chat_text(
                system,
                json.dumps(payload, ensure_ascii=True, separators=(",", ":")),
                timeout=max(30, min(timeout, 180)),
                usage=usage,
                phase="narration_consolidate",
                max_tokens=min(1200, max(300, sum(len(p) for p in paragraphs) // 3 + 200)),
                trace=trace,
                temperature=0.4,
            )
        except LlmError as exc:
            usage.append({"phase": "narration_consolidate_failed", "error": _trim_text(str(exc), 400)})
            return paragraphs
        parsed = parse_consolidated_paragraphs(raw, expected=len(paragraphs))
        if not parsed:
            return paragraphs
        # Preserve count when possible; allow drop of pure duplicates only.
        if len(parsed) < max(1, len(paragraphs) - 1):
            return paragraphs
        return parsed

    return consolidator


def _apply_narration_pipeline(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    usage: list[dict[str, Any]],
    trace: list[dict[str, Any]] | None,
    timeout: int,
) -> dict[str, Any]:
    """Replace turn narration via adaptive paragraph pipeline. Keeps OPS/state fields."""
    if not pipeline_enabled():
        return turn
    try:
        from app.generation_progress import update as progress_update
    except Exception:
        def progress_update(*_a: Any, **_k: Any) -> None:
            return None

    result = dict(turn)
    config = _pipeline_config_snapshot()
    ops_summary = ops_summary_from_turn(result)
    turn_number = _turn_number_hint(context)
    progress_update(
        "narration",
        "Adaptive narration pipeline rewriting the scene…",
        step=4,
        line="Paragraph pipeline: drafting beats (progress updates as each is accepted).",
    )
    # Consolidator callback is provided; pipeline still skips it on lean 2-para low-density
    # turns via budget["skip_consolidator"] (see should_skip_consolidator).
    consolidator_fn = None
    if _env_bool("AI_RPG_NARRATION_PIPELINE_CONSOLIDATE", True):
        consolidator_fn = _make_pipeline_consolidator(usage, trace, timeout, context)
    try:
        pipeline_out = run_narration_pipeline(
            context,
            player_input,
            config=config,
            ops_summary=ops_summary,
            turn_number=turn_number,
            writer=_make_pipeline_paragraph_writer(usage, trace, timeout, context),
            consolidator=consolidator_fn,
            draft=result,
        )
    except Exception as exc:
        usage.append({"phase": "narration_pipeline_failed", "error": _trim_text(str(exc), 500)})
        _append_trace(trace, {"phase": "narration_pipeline", "event": "failed", "error": str(exc)})
        return result

    segments = pipeline_out.get("narration_segments") or []
    narration = str(pipeline_out.get("narration") or "").strip()
    if not narration and segments:
        narration = "\n\n".join(str(s.get("text") or "") for s in segments if isinstance(s, dict)).strip()
    if not narration:
        usage.append({"phase": "narration_pipeline_empty", "chars": 0, "estimated_tokens": 0})
        return result

    result["narration_segments"] = segments
    result["narration"] = narration
    result["_narration_pipeline"] = {
        "budget": pipeline_out.get("budget"),
        "ledger_path": pipeline_out.get("ledger_path"),
        "pipeline_version": pipeline_out.get("pipeline_version"),
        "chars": len(narration),
        "consolidator_skipped": bool(pipeline_out.get("consolidator_skipped")),
        "turn": turn_number,
    }
    usage.append(
        {
            "phase": "narration_pipeline",
            "chars": len(narration),
            "estimated_tokens": estimated_tokens(narration),
            "paragraphs": len(segments),
            "tier": (pipeline_out.get("budget") or {}).get("tier"),
            "consolidator_skipped": bool(pipeline_out.get("consolidator_skipped")),
            "density": ((pipeline_out.get("budget") or {}).get("density") or {}).get("score"),
        }
    )
    _append_trace(
        trace,
        {
            "phase": "narration_pipeline",
            "event": "applied",
            "paragraphs": len(segments),
            "chars": len(narration),
            "budget": pipeline_out.get("budget"),
            "ledger_path": pipeline_out.get("ledger_path"),
        },
    )
    return result


# A wall of prose: one paragraph this long reads as a block (#47: 905 chars).
_WALL_CHARS = 600
_WALL_PARA_CHARS = 380
_RECAP_VERB_RE = re.compile(
    r"^you(?:\s+\w+ly)?\s+(?:ask|asked|inquire|inquired|enquire|enquired|wonder|wondered|want\s+to\s+know|"
    r"wanted\s+to\s+know|question|questioned|put\s+(?:the|your)\s+question)\b",
    re.I,
)


def _split_wall_of_text(turn: dict[str, Any]) -> dict[str, Any]:
    """
    Break one long paragraph into paragraphs at speech and sentence breaks (#47).

    The words stay as written; only blank lines are added. A new paragraph
    starts before a spoken line when the paragraph so far already holds one,
    and when the paragraph has grown past _WALL_PARA_CHARS.
    """
    from app.narration_pipeline import quoted_spans, speech_units

    text = str(turn.get("narration") or "").strip()
    if len(text) < _WALL_CHARS or "\n\n" in text:
        return turn
    paragraphs: list[str] = []
    current: list[str] = []
    for unit in speech_units(text.replace("\n", " ")):
        size = sum(len(u) + 1 for u in current)
        has_speech = any(quoted_spans(u) for u in current)
        if current and ((quoted_spans(unit) and has_speech) or size >= _WALL_PARA_CHARS):
            paragraphs.append(" ".join(current))
            current = []
        current.append(unit)
    if current:
        paragraphs.append(" ".join(current))
    if len(paragraphs) < 2:
        return turn
    turn["narration"] = "\n\n".join(paragraphs)
    turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in paragraphs]
    return turn


def _drop_question_recap(
    turn: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """
    Drop an opening sentence that only retells the player's question (#47).

    "You ask the innkeeper where the old mill lies and whether anyone still
    works it" in front of the answer says again what the player just typed.
    Only the first sentence, only when it is unquoted, opens on "you ask" (or
    a like verb) and its content words are mostly the player's; the answer
    after it has to stay substantial.
    """
    from app.narration_pipeline import content_stems, split_sentences

    own = player_line_of(player_input)
    text = str(turn.get("narration") or "")
    if not own or not text.strip():
        return turn
    first_para, sep, rest_paras = text.partition("\n\n")
    sentences = split_sentences(first_para)
    if not sentences:
        return turn
    first = sentences[0].strip()
    if re.search(r'["“”]', first) or not _RECAP_VERB_RE.match(first):
        return turn
    stems = content_stems(_RECAP_VERB_RE.sub("", first))
    if len(stems) < 3 or len(stems & content_stems(own)) * 2 < len(stems):
        return turn
    rest_first = first_para[first_para.find(first) + len(first):].strip()
    remaining = (rest_first + ("\n\n" + rest_paras if sep else "")).strip()
    if len(remaining) < 200:
        return turn
    turn["narration"] = remaining
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments and isinstance(segments[0], dict):
        head = str(segments[0].get("text") or "")
        if first in head:
            new_head = head.replace(first, "", 1).strip()
            turn["narration_segments"] = ([{**segments[0], "text": new_head}] if new_head else []) + list(segments[1:])
    _append_trace(trace, {"phase": phase, "event": "question_recap_dropped", "sentence": first[:200]})
    return turn


def _drop_fact_echo(
    turn: dict[str, Any], context: dict[str, Any], phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """Drop opening sentences that copy a facts_to_keep entry word for word (turn_dsl.drop_fact_echo_opening)."""
    if not isinstance(turn, dict) or not isinstance(context, dict):
        return turn
    try:
        from app.turn_dsl import drop_fact_echo_opening, facts_to_keep

        facts = facts_to_keep(context)
    except Exception:
        return turn
    text = str(turn.get("narration") or "")
    fixed, dropped = drop_fact_echo_opening(text, facts)
    segments = turn.get("narration_segments")
    if not dropped and not text.strip() and isinstance(segments, list) and segments and isinstance(segments[0], dict):
        head, dropped = drop_fact_echo_opening(str(segments[0].get("text") or ""), facts)
        if dropped:
            turn["narration_segments"] = [{**segments[0], "text": head}] + list(segments[1:])
    elif dropped:
        turn["narration"] = fixed
        if isinstance(segments, list) and segments and isinstance(segments[0], dict):
            head = str(segments[0].get("text") or "")
            for sentence in dropped:
                if sentence in head:
                    head = head.replace(sentence, "", 1).strip()
            turn["narration_segments"] = ([{**segments[0], "text": head}] if head else []) + list(segments[1:])
    if dropped:
        from app import turn_ledger

        turn_ledger.note("prose", "fact_echo_dropped", sentences=[s[:160] for s in dropped])
        _append_trace(trace, {"phase": phase, "event": "fact_echo_dropped", "sentences": [s[:200] for s in dropped]})
    return turn


# Playtest #44: the 8B's stock line, in two games of one batch: "You're not the
# first to follow that path, but you may be the last." The first half is the
# speaker's real point and stays; only the stock flourish after it goes.
_FIRST_BUT_LAST_RE = re.compile(
    r"(?P<head>\b(?:you(?:'|’)re|you\s+are|you\s+aren(?:'|’)t)\s+(?:not\s+)?the\s+first\b[^.!?\"”]{0,100}?)"
    r"\s*(?:[,;.]|\s[—–-])\s*(?:but|and|yet)\s+(?:you(?:'|’)ll\s+|you\s+)(?:may\s+|might\s+|could\s+|will\s+|would\s+)?"
    r"(?:well\s+|just\s+)?be\s+the\s+last(?:\s+one)?\b",
    re.I,
)


def _soften_stock_lines(turn: dict[str, Any]) -> dict[str, Any]:
    """Cut the "...but you may be the last" flourish off its stock line (#44)."""
    if not isinstance(turn, dict):
        return turn
    text = str(turn.get("narration") or "")
    if not _FIRST_BUT_LAST_RE.search(text):
        return turn
    turn["narration"] = _FIRST_BUT_LAST_RE.sub(lambda m: m.group("head").rstrip(), text)
    segments = turn.get("narration_segments")
    if isinstance(segments, list):
        turn["narration_segments"] = [
            {**seg, "text": _FIRST_BUT_LAST_RE.sub(lambda m: m.group("head").rstrip(), str(seg.get("text") or ""))}
            if isinstance(seg, dict)
            else seg
            for seg in segments
        ]
    return turn


def _engine_prose_cleanups(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    The engine-only passes of _ensure_narration_quality, with no model call.

    A light question skips the quality passes so it does not pay for a second
    call (#47). That skip also skipped every engine gate behind them: the
    invented player lines of #86 ('"Exactly," you reply ...' after "who is the
    blacksmith here?") and a same-speaker repeat (7B Saltmarrow T22) shipped
    on question turns. These passes only cut or re-break what the draft wrote.
    """
    if not isinstance(turn, dict):
        return turn
    turn = _split_wall_of_text(turn)
    turn = _drop_question_recap(turn, player_input, phase, trace)
    turn = _soften_stock_lines(turn)
    trimmed = _drop_decided_choice(_apply_menu_trim(turn), player_input)
    final = _drop_player_overreach(trimmed, player_input, phase, trace, context)
    # The speech-memory drops come last; the player's words are checked once more after them.
    final = _keep_player_words(_apply_speech_memory(final, context, player_input, phase, trace), player_input, phase, trace)
    final = _drop_text_not_story(final, player_input, phase, trace)
    return _close_open_quotes(_drop_fact_echo(final, context, phase, trace), phase, trace)


def _ensure_narration_quality(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
    prose_system_prompt: str | None = None,
) -> dict[str, Any]:
    """
    When AI_RPG_NARRATION_PIPELINE is on: paragraph pipeline (packed, tier-aware).
    Otherwise: legacy whole-turn depth retry when under MIN_TURN_NARRATION_CHARS.

    `prose_system_prompt` is the contract for the prose-only passes (depth
    prose, voice, answer act, recall). `system_prompt` still backs the
    whole-turn JSON depth fallback, which needs the JSON shape.
    """
    prose_prompt = prose_system_prompt or system_prompt
    floor = _depth_floor()
    if pipeline_enabled():
        refined = _apply_narration_pipeline(turn, context, player_input, usage, trace, timeout)
        budget = (refined.get("_narration_pipeline") or {}).get("budget") or {}
        soft_target = int(budget.get("soft_total_chars") or MIN_TURN_NARRATION_CHARS)
        # Small models aim lower; only fall back to whole-turn depth retry if still very short.
        floor = max(400, min(MIN_TURN_NARRATION_CHARS, int(soft_target * 0.65)))
        if _narration_char_count(refined) >= floor:
            deep = refined
        else:
            deep = _ensure_narration_depth(
                refined, context, player_input, system_prompt, timeout, usage, phase, trace, prose_system_prompt=prose_prompt
            )
    else:
        deep = _ensure_narration_depth(
            turn, context, player_input, system_prompt, timeout, usage, phase, trace, prose_system_prompt=prose_prompt
        )
    voiced = _ensure_narration_voice(deep, context, player_input, prose_prompt, timeout, usage, phase, trace)
    answered = _ensure_answer_act(voiced, context, player_input, prose_prompt, timeout, usage, phase, trace)
    recalled = _ensure_recall_specifics(answered, context, player_input, prose_prompt, timeout, usage, phase, trace)
    trimmed = _drop_decided_choice(_apply_menu_trim(_soften_stock_lines(recalled)), player_input)
    chars_before = _narration_char_count(trimmed)
    cut_before = trimmed.get("_scene_cut") if isinstance(trimmed, dict) else None
    asks = _agency_asks(timeout, usage, trace)
    final = _drop_player_overreach(trimmed, player_input, phase, trace, context, asks=asks)
    chars_after = _narration_char_count(final)
    # A scene cut at an NPC's question is meant to be short: the answer is the
    # player's. Lengthening it re-adds what the cut took out (#75, #77).
    cut_now = isinstance(final, dict) and final.get("_scene_cut") is not None and final.get("_scene_cut") is not cut_before
    if chars_after < chars_before and chars_after < floor and not cut_now:
        # The depth check ran before the drop; a turn the drop took under the
        # floor gets the same depth retry a short draft would have had.
        _append_trace(trace, {"phase": phase, "event": "depth_after_speech_drop", "chars": chars_after, "floor": floor})
        deeper = _ensure_narration_depth(
            final, context, player_input, system_prompt, timeout, usage, phase, trace, prose_system_prompt=prose_prompt
        )
        final = _drop_player_overreach(deeper, player_input, phase, trace, context, asks=asks)
    final = _drop_retold_paragraphs(final, asks, phase, trace)
    final = _keep_player_words(_apply_speech_memory(final, context, player_input, phase, trace), player_input, phase, trace)
    final = _drop_text_not_story(final, player_input, phase, trace)
    return _close_open_quotes(_drop_fact_echo(final, context, phase, trace), phase, trace)


def _apply_speech_memory(
    turn: dict[str, Any], context: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """
    Engine gates over the final prose from world._speech_memory (playtest #78).

    A spoken line that restates one from the last scenes is dropped (the ask
    shows it as already_said; this catches the 8B saying it anyway), and the
    player's name is taken out of a line said by someone never told it.
    """
    memory = context.get("speech_memory") if isinstance(context, dict) else None
    if not isinstance(turn, dict) or not isinstance(memory, dict):
        return turn
    from app.conversation import spoken_lines
    from app.narration_pipeline import drop_speech_said_before, drop_untold_name

    recent = [row for row in memory.get("recent") or [] if isinstance(row, dict)]
    earlier = [str(row.get("line") or "") for row in recent]
    earlier_codes = [str(row.get("code") or "") for row in recent]
    units = [str(row.get("unit") or "") for row in recent]
    # Who speaks each line of this turn's prose, so a line is only a repeat of
    # the same person's earlier line (Saltmarrow #78).
    speaker_rows = [
        {"code": str(p.get("code") or "").upper(), "name": str(p.get("name") or ""), "aliases": []}
        for p in memory.get("people") or []
        if isinstance(p, dict) and p.get("code") and p.get("name")
    ]
    try:
        unit_codes = {
            entry["unit"]: entry["code"]
            for entry in spoken_lines(str(turn.get("narration") or ""), speaker_rows, player_input)
            if entry.get("code")
        }
    except Exception:
        unit_codes = {}
    dropped: list[str] = []
    segments = turn.get("narration_segments")
    if earlier or units:
        if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
            kept, dropped = drop_speech_said_before(
                [str(seg.get("text") or "") for seg in segments], earlier, units, player_input, earlier_codes, unit_codes
            )
            new_segments = [{**seg, "text": kept[i]} for i, seg in enumerate(segments) if kept[i].strip()]
            joined = "\n\n".join(seg["text"] for seg in new_segments).strip()
            if dropped and joined:
                turn["narration_segments"] = new_segments
                turn["narration"] = joined
            elif dropped:
                dropped = []  # never trade a repeated line for no turn at all
        else:
            text = str(turn.get("narration") or "")
            kept, dropped = drop_speech_said_before(
                re.split(r"\n\s*\n", text), earlier, units, player_input, earlier_codes, unit_codes
            )
            joined = "\n\n".join(p for p in kept if p.strip()).strip()
            if dropped and joined:
                turn["narration"] = joined
            elif dropped:
                dropped = []
    # A sentence said in an earlier scene, whoever says it now (#78, cc87dd29
    # T8/T9): the earlier lines of every speaker and the quotations of the
    # last narration, the player's invented ones too.
    from app.narration_pipeline import drop_lines_from_earlier_scenes, quoted_spans, speech_units

    last = context.get("last_narration") if isinstance(context, dict) else ""
    # One line per unit: '"You're not the enemy," you confirm, "but this ..."' is one line said.
    last_lines = [" ".join(quoted_spans(u)) for u in speech_units(last)] if isinstance(last, str) else []
    said_lines = earlier + [line for line in last_lines if line]
    if said_lines:
        text = str(turn.get("narration") or "")
        kept, line_drops = drop_lines_from_earlier_scenes(re.split(r"\n\s*\n", text), said_lines, player_input)
        joined = "\n\n".join(p for p in kept if p.strip()).strip()
        if line_drops and joined:
            _rebuild_segments(turn, joined)
            dropped = [*dropped, *line_drops]
    if dropped:
        turn["_speech_said_before"] = dropped
        _append_trace(trace, {"phase": phase, "event": "speech_said_before_dropped", "dropped": [u[:160] for u in dropped[:6]]})
        try:
            from app import turn_ledger

            turn_ledger.note("prose", "speech_said_before_dropped", lines=[u[:120] for u in dropped[:6]])
        except Exception:
            pass

    names = [str(n) for n in memory.get("player_names") or [] if str(n or "").strip()]
    if names:
        knows = {str(c).upper() for c in memory.get("knows_name") or []}
        # The turn the player gives their name, the people it was said to hear
        # it now: the same rule world._note_player_name_told writes after the
        # prose, so "I'm Bartholomew" can be answered "Well met, Bartholomew."
        from app.conversation import introduces_self

        if introduces_self(player_input, names):
            conv = context.get("conversation_turn") if isinstance(context.get("conversation_turn"), dict) else {}
            heard = [str(c).upper() for c in list(conv.get("addressed") or []) + list(conv.get("listening") or []) if c]
            if not heard:
                heard = [str(p.get("code") or "").upper() for p in memory.get("people") or []
                         if isinstance(p, dict) and p.get("code") and p.get("here")]
            knows |= set(heard)
        rows = [
            {"code": str(p.get("code") or "").upper(), "name": str(p.get("name") or ""), "aliases": []}
            for p in memory.get("people") or []
            if isinstance(p, dict) and p.get("code") and p.get("name")
        ]
        renamed: list[str] = []
        for entry in spoken_lines(str(turn.get("narration") or ""), rows, player_input):
            if entry["code"] and entry["code"] in knows:
                continue
            fixed, removed = drop_untold_name(entry["unit"], names)
            if not removed:
                continue
            renamed.extend(removed)
            turn["narration"] = str(turn.get("narration") or "").replace(entry["unit"], fixed)
            segments = turn.get("narration_segments")
            if isinstance(segments, list):
                for seg in segments:
                    if isinstance(seg, dict) and entry["unit"] in str(seg.get("text") or ""):
                        seg["text"] = str(seg["text"]).replace(entry["unit"], fixed)
        if renamed:
            turn["_untold_name_dropped"] = renamed
            _append_trace(trace, {"phase": phase, "event": "untold_player_name_dropped", "lines": [s[:160] for s in renamed[:6]]})
    return turn


AGENCY_ASK_TIMEOUT = 45


def _agency_asks(timeout: int, usage: list[dict[str, Any]] | None, trace: list[dict[str, Any]] | None) -> Any:
    """The turn's small yes/no asks (app/player_agency), on the ordinary call path.

    Each goes through _chat_text, so its prompt, raw reply and time are in the
    turn trace and its size in model_usage, like the verifier's calls. With the
    model already found down this turn, no ask is made and the old rules stand.
    """
    from app.player_agency import ASK_MAX_TOKENS, AgencyAsks

    if _model_unavailable_noted(usage):
        return AgencyAsks(None)

    def chat(system: str, user: str, phase: str) -> str:
        return _chat_text(
            system,
            user,
            timeout=min(int(timeout or AGENCY_ASK_TIMEOUT), AGENCY_ASK_TIMEOUT),
            usage=usage,
            phase=phase,
            max_tokens=ASK_MAX_TOKENS,
            trace=trace,
            temperature=0.0,
        )

    return AgencyAsks(chat)


def _rebuild_segments(turn: dict[str, Any], text: str) -> None:
    turn["narration"] = text
    if isinstance(turn.get("narration_segments"), list):
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in paragraphs] or [{"label": "paragraph", "text": text}]


def player_verbs(own: str) -> set[str]:
    """The stems of the acts the player's own line does now: "I hand her the coin, take the herring and eat it" -> hand, take, eat.

    Read by grammar (app/act_clauses.acts_now, the engine's one reading of
    which clauses are done now): speech, a plan or a promise ("I'll pay her
    tomorrow"), a case, a report ("tell him I'll ..."), a question and a
    denial ("I don't take the coin") are not acts now. Each act opens on its
    verb (after "I", "I'll", "try to", "then" and any adverb), as
    app/unnamed.player_objects reads the line. A verb of speech
    (narration_pipeline._INDIRECT_SPEECH_RE, the set the engine reads whose
    words are whose by: say, tell, ask, greet, reply ...) is talk, not an act:
    the player's words are theirs word for word, so a sentence that puts
    words in the player's mouth is never the act they asked for. Names,
    objects and the rest of the clause are not verbs: "the wolf" in the line
    makes no sentence about the wolf the player's act.
    """
    from app.act_clauses import acts_now
    from app.narration_pipeline import _INDIRECT_SPEECH_RE, content_stems

    flat = re.sub(r"[@#!&]\w+|\[\[[^\]]*\]\]", " ", acts_now(str(own or "")))
    out: set[str] = set()
    for clause in re.split(r"[,;:.!?]|\b(?:and|then)\b", flat, flags=re.I):
        words = re.findall(r"[A-Za-z][\w'’-]*", clause)
        while words and (words[0].lower() in {"i", "i'll", "i’ll", "we", "try", "to", "then", "quickly", "now"}
                         or re.fullmatch(r"[a-z]+ly", words[0].lower())):
            words.pop(0)
        if not words:
            continue
        verb = words[0]
        if verb[:1].isupper() or verb.lower() in {"the", "a", "an", "my", "it", "for", "at", "with", "if", "as"}:
            continue
        if _INDIRECT_SPEECH_RE.fullmatch(verb):
            continue
        out |= content_stems(verb)
    return out


def _you_clauses(outside: str) -> list[str]:
    """The clauses of a sentence (quotes out) whose subject is the player: "as you eat", "You take a herring"."""
    found: list[str] = []
    for clause in re.split(r"[,;:]|\b(?:and|then|but|as|while|when|before|after|until)\b", str(outside or ""), flags=re.I):
        words = re.findall(r"[A-Za-z][\w'’]*", clause)
        while words and re.fullmatch(r"[a-z]+ly", words[0].lower()):
            words.pop(0)
        if words and words[0].lower() in {"you", "you'll", "you’ll", "you've", "you’ve"}:
            found.append(clause)
    return found


def _you_verbs(clauses: list[str]) -> set[str]:
    """The stems of what the player does in these player clauses: the clause's own verb ("You take a herring" ->
    take; "You decide to head back" -> decide, not head)."""
    from app.narration_pipeline import content_stems

    out: set[str] = set()
    for clause in clauses:
        words = re.findall(r"[A-Za-z][\w'’]*", clause)
        while words and (re.fullmatch(r"[a-z]+ly", words[0].lower())
                         or words[0].lower() in {"you", "you'll", "you’ll", "you've", "you’ve"}):
            words.pop(0)
        while words and re.fullmatch(r"[a-z]+ly", words[0].lower()):
            words.pop(0)
        if words:
            out |= content_stems(words[0])
    return out


def asked_act_cut(text: str, cut: int, player_input: str) -> tuple[int, str]:
    """A scene cut moved past the sentences that perform the act the player's own line asked for.

    CLAUDE.md: the player's own words and choices are theirs. The gate cuts
    the prose where it answers for the player; base100 T17 cut "She pockets
    the coin ... You take a glistening herring from the pile and pop it into
    your mouth" (the player had typed "I hand her the coin, take the herring
    and eat it") as the reply to an invented "you ask.", and T24 cut "you
    slash at the wolf" after an invented decision. A sentence whose player
    clause has one of the line's own verbs (player_verbs) as its verb performs
    the act, when the kept part has not performed that verb already ("You
    climb out of the hold" at the start, then "You climb aboard" after the
    arrival, is a second act, 7B run 25; "You decide to head back" after "I
    head out" is a decision, not the heading): the cut moves past the last
    such sentence, keeping what stands between (the other party's half of the
    act), and ends before the first later sentence where the player acts
    without the line asking it. Two sentences are never the asked act: the
    one the cut was decided on (the gate's own evidence: "Left or right? You
    walk right" is a choice made for the player, whatever the line's verb),
    and one whose player clause is speech, a quotation or a speech tag
    (narration_pipeline._YOU_SAID_RE: '"I'm Will Tanaka," you say', "You tell
    him you want to stay on"), since the player's words are theirs word for
    word and only a physical act can be the one the line asked for. Returns
    the cut and the last protected sentence ("" when nothing moved).
    """
    body = str(text or "")
    if cut <= 0 or cut >= len(body):
        return cut, ""
    verbs = player_verbs(player_line_of(player_input))
    if not verbs or str(player_input or "").startswith("__"):
        return cut, ""
    from app.narration_pipeline import _YOU_SAID_RE
    from app.prose_state import sentence_spans

    head = _SCENE_QUOTE_RE.sub(" ", body[:cut])
    verbs -= _you_verbs([c for _s, _e, sentence in sentence_spans(head) for c in _you_clauses(sentence)])
    if not verbs:
        return cut, ""
    tail = body[cut:]
    last_sentence, in_act, stop = "", False, len(tail)
    for index, (start, _end, sentence) in enumerate(sentence_spans(tail)):
        if index == 0:
            continue  # the sentence the cut was decided on: the gate's judgment stands
        outside = _SCENE_QUOTE_RE.sub(" ", sentence)
        clauses = _you_clauses(outside)
        # The player's words are theirs word for word: a quotation or a speech tag is never the asked act.
        speech = outside != sentence or bool(_YOU_SAID_RE.search(outside))
        performs = bool(clauses) and not speech and bool(_you_verbs(clauses) & verbs)
        if performs:
            in_act, last_sentence = True, sentence.strip()
        elif in_act and clauses:
            # The player acting again, past the asked act: the scene ends before it. What came
            # between (the world's answer to the act: "Your blade bites deep", "The wolf howls") stays.
            stop = start
            break
    if not in_act:
        return cut, ""
    return cut + stop, last_sentence


def _note_asked_act(decision: str, kept: str, cut_was: int, cut: int) -> None:
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", "asked_act_kept", family=decision, sentence=kept[:200],
                         moved_chars=int(cut - cut_was))
    except Exception:
        pass


def _end_scene_at(
    turn: dict[str, Any], cut: int, player_input: str, family: str, decision: str, phase: str,
    trace: list[dict[str, Any]] | None, **detail: Any,
) -> dict[str, Any]:
    """End the narration at ``cut``; the ops only the cut part held go with it (as the #75 cut)."""
    text = str(turn.get("narration") or "")
    cut_was = cut
    cut, kept = asked_act_cut(text, cut, player_input)
    if kept:
        _note_asked_act(decision, kept, cut_was, cut)
    head = text[:cut].rstrip()
    tail = text[cut:].strip()
    if not head or not tail:
        return turn
    _rebuild_segments(turn, head)
    cut_ops = _drop_ops_of_cut_tail(turn, head, tail, player_input)
    dsl = turn.get("_dsl")
    if isinstance(dsl, dict):
        dsl["cut_ops"] = list(dsl.get("cut_ops") or []) + cut_ops
    turn["_scene_cut"] = {
        "family": family,
        "trigger": str(detail.get("trigger") or "")[:300],
        "npc_line": "",
        "tail": tail[:1200],
        "tail_chars": len(tail),
        "cut_ops": cut_ops,
    }
    short = {k: str(v)[:200] for k, v in detail.items()}
    _append_trace(trace, {"phase": phase, "event": decision, "tail_chars": len(tail), "cut_ops": cut_ops[:8], **short})
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", decision, tail_chars=len(tail), cut_ops=cut_ops, **short)
    except Exception:
        pass
    return turn


def _drop_script_lines(
    turn: dict[str, Any], player_input: str, context: dict[str, Any] | None, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """A script line for the player ('You: i shoot Marisol [[A]]', baseline T2) (#30).

    The player's own typed line pasted back is an echo of the input and goes.
    Any other words after the label are read as speech the prose gives the
    player ('"...," you say.'), so the speech drop judges them like any line.
    """
    from app.narration_pipeline import content_stems
    from app.player_agency import script_label_re

    if not isinstance(turn, dict) or str(player_input or "").startswith("__"):
        return turn
    memory = (context or {}).get("speech_memory") if isinstance(context, dict) else None
    names = list((memory or {}).get("player_names") or []) if isinstance(memory, dict) else []
    label = script_label_re(names)
    text = str(turn.get("narration") or "")
    if not label.search(text):
        return turn
    own_stems = content_stems(_SCENE_QUOTE_RE.sub(" ", player_line_of(player_input)))
    echoed: list[str] = []
    voiced: list[str] = []

    def _fix(match: re.Match[str]) -> str:
        line = match.group("line").strip()
        stems = content_stems(line)
        if not stems or (own_stems and len(stems & own_stems) >= 0.8 * len(stems)):
            echoed.append(line)
            return ""
        voiced.append(line)
        body = line.strip().strip('"“”').rstrip()
        if body and body[-1] not in ".!?":
            body += "."
        return f'"{body}" you say.'

    fixed = label.sub(_fix, text)
    fixed = re.sub(r"\n\s*\n(?:\s*\n)+", "\n\n", fixed).strip()
    if fixed == text or not fixed:
        return turn
    _rebuild_segments(turn, fixed)
    _append_trace(trace, {"phase": phase, "event": "player_script_line", "echoed": echoed[:4], "voiced": voiced[:4]})
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", "player_script_line", echoed=echoed[:4], voiced=voiced[:4])
    except Exception:
        pass
    return turn


def _cut_scene_at_choice_taken(
    turn: dict[str, Any], player_input: str, asks: Any, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """The prose put a choice to the player and then made it (#30, cc87dd29 T2)."""
    if asks is None or not isinstance(turn, dict) or str(player_input or "").startswith("__"):
        return turn
    from app.player_agency import choice_taken_cut

    point = choice_taken_cut(str(turn.get("narration") or ""), asks, player_line_of(player_input))
    if not point:
        return turn
    return _end_scene_at(
        turn, point["cut"], player_input, "choice_taken", "scene_ended_before_choice_made_for_player", phase, trace,
        trigger=point["sentence"], question=point["question"],
    )


def _cut_scene_at_reply_to_dropped_act(
    turn: dict[str, Any], before: str, dropped: list[str], player_input: str, asks: Any, phase: str,
    trace: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """The kept prose answers a player act that was dropped as invented (#30, baseline T1)."""
    if asks is None or not dropped or not isinstance(turn, dict):
        return turn
    from app.player_agency import reply_to_dropped_act_cut

    # The player's own act retold with a reason they never gave ends no scene (as in _invented_unit_family).
    own_acts = frozenset(str(a or "").strip() for a in dropped if _decision_retells_own(str(a or ""), player_input))
    point = reply_to_dropped_act_cut(before, str(turn.get("narration") or ""), dropped, asks, not_triggers=own_acts)
    if not point:
        return turn
    return _end_scene_at(
        turn, point["cut"], player_input, "reply_to_dropped_act", "scene_ended_at_dropped_player_act", phase, trace,
        trigger=point["act"], reply=point["reply"],
    )


def _drop_retold_paragraphs(
    turn: dict[str, Any], asks: Any, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """A paragraph that tells an earlier one's events again (#29, cc87dd29 T2)."""
    if asks is None or not isinstance(turn, dict):
        return turn
    from app.player_agency import drop_retold_paragraphs

    text = str(turn.get("narration") or "")
    paragraphs = [p for p in re.split(r"\n\s*\n", text) if p.strip()]
    if len(paragraphs) < 2:
        return turn
    kept, dropped = drop_retold_paragraphs(paragraphs, asks)
    if not dropped:
        return turn
    _rebuild_segments(turn, "\n\n".join(p for p in kept if p.strip()))
    _append_trace(trace, {"phase": phase, "event": "retold_sentences_dropped", "dropped": [s[:160] for s in dropped[:8]]})
    try:
        from app import turn_ledger

        turn_ledger.note("prose", "retold_sentences_dropped", sentences=[s[:120] for s in dropped[:6]])
    except Exception:
        pass
    return turn


# A line of the prose that is only a note about the text's own length: "* 850
# chars", "(about 900 characters)", "Word count: 212". This is a shape regex
# for one class (a count of the text, which no story line is), not a phrasing:
# stage1 T7 shipped "* 850 chars" as the narration's first line, copied from
# the depth retry's "Target about 850 characters", and a 2026-10-23 run had
# "* 1259 chars" from the same ask.
_TEXT_NOTE_LINE_RE = re.compile(
    r"^[\s*_#>\-•(\[]*(?:"
    r"(?:length|word\s+count|char(?:acter)?\s+count)\s*[:=-]?\s*(?:about|approx\.?|approximately|around)?\s*~?\d[\d,.]*"
    r"(?:\s*(?:chars?|characters?|words?|tokens?|letters?)\b)?"
    r"|(?:(?:about|approx\.?|approximately|around)\s*)?~?\d[\d,.]*\s*(?:chars?|characters?|words?|tokens?|letters?)\b"
    r")[\s.*_)\]]*$",
    re.I,
)


def _drop_text_notes(turn: dict[str, Any], phase: str, trace: list[dict[str, Any]] | None) -> dict[str, Any]:
    """A line that counts the text (engine/prompt text, not story) goes from the prose, noted."""
    if not isinstance(turn, dict):
        return turn
    text = str(turn.get("narration") or "")
    lines = text.split("\n")
    notes = [line.strip() for line in lines if _TEXT_NOTE_LINE_RE.match(line) and line.strip()]
    if not notes:
        return turn
    kept = "\n".join(line for line in lines if not (_TEXT_NOTE_LINE_RE.match(line) and line.strip()))
    kept = re.sub(r"\n\s*\n(?:\s*\n)+", "\n\n", kept).strip()
    if not kept:
        return turn
    _rebuild_segments(turn, kept)
    _append_trace(trace, {"phase": phase, "event": "text_note_dropped", "lines": notes[:4]})
    try:
        from app import turn_ledger

        turn_ledger.note("prose", "text_note_dropped", lines=notes[:4])
    except Exception:
        pass
    return turn


# How much of a sentence must be the player's own line, and how much of the
# line it must carry, to be the line pasted back rather than the scene going on.
ECHO_SENTENCE_SHARE = 0.8
ECHO_LINE_COVER = 0.6
ECHO_MIN_STEMS = 4


def echoed_player_line(text: str, player_input: str) -> tuple[str, list[str]]:
    """Sentences that restate the player's own line in the second person, dropped once the scene has shown the act.

    stage1 T7: the line "I wade further out toward the deep reeds, knife out,
    and call out to see if anything answers." came back as the scene's last
    sentence but one, "You wade further out toward the deep reeds, knife out,
    and call out to see if anything answers.", after "You call out, "Hello?
    ..."" had already shown it; T9 ended on "You thank him, then continue
    following the tracks ..." after "You follow the tracks deeper into the
    marsh". The player's words are theirs (CLAUDE.md): told back to them they
    add nothing, and here they read as the player doing it a second time.

    An echo, read against the line by its words, with no ask: the sentence has
    a player clause whose verb is a word of the line; nearly all its content
    words are the line's (ECHO_SENTENCE_SHARE) and it carries most of the
    line's (ECHO_LINE_COVER); it holds no quotation (a line of speech is
    someone's words, judged by the speech gates); and an earlier sentence of
    the scene already has the player doing a word of the line (so the echo
    retells it). The first telling of the act stays even when it is close to
    the line ("You agree to patch the water trough ..." opening T3), and so
    does every sentence that answers the act with the world ("The reeds close
    behind you", "She eyes you warily before speaking."), which shares too
    little of the line. Returns (text, dropped).
    """
    from app.narration_pipeline import content_stems, split_sentences

    own = player_line_of(player_input)
    if not own or str(player_input or "").startswith("__"):
        return text, []
    own_stems = content_stems(_SCENE_QUOTE_RE.sub(" ", own))
    if len(own_stems) < ECHO_MIN_STEMS:
        return text, []
    dropped: list[str] = []
    shown = False  # the player has done a word of the line in an earlier sentence
    out: list[str] = []
    for para in re.split(r"\n\s*\n", str(text or "")):
        kept: list[str] = []
        changed = False
        for sentence in split_sentences(para):
            quoted = bool(re.search(r'["“”]', sentence))
            outside = _SCENE_QUOTE_RE.sub(" ", sentence)
            verbs = _you_verbs(_you_clauses(outside))
            acts_line = bool(verbs & own_stems)
            if acts_line and shown and not quoted:
                stems = content_stems(sentence)
                shared = stems & own_stems
                if (
                    stems
                    and len(shared) >= ECHO_SENTENCE_SHARE * len(stems)
                    and len(shared) >= ECHO_LINE_COVER * len(own_stems)
                ):
                    dropped.append(sentence)
                    changed = True
                    continue
            if acts_line:
                shown = True
            kept.append(sentence)
        out.append(" ".join(kept) if changed else para.strip())
    joined = "\n\n".join(p for p in out if p.strip())
    if not dropped or not joined.strip():
        return text, []
    return joined, dropped


def _drop_echoed_player_line(
    turn: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """The player's own line pasted back as a "you" sentence goes (echoed_player_line), noted."""
    if not isinstance(turn, dict):
        return turn
    kept, dropped = echoed_player_line(str(turn.get("narration") or ""), player_input)
    if not dropped:
        return turn
    _rebuild_segments(turn, kept)
    _append_trace(trace, {"phase": phase, "event": "player_line_echo_dropped", "sentences": [s[:160] for s in dropped[:4]]})
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", "player_line_echo_dropped", sentences=[s[:160] for s in dropped[:4]])
    except Exception:
        pass
    return turn


def _drop_text_not_story(
    turn: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """Text that is not the story: a note about the text's length, and the player's line told back to them."""
    return _drop_echoed_player_line(_drop_text_notes(turn, phase, trace), player_input, phase, trace)


def _close_open_quotes(turn: dict[str, Any], phase: str, trace: list[dict[str, Any]] | None) -> dict[str, Any]:
    """An opening quote with no close in its paragraph gets one (#29, cc87dd29 T14)."""
    from app.player_agency import close_open_quotes

    if not isinstance(turn, dict):
        return turn
    def _closed(paragraphs: list[str]) -> list[tuple[str, int]]:
        return [close_open_quotes(p) for p in paragraphs]

    text = str(turn.get("narration") or "")
    paragraphs = re.split(r"(\n\s*\n)", text)
    fixed_any: list[str] = []
    bodies = paragraphs[0::2]
    for k, (fixed, count) in enumerate(_closed(bodies)):
        if count:
            fixed_any.append(fixed[:160])
            paragraphs[2 * k] = fixed
    if not fixed_any:
        return turn
    new = "".join(paragraphs)
    turn["narration"] = new
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        turn["narration_segments"] = [
            {**seg, "text": "\n\n".join(f for f, _c in _closed(re.split(r"\n\s*\n", str(seg.get("text") or ""))))}
            for seg in segments
        ]
    _append_trace(trace, {"phase": phase, "event": "open_quote_closed", "paragraphs": fixed_any[:6]})
    try:
        from app import turn_ledger

        turn_ledger.note("prose", "open_quote_closed", paragraphs=fixed_any[:4])
    except Exception:
        pass
    return turn


def _drop_player_overreach(
    turn: dict[str, Any],
    player_input: str,
    phase: str,
    trace: list[dict[str, Any]] | None,
    context: dict[str, Any] | None = None,
    asks: Any = None,
) -> dict[str, Any]:
    """Invented player speech, then invented player acts, thoughts and decisions (#30).

    First the scene is cut at an invented request (playtests #75, #77): when
    the prose answers someone's line with words or a take the player did not
    give, it ends on that line, and the ops that only the cut part supported
    go with it. An opening ends before the first line it gives the player.

    ``asks`` (app/player_agency, from _agency_asks) settles by one small
    question each: a choice the prose put to the player and then made, a
    quotation with "you" beside it, a voiced line, and a reply to a dropped
    player act. Without it (the light-question path) the engine rules alone run.
    """
    turn = _drop_script_lines(turn, player_input, context, phase, trace)
    turn = _narrator_voice_to_second_person(turn, player_input, phase, trace)
    turn = _player_name_tags_to_you(turn, player_input, context, phase, trace)
    turn = _end_silent_scene_before_player(turn, player_input, trace)
    cut_before = turn.get("_scene_cut") if isinstance(turn, dict) else None
    turn = _cut_scene_at_invented_request(turn, player_input, earlier=_earlier_lines(context))
    if isinstance(turn, dict) and turn.get("_scene_cut") is cut_before:
        turn = _cut_scene_after_completed_act(turn, player_input)
    if isinstance(turn, dict) and turn.get("_scene_cut") is cut_before:
        turn = _cut_scene_at_choice_taken(turn, player_input, asks, phase, trace)
    cut = turn.get("_scene_cut") if isinstance(turn, dict) else None
    if cut and cut is not cut_before:
        _append_trace(
            trace,
            {
                "phase": phase,
                "event": "scene_cut_at_invented_request",
                "family": cut.get("family"),
                "trigger": str(cut.get("trigger") or "")[:160],
                "npc_line": str(cut.get("npc_line") or "")[:160],
                "tail_chars": int(cut.get("tail_chars") or 0),
                "cut_ops": list(cut.get("cut_ops") or [])[:8],
            },
        )
    said_before = list(turn.get("_invented_player_speech") or []) if isinstance(turn, dict) else []
    spoken = _drop_invented_player_speech(turn, player_input, asks=asks)
    said_after = list(spoken.get("_invented_player_speech") or []) if isinstance(spoken, dict) else []
    if said_after and said_after != said_before:
        _append_trace(
            trace,
            {"phase": phase, "event": "invented_player_speech_dropped", "count": len(said_after),
             "dropped": [s[:160] for s in said_after[:6]]},
        )
        from app import turn_ledger

        turn_ledger.note("player_words", "invented_speech_dropped", phase=phase, lines=[s[:160] for s in said_after[:6]])
    before = list(spoken.get("_invented_player_acts") or []) if isinstance(spoken, dict) else []
    text_before_acts = str(spoken.get("narration") or "") if isinstance(spoken, dict) else ""
    acted = _drop_invented_player_acts(spoken, player_input)
    after = list(acted.get("_invented_player_acts") or [])
    if after and after != before:
        _append_trace(
            trace,
            {"phase": phase, "event": "invented_player_acts_dropped", "count": len(after), "dropped": [s[:160] for s in after[:6]]},
        )
        if acted.get("_scene_cut") is cut_before:
            acted = _cut_scene_at_reply_to_dropped_act(
                acted, text_before_acts, [s for s in after if s not in before], player_input, asks, phase, trace
            )
    # Measured, not refused (playtest #77, T13): the act the player declared,
    # done in the prose by someone else and never by "you". Ownership is fixed
    # in the ask (PROSE_VOICE); this counts how often the ask is ignored.
    from app.prose_state import act_handed_off

    handed = act_handed_off(str(acted.get("narration") or ""), player_line_of(player_input))
    if handed:
        acted["_act_handed_off"] = handed
        _append_trace(trace, {"phase": phase, "event": "act_handed_off", **handed})
    else:
        acted.pop("_act_handed_off", None)
    return _keep_player_words(acted, player_input, phase, trace)


def _narrator_voice_to_second_person(
    turn: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """The narrator's first-person slip turned to "you" first, so the drops after it can judge the act."""
    from app.narration_pipeline import narrator_voice_to_second_person

    if not isinstance(turn, dict) or str(player_input or "").startswith("__"):
        return turn
    segments = turn.get("narration_segments")
    changed: list[str] = []
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        new_segments = []
        for seg in segments:
            text, done = narrator_voice_to_second_person(str(seg.get("text") or ""), player_input)
            changed.extend(done)
            new_segments.append({**seg, "text": text})
        if changed:
            turn["narration_segments"] = new_segments
            turn["narration"] = "\n\n".join(s["text"] for s in new_segments if str(s["text"]).strip())
    else:
        text, changed = narrator_voice_to_second_person(str(turn.get("narration") or ""), player_input)
        if changed:
            turn["narration"] = text
    if changed:
        _append_trace(trace, {"phase": phase, "event": "narrator_voice_to_second_person", "sentences": [s[:160] for s in changed[:6]]})
        from app import turn_ledger

        turn_ledger.note("player_words", "narrator_voice_to_second_person", phase=phase, sentences=[s[:160] for s in changed[:6]])
    return turn


def _player_tag_names(context: dict[str, Any] | None) -> list[str]:
    """
    Every name the player goes by, less any name someone in the scene also goes by.

    The full name and its first word, the public name and its first word, the
    title and the active alias: Stell's play1 T3 had the player speak and act
    as "Hildr Skyforge" (her public name), which the full-name-only list missed.
    """
    ctx = context if isinstance(context, dict) else {}
    player = ctx.get("player") if isinstance(ctx.get("player"), dict) else {}
    full = str(player.get("name") or "").strip()
    public = str(player.get("public_name") or "").strip()
    title = str(player.get("title") or "").strip()
    alias_row = ctx.get("active_player_alias") if isinstance(ctx.get("active_player_alias"), dict) else {}
    alias = str(alias_row.get("alias") or alias_row.get("name") or "").strip()
    if not (full or public):
        return []
    others: set[str] = set()
    current = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    for loc in [current, *(ctx.get("locations") or [])]:
        for npc in (loc.get("npcs") if isinstance(loc, dict) else None) or []:
            name = str((npc or {}).get("name") or "").strip().lower() if isinstance(npc, dict) else ""
            if name:
                others.update({name, name.split()[0]})
    names: list[str] = []
    for value in (full, public):
        if value:
            names.extend([value, value.split()[0]])
    names.extend(v for v in (title, alias) if v)
    out: list[str] = []
    for n in names:
        if n.lower() not in others and n not in out:
            out.append(n)
    return out


def _player_pronoun(context: dict[str, Any] | None) -> str:
    """'she' / 'he' / 'they' for the player, from the sex on record."""
    ctx = context if isinstance(context, dict) else {}
    player = ctx.get("player") if isinstance(ctx.get("player"), dict) else {}
    try:
        from app.world import player_pronouns

        return str(player_pronouns(player.get("sex")).get("subject") or "they")
    except Exception:
        return "they"


def _player_name_tags_to_you(
    turn: dict[str, Any], player_input: str, context: dict[str, Any] | None, phase: str,
    trace: list[dict[str, Any]] | None,
) -> dict[str, Any]:
    """A line tagged with the player's name reads as "you say", so the speech drop after it judges it.

    So does a sentence with the player, under any name they go by, as its subject (Stell's play1 T3,
    row 173): it becomes "you ...", and the act and speech drops after it judge it like any other.
    """
    from app.narration_pipeline import player_name_subjects_to_you, player_name_tags_to_you

    if not isinstance(turn, dict) or str(player_input or "").startswith("__"):
        return turn
    names = _player_tag_names(context)
    if not names:
        return turn
    pronoun = _player_pronoun(context)

    def _to_you(value: str) -> tuple[str, list[str]]:
        tagged, done = player_name_tags_to_you(value, names)
        subjected, more = player_name_subjects_to_you(tagged, names, pronoun)
        return subjected, done + more

    segments = turn.get("narration_segments")
    changed: list[str] = []
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        new_segments = []
        for seg in segments:
            text, done = _to_you(str(seg.get("text") or ""))
            changed.extend(done)
            new_segments.append({**seg, "text": text})
        if changed:
            turn["narration_segments"] = new_segments
            turn["narration"] = "\n\n".join(s["text"] for s in new_segments if str(s["text"]).strip())
    else:
        text, changed = _to_you(str(turn.get("narration") or ""))
        if changed:
            turn["narration"] = text
    if changed:
        _append_trace(trace, {"phase": phase, "event": "player_name_tag_to_you", "tags": [s[:120] for s in changed[:6]]})
        from app import turn_ledger

        turn_ledger.note("player_words", "player_name_tag_to_you", phase=phase, tags=[s[:120] for s in changed[:6]])
    return turn


def _earlier_lines(context: dict[str, Any] | None) -> list[str]:
    """Lines spoken in the last scenes (world._speech_memory), for the scene cut."""
    memory = context.get("speech_memory") if isinstance(context, dict) else None
    if not isinstance(memory, dict):
        return []
    return [str(row.get("line") or "") for row in memory.get("recent") or [] if isinstance(row, dict) and row.get("line")]


def _end_silent_scene_before_player(
    turn: dict[str, Any], player_input: str, trace: list[dict[str, Any]] | None = None, *, floor: int = 200
) -> dict[str, Any]:
    """
    End an opening (or a Continue) before the first line it gives the player.

    The player has not acted yet, so any line the prose puts in their mouth is
    invented, and what follows answers it (7B run 10, T0: '"Good morn," you
    say ... "Is there work to be done today?"', then an offer of her mother's
    reckoner and the job it bought). The ask already says to stop before the
    player acts; this keeps the part before their first line when it holds
    ``floor`` characters, and drops the ops only the cut part supported.
    Shorter, only the lines go (the ordinary speech drop).
    """
    from app.narration_pipeline import SILENT_TURN_PREFIXES, drop_invented_player_speech

    if not isinstance(turn, dict) or not str(player_input or "").startswith(SILENT_TURN_PREFIXES):
        return turn
    text = str(turn.get("narration") or "")
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        text = "\n\n".join(str(seg.get("text") or "") for seg in segments).strip() or text
    if not text.strip():
        return turn
    _kept, spoken = drop_invented_player_speech(re.split(r"\n\s*\n", text), player_input)
    starts = []
    for unit in spoken:
        at = text.find(unit)
        if at < 0:
            at = text.find(unit[:40])
        if at >= 0:
            starts.append(at)
    if not starts:
        return turn
    at = min(starts)
    head, tail = text[:at].rstrip(), text[at:].strip()
    if len(head) < floor or not tail:
        return turn
    turn["narration"] = head
    if isinstance(segments, list):
        turn["narration_segments"] = [
            {"label": "paragraph", "text": p.strip()} for p in re.split(r"\n\s*\n", head) if p.strip()
        ] or [{"label": "paragraph", "text": head}]
    cut_ops = _drop_ops_of_cut_tail(turn, head, tail, "")
    turn["_scene_cut"] = {
        "family": "speech",
        "trigger": spoken[0][:300],
        "npc_line": "",
        "tail": tail[:1200],
        "tail_chars": len(tail),
        "cut_ops": cut_ops,
    }
    _append_trace(trace, {"event": "silent_scene_ended_before_player_spoke", "trigger": spoken[0][:160],
                          "tail_chars": len(tail), "cut_ops": cut_ops[:8]})
    from app import turn_ledger

    turn_ledger.note("player_words", "opening_ended_before_player_spoke", trigger=spoken[0][:200],
                     tail_chars=len(tail), cut_ops=cut_ops)
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [*made, "Ended the opening before the first line it gave the player."]
    return turn


def _keep_player_words(
    turn: dict[str, Any], player_input: str, phase: str, trace: list[dict[str, Any]] | None
) -> dict[str, Any]:
    """The player's quoted words end up said by the player, as typed (7B run 5, #123).

    Runs after the drops, on the prose that ships: a reworded line is put back
    word for word, the player's words leave another speaker's mouth, and a
    line the prose left out is said as the scene opens. The scene stays.
    """
    from app.narration_pipeline import drop_echoed_own_questions, keep_player_words

    if not isinstance(turn, dict):
        return turn
    text = str(turn.get("narration") or "")
    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        joined = "\n\n".join(str(seg.get("text") or "") for seg in segments).strip()
        text = joined or text
    if not text.strip():
        return turn
    text, echoed = drop_echoed_own_questions(text, player_input)
    fixed, changes = keep_player_words(text, player_input)
    if echoed:
        fixed, changes = (fixed if changes else text), echoed + changes
    if not changes:
        return turn
    turn["narration"] = fixed
    if isinstance(segments, list) and segments:
        turn["narration_segments"] = [
            {"label": "paragraph", "text": p.strip()} for p in re.split(r"\n\s*\n", fixed) if p.strip()
        ]
    turn["_player_words_kept"] = list(turn.get("_player_words_kept") or []) + changes
    _append_trace(trace, {"phase": phase, "event": "player_words_kept", "changes": changes[:6]})
    from app import turn_ledger

    for change in changes:
        turn_ledger.note("player_words", str(change.get("action") or "kept"), phase=phase, detail=change)
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [*made, "Kept the player's own words as typed and said by the player."]
    return turn


# Families of invented player units the world answers: a line, a take, a
# choice or a step somewhere. A nod or a thought sets nothing off.
# Work on a job the player never took is one too (7B run 7, T3: "You begin
# to gather debris and sweep the floor" after she only asked what it paid).
_SCENE_CUT_FAMILIES = frozenset({"speech", "taking", "decision", "movement", "labor"})
_SHARED_SUBJECT_JOINT_RE = re.compile(r"\s+(?:and|then|and\s+then)\s+(?!you\b)(?=[a-z])", re.I)
_SCENE_QUOTE_RE = re.compile(r'"([^"\n]{2,600})"|\u201c([^\u201d]{2,600})\u201d')
_ADDRESSED_RE = re.compile(r"\byou(?:r|rs|rself)?\b|\?\s*$", re.I)
_SPEECH_TAG_TAIL_RE = re.compile(r'[^\S\n]*(?=[a-z,])[^.!?\n"\u201c]*[.!?]')
_CUT_STOPWORDS = frozenset({
    "that", "this", "with", "your", "you're", "from", "have", "they", "them", "their", "there", "then", "what",
    "will", "would", "could", "should", "some", "into", "onto", "about", "just", "like", "been", "were", "here",
    "says", "said", "asks", "asked", "player", "turn", "scene",
})
_TAIL_PAY_RE = re.compile(
    r"\byou\b[^.!?\"\u201c\u201d]{0,30}\b(?:pay|paid|hand\s+over|handed\s+over|count\s+out|counted\s+out)\b", re.I
)
# The prose shows the player going somewhere: "You walk over to the shed".
_SHOWN_GOING_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:walk|walked|head|headed|go|went|make\s+your\s+way|made\s+your\s+way|step|stepped|"
    r"cross|crossed|set\s+off|arrive|arrived|enter|entered|return|returned|follow|followed|climb|climbed|"
    r"wander|wandered|stride|strode|hurry|hurried|approach|approached|reach|reached|"
    # Any going: "You move down the dockside path" (8B run 3, T1).
    r"move|moved|come|came|descend|descended|wade|waded|trudge|trudged|stroll|strolled|amble|ambled|march|marched|"
    r"run|ran|jog|jogged|slip|slipped|edge|edged|fall\s+in|fell\s+in|join|joined|go\s+down|went\s+down|"
    # "You push your way into the tannery yard" (7B run 40, T1).
    r"(?:push|pushed|press|pressed|thread|threaded|pick|picked|weave|wove)\s+your\s+way)\b"
    # "You give it a while longer, then make your way to the first of the
    # traps" (7B run 30, T14): the going after "then".
    r"|\bthen\s+(?:\w+ly\s+)?(?:walk|head|go|make\s+your\s+way|step|cross|set\s+off|climb|wander|stride|hurry)\b",
    re.I,
)
_TAIL_EXIT_RE = re.compile(
    r"\byou\b[^.!?\"\u201c\u201d]{0,30}\b(?:leave|leaves|left\s+(?:the|for)|exit|step\s+out|steps\s+out|stepped\s+out|"
    r"head\s+out|walk\s+out|make\s+your\s+way|made\s+your\s+way|set\s+off)\b",
    re.I,
)


def _invented_unit_family(sentence: str, own: str, player_input: str) -> str:
    """The family of the first invented player act in one unquoted sentence, or ""."""
    if re.search(r'["\u201c\u201d]', sentence):
        return ""
    # The player's own chosen act told with a reason they never gave ("You
    # decide you need some bandages ..." on "i buy some bandages", integ-r4
    # T2): the sentence goes, but the world answering it answers the player's
    # act, so it ends no scene.
    if _decision_retells_own(sentence, player_input):
        return ""
    # A choice made for the player is one even when the sentence opens on a
    # thought ("You consider for a moment, then decide to help out", T12).
    if _decided_for_player(sentence, player_input):
        return "decision"
    start = _PLAYER_CLAUSE_START_RE.match(sentence)
    if start:
        family = _player_clause_invented(sentence[start.end():], sentence, own, player_input)
        if family:
            return family
        # "You thank her and head towards the Leaning Spindle" (7B run 11, T2):
        # the second verb shares the "you" and is the act the world answers.
        head = re.split(r"[,;:]", sentence[start.end():], maxsplit=1)[0]
        for joint in _SHARED_SUBJECT_JOINT_RE.finditer(head):
            family = _player_clause_invented(sentence[start.end() + joint.end():], sentence, own, player_input)
            if family in _SCENE_CUT_FAMILIES:
                return family
        if _invented_thanks(sentence[start.end():], own):
            return "speech"
    for coord in _PLAYER_CLAUSE_COORD_RE.finditer(sentence):
        clause = sentence[coord.start():].lstrip(",;\u2014\u2013- ")
        family = _player_clause_invented(sentence[coord.end():], clause, own, player_input)
        if family:
            return family
    # Going into a building the line never asked to enter: "You step closer to
    # The Black Wheel, the door creaking slightly as you push it open" (7B run
    # 42, T2: the prose then put Isk to work inside).
    if _ENTERS_BUILDING_RE.search(sentence) and not re.search(
        r"\b(?:inside|into|enter\w*|go\s+in|step\s+in|push\s+(?:it|the\s+door)\s+open|open\s+the\s+door)\b",
        _SCENE_QUOTE_RE.sub(" ", str(own or "")), re.I,
    ):
        return "movement"
    return ""


_ENTERS_BUILDING_RE = re.compile(
    r"\byou\s+(?:\w+\s+){0,3}?(?:push|pushes|pushed|pull|pulled|ease|eased|swing|swung)\s+(?:it|the\s+(?:door|gate))\s+open"
    r"|\byou\s+(?:\w+ly\s+)?(?:step|stepped|duck|ducked|slip|slipped|walk|walked|head|headed)\s+(?:inside|into\s+the\s+(?:forge|shop|"
    r"tavern|inn|hall|house|office|store|cellar|building|workshop|room))\b",
    re.I,
)


def _scene_cut_point(text: str, player_input: str, earlier: list[str] | None = None) -> dict[str, Any] | None:
    """
    Where the scene should end: right after the line someone spoke to the
    player, when the next thing the prose does is answer it for them.

    The trigger is the earliest invented unit the world answers (speech the
    player did not say, a take, a choice, a step). The line before it has to
    be someone else's, addressed to the player, and close: nothing else is
    said between them. Returns {"cut", "trigger", "family", "npc_line"} or None.
    """
    from app.narration_pipeline import drop_invented_player_speech, player_quotes
    from app.prose_state import sentence_spans

    own = player_line_of(player_input)
    body = str(text or "")
    if not own or not body.strip():
        return None
    triggers: list[tuple[int, str, str]] = []
    _kept, spoken = drop_invented_player_speech(re.split(r"\n\s*\n", body), player_input)
    for unit in spoken:
        at = body.find(unit)
        if at < 0:
            at = body.find(unit[:40])  # units are re-joined with single spaces
        if at >= 0:
            triggers.append((at, unit, "speech"))
    # Keeping what the player's own line went looking for is theirs, not a
    # decision made for them (7B run 9, T2: "probing the mud ... looking for
    # anything solid worth digging out" cut at "You pocket these as well" and
    # lost the key, the coin and the shard).
    asked_take = player_take_intent(own)
    for start, _end, sentence in sentence_spans(body):
        family = _invented_unit_family(sentence, own, player_input)
        if family == "taking" and asked_take:
            from app import turn_ledger

            turn_ledger.note("player_words", "asked_take_not_cut", sentence=sentence[:160])
            continue
        if family in _SCENE_CUT_FAMILIES:
            triggers.append((start, sentence, family))
    quotes = player_quotes(player_input)
    # The earliest trigger that answers a line put to the player (7B run 7,
    # T3): the first invented line came right after the player's own words,
    # which the 7B had put in Oriel's mouth, and the search used to stop
    # there; the acceptance ("A half then," you say, stepping towards the
    # deck) after her offer was never cut.
    for at, unit, family in sorted(triggers):
        point = _cut_point_before(body, at, unit, family, own, quotes, spoken, earlier)
        if point:
            return point
    return None


# The prose takes the player into another place: "You walk into the yard".
_ARRIVED_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:walk|walked|step|stepped|stride|strode|head|headed|go|went|hurry|hurried|"
    r"make\s+your\s+way|made\s+your\s+way|push|pushed|duck|ducked)\s+(?:back\s+)?(?:into|inside|through\s+the\s+door)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:arrive|arrived|reach|reached|enter|entered)\b",
    re.I,
)
# A quotation tagged as the player's: '"A half then," you say'.
_PLAYER_TAG_AFTER_RE = re.compile(r'^[\s,.!?]*(?:you|You)\s+(?:\w+ly\s+)?(?:say|said|ask|asked|reply|replied|answer|answered|'
                                  r'add|added|call|called|tell|told|murmur|murmured|mutter|muttered|offer|offered|'
                                  r'decide|decided|agree|agreed|promise|promised|announce|announced|'
                                  r'start|started|begin|began|manage|managed|blurt|blurted|stammer|stammered|'
                                  r'falter|faltered|protest|protested|plead|pleaded|breathe|breathed)\b')
# The second half of a line the player was given: '"Thanks, Hal," you call
# back, "I'll be careful."' (7B run 9, T2: the cut ended the scene on it).
_PLAYER_TAG_BEFORE_RE = re.compile(
    r'\b(?:you|You)\s+(?:\w+ly\s+)?(?:say|said|ask|asked|reply|replied|answer|answered|add|added|call|called|'
    r'tell|told|murmur|murmured|mutter|muttered|decide|decided|agree|agreed|promise|promised|announce|announced|'
    r'read(?=[^"“”.!?]{0,25}\b(?:aloud|out\s+loud)\b))'
    r'\b[^"“”.!?]{0,25}[,:]?\s*$'
)


def _cut_point_before(
    body: str,
    at: int,
    unit: str,
    family: str,
    own: str,
    quotes: list[str],
    spoken: list[str] | None = None,
    earlier: list[str] | None = None,
) -> dict[str, Any] | None:
    """The cut for one trigger: right after the line put to the player just before it, or None.

    Lines the prose itself gave the player in between are stepped over (7B run
    7, T3: '"A half then," you say, stepping towards the deck. "Let's get
    started."' sat between Oriel's offer and the start of the work), and so is
    a line that only repeats one from an earlier scene, which the speech memory
    then drops (7B run 10, T1: the scene ended on the opening's "Depends,
    flat-runner. What have you got to offer?" and lost it, leaving no reply).
    """
    from app.narration_pipeline import _is_player_line, _words_from_player, speech_repeats

    stale = [line for line in (earlier or []) if str(line or "").strip()]
    before = list(_SCENE_QUOTE_RE.finditer(body, 0, at))
    last = None
    while before:
        candidate = before.pop()
        span = (candidate.group(1) or candidate.group(2) or "").strip()
        if stale and span and not (quotes and _is_player_line(span, quotes)) and speech_repeats(stale, span):
            continue
        tagged = _PLAYER_TAG_AFTER_RE.match(body[candidate.end():candidate.end() + 40]) or _PLAYER_TAG_BEFORE_RE.search(
            body[max(0, candidate.start() - 60):candidate.start()]
        )
        invented = any(span and span in str(u) for u in (spoken or []))
        # A line tagged as the player's that is not what they typed ("A half
        # then," shares one word with "Half the usual of what?") is the
        # prose's, not theirs.
        if (tagged or invented) and not (quotes and _is_player_line(span, quotes)):
            continue
        last = candidate
        break
    if last is None:
        return None
    span = (last.group(1) or last.group(2) or "").strip()
    # With typed quotes, only their words make it the player's line: an answer
    # repeating the question's words ("He's the harbour reeve, Thaddeus. You
    # can find him in the office." to "Where do I find this Thaddeus, then -
    # the harbour office?") is the other person's (7B run 20, T4).
    players = _is_player_line(span, quotes) if quotes else _words_from_player(span, own, quotes)
    if players:
        return None  # the player's own line came last; the invented part is not an answer to anyone
    if not (_ADDRESSED_RE.search(span) or _replies_to_player(body, last.start(), own, quotes)):
        return None
    between = body[last.end():at]
    if between.count("\n\n") > 2 or len(between) > 700:
        return None
    # The player arrived somewhere else after that line (Saltmarrow 7B run 5,
    # T29: "What about it?" was said before "You walk into the salvager's
    # yard"); the invented part answers someone in the new place, not that
    # line. Walking on through the same scene ("As you walk, you take in the
    # sights", T16) is no arrival.
    if _ARRIVED_RE.search(between):
        return None
    tag = _SPEECH_TAG_TAIL_RE.match(between)
    cut = last.end() + (tag.end() if tag else 0)
    if cut > at:
        cut = last.end()
    return {"cut": cut, "trigger": unit, "family": family, "npc_line": span}


def _replies_to_player(body: str, start: int, own: str, quotes: list[str]) -> bool:
    """
    The line starting at ``start`` answers the player: the quotation before it
    is the player's own words, or it is the first line of the scene after the
    player asked something (7B run 7, T7: Bertram's "Ah. I'm just checking the
    old well ..." answered "What are you digging for?" without a "you").
    """
    from app.narration_pipeline import _words_from_player

    # A reply split over two quotations ('"That's an odd piece," he says, "but
    # old harbour money could fetch something."', 7B run 9, T4) is one answer:
    # look past the earlier half in the same paragraph.
    para_start = body.rfind("\n\n", 0, start)
    for prev in reversed(list(_SCENE_QUOTE_RE.finditer(body, 0, start))):
        span = (prev.group(1) or prev.group(2) or "").strip()
        if _words_from_player(span, own, quotes):
            return True
        if prev.start() > para_start:
            continue
        return False
    return any("?" in q for q in quotes)


def _cut_words(text: str) -> set[str]:
    return {
        w[:6]
        for w in re.findall(r"[a-z][a-z'\u2019]+", str(text or "").lower())
        if len(w) >= 4 and w not in _CUT_STOPWORDS
    }


def _drop_ops_of_cut_tail(turn: dict[str, Any], head: str, tail: str, player_input: str = "") -> list[str]:
    """
    Remove the ops whose only support was the cut part of the prose.

    Grants, gold and moves are also judged later by the world gates against
    the final prose; text ops (TALK, NPC_NOTE, INDEX, JOURNAL, GM, EVENT, REL,
    QUEST) are not, so a request the player never made was stored as their
    topic (T8). An op goes when more of its words are only in the cut part
    than are in the kept part, and at least two are. A move, a take or a
    payment the player's own line asked for stays (T7: "i will be on my way
    then" kept its MOVE although the leave was written after the cut).
    """
    from app.narration_pipeline import _item_head
    from app.prose_state import player_trade_offer, stated_coin_amounts

    own = str(player_input or "")
    asked_move = asked_take = asked_pay = asked_work = False
    if own:
        try:
            from app.world import _player_line, travel_intent

            own = _player_line(own)
            # Speech never asks to go ('"I run the flats."', 7B run 17, T5).
            asked_move = bool(travel_intent(re.sub(r'"[^"\n]*"|“[^”\n]*”', " ", own)))
        except Exception:
            asked_move = False
        asked_take = player_take_intent(own)
        asked_pay = player_trade_offer(own) is not None
        try:
            from app.quest_parser import player_asks_for_work

            # A job the player's line asked for is theirs (base100 T11: the QUEST op "Watch the
            # North Docks" went with the tail that answered the invented "What kind of trouble?").
            asked_work = player_asks_for_work(own)
        except Exception:
            asked_work = False

    # The cut part, kept for the engine: who a figure in the kept part was is
    # sometimes said only there (7B run 34, T2: 'A voice from the shore calls
    # out ...' kept, 'It is Ivo Garner, a chamber servant' cut, and a drawn
    # "Bryony" was made for the voice).
    dsl = turn.get("_dsl")
    if isinstance(dsl, dict) and str(tail or "").strip():
        dsl["cut_tail"] = (str(dsl.get("cut_tail") or "") + "\n\n" + str(tail)).strip()[-4000:]

    head_words = _cut_words(head)
    tail_only = _cut_words(tail) - head_words
    if not tail_only:
        return []

    def tail_bound(text: str) -> bool:
        words = _cut_words(text)
        hits = len(words & tail_only)
        return hits >= 2 and hits > len(words & head_words)

    dropped: list[str] = []
    text_ops = (
        ("conversations", ("topic", "summary"), "TALK"),
        ("index_updates", ("summary_append", "known_fact"), "NOTE"),
        ("journal", ("content",), "JOURNAL"),
        ("gm_events", ("trigger", "summary"), "GM"),
        ("events", ("title", "summary"), "EVENT"),
        ("relationships", ("summary",), "REL"),
        ("quest_marks", ("title", "step", "reward"), "QUEST"),
        ("response_drafts", ("claim",), "CLAIM"),
    )
    for key, fields, label in text_ops:
        rows = turn.get(key)
        if not isinstance(rows, list) or not rows:
            continue
        kept_rows = []
        for row in rows:
            if isinstance(row, dict) and row.get("op") != "QUEST_DONE":
                text = " ".join(str(row.get(f) or "") for f in fields)
                if text.strip() and tail_bound(text):
                    if label == "QUEST" and asked_work:
                        try:
                            from app import turn_ledger

                            turn_ledger.note("player_words", "asked_quest_kept", quest=text.strip()[:100])
                        except Exception:
                            pass
                        kept_rows.append(row)
                        continue
                    dropped.append(f"{label} {text.strip()[:100]}")
                    continue
            kept_rows.append(row)
        turn[key] = kept_rows
    head_l, tail_l = head.lower(), tail.lower()
    # A new place named only in the cut part (7B run 32, T1: the cut walked Isk
    # out to "the northernmost flats" and LOC_NEW "Northernmost Flats" was still
    # stored, though the kept scene never leaves Maud).
    places = turn.get("locations")
    if isinstance(places, list) and places:
        own_l = re.sub(r"\s+", " ", own.lower())
        kept_places = []
        for place in places:
            pname = str((place or {}).get("name") or "").strip().lower() if isinstance(place, dict) else ""
            if pname and pname in tail_l and pname not in head_l and pname not in own_l:
                dropped.append(f"LOC_NEW {pname[:60]}")
                continue
            kept_places.append(place)
        turn["locations"] = kept_places
    changes = turn.get("inventory_changes")
    if isinstance(changes, list) and changes:
        kept_changes = []
        for change in changes:
            if isinstance(change, dict):
                band = str(change.get("quantity_band") or "")
                try:
                    delta = float(change.get("quantity_delta") or 0)
                except (TypeError, ValueError):
                    delta = 0.0
                gain = (delta > 0) or (band and not band.startswith("-") and not delta)
                noun = _item_head(str(change.get("name") or ""))
                if gain and not asked_take and noun and re.search(rf"\b{re.escape(noun)}", tail_l) and not re.search(rf"\b{re.escape(noun)}", head_l):
                    dropped.append(f"GRANT {str(change.get('name') or '')[:60]}")
                    continue
            kept_changes.append(change)
        turn["inventory_changes"] = kept_changes
    player = turn.get("player")
    if isinstance(player, dict):
        band = str(player.get("gold_band") or "")
        try:
            gold = float(player.get("gold_delta") or 0)
        except (TypeError, ValueError):
            gold = 0.0
        losing = gold < 0 or band.startswith("-")
        tail_paid = _TAIL_PAY_RE.search(tail) or stated_coin_amounts(tail)["paid"]
        head_paid = _TAIL_PAY_RE.search(head) or stated_coin_amounts(head)["paid"]
        if losing and tail_paid and not head_paid and not asked_pay:
            player.pop("gold_band", None)
            player.pop("gold_delta", None)
            dropped.append("GOLD (paid only in the cut part)")
        # Coin handed to the player only in the cut part (7B run 36, T7: "Emrys
        # Slade hands you a silver coin" came after the cut at his line, and
        # the purse still went 12 -> 16).
        gaining = gold > 0 or (bool(band) and not band.startswith("-") and not gold)
        received = re.compile(
            r"\b(?:hands?|gives?|passes|presses|tosses|pays?|counts?\s+out|drops?)\s+(?:you\s+)?(?:[\w'’-]+\s+){0,4}?"
            r"(?:coins?|gold|silver|copper|crowns?|pennies|purse|pay|payment|wage)\b|\byou\s+(?:take|pocket)\s+the\s+coins?\b",
            re.I,
        )
        if gaining and received.search(tail) and not received.search(head):
            player.pop("gold_band", None)
            player.pop("gold_delta", None)
            dropped.append("GOLD (received only in the cut part)")
        dest = str(player.get("move_to_location") or player.get("move_to_location_code") or "").strip()
        dest_l = dest.lower()
        named_tail = bool(dest) and dest_l in tail_l and dest_l not in head_l
        # The player asked to go somewhere else: a place named only in the cut
        # part is the model's, not theirs (7B run 28, T4: "I walk to the town
        # hall" kept MOVE "town square", named only after the cut).
        own_names_dest = dest_l in re.sub(r"\s+", " ", own.lower())
        # The going there is only in the cut part, though the kept part names
        # the place (7B run 33, T2: "make your way back to the trading post" was
        # cut, while "the keeper of the Salt Edge Trading Post" stayed).
        dest_head = " ".join(re.findall(r"[a-z]+", re.sub(r"\[\[[^\]]*\]\]", "", dest_l))[-2:])
        going = (
            rf"\b(?:way|back|head\w*|walk\w*|return\w*|go|goes|went|set\s+off|step\w*)\s+"
            rf"(?:[\w'’-]+\s+){{0,5}}?(?:to|towards?|into|for)\s+(?:the\s+)?(?:[\w'’-]+\s+){{0,3}}?{re.escape(dest_head)}\b"
        ) if dest_head else ""
        went_in_tail = bool(going) and bool(re.search(going, tail_l)) and not re.search(going, head_l)
        if dest and asked_move and went_in_tail and not own_names_dest and not named_tail:
            named_tail = True
        if dest and asked_move and named_tail and not own_names_dest:
            player["move_to_location"] = None
            player["move_to_location_code"] = None
            turn["map_walk"] = None
            dropped.append(f"MOVE {dest[:60]} (named only in the cut part, not the player's place)")
        elif dest and not asked_move:
            left_in_tail = _TAIL_EXIT_RE.search(tail) and not _TAIL_EXIT_RE.search(head)
            if named_tail or left_in_tail:
                player["move_to_location"] = None
                player["move_to_location_code"] = None
                turn["map_walk"] = None
                dropped.append(f"MOVE {dest[:60]}")
    return dropped


def _cut_scene_at_invented_request(
    turn: dict[str, Any], player_input: str, *, floor: int = 200, earlier: list[str] | None = None
) -> dict[str, Any]:
    """
    End the narration on the line someone spoke to the player when the prose
    went on to answer it for them (playtests #75, #77).

    T6: the speech pass dropped the invented "I'll take the rye bread and
    cheese" but kept the sale it set off, so the bread, the cheese and the
    gold changed hands on a deal the player never made. T8: "You tell her you
    are looking for a sturdy set of tools" was dropped and her hand-over of
    the tools stayed. Cutting the scene at her question leaves the answer to
    the player, which is what the prose contract already asks. The kept part
    must still hold ``floor`` characters after the ordinary drops; otherwise
    the clause drops alone run, as before.
    """
    from app.narration_pipeline import drop_invented_player_speech

    if not isinstance(turn, dict):
        return turn
    text = str(turn.get("narration") or "")
    point = _scene_cut_point(text, player_input, earlier=earlier)
    if not point:
        return turn
    # The act the player's own line asked for stays, whatever answered it.
    moved, kept = asked_act_cut(text, point["cut"], player_input)
    if kept:
        _note_asked_act("scene_ended_on_line_to_player", kept, point["cut"], moved)
        point["cut"] = moved
    # The player's own line asked to go somewhere: the prose has to show the
    # going. Cutting back to an earlier line kept the MOVE and lost the journey
    # (Saltmarrow run, T95: a whole crossing cut to Una's farewell, #111).
    head = text[: point["cut"]].rstrip()
    tail = text[point["cut"]:].strip()
    try:
        from app.world import travel_intent

        # When the kept part already shows the going, the cut keeps the journey
        # (7B run 6, T7: "I go to the pile and start sorting" walked over in
        # the first sentence, and the scene then answered Oldfield's "How are
        # you finding the job?" for the player and left his "Good," hanging).
        # Only the narrated part asks to go: '"Salvage. I run the flats."'
        # is speech (7B run 17, T5: the cut was skipped and "You thank him and
        # start walking towards the salt marsh" moved the player).
        acts = re.sub(r'"[^"\n]*"|“[^”\n]*”', " ", player_line_of(player_input))
        # The one the line goes to, already talking to the player in the kept
        # part, means the player is there: "I cross the street to the tannery
        # yard, where Rohese is ..." and Rohese answering (7B run 40, T1).
        met = [
            n for n in re.findall(r"\b([A-Z][a-z]{2,})\b", acts)
            if n not in {"I", "The"} and re.search(rf"\b{re.escape(n)}\b[^.!?\n]{{0,80}}[\"“]", head)
        ]
        if travel_intent(acts) and not _SHOWN_GOING_RE.search(head) and not met:
            return turn
    except Exception:
        pass
    if not tail:
        return turn
    probe_kept, _ = drop_invented_player_speech(re.split(r"\n\s*\n", head), player_input)
    probe, _ = drop_invented_player_acts_text("\n\n".join(p for p in probe_kept if p.strip()), player_input)
    if len(probe.strip()) < floor:
        return turn
    turn["narration"] = head
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", head) if p.strip()]
    if isinstance(turn.get("narration_segments"), list):
        turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in paragraphs] or [{"label": "paragraph", "text": head}]
    cut_ops = _drop_ops_of_cut_tail(turn, head, tail, player_input)
    dsl = turn.get("_dsl")
    if isinstance(dsl, dict):
        dsl["cut_ops"] = list(dsl.get("cut_ops") or []) + cut_ops
    turn["_scene_cut"] = {
        "family": point["family"],
        "trigger": str(point["trigger"])[:300],
        "npc_line": str(point["npc_line"])[:300],
        "tail": tail[:1200],
        "tail_chars": len(tail),
        "cut_ops": cut_ops,
    }
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", "scene_ended_on_line_to_player", npc_line=str(point["npc_line"])[:200],
                         trigger=str(point["trigger"])[:200], tail_chars=len(tail), cut_ops=cut_ops)
    except Exception:
        pass
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [
            *made,
            "Ended the scene on the line spoken to the player; the prose had answered it for them"
            + (f" and {len(cut_ops)} op(s) that rested on that answer were dropped." if cut_ops else "."),
        ]
    return turn


# --- The scene ends when the player's requested trip is done (7B run 21, T2) ---
# "I head out onto the flats toward the drowned lower district": the prose
# reached "the edge of the lower district", then had her rest in a cabin,
# "decide to head back to Saltmarrow", walk back, enter the alehouse and take a
# seat at the bar. Nobody had put anything to her, so the cut at a line put to
# the player never fired, and the save went nowhere. The trip she asked for is
# the scene; the first new decision or move after its arrival is where it ends.
_ASKED_DEST_RE = re.compile(
    r"\b(?:to|toward|towards|into|onto|for|across|over)\s+(?:the\s+)?(?P<d>[^,.;!?\"“”]{2,60})",
    re.I,
)
_DEST_STOPWORDS = frozenset({
    "edge", "water", "while", "still", "keeping", "with", "hand", "back", "there", "here", "where", "side",
    "out", "away", "along", "around", "down", "through", "before", "after", "tide", "my", "the", "and",
})
_ARRIVAL_SENTENCE_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:reach|reaches|reached|arrive|arrived|find\s+yourself|found\s+yourself|"
    r"come\s+to|came\s+to|stand\s+(?:at|on|in)|stood\s+(?:at|on|in)|step\s+(?:onto|into|out\s+onto)|"
    r"stepped\s+(?:onto|into|out\s+onto)|make\s+it\s+to|made\s+it\s+to|get\s+to|got\s+to)\b",
    re.I,
)
_AFTER_ARRIVAL_ACT_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?P<v>decide|decided|resolve|resolved|rest|rested|sit|sat|settle|settled|lie|lay|"
    r"take\s+a\s+seat|took\s+a\s+seat|head\s+back|headed\s+back|turn\s+back|turned\s+back|return|returned|"
    r"walk\s+back|walked\s+back|start\s+back|started\s+back|retrace|retraced|enter|entered|step\s+inside|"
    r"stepped\s+inside|go\s+inside|went\s+inside|push\s+open|pushed\s+open|set\s+off|make\s+your\s+way\s+back|"
    r"made\s+your\s+way\s+back)\b"
    r"|\byou\s+(?:\w+ly\s+)?(?:find|found|spot|spotted)\s+[^.!?]{0,60}?\b(?:and|to)\s+(?P<v2>rest|sit|settle|sleep|lie)\b",
    re.I,
)


# The walk is for something done there: "to the salvage guild's tally house to
# ask the tallyman ..." asks to go in and ask (8B run 31, T1: the scene was cut
# at "You step inside" and the ask never happened).
_WALK_PURPOSE_RE = re.compile(
    r"\bto\s+(?:ask|see|find|speak|talk|meet|sell|buy|trade|check|get|collect|deliver|report|tell|settle|pay|sign|"
    r"look\s+for|pick\s+up|hand\s+in)\b",
    re.I,
)


_ENTRY_SENTENCE_RE = re.compile(
    r"\byou\s+(?:\w+\s+){0,3}?(?:step|steps|stepped|go|goes|went|walk|walks|walked|duck|ducks|ducked|slip|slips|slipped|"
    r"push|pushes|pushed|enter|enters|entered)\b[^.!?]{0,40}?\b(?:inside|in|into|through\s+the\s+door|open)\b"
    r"|\byou\s+(?:\w+\s+){0,2}?(?:enter|enters|entered)\b",
    re.I,
)


def _asked_destination_words(acts: str) -> set[str]:
    words: set[str] = set()
    for m in _ASKED_DEST_RE.finditer(acts):
        for w in re.findall(r"[a-z][a-z'’-]+", m.group("d").lower()):
            if len(w) >= 4 and w not in _DEST_STOPWORDS:
                words.add(w[:6])
    return words


def _asked_destination_heads(acts: str, whole: bool = False) -> set[str]:
    """The head word of each place the line walks to: "house" of "the salvage guild's tally house".

    8B run 25, T1: "You reach the salvage yard" matched "salvage" and read as
    arriving at the tally house, so the scene was cut before "You step inside".
    """
    heads: set[str] = set()
    for m in _ASKED_DEST_RE.finditer(acts):
        # "town to the salvage guild's tally house to ask the tallyman": the
        # purpose ("to ask ...") is not a place, and the last place is where it ends.
        place = re.split(r"\s+to\s+(?!(?:the|a|an|my|his|her|their|its)\b)", m.group("d").lower())[0]
        # "into the apothecary for a salve": what it is for is no part of the place.
        place = re.split(r"\s+(?:for|with|about|before|after|and|while|because|so|then)\s+", place)[0]
        # "the salvage yard in Saltmarrow": where it stands is not the place.
        place = re.split(r"\s+(?:in|at|near|by|beside|behind|outside)\s+", place)[0]
        place = re.split(r"\s+(?:to|into|toward|towards)\s+", place)[-1]
        words = [w for w in re.findall(r"[a-z][a-z'’-]+", place) if w not in _DEST_STOPWORDS]
        if words and len(words[-1]) >= 4:
            heads.add(words[-1][:6] if not whole else words[-1])
    return heads


def _completion_cut_point(text: str, player_input: str) -> dict[str, Any] | None:
    """Where a scene that ran on past the player's requested trip ends, or None."""
    from app.prose_state import sentence_spans

    own = player_line_of(player_input)
    acts = _SCENE_QUOTE_RE.sub(" ", own)
    body = str(text or "")
    if not acts.strip() or not body.strip():
        return None
    spans = sentence_spans(body)
    try:
        from app.world import travel_intent

        travelling = travel_intent(acts)
    except Exception:
        travelling = False
    dest = _asked_destination_words(acts) if travelling else set()
    if not travelling or not dest:
        return _after_act_cut_point(spans, own, acts, player_input, travelling=travelling)
    dest = _asked_destination_heads(acts) or dest
    arrived_at = -1
    for index, (_start, _end, sentence) in enumerate(spans):
        if re.search(r'["“”]', sentence):
            continue
        if _ARRIVAL_SENTENCE_RE.search(sentence) and (_cut_words(sentence) & dest or any(
            w[:6] in dest for w in re.findall(r"[a-z][a-z'’-]+", sentence.lower()) if len(w) >= 4
        )):
            arrived_at = index
            break
    after_act = _after_act_cut_point(spans, own, acts, player_input, travelling=travelling)
    if arrived_at < 0:
        return after_act
    # The sought thing found before the "arrival" is the earlier end (7B run
    # 24, T5: "You see a ship moored at the dock" came before "You step onto
    # the Black Raven", which read as the arrival).
    if after_act and after_act["cut"] < spans[arrived_at][0]:
        return after_act
    purpose = bool(_WALK_PURPOSE_RE.search(acts))
    for start, _end, sentence in spans[arrived_at + 1:]:
        if re.search(r'["“”]', sentence):
            return None  # someone speaks first: the cut at a line put to the player decides
        if purpose and _ENTRY_SENTENCE_RE.search(sentence):
            continue  # going in is part of the walk "to ask the tallyman" (8B run 31, T1)
        m = _AFTER_ARRIVAL_ACT_RE.search(sentence)
        family = ""
        if m:
            verb = m.group("v") or m.group("v2") or ""
            if not _verb_in_input(verb, acts):
                family = "after_arrival"
        if not family:
            unit = _invented_unit_family(sentence, own, player_input)
            if unit in ("decision", "movement", "labor", "taking", "manipulation"):
                family = "after_arrival"
        # Going into a building the line never named: "The door is ajar, and you
        # push it open, stepping inside" after reaching the lower district (7B
        # run 41, T3).
        if not family and re.search(
            r"\byou\s+(?:\w+\s+){0,3}?(?:push|pushes|pushed|pull|pulled|ease|eased|swing|swung)\s+(?:it|the\s+(?:door|gate))\s+open"
            r"|\b(?:step|steps|stepped|stepping|duck|ducked|ducking|slip|slipped|slipping)\s+(?:inside|in|into|through\s+the\s+door)\b",
            sentence, re.I,
        ) and not re.search(r"\b(?:inside|into|enter)\b", acts, re.I) and not _WALK_PURPOSE_RE.search(acts):
            family = "after_arrival"
        if family:
            return {"cut": start, "trigger": sentence, "family": family, "arrival": spans[arrived_at][2]}
    return None


# --- The scene ends when the player's act is done and the prose moves them on (7B runs 24-25) ---
# Run 25, T4: "I pick up the rope and coil it over my shoulder"; after
# Katerine's "Thank you" the prose went on "You step back onto the edge of the
# flat ... ready to face whatever comes next". Run 24, T5: "walk along the dock
# looking for a ship called the Black Raven"; the prose found it, then "You
# climb aboard and step into the hold ... You take the crate and walk back".
# The act is done when the prose shows it (the line's own verb) or shows the
# sought thing found; a movement the line never asked for after that ends it.
_SEEKING_RE = re.compile(r"\b(?:look\w*|search\w*|hunt\w*|seek\w*)\s+(?:\w+\s+){0,3}?for\b", re.I)
_FOUND_SENTENCE_RE = re.compile(
    r"\byou\s+(?:\w+ly\s+)?(?:see|saw|spot|spots|spotted|find|found|notice|noticed|catch\s+sight\s+of|"
    r"caught\s+sight\s+of|make\s+out|made\s+out|come\s+upon|came\s+upon)\b"
    r"|\b(?:looms?|loomed)\s+(?:ahead|before\s+you|into\s+view)\b|\bcomes?\s+into\s+view\b",
    re.I,
)
_PLAYER_ACT_VERB_RE = re.compile(r"\bi\s+(?:\w+ly\s+)?([a-z]+)", re.I)
_YOU_LEAD_RE = re.compile(r"^\W*(?:then\s+|now\s+)?you\s+(?:\w+ly\s+)?(?P<v>[a-z]+)", re.I)
_AFTER_ACT_MOVE_RE = re.compile(
    r"^\W*(?:then\s+|now\s+)?you\s+(?:\w+ly\s+)?(?P<v>step|steps|stepped|walk|walks|walked|head|heads|headed|climb|climbs|"
    r"climbed|board|boards|boarded|return|returns|returned|leave|leaves|left|go|goes|went|wander|wandered|stroll|"
    r"strolled|hurry|hurried|move|moves|moved|set\s+off|make\s+your\s+way|made\s+your\s+way)\b(?P<dest>[^,.;!?]*)",
    re.I,
)
# Moving in place is no new act: "You step back, feeling the weight of the
# coins" (run 5 T8), "You step back to observe" (run 6 T8).
_MOVE_IN_PLACE_RE = re.compile(
    r"^\s*(?:closer|nearer|forward|aside|back\s+from|away\s+from\s+the\s+counter|"
    r"(?:back|away|aside)(?!\s+(?:onto|into|out|to\s+(?:the|a|your)|toward|towards|across|through|inside|outside|"
    r"home|down|up|along|over|aboard)\b))",
    re.I,
)
# A move that goes into or onto something is a new act even with the line's
# own verb: "You climb aboard" after "I climb out of the hold" (run 24 T5).
_ENTERING_PARTICLE_RE = re.compile(r"^\s*(?:aboard|into|inside|onto|in|on\s+board|up\s+onto|down\s+into)\b", re.I)


def _after_act_cut_point(
    spans: list[tuple[int, int, str]], own: str, acts: str, player_input: str, *, travelling: bool = False
) -> dict[str, Any] | None:
    """Where the scene ends after the player's act is shown done and the prose walks them on, or None."""
    if not acts.strip() or len(spans) < 2:
        return None
    sought = _asked_destination_words(acts) if _SEEKING_RE.search(acts) else set()
    # A trip is done at its arrival (the rule above); here only a sought thing
    # found ends one (run 5 T100: "start walking back toward Saltmarrow" was
    # cut at "You walk eastward", her own walk).
    # A trip with work at its end is done when the work is (7B run 33, T2: "I
    # head down into the lower district ... and start working through the
    # wreckage of the first drowned house"; the prose worked it, then walked
    # Isk back to the trading post and moved her there).
    work_act = re.search(
        r"\band\s+(?:then\s+)?(?:start\s+|begin\s+|set\s+about\s+)?(?P<w>[a-z]{3,})", acts, re.I
    ) if travelling and not sought else None
    if work_act and _AFTER_ACT_MOVE_RE.match("You " + work_act.group("w")):
        work_act = None
    if travelling and not sought and not work_act:
        return None
    verbs = [v.lower() for v in _PLAYER_ACT_VERB_RE.findall(acts)]
    try:
        from app.world import _FOLLOW_TO_SPOT_RE as spot_walk

        if not spot_walk.search(acts):
            spot_walk = None
    except Exception:  # pragma: no cover - world always importable in the app
        spot_walk = None
    done_at = -1
    for index, (_start, _end, sentence) in enumerate(spans):
        if re.search(r'["“”]', sentence):
            continue
        low = sentence.lower()
        if sought and _FOUND_SENTENCE_RE.search(sentence) and any(
            w[:6] in sought for w in re.findall(r"[a-z][a-z'’-]+", low) if len(w) >= 4
        ):
            done_at = index
            break
        if not sought:
            lead = _YOU_LEAD_RE.match(sentence)
            if work_act:
                # Only the work counts, not the walk there.
                if lead and _verb_in_input(lead.group("v"), work_act.group(0)) and not _AFTER_ACT_MOVE_RE.match(sentence):
                    done_at = index
                    break
                continue
            if lead and verbs and _verb_in_input(lead.group("v"), acts) and not _AFTER_ACT_MOVE_RE.match(sentence):
                done_at = index
                break
            # The line's own walk to a person or spot, shown: "You walk over to
            # Kit at the edge of the flats" (7B run 34, T1; the prose went on
            # "You thank Kit and make your way towards the flats").
            if lead and verbs and _verb_in_input(lead.group("v"), acts) and spot_walk and spot_walk.search(sentence):
                done_at = index
                break
    if done_at < 0 and sought and not travelling:
        # A search the prose never "finds" still has its act shown done: "I read
        # the salvage notices ..., looking for the pay and who posted them" was
        # read, then the prose walked into the reeve's office (7B run 31, T7).
        seek_verb = re.compile(r"^(?:look|search|hunt|seek)", re.I)
        for index, (_start, _end, sentence) in enumerate(spans):
            if re.search(r'["“”]', sentence):
                continue
            lead = _YOU_LEAD_RE.match(sentence)
            if (
                lead and verbs and not seek_verb.match(lead.group("v"))
                and _verb_in_input(lead.group("v"), acts) and not _AFTER_ACT_MOVE_RE.match(sentence)
            ):
                done_at = index
                break
    from app.narration_pipeline import player_quotes

    typed = [re.sub(r"\W+", " ", q).strip().lower() for q in player_quotes(player_input)]
    if done_at < 0 and typed and not travelling:
        # A line that is mostly talk is done once its words are said (7B run 35,
        # T1: '"Morning. That plank work for the harbour master, or your own?"
        # you ask' was followed by "You step inside and find a few tools you
        # need", a repair and two invented lines).
        for index, (_start, _end, sentence) in enumerate(spans):
            plain = re.sub(r"\W+", " ", sentence).strip().lower()
            plain = re.sub(r"\s+you\s+(?:\w+ly\s+)?(?:say|ask|call|add|reply)\w*\b.*$", "", plain)
            if plain and any(q and (q in plain or plain in q) for q in typed):
                done_at = index
                break
    if done_at < 0:
        return None
    own_words = _cut_words(acts)
    for start, _end, sentence in spans[done_at + 1:]:
        if re.search(r'["“”]', sentence):
            # The player's own question is not one put to them (7B run 28, T2).
            plain = re.sub(r"\W+", " ", sentence).strip().lower()
            plain = re.sub(r"^you say\s+", "", plain)
            # '"... or your own?" you ask' (7B run 35, T1): the tag after it too.
            plain = re.sub(r"\s+you\s+(?:\w+ly\s+)?(?:say|ask|call|add|reply)\w*\b.*$", "", plain)
            if plain and any(plain in q or q in plain for q in typed if q):
                continue
            if "?" in sentence:
                return None  # something is put to the player: the cut at that line decides
            continue
        move = _AFTER_ACT_MOVE_RE.match(sentence)
        if not move:
            # "You thank her and turn to head towards the clock tower" (7B run
            # 28, T2): the move comes after "and".
            # "You push the door of The Guildhall [[L2]] open and step inside"
            # (7B run 29, T10): a longer object, and the place's code, before "and".
            joined = re.match(r"^\W*(?:then\s+)?you\s+[a-z]+(?:\s+[\w'’\[\]]+){0,8}?\s+and\s+(?:then\s+)?(.+)$", sentence, re.I | re.S)
            if joined:
                rest = re.sub(r"^(?:turn|turns)\s+to\s+", "", joined.group(1), flags=re.I)
                move = _AFTER_ACT_MOVE_RE.match("You " + rest)
        if not move:
            # Mid-sentence: "You watch for a moment, ..., then you turn and walk
            # back towards the town." (7B run 31, T5: the walk led to a new
            # encounter and a reply invented for the player).
            mid = re.search(r",\s*(?:and\s+)?then\s+you\s+(.+)$", sentence, re.I | re.S)
            if mid:
                rest = re.sub(r"^(?:turn|turns)\s+(?:and\s+|to\s+)", "", mid.group(1), flags=re.I)
                move = _AFTER_ACT_MOVE_RE.match("You " + rest)
        if not move:
            # After a lead-in clause: "With a final piece in hand, you step back
            # out onto the sea wall and make your way back to the trading post"
            # (7B run 33, T2).
            lead_in = re.match(r"^\W*(?:with|after|once|when|having|finally|at\s+last)\b[^,.;!?\"“”]{0,60},\s*you\s+(.+)$",
                               sentence, re.I | re.S)
            if lead_in:
                move = _AFTER_ACT_MOVE_RE.match("You " + lead_in.group(1))
        if not move:
            continue
        verb, dest = move.group("v"), move.group("dest")
        if _MOVE_IN_PLACE_RE.match(dest) or re.match(r"^\s*(?:your\s+)?search\b", dest, re.I):
            continue
        # "You return to the task at hand" goes back to work, not anywhere (run 5 T55).
        after_you = re.sub(r"^\W*(?:then\s+|now\s+)?you\s+", "", sentence, flags=re.I)
        if _RETURN_TO_WORK_RE.match(after_you):
            continue
        clause = re.split(r"\s+and\s+", dest, maxsplit=1)[0]
        dest_words = _cut_words(clause)
        # The line's own walk, still going ("You walk on along the dock"),
        # unless it now goes into or onto something ("climb aboard" after "I
        # climb out of the hold") or to a place the line never named.
        if _verb_in_input(verb, acts) and not _ENTERING_PARTICLE_RE.match(clause):
            if dest_words & own_words or not _WALK_PLACE_DEST_RE.search(clause):
                continue
        return {"cut": start, "trigger": sentence, "family": "after_act", "arrival": spans[done_at][2]}
    return None


def _cut_scene_after_completed_act(turn: dict[str, Any], player_input: str, *, floor: int = 200) -> dict[str, Any]:
    """End the narration after the requested trip arrives, when it runs on into new choices made for the player."""
    if not isinstance(turn, dict) or str(player_input or "").startswith("__"):
        return turn
    text = str(turn.get("narration") or "")
    point = _completion_cut_point(text, player_input)
    if not point:
        return turn
    moved, kept = asked_act_cut(text, point["cut"], player_input)
    if kept:
        _note_asked_act("scene_ended_after_requested_act", kept, point["cut"], moved)
        point["cut"] = moved
    head = text[: point["cut"]].rstrip()
    tail = text[point["cut"]:].strip()
    if not tail or len(head) < floor:
        return turn
    turn["narration"] = head
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", head) if p.strip()]
    if isinstance(turn.get("narration_segments"), list):
        turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in paragraphs] or [{"label": "paragraph", "text": head}]
    cut_ops = _drop_ops_of_cut_tail(turn, head, tail, player_input)
    # The line asked to go somewhere, so the ordinary rule keeps any MOVE; a
    # move to a place only the cut part reaches, which the line never named,
    # is the run-on's (the alehouse).
    player = turn.get("player")
    if isinstance(player, dict):
        dest = str(player.get("move_to_location") or "").strip()
        own_words = _cut_words(_SCENE_QUOTE_RE.sub(" ", player_line_of(player_input)))
        only_tail = (_cut_words(dest) - _cut_words(head)) & _cut_words(tail)
        if dest and only_tail and not (_cut_words(dest) & own_words):
            player["move_to_location"] = None
            player["move_to_location_code"] = None
            turn["map_walk"] = None
            cut_ops.append(f"MOVE {dest[:60]}")
    dsl = turn.get("_dsl")
    if isinstance(dsl, dict):
        dsl["cut_ops"] = list(dsl.get("cut_ops") or []) + cut_ops
    turn["_scene_cut"] = {
        "family": point["family"],
        "trigger": str(point["trigger"])[:300],
        "npc_line": "",
        "arrival": str(point["arrival"])[:300],
        "tail": tail[:1200],
        "tail_chars": len(tail),
        "cut_ops": cut_ops,
    }
    try:
        from app import turn_ledger

        turn_ledger.note("player_words", "scene_ended_after_requested_act", arrival=str(point["arrival"])[:200],
                         trigger=str(point["trigger"])[:200], tail_chars=len(tail), cut_ops=cut_ops)
    except Exception:
        pass
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [
            *made,
            "Ended the scene where the player's requested trip arrived; the prose had gone on to choose and move for them.",
        ]
    return turn


def _drop_invented_player_speech(turn: dict[str, Any], player_input: str, asks: Any = None) -> dict[str, Any]:
    """
    Drop quoted lines the narration gives the player that the player did not
    say (playtest #30: '"I don't think," you say. "I know."' for an input with
    no speech in it). Whole units go; segments follow; the drop is recorded.
    ``asks`` settles a "you" tag the verb list does not hold and a voiced line.
    """
    from functools import partial

    from app.narration_pipeline import drop_invented_player_speech as _drop_speech

    drop_invented_player_speech = (
        partial(_drop_speech, says=asks.speaks, voices=asks.voices) if asks is not None else _drop_speech
    )

    segments = turn.get("narration_segments")
    if isinstance(segments, list) and segments and all(isinstance(seg, dict) for seg in segments):
        # Each segment read as its paragraphs: a segment holding the whole scene
        # hid 'You turn to Percival, your voice firm. "What do I need to do?"'
        # from the dialogue-paragraph reading (8B run 133, T2).
        texts = [str(seg.get("text") or "") for seg in segments]
        split = [re.split(r"\n\s*\n", t) for t in texts]
        flat = [p for parts in split for p in parts]
        kept_flat, dropped = drop_invented_player_speech(flat, player_input)
        if not dropped:
            return turn
        kept, at = [], 0
        for parts in split:
            kept.append("\n\n".join(p for p in kept_flat[at:at + len(parts)] if p.strip()))
            at += len(parts)
        new_segments = [{**seg, "text": kept[i]} for i, seg in enumerate(segments) if kept[i].strip()]
        joined = "\n\n".join(seg["text"] for seg in new_segments).strip()
        if not joined:
            return turn
        turn["narration_segments"] = new_segments
        turn["narration"] = joined
    else:
        text = str(turn.get("narration") or "")
        if not text.strip():
            return turn
        kept, dropped = drop_invented_player_speech(re.split(r"\n\s*\n", text), player_input)
        if not dropped:
            return turn
        joined = "\n\n".join(p for p in kept if p.strip()).strip()
        if not joined:
            return turn
        turn["narration"] = joined
    check = turn.get("self_check")
    if isinstance(check, dict):
        made = check.get("corrections_made") if isinstance(check.get("corrections_made"), list) else []
        check["corrections_made"] = [
            *made,
            f"Dropped {len(dropped)} line(s) of speech the narration gave the player that the player did not say.",
        ]
    turn["_invented_player_speech"] = dropped
    return turn


def _voice_repair_enabled() -> bool:
    return str(os.getenv("AI_RPG_VOICE_REPAIR", "1")).strip().lower() not in {"0", "false", "no", "off"}


def _ensure_narration_voice(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    One prose pass to fix a narration that drifted out of second person.

    Deliberately narrow: only fires when the narration never addresses the
    player at all. Partial drift (a stray third-person sentence) is left to the
    prompt contract — a rewrite for that would cost a pass on most turns and
    risk mangling correct prose.
    """
    report = _narration_voice_drift(turn, context)
    turn["_voice_check"] = report
    if not report.get("drift") or not _voice_repair_enabled():
        return turn
    if _model_unavailable_noted(usage):
        _append_trace(trace, {"phase": phase, "event": "voice_retry_skipped", "reason": "model_unavailable"})
        return turn
    try:
        fixed = _normalize_turn(
            _retry_narration_voice(context, player_input, turn, system_prompt, timeout, usage, f"{phase}_voice", trace),
            context,
        )
        fixed["_voice_check"] = {**_narration_voice_drift(fixed, context), "repaired": True}
        _append_trace(trace, {"phase": phase, "event": "voice_retry_ok", "before": report})
        return fixed
    except LlmError as exc:
        usage.append(_failed_pass_usage(f"{phase}_voice_failed", exc))
        _append_trace(trace, {"phase": phase, "event": "voice_retry_failed", "error": str(exc)})
    return turn


def _answer_act_report(turn: dict[str, Any], player_input: str) -> dict[str, Any]:
    try:
        from app.world import check_answer_act

        return check_answer_act(player_input, str(turn.get("narration") or ""))
    except Exception:
        return {"answer_act": False, "topics": [], "hits": [], "unanswered": False}


def _retry_answer_act(
    context: dict[str, Any],
    player_input: str,
    turn: dict[str, Any],
    report: dict[str, Any],
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Rewrite a scene that owed an explanation and never gave one.

    Prose-only, like the voice repair. The substance is the model's job -- there
    is nothing deterministic to substitute here, unlike a name -- so this asks
    once and accepts the result. If the second pass still dodges, the turn
    stands: inventing the player's own explanation would be worse than a thin
    one.
    """
    existing = str(turn.get("narration") or "")
    topics = ", ".join(str(t) for t in (report.get("topics") or [])[:8])
    instruction = "\n".join(
        [
            "Rewrite this scene so it actually delivers what the player said they would say.",
            "Return ONLY the prose. No JSON, no headers, no markdown fences, no commentary.",
            "",
            f'The player\'s line was: "{str(player_input or "").strip()}"',
            "That line commits the player to explaining or telling something. The scene as",
            "written never covers it.",
            f"Cover it plainly, in the player's own words, on the subject of: {topics}." if topics else
            "Cover it plainly, in the player's own words.",
            "",
            "Keep everything else: same location, same characters, same events, same",
            "[[CODE]] references, same second-person voice, similar length. Add the missing",
            "answer into the scene; do not restart it.",
            "",
            "--- SCENE ---",
            existing[:4000],
        ]
    )
    raw = _chat_text(
        system_prompt,
        instruction,
        timeout=timeout,
        usage=usage,
        phase=f"{phase}_answer",
        max_tokens=max(_turn_max_tokens(context, "draft"), DEFAULT_RESPONSE_TOKEN_CAP),
        trace=trace,
    )
    prose = _clean_retry_prose(raw)
    if len(prose.strip()) < max(200, int(len(existing.strip()) * 0.5)):
        raise LlmError("Answer retry returned too little prose to trust.")
    spliced = _splice_prose_into_turn(turn, prose)
    if _answer_act_report(spliced, player_input).get("unanswered"):
        raise LlmError("Answer retry still did not cover what the player said they would say.")
    return spliced


def _recall_report(turn: dict[str, Any], context: dict[str, Any]) -> dict[str, Any]:
    try:
        from app.world import check_recall_specifics

        return check_recall_specifics(
            (context or {}).get("recall_contract"), str(turn.get("narration") or "")
        )
    except Exception:
        return {"required": False, "specifics": [], "stated": [], "missing": False}


def _retry_recall_specifics(
    context: dict[str, Any],
    player_input: str,
    turn: dict[str, Any],
    report: dict[str, Any],
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Rewrite a scene that owed remembered specifics and stated none.

    Unlike the answer-act retry there IS something deterministic to hand back:
    the world already wrote this down, so the record goes into the instruction
    verbatim. The model only has to place it in the prose.
    """
    contract = (context or {}).get("recall_contract") or {}
    existing = str(turn.get("narration") or "")
    specifics = ", ".join(str(s) for s in (report.get("specifics") or [])[:8])
    record = str(contract.get("record") or "").strip()
    line = str(player_input or "").strip()
    instruction = "\n".join(
        [
            "Rewrite this scene so the player actually states what they already know.",
            "Return ONLY the prose. No JSON, no headers, no markdown fences, no commentary.",
            "",
            f"The player's line was: {line}",
            "This world has already recorded the answer:",
            f"    {record[:400]}",
            f"The scene as written never states: {specifics}.",
            "Put those specifics into the player's own words in the scene. Echoing the",
            "question back is not an answer.",
            "",
            "Keep everything else: same location, same characters, same events, same",
            "[[CODE]] references, same second-person voice, similar length. Add the missing",
            "detail into the scene; do not restart it.",
            "",
            "--- SCENE ---",
            existing[:4000],
        ]
    )
    raw = _chat_text(
        system_prompt,
        instruction,
        timeout=timeout,
        usage=usage,
        phase=f"{phase}_recall",
        max_tokens=max(_turn_max_tokens(context, "draft"), DEFAULT_RESPONSE_TOKEN_CAP),
        trace=trace,
    )
    prose = _clean_retry_prose(raw)
    if len(prose.strip()) < max(200, int(len(existing.strip()) * 0.5)):
        raise LlmError("Recall retry returned too little prose to trust.")
    spliced = _splice_prose_into_turn(turn, prose)
    if _recall_report(spliced, context).get("missing"):
        raise LlmError("Recall retry still did not state the remembered specifics.")
    return spliced


def _ensure_recall_specifics(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One prose pass when the prose owed a remembered name or amount and gave none."""
    report = _recall_report(turn, context)
    turn["_recall_check"] = report
    if not report.get("missing") or not _answer_repair_enabled():
        return turn
    if _model_unavailable_noted(usage):
        _append_trace(trace, {"phase": phase, "event": "recall_retry_skipped", "reason": "model_unavailable"})
        return turn
    try:
        fixed = _normalize_turn(
            _retry_recall_specifics(
                context, player_input, turn, report, system_prompt, timeout, usage, phase, trace
            ),
            context,
        )
        fixed["_recall_check"] = {**_recall_report(fixed, context), "repaired": True}
        _append_trace(trace, {"phase": phase, "event": "recall_retry_ok", "before": report})
        return fixed
    except LlmError as exc:
        usage.append(_failed_pass_usage(f"{phase}_recall_failed", exc))
        _append_trace(trace, {"phase": phase, "event": "recall_retry_failed", "error": str(exc)})
    return turn


def _ensure_answer_act(
    turn: dict[str, Any],
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """One prose pass when the player promised an explanation and got none."""
    report = _answer_act_report(turn, player_input)
    turn["_answer_check"] = report
    if not report.get("unanswered") or not _answer_repair_enabled():
        return turn
    if _model_unavailable_noted(usage):
        _append_trace(trace, {"phase": phase, "event": "answer_retry_skipped", "reason": "model_unavailable"})
        return turn
    try:
        fixed = _normalize_turn(
            _retry_answer_act(
                context, player_input, turn, report, system_prompt, timeout, usage, phase, trace
            ),
            context,
        )
        fixed["_answer_check"] = {
            **_answer_act_report(fixed, player_input),
            "repaired": True,
        }
        _append_trace(trace, {"phase": phase, "event": "answer_retry_ok", "before": report})
        return fixed
    except LlmError as exc:
        usage.append(_failed_pass_usage(f"{phase}_answer_failed", exc))
        _append_trace(trace, {"phase": phase, "event": "answer_retry_failed", "error": str(exc)})
    return turn


def _answer_repair_enabled() -> bool:
    return str(os.getenv("AI_RPG_ANSWER_REPAIR", "1")).strip().lower() not in {"0", "false", "no"}


def _retry_missing_narration(
    context: dict[str, Any],
    player_input: str,
    system_prompt: str,
    timeout: int,
    usage: list[dict[str, Any]],
    phase: str,
    trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    cleaned_context = _clean_context_for_handoff(_compact_turn_context(context), f"{phase}_context_cleanup", trace)
    prompt = {
        "repair_task": "The previous turn JSON had no usable narration. Return a complete turn JSON with narration_segments containing playable prose.",
        "world_turn_prompt": json.loads(build_user_prompt(cleaned_context, player_input)),
        "rules": [
            "Return JSON only.",
            "Include narration_segments with at least one object whose text is non-empty.",
            "Include scene_plan with 1-6 focus_points plus player, self_check, turn_summary, and scene_focus.",
            "For opening_scene or continue_scene, do not invent a player action.",
        ],
    }
    hide_words, keep_words = _narration_sample_cover(context)
    return _chat_json(
        system_prompt,
        json.dumps(prompt, ensure_ascii=True, separators=(",", ":")),
        timeout=timeout,
        usage=usage,
        phase=phase,
        max_tokens=_turn_max_tokens(context, "draft", compact=True),
        trace=trace,
        hide_words=hide_words,
        keep_words=keep_words,
    )


def _try_dsl_draft(
    context: dict[str, Any],
    player_input: str,
    timeout: int,
    usage: list[dict[str, Any]],
    trace: list[dict[str, Any]],
    system_prompt: str | None = None,
    active_context: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Attempt NAR+OPS draft. Returns turn dict or None to fall back to JSON draft.

    Returns None only when the model answered and the answer could not be
    read. A transport failure, a timeout, or a missing model is raised instead:
    the JSON draft would hit the same wall, and on a timeout it would wait the
    full draft timeout a second time before the turn fell back.
    """
    if not draft_mode_enabled():
        return None
    if active_context is None:
        active_context = _clean_context_for_handoff(context, "planner_to_dsl_draft", trace)
    dsl_prompt = build_dsl_user_prompt(active_context, player_input)
    light = _is_light_question(player_input)
    max_tokens = 420 if light else min(_turn_max_tokens(active_context, "draft"), 1400)
    dsl_system = system_prompt or DSL_SYSTEM_PROMPT
    if light:
        dsl_system = (
            dsl_system.rstrip()
            + "\n\nThis player turn is a short question. Answer it directly in 2-5 sentences. Do not pad the narration."
        )
    try:
        hide_words, keep_words = _narration_sample_cover(active_context)
        raw = _chat_text(
            dsl_system,
            dsl_prompt,
            timeout=timeout,
            usage=usage,
            phase="draft_dsl",
            max_tokens=max_tokens,
            trace=trace,
            hide_words=hide_words,
            keep_words=keep_words,
        )
    except LlmError as exc:
        _append_trace(trace, {"phase": "draft_dsl", "event": "failed", "error": str(exc)})
        if _is_model_unavailable_error(exc):
            raise _attach_model_usage(exc, usage, trace)
        return None
    try:
        turn = parse_dsl_turn(raw, player_input=player_input)
        dsl_meta = turn.get("_dsl") if isinstance(turn.get("_dsl"), dict) else {}
        turn = _clean_turn_for_handoff(_normalize_turn(turn), "dsl_to_verify", trace)
        _append_trace(
            trace,
            {
                "phase": "draft_dsl",
                "event": "transcoded",
                "narration_chars": _narration_char_count(turn),
                "ops_count": dsl_meta.get("ops_count"),
                "malformed_ops": int(dsl_meta.get("malformed_ops") or 0),
                # What each skipped line was (playtest #43: kept here, not in
                # self_check, so the verifier does not try to answer them).
                "malformed_op_notes": list(dsl_meta.get("malformed_op_notes") or [])[:6],
                # Lines whose opcode is not on the list. They used to vanish
                # untraced, so a model writing QUEST before it existed lost the
                # line with no record.
                "unknown_ops": list(dsl_meta.get("unknown_ops") or [])[:8],
                # Ops left out because their only value was None / empty (#163).
                "placeholder_ops": list(dsl_meta.get("placeholder_ops") or [])[:24],
            },
        )
        return turn
    except (TurnDslError, LlmError, ValueError) as exc:
        _append_trace(
            trace,
            {
                "phase": "draft_dsl",
                "event": "parse_failed",
                "error": str(exc),
                "raw_preview": str(raw)[:800],
            },
        )
        # If model emitted usable prose without valid ops, salvage narration-only turn.
        try:
            from app.turn_dsl import split_nar_ops

            narration, _ops = split_nar_ops(raw)
            if len(narration.strip()) >= 200:
                salvaged = _narration_only_turn_from_text(narration, active_context, f"dsl_ops_failed: {exc}")
                salvaged = _clean_turn_for_handoff(_normalize_turn(salvaged), "dsl_salvage_to_verify", trace)
                usage.append({"phase": "draft_dsl_salvage", "chars": len(raw), "estimated_tokens": estimated_tokens(raw)})
                return salvaged
        except Exception:
            pass
        return None


def generate_turn(context: dict[str, Any], player_input: str) -> dict[str, Any]:
    from app.generation_progress import begin as progress_begin
    from app.generation_progress import end as progress_end
    from app.generation_progress import fail as progress_fail
    from app.generation_progress import set_preview as progress_preview
    from app.generation_progress import update as progress_update

    usage: list[dict[str, Any]] = []
    trace: list[dict[str, Any]] = []
    # A timeout is a ceiling, not a delay: raising it costs a fast machine
    # nothing, and the cost of hitting it is the worst failure this app has --
    # the turn silently falls back to canned deterministic prose.
    #
    # Measured on an RTX 4070 Ti with qwen3:8b and a ~9k-token packet, the draft
    # call took 27-37s on an idle GPU and 75-100s with an ordinary desktop load
    # on the card (a second model runner, a recorder, a browser). The old 90s
    # default sat *inside* that range: a continuity probe timed out at exactly
    # 90s, and a 100-turn run measured drafts at 99.7s. Anyone on slower hardware
    # than this, or merely watching a video, was falling back every turn.
    timeout = _model_timeout(300, 900, "AI_RPG_TURN_DRAFT_TIMEOUT")
    verify_timeout = _model_timeout(150, 480, "AI_RPG_TURN_VERIFY_TIMEOUT")
    base_config = get_model_config(ignore_override=True)
    # Session theme bias: soft on-the-fly genre lean (isekai RPG etc.) while keeping DM core.
    playthrough_options = (
        ((context.get("settings") or {}).get("playthrough_options") or {})
        if isinstance(context, dict)
        else {}
    )
    playthrough_options = playthrough_options if isinstance(playthrough_options, dict) else {}
    session_theme = playthrough_options.get("session_theme")
    session_theme = session_theme if isinstance(session_theme, dict) else None
    # Optional hard routing: theme_model or theme_adapter_map[adapter_hint] → model name for this turn.
    config = apply_theme_model_routing(base_config, session_theme)
    system_prompt, verify_prompt, prompt_degraded = fitting_system_prompts(config)
    if prompt_degraded:
        _warn_compact_contract_once(context_window_tokens(config))
    theme_block = theme_prompt_block(session_theme, playthrough_options)
    # In a plotted town the movement bullets are the town ones (docs/TownGrid.md 5.3).
    dsl_system_prompt = dsl_system_prompt_for(context)
    # Depth, voice, answer, and recall repairs ask for prose only. They used
    # to carry the full JSON contract (~9.5k tokens) as their system prompt,
    # a prefix no other call in the turn shares, so every repair re-read the
    # whole contract for rules about a JSON shape it was told not to return.
    prose_system_prompt = PROSE_REPAIR_SYSTEM_PROMPT
    is_opening = str(player_input or "").startswith("__opening_scene_request__")
    if theme_block:
        system_prompt = f"{system_prompt.rstrip()}\n\n{theme_block}"
        dsl_system_prompt = f"{dsl_system_prompt.rstrip()}\n\n{theme_block}"
        prose_system_prompt = f"{prose_system_prompt.rstrip()}\n\n{theme_block}"
    avoid_block = anti_repetition_block(context)
    if avoid_block:
        system_prompt = f"{system_prompt.rstrip()}\n\n{avoid_block}"
        dsl_system_prompt = f"{dsl_system_prompt.rstrip()}\n\n{avoid_block}"
        prose_system_prompt = f"{prose_system_prompt.rstrip()}\n\n{avoid_block}"
    if is_opening:
        open_block = opening_feel_prompt_block(session_theme, playthrough_options)
        if open_block:
            system_prompt = f"{system_prompt.rstrip()}\n\n{open_block}"
            dsl_system_prompt = f"{dsl_system_prompt.rstrip()}\n\n{open_block}"
    # A local model reuses its KV cache only for an identical token prefix, so
    # every call after the draft starts with the draft's exact system prompt and
    # carries its own contract after it. The openai provider keeps the small
    # per-task prompts. The draft call sends the same prompt either way.
    draft_system_prompt = dsl_system_prompt if draft_mode_enabled() else system_prompt
    verify_prompt = system_prompt_for_phase(config, draft_system_prompt, "verify", verify_prompt)
    prose_system_prompt = system_prompt_for_phase(config, draft_system_prompt, "prose_repair", prose_system_prompt)
    depth_system_prompt = system_prompt_for_phase(config, draft_system_prompt, "json_depth", system_prompt)
    progress_begin(
        "opening" if is_opening else "turn",
        total_steps=6,
        detail="Preparing context for the model…",
    )
    progress_update(
        "start",
        "Building the turn context packet…",
        step=1,
        line="Collecting world state and planner packet.",
    )
    _append_trace(
        trace,
        {
            "phase": "pipeline",
            "event": "start",
            "draft_mode": "dsl" if draft_mode_enabled() else "json",
            "handoff_model": [
                "world.build_prompt_context planner packet",
                "deterministic context cleanup before draft",
                "draft NAR+OPS model call (default) with deterministic transcoder",
                "JSON draft fallback when DSL parse fails",
                "deterministic draft payload cleanup before verifier",
                "certainty-based verification policy scoring",
                "malformed JSON repair or retry when needed",
                "verifier verdict call (pass or revise plus a patch of only the changed keys) when remaining checks require it",
                "deterministic verified payload cleanup before world application",
                "optional adaptive paragraph narration pipeline when AI_RPG_NARRATION_PIPELINE is on",
                "narration depth retry when needed (or after pipeline floor miss)",
                "world.apply_turn SQLite state application or deterministic fallback",
            ],
            "narration_pipeline_enabled": pipeline_enabled(),
            "note": "Trace contains observable prompts, raw model outputs, parsed JSON, handoff cleanup decisions, verifier verdict and self_check, errors, and fallback decisions. It cannot include private hidden chain-of-thought that the model did not return.",
            "provider": config.get("provider"),
            "shared_prompt_prefix": shares_prompt_prefix(config),
            "mle_model": config.get("mle_model"),
            "api_model": config.get("api_model"),
            "check_profile": model_check_profile(config),
            "draft_token_budget": _turn_max_tokens(context if isinstance(context, dict) else {}, "draft", config=config),
            "verify_token_budget": _turn_max_tokens(context if isinstance(context, dict) else {}, "verify", config=config),
            "theme_model_source": config.get("theme_model_source") or "",
            "theme_model_active": config.get("theme_model_active") or "",
            "adapter_hint": (session_theme or {}).get("adapter_hint") if session_theme else "",
            "draft_timeout_seconds": timeout,
            "verify_timeout_seconds": verify_timeout,
        },
    )
    try:
        # Scope so nested _chat_content / pipeline calls use the themed model.
        if isinstance(context, dict) and "active_quests" not in context:
            # The planner packet does not carry the player's quests; the
            # handoff keeps this key and prompts.py shows it.
            context["active_quests"] = _load_active_quests_snapshot()
        with model_config_scope(config):
            result = _generate_turn_body(
                context,
                player_input,
                usage=usage,
                trace=trace,
                timeout=timeout,
                verify_timeout=verify_timeout,
                config=config,
                system_prompt=system_prompt,
                verify_prompt=verify_prompt,
                dsl_system_prompt=dsl_system_prompt,
                prose_system_prompt=prose_system_prompt,
                depth_system_prompt=depth_system_prompt,
                progress_update=progress_update,
                progress_preview=progress_preview,
                progress_end=progress_end,
                progress_fail=progress_fail,
            )
            # The story is told where the player is (Stell, 2026-10-24): a
            # scene where_ended checks as ending elsewhere, on a line that asked
            # to go nowhere, is re-drafted once with one correction riding on
            # the re-draft only (app/scene_drift.py).
            from app import scene_drift

            def _redraft(note: str) -> dict[str, Any]:
                extra = f"\n\n{note}"
                return _generate_turn_body(
                    context,
                    player_input,
                    usage=usage,
                    trace=trace,
                    timeout=timeout,
                    verify_timeout=verify_timeout,
                    config=config,
                    system_prompt=f"{system_prompt.rstrip()}{extra}",
                    verify_prompt=verify_prompt,
                    dsl_system_prompt=f"{(dsl_system_prompt or DSL_SYSTEM_PROMPT).rstrip()}{extra}",
                    prose_system_prompt=f"{(prose_system_prompt or PROSE_REPAIR_SYSTEM_PROMPT).rstrip()}{extra}",
                    depth_system_prompt=f"{(depth_system_prompt or system_prompt).rstrip()}{extra}",
                    progress_update=progress_update,
                    progress_preview=progress_preview,
                    progress_end=progress_end,
                    progress_fail=progress_fail,
                )

            result = scene_drift.check(result, player_input, _redraft, usage=usage, trace=trace)
            # The narration is final here (pipeline, prose repairs and the
            # verifier are done), so the parser reads what the player reads.
            # The parser is an engine reader that binds givers by name, not the
            # narrator: it reads the real names (app/narrator_view.py).
            from app.narrator_view import suspended as _reader_ask

            with _reader_ask():
                result = _run_quest_parser(
                    result,
                    context,
                    player_input,
                    usage=usage,
                    trace=trace,
                    timeout=_model_timeout(60, 180, "AI_RPG_QUEST_PARSER_TIMEOUT"),
                )
            # What the final scene made happen, as events the engine checks
            # (app/interpreter.py, #154, #157): world.apply_turn runs it after
            # its own edits to the prose and with the turn's new people on the
            # roster, so it reads the scene the player reads. The model config
            # rides along so its asks use this turn's model.
            if isinstance(result, dict):
                result["_interpreter_pending"] = {"config": dict(config or {})}
        narr = ""
        if isinstance(result, dict):
            narr = str(result.get("narration") or "")
            if not narr:
                segs = result.get("narration_segments") or []
                narr = "\n\n".join(
                    str(s.get("text") or "") for s in segs if isinstance(s, dict)
                )
            if narr.strip():
                progress_preview(narr.strip(), append_paragraph=False)
        progress_update(
            "done",
            "Scene ready.",
            step=6,
            line=f"Finished ({len(narr)} characters).",
        )
        progress_end(detail="Scene ready.")
        return result
    except Exception as exc:
        progress_fail(str(exc)[:240])
        raise


def _interpreter_enabled() -> bool:
    """AI_RPG_INTERPRETER=0|off turns the interpreter's asks off (the summary is still built from the prose)."""
    raw = str(os.environ.get("AI_RPG_INTERPRETER", "") or "").strip().lower()
    return raw not in {"0", "false", "no", "off"}


def _interpreter_ask(
    *,
    usage: list[dict[str, Any]] | None,
    trace: list[dict[str, Any]] | None,
    timeout: int,
    config: dict[str, Any] | None,
):
    """One interpreter ask through _chat_text (prompt, reply and seconds in the trace and model_usage)."""
    from app import interpreter

    def ask(phase: str, prompt: str, max_tokens: int) -> str:
        call = lambda: _chat_text(  # noqa: E731
            interpreter.SYSTEM_PROMPT,
            prompt,
            timeout=timeout,
            usage=usage,
            phase=phase,
            max_tokens=max_tokens,
            trace=trace,
            temperature=0.0,
        )
        if config:
            with model_config_scope(config):
                return call()
        return call()

    return ask


def _read_gold(
    narration: str,
    *,
    usage: list[dict[str, Any]] | None = None,
    trace: list[dict[str, Any]] | None = None,
    timeout: int = 60,
    config: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """
    The interpreter's gold asks over the scene (app/interpreter.read_gold, #41):
    does money leave the player, does money reach them, each confirmed by a
    second ask. None when the interpreter is off or there is no prose (the
    engine then keeps what its own rules decided). world.apply_turn calls it.
    """
    if not _interpreter_enabled() or not str(narration or "").strip():
        return None
    from app import interpreter

    try:
        ask = _interpreter_ask(usage=usage, trace=trace, timeout=timeout, config=config)
        return interpreter.read_gold(str(narration), ask)
    except Exception as exc:  # never break a turn
        return {"out": None, "in": None, "answers": {}, "report": {"error": _trim_text(f"{exc.__class__.__name__}: {exc}", 300)}}


def _run_interpreter(
    turn: Any,
    player_input: str,
    *,
    usage: list[dict[str, Any]] | None = None,
    trace: list[dict[str, Any]] | None = None,
    timeout: int = 60,
    records: dict[str, Any] | None = None,
    config: dict[str, Any] | None = None,
) -> Any:
    """
    Read the deaths and destructions the final prose shows as events
    (turn["interpreted_events"], applied by world.apply_turn), hold the prose
    to the dead, and write the turn summary from those events and the prose
    (#157 a). world.apply_turn calls it with its own records, after its edits.

    Each ask goes through _chat_text with the turn's usage and trace, so its
    prompt, raw reply and seconds are in the turn trace and model_usage;
    ``config`` is the turn's model (generate_turn's theme routing).
    Nothing here may break a turn: any failure is traced and the turn goes on.
    """
    if not isinstance(turn, dict):
        return turn
    from app import interpreter

    started = time.time()
    record: dict[str, Any] = {"phase": "interpreter", "event": "skipped", "enabled": _interpreter_enabled()}
    narration = str(turn.get("narration") or "")
    if not narration:
        narration = "\n\n".join(
            str(s.get("text") or "") for s in (turn.get("narration_segments") or []) if isinstance(s, dict)
        )
    try:
        from app.narration_pipeline import player_quotes

        quotes = player_quotes(player_input)
    except Exception:
        quotes = []
    events: list[dict[str, Any]] = []
    try:
        if record["enabled"] and narration.strip():
            if records is None:
                with connect().closing() as conn:
                    records = interpreter.load_records(conn)
            records = {**records, "player_quotes": quotes, "player_line": str(player_input or "")}
            ask = _interpreter_ask(usage=usage, trace=trace, timeout=timeout, config=config)
            # The turn's rolls ride along: a death the attack roll did not allow is refused (#85, #129).
            out = interpreter.run(narration, records, ask, turn)
            events = out["events"]
            if out.get("with_player"):
                turn["_shown_with_player"] = list(out["with_player"])
            record.update(out["report"])
            record["event"] = "read"
            # An untargeted attack roll resolved against the row found after the draft (F186):
            # the combat block the engine applies (world.apply_turn), so the line has its hit.
            if isinstance(out["report"].get("combat_after_draft"), dict):
                turn["_deterministic_combat"] = out["report"]["combat_after_draft"]
            if out["narration"] != narration:
                narration = out["narration"]
                turn["narration"] = narration
                paragraphs = [p.strip() for p in re.split(r"\n\s*\n", narration) if p.strip()]
                turn["narration_segments"] = [{"label": "paragraph", "text": p} for p in (paragraphs or [narration])]
                record["narration_repaired"] = True
        if events:
            turn["interpreted_events"] = events
    except Exception as exc:
        record["event"] = "error"
        record["error"] = _trim_text(f"{exc.__class__.__name__}: {exc}", 400)
    # The summary carries the events, then a line from the final prose; the
    # model's own summary is kept in the trace only (it invented and
    # contradicted the prose on the 8B, #157 a).
    try:
        record["model_summary"] = str(turn.get("turn_summary") or "")[:700]
        built = interpreter.summary(events, narration, player_quotes=quotes, attack_beats=record.get("attack_beats"))
        if built:
            turn["turn_summary"] = built
            record["summary"] = built
    except Exception as exc:
        record["summary_error"] = _trim_text(f"{exc.__class__.__name__}: {exc}", 200)
    record["seconds"] = round(time.time() - started, 3)
    _append_trace(trace, record)
    return turn


def _quest_parser_mode() -> str:
    """
    "checked" (default): the engine finds offer lines, one small ask fills the
    card, a second checks it (app/quest_offers.py). "legacy": the one-shot parser
    that read the whole turn. "off": no model call; narrator marks still flow
    only in legacy mode, since checked mode trusts no unverified mark.
    AI_RPG_QUEST_PARSER=0|off|legacy|checked.
    """
    raw = str(os.environ.get("AI_RPG_QUEST_PARSER", "") or "").strip().lower()
    if raw in {"0", "false", "no", "off"}:
        return "off"
    if raw == "legacy":
        return "legacy"
    return "checked"


def _quest_parser_enabled() -> bool:
    """AI_RPG_QUEST_PARSER=0 turns the model calls off; see _quest_parser_mode."""
    return _quest_parser_mode() != "off"


def _load_active_quests_snapshot() -> list[dict[str, Any]]:
    """Read-only: the player's active quests in the compact prompt shape."""
    try:
        from app.quests import quest_context_for_llm

        with connect().closing() as conn:
            return list(quest_context_for_llm(conn) or [])[:8]
    except Exception:
        return []


def _quest_parser_inputs(context: dict[str, Any] | None) -> dict[str, list[dict[str, Any]]]:
    """NPCs, places, active quests and offers the parser may reference, from the turn context."""
    ctx = context if isinstance(context, dict) else {}
    npcs: list[dict[str, Any]] = []
    places: list[dict[str, Any]] = []
    seen_npcs: set[str] = set()
    seen_places: set[str] = set()
    current = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    for loc in [current, *(ctx.get("locations") or [])]:
        if not isinstance(loc, dict):
            continue
        key = str(loc.get("code") or loc.get("name") or "").strip()
        if key and key not in seen_places:
            seen_places.add(key)
            places.append({"code": str(loc.get("code") or ""), "name": str(loc.get("name") or "")})
        for npc in loc.get("npcs") or []:
            if not isinstance(npc, dict):
                continue
            nkey = str(npc.get("code") or npc.get("name") or "").strip()
            if nkey and nkey not in seen_npcs:
                seen_npcs.add(nkey)
                npcs.append(
                    {
                        "code": str(npc.get("code") or ""),
                        "name": str(npc.get("name") or ""),
                        "role": str(npc.get("role") or ""),
                        # At the player's place: only these can be "the scribe" in the prose.
                        "here": bool(current) and (
                            loc is current
                            or (bool(loc.get("code")) and str(loc.get("code")) == str(current.get("code") or ""))
                        ),
                    }
                )
    return {
        "npcs": npcs[:16],
        "locations": places[:12],
        "active_quests": [q for q in (ctx.get("active_quests") or []) if isinstance(q, dict)][:8],
        "open_offers": _parser_open_offers(ctx),
    }


def _parser_open_offers(ctx: dict[str, Any]) -> list[dict[str, Any]]:
    """The offers on record, each with its code, for the parser's reference binding.

    The prompt's slim ``open_offers`` rows carry an id and no code, so every job
    was dropped from ``open_jobs`` and no retell could bind by reference (staged
    full7, factions T3: accepting @Q2 minted a second "Package Delivery").
    A job's code is "Q" and its id (quests.create_quest), so the id is read as
    the code; the engine's own list (``open_quest_offers``) lends the giver.
    """
    full = {str(o.get("id")): o for o in (ctx.get("open_quest_offers") or []) if isinstance(o, dict)}
    out: list[dict[str, Any]] = []
    for row in [o for o in (ctx.get("open_offers") or []) if isinstance(o, dict)][:12]:
        row = dict(row)
        if not row.get("code") and str(row.get("id") or "").isdigit():
            row["code"] = f"Q{int(row['id'])}"
        record = full.get(str(row.get("id")))
        if record and not row.get("giver") and record.get("giver"):
            row["giver"] = record.get("giver")
        out.append(row)
    return out


def _quest_gate_memory(context: dict[str, Any] | None) -> dict[str, Any]:
    """
    Last turn's player line and whether a conversation is still going, for the
    quest gate (playtest #81). A giver can answer an ask for work a turn late,
    so the gate reads the ask from the engine's own turn summaries, not from
    the narration it is judging.
    """
    ctx = context if isinstance(context, dict) else {}
    previous = ""
    memory = ctx.get("speech_memory") if isinstance(ctx.get("speech_memory"), dict) else {}
    rows = [r for r in (ctx.get("turn_summaries") or []) if isinstance(r, dict)]
    if "previous_player_line" in memory:
        # The engine's own record of last turn's line; turn_summaries is
        # filtered by relevance and can drop that turn.
        previous = str(memory.get("previous_player_line") or "")
    elif rows:
        last = max(rows, key=lambda r: _int_or_zero(r.get("turn")))
        summary = str(last.get("summary") or "")
        if summary.startswith("player:"):
            previous = re.split(r"\n\nResolved player references|\.\s+response:", summary[len("player:"):], maxsplit=1)[0].strip()
    conversation = ctx.get("conversation") if isinstance(ctx.get("conversation"), dict) else {}
    turn_conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    talking = bool(conversation.get("target") or turn_conv.get("addressed") or turn_conv.get("listening"))
    return {"previous_input": previous[:600], "talking_to_someone": talking}


def _int_or_zero(value: Any) -> int:
    try:
        return int(value or 0)
    except (TypeError, ValueError):
        return 0


def _run_quest_parser(
    turn: Any,
    context: dict[str, Any] | None,
    player_input: str,
    *,
    usage: list[dict[str, Any]] | None = None,
    trace: list[dict[str, Any]] | None = None,
    timeout: int = 90,
    use_model: bool = True,
) -> Any:
    """
    Read the final narration for quest material and attach turn["quest_changes"].

    Checked mode (default, 2026-10-18): the engine finds the spoken lines that
    could offer work (app/quest_offers.find_offer_candidates), one small ask
    fills a card from each line, a second small ask checks the card against
    the passage, and a progress check does the same for a step of an active
    job shown done. The narrator's QUEST marks are hints to look at a line,
    never a card on their own. Legacy mode keeps the one-shot parser.
    world.apply_turn validates and instates the result either way. Nothing
    here may break a turn: any failure is traced and the turn goes on.
    """
    if not isinstance(turn, dict):
        return turn
    started = time.time()
    marks = [m for m in (turn.get("quest_marks") or []) if isinstance(m, dict)]
    narration = str(turn.get("narration") or "")
    if not narration:
        narration = "\n\n".join(
            str(s.get("text") or "") for s in (turn.get("narration_segments") or []) if isinstance(s, dict)
        )
    mode = _quest_parser_mode()
    record: dict[str, Any] = {
        "phase": "quest_parser",
        "event": "skipped",
        "marks": len(marks),
        "enabled": mode != "off",
        "mode": mode,
    }
    empty = {"new": [], "updates": []}
    try:
        from app import quest_parser as qp

        record["phase"] = qp.PARSER_PHASE
        inputs = _quest_parser_inputs(context)
        memory = _quest_gate_memory(context)
        # Which branch opened the gate, or "" when it stayed shut, so a turn
        # review can see why an offer was or was not read (playtest #81).
        gate_reason = qp.quest_parse_gate(
            narration,
            player_input,
            marks=marks,
            active_quests=inputs["active_quests"],
            open_offers=inputs["open_offers"],
            **memory,
        )
        gate = bool(gate_reason)
        # A wait or a sleep: what the narrator tells happening in it is its own
        # scene, not the player's doing, so no job is read from it or finished
        # by it (fantasy100 T70: "!wait 240 sleep" told a morning of woodcutting
        # and filed "cut firewood"). world.apply_turn holds the same line.
        if gate and str(player_input or "").lstrip().startswith("__wait_request__"):
            from app import turn_ledger

            turn_ledger.note("quest", "wait_turn_not_read", gate_reason=gate_reason)
            record["wait_turn"] = True
            gate = False
        record["gate"] = gate
        record["gate_reason"] = gate_reason
        parsed: dict[str, Any] = dict(empty)
        if gate and use_model and mode == "legacy":
            system, user = qp.build_parser_prompt(narration, player_input, marks=marks, **inputs)
            record["prompt_chars"] = len(system) + len(user)
            raw: Any = None
            try:
                raw = _chat_json(
                    system,
                    user,
                    timeout=timeout,
                    usage=usage,
                    phase=qp.PARSER_PHASE,
                    max_tokens=qp.PARSER_MAX_TOKENS,
                    trace=trace,
                )
                parsed = qp.parse_reply(raw)
                record["event"] = "parsed"
            except Exception as exc:  # model down, bad JSON, timeout: marks alone
                record["event"] = "model_failed"
                record["error"] = _trim_text(str(exc) or exc.__class__.__name__, 400)
            record["raw_reply"] = raw
            changes = qp.merge_marks(parsed, marks)
        elif gate and use_model and mode == "checked":
            from app import quest_offers as qo

            def ask(system: str, user: str, *, max_tokens: int, phase: str) -> Any:
                return _chat_json(
                    system, user, timeout=timeout, usage=usage, phase=phase, max_tokens=max_tokens, trace=trace
                )

            # The jobs already offered or taken, by code: a job told again under
            # another name binds to its reference (Stell, 2026-10-18).
            open_jobs = [
                {"code": q.get("code"), "title": q.get("title"), "giver": q.get("giver") or q.get("giver_name") or "",
                 "status": status}
                for status, rows in (("offered", inputs["open_offers"]), ("active", inputs["active_quests"]))
                for q in rows
                if isinstance(q, dict) and q.get("code") and q.get("title")
            ]
            asked = qp.player_asks_for_work(player_input) or qp.answers_last_ask(
                player_input, memory.get("previous_input") or "", bool(memory.get("talking_to_someone"))
            )
            # The player taking on work no job on record can be: the other
            # side's answer is read as the offer (fantasy100 F195).
            took = qo.accepts_unrecorded_work(player_input, open_jobs, npcs=inputs["npcs"])
            offers = qo.run_offer_pass(
                narration,
                player_input,
                npcs=inputs["npcs"],
                locations=inputs["locations"],
                marks=marks,
                asked_for_work=asked,
                ask=ask,
                open_jobs=open_jobs,
                took_on_work=took,
            )
            if took:
                record["took_on_unrecorded_work"] = True
            progress = qo.run_progress_pass(narration, player_input, active=inputs["active_quests"], ask=ask)
            typed = qo.typed_accepts(player_input, inputs["open_offers"], npcs=inputs["npcs"])
            parsed = {"new": offers["new"], "updates": [*typed, *progress["updates"]], "worked": progress.get("worked") or []}
            record["offers"] = {k: offers.get(k) for k in ("candidates", "dropped", "fills", "checks")}
            record["progress"] = {k: progress.get(k) for k in ("candidates", "checks", "worked")}
            record["asks"] = len(offers["fills"]) + len(offers["checks"]) + len(progress["checks"]) + sum(
                1 for c in progress["checks"] if isinstance(c, dict) and "deed" in c
            )
            record["event"] = "checked" if (offers["candidates"] or progress["candidates"]) else "no_candidates"
            # QUEST marks were read as hints above; only the narrator's
            # QUEST_DONE / QUEST_UPDATE marks still merge, and validate_quest_changes
            # holds them to the same evidence as any other update.
            done_marks = qo.marks_to_merge(marks, mode)
            changes = qp.merge_marks({**parsed, "_parser_ran": True, "source": "checked"}, done_marks)
        elif mode == "checked":
            changes = dict(parsed, source="checked")
        else:
            changes = qp.merge_marks(parsed, marks)
        if isinstance(changes, dict) and (changes.get("new") or changes.get("updates") or changes.get("worked")):
            turn["quest_changes"] = changes
        record["proposal"] = changes
        if record["event"] == "skipped" and marks and mode != "checked":
            record["event"] = "marks_only"
    except Exception as exc:  # the contract module is not ready, or it raised
        record["event"] = "error"
        record["error"] = _trim_text(f"{exc.__class__.__name__}: {exc}", 400)
    record["seconds"] = round(time.time() - started, 3)
    _append_trace(trace, record)
    return turn

def _generate_turn_body(
    context: dict[str, Any],
    player_input: str,
    *,
    usage: list[dict[str, Any]],
    trace: list[dict[str, Any]],
    timeout: int,
    verify_timeout: int,
    config: dict[str, Any],
    system_prompt: str,
    verify_prompt: str,
    dsl_system_prompt: str | None = None,
    prose_system_prompt: str | None = None,
    depth_system_prompt: str | None = None,
    progress_update: Any,
    progress_preview: Any,
    progress_end: Any,
    progress_fail: Any,
) -> dict[str, Any]:
    active_context = _clean_context_for_handoff(context, "planner_to_draft", trace)
    # Every narration-quality pass below hands its prose-only retries this
    # contract, and its whole-turn JSON depth fallback the depth contract (the
    # JSON contract alone, or the draft prefix plus it for a local model).
    ensure_quality = functools.partial(_ensure_narration_quality, prose_system_prompt=prose_system_prompt)
    depth_system_prompt = depth_system_prompt or system_prompt
    progress_update(
        "draft",
        "Asking the model for the scene draft…",
        step=2,
        line="Model draft call in progress (this is usually the longest step).",
    )
    dsl_draft = _try_dsl_draft(
        context,
        player_input,
        timeout,
        usage,
        trace,
        system_prompt=dsl_system_prompt or DSL_SYSTEM_PROMPT,
        active_context=active_context,
    )
    if dsl_draft is not None:
        draft = dsl_draft
        progress_update(
            "draft_ready",
            "Draft received; scoring verification…",
            step=3,
            line="DSL draft complete.",
        )
        if str(draft.get("narration") or "").strip():
            progress_preview(str(draft.get("narration") or "").strip(), append_paragraph=False)
        # Jump to verification path with DSL-produced JSON-compatible turn.
        verification_policy = _verification_policy(context, player_input, draft)
        active_context = {**active_context, "verification_policy": verification_policy}
        _append_trace(trace, {"phase": "verification_policy", "event": "scored", **verification_policy})
        # Prefer skip-verify for low-risk DSL turns; still allow model verify when needed.
        skip_setting = os.getenv("AI_RPG_DSL_SKIP_VERIFY", "0").strip().lower() in {"1", "true", "yes", "on"}
        if skip_setting:
            _append_trace(
                trace,
                {
                    "phase": "verification_policy",
                    "event": "dsl_skip_rule",
                    "risks": _dsl_skip_risks(draft, verification_policy),
                },
            )
        if verification_policy.get("mode") == "skip_model_verifier" or (
            skip_setting and _dsl_turn_safe_to_skip(draft, verification_policy)
        ):
            usage.append({"phase": "verify_skipped_dsl", "chars": 0, "estimated_tokens": 0})
            progress_update(
                "verify_skip",
                "Verifier skipped; polishing narration…",
                step=4,
                line="Low-risk draft — skipping model verifier.",
            )
            result = _mark_draft_verified_by_policy(draft, verification_policy)
            # A plain question should not pay for a second call that pads the
            # answer out to a full scene.
            if not _is_light_question(player_input):
                result = ensure_quality(
                    result, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_dsl_retry", trace
                )
            else:
                # No second call, but the engine gates still run (#47, #86).
                result = _engine_prose_cleanups(result, active_context, player_input, "light_question_cleanups", trace)
            result = _clean_turn_for_handoff(result, "dsl_to_world", trace)
            result["_verification_policy"] = verification_policy
            result["_draft_mode"] = "dsl"
            _append_trace(
                trace,
                {
                    "phase": "pipeline",
                    "event": "success",
                    "draft_mode": "dsl",
                    "narration_chars": _narration_char_count(result),
                    "used_fallback": False,
                    "verifier_skipped": True,
                    "narration_pipeline": bool(result.get("_narration_pipeline")),
                },
            )
            result["_model_usage"] = usage
            result["_model_trace"] = trace
            return result

        if verifier_is_disabled():
            # Breaker tripped: this model cannot produce a usable verify object.
            _append_trace(
                trace,
                {"phase": "verify", "event": "verifier_disabled", **verifier_breaker_status()},
            )
            usage.append({"phase": "verify_skipped_breaker", "reason": _VERIFY_DISABLED_REASON})
            result = ensure_quality(
                draft, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_retry", trace
            )
            result = _clean_turn_for_handoff(result, "dsl_draft_to_world", trace)
            result["_verification_policy"] = {
                **(verification_policy if isinstance(verification_policy, dict) else {}),
                "verifier_breaker": verifier_breaker_status(),
            }
            result["_model_usage"] = usage
            result["_model_trace"] = trace
            return result

        try:
            result = draft
            if _broad_verifier_enabled():
                progress_update(
                    "verify",
                    "Verifier is checking continuity and state changes…",
                    step=3,
                    line="Model verifier pass in progress.",
                )
                verified = _chat_json(
                    verify_prompt,
                    build_verify_prompt(active_context, player_input, _prompt_draft(draft)),
                    timeout=verify_timeout,
                    usage=usage,
                    phase="verify",
                    max_tokens=_turn_max_tokens(active_context, "verify"),
                    trace=trace,
                )
                result = _resolve_verified_turn(verified, draft, active_context, trace, phase="verify")
                _note_verify_outcome(_verified_output_is_useful(verified, draft), "echoed input")
            progress_update(
                "narration",
                "Polishing narration quality…",
                step=4,
                line="Narration quality / pipeline pass.",
            )
            result = ensure_quality(
                result, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_retry", trace
            )
            if not _broad_verifier_enabled():
                # The engine's checks read the prose the player will read.
                result = _run_turn_checks(result, verification_policy, trace)
            result = _clean_turn_for_handoff(result, "verifier_to_world", trace)
            result["_verification_policy"] = verification_policy
            result["_draft_mode"] = "dsl"
            _append_trace(
                trace,
                {
                    "phase": "pipeline",
                    "event": "success",
                    "draft_mode": "dsl",
                    "narration_chars": _narration_char_count(result),
                    "used_fallback": False,
                    "narration_pipeline": bool(result.get("_narration_pipeline")),
                },
            )
            result["_model_usage"] = usage
            result["_model_trace"] = trace
            return result
        except LlmError as exc:
            if _broad_verifier_enabled():  # only a verifier ask is charged to its breaker
                _note_verify_outcome(False, _trim_text(str(exc), 120))
            draft = _normalize_turn(draft, active_context)
            draft["self_check"] = {
                "passed": False,
                "issues_found": [f"Verifier pass failed after DSL draft; using DSL draft. {exc}"],
                "corrections_made": ["dsl_unverified"],
                "reference_check": "not verified",
                "consistency_check": "not verified",
            }
            draft = ensure_quality(
                draft, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_draft_retry", trace
            )
            draft = _clean_turn_for_handoff(draft, "dsl_to_world_unverified", trace)
            draft["_verification_policy"] = verification_policy
            draft["_draft_mode"] = "dsl"
            _append_trace(
                trace,
                {
                    "phase": "pipeline",
                    "event": "using_unverified_dsl_draft",
                    "verifier_error": str(exc),
                    "narration_chars": _narration_char_count(draft),
                },
            )
            draft["_model_usage"] = usage
            draft["_model_trace"] = trace
            return draft

    draft_prompt = build_user_prompt(active_context, player_input)
    progress_update(
        "draft_json",
        "Asking the model for a full scene draft…",
        step=2,
        line="JSON draft call in progress.",
    )
    try:
        hide_words, keep_words = _narration_sample_cover(active_context)
        draft = _chat_json(
            system_prompt,
            draft_prompt,
            timeout=timeout,
            usage=usage,
            phase="draft",
            max_tokens=_turn_max_tokens(active_context, "draft"),
            trace=trace,
            hide_words=hide_words,
            keep_words=keep_words,
        )
    except MalformedJsonError as exc:
        try:
            draft = _narration_only_turn_from_text(exc.content, active_context, str(exc))
            usage.append({"phase": "draft_salvage", "chars": len(exc.content), "estimated_tokens": estimated_tokens(exc.content)})
            _append_trace(trace, {"phase": "draft_salvage", "event": "narration_only_salvage", "reason": str(exc), "raw_content": exc.content})
        except LlmError:
            try:
                compact_context = _clean_context_for_handoff(_compact_turn_context(context), "planner_to_draft_parse_retry", trace)
                retry_prompt = build_user_prompt(compact_context, player_input)
                retry_system_prompt = f"{system_prompt}\n\nThe previous draft was malformed JSON and could not be repaired in time. Return one valid compact JSON object only."
                active_context = compact_context
                hide_words, keep_words = _narration_sample_cover(active_context)
                draft = _chat_json(
                    retry_system_prompt,
                    retry_prompt,
                    timeout=timeout,
                    usage=usage,
                    phase="draft_parse_retry",
                    max_tokens=_turn_max_tokens(active_context, "draft", compact=True),
                    trace=trace,
                    hide_words=hide_words,
                    keep_words=keep_words,
                )
            except LlmError as retry_exc:
                raise _attach_model_usage(retry_exc, usage, trace)
    except LlmError as exc:
        if _is_model_unavailable_error(exc):
            raise _attach_model_usage(exc, usage, trace)
        if _is_context_length_error(exc):
            active_context = _clean_context_for_handoff(_compact_turn_context(context), "planner_to_draft_compact_retry", trace)
            try:
                hide_words, keep_words = _narration_sample_cover(active_context)
                draft = _chat_json(
                    system_prompt,
                    build_user_prompt(active_context, player_input),
                    timeout=timeout,
                    usage=usage,
                    phase="draft_compact_retry",
                    max_tokens=_turn_max_tokens(active_context, "draft", compact=True),
                    trace=trace,
                    hide_words=hide_words,
                    keep_words=keep_words,
                )
            except LlmError as retry_exc:
                raise _attach_model_usage(retry_exc, usage, trace)
        else:
            try:
                hide_words, keep_words = _narration_sample_cover(active_context)
                draft = _chat_json(
                    system_prompt,
                    draft_prompt,
                    timeout=timeout,
                    usage=usage,
                    phase="draft_retry",
                    max_tokens=_turn_max_tokens(active_context, "draft"),
                    trace=trace,
                    hide_words=hide_words,
                    keep_words=keep_words,
                )
            except LlmError as retry_exc:
                raise _attach_model_usage(retry_exc, usage, trace)
    try:
        draft = _clean_turn_for_handoff(
            _normalize_turn(draft, active_context), "draft_to_verify", trace
        )
        _append_trace(trace, {"phase": "draft_normalize", "event": "normalized", "narration_chars": _narration_char_count(draft), "keys": sorted(draft.keys())})
    except LlmError as exc:
        if not _is_missing_narration_error(exc):
            _append_trace(trace, {"phase": "draft_normalize", "event": "error", "error": str(exc)})
            raise _attach_model_usage(exc, usage, trace)
        try:
            _append_trace(trace, {"phase": "draft_normalize", "event": "missing_narration_retry", "error": str(exc)})
            draft = _clean_turn_for_handoff(_normalize_turn(
                _retry_missing_narration(
                    active_context,
                    player_input,
                    system_prompt,
                    timeout,
                    usage,
                    "draft_missing_narration_retry",
                    trace,
                ),
                active_context,
            ), "draft_missing_narration_to_verify", trace)
            _append_trace(trace, {"phase": "draft_missing_narration_retry", "event": "normalized", "narration_chars": _narration_char_count(draft), "keys": sorted(draft.keys())})
        except LlmError as retry_exc:
            raise _attach_model_usage(retry_exc, usage, trace)
    progress_update(
        "draft_ready",
        "Draft received; scoring verification…",
        step=3,
        line="Draft normalized.",
    )
    if isinstance(draft, dict) and str(draft.get("narration") or "").strip():
        progress_preview(str(draft.get("narration") or "").strip(), append_paragraph=False)
    verification_policy = _verification_policy(context, player_input, draft)
    active_context = {**active_context, "verification_policy": verification_policy}
    _append_trace(trace, {"phase": "verification_policy", "event": "scored", **verification_policy})
    if verification_policy.get("mode") == "skip_model_verifier":
        usage.append({"phase": "verify_skipped_certainty", "chars": 0, "estimated_tokens": 0})
        progress_update(
            "verify_skip",
            "Verifier skipped; polishing narration…",
            step=4,
            line="Certainty policy skipped model verifier.",
        )
        result = _mark_draft_verified_by_policy(draft, verification_policy)
        result = ensure_quality(result, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_certainty_retry", trace)
        result = _clean_turn_for_handoff(result, "draft_certainty_to_world", trace)
        result["_verification_policy"] = verification_policy
        _append_trace(
            trace,
            {
                "phase": "pipeline",
                "event": "success",
                "narration_chars": _narration_char_count(result),
                "used_fallback": False,
                "verifier_skipped": True,
                "verification_certainty": verification_policy.get("certainty"),
                "narration_pipeline": bool(result.get("_narration_pipeline")),
            },
        )
        result["_model_usage"] = usage
        result["_model_trace"] = trace
        return result
    if verifier_is_disabled():
        # The breaker has tripped: this model cannot produce a usable verify
        # object, so go straight to the draft + depth pass instead of burning
        # a timeout on it every turn.
        _append_trace(
            trace,
            {
                "phase": "verify",
                "event": "verifier_disabled",
                **verifier_breaker_status(),
            },
        )
        usage.append({"phase": "verify_skipped_breaker", "reason": _VERIFY_DISABLED_REASON})
        result = ensure_quality(
            draft, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_retry", trace
        )
        result = _clean_turn_for_handoff(result, "draft_to_world", trace)
        result["_verification_policy"] = {
            **verification_policy,
            "verifier_breaker": verifier_breaker_status(),
        }
        result["_model_usage"] = usage
        result["_model_trace"] = trace
        return result

    try:
        result = draft
        if _broad_verifier_enabled():
            progress_update(
                "verify",
                "Verifier is checking continuity and state changes…",
                step=3,
                line="Model verifier pass in progress.",
            )
            verified = _chat_json(
                verify_prompt,
                build_verify_prompt(active_context, player_input, _prompt_draft(draft)),
                timeout=verify_timeout,
                usage=usage,
                phase="verify",
                max_tokens=_turn_max_tokens(active_context, "verify"),
                trace=trace,
            )
            result = _resolve_verified_turn(verified, draft, active_context, trace, phase="verify")
            _note_verify_outcome(_verified_output_is_useful(verified, draft), "echoed input")
        progress_update(
            "narration",
            "Polishing narration quality…",
            step=4,
            line="Narration quality / pipeline pass.",
        )
        result = ensure_quality(result, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_retry", trace)
        if not _broad_verifier_enabled():
            result = _run_turn_checks(result, verification_policy, trace)
        result = _clean_turn_for_handoff(result, "verifier_to_world", trace)
        result["_verification_policy"] = verification_policy
        _append_trace(
            trace,
            {
                "phase": "pipeline",
                "event": "success",
                "narration_chars": _narration_char_count(result),
                "used_fallback": False,
                "narration_pipeline": bool(result.get("_narration_pipeline")),
            },
        )
        result["_model_usage"] = usage
        result["_model_trace"] = trace
        return result
    except LlmError as exc:
        # Any hard verify failure counts toward the breaker too, not just
        # syntactically-valid garbage -- but only once the turn actually goes
        # out unverified. A context-length overflow that the compact retry
        # recovers is a verified turn, and charging the breaker for it would
        # disable the verifier after three overflows the retry absorbed.
        if _broad_verifier_enabled() and _is_context_length_error(exc):
            try:
                compact_context = _clean_context_for_handoff(_compact_turn_context(active_context), "planner_to_verify_compact_retry", trace)
                verified = _chat_json(
                    verify_prompt,
                    build_verify_prompt(compact_context, player_input, _prompt_draft(draft)),
                    timeout=verify_timeout,
                    usage=usage,
                    phase="verify_compact_retry",
                    max_tokens=_turn_max_tokens(compact_context, "verify", compact=True),
                    trace=trace,
                )
                result = _resolve_verified_turn(verified, draft, active_context, trace, phase="verify_compact_retry")
                _note_verify_outcome(_verified_output_is_useful(verified, draft), "echoed input")
                result = ensure_quality(result, compact_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_compact_retry", trace)
                result = _clean_turn_for_handoff(result, "verifier_compact_retry_to_world", trace)
                result["_verification_policy"] = verification_policy
                _append_trace(
                    trace,
                    {
                        "phase": "pipeline",
                        "event": "success",
                        "narration_chars": _narration_char_count(result),
                        "used_fallback": False,
                        "narration_pipeline": bool(result.get("_narration_pipeline")),
                    },
                )
                result["_model_usage"] = usage
                result["_model_trace"] = trace
                return result
            except LlmError:
                pass
        if _broad_verifier_enabled():  # only a verifier ask is charged to its breaker
            _note_verify_outcome(False, _trim_text(str(exc), 120))
        draft = _normalize_turn(draft, active_context)
        draft["self_check"] = {
            "passed": False,
            "issues_found": ["Verifier pass failed; using draft."],
            "corrections_made": [],
            "reference_check": "not verified",
            "consistency_check": "not verified",
        }
        draft = ensure_quality(draft, active_context, player_input, depth_system_prompt, timeout, usage, "narration_depth_draft_retry", trace)
        draft = _clean_turn_for_handoff(draft, "draft_to_world_unverified", trace)
        draft["_verification_policy"] = verification_policy
        _append_trace(
            trace,
            {
                "phase": "pipeline",
                "event": "using_unverified_draft",
                "verifier_error": str(exc),
                "narration_chars": _narration_char_count(draft),
                "narration_pipeline": bool(draft.get("_narration_pipeline")),
            },
        )
        draft["_model_usage"] = usage
        draft["_model_trace"] = trace
        return draft
