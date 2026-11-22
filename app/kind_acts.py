"""
Kind acts toward a person, recorded in the relationship the engine keeps.

Thanks, help, a gift and a friendship line moved nothing (staged full4: map
T3 and T17, skills T3 and T9, factions T4); only blows and social rolls
wrote a person's standing. This reads what the engine already has for the
player's line, with no model call:

- who the line is to (the conversation's ``addressed``: an @code or a name),
- a gift the Clerk applied to that person (``clerk_applied["gifts"]``),
- the player's own words, by word class: gratitude and friendship said, or
  help offered ("let me carry ...") in the speech; a help verb in the
  player's act outside the speech ("I help @A round up two geese").

One act per person per turn, the strongest. A social check rolled this turn
already decided the reaction, so words add nothing then; a failed check
means a declared help did not land. Words alone stop moving affinity once a
person is friendly; help and gifts stop at trusted (no farming the standing
with "thank you" every turn). Ledger notes say what was recorded and why
not.
"""
from __future__ import annotations

import re
from typing import Any, Callable

# Word classes, not phrasings: the words that thank, befriend or offer help.
_GRATITUDE_RE = re.compile(r"\b(?:thank(?:s|ed|ing)?|grateful|gratitude|appreciate[sd]?)\b", re.I)
_FRIENDSHIP_RE = re.compile(r"\b(?:friend|friends|friendship|befriend)\b", re.I)
_OFFER_HELP_RE = re.compile(
    r"\b(?:let\s+me|i\s+can|i['’]ll|i\s+will|allow\s+me)\s+(?:help|assist|carry|stack|fetch|lend|mend|fix|"
    r"keep|watch|guard|bring|lift|haul|gather|round\s+up)\b",
    re.I,
)
# The player's own act outside speech: a help verb ("I help", "I thank" is words).
_HELP_ACT_RE = re.compile(
    r"\b(?:help|helps|helped|helping|assist|assists|assisted|aid|aids|lend\s+a\s+hand)\b",
    re.I,
)
_ASKED_HELP_RE = re.compile(r"\bfor\s+(?:\w+\s+)?help\b|\bhelp\s+(?:me|us|myself)\b|\b(?:need|needs|want|wants)\s+help\b", re.I)
_THANK_ACT_RE =re.compile(r"\b(?:thank|thanks|thanked)\b", re.I)
# A line that turns the kind words round: "no thanks", "thanks for nothing".
_NOT_KIND_RE = re.compile(r"\b(?:no\s+thanks|thanks\s+for\s+nothing|not\s+(?:your|a)\s+friend|no\s+friend)\b", re.I)
_QUOTE_RE = re.compile(r"\"[^\"]*\"?|“[^”]*”?")

# Preset deltas (app/relationships.RELATIONSHIP_EVENTS holds them) and the
# affinity each kind stops raising at.
KINDS = {
    "gift": ("gift_npc", 60),
    "help": ("small_help_npc", 60),
    "word": ("kind_word_npc", 30),
    # The mirror of a kind word: it stops lowering at -30 (the cap read downwards).
    "rude": ("rude_word_npc", -30),
}
_RANK = {"gift": 3, "help": 2, "word": 1, "rude": 1}
_TRUST = {"gift": 2, "help": 2, "word": 1, "rude": -1}

# What the player's words are like is one small ask, not a word list: "I admire
# what you have built", an insult and "Forgive me ... sorry" all moved nothing
# by the word classes above (staged full6, relationships T9-T12). With no model
# (tests, a fallback turn) the word classes stand.
PHASE = "kind_words"
Ask = Callable[[str, str], str]
_ASK_OVERRIDE: list[Ask | None] = [None]
_TONE_SYSTEM = "Answer with one word: kind, rude or plain."
_TONE_SYSTEM_NO_RUDE = "Answer with one word: kind or plain."

# Whether the words can be rude at all is the engine's to find, not the ask's (staged full8: items T17 and
# T33 "Name your price for ...", factions T2 "Which side do you stand with?", persist T2 "Name the job and
# the wage" were each answered "rude"; the 8B reads a plain imperative or question as rude). An insult
# judges the person: a clause whose subject is the listener or something of theirs, with a verb that says
# what they are or seem ("you are a cheat", "your stable is filthy", "you look like a thief"). The verbs
# are the copula and its likeness verbs, a closed grammatical class, not a list of insults. With no such
# clause the ask is kind or plain only, and no rude verdict can come back.
_JUDGES_PERSON_RE = re.compile(
    r"\byou\s+(?:(?:are|were|was|look|looks|seem|seems|smell|smells|sound|sounds|act|stink|stinks)\b|"
    r"ha(?:ve|s)\s+(?:been|the\s+look)\b)|\byou['’]re\b|"
    r"\byour\s+(?:[\w'’-]+\s+){1,2}(?:is|are|was|were|looks?|seems?|smells?|stinks?)\b",
    re.I,
)


