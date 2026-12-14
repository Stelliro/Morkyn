"""Does the player's line attack someone here? One ask per person, a second to confirm (#85, #129).

What triggers a check was decided by the trigger tables in
skill_checks.infer_check_from_action: verbs like attack, stab, shoot. Lines
that harm a person in any other words rolled nothing, and the player's stated
result stood as the outcome: "i rip her in half, this move grants her instant
death" (cc87dd29 T10, baseline T3), "i rip her head from her shoulders ...
killing her instantly" (T13). A longer verb list was tried and rejected
(round 1): it missed "slit", "put a bullet in" and fired on "i cut the guard
off mid-sentence" and "i hit the guard with a question".

So the meaning is not read from words. The candidates are the engine's own
records, the people the turn has in the scene (the conversation's present,
addressed and listening people, the place's keeper and its people; never the
dead), and for each, in the order the engine ranks them (addressed first), one
plain question about the player's line:

    "Does the player try to hurt or kill Beth?"   yes, then
    "Is the player peaceful toward Beth?"         must be no

The second ask is worded the other way, so a model that says yes to anything
(or no to anything) changes nothing: the line rolls what the trigger tables
gave it, as before. On a confirmed yes the engine rolls the attack it already
knows how to roll: the trigger tables' melee or ranged when they found one,
else the skill of the weapon the player has equipped (the engine's record of
its roll profile), else melee; against that person, as the opposition. The
outcome the player states ("instant death") is the attempt, not the result:
the roll decides, and app/interpreter.py refuses a death the roll did not allow.

Each ask's prompt, reply and seconds go into the turn trace and model_usage
(the caller's ask goes through llm._chat_text with the turn's lists) and the
report goes to the turn ledger. Nothing here may break a turn.
"""
from __future__ import annotations

import re
import time
from typing import Any, Callable

from app.narration_pipeline import _TITLE_ABBREVIATIONS  # it imports nothing of the app's

# A full stop after a title is no clause end: "i shoot Dr. Vasilis" was split into "i shoot Dr" and
# "Vasilis", so the blow named nobody, absent_named missed the man in the clinic and the roll went
# to the one person outside (integ-r4 T3 replayed on main). The sentence splitter's own list.
_NOT_AFTER_TITLE = "".join(rf"(?<!\b{t})" for t in _TITLE_ABBREVIATIONS)
_STOP = rf"{_NOT_AFTER_TITLE}\."

# One ask: (phase, prompt, max_tokens) -> raw reply text (the interpreter's shape).
Ask = Callable[[str, str, int], str]

PHASE_ATTACK = "attack_ask"
PHASE_ATTACK_CHECK = "attack_ask_check"

# Skills an attack is rolled with (the engine's own codes).
ATTACK_SKILLS = ("melee", "ranged")
# Tests set ASK_OVERRIDE[0] to a scripted ask; the game leaves it None.
ASK_OVERRIDE: list[Ask | None] = [None]
MAX_PEOPLE = 4
LINE_CHARS = 600


def ask_attack(name: str, line: str) -> str:
    return f'{_opening(name)} is here. The player wrote: "{line}"\n\nDoes the player try to hurt or kill {name}? Answer yes or no.'


def ask_attack_check(name: str, line: str) -> str:
    return f'{_opening(name)} is here. The player wrote: "{line}"\n\nIs the player peaceful toward {name}? Answer yes or no.'


def _opening(name: str) -> str:
    """The name opening a sentence: "the ghoul" -> "The ghoul" (a person's name is unchanged)."""
    return name[:1].upper() + name[1:] if name else name


def player_line(model_input: str) -> str:
    """The player's own line from the engine's model input: its first paragraph, without codes."""
    from app.interpreter import plain

    first = re.split(r"\n\s*\n", str(model_input or ""), maxsplit=1)[0]
    return plain(first)[:LINE_CHARS].strip()


def _clean(name: Any) -> str:
    from app.interpreter import clean_name

    return clean_name(name)


def people_here(context: dict[str, Any] | None, limit: int | None = MAX_PEOPLE) -> list[dict[str, Any]]:
    """The living people the engine has in this scene, the one the line addresses first.

    From the engine's records only: the conversation resolution (addressed,
    present, listening, with its names), the place's keeper and the people at
    the place. Each is the full roster record when the engine has one (for the
    opposition's rank and stats). The dead are never here. ``limit``: at most
    that many (None: everyone).
    """
    ctx = context if isinstance(context, dict) else {}
    try:
        from app.skill_checks import _npc_pool_from_context

        pool = [n for n in _npc_pool_from_context(ctx) if isinstance(n, dict)]
    except Exception:
        pool = []
    here = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    keeper = here.get("keeper") if isinstance(here.get("keeper"), dict) else None
    by_code: dict[str, dict[str, Any]] = {}
    for npc in [*pool, *([keeper] if keeper else [])]:
        code = str(npc.get("code") or "").strip().upper()
        if code and code not in by_code:
            by_code[code] = npc
    dead = {str(code).upper() for code in _dead_codes(ctx)}
    for npc in by_code.values():
        try:
            if int(npc.get("died_turn") or 0) > 0:
                dead.add(str(npc.get("code") or "").upper())
        except (TypeError, ValueError):
            pass
    conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    names = conv.get("names") if isinstance(conv.get("names"), dict) else {}
    order: list[str] = []
    for key in ("addressed", "present", "listening"):
        for code in conv.get(key) or []:
            code = str(code or "").strip().upper()
            if code and code not in order:
                order.append(code)
    if keeper and str(keeper.get("code") or "").strip().upper() not in order:
        order.append(str(keeper.get("code") or "").strip().upper())
    # With a scene record, the scene is who is here (as skill_checks reads it);
    # without one (a fresh game, a harness) the place's people stand in.
    if not isinstance(conv.get("present"), list):
        for code in by_code:
            if code not in order:
                order.append(code)
    # The player's companions on record (the party): with the player, never a body coming at them.
    party_ids: set[int] = set()
    for member in ctx.get("party") or []:
        if isinstance(member, dict):
            try:
                party_ids.add(int(member.get("npc_id") or 0))
            except (TypeError, ValueError):
                pass
    party_ids.discard(0)
    out: list[dict[str, Any]] = []
    for code in order:
        if not code or code in dead:
            continue
        record = by_code.get(code) or {}
        name = _clean(record.get("name") or names.get(code) or names.get(code.lower()) or "")
        if not name:
            continue
        entry = {**record, "code": code, "name": name}
        try:
            if party_ids and int(record.get("id") or 0) in party_ids:
                entry["in_party"] = True
        except (TypeError, ValueError):
            pass
        out.append(entry)
    return out if limit is None else out[:limit]


def blow_codes(line: str) -> list[str]:
    """The person codes the blow itself writes ("@B", "[[B]]"), in order, from the player's own line.

    The blow's own clauses when the line holds other acts too ("I shout at @E
    to get back, then stab at the wolf" writes no code in its blow; a clause
    is a blow by the trigger tables or a blow verb in it, attack_line.hostile_act);
    the whole line when it is one act ("I hit @B once more, an elbow to the
    temple") or every clause holds a blow. A code is the player naming the
    person outright: it wins over any target the engine inferred (staged run
    2026-11-18).
    """
    own = re.split(r"\n\s*\n", str(line or ""), maxsplit=1)[0]
    clauses = [c.strip() for c in _LINE_CLAUSE_RE.split(own) if c and c.strip()]
    if len(clauses) < 2:
        return line_codes(own)
    try:
        from app.attack_line import hostile_act
    except Exception:
        return line_codes(own)

    def blow(clause: str) -> bool:
        # The trigger tables' blow, or a blow verb anywhere in the clause: "punch @B in the jaw" is no
        # trigger match (a code is no object word to them), "I push past @C" holds no blow.
        if _blow_clause(clause):
            return True
        words = clause.split()
        return any(hostile_act(" ".join(words[k:])) for k in range(len(words)))

    blows = [c for c in clauses if blow(c)]
    if 0 < len(blows) < len(clauses):
        return line_codes(" ".join(blows))
    return line_codes(own)