def judges_person(speech: str) -> bool:
    """The player's words hold a clause about what the listener is or seems (see _JUDGES_PERSON_RE)."""
    return bool(_JUDGES_PERSON_RE.search(str(speech or "")))


def set_ask(ask: Ask | None) -> Ask | None:
    """Use ``ask`` (system, user) -> reply for the tone question (None: the turn's model). Returns the previous."""
    previous = _ASK_OVERRIDE[0]
    _ASK_OVERRIDE[0] = ask
    return previous


def _model_ask(result: dict[str, Any]) -> Ask | None:
    """The turn's own model, recorded on the turn's usage and trace; None for a turn no model wrote."""
    if _ASK_OVERRIDE[0] is not None:
        return _ASK_OVERRIDE[0]
    trace = result.get("_model_trace")
    usage = result.get("_model_usage")
    if not isinstance(trace, list) or not any(isinstance(e, dict) and e.get("event") == "request" for e in trace):
        return None
    if not isinstance(usage, list):
        usage = []
        result["_model_usage"] = usage

    def ask(system: str, user: str) -> str:
        from app.llm import _chat_text

        return _chat_text(system, user, timeout=45, usage=usage, phase=PHASE, max_tokens=4, trace=trace,
                          temperature=0.0)

    return ask


def speech_of(player_input: str) -> str:
    """The player's own quoted words, joined."""
    return " ".join(m.group(0).strip("\"“”").strip() for m in _QUOTE_RE.finditer(str(player_input or ""))).strip()


def tone(ask: Ask, speech: str, name: str, *, may_be_rude: bool = True) -> str:
    """'kind', 'rude', 'plain', or '' when the answer is none of them.

    ``may_be_rude`` False (no clause judges the person, judges_person): the ask is kind or plain only,
    and a "rude" reply is read as plain."""
    if may_be_rude:
        reply = ask(_TONE_SYSTEM, f'Someone says this to {name or "a person"}: "{speech}"\nIs it kind, rude or plain?')
    else:
        reply = ask(_TONE_SYSTEM_NO_RUDE, f'Someone says this to {name or "a person"}: "{speech}"\nIs it kind or plain?')
    word = (re.findall(r"[a-z]+", str(reply or "").lower()) or [""])[0]
    if word == "rude" and not may_be_rude:
        return "plain"
    return word if word in {"kind", "rude", "plain"} else ""


def read(player_input: str, addressed: list[str], gifts: list[str] | None = None) -> dict[str, str]:
    """{code: kind} for the kind acts in the player's line (pure).

    ``addressed``: the person codes the line is to; ``gifts``: codes the Clerk
    applied a give to this turn.
    """
    line = str(player_input or "")
    out: dict[str, str] = {}
    for code in gifts or []:
        code = str(code or "").strip().upper()
        if code:
            out[code] = "gift"
    targets = [str(c or "").strip().upper() for c in addressed or [] if str(c or "").strip()]
    if len(targets) != 1 or not line.strip() or _NOT_KIND_RE.search(line):
        return out
    speech = " ".join(m.group(0) for m in _QUOTE_RE.finditer(line))
    # Asking for help is not giving it: "I ask @A for help", "I beg her to help me".
    acts = _ASKED_HELP_RE.sub(" ", _QUOTE_RE.sub(" ", line))
    kind = ""
    if _HELP_ACT_RE.search(acts):
        kind = "help"
    elif _GRATITUDE_RE.search(speech) or _FRIENDSHIP_RE.search(speech) or _OFFER_HELP_RE.search(speech) \
            or _THANK_ACT_RE.search(acts):
        kind = "word"
    code = targets[0]
    if kind and _RANK[kind] > _RANK.get(out.get(code, ""), 0):
        out[code] = kind
    return out


def _social_rolled(result: dict[str, Any]) -> tuple[bool, bool]:
    """(a social check rolled, any check failed) this turn."""
    social = failed = False
    for check in result.get("skill_checks") or []:
        if not isinstance(check, dict):
            continue
        skill = check.get("skill") if isinstance(check.get("skill"), dict) else {}
        if str(skill.get("category") or "") == "social":
            social = True
        if str(check.get("outcome") or "") in {"failure", "critical_failure"}:
            failed = True
    return social, failed


def _attacked(result: dict[str, Any]) -> set[str]:
    combat = result.get("_deterministic_combat") if isinstance(result.get("_deterministic_combat"), dict) else {}
    target = combat.get("target") if isinstance(combat.get("target"), dict) else {}
    code = str(target.get("code") or "").strip().upper()
    return {code} if code else set()


def record(conn, result: dict[str, Any], player_input: str, resolution: dict[str, Any] | None,
           *, relationships_on: bool = True) -> list[dict[str, Any]]:
    """Write the kind acts of this turn; the rows changed."""
    from app import turn_ledger

    if not isinstance(result, dict):
        return []
    clerk = result.get("clerk_applied") if isinstance(result.get("clerk_applied"), dict) else {}
    addressed = list((resolution or {}).get("addressed") or []) if isinstance(resolution, dict) else []
    acts = read(player_input, addressed, list(clerk.get("gifts") or []))
    targets = [str(c or "").strip().upper() for c in addressed if str(c or "").strip()]
    speech = speech_of(player_input)
    ask = _model_ask(result) if len(targets) == 1 and speech and acts.get(targets[0]) not in {"gift", "help"} \
        and not _social_rolled(result)[0] and relationships_on else None
    if ask is not None:
        code = targets[0]
        try:
            row = conn.execute("SELECT name FROM npcs WHERE code = ?", (code,)).fetchone()
            may_be_rude = judges_person(speech)
            said = tone(ask, speech[:400], str(row["name"] or "") if row else "", may_be_rude=may_be_rude)
        except Exception as exc:
            said = ""
            may_be_rude = False
            turn_ledger.note("npc", "kind_words_ask_failed", error=f"{type(exc).__name__}: {exc}"[:160])
        turn_ledger.note("npc", "kind_words_read", code=code, tone=said or "unclear",
                         word_classes=acts.get(code, ""), may_be_rude=may_be_rude)
        if said == "kind":
            acts[code] = "word"
        elif said == "rude":
            acts[code] = "rude"
        elif said == "plain":
            acts.pop(code, None)
    if not acts:
        return []
    if not relationships_on:
        turn_ledger.note("npc", "kind_act_not_written", acts=acts, why="relationships_off")
        return []
    social, failed = _social_rolled(result)
    struck = _attacked(result)
    from app.relationships import RELATIONSHIP_EVENTS, get_or_create_relationship, update_relationship

    written: list[dict[str, Any]] = []
    for code, kind in acts.items():
        if code in struck or (result.get("_attack_attempted") and kind != "gift"):
            turn_ledger.note("npc", "kind_act_not_written", code=code, kind=kind, why="attack_this_turn")
            continue
        if kind in {"word", "rude"} and social:
            turn_ledger.note("npc", "kind_act_not_written", code=code, kind=kind, why="social_check_decided")
            continue
        if kind == "help" and failed:
            turn_ledger.note("npc", "kind_act_not_written", code=code, kind=kind, why="check_failed")
            continue
        row = conn.execute(
            "SELECT id, name FROM npcs WHERE code = ? AND COALESCE(died_turn, 0) = 0", (code,)
        ).fetchone()
        if row is None:
            continue
        event, cap = KINDS[kind]
        before = get_or_create_relationship(conn, int(row["id"]))
        if (int(before.get("affinity") or 0) <= cap) if cap < 0 else (int(before.get("affinity") or 0) >= cap):
            turn_ledger.note("npc", "kind_act_capped", code=code, kind=kind, affinity=int(before.get("affinity") or 0),
                             cap=cap)
            continue
        after = update_relationship(conn, int(row["id"]), reason=f"Player: {kind} to {row['name']}",
                                    **RELATIONSHIP_EVENTS[event])
        try:
            from app.world import adjust_npc_trust

            adjust_npc_trust(conn, code, _TRUST[kind], reason=f"kind_{kind}")
        except Exception:
            pass
        entry = {"code": code, "kind": kind, "affinity": [int(before.get("affinity") or 0), int(after["affinity"])]}
        turn_ledger.note("npc", "kind_act_recorded", **entry)
        written.append(entry)
    return written