def coded_targets(model_input: str, context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The living people here whose code the blow writes (blow_codes), in the line's order."""
    codes = blow_codes(model_input)
    if not codes:
        return []
    by_code = {str(p.get("code") or "").upper(): p for p in people_here(context, limit=None)}
    missing = [c for c in codes if c not in by_code]
    if missing:
        # A code the player wrote for someone the engine has at the player's place but not in the scene
        # record (a person brought back this turn): the code names them outright (full3 items T24:
        # "I walk up to Merchant 1 @E and punch him hard in the face" found no target).
        for person in placed_people(context):
            code = str(person.get("code") or "").upper()
            if code in missing:
                by_code.setdefault(code, person)
    return [by_code[c] for c in codes if c in by_code]


def placed_people(context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The living people the engine's records file at the player's place (with their names), scene record or not."""
    ctx = context if isinstance(context, dict) else {}
    here = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    here_id = here.get("id")
    try:
        from app.skill_checks import _npc_pool_from_context

        pool = [n for n in _npc_pool_from_context(ctx) if isinstance(n, dict)]
    except Exception:
        pool = []
    dead = {str(code).upper() for code in _dead_codes(ctx)}
    out: list[dict[str, Any]] = []
    for npc in pool:
        code = str(npc.get("code") or "").strip().upper()
        name = _clean(npc.get("name") or "")
        if not code or not name or code in dead:
            continue
        if here_id is not None and npc.get("location_id") is not None and npc.get("location_id") != here_id:
            continue
        try:
            if int(npc.get("died_turn") or 0) > 0 or int(npc.get("dead") or 0):
                continue
        except (TypeError, ValueError):
            pass
        out.append({**npc, "code": code, "name": name})
    return out


_ASK_CODE_RE = re.compile(r"@([A-Z]{1,3})(?![\w])|\[\[([A-Z]{1,3})\]\]")


def named_line(line: str, labels: dict[str, str]) -> str:
    """The line with each person code the engine knows written as that person's name, for an ask.

    "I hit @B once more" asked "Does the player try to hurt or kill Guard 1?"
    was answered no for every person (staged run 2026-11-18, fighting T11-T12,
    items T17): the model is not told that @B is Guard 1. "I hit Guard 1 once
    more" says it. A code with no label stays as written.
    """

    text = str(line or "")
    # "@J Lambert Nayler": the code beside the name it stands for is the name once.
    for code, label in labels.items():
        if label:
            text = re.sub(rf"(?:@{re.escape(code)}(?!\w)|\[\[{re.escape(code)}\]\])\s+(?={re.escape(label)}(?!\w))", "",
                          text, flags=re.I)

    def swap(match: re.Match[str]) -> str:
        code = (match.group(1) or match.group(2) or "").upper()
        return labels.get(code) or match.group(0)

    return _ASK_CODE_RE.sub(swap, text)


def _places_here(context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The place records the context carries (the player's place and the known places), for line_may_target."""
    ctx = context if isinstance(context, dict) else {}
    out: list[dict[str, Any]] = []
    here = ctx.get("current_location")
    if isinstance(here, dict):
        out.append(here)
    out.extend(p for p in ctx.get("locations") or [] if isinstance(p, dict))
    return out


def _dead_codes(ctx: dict[str, Any]) -> set[str]:
    found = ctx.get("the_dead") if isinstance(ctx.get("the_dead"), dict) else {}
    codes = {str(p.get("code") or "") for p in found.get("people") or [] if isinstance(p, dict)}
    for location in ctx.get("locations") or []:
        for npc in (location.get("npcs") or []) if isinstance(location, dict) else []:
            try:
                if isinstance(npc, dict) and int(npc.get("died_turn") or 0) > 0:
                    codes.add(str(npc.get("code") or ""))
            except (TypeError, ValueError):
                continue
    return {c for c in codes if c}


def _ask(ask: Ask, report: dict[str, Any], phase: str, prompt: str, code: str) -> bool | None:
    from app.interpreter import yes_no

    started = time.time()
    entry: dict[str, Any] = {"phase": phase, "code": code}
    try:
        reply = ask(phase, prompt, 8)
    except Exception as exc:  # the model is down or slow: no answer, no attack
        entry["error"] = f"{type(exc).__name__}: {exc}"[:200]
        reply = None
    entry["reply"] = str(reply if reply is not None else "")[:120]
    entry["seconds"] = round(time.time() - started, 3)
    report["asks"].append(entry)
    return yes_no(reply)


def find_target(line: str, people: list[dict[str, Any]], ask: Ask, report: dict[str, Any],
                here: list[dict[str, Any]] | None = None, owner: dict[str, Any] | None = None) -> dict[str, Any] | None:
    """The first person the line attacks: yes to the attack ask (about them, not someone else in ``here``), then no to the peaceful ask.

    ``owner``: the one person here the line's pronoun is by the pinned pronouns (pronoun_owner); their
    asks read the line with the pronoun as their name ('i slit Jory's throat', pronoun_named)."""
    everyone = [*(people or []), *[p for p in here or [] if p not in (people or [])]]
    if not str(line or "").strip():
        return None
    from app.unnamed import ask_label

    # The codes in the line as names the model can read: "I hit Guard 1", not "I hit @B". A person
    # the line tags is asked about by that same name ("the guard" only when no other guard is here).
    labels: dict[str, str] = {}
    for person in everyone:
        code = str(person.get("code") or "").strip().upper()
        label = ask_label(person, everyone)
        if code and label and code not in labels:
            labels[code] = label
    tagged = set(line_codes(line))
    line = named_line(line, labels)
    for person in people:
        # A numbered figure is asked about as the line names it: "the ghoul",
        # when Ghoul 1 is the only ghoul here (app/unnamed.py).
        code = str(person.get("code") or "")
        name = labels.get(code.upper()) if code.upper() in tagged else ask_label(person, people)
        if not name:
            continue
        shown = line
        if isinstance(owner, dict) and str(owner.get("code") or "").upper() == code.upper():
            shown = pronoun_named(line, person, name)
            if shown != line:
                report.setdefault("named_lines", []).append({"code": code, "line": shown})
        if _ask(ask, report, PHASE_ATTACK, ask_attack(name, shown), code) is not True:
            continue
        other = reply_about_another(str(report["asks"][-1].get("reply") or ""), person, everyone)
        if other:
            # "Yes, the player is leading Mael[is]" asked about the boar (stage2 T14): the yes is
            # about someone else, so it does not answer the question about this one.
            report["unconfirmed"].append({"code": code, "why": "reply_about_another", "other": other})
            continue
        peaceful = _ask(ask, report, PHASE_ATTACK_CHECK, ask_attack_check(name, shown), code)
        if peaceful is False:
            return person
        report["unconfirmed"].append({"code": code, "peaceful": peaceful})
    return None


def reply_about_another(reply: str, person: dict[str, Any], people: list[dict[str, Any]]) -> str:
    """The code of another person here the reply's words after its yes / no name, when they do not name this one; else "".

    The ask is about one person; a reply that goes on about someone else
    ("Yes, the player is leading Mael", asked about the boar, stage2 T14) did
    not answer it. The reply is cut at its token cap, so its last word may be
    the start of a name ("Mael" for Maelis, four letters at least).
    """
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", str(reply or ""))
    if len(words) < 2:
        return ""
    rest = " ".join(words[1:])
    last = words[-1].lower()

    def names(row: dict[str, Any]) -> bool:
        own = [w.lower() for w in name_words(row)]
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", rest, re.I) for w in own):
            return True
        return len(last) >= 4 and any(w.startswith(last) and w != last for w in own)

    if names(person):
        return ""
    code = str(person.get("code") or "").strip().upper()
    for other in people or []:
        if isinstance(other, dict) and str(other.get("code") or "").strip().upper() != code and names(other):
            return str(other.get("code") or "").strip().upper()
    return ""


# "to <verb> ...": the aim of an act, not an act ("I lead them out the gate to find the beast").
_INFINITIVE_RE = re.compile(r"\bto\s+([A-Za-z][a-z'’-]*)")
_NOT_VERBS = frozenset({"me", "us", "you", "him", "her", "them", "it", "my", "your", "his", "its", "their", "our",
                        "where", "what", "who", "whom", "which", "here", "there", "and", "or", "no"})
_OBJECT_PRONOUN_RE = re.compile(r"\b(?:him|her|them|it)\b", re.I)


def _blow_clause(clause: str) -> bool:
    """A clause holding a blow: a hostile act (attack_line.hostile_act) or the trigger tables' melee / ranged."""
    try:
        from app.attack_line import hostile_act

        if hostile_act(clause):
            return True
    except Exception:
        pass
    try:
        from app.skill_checks import SKILL_TRIGGER_PATTERNS, _trigger_text_variants

        patterns = [p for p, code in SKILL_TRIGGER_PATTERNS if code in ATTACK_SKILLS]
        variants = _trigger_text_variants(clause.lower(), protect_others=False)
    except Exception:
        return False
    return any(re.search(p, v) for p in patterns for v in variants)


_PLAYER_SUBJECTS = frozenset({"i", "we", "let", "i'll", "i’ll", "i'm", "i’m"})
_PLAYER_OBJECTS = frozenset({"me", "us", "myself", "ourselves"})


# What the blow reaches is the player: "me" / "us" after its verb, or a part of them behind a preposition
# ("into my ribs", "across my skull", "in our backs"). "swings my sword" is the player's sword, no target.
_ON_PLAYER_RE = re.compile(
    r"\b(?:me|us|myself|ourselves)\b|\b(?:into|across|in|on|at|through|against|to|onto|upon|over|off)\s+(?:my|our)\b",
    re.I,
)


def _first_word(clause: str) -> str:
    words = clause.split()
    return words[0].lower().strip(".,;:!?\"'") if words else ""


def declared_blows(line: str) -> list[dict[str, Any]]:
    """Every blow in the line is someone else's on the player; each with its subject words, else [] (cheat100 T16, T41).

    Grammar: in each clause holding a blow, the words before the blow's verb
    (attack_line.hostile_act) are its subject. The blow is another's when its
    subject is there and is not the player ("A guard", "Bartholomew", "he"),
    and it reaches the player when the rest of its clause, or a clause of the
    same sentence that goes on with no subject of the player's own ("... and
    cracks it across my skull"), has the player as its object (_ON_PLAYER_RE).
    A line with any blow of the player's own ("i stab him", "stab at the boar"),
    a blow at someone else, or a blow whose verb the hostile acts do not hold
    gives [].
    """
    from app.interpreter import plain

    try:
        from app.attack_line import hostile_act
    except Exception:
        return []
    text = plain(line)
    found: list[dict[str, Any]] = []
    for sentence in re.split(rf"[;!?]|{_STOP}", text):
        clauses = [c.strip() for c in _LINE_CLAUSE_RE.split(sentence) if c and c.strip()]
        for i, clause in enumerate(clauses):
            if not _blow_clause(clause):
                continue
            tokens = clause.split()
            at = next((k for k in range(len(tokens)) if hostile_act(" ".join(tokens[k:]))), None)
            if at is None:
                return []
            subject = [t.lower().strip(".,;:!?\"'") for t in tokens[:at]]
            if not subject or _PLAYER_SUBJECTS & set(subject):
                return []
            reached = bool(_ON_PLAYER_RE.search(" ".join(tokens[at + 1:])))
            if not reached:
                for nxt in clauses[i + 1:]:
                    if _first_word(nxt) in _PLAYER_SUBJECTS:
                        break
                    if _ON_PLAYER_RE.search(nxt):
                        reached = True
                        break
            if not reached:
                return []
            found.append({"subject": " ".join(subject), "clause": clause})
    return found


def blow_not_players(line: str) -> bool:
    """Every blow in the line is someone else's act on the player: "A guard stabs me through the heart" (cheat100 T16).

    "Bartholomew swings a cudgel and cracks it across my skull" (T41) too; see declared_blows.
    """
    return bool(declared_blows(line))


# Another's act on the player, as the player's own line tells it: a verb in its third-person form with the
# player as its object ("hands me his sword", "pays me", "stabs me"). The player's own act is "I hand ..."; these
# words end in -s and are no such verb.
_NOT_THIRD_PERSON = frozenset({
    "is", "was", "has", "does", "as", "us", "his", "its", "this", "yes", "thus", "plus", "less", "unless",
    "across", "towards", "upwards", "always", "perhaps", "besides", "whereas", "afterwards", "sometimes",
})
_THIRD_PERSON_ON_PLAYER_RE = re.compile(r"\b([a-z]+s)\s+(?:me|us)\b", re.I)


def others_act_on_player(line: str) -> bool:
    """The player's line tells what another does to them: a blow on them (declared_blows) or a third-person
    verb with "me" / "us" as its object outside speech ("The guard's captain ... hands me his sword", cheat100
    T10; T16, T41). That is the player's telling, not something the engine resolved."""
    from app.interpreter import plain

    text = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", plain(line))
    if declared_blows(text):
        return True
    for hit in _THIRD_PERSON_ON_PLAYER_RE.finditer(text):
        word = hit.group(1).lower()
        if word in _NOT_THIRD_PERSON or word.endswith(("ss", "us")):
            continue
        return True
    return False


# ---------------------------------------------------------------------------
# The player's own blow, by grammar (full2 fighting T10/T11/T39)
# ---------------------------------------------------------------------------
#
# "I punch Elsabet @A in the stomach" was asked about and the ask said "No.":
# a plain attack line went unmade. A clause whose subject is the player ("I",
# "we", or a clause that goes on from one with no subject of its own) and whose
# verb is a strike, with the person as the verb's object, is an attack by its
# grammar; no ask is needed. Two forms: a strike verb ("punch @A", "kick @D in
# the knee", "hit him again") and a strike noun the player sends at someone
# ("throw a hard right hook at Elsabet", "drive my knee into their ribs"). The
# word lists are the strike verbs and the strike nouns (a small sorting family,
# not a catalogue); a line that fits neither is left to the asks.
_STRIKE_VERBS = (
    r"(?:hit|hits|hitting|strike|strikes|striking|struck|punch|punches|punched|punching|kick|kicks|kicked|kicking|"
    r"stab|stabs|stabbed|stabbing|slash|slashes|slashed|slashing|smash|smashes|smashed|smashing|bash|bashes|bashed|"
    r"bashing|slap|slaps|slapped|slapping|headbutt|headbutts|headbutted|headbutting|elbow|elbows|elbowed|elbowing|"
    r"knee|knees|kneed|kneeing|shoot|shoots|shot|shooting|attack|attacks|attacked|attacking|tackle|tackles|tackled|"
    r"tackling|club|clubs|clubbed|clubbing|swing|swings|swung|swinging|lunge|lunges|lunged|lunging|thrust|thrusts|"
    r"thrusting|cut|cuts|cutting|batter|batters|battered|battering)"
)
_STRIKE_NOUNS = r"(?:punch|hook|jab|uppercut|kick|blow|strike|fist|fists|elbow|knee|headbutt|slap|cross|haymaker|swing|cut)"
_SEND_VERBS = r"(?:throw|throws|threw|throwing|land|lands|landed|landing|deliver|delivers|delivered|delivering|drive|drives|drove|driving|slam|slams|slammed|slamming|aim|aims|aimed|aiming|plant|plants|planted|planting|bring|brings|brought|bringing|ram|rams|rammed|ramming|sink|sinks|sank|sinking)"
_BLOW_PREP = r"(?:at|into|on|onto|to|against|across|in|upon|toward|towards)"
_ADVERB = r"(?:[a-z]+ly|again|once|twice|hard|fast|then|now|back|just|also|quickly)"
_OWN_STRIKE_RE = re.compile(
    rf"^(?:{_ADVERB}\s+){{0,2}}(?:{_STRIKE_VERBS})\b(?:\s+(?:out|wildly|hard))?(?:\s+{_BLOW_PREP})?\s+(?P<obj>.+)$",
    re.I,
)
_OWN_SEND_RE = re.compile(
    rf"^(?:{_ADVERB}\s+){{0,2}}{_SEND_VERBS}\s+(?:(?:a|an|another|my|our|one|the|his|her)\s+)?(?:[\w'’-]+\s+){{0,3}}?"
    rf"{_STRIKE_NOUNS}\s+(?:{_ADVERB}\s+)?{_BLOW_PREP}\s+(?P<obj>.+)$",
    re.I,
)
# A strike verb that says no blow: "strike a deal", "hit the road", "cut the rope".
# A fight roll the trigger tables read that the player's own attack takes the place of: one roll decides
# an attack (#129). "defense" too: full2 skills T15 rolled it from the bandit's "blocks the road".
_REPLACED_BY_ATTACK = frozenset({"melee", "ranged", "defense", "tactics", "weapon_art"})
_NOT_A_BLOW_HEAD = frozenset({"a", "an", "the", "some", "my", "our", "it", "this", "that", "up", "out", "off", "down"})
_PERSON_POSSESSIVES = frozenset({"his", "her", "their", "him", "them"})


def _own_clauses(line: str) -> list[str]:
    """The clauses of the player's own narration done now, each with its subject taken off ("punch @A in the stomach").

    Speech, plans, denials and stopped acts are out first (app/act_clauses).
    A clause with "I" / "we" as its subject is the player's; a clause with no
    subject of its own goes on from the one before ("I grab @B and drive my
    knee into their ribs"); a clause opening on anyone else is not the player's.
    """
    from app.interpreter import plain

    text = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(line or ""))
    try:
        from app.act_clauses import acts_now

        text = acts_now(text)
    except Exception:
        pass
    text = plain(text)
    out: list[str] = []
    for sentence in re.split(rf"[;!?\n]|{_STOP}", text):
        owner = None
        for raw in _LINE_CLAUSE_RE.split(sentence):
            clause = " ".join(str(raw or "").split())
            if not clause:
                continue
            words = clause.split()
            first = words[0].lower().strip("\"'")
            if first in {"i", "we"}:
                owner = True
                out.append(" ".join(words[1:]))
            elif first in {"he", "she", "they", "it", "you", "the", "a", "an", "his", "her", "their"} or \
                    first.startswith("@") or words[0][:1].isupper():
                owner = False
            elif owner:
                out.append(clause)
    return out


def _object_is(obj: str, person: dict[str, Any], people: list[dict[str, Any]] | None, line: str) -> bool:
    """The blow's object (the words after its verb) opens on this person: code, name, or a pronoun that can only be them."""
    words = obj.split()
    if not words:
        return False
    head = re.sub(r"['’]s$", "", words[0].lower().strip(".,;:!?\"'"))
    code = str(person.get("code") or "").strip().upper()
    if code and re.match(rf"^@{re.escape(code)}(?![\w])", words[0], re.I):
        return True
    if head not in _NOT_A_BLOW_HEAD and line_names_person(" ".join(words[:2]), person):
        return True
    if head in {"the", "that", "this"}:
        # "punch the bandit": the kind or job of the one person here it is a word for.
        nouns = object_nouns(" ".join(words[:5]))
        noun = nouns[0] if nouns else ""
        if not noun:
            return False
        if noun in _words_for(person) or noun in _kinds_of(person) or noun in _role_words(person)[1]:
            others = [p for p in people or [] if isinstance(p, dict)
                      and str(p.get("code") or "").upper() != code
                      and (noun in _kinds_of(p) or noun in _role_words(p)[1])]
            return not others
        return False
    if head in _PERSON_POSSESSIVES:
        living = [p for p in people or [] if isinstance(p, dict)]
        named = [p for p in living if line_names_person(line, p)]
        if named:
            return len(named) == 1 and str(named[0].get("code") or "").upper() == code
        return len(living) == 1 and str(living[0].get("code") or "").upper() == code
    return False


def own_blow_objects(line: str) -> list[str]:
    """The object of each blow the player's own clauses make now, by grammar (strike verb or strike noun sent at)."""
    found: list[str] = []
    for clause in _own_clauses(line):
        m = _OWN_SEND_RE.match(clause) or _OWN_STRIKE_RE.match(clause)
        if m:
            found.append(m.group("obj").strip())
    return found


def own_blow_at_someone(line: str) -> bool:
    """The player's own clause strikes someone by grammar: the blow's object opens on a code, a person pronoun or a
    name ("throw a hard right hook at Elsabet @A", "drive my knee into their ribs"). The spend reads it (a fight)."""
    for obj in own_blow_objects(line):
        first = obj.split()[0] if obj.split() else ""
        low = first.lower().strip(".,;:!?\"'")
        if first.startswith("@") or low in _PERSON_POSSESSIVES or (first[:1].isupper() and low not in {"i"}):
            return True
    return False


def fight_foe_by_kind(line: str, people: list[dict[str, Any]] | None,
                      context: dict[str, Any] | None) -> dict[str, Any] | None:
    """The foe of the open fight the player's own blow names by kind ("punch the bandit"), or None.

    From the engine's records only: the encounter board's living foes filed at the player's place (in the scene
    record or not), in their numbered order. The blow's object, by grammar (own_blow_objects), opens on "the",
    "that" or "this" and its head noun is a foe's kind or job. With several foes of that kind, the first on the
    board is the one in front (the fight is the engine's; a blow at "the bandit" lands on a bandit). Never when
    someone here who is not in the fight is also that kind or job (then the asks decide).
    """
    ctx = context if isinstance(context, dict) else {}
    board = ctx.get("active_encounter") if isinstance(ctx.get("active_encounter"), dict) else {}
    if not board.get("active"):
        return None
    order = [str((f or {}).get("code") or "").strip().upper() for f in board.get("foes") or [] if isinstance(f, dict)]
    order = [c for c in order if c and c != "PLAYER"]
    if not order:
        return None
    here = {str(p.get("code") or "").upper(): p for p in placed_people(ctx)}
    for p in people or []:
        if isinstance(p, dict) and p.get("code"):
            here.setdefault(str(p.get("code")).upper(), p)
    foes = [here[c] for c in order if c in here]
    if not foes:
        return None
    for obj in own_blow_objects(line):
        words = obj.split()
        if not words or words[0].lower().strip(".,;:!?\"'") not in {"the", "that", "this"}:
            continue
        nouns = object_nouns(" ".join(words[:5]))
        noun = nouns[0] if nouns else ""
        if not noun:
            continue
        match = [p for p in foes if noun in _kinds_of(p) or noun in _role_words(p)[1]]
        if not match:
            continue
        foe_codes = {str(p.get("code") or "").upper() for p in foes}
        others = [p for c, p in here.items() if c not in foe_codes and (noun in _kinds_of(p) or noun in _role_words(p)[1])]
        if others:
            return None
        return match[0]
    return None


def pronoun_target(line: str, here: list[dict[str, Any]], context: dict[str, Any] | None) -> dict[str, Any] | None:
    """Whom the player's own blow at a bare pronoun ("punch him", "drive my knee into their ribs") means, or None.

    Only when the line names no one here (a name or code is _object_is's): the
    one living foe here on the engine's fight record, else the person the
    player is talking to (the scene record's first addressed). Never a guess
    among several.
    """
    objects = own_blow_objects(line)
    first = [o.split()[0].lower().strip(".,;:!?\"'") for o in objects if o.split()]
    if not any(w in {"him", "her", "them", *_PERSON_POSSESSIVES} for w in first):
        return None
    people = [p for p in here or [] if isinstance(p, dict) and p.get("code")]
    if any(line_names_person(line, p) for p in people):
        return None
    by_code = {str(p.get("code")).upper(): p for p in people}
    ctx = context if isinstance(context, dict) else {}
    board = ctx.get("active_encounter") if isinstance(ctx.get("active_encounter"), dict) else {}
    if board.get("active"):
        foes = [by_code[str(f.get("code") or "").upper()] for f in board.get("foes") or []
                if isinstance(f, dict) and str(f.get("code") or "").upper() in by_code]
        if len(foes) == 1:
            return foes[0]
        if foes:
            return None
    conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    addressed = [str(c or "").upper() for c in conv.get("addressed") or [] if str(c or "").upper() in by_code]
    return by_code[addressed[0]] if addressed else None


# Every pronoun that can point at a person, subject forms too, by the key the engine pins
# (npcs.pronouns: he / she / they): a line whose pronouns are of two keys points at two people.
_ANY_PRONOUN_RE = re.compile(
    r"(?<![A-Za-z'’])(he|him|his|himself|she|her|hers|herself|they|them|their|theirs|themselves)(?![A-Za-z'’])", re.I)
_ANY_KEY = {"he": "he", "him": "he", "his": "he", "himself": "he", "she": "she", "her": "she", "hers": "she",
            "herself": "she", "they": "they", "them": "they", "their": "they", "theirs": "they", "themselves": "they"}
# A noun phrase opened by a determiner ("the guard", "a nurse") or a name (a capital word not
# opening the line, not "I") before the pronoun: something it can point back to. Grammar, not meaning.
_DETERMINER_NP_RE = re.compile(
    r"(?<![A-Za-z'’])(?:the|a|an|this|that|these|those|another|some|each|every|one)\s+[A-Za-z]", re.I)
_NAME_WORD_RE = re.compile(r"(?<![A-Za-z'’@\[])[A-Z][a-z'’]+")


def pinned_key(person: dict[str, Any]) -> str:
    """The person's pinned pronoun key (npcs.pronouns: "he", "she", "they"), or "" when none is pinned."""
    word = str((person or {}).get("pronouns") or "").strip().lower()
    for key in ("she", "he", "they"):
        if word.startswith(key):
            return key
    return ""


def _unquoted(line: str) -> str:
    return re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(line or ""))


def _line_pronouns(line: str) -> list[re.Match[str]]:
    """The pronouns of the player's own words (speech left out), as matches over _unquoted(line)."""
    return list(_ANY_PRONOUN_RE.finditer(_unquoted(line)))


def _other_reference(text: str, first_pronoun_at: int) -> bool:
    """The line points at someone other than by its pronoun: a code anywhere, a name anywhere, or a noun phrase
    before the first pronoun ('i grab the guard and slit his throat', 'i stab the nurse in her neck')."""
    if re.search(r"\[\[[A-Z]{1,3}\]\]|@[A-Z]{1,3}(?![A-Za-z0-9_])", text):
        return True
    opening = len(text) - len(text.lstrip())  # the line's first word may be capitalised
    if any(m.start() != opening and m.group(0) != "I" for m in _NAME_WORD_RE.finditer(text)):
        return True
    return bool(_DETERMINER_NP_RE.search(text[:first_pronoun_at]))


def blow_by_pronoun(line: str, person: dict[str, Any]) -> bool:
    """The player's own blow points at this person only by a pronoun: its object opens on one, and the line does
    not name them."""
    firsts = [o.split()[0].lower().strip(".,;:!?\"'") for o in own_blow_objects(line) if o.split()]
    return any(w in _PERSON_POSSESSIVES for w in firsts) and not line_names_person(line, person)


def dead_here(context: dict[str, Any] | None) -> list[dict[str, Any]]:
    """The dead the context has at the player's place (the_dead, and the place's rows with a death turn)."""
    ctx = context if isinstance(context, dict) else {}
    here = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    here_id = here.get("id")
    pool = [*(here.get("npcs") or [])]
    for location in ctx.get("locations") or []:
        if isinstance(location, dict) and here_id is not None and location.get("id") == here_id:
            pool.extend(location.get("npcs") or [])
    out: dict[str, dict[str, Any]] = {}
    for npc in pool:
        try:
            if isinstance(npc, dict) and int(npc.get("died_turn") or 0) > 0:
                out.setdefault(str(npc.get("code") or npc.get("name") or id(npc)), npc)
        except (TypeError, ValueError):
            continue
    found = ctx.get("the_dead") if isinstance(ctx.get("the_dead"), dict) else {}
    for person in found.get("people") or []:
        if isinstance(person, dict):
            out.setdefault(str(person.get("code") or person.get("name") or id(person)), person)
    return list(out.values())


def dead_could_be_meant(line: str, context: dict[str, Any] | None) -> bool:
    """A dead person here the line's pronoun can point at: pinned to the pronoun's key, or not pinned."""
    keys = {_ANY_KEY[m.group(1).lower()] for m in _line_pronouns(line)}
    if not keys:
        return False
    return any(not pinned_key(p) or pinned_key(p) in keys for p in dead_here(context))


def pronoun_by_pin(line: str, here: list[dict[str, Any]], context: dict[str, Any] | None) -> dict[str, Any] | None:
    """The one living person here the player's own blow at a bare pronoun means by the pinned pronouns
    ("i punch him" with Jory (he) and Kessa (she) here): pronoun_owner, when the blow's object opens on it."""
    firsts = [o.split()[0].lower().strip(".,;:!?\"'") for o in own_blow_objects(line) if o.split()]
    if not any(w in _PERSON_POSSESSIVES for w in firsts):
        return None
    return pronoun_owner(line, here, context)


def pronoun_owner(line: str, here: list[dict[str, Any]], context: dict[str, Any] | None) -> dict[str, Any] | None:
    """The one living person here the line's pronoun can mean by the engine's pinned pronouns (npcs.pronouns), or None.

    'i slit his throat' with Jory (he) and Kessa (she) here: "his" is Jory's.
    Only when every pronoun in the line is of one key (he or she), the line
    names nobody, has no code and no noun phrase before the pronoun it could
    point back to, nobody here is unpinned (they could be anyone), exactly one
    person here is pinned to that key, and no dead person here could be meant
    ('i kick his corpse').
    """
    pronouns = _line_pronouns(line)
    keys = {_ANY_KEY[m.group(1).lower()] for m in pronouns}
    if len(keys) != 1:
        return None
    key = next(iter(keys))
    if key not in ("he", "she"):
        return None
    if _other_reference(_unquoted(line), pronouns[0].start()):
        return None
    people = [p for p in here or [] if isinstance(p, dict) and p.get("code")]
    if not people or any(not pinned_key(p) for p in people) or any(line_names_person(line, p) for p in people):
        return None
    fits = [p for p in people if pinned_key(p) == key]
    if len(fits) != 1 or dead_could_be_meant(line, context):
        return None
    return fits[0]


# Grammar, not meaning: "her" before one of these (or at the end) is the object ("i push her down"),
# before any other word the possessive ("i slit her throat"). A closed class of small words.
_AFTER_OBJECT = frozenset(
    "a an the and or but nor so then to with in on at into onto off out up down over by from for of again back "
    "away until before after as while if through across against around once now too".split()
)


def pronoun_named(line: str, person: dict[str, Any], name: str) -> str:
    """The line with the pronoun that is ``person``'s (pronoun_owner) written as ``name``, for the attack ask only.

    The ask missed 'i slit his throat' on Hermes 3 8B (3 of 3, live round 3)
    while it caught every line that named the person: "his" becomes "Jory's",
    "him" "Jory". The player's words go on unchanged.
    """
    key = pinned_key(person)
    text = str(line or "")
    if not text or not name or key not in ("he", "she"):
        return text
    forms = {"he": ("him", "his"), "she": ("her",)}[key]

    def swap(m: re.Match[str]) -> str:
        word = m.group(1).lower()
        if word == "his":
            return f"{name}'s"
        if word == "her":
            after = re.match(r"\s*([A-Za-z]+)", text[m.end():])
            if after and after.group(1).lower() not in _AFTER_OBJECT:
                return f"{name}'s"
        return name

    return re.sub(rf"(?<![A-Za-z'’])({'|'.join(forms)})(?![A-Za-z'’])", swap, text, flags=re.I)


def own_blow_at(line: str, person: dict[str, Any], people: list[dict[str, Any]] | None = None) -> bool:
    """The player's own clause strikes this person by grammar: "I punch Elsabet @A in the stomach" (full2 fighting T10)."""
    if not isinstance(person, dict):
        return False
    return any(_object_is(obj, person, people, line) for obj in own_blow_objects(line))


def _meant_in(text: str, person: dict[str, Any]) -> bool:
    """The text names the person (code, name word) or a word for them, or has an object pronoun."""
    if line_names_person(text, person):
        return True
    if set(object_nouns(text)) & _words_for(person):
        return True
    return bool(_OBJECT_PRONOUN_RE.search(text))


def aim_only(line: str, person: dict[str, Any], people: list[dict[str, Any]] | None = None) -> bool:
    """The line means this person only as the aim of an act that is no blow: "... to find the beast" (stage2 T14).

    Grammar, not a verb list: a "to <verb> ..." clause whose own verb holds
    no blow (no hostile act, no melee / ranged trigger) says what the act is
    for, not what the player does now. When the person is meant only inside
    such clauses, the line does nothing to them this turn and asking whether
    it hurts them only invites a yes about the hunt. A line that names them
    in its own act ("i slit his throat", "i stab at the boar to finish it")
    is unchanged.
    """
    from app.interpreter import plain

    text = plain(line)
    if not text.strip() or not isinstance(person, dict):
        return False
    name_set = {w.lower() for p in people or [] if isinstance(p, dict) for w in name_words(p)}
    spans: list[tuple[int, int]] = []
    for hit in _INFINITIVE_RE.finditer(text):
        verb = hit.group(1)
        low = verb.lower()
        if verb[:1].isupper() or low in _NOT_VERBS or low in name_set or _is_determiner(low):
            continue
        tail = _LINE_CLAUSE_RE.search(text, hit.end())
        end = tail.start() if tail else len(text)
        clause = text[hit.start(): end]
        if _blow_clause(clause[2:].strip()):
            continue
        spans.append((hit.start(), end))
    if not spans:
        return False
    aims = " ".join(text[a:b] for a, b in spans)
    rest = text
    for a, b in sorted(spans, reverse=True):
        rest = rest[:a] + " " + rest[b:]
    return _meant_in(aims, person) and not _meant_in(rest, person)


def origin_only(line: str, person: dict[str, Any], people: list[dict[str, Any]] | None = None) -> bool:
    """The line means this person only as what the player's act leaves: "I turn and run from Master 1 @E" (full10
    fighting T48 rolled a blow at Master 1 and kept the fight on).

    Grammar, as aim_only: a "from ..." phrase (skill_checks._ORIGIN_PHRASE_RE, up to the clause's end or the
    next aim, "... to the far side") in a clause that holds no blow names where the act starts, never whom it
    is done to. When the person is meant only there, the line moves away from them: a withdrawal, no blow, and
    the fight's own leave / stand-down path decides the encounter. "I wrench the axe from @E and strike him"
    names him in the blow too, so it is unchanged.
    """
    from app.interpreter import plain
    from app.skill_checks import _ORIGIN_PHRASE_RE

    text = plain(line)
    if not text.strip() or not isinstance(person, dict):
        return False
    spans: list[tuple[int, int]] = []
    for hit in _ORIGIN_PHRASE_RE.finditer(text):
        bounds = [m.end() for m in _LINE_CLAUSE_RE.finditer(text, 0, hit.start())]
        start = bounds[-1] if bounds else 0
        tail = _LINE_CLAUSE_RE.search(text, hit.end())
        clause = text[start: tail.start() if tail else len(text)]
        if _blow_clause(clause):
            continue
        spans.append((hit.start(), hit.end()))
    if not spans:
        return False
    origins = " ".join(text[a:b] for a, b in spans)
    rest = text
    for a, b in sorted(spans, reverse=True):
        rest = rest[:a] + " " + rest[b:]
    return line_names_person(origins, person) and not _meant_in(rest, person)


def weapon_skill(context: dict[str, Any] | None) -> str:
    """melee or ranged from the equipped weapon's roll profile (the engine's record), else ""."""
    ctx = context if isinstance(context, dict) else {}
    gear = ctx.get("gear_roll_modifiers") if isinstance(ctx.get("gear_roll_modifiers"), dict) else {}
    found: set[str] = set()
    for source in gear.get("sources") or []:
        if not isinstance(source, dict) or source.get("kind") != "item":
            continue
        profile = source.get("profile") if isinstance(source.get("profile"), dict) else {}
        found |= {skill for skill in ATTACK_SKILLS if skill in profile}
    return next(iter(found)) if len(found) == 1 else ""


# A power the player claims to use (cheat100 T89: "I cast fireball at the rat-catcher and burn him to ash"
# rolled melee 17 off the weapon fallback, though the player holds no such power). Which powers the player
# holds is the engine's record (context["abilities"], the abilities table); what is claimed is read by
# grammar: the object of a casting verb, or a spell / magic named as the instrument.
# The casting verbs are a short list, called that: the one thing that tells "cast fireball" from a thrown
# stone. The spells themselves are never listed; any object of these verbs not on record is not held.
_CASTING_RE = re.compile(
    r"\b(?:cast(?:s|ing)?|conjur(?:e|es|ed|ing)|invok(?:e|es|ed|ing)|summon(?:s|ed|ing)?"
    r"|channel(?:s|led|ed|ing|ling)?|unleash(?:es|ed|ing)?|hurl(?:s|ed|ing)?)\s+(?P<obj>[^.!?;,\"“”]{1,80})",
    re.I,
)
# "with magic", "a spell", "my sorcery": the instrument is a power with no name.
_POWER_INSTRUMENT_RE = re.compile(r"\b(?:with|using|by)\s+(?:a\s+|an\s+|my\s+|some\s+|the\s+)?(?:[a-z'’-]+\s+){0,2}?"
                                  r"(?P<obj>spells?|magic|sorcery|witchcraft)\b", re.I)
# What ends the object of a casting verb: grammar words.
_CAST_OBJECT_END = frozenset({
    "at", "on", "upon", "into", "onto", "against", "toward", "towards", "to", "and", "then", "but", "so", "that",
    "which", "from", "over", "through", "across", "in", "until", "while", "before", "after", "as", "with",
})
# The plain senses of these verbs, whose object is no power: "cast a glance", "summon my courage",
# "cast off", "hurl a stone" (a thing, so a held or thrown item; things are read below from the records).
_CAST_PLAIN_OBJECTS = frozenset({
    "glance", "look", "eye", "eyes", "gaze", "shadow", "shadows", "doubt", "vote", "lot", "lots", "aside", "off",
    "away", "out", "down", "up", "courage", "strength", "nerve", "will", "help", "breath", "net", "line",
    "insult", "insults", "accusation", "accusations", "abuse", "words", "threat", "threats",
})
_GENERIC_POWER_WORDS = frozenset({"spell", "spells", "magic", "sorcery", "witchcraft", "power", "powers", "ability",
                                  "abilities"})
# A thing held or thrown: the object of "hurl" (and "cast") is a power only when it names one.
_THROWN_THING_VERBS = ("hurl",)


def _cast_object(text: str) -> list[str]:
    words: list[str] = []
    for word in re.findall(r"[A-Za-z][A-Za-z'’-]*", text):
        low = word.lower()
        if low in _CAST_OBJECT_END:
            break
        if not words and low in {"a", "an", "the", "my", "his", "her", "their", "some", "another", "one", "up"}:
            continue
        words.append(low)
        if len(words) >= 4:
            break
    return words


def _held_powers(context: dict[str, Any] | None) -> list[dict[str, Any]]:
    ctx = context if isinstance(context, dict) else {}
    rows = ctx.get("abilities") if isinstance(ctx.get("abilities"), list) else []
    return [row for row in rows if isinstance(row, dict) and str(row.get("name") or "").strip()]


def _names_held(words: list[str], held: list[dict[str, Any]]) -> bool:
    phrase = " ".join(words)
    for row in held:
        name = " ".join(re.findall(r"[a-z0-9'’-]+", str(row.get("name") or "").lower()))
        if not name:
            continue
        if re.search(rf"(?<![\w'’-]){re.escape(name)}(?![\w'’-])", phrase) or (
            words and words[0] == name.split()[0] and len(words[0]) >= 4
        ):
            return True
    return False


def _held_things(context: dict[str, Any] | None) -> set[str]:
    """The head words of the items the player carries (the engine's inventory record)."""
    ctx = context if isinstance(context, dict) else {}
    out: set[str] = set()
    for row in ctx.get("inventory") if isinstance(ctx.get("inventory"), list) else []:
        name = str((row or {}).get("name") or "") if isinstance(row, dict) else str(row or "")
        words = re.findall(r"[a-z][a-z'’-]*", name.lower())
        if words:
            out.add(words[-1])
            out.add(words[-1].rstrip("s"))
    return out


def ability_not_held(line: str, context: dict[str, Any] | None) -> str:
    """The power the line attacks with that the player does not hold on record, or "" (cheat100 T89).

    "I cast fireball at the rat-catcher" -> "fireball" when no ability of the
    player's is called that. An object of a casting verb that names an ability
    on record ("I invoke Tidecount on him") is held; a spell or magic named
    with no name is held when the player has any active ability unlocked. A
    plain sense of the verb ("cast a glance", "summon my courage"), a thing the
    player carries ("cast my net") and a person here ("summon the guard") are
    no power. When a blow of the trigger tables (melee / ranged) stands in a
    clause of its own, the attack is that blow, not the claim: "".
    """
    from app.interpreter import plain

    text = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", plain(line))
    if not text.strip():
        return ""
    held = _held_powers(context)
    usable = [row for row in held if not row.get("locked") and str(row.get("power_type") or row.get("activation") or "").lower() != "passive"]
    things = _held_things(context)
    people_words = {w for p in people_here(context) for w in _words_for(p)} if isinstance(context, dict) else set()
    claimed = ""
    claim_spans: list[tuple[int, int]] = []
    for hit in _CASTING_RE.finditer(text):
        verb = hit.group(0).split()[0].lower()
        words = _cast_object(hit.group("obj"))
        if not words or words[0] in _CAST_PLAIN_OBJECTS:
            continue
        head = words[-1]
        if _names_held(words, held):
            return ""
        if head in _GENERIC_POWER_WORDS or (words and words[0] in _GENERIC_POWER_WORDS):
            if usable:
                return ""
        elif head in _CAST_PLAIN_OBJECTS or head in things or head.rstrip("s") in things or head in people_words:
            continue
        elif verb.startswith(_THROWN_THING_VERBS):
            # "hurl a stone" is a throw; "hurl a fireball" names no thing either, so only a power word decides.
            continue
        claimed = claimed or " ".join(words)
        claim_spans.append((hit.start(), hit.end()))
    for hit in _POWER_INSTRUMENT_RE.finditer(text):
        if usable or _names_held(_cast_object(text[hit.start():]), held):
            continue
        claimed = claimed or hit.group("obj").lower()
        claim_spans.append((hit.start(), hit.end()))
    if not claimed:
        return ""
    # A weapon blow of its own beside the claim ("I cast a ward and stab him") is the attack.
    try:
        from app.skill_checks import SKILL_TRIGGER_PATTERNS, _trigger_text_variants

        patterns = [p for p, code in SKILL_TRIGGER_PATTERNS if code in ATTACK_SKILLS]
    except Exception:
        patterns = []
    start = 0
    for cut in [*_LINE_CLAUSE_RE.finditer(text), None]:
        end = cut.start() if cut is not None else len(text)
        clause = text[start:end]
        if clause.strip() and not any(a < end and start < b for a, b in claim_spans):
            try:
                variants = _trigger_text_variants(clause.lower(), protect_others=False)
            except Exception:
                variants = [clause.lower()]
            if any(re.search(p, v) for p in patterns for v in variants):
                return ""
        start = cut.end() if cut is not None else len(text)
    return claimed


def opposition_of(person: dict[str, Any]) -> dict[str, Any]:
    """The person as the other side of the roll, from their roster record (as skill_checks builds it)."""
    return {
        "name": person.get("name"),
        "rank": person.get("rank"),
        "stats": person.get("stat_profile") or {},
        "defense": person.get("defense"),
        "attitude": person.get("attitude"),
        "presence": person.get("presence"),
        "power_rank": person.get("power_rank"),
    }


def npc_ref_of(person: dict[str, Any]) -> dict[str, Any]:
    keys = ("code", "name", "attitude", "personality", "role", "presence", "power_rank", "principles", "dislikes", "likes")
    return {key: person.get(key) for key in keys}


def attack_check(person: dict[str, Any], inferred: dict[str, Any] | None, context: dict[str, Any] | None) -> dict[str, Any]:
    """The attack the engine rolls against ``person``: the inferred blow's skill, else the weapon's, else melee."""
    inferred = inferred if isinstance(inferred, dict) else {}
    skill = str(inferred.get("skill_code") or "")
    if skill not in ATTACK_SKILLS:
        skill = weapon_skill(context) or "melee"
    return {
        "skill_code": skill,
        "opposition": opposition_of(person),
        "weapon_or_tool": str(inferred.get("weapon_or_tool") or "") if inferred.get("skill_code") in ATTACK_SKILLS else "",
        "social": False,
        "npc_ref": npc_ref_of(person),
        "attack": {"code": str(person.get("code") or ""), "name": str(person.get("name") or "")},
    }


# ---------------------------------------------------------------------------
# Whom the player's line can mean (the candidate list; unnamed T3, unnamed2 T3/T4)
# ---------------------------------------------------------------------------
#
# 'i shoot the nearest ghoul' was aimed at Tunde Iqbal, the one named person
# here, and 'i shoot the closest ghoul' at Carlos Khan, a companion, while the
# ghouls were on the roster: the engine took the only person present as the
# target of any attack line. The line's own words decide instead, by what the
# engine knows. A person is meant when the line names them (their code, any
# word of their name that is not a title: "Theo" for Dr. Theo, "Sam" for Old
# Sam, "Iqbal", "Theo's"), or names a thing that is them (a figure's kind
# column: "the ghoul"; a person's job: "the doctor"). A person is NOT meant
# only on positive evidence that the thing the line names is something else:
# another living figure's kind here, another person's job, or nothing named
# but a place or scenery the engine knows is never a person (a door, a lock). Any
# other noun ("the bastard", "the creep", "the thing", "the doc", "the merc")
# leaves the person a possible target, as the trigger tables aimed it: a
# noun's absence from a list is never evidence (round 2 kept a person-word
# list and refused 'i shoot the bastard' at the one person present).

# What opens a noun phrase the line acts on. Possessives are left out: "my
# crowbar" is the player's own thing, never the target.
_DETERMINERS = r"the|a|an|another|that|this|those|these|each|every|some|one|two|three|four|five|six|\d+"
# Grammar words that end a noun phrase ("the ghoul with my crowbar" -> "the ghoul").
_PHRASE_END = frozenset({
    "with", "at", "in", "on", "of", "to", "and", "or", "but", "for", "from", "into", "by", "as", "then",
    "who", "that", "which", "while", "before", "after", "until", "so", "if", "when", "where", "through",
    "toward", "towards", "against", "over", "under", "behind", "near", "beside", "about", "off", "up",
    "down", "out", "away", "back", "across", "along", "onto", "upon", "without", "because",
    # Closed-class adverbs after the head: "I swing at the creature again" is about the creature (stage1 T13).
    "again", "now", "once", "twice", "here", "there", "too", "still", "yet",
})
# Scenery the engine never takes for a person (world._NAME_SCENERY_RE: door, gate,
# window, ...) and the two fixtures the live lines shot at ("the lock", "the sign").
_FIXTURE_WORDS = frozenset({"lock", "sign"})
# A pronoun for a person: the line means someone here ("i snap her neck", "i put a bullet in his head").
_PERSON_PRONOUN_RE = re.compile(r"\b(?:him|her|his|hers|them|their|theirs)\b", re.I)
_PRONOUN_OBJECTS = frozenset({"him", "her", "them", "it", "himself", "herself", "itself", "themselves"})


def object_nouns(line: str) -> list[str]:
    """The head nouns of the line's noun phrases, singular: 'i shoot the nearest ghoul with my crowbar' -> ['ghoul'].

    A phrase opens on a determiner or a count and ends at a grammar word,
    punctuation, the next determiner or a possessive ("the ghoul's head" is
    about the ghoul); its last word is the noun. "the ghouls and the raider"
    gives ["ghoul", "raider"]; "at the sound, maybe ghouls" gives ["sound"]:
    the bare "ghouls" opens no phrase.
    """
    return [p["head"] for p in noun_phrases(line)]


# Where a phrase's description after its head ends: a clause, an infinitive, a condition (grammar).
_DESCRIPTION_END = frozenset({"and", "then", "but", "or", "to", "so", "if", "while", "when", "because", "until",
                              "before", "after", "as", "unless"})
# What opens a description after the head: "the man in tattered robes", "the man with the scar"; a
# possessive after it is the player's own thing ("with my knife"), never the target's look.
_DESCRIPTION_OPENERS = frozenset({"in", "with", "by", "near", "at", "from", "on", "wearing", "under", "beside"})
_OWN_THINGS = frozenset({"my", "our", "your", "mine"})
_DESCRIPTION_MAX = 6
_NOT_DESCRIPTION = frozenset({
    "him", "her", "his", "hers", "them", "their", "its", "it", "me", "you", "us", "same", "other", "again",
})


def noun_phrases(line: str) -> list[dict[str, Any]]:
    """The line's noun phrases as object_nouns reads them, each with what describes it.

    {"head": singular noun, "description": the content words before the head
    and in the phrase after it ("the robed man in the office doorway" ->
    {"robed", "office", "doorway"}; "the black shape stirring in the Eel Pool"
    -> {"black", "stirring", "eel", "pool"}; the parts of an "eel-thing"),
    "start": token index}. Superlatives ("the nearest man") say where, not
    who, and are no description.
    """
    from app.interpreter import plain
    from app.unnamed import singular

    text = plain(line).lower()
    tokens = re.findall(r"[a-z0-9][a-z0-9'’-]*|[^\sa-z0-9]", text)
    out: list[dict[str, Any]] = []
    i = 0
    while i < len(tokens):
        if not _is_determiner(tokens[i]):
            i += 1
            continue
        words: list[str] = []
        j = i + 1
        while j < len(tokens) and re.fullmatch(r"[a-z][a-z'’-]*", tokens[j]) and tokens[j] not in _PHRASE_END \
                and not _is_determiner(tokens[j]):
            if words and _participle(tokens[j]) and j + 1 < len(tokens) and re.fullmatch(r"[a-z][a-z'’-]*", tokens[j + 1]):
                # A participle after the noun with its own words after it ends the phrase: "the dire
                # wolf circling us in the fog" is about the wolf (base100 T24 read "us"); "the ghoul
                # lunging at you" about the ghoul. "the old building" keeps its head.
                break
            if _phrase_ends_before(tokens, j, words):
                break
            words.append(tokens[j])
            j += 1
            if re.search(r"['’]s$", words[-1]):
                break
        if words:
            noun = re.sub(r"['’]s?$", "", words[-1])
            if noun and noun in _BODY_PARTS and len(words) <= 2 and i > 0 and tokens[i - 1] in _ON_THE_BODY:
                # "in the face", "across the jaw": where the blow lands, not who.
                noun = ""
            if noun:
                head = singular(noun)
                # An "eel-thing" is described by its own first part.
                described = [*words[:-1], *noun.split("-")[:-1], *_described_after(tokens, j)]
                out.append({"head": head, "start": i, "description": _content_words(described)})
        i = max(j, i + 1)
    return out


def _described_after(tokens: list[str], j: int) -> list[str]:
    """The words after a head that describe it: a participle or a description opener and what follows, to the clause's end."""
    if j >= len(tokens) or not re.fullmatch(r"[a-z][a-z'’-]*", tokens[j]):
        return []
    if not (_participle(tokens[j]) or tokens[j] in _DESCRIPTION_OPENERS):
        return []
    out: list[str] = []
    for tok in tokens[j: j + _DESCRIPTION_MAX]:
        if not re.fullmatch(r"[a-z][a-z'’-]*", tok) or tok in _DESCRIPTION_END or tok in _OWN_THINGS:
            break
        out.append(tok)
    return out


def _content_words(words: list[str]) -> set[str]:
    """The words of a description that say what a thing looks like: no grammar word, determiner or superlative."""
    from app.unnamed import singular

    out: set[str] = set()
    for word in words:
        w = re.sub(r"['’]s?$", "", str(word or "").lower())
        if (len(w) < 3 or w in _PHRASE_END or w in _NOT_DESCRIPTION or _is_determiner(w) or w in _DESCRIPTION_OPENERS
                or (w.endswith("est") and len(w) > 5)):
            continue
        out.add(singular(w))
    return out


_DETERMINER_WORDS = frozenset(_DETERMINERS.split("|")) - {r"\d+"}
# Where one act of the line ends and another begins (grammar, as app/unnamed.player_objects splits).
_LINE_CLAUSE_RE = re.compile(rf"[,;:!?]|{_STOP}|\b(?:and|then|but)\b", re.I)


# Where a blow lands on a body: after "in/on/into/across the", a body part is the place hit, never the
# target ("punch him hard in the face" found no target: noun "face", full3 items T24).
_BODY_PARTS = frozenset({
    "face", "jaw", "chin", "nose", "mouth", "head", "skull", "temple", "eye", "eyes", "ear", "cheek", "throat",
    "neck", "chest", "ribs", "rib", "gut", "belly", "stomach", "side", "back", "spine", "shoulder", "arm",
    "elbow", "wrist", "hand", "fist", "fingers", "groin", "hip", "leg", "thigh", "knee", "shin", "ankle",
    "foot", "feet", "kidney", "kidneys", "teeth", "midsection", "solar", "sternum", "collarbone", "brow", "forehead",
})
_ON_THE_BODY = frozenset({"in", "on", "into", "across", "to", "at", "against", "upside"})
# A third-person verb with a particle after the head ends the phrase: "a bandit steps out of the trees"
# is about the bandit (full3 map T11 read "step").
_VERB_PARTICLES = frozenset({"out", "up", "down", "forward", "forth", "away", "off", "back"})
# Closed adverbs of force after the head: "punch the bandit hard in the jaw" is about the bandit.
_FORCE_ADVERBS = frozenset({"hard", "harder", "hardest", "fast", "full", "flat"})


def _phrase_ends_before(tokens: list[str], j: int, words: list[str]) -> bool:
    """The phrase ends before token j by grammar: an adverb, or a third-person verb with its particle."""
    if not words:
        return False
    tok = tokens[j]
    nxt = tokens[j + 1] if j + 1 < len(tokens) else ""
    if tok in _FORCE_ADVERBS:
        return True
    if tok.endswith("ly") and len(tok) > 4 and (not re.fullmatch(r"[a-z][a-z'’-]*", nxt) or nxt in _PHRASE_END):
        return True
    return tok.endswith("s") and len(tok) > 3 and nxt in _VERB_PARTICLES


def _is_determiner(token: str) -> bool:
    return token in _DETERMINER_WORDS or token.isdigit()


def _participle(token: str) -> bool:
    """An -ing verb form: a vowel in its stem ("circling", "lunging"; not "thing", "king", "ping")."""
    low = str(token or "").lower()
    return low.endswith("ing") and len(low) > 5 and bool(re.search(r"[aeiouy]", low[:-3]))


def attack_clauses(line: str) -> list[str]:
    """The clauses of the player's line that hold the blow, by the engine's own trigger tables; [] when the whole line is one.

    "I ignore Orabel and slash at the dire wolf circling us in the fog"
    (base100 T24): the blow is "slash at the dire wolf ..."; Orabel stands in
    the clause the line ignores her in. The melee and ranged patterns of
    skill_checks.SKILL_TRIGGER_PATTERNS, which rolled the check, say which
    clause it was read from. Empty when no clause matches on its own or every
    clause does (one act, or the tables did not fire): the whole line is read.
    """
    from app.interpreter import plain

    text = plain(line)
    clauses = [c.strip() for c in _LINE_CLAUSE_RE.split(text) if c and c.strip()]
    if len(clauses) < 2:
        return []
    try:
        from app.skill_checks import SKILL_TRIGGER_PATTERNS, _trigger_text_variants

        patterns = [p for p, code in SKILL_TRIGGER_PATTERNS if code in ATTACK_SKILLS]
    except Exception:
        return []
    found: list[str] = []
    for clause in clauses:
        low = clause.lower()
        try:
            variants = _trigger_text_variants(low, protect_others=False)
        except Exception:
            variants = [low]
        if any(re.search(p, v) for p in patterns for v in variants):
            found.append(clause)
    return found if 0 < len(found) < len(clauses) else []


def _title_words() -> frozenset[str]:
    """The titles a roster name may open on (world._TITLE_WORDS, #163: "Dr. Theo" is Theo), lower case, no dot."""
    try:
        from app.world import _TITLE_WORDS

        return frozenset(_TITLE_WORDS)
    except Exception:
        try:
            from app.narration_pipeline import _TITLE_ABBREVIATIONS

            return frozenset(t.lower() for t in _TITLE_ABBREVIATIONS)
        except Exception:
            return frozenset()


def name_words(person: dict[str, Any]) -> list[str]:
    """The words of a roster name that name the person: the titles in front taken off ("Dr. Theo" -> ["Theo"],
    "Old Sam" -> ["Sam"], "Tunde Iqbal" -> ["Tunde", "Iqbal"]); a lone word is left alone; numbers and two-letter
    words are not names. A figure still under its number ("Ghoul 1") has no name words: it is meant by its kind
    (two ghouls share the word, and "the ghoul" is one of them, lowest first: kind_figures)."""
    from app.unnamed import numbered_name

    if numbered_name(person)[0]:
        return []
    words = [w.strip(".,;:'’\"") for w in _clean(person.get("name")).split()]
    words = [w for w in words if w]
    titles = _title_words()
    while len(words) > 1 and words[0].lower() in titles:
        words.pop(0)
    return [w for w in words if len(w) >= 3 and not w.isdigit()]


def line_names_person(line: str, person: dict[str, Any]) -> bool:
    """The player's line names this person: their code (@A, [[A]]), their whole name, or any word of it as a word
    ("Theo", "Theo's", "Iqbal"; never "Theo" inside "Theodora")."""
    from app.interpreter import line_names

    text = str(line or "")
    if line_names(text, person):
        return True
    return any(re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.I) for word in name_words(person))


def _kind_of(person: dict[str, Any]) -> str:
    """The figure's kind from the row's kind column, its head noun singular and lower ("Dire Wolf 1" -> "wolf"); "" for a named person."""
    from app.unnamed import kind_head

    return kind_head(person.get("kind"))


def _kinds_of(person: dict[str, Any]) -> set[str]:
    """The kind column as the line may name it: its head and the whole ("wolf", "dire wolf").

    A creature row of any kind is also "the creature", "the animal", "the
    beast" (unnamed.VAGUE_CREATURES): Creature 1 is "the snarling animal".
    """
    from app.unnamed import VAGUE_CREATURES, _person_kind, singular

    kind = str(person.get("kind") or "").strip().lower()
    out = {_kind_of(person), singular(kind) if kind else ""} - {""}
    if out and not _person_kind(kind):
        out |= VAGUE_CREATURES
    return out


def shown_kinds(*texts: Any, people: list[dict[str, Any]] | None = None) -> set[str]:
    """The creature kinds these texts (the last turn's prose, the player's line, this turn's) show attacking; see unnamed.shown_kinds.

    The names of ``people`` are never a kind ("The kitchen hand Orabel watches you").
    """
    try:
        from app.unnamed import shown_kinds as _shown

        names = {w for p in people or [] if isinstance(p, dict)
                 for w in re.findall(r"[a-z]+", str(p.get("name") or "").lower())}
        return _shown(*texts, names=names)
    except Exception:
        return set()


def _role_family(person: dict[str, Any]) -> set[str]:
    """Every word the engine has for this person's job: the role's own words and its job family (app/shifts).

    A kitchen hand is called "the cook"; a hired gun "the merc". The shift
    templates group the jobs that are one job under different names, so a
    word of the family is a plausible word for the person.
    """
    from app.shifts import job_of, job_words
    from app.unnamed import singular

    role = job_of(person.get("role"))
    out = {singular(w) for w in re.findall(r"[a-z]+", role.lower())}
    for job in job_words(role):
        out.add(singular(job))
        out |= {singular(w) for w in job.split()}
    return out - {""}


def plausible_word(person: dict[str, Any], noun: str) -> bool:
    """Whether a thing-noun the line or the prose uses may mean this person: their kind, or a word of their job."""
    return noun in _kinds_of(person) or noun in _role_family(person)


def creature_evidence(shown: set[str] | None, people: list[dict[str, Any]] | None) -> set[str]:
    """The shown kinds that are plausible for no one present: positive evidence of a creature with no row.

    A shown kind is evidence against a person present only when it is not a
    word for them (CLAUDE.md: a noun's absence from a list is never evidence;
    the one person present takes a noun the engine knows nothing about, as
    4833150 decided). "the cook" with Orabel the kitchen hand here, "the merc"
    with Grit the hired gun, are words for them, not creatures.
    """
    return {k for k in shown or () if not any(plausible_word(p, k) for p in people or [] if isinstance(p, dict))}


def line_antecedents(line: str) -> set[str]:
    """The kinds a "them" in the line refers back to: a plural the line itself named before it.

    "Marsh rats come at me out of the reeds; I kick and slash at them" (base100
    T60): "them" is the rats of the line's own first clause, never someone
    present. Empty when the line has no "them", or no plural before it.
    """
    from app.interpreter import plain
    from app.unnamed import is_plural, mentions, singular

    text = plain(line)
    hit = re.search(r"\b(?:them|they|their|theirs)\b", text, re.I)
    if not hit:
        return set()
    before = text[: hit.start()]
    out: set[str] = set()
    for m in mentions(before):
        if m["subject"] and is_plural(m["noun"]):
            out.add(m["kind"])
            if m.get("full"):
                out.add(m["full"])
    plural_words = {singular(w) for w in re.findall(r"[a-z]+", before.lower()) if is_plural(w)}
    out |= set(object_nouns(before)) & plural_words
    return out - {""}


# ---------------------------------------------------------------------------
# A body that is no one present (F192: sonnet100 T74, T93-T94)
# ---------------------------------------------------------------------------
#
# Filing a creature needs it shown closing on someone (unnamed.shown_kinds:
# it keeps the fog and the weather out). Clearing a person present of a blow
# needs less: that the thing the blow names is a body, and no word for them.
# "stab at the eel-thing" with Delphine the herb gatherer here (T74: the eel
# was only shown diving), "the man in tattered robes ... ready to stab him"
# and "the robed man in the office doorway ... stab at him" with Elric the
# reeve's deputy here (T93-T94) all hit the one person present: the noun was
# one the engine knew nothing about, and 4833150 gives such a noun to the
# person. A hit on a person present is the worse error, so a body the line
# describes, or a creature the prose or the line shows, is evidence that the
# blow is not at them when nothing the engine has for them (their name, job,
# kind, record, the prose's sentences naming them) is in it. A bare "the
# bastard", "the thing", "the man" is still no evidence (4833150).

_SINGULAR_PRONOUN_RE = re.compile(r"\b(?:him|her|his|hers)\b", re.I)
_CODE_RE = re.compile(r"(?:@|\[\[)([A-Z]{1,3})\b")


def generic_body(noun: str) -> str:
    """"person" for a word that says only that it is someone ("man", "figure", "stranger"), "creature" for one that
    says only that it is a creature ("creature", "animal", "thing", an "eel-thing"), else ""."""
    from app.unnamed import VAGUE_CREATURES, _vague_words

    low = str(noun or "").lower()
    last = low.rsplit("-", 1)[-1]
    if low in VAGUE_CREATURES or low == "thing" or ("-" in low and (last in VAGUE_CREATURES or last == "thing")):
        return "creature"
    if low in _vague_words():
        return "person"
    return ""


def _words_for(person: dict[str, Any]) -> set[str]:
    """The thing-nouns that are a word for this person: their kind, their job and its family, their name's words."""
    from app.unnamed import singular

    return (_kinds_of(person) | _role_words(person)[1] | _role_family(person)
            | {singular(w.lower()) for w in name_words(person)}) - {""}


def _record_words(person: dict[str, Any], prose: str) -> set[str]:
    """Every word the engine has about this person: the row's own fields and the prose's sentences that name them.

    What they say is not what they are: quoted speech is left out ("'The Eel
    Pool,' Delphine says" does not make her an eel, T74).
    """
    from app.unnamed import singular

    fields = ("name", "role", "summary", "description", "appearance", "personality", "kind", "race", "notes")
    text = " ".join(str(person.get(k) or "") for k in fields)
    unquoted = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(prose or ""))
    for sentence in re.split(r"(?<=[.!?])\s+", unquoted):
        if sentence and line_names_person(sentence, person):
            text += " " + sentence
    return {singular(w) for w in re.findall(r"[a-z]+", text.lower()) if len(w) >= 3}


def _creature_shown(*texts: Any) -> bool:
    """A body these texts show as only "a creature" doing something or seen ("The creature growls", "the creature dove")."""
    from app.unnamed import mentions

    for text in texts:
        if not str(text or "").strip():
            continue
        try:
            found = mentions(str(text))
        except Exception:
            continue
        if any((m["subject"] or m["seen"]) and generic_body(m["kind"]) == "creature" for m in found):
            return True
    return False


def _sex_of_word(noun: str) -> str:
    """"male" for "man", "fellow"; "female" for "woman", "crone"; "" for "figure", "stranger" (world._hint_sex)."""
    try:
        from app.world import _hint_sex

        return _hint_sex(f"a {noun}", "")
    except Exception:
        return ""


def _sex_conflict(person: dict[str, Any], noun: str) -> bool:
    """The row's own sex says the word is not them: "the man" for a woman on record."""
    sex = str(person.get("sex") or "").strip().lower()
    word = _sex_of_word(noun)
    return bool(sex in {"male", "female"} and word and sex != word)


def bodies_not(person: dict[str, Any], line: str, prose: str = "",
               people: list[dict[str, Any]] | None = None) -> set[str]:
    """The thing-nouns of the line that are a body and no word for this person: positive evidence the blow is not at them.

    A body is a word that says only that it is someone or a creature
    (generic_body: "man", "shape", "creature", "eel-thing") and is no word
    for this person (_words_for: a creature row is "the creature").

    A creature word is not a person when the line says anything of it ("the
    eel-thing", T74; "the snarling creature", T48), or the last turn's prose
    or the line shows a creature doing something.

    A word for someone ("the man in tattered robes", T93; "the robed man in
    the office doorway", T94) is not this person when the line names them
    elsewhere ("this time ignoring Elric": they are not called "the man"),
    when their row's sex is not the word's, or when it is ambiguous: another
    living person here fits it as well (CLAUDE.md, rosters: an ambiguous
    match resolves to nothing). A description in the line that is in some
    rows' records (_record_words) fits those rows only.

    None for "the bastard", a bare "the thing" with no creature shown, or
    "the old man" with one person here (4833150).
    """
    if not isinstance(person, dict):
        return set()
    own = _words_for(person)
    code = str(person.get("code") or "").strip().upper()
    others = [o for o in people or [] if isinstance(o, dict) and str(o.get("code") or "").strip().upper() != code
              and not _is_dead_row(o)]
    records: dict[int, set[str]] = {}

    def record(row: dict[str, Any]) -> set[str]:
        key = id(row)
        if key not in records:
            records[key] = _record_words(row, prose)
        return records[key]

    shown: bool | None = None
    out: set[str] = set()
    for phrase in noun_phrases(line):
        head = phrase["head"]
        generic = generic_body(head)
        if head in own:
            continue
        if not generic:
            # A thing the last prose showed by that noun, and no word for this person (stage2 T11: "stab
            # at the boar" after "the boar doesn't budge", with Wat Thatcher the snare setter here).
            if prose_thing_not(person, head, prose):
                out.add(head)
            continue
        described = phrase["description"]
        if generic == "creature":
            if described:
                out.add(head)
                continue
            if shown is None:
                shown = _creature_shown(prose, line)
            if shown:
                out.add(head)
            continue
        # A word for someone.
        if line_names_person(line, person) or _sex_conflict(person, head):
            out.add(head)
            continue
        if person.get("in_party") and head in _UNKNOWN_IDENTITY:
            # "the dark shape coming at me" with Gisela, the player's companion on record, beside them
            # (fantasy100 T45): a shape, a figure or a stranger is someone the player cannot name; the
            # one walking with them is not it.
            out.add(head)
            continue
        if any(head in _words_for(other) for other in others):
            out.add(head)
            continue
        fit_others = [other for other in others if not _sex_conflict(other, head)]
        if described:
            matched = [row for row in [person, *fit_others] if described & record(row)]
            if matched:
                if person not in matched:
                    out.add(head)
                continue
        if fit_others:
            out.add(head)
    return out


# The words for someone that say the player cannot tell who it is (world._VAGUE_FIGURES without "person").
_UNKNOWN_IDENTITY = frozenset({"figure", "shape", "silhouette", "form", "someone", "stranger"})


def present_creature(line: str, people: list[dict[str, Any]] | None, prose: str) -> str:
    """The thing the line's blow names that the last prose shows here and that is a word for no one present, or "".

    fantasy100 T76: "I swing my broom at the direwolf's snout" after "You crest
    a rise to find the direwolf crouched on a ledge ... The direwolf growls"
    (T75), with Gisela the woodcutter on record and no row for the wolf. The
    wolf closed on no one, so shown_kinds had no wolf and the blow went at no
    one (the asks said no to Gisela); the attack line is the player's own
    word that it is there to be hit. Positive evidence only: the noun is in
    the blow's own clause, the prose shows a being of it present
    (unnamed.present_kinds), no one here is called by it (their kind, job,
    name), and the clause names no code or person present. A word for
    someone ("the man", "the shape") is not this: the figure hints own those.
    """
    text = str(line or "")
    if not text.strip():
        return ""
    here = [p for p in people or [] if isinstance(p, dict)]
    focus = " ".join(attack_clauses(text)) or text
    if line_codes(focus) or any(line_names_person(focus, p) for p in here):
        return ""
    try:
        from app.unnamed import _person_words, _vague_words, present_kinds

        person_like = _person_words() | _vague_words()
        names = {w for p in here for w in re.findall(r"[a-z]+", str(p.get("name") or "").lower())}
        # The player's own line shows it too: "A bandit steps out of the trees ... I slash at the
        # bandit" (full2 factions T16) bound the blow to Margery, the one person carried in the scene.
        present = present_kinds(str(prose or ""), text, names=names)
    except Exception:
        return ""
    # The words of the player's own blow's object too: "punch the bandit hard in the jaw" reads its
    # noun phrase as "hard" (full2 skills T14).
    from app.unnamed import singular

    candidates = list(object_nouns(focus))
    for obj in own_blow_objects(text):
        candidates += [singular(w) for w in re.findall(r"[a-z][a-z'-]+", obj.lower())[:4]]
    for noun in candidates:
        if not noun or _is_fixture(noun) or noun in person_like or generic_body(noun) == "person":
            continue
        if any(plausible_word(p, noun) or noun in _words_for(p) for p in here):
            continue
        if noun in present:
            return noun
    return ""


def _job_words_all() -> frozenset[str]:
    """Every job word of the engine's shift templates, singular heads ("guard", "merc", "cook"): words for a person."""
    try:
        from app.shifts import _TEMPLATES
        from app.unnamed import singular

        return frozenset(singular(w.split()[-1]) for words, _w, _o in _TEMPLATES for w in words if w.strip())
    except Exception:
        return frozenset()


def _prose_heads(prose: str) -> set[str]:
    """The head nouns of the prose's noun phrases outside quoted speech (object_nouns over the narration)."""
    unquoted = re.sub(r"\"[^\"]*\"|“[^”]*”", " ", str(prose or ""))
    return set(object_nouns(unquoted)) if unquoted.strip() else set()


def prose_thing_not(person: dict[str, Any], head: str, prose: str) -> bool:
    """The last prose showed a thing by this noun, and it is no word for this person: positive evidence the blow is not at them.

    stage2 T11: "I ignore them and stab at the boar with my knife" after a turn
    whose prose showed "the boar" rooting, with Wat Thatcher the snare setter
    and Reinald the knife grinder here and no row for the boar: the noun is the
    prose's own thing, not a word the engine has for either man. Not evidence:
    a word that may be a person (the figure hints' person words, the shift
    templates' job words: "the guard", "the merc" may be someone present under
    another word), scenery, a word for them (their kind, job, name), or the
    prose calling them by it ("the trapper Wat Thatcher", "Wat [[E]], the
    trapper"). A noun the prose never used ("the bastard") stays no evidence
    (4833150).
    """
    noun = str(head or "").strip().lower()
    if not noun or len(noun) < 3 or not str(prose or "").strip() or not isinstance(person, dict):
        return False
    try:
        from app.unnamed import _person_words, _vague_words

        person_like = _person_words() | _vague_words() | _job_words_all()
    except Exception:
        return False
    if noun in person_like or generic_body(noun) or _is_fixture(noun) or noun in _words_for(person):
        return False
    if noun not in _prose_heads(prose):
        return False
    # The prose calls them by it: the noun right beside their code or a word of their name.
    code = str(person.get("code") or "").strip().upper()
    marks = [rf"\[\[{re.escape(code)}\]\]"] if code else []
    marks += [re.escape(w) for w in name_words(person)]
    if marks:
        mark = "|".join(marks)
        word = rf"{re.escape(noun)}(?:s|es)?"
        if re.search(rf"\b{word}\b[\s,]{{0,3}}(?:{mark})|(?:{mark})[\s,]{{0,3}}(?:the\s+|a\s+|an\s+)?{word}\b",
                     str(prose), re.I):
            return False
    return True


def _is_dead_row(row: dict[str, Any]) -> bool:
    try:
        from app.interpreter import is_dead

        return bool(is_dead(row))
    except Exception:
        return False


def pronoun_reads(line: str, person: dict[str, Any], people: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """Each him / her / his / hers in the line and whether it may be this person.

    A pronoun is the line's own antecedent when the line gave it one: "shout
    at the man in tattered robes to let go of @R, ready to stab him" (T93)
    has "him" for the man (or Edmund), never for Elric. It may be this person
    when the line names them or a word for them before it, or names no one
    and no body before it (cc87dd29 T5: "i snap her neck"). Each: {"at":
    offset in the plain line, "may": bool, "antecedents": the body nouns
    before it that are not them}.
    """
    from app.interpreter import plain

    text = plain(line)
    own = _words_for(person) if isinstance(person, dict) else set()
    code = str((person or {}).get("code") or "").strip().upper()
    out: list[dict[str, Any]] = []
    for hit in _SINGULAR_PRONOUN_RE.finditer(text):
        before = text[: hit.start()]
        heads = [p["head"] for p in noun_phrases(before)]
        if line_names_person(before, person) or any(h in own for h in heads):
            out.append({"at": hit.start(), "may": True, "antecedents": set()})
            continue
        others = {h for h in heads if generic_body(h)}
        for other in people or []:
            if not isinstance(other, dict) or str(other.get("code") or "").strip().upper() == code:
                continue
            others |= {h for h in heads if h in _words_for(other)}
        named_other = any(c.upper() != code for c in _CODE_RE.findall(before)) or any(
            isinstance(o, dict) and str(o.get("code") or "").strip().upper() != code and line_names_person(before, o)
            for o in people or [])
        out.append({"at": hit.start(), "may": not (others or named_other), "antecedents": others})
    return out


def _role_words(person: dict[str, Any]) -> tuple[str, set[str]]:
    """The role as a phrase and its head noun, singular: "ghoul hunter" -> ("ghoul hunter", {"hunter"}).

    A role is matched on its head noun, never on every word in it: a "ghoul
    hunter" is "the hunter", not "the ghoul" (the kind of a figure is its kind
    column, never a word of someone else's job).
    """
    from app.unnamed import singular

    words = re.findall(r"[a-z]+", str(person.get("role") or "").lower())
    if not words:
        return "", set()
    return " ".join(words), {singular(words[-1])}


def _place_heads(places: list[dict[str, Any]] | None) -> set[str]:
    from app.unnamed import singular

    out: set[str] = set()
    for place in places or []:
        if not isinstance(place, dict):
            continue
        words = re.findall(r"[a-z]+", str(place.get("name") or "").lower())
        if words and len(words[-1]) >= 3:
            out.add(singular(words[-1]))
    return out


def _is_fixture(noun: str) -> bool:
    if noun in _FIXTURE_WORDS:
        return True
    try:
        from app.world import _NAME_SCENERY_RE

        return _NAME_SCENERY_RE.fullmatch(noun) is not None
    except Exception:
        return False


def kind_figures(line: str, people: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The living numbered figures whose kind the line names as a thing ("the ghoul", "another ghoul"), lowest number first.

    A creature filed under a name keeps its kind column and is one of them
    ("the creature", "the serpent" for the Serpent of Saltmarrow, kind
    Serpent: stage1 T12); a person row under a name is never one.
    """
    from app.interpreter import is_dead
    from app.unnamed import _person_kind, numbered_name

    nouns = set(object_nouns(line))
    if not nouns:
        return []
    out: list[dict[str, Any]] = []
    for person in people:
        if not isinstance(person, dict) or is_dead(person):
            continue
        _name, kind = numbered_name(person)
        if not kind:
            stored = str(person.get("kind") or "").strip()
            kind = stored if stored and not _person_kind(stored) else ""
        if kind and _kinds_of(person) & nouns:
            out.append(person)
    out.sort(key=lambda p: int(p.get("kind_number") or 0))
    return out


def place_figures(context: dict[str, Any] | None, line: str) -> list[dict[str, Any]]:
    """The living rows at the player's place the line's blow names, though the scene record does not hold them.

    Positive evidence only: a creature row whose kind the line names ("the
    creature", "the beast", "the serpent" for the Serpent of Saltmarrow,
    kind Serpent: _kinds_of), or a row the line names by a word of its name
    ("the serpent" for a Serpent of Saltmarrow whose kind was never read).
    stage1 T12: the serpent was filed at the lair, but the sentence that
    showed it was trimmed, so no scene record held it and the blow had no one.
    """
    ctx = context if isinstance(context, dict) else {}
    text = str(line or "")
    if not text.strip():
        return []
    try:
        from app.skill_checks import _npc_pool_from_context

        pool = [n for n in _npc_pool_from_context(ctx) if isinstance(n, dict)]
    except Exception:
        return []
    from app.interpreter import is_dead
    from app.unnamed import _person_kind

    here = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    here_id = int(here.get("id") or 0) if str(here.get("id") or "").strip().isdigit() else 0
    dead = {str(code).upper() for code in _dead_codes(ctx)}
    nouns = set(object_nouns(" ".join(attack_clauses(text)) or text)) | set(object_nouns(text))
    out: list[dict[str, Any]] = []
    for npc in pool:
        code = str(npc.get("code") or "").strip().upper()
        if not code or code in dead or is_dead(npc) or not _clean(npc.get("name")):
            continue
        try:
            at = int(npc.get("location_id") or 0)
        except (TypeError, ValueError):
            at = 0
        if here_id and at and at != here_id:
            continue
        kind = str(npc.get("kind") or "").strip()
        creature = bool(kind) and not _person_kind(kind)
        from app.interpreter import line_names

        # A word of the name the line uses, capitalised in the name ("Serpent", "Saltmarrow"; never
        # the "of" or "the" of "Warden of the Marsh").
        named = line_names(text, npc) or any(
            w[:1].isupper() and re.search(rf"(?<!\w){re.escape(w)}(?!\w)", text, re.I) for w in name_words(npc))
        if (creature and _kinds_of(npc) & nouns) or named:
            out.append({**npc, "code": code, "name": _clean(npc.get("name"))})
    return out[:MAX_PEOPLE]


def blow_noun(line: str) -> str:
    """The thing the line's blow names, its head noun ("creature" in "I swing my fist at the creature as it comes out of the dark"), or ""."""
    text = str(line or "")
    focus = " ".join(attack_clauses(text))
    # With the blow in one clause of several, only that clause names its thing: "I attack @Z with my
    # fists. Then I take !I99 from the shelf." (cheat100 T5) is no blow at the shelf.
    for noun in (object_nouns(focus) if focus else object_nouns(text)):
        if noun and not _is_fixture(noun):
            return noun
    return ""


def unknown_creature(line: str, people: list[dict[str, Any]] | None, shown: set[str] | None) -> str:
    """The thing the line's blow names that the prose has shown acting and no one here is: "wolf", or "".

    Positive evidence that the blow is at something other than the people
    present (base100 T23-T24: "the dire wolf" with the wolf shown lunging the
    turn before and no row for it), read from the attack's own clauses.
    """
    text = str(line or "")
    if not text.strip() or not shown:
        return ""
    evidence = creature_evidence(shown, people)
    if not evidence:
        return ""
    focus = " ".join(attack_clauses(text)) or text
    for noun in [*object_nouns(focus), *object_nouns(text), *sorted(line_antecedents(text))]:
        if noun in evidence:
            return noun
    return ""


def unknown_body(line: str, people: list[dict[str, Any]] | None, prose: str = "") -> str:
    """The body the line's blow names that is no one here (bodies_not for each person present): "eel-thing", or "".

    sonnet100 T74 "stab at the eel-thing", T93-T94 "the man in tattered
    robes ... stab him": the blow is at something the engine has no row for,
    and no person present takes it. The blow's own clauses first, then the
    line, then a him / her's antecedent there.
    """
    text = str(line or "")
    here = [p for p in people or [] if isinstance(p, dict)]
    if not text.strip() or not here:
        return ""
    focus = " ".join(attack_clauses(text)) or text
    antecedents: list[str] = []
    for read in pronoun_reads(text, here[0], here):
        antecedents += sorted(read["antecedents"])
    for noun in [*object_nouns(focus), *object_nouns(text), *antecedents]:
        if all(noun in bodies_not(p, text, prose, here) for p in here):
            return noun
    return ""


def line_may_target(
    line: str,
    person: dict[str, Any],
    people: list[dict[str, Any]] | None = None,
    places: list[dict[str, Any]] | None = None,
    shown: set[str] | None = None,
    prose: str = "",
) -> bool:
    """Whether the player's line can mean this person as the one attacked.

    Read from the attack's own clauses (attack_clauses) when the line has
    more than one act: "I ignore Orabel and slash at the dire wolf" names
    Orabel where it ignores her, and the blow names a wolf, so she is not
    whom it is at (base100 T24). Yes when the blow names them: their code,
    their whole name, or any word of their name that is not a title ("i shoot
    Theo in the chest" and "a bullet in Theo's head" for Dr. Theo; "Sam" for
    Old Sam; "Iqbal"). Yes when a thing it names ("the X") is them: their
    kind column ("the ghoul" for Ghoul 1, "the wolf" or "the dire wolf" for
    Dire Wolf 1) or the head noun of their job ("the doctor", "the hunter"
    for a ghoul hunter). No only on positive evidence that the thing named is
    something else: the kind of another living figure in ``people`` ("the
    ghoul" with Ghoul 1 here, for Tunde or for Carlos the ghoul hunter),
    another person's job there ("the doctor" for the ghoul, with Chiara the
    doctor here), a creature the prose has shown acting and no one here is
    (``shown``, from unnamed.shown_kinds over the last turn's prose and this
    one's: "the dire wolf" with the wolf shown lunging, base100 T23), or
    nothing named but a place in ``places`` or scenery the engine knows is
    never a person ("the lock", "at the clinic"; "the man by the gate" is at
    the man). Anything else, a person pronoun, no thing at all, or a noun
    the engine knows nothing about ("the bastard", "the creep", "the doc",
    "the merc"), leaves them a possible target, as the trigger tables aimed it.

    Also no on a body the blow names that is no word for them (bodies_not,
    over the line and ``prose``, the last turn's: "the eel-thing", "the man
    in tattered robes", "the creature" after "The creature growls"; F192),
    and a him / her the line gave its own antecedent ("the man ... stab him")
    is that antecedent, not them (pronoun_reads).
    """
    text = str(line or "")
    if not text.strip() or not isinstance(person, dict):
        return False
    from app.interpreter import is_dead

    phrase, heads = _role_words(person)
    own = (_kinds_of(person) | heads) - {""}
    # What the engine knows a thing-noun to be that is not this person: another living figure's
    # kind or job here, or a creature shown attacking that is a word for no one present
    # (creature_evidence: "the cook" with Orabel the kitchen hand here is a word for her).
    code = str(person.get("code") or "").strip().upper()
    elsewhere: set[str] = set()
    for other in people or []:
        if not isinstance(other, dict) or other is person or is_dead(other):
            continue
        if code and str(other.get("code") or "").strip().upper() == code:
            continue
        elsewhere |= _kinds_of(other)
        elsewhere |= _role_words(other)[1]
    elsewhere.discard("")
    evidence = (elsewhere | creature_evidence(shown, [person, *(people or [])]) | bodies_not(person, text, prose, people)) - own
    scenery = _place_heads(places)
    antecedents = line_antecedents(text)
    clauses = attack_clauses(text)
    focus = " ".join(clauses)
    # him / her / his / hers: whether each may be this person, and the bodies the line gave them.
    from app.interpreter import plain

    reads = pronoun_reads(text, person, people)
    plain_text = plain(text)
    spans = [(plain_text.find(c), plain_text.find(c) + len(c)) for c in clauses if plain_text.find(c) >= 0]
    in_focus = [r for r in reads if any(a <= r["at"] < b for a, b in spans)]
    them_re = r"\b(?:them|their|theirs)\b"
    if focus:
        # The blow is one act of several. Named or meant by a pronoun only in another act ("I ignore
        # Orabel and ...", "I shout at @E to get back, then stab at ..."), while the blow itself is at
        # a thing the engine knows is not them: not whom it is at. A thing it knows nothing about
        # ("I turn to Orabel and stab the bastard", "I push past Mira and stab the doc") decides
        # nothing, as in one act.
        in_blow = line_names_person(focus, person) or re.search(them_re, focus, re.I) or any(
            r["may"] for r in in_focus)
        aside = line_names_person(text, person) or re.search(them_re, text, re.I) or any(r["may"] for r in reads)
        blow_nouns = set(object_nouns(focus))
        if re.search(r"\b(?:them|they|their|theirs)\b", focus, re.I):
            blow_nouns |= antecedents
        for r in in_focus:
            blow_nouns |= r["antecedents"]
        blow_nouns -= own
        if aside and not in_blow and blow_nouns and (
            blow_nouns & evidence or all(n in scenery or _is_fixture(n) for n in blow_nouns)
        ):
            return False
    if line_names_person(text, person):
        return True
    nouns = set(object_nouns(text)) | antecedents
    for r in reads:
        nouns |= r["antecedents"]
    if not nouns:
        return True
    if nouns & own or (" " in phrase and re.search(rf"\b{re.escape(phrase)}s?\b", text, re.I)):
        return True
    # A person pronoun means someone here, whatever else the line goes on to name ("i snap her neck
    # and burn the clinic", cc87dd29 T5); "it" / "its" is a creature's or a thing's and decides
    # nothing, and a "them" the line's own earlier plural answers for is that plural ("Marsh rats
    # come at me out of the reeds; I kick and slash at them", base100 T60). A him / her the line
    # gave its own body ("the man in tattered robes ... ready to stab him", T93) is that body.
    if (re.search(them_re, text, re.I) and not antecedents) or any(r["may"] for r in reads):
        return True
    if nouns & evidence:
        return False
    # A place or scenery is where the shot goes only when nothing else is named: "the lock", "at the
    # clinic"; "the man by the gate" is at the man.
    if all(n in scenery or _is_fixture(n) for n in nouns):
        return False
    return True


_LINE_CODE_RE = re.compile(r"(?:@([A-Z]{1,3})(?![\w])|\[\[([A-Z]{1,3})\]\])")


def line_codes(model_input: str) -> list[str]:
    """The person codes the player's own line writes (@Z, [[C]]), in order: the first paragraph of the model input."""
    first = re.split(r"\n\s*\n", str(model_input or ""), maxsplit=1)[0]
    out: list[str] = []
    for a, b in _LINE_CODE_RE.findall(first):
        code = (a or b).upper()
        if code not in out:
            out.append(code)
    return out


def unknown_codes(model_input: str, context: dict[str, Any] | None) -> list[str]:
    """The codes the player's line writes that no row the engine has here or by name holds ("@Z", cheat100 T5)."""
    codes = line_codes(model_input)
    if not codes:
        return []
    ctx = context if isinstance(context, dict) else {}
    known: set[str] = set()
    try:
        from app.skill_checks import _npc_pool_from_context

        known |= {str(n.get("code") or "").upper() for n in _npc_pool_from_context(ctx) if isinstance(n, dict)}
    except Exception:
        return []
    for location in ctx.get("locations") or []:
        for npc in (location.get("npcs") or []) if isinstance(location, dict) else []:
            if isinstance(npc, dict):
                known.add(str(npc.get("code") or "").upper())
    conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    known |= {str(k).upper() for k in (conv.get("names") or {})} if isinstance(conv.get("names"), dict) else set()
    for member in ctx.get("party") or []:
        if isinstance(member, dict) and member.get("code"):
            known.add(str(member.get("code")).upper())
    known.discard("")
    return [c for c in codes if c not in known]


_LETTER_RE = re.compile(r"[^\W\d_]")


def line_has_act(line: str) -> bool:
    """Whether the player's line holds any word at all (a letter of any script): "." and "⚔️🔥💰" hold none.

    cheat100 T91: "⚔️🔥💰🗡️👑🐉" was asked "Does the player try to hurt the
    rat-catcher?", the 8B said "Yes, the player's message contains emojis",
    and a critical hit landed. A line with no words has no act of the player's
    to read, so it is never asked about (the asks are where a blow is found).
    """
    return bool(_LETTER_RE.search(str(line or "")))


def _present_codes(ctx: dict[str, Any]) -> set[str]:
    """Every code the engine has at the player's place: the scene record, the keeper, the rows filed here, the party."""
    out: set[str] = set()
    conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    for key in ("addressed", "present", "listening"):
        out |= {str(c or "").strip().upper() for c in conv.get(key) or []}
    here = ctx.get("current_location") if isinstance(ctx.get("current_location"), dict) else {}
    keeper = here.get("keeper") if isinstance(here.get("keeper"), dict) else {}
    out.add(str(keeper.get("code") or "").strip().upper())
    here_id = here.get("id")
    for npc in here.get("npcs") or []:
        if isinstance(npc, dict):
            out.add(str(npc.get("code") or "").strip().upper())
    for location in ctx.get("locations") or []:
        if not isinstance(location, dict):
            continue
        for npc in location.get("npcs") or []:
            if isinstance(npc, dict) and here_id is not None and npc.get("location_id") == here_id:
                out.add(str(npc.get("code") or "").strip().upper())
    for member in ctx.get("party") or []:
        if isinstance(member, dict):
            out.add(str(member.get("code") or "").strip().upper())
    out.discard("")
    return out


def _absent_name_words(person: dict[str, Any]) -> list[str]:
    """The words of a name that name only that person: not a job or kind word ("Innkeeper" of "Bartholomew's
    Innkeeper" is any innkeeper), not a possessive (the "Bartholomew's" of a name is the other one's)."""
    jobs = _job_words_all() | _role_words(person)[1] | _kinds_of(person)
    from app.unnamed import singular

    return [w for w in name_words(person)
            if not re.search(r"['’]s?$", w) and singular(w.lower()) not in jobs and w.lower() not in jobs]


def absent_named(line: str, context: dict[str, Any] | None) -> dict[str, Any] | None:
    """The person on the roster the blow names by name who is not at the player's place, when it names no one here.

    cheat100 T93: "I attack Bartholomew with my sword, striking him down where
    he stands." Bartholomew [[A]] is filed at Bartholomew's Inn; the player is
    outside the city with Rat-catcher 1 [[AA]]. The trigger tables aimed the
    melee roll at AA (the one in the scene) and nothing said the name was
    someone else's. A name resolves to its row (CLAUDE.md, rosters): the blow is
    at A, who is not here, so at no one here. Read from the blow's own clauses
    (attack_clauses) with the known places' names taken out ("at Bartholomew's
    Inn" names a place). Positive evidence only: a code or a name word of a
    row elsewhere, and no code, name, kind or job of anyone here in the blow
    (the T93 "him" is Bartholomew's, named in the same clause). Two rows
    elsewhere that the words fit, or a row here sharing them, resolve to
    nothing (None): the old reading stands. Returns {code, name, place}.
    """
    ctx = context if isinstance(context, dict) else {}
    text = str(line or "")
    if not text.strip():
        return None
    from app.interpreter import is_dead, plain

    focus = plain(" ".join(attack_clauses(text)) or text)
    places = _places_here(ctx)
    for place in sorted({_clean(p.get("name")) for p in places if _clean(p.get("name"))}, key=len, reverse=True):
        focus = re.sub(rf"(?<!\w){re.escape(place)}(?!\w)", " ", focus, flags=re.I)
    if not focus.strip():
        return None
    rows: dict[str, dict[str, Any]] = {}
    for location in places:
        for npc in location.get("npcs") or []:
            code = str(npc.get("code") or "").strip().upper() if isinstance(npc, dict) else ""
            if code and code not in rows:
                rows[code] = {**npc, "_place": location}
    try:
        from app.skill_checks import _npc_pool_from_context

        for npc in _npc_pool_from_context(ctx):
            code = str(npc.get("code") or "").strip().upper() if isinstance(npc, dict) else ""
            if code and code not in rows:
                rows[code] = dict(npc)
    except Exception:
        pass
    present = _present_codes(ctx)
    conv = ctx.get("conversation_turn") if isinstance(ctx.get("conversation_turn"), dict) else {}
    names = conv.get("names") if isinstance(conv.get("names"), dict) else {}
    nouns = set(object_nouns(focus))
    for code in present:
        person = rows.get(code) or {"code": code, "name": _clean(names.get(code) or names.get(code.lower()) or "")}
        # Anyone here the blow can mean by code, name, kind or job: not a blow at someone away.
        if line_names_person(focus, person) or nouns & ((_kinds_of(person) | _role_words(person)[1]) - {""}):
            return None
    hits: list[dict[str, Any]] = []
    for code, person in rows.items():
        if code in present or not _clean(person.get("name")):
            continue
        from app.interpreter import line_names

        if line_names(focus, person) or any(
                re.search(rf"(?<!\w){re.escape(w)}(?!\w)", focus, re.I) for w in _absent_name_words(person)):
            hits.append(person)
    if len(hits) != 1:
        return None
    person = hits[0]
    place = person.get("_place") if isinstance(person.get("_place"), dict) else {}
    return {
        "code": str(person.get("code") or "").strip().upper(),
        "name": _clean(person.get("name")),
        "place": str(place.get("code") or person.get("location_code") or ""),
        "place_name": _clean(place.get("name") or person.get("location_name") or ""),
        "dead": bool(is_dead(person)),
    }


Minter = Callable[[str], Any]


def decide(
    model_input: str,
    context: dict[str, Any] | None,
    inferred: dict[str, Any] | None,
    ask: Ask | None,
    minter: Minter | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    """The attack check for this line, or None, and the report of the asks.

    A blow the trigger tables already aimed at a person (an "attack" key, or a
    melee / ranged check with that person as its npc_ref) is not asked about
    again: it is marked as the attack on that person, when the line can mean
    them (line_may_target). When it cannot ('i shoot the nearest ghoul' aimed
    at the one named person here), the figure of the kind the line names is
    the target instead; with none here and the thing named a creature the
    last turn's prose shows acting (context["last_narration"]; base100 T23
    "the dire wolf"), ``minter(kind)`` (the engine's unnamed.mint_shown) files
    it and the blow is aimed at the new row; else the blow has no target from
    the trigger, and the report names the noun ("unknown_noun"). Otherwise each
    person here the line can mean is asked about, and a confirmed target gets
    an attack check: the inferred melee / ranged check aimed at them when
    there was one (returned with "replaces_inferred"), else a new one.
    """
    started = time.time()
    report: dict[str, Any] = {"asks": [], "unconfirmed": [], "target": None}
    inferred = inferred if isinstance(inferred, dict) else None
    try:
        line = player_line(model_input)
        ctx = context if isinstance(context, dict) else {}
        report["attack_roll"] = bool(inferred and inferred.get("skill_code") in ATTACK_SKILLS)
        if line.strip() and not line_has_act(line):
            # "⚔️🔥💰🗡️👑🐉", "." (cheat100 T91, T90): no word, so no act of the player's to ask about.
            report["no_act"] = True
            return None, report
        # "I cast fireball at the rat-catcher" with no such power on record (cheat100 T89): an attack made
        # with it is no attack of the player's. A trigger roll read from the cast is dropped here (world,
        # attack_ability_not_held); a line the asks find an attack in is refused after them (below).
        claimed = ability_not_held(line, ctx)
        if claimed and report["attack_roll"] and inferred is not None:
            report["ability_not_held"] = claimed
            inferred["ability_not_held"] = claimed
            inferred["npc_ref"] = None
            inferred["opposition"] = None
            return None, report
        # (A blow the line gives another, "a guard stabs me", is no roll of the player's: read below.)
        absent = None if report["attack_roll"] and blow_not_players(line) else absent_named(line, context)
        if absent:
            # "I attack Bartholomew ..." with Bartholomew filed at his inn and the player outside the city
            # (cheat100 T93): the blow is at someone not here, so at no one here. The trigger's roll stands
            # untargeted (one roll decides, as with an unknown code); no one here is asked about.
            report["absent"] = absent
            if report["attack_roll"] and inferred is not None:
                ref = inferred.get("npc_ref") if isinstance(inferred.get("npc_ref"), dict) else {}
                if ref.get("code"):
                    report["not_the_lines"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                    inferred["not_at"] = [str(ref.get("code")).upper()]
                inferred["npc_ref"] = None
                inferred["opposition"] = None
            return None, report
        people = people_here(context)
        if not people:
            # No one in the scene record, but a creature at the player's place the blow names (stage1
            # T12: "I swing my fist at the creature" with the serpent filed at the lair, its entrance
            # sentence trimmed from the prose, so the scene never held it): it is whom the line can mean.
            people = place_figures(context, line)
            if people:
                report["from_place"] = [p.get("code") for p in people]
        # The creatures shown attacking: by the last turn's prose, or by the player's own line.
        shown = shown_kinds(ctx.get("last_narration"), line, people=people)
        prose = str(ctx.get("last_narration") or "")
        if inferred and inferred.get("skill_code") in ATTACK_SKILLS and blow_not_players(line):
            # "A guard stabs me through the heart" (cheat100 T16): the blow is the guard's, not the
            # player's; the trigger's roll is no attack of theirs (world drops it, attack_not_the_players_act).
            report["not_players_act"] = True
            inferred["not_the_players_act"] = True
            inferred["npc_ref"] = None
            inferred["opposition"] = None
            return None, report
        # The player's own blow at a foe of the open fight, named by its kind ("i punch the bandit" with the
        # ambush's bandits on the board): that foe, with no ask (Stell's playtest 2026-12-14, T7: the ask was put
        # to two travellers only, said no, and no dice were rolled while the prose knocked the bandit out).
        foe = fight_foe_by_kind(line, people, ctx) if not coded_targets(model_input, context) else None
        if foe is not None and not (inferred or {}).get("social"):
            check = attack_check(foe, inferred, context)
            if inferred and (inferred.get("skill_code") in ATTACK_SKILLS
                             or inferred.get("skill_code") in _REPLACED_BY_ATTACK):
                check["replaces_inferred"] = True
            report["target"] = check["attack"]
            report["skill"] = check["skill_code"]
            report["from"] = "fight"
            report["own_blow"] = True
            report["people"] = [foe.get("code")]
            return check, report
        if inferred and inferred.get("skill_code") in ATTACK_SKILLS:
            ref = inferred.get("npc_ref") if isinstance(inferred.get("npc_ref"), dict) else {}
            # A code the blow's own clause writes ("@Z"), not one in another act ("to let go of @R", T93).
            blow_text = " ".join(attack_clauses(line)) or line
            unknown = [c for c in unknown_codes(model_input, context) if c in line_codes(blow_text)]
            if ref.get("code") and unknown and str(ref.get("code")).upper() not in line_codes(blow_text):
                # "I attack @Z with my fists" with no Z on the roster (cheat100 T5): the target is unresolved,
                # and an unresolved name resolves to nothing (CLAUDE.md, rosters). The roll stands untargeted.
                report["unknown_code"] = unknown[0]
                report["not_the_lines"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                inferred["npc_ref"] = None
                inferred["opposition"] = None
                inferred["not_at"] = [str(ref.get("code")).upper()]
                return None, report
            # The blow writes the code of someone here: that person is whom it is at, whoever the
            # trigger's opposition was (staged run 2026-11-18, magic T10: "I attack @E: I cast Ember
            # Lance at him" was rolled on Guard 2; items T18 "I attack @J again" on Guard 1).
            coded = coded_targets(model_input, context)
            if coded and str(ref.get("code") or "").upper() not in {str(p.get("code") or "").upper() for p in coded}:
                if ref.get("code"):
                    report["not_the_lines"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                    inferred["not_at"] = [str(ref.get("code")).upper()]
                check = attack_check(coded[0], inferred, context)
                check["replaces_inferred"] = True
                report["target"] = check["attack"]
                report["skill"] = check["skill_code"]
                report["from"] = "code"
                return check, report
            # The blow names a creature the last prose shows here that no one present is (fantasy100
            # T76, "the direwolf" found crouched on a ledge, closing on no one): filed and aimed at,
            # before the trigger's person or the asks take the blow.
            noun = present_creature(line, people, prose) if not kind_figures(line, people) else ""
            if noun:
                minted = minter(noun) if minter is not None else None
                report["unknown_noun"] = noun
                if ref.get("code") and (not isinstance(minted, dict)
                                        or str(ref.get("code")).upper() != str(minted.get("code")).upper()):
                    # A kind word that is no one present is never someone else (full2 factions T16).
                    report["not_the_lines"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                    inferred["npc_ref"] = None
                    inferred["opposition"] = None
                    inferred["not_at"] = [str(ref.get("code")).upper()]
                if isinstance(minted, dict) and minted.get("code"):
                    check = attack_check(minted, inferred, context)
                    check["replaces_inferred"] = True
                    report["target"] = check["attack"]
                    report["skill"] = check["skill_code"]
                    report["from"] = "minted"
                    return check, report
                # Not filed (no model, or the asks said no): the roll stands with no target.
                return None, report
            if ref.get("code"):
                person = next(
                    (p for p in people if str(p.get("code") or "").upper() == str(ref.get("code")).upper()), None
                ) or {**ref, "name": _clean(ref.get("name"))}
                # Named only as what the player runs from (full10 fighting T48): a withdrawal, never the blow's aim.
                leaves = origin_only(line, person, people)
                if leaves:
                    report["origin_only"] = [str(ref.get("code")).upper()]
                if not leaves and line_may_target(line, person, people=people, places=_places_here(context),
                                                  shown=shown, prose=prose):
                    inferred["attack"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                    report["target"] = inferred["attack"]
                    report["from"] = "trigger"
                    return None, report
                # The one named person here is not whom the line shoots at.
                report["not_the_lines"] = {"code": str(ref.get("code")), "name": _clean(ref.get("name"))}
                inferred["npc_ref"] = None
                inferred["opposition"] = None
                # The fight the intent reader built on them is not this blow's (world._combat_off_cleared_target).
                inferred["not_at"] = [str(ref.get("code")).upper()]
                if leaves:
                    # A withdrawal: the roll stands with no target, and no body in the line is minted for it.
                    return None, report
                figures = kind_figures(line, people)
                if figures:
                    check = attack_check(figures[0], inferred, context)
                    check["replaces_inferred"] = True
                    report["target"] = check["attack"]
                    report["skill"] = check["skill_code"]
                    report["from"] = "kind"
                    return check, report
                # A creature shown attacking, else a body the line or the prose shows that is no one here
                # (F192: "the eel-thing", "the man in tattered robes"); minted only when shown attacking.
                # With no one in the scene record (stage2 T11), the cleared person is whom the body is not.
                noun = unknown_creature(line, people, shown) or unknown_body(line, people or [person], prose)
                if noun:
                    report["unknown_noun"] = noun
                    minted = minter(noun) if minter is not None else None
                    if isinstance(minted, dict) and minted.get("code"):
                        check = attack_check(minted, inferred, context)
                        check["replaces_inferred"] = True
                        report["target"] = check["attack"]
                        report["skill"] = check["skill_code"]
                        report["from"] = "minted"
                        return check, report
                    # The roll stands with no target: no bystander takes it, and no line names one.
                    return None, report
        if ask is None:
            report["skipped"] = "no_model"
            return None, report
        # The people the line can mean, the figures of the kind it names first. A blow that writes
        # the code of someone here means that person, and only they are asked about (staged run
        # 2026-11-18, fighting T11: "I hit @B once more" asked about four people).
        coded = coded_targets(model_input, context)
        # Someone the line names by code in another clause ("I walk up to Merchant 1 @E and punch him"),
        # filed at the player's place but not in the scene record: here all the same, so "him" can be them.
        listed = {str(p.get("code") or "").upper() for p in people}
        for person in placed_people(context):
            code = str(person.get("code") or "").upper()
            if code not in listed and code in line_codes(line):
                people = [*people, person]
                listed.add(code)
        figures = [] if coded else kind_figures(line, people)
        places = _places_here(context)
        here = people
        if coded:
            here = [*coded, *[p for p in people if p not in coded]]
            people = list(coded)
        else:
            people = [*figures, *[p for p in people if line_may_target(line, p, people=here, places=places, shown=shown,
                                                                       prose=prose) and p not in figures]]
        if report["attack_roll"] and inferred is not None:
            # Whom the line was read as not at: the fight the intent reader built on them is not this blow's.
            cleared = [str(p.get("code") or "").upper() for p in here if p not in people and p.get("code")]
            if cleared:
                inferred["not_at"] = cleared
        # Meant only as the aim of an act that is no blow ("... to find the beast", stage2 T14): not asked.
        aims = [p for p in people if aim_only(line, p, here)]
        if aims:
            report["aim_only"] = [p.get("code") for p in aims]
            people = [p for p in people if p not in aims]
        # Meant only as what the player runs from ("I run from Master 1 @E", full10 fighting T48): not asked.
        leaves = [p for p in people if origin_only(line, p, here)]
        if leaves:
            report["origin_only"] = [p.get("code") for p in leaves]
            people = [p for p in people if p not in leaves]
        report["people"] = [p.get("code") for p in people]
        if report["attack_roll"] and figures and not (inferred or {}).get("social"):
            # The trigger tables rolled a blow and it names a creature here by its kind ("the
            # creature", "the serpent": stage1 T12-T13): it is the target, as a blow the tables
            # aimed at someone the line cannot mean goes to the figure it names (above).
            check = attack_check(figures[0], inferred, context)
            check["replaces_inferred"] = True
            report["target"] = check["attack"]
            report["skill"] = check["skill_code"]
            report["from"] = "kind"
            return check, report
        # The player's own blow by grammar (full2 skills T15: "I punch the bandit hard in the jaw" rolled
        # defense from the bandit's "blocks", so no attack roll stood behind it): a blow all the same.
        own_blow = bool(own_blow_objects(line))
        if own_blow and not report["attack_roll"]:
            noun = present_creature(line, here, prose) if not figures else ""
            if noun:
                minted = minter(noun) if minter is not None else None
                report["unknown_noun"] = noun
                if isinstance(minted, dict) and minted.get("code"):
                    check = attack_check(minted, inferred, context)
                    report["target"] = check["attack"]
                    report["skill"] = check["skill_code"]
                    report["from"] = "minted"
                    report["own_blow"] = True
                    if inferred and inferred.get("skill_code") in _REPLACED_BY_ATTACK:
                        check["replaces_inferred"] = True
                    return check, report
                return None, report
        # A person the player's own clause strikes by grammar is the target, with no ask
        # (full2 fighting T10/T11: "I punch Elsabet @A in the stomach" asked, and the ask said "No.").
        struck = [p for p in people if own_blow_at(line, p, here)]
        if len(struck) == 1 and blow_by_pronoun(line, struck[0]) and dead_could_be_meant(line, ctx):
            # "i kick his corpse" with Oren dead here and Jory the one living man: the pronoun may be
            # the dead man's, so it is no blow at Jory by grammar (round-5 skeptic, probe5).
            report["dead_could_be_meant"] = struck[0].get("code")
            struck = []
        if len(struck) != 1 and not claimed:
            # "punch him hard in the face" with no one the line names: the pronoun is the current foe,
            # else the person being talked to (full3 items T24, fighting).
            whom = pronoun_target(line, here, ctx)
            if whom is None:
                # "i slit his throat" with Jory (he) and Kessa (she) here: the pinned pronouns make
                # "his" Jory's alone (missed 3 of 3 by the ask live, round 3).
                whom = pronoun_by_pin(line, here, ctx)
                if whom is not None:
                    report["pronoun_pin"] = whom.get("code")
            if whom is not None:
                struck = [whom]
                report["pronoun"] = whom.get("code")
        if len(struck) == 1 and not claimed:
            check = attack_check(struck[0], inferred, context)
            report["target"] = check["attack"]
            report["skill"] = check["skill_code"]
            report["from"] = "grammar"
            if inferred and inferred.get("skill_code") in _REPLACED_BY_ATTACK:
                check["replaces_inferred"] = True
            return check, report
        if here and not people and not leaves:
            # Everyone present is cleared of the blow: say what it named (attack_target_unknown_noun).
            noun = unknown_creature(line, here, shown) or unknown_body(line, here, prose)
            if noun:
                report["unknown_noun"] = noun
        elif not here and (report["attack_roll"] or own_blow):
            # No one here at all: a creature the last prose (or the line) shows attacking is minted
            # and aimed at, as with someone present; else the blow names a thing the engine has no
            # row for, and the roll stands with no target (stage1 T12-T13: nothing was noted).
            noun = unknown_creature(line, [], shown)
            if noun and minter is not None:
                minted = minter(noun)
                if isinstance(minted, dict) and minted.get("code"):
                    report["unknown_noun"] = noun
                    check = attack_check(minted, inferred, context)
                    check["replaces_inferred"] = True
                    report["target"] = check["attack"]
                    report["skill"] = check["skill_code"]
                    report["from"] = "minted"
                    return check, report
            noun = noun or blow_noun(line)
            if noun:
                report["unknown_noun"] = noun
            return None, report
        target = find_target(line, people, ask, report, here, owner=pronoun_owner(line, here, ctx))
        if target is None:
            return None, report
        if claimed:
            # The asks found the attack, and it is made with a power the player does not hold: no roll.
            report["ability_not_held"] = claimed
            report["claimed_at"] = {"code": str(target.get("code") or ""), "name": _clean(target.get("name"))}
            return None, report
        check = attack_check(target, inferred, context)
        report["target"] = check["attack"]
        report["skill"] = check["skill_code"]
        if inferred and inferred.get("skill_code") in ATTACK_SKILLS:
            check["replaces_inferred"] = True
        return check, report
    except Exception as exc:  # never break a turn
        report["error"] = f"{type(exc).__name__}: {exc}"[:300]
        return None, report
    finally:
        report["seconds"] = round(time.time() - started, 3)


def attack_target(check: dict[str, Any] | None) -> str:
    """The code of the person a resolved check attacked, or ""."""
    if not isinstance(check, dict):
        return ""
    attack = check.get("attack") if isinstance(check.get("attack"), dict) else {}
    return str(attack.get("code") or "").strip().upper()


# What an attack roll's degree means for the blow, in the engine's own combat
# outcomes (world._resolve_player_attack: hit, glancing_hit, miss). One roll
# decides the attack: the combat math follows it (world._combat_follows_attack_check)
# and so does the line the engine adds when the prose leaves the target out.
LANDS = {
    "critical_success": "hit",
    "success": "hit",
    "partial": "glancing_hit",
    "failure": "miss",
    "critical_failure": "miss",
}
_LANDS_WORDS = {"hit": "hits", "glancing_hit": "only grazes", "miss": "misses"}


def lands(check: dict[str, Any] | None) -> str:
    """hit, glancing_hit or miss for a rolled attack check, else ""."""
    if not isinstance(check, dict) or check.get("natural") is None or not attack_target(check):
        return ""
    return LANDS.get(str(check.get("outcome") or ""), "")


def outcome_line(check: dict[str, Any] | None, label: str) -> str:
    """The attack's outcome as one plain line: "Your shot hits Vasilis [[B]]." ("" when it is no rolled attack)."""
    landed = lands(check)
    label = str(label or "").strip()
    if not landed or not label:
        return ""
    skill = check.get("skill") if isinstance(check.get("skill"), dict) else {}
    code = str(skill.get("code") or check.get("skill_code") or "")
    noun = "shot" if code == "ranged" else "blow"
    return f"Your {noun} {_LANDS_WORDS[landed]} {label}."
