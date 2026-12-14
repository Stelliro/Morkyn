"""
Name registries: large name lists by culture and era, for the people the engine makes.

The engine names everyone it makes from the world seed (Stell, 2026-12-05: "we should write and
download large name registries for different time periods and different themes"). A dense town
tile holds about 2,700 people and a city about 110,000, so the thirty-odd given names per sex in
``app.example_pools._NAMES`` run out. This module holds the larger lists. It is additive: it does
not read or change ``example_pools``. The people the engine makes (app/cast.py) and the census's
newborns (app/census.py) are named from it.

Two kinds of registry:

  * **Lists** for real cultures and periods, one JSON file each in ``app/names/`` (UTF-8, LF,
    sorted, no duplicates). Each file carries its id, the culture keys it serves, the eras it
    fits, given names per sex, family names (or the culture's own rule for the second name), the
    order names are written in, and where the names came from (``source``, ``licence``).
  * **Syllables** for invented settings (fantasy, far future), defined below in
    ``_SYLLABLE_REGISTRIES``: names are built from onset / vowel / ending tables with a seeded
    ``random.Random``, a different sound per culture, so the supply has no practical end.

Second-name rules a list registry can use (``family_rule``):

  * ``family``: a family name from the list.
  * ``patronymic``: the father's given name with the culture's ending (Norse ``-sson`` /
    ``-sdottir``); no family list.
  * ``family_or_patronymic``: either (Arabic: a family name, or ``ibn`` / ``bint`` and the
    father's name).
  * ``none``: a single name.

``feminine`` names how a family name changes for a woman: ``latin`` (Cornelius -> Cornelia),
``east_slavic`` (Petrov -> Petrova, Belsky -> Belskaya), ``polish`` (Nowicki -> Nowicka),
``czech`` (Novak -> Novakova, Novotny -> Novotna) or absent (unchanged).

``order`` is how a full name is written: ``given family``, ``family given`` or, for Rome,
``first family given`` (praenomen, nomen, cognomen; ``first`` lists the praenomina for men).

Everything is deterministic for a seed: draws take a caller's ``random.Random``, and generated
lists are seeded from strings (``random.Random(str)`` hashes with SHA-512, never Python's
``hash()``), so a fresh process gives the same names.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any, Collection, Iterable

NAMES_DIR = Path(__file__).resolve().parent / "names"

SEXES = ("female", "male")

# Era words a registry may list. The repo's own (example_pools.ERAS) are preindustrial,
# industrial, modern, future; the setup presets' ages (world_scale.theme_key) add ancient,
# medieval, post_collapse, far_future, space_opera, timeless, mixed. early_modern is new here.
ERA_WORDS = (
    "ancient", "medieval", "early_modern", "preindustrial", "industrial", "modern",
    "post_collapse", "future", "far_future", "space_opera", "timeless", "mixed",
)

# A caller's era word -> the era keys to look for, best first.
_ERA_ALIASES: dict[str, tuple[str, ...]] = {
    "ancient": ("ancient", "preindustrial"),
    "iron_age": ("ancient", "preindustrial"),
    "bronze_age": ("ancient", "preindustrial"),
    "stone_age": ("ancient", "preindustrial"),
    "classical": ("ancient", "preindustrial"),
    "medieval": ("medieval", "preindustrial"),
    "fantasy": ("medieval", "preindustrial"),
    "dark_fantasy": ("medieval", "preindustrial"),
    "preindustrial": ("preindustrial", "medieval", "early_modern", "ancient"),
    "early_modern": ("early_modern", "preindustrial", "medieval"),
    "renaissance": ("early_modern", "preindustrial", "medieval"),
    "industrial": ("industrial", "early_modern"),
    "early_industrial": ("industrial", "early_modern"),
    "steampunk": ("industrial", "early_modern"),
    "victorian": ("industrial", "early_modern"),
    "modern": ("modern", "industrial"),
    "near_future": ("modern", "future"),
    "post_collapse": ("post_collapse", "modern"),
    "post_apocalyptic": ("post_collapse", "modern"),
    "apocalyptic": ("post_collapse", "modern"),
    "wasteland": ("post_collapse", "modern"),
    "future": ("future", "far_future", "space_opera", "modern"),
    "far_future": ("far_future", "future", "space_opera"),
    "space_opera": ("space_opera", "far_future", "future"),
    "spacefaring": ("far_future", "space_opera", "future"),
    "spacefaring_salvage": ("far_future", "space_opera", "future"),
    "space": ("far_future", "space_opera", "future"),
    "timeless": ("timeless", "medieval", "preindustrial"),
    "mixed": ("mixed", "medieval", "preindustrial"),
}

DEFAULT_REGISTRY = "common_medieval"


def _key(text: Any) -> str:
    return re.sub(r"[\s\-]+", "_", str(text or "").strip().lower())


def era_keys(era: Any) -> tuple[str, ...]:
    """The era keys a caller's era word stands for, best first. () when unknown or empty."""
    key = _key(era)
    if not key:
        return ()
    return _ERA_ALIASES.get(key, (key,) if key in ERA_WORDS else ())


# ---------------------------------------------------------------------------
# Syllable registries (invented settings)
# ---------------------------------------------------------------------------
# Each sound has its own onsets, vowels, middles and endings; female and male names differ by
# ending. Family names join two parts. Generated names are checked against _BLOCKED_SUBSTRINGS
# (words that read badly in English) and _BLOCKED_NAMES (names a model reaches for unprompted, and
# names that belong to well-known fiction), and redrawn on a hit.

_SYLLABLE_REGISTRIES: dict[str, dict[str, Any]] = {
    "fantasy_vale": {
        # Soft and flowing: open syllables, liquids, long vowels.
        "cultures": ["fantasy", "fantasy_vale"],
        "eras": ["medieval", "mixed", "timeless", "preindustrial"],
        "onsets": ["b", "d", "f", "h", "l", "m", "n", "r", "s", "t", "v", "w", "br", "fl", "gl", "sh", "th", "tr"],
        "vowels": ["a", "e", "i", "o", "u", "ae", "ia", "ei", "ou"],
        "middles": ["l", "n", "r", "s", "v", "m", "ll", "nd", "rn", "th", "lv", "sm"],
        "female_endings": ["a", "ine", "elle", "wen", "ys", "ia", "ana", "eth", "ira", "isse"],
        "male_endings": ["an", "or", "el", "ion", "en", "ar", "is", "wyn", "ad", "ric"],
        "family_parts": [["Ash", "Bright", "Dawn", "Elm", "Fair", "Fern", "Glen", "Hollow", "Lark", "Mere",
                          "Moss", "Rill", "Silver", "Sorrel", "Still", "Willow", "Wren", "Yarrow"],
                         ["brook", "dale", "field", "ford", "glade", "hollow", "lea", "mere", "shade", "song",
                          "vale", "well", "wick", "wood"]],
        "syllables": (1, 2),
    },
    "fantasy_stone": {
        # Hard and blunt: stops, closed syllables, back vowels.
        "cultures": ["fantasy_stone"],
        "eras": ["medieval", "mixed", "timeless", "preindustrial"],
        "onsets": ["b", "d", "g", "k", "t", "br", "dr", "gr", "kr", "tr", "st", "h", "m", "n", "v"],
        "vowels": ["a", "o", "u", "e", "au", "oa"],
        "middles": ["g", "d", "k", "rd", "rk", "nd", "ld", "mb", "rg", "st", "kk", "rr"],
        "female_endings": ["a", "ra", "da", "unna", "ild", "ga", "eth", "ika", "ora", "ruun"],
        "male_endings": ["ok", "ur", "in", "ar", "og", "ul", "ak", "orn", "ad", "um"],
        "family_parts": [["Anvil", "Coal", "Copper", "Deep", "Flint", "Granite", "Hammer", "Iron", "Lode",
                          "Marble", "Ore", "Quarry", "Slate", "Stone", "Tin", "Whet"],
                         ["arm", "beard", "delve", "fist", "forge", "grip", "hand", "helm", "jaw", "mantle",
                          "pick", "seam", "shaft", "shield", "vein"]],
        "syllables": (1, 2),
    },
    "fantasy_ember": {
        # Warm and rolling: sibilants, z and q, a-heavy vowels.
        "cultures": ["fantasy_ember"],
        "eras": ["medieval", "mixed", "timeless", "preindustrial", "ancient"],
        "onsets": ["s", "z", "k", "q", "r", "m", "n", "h", "d", "t", "sh", "kh", "y", "j"],
        "vowels": ["a", "aa", "i", "u", "e", "ai", "o"],
        "middles": ["r", "z", "m", "n", "sh", "hr", "nd", "lm", "zr", "ss", "qa", "dh"],
        "female_endings": ["a", "ira", "eh", "ani", "iya", "ara", "una", "ezi", "ala", "ime"],
        "male_endings": ["an", "ir", "ash", "ud", "esh", "am", "uk", "ar", "im", "oz"],
        "family_parts": [["Amber", "Bronze", "Cinder", "Dune", "Ember", "Flame", "Gold", "Kiln", "Mirage",
                          "Saffron", "Salt", "Sand", "Sun", "Tamarind", "Spice"],
                         ["bloom", "crest", "fall", "gate", "glow", "mark", "reach", "rest", "rise", "spring",
                          "step", "tent", "well", "wind"]],
        "syllables": (1, 2),
    },
    "fantasy_frost": {
        # Northern and clipped: consonant clusters, y and j glides.
        "cultures": ["fantasy_frost"],
        "eras": ["medieval", "mixed", "timeless", "preindustrial"],
        "onsets": ["sk", "sv", "h", "j", "k", "v", "f", "t", "st", "hr", "kj", "b", "r", "g", "y"],
        "vowels": ["a", "e", "i", "o", "y", "ei", "au", "ja"],
        "middles": ["rr", "lk", "nn", "ld", "rv", "sk", "tt", "lf", "rn", "gn", "kv", "ng"],
        "female_endings": ["a", "ve", "rid", "lin", "dis", "ja", "una", "ny", "ild", "e"],
        "male_endings": ["ar", "in", "ulf", "ur", "et", "olm", "ir", "ald", "en", "o"],
        "family_parts": [["Birch", "Cold", "Fell", "Floe", "Frost", "Grey", "Hail", "Ice", "North", "Pine",
                          "Rime", "Snow", "Storm", "White", "Winter"],
                         ["barrow", "berg", "brand", "fjell", "gard", "holm", "mark", "moor", "ness", "rock",
                          "stead", "strand", "vik", "wold"]],
        "syllables": (1, 2),
    },
    "future_core": {
        # Sleek and short: clipped syllables, x and z, crisp endings.
        "cultures": ["future", "far_future", "future_core"],
        "eras": ["far_future", "space_opera", "future"],
        "general": True,
        "onsets": ["k", "t", "v", "z", "x", "n", "r", "s", "j", "d", "l", "m", "q", "c"],
        "vowels": ["a", "e", "i", "o", "y", "ae", "io"],
        "middles": ["x", "z", "n", "r", "v", "s", "t", "k", "nd", "rr", "sh", "ll"],
        "female_endings": ["a", "is", "ex", "ia", "ys", "ene", "ix", "ara", "elle", "e"],
        "male_endings": ["ex", "on", "ar", "ik", "us", "an", "or", "en", "ax", "o"],
        "family_parts": [["Arc", "Cal", "Del", "Hal", "Ker", "Lin", "Mar", "Nor", "Or", "Pell", "Quen", "Ros",
                          "Sar", "Tal", "Ven", "Wyr"],
                         ["dane", "ell", "ett", "ex", "ford", "ik", "ing", "ix", "ley", "more", "ner", "ova",
                          "ran", "son", "tor", "vey"]],
        "syllables": (1, 2),
    },
    "future_frontier": {
        # Worn and drawled: borrowed sounds of many languages, run together.
        "cultures": ["future_frontier", "spacer"],
        "eras": ["far_future", "space_opera", "future"],
        "onsets": ["b", "ch", "d", "g", "h", "k", "l", "m", "n", "p", "r", "s", "t", "w", "y"],
        "vowels": ["a", "e", "i", "o", "u", "ai", "ou", "ee"],
        "middles": ["b", "d", "k", "l", "m", "n", "r", "t", "nk", "nt", "lb", "mp"],
        "female_endings": ["a", "ie", "ita", "ay", "elle", "ora", "ina", "e", "ula", "isa"],
        "male_endings": ["o", "ey", "an", "ard", "ik", "on", "us", "ell", "ito", "uk"],
        "family_parts": [["Ama", "Bel", "Cor", "Dag", "Esh", "Fal", "Gor", "Hab", "Ish", "Kal", "Lom", "Mbo",
                          "Nak", "Osk", "Pav", "Ruiz", "Sato", "Tov"],
                         ["adi", "ago", "berg", "dottir", "enko", "ez", "ian", "ishi", "kov", "ley", "mann",
                          "ova", "ski", "son", "uru", "wick"]],
        "syllables": (1, 2),
    },
}

# Substrings that read badly in English, kept out of every generated name.
_BLOCKED_SUBSTRINGS = (
    "anal", "anus", "arse", "ass", "bitch", "boob", "butt", "clit", "cock", "coon", "crap", "cum",
    "cunt", "damn", "dick", "dong", "fag", "fuc", "fuk", "gay", "gook", "hell", "homo", "jap", "jew",
    "jiz", "kike", "kkk", "kunt", "nazi", "negr", "nig", "nip", "paki", "pee", "penis", "piss", "poo",
    "porn", "pube", "puss", "rape", "semen", "sex", "shit", "slut", "spic", "suk", "tit", "turd",
    "twat", "vag", "wank", "whore", "xxx",
    # Other settings' words (tests/test_no_other_games_names_in_shipped_content.py).
    "nuka", "jedi", "sith",
)

# Names a model reaches for unprompted (example_pools leaves them out too), and names that belong
# to well-known fiction. A generated name equal to one of these is redrawn.
_BLOCKED_NAMES = frozenset({
    "aria", "elara", "lyra", "kael", "voss", "thorn", "arwen", "aragorn", "frodo", "gandalf", "legolas",
    "gimli", "elrond", "galadriel", "sauron", "geralt", "ciri", "yennefer", "drizzt", "elminster",
    "raistlin", "elric", "conan", "luke", "leia", "vader", "anakin", "kirk", "spock", "ripley",
    "shepard", "zelda", "ganon", "link", "cloud", "tifa", "aerith", "kratos", "dovah", "aloy",
    "rand", "moiraine", "kvothe", "dune", "atreides", "harkonnen", "khaleesi", "daenerys", "tyrion",
    "arya", "sansa", "bran", "jon", "samwise", "bilbo", "smaug", "morgoth", "melkor", "eowyn",
    "faramir", "boromir", "thranduil", "tauriel", "ellie", "joel", "solid", "snake", "samus",
    # Plain English words a short generated name can land on.
    "bulldog", "buldog", "dune", "dork", "fony", "phony", "chore", "chard", "coldness", "whiteness", "greyness", "dust", "fart", "goon", "gore", "hula", "kale", "mole",
    "mule", "nude", "rash", "rude", "sick", "slug", "stud", "tuna", "vomit", "wart",
})


def _bad(name: str) -> bool:
    low = name.lower().replace(" ", "")
    return low in _BLOCKED_NAMES or any(bit in low for bit in _BLOCKED_SUBSTRINGS)


def _syllable_given(spec: dict[str, Any], rand: random.Random, sex: str) -> str:
    lo, hi = spec["syllables"]
    endings = spec["female_endings"] if sex == "female" else spec["male_endings"]
    for _ in range(64):
        parts = [rand.choice(spec["onsets"]), rand.choice(spec["vowels"])]
        for _extra in range(rand.randint(lo, hi) - 1):
            parts += [rand.choice(spec["middles"]), rand.choice(spec["vowels"])]
        stem = "".join(parts)
        ending = rand.choice(endings)
        # Two vowels meeting at the join read as one sound: drop the stem's last vowel letters.
        if ending[0] in "aeiouy":
            stem = stem.rstrip("aeiouy") or stem
        name = (stem + ending).capitalize()
        low = name.lower()
        if 4 <= len(name) <= 11 and not re.search(r"(.)\1\1|jj|yy|hh|ww|qq|xx|vv|cc|ii|uu|zz", low) and not _bad(name):
            return name
    return ""


def _syllable_family(spec: dict[str, Any], rand: random.Random) -> str:
    first, second = spec["family_parts"]
    for _ in range(64):
        if rand.random() < 0.5:
            a = rand.choice(first)
        else:
            # A made stem in the culture's own sound before the second part (Brel + brook).
            a = (rand.choice(spec["onsets"]) + rand.choice(spec["vowels"]) + rand.choice(spec["middles"])).capitalize()
        b = rand.choice(second)
        if a.lower().endswith(b[0]) and b[0] not in "aeiou":
            continue
        name = a + b
        if not _bad(name):
            return name
    return ""


def _generated_list(reg_id: str, kind: str, count: int, make) -> list[str]:
    rand = random.Random(f"name_registry:{reg_id}:{kind}")
    seen: set[str] = set()
    out: list[str] = []
    for _ in range(count * 40):
        name = make(rand)
        if name and name.lower() not in seen:
            seen.add(name.lower())
            out.append(name)
            if len(out) >= count:
                break
    return sorted(out)


def _syllable_registry(reg_id: str, spec: dict[str, Any]) -> dict[str, Any]:
    reg = {
        "id": reg_id,
        "kind": "syllables",
        "cultures": list(spec["cultures"]),
        "eras": list(spec["eras"]),
        "general": bool(spec.get("general")),
        "order": "given family",
        "family_rule": "family",
        "source": "written for this project (syllable tables in app/name_registry.py)",
        "licence": "part of this project",
        "spec": spec,
        "given": {
            sex: _generated_list(reg_id, f"given:{sex}", 600, lambda r, s=sex: _syllable_given(spec, r, s))
            for sex in SEXES
        },
    }
    reg["family"] = _generated_list(reg_id, "family", 600, lambda r: _syllable_family(spec, r))
    return reg


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

_REGISTRIES: dict[str, dict[str, Any]] | None = None
_FAMILY_CACHE: dict[tuple[str, str], list[str]] = {}


def clear_caches() -> None:
    """Forget every loaded registry (the next call reads the files again)."""
    global _REGISTRIES
    _REGISTRIES = None
    _FAMILY_CACHE.clear()
    _PATRONYMIC_FATHERS.clear()


def _load_file(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    data["kind"] = "list"
    data.setdefault("general", False)
    data.setdefault("family", [])
    data.setdefault("family_rule", "family")
    data.setdefault("order", "given family")
    return data


def _all() -> dict[str, dict[str, Any]]:
    global _REGISTRIES
    if _REGISTRIES is None:
        loaded: dict[str, dict[str, Any]] = {}
        if NAMES_DIR.is_dir():
            for path in sorted(NAMES_DIR.glob("*.json")):
                reg = _load_file(path)
                loaded[reg["id"]] = reg
        for reg_id, spec in _SYLLABLE_REGISTRIES.items():
            loaded[reg_id] = _syllable_registry(reg_id, spec)
        _REGISTRIES = loaded
    return _REGISTRIES


def registries() -> list[dict[str, Any]]:
    """Every registry, list files first (by file name), then the syllable ones."""
    return list(_all().values())


def registry(reg_id: str) -> dict[str, Any] | None:
    return _all().get(str(reg_id or ""))


def registry_for(culture: Any, era: Any = "") -> dict[str, Any]:
    """The registry for a culture and era.

    Culture first: among registries serving the culture, the one fitting the era best (a culture
    named first in a registry's list beats one named later). No registry serves the culture: the
    era decides, general registries (``general``: true) first. Neither: ``common_medieval``.
    """
    regs = registries()
    want = _key(culture)
    eras = era_keys(era)

    def era_rank(reg: dict[str, Any]) -> int:
        for i, key in enumerate(eras):
            if key in reg["eras"]:
                return i
        return len(eras) + 1

    if want:
        serving = [(i, reg) for i, reg in enumerate(regs) if want in reg["cultures"]]
        if serving:
            return min(serving, key=lambda pair: (era_rank(pair[1]), pair[1]["cultures"].index(want), pair[0]))[1]
    if eras:
        fitting = [(i, reg) for i, reg in enumerate(regs) if era_rank(reg) <= len(eras)]
        if fitting:
            return min(fitting, key=lambda pair: (era_rank(pair[1]), not pair[1]["general"], pair[0]))[1]
    return _all().get(DEFAULT_REGISTRY) or regs[0]


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------


def given_names(culture: Any, era: Any = "", sex: str = "") -> list[str]:
    """Given names for a sex ('' or another word: both lists, interleaved)."""
    reg = registry_for(culture, era)
    if sex in SEXES:
        return list(reg["given"][sex])
    out: list[str] = []
    female, male = reg["given"]["female"], reg["given"]["male"]
    for i in range(max(len(female), len(male))):
        if i < len(female):
            out.append(female[i])
        if i < len(male):
            out.append(male[i])
    return out


def _feminine(rule: str, family: str) -> str:
    if rule == "latin":
        return family[:-2] + "a" if family.endswith("us") else family
    if rule == "east_slavic":
        for male, female in (("skiy", "skaya"), ("tskiy", "tskaya"), ("sky", "skaya"), ("tsky", "tskaya"),
                             ("oy", "aya"), ("iy", "aya")):
            if family.endswith(male):
                return family[: -len(male)] + female
        if re.search(r"(ov|ev|yov|in|yn)$", family):
            return family + "a"
        return family
    if rule == "polish":
        for male, female in (("ski", "ska"), ("cki", "cka"), ("dzki", "dzka")):
            if family.endswith(male):
                return family[: -len(male)] + female
        return family
    if rule == "czech":
        if family.endswith("y"):
            return family[:-1] + "a"
        if family.endswith("i"):
            return family
        if re.search(r"[^aeiou]ek$", family):
            return family[:-2] + "kova"
        if re.search(r"[^aeiou]ec$", family):
            return family[:-2] + "cova"
        if family.endswith("a"):
            return family[:-1] + "ova"
        return family + "ova"
    return family


def _patronymics(reg: dict[str, Any], sex: str) -> list[str]:
    pat = reg.get("patronymic") or {}
    form = pat.get(sex if sex in SEXES else "male") or ""
    if not form:
        return []
    out = []
    for father in reg["given"]["male"]:
        stem = father[:-1] if pat.get("drop_final_s") and father.endswith("s") else father
        out.append(form.replace("{father}", father).replace("{stem}", stem))
    return out


def family_names(culture: Any, era: Any = "", sex: str = "male") -> list[str]:
    """Second names for a sex: family names, patronymics or both, by the culture's rule.

    ``sex`` defaults to the male (dictionary) form; 'female' applies the culture's feminine rule.
    Empty for a single-name culture.
    """
    return family_names_in(registry_for(culture, era), sex)


def family_names_in(reg: dict[str, Any], sex: str = "male") -> list[str]:
    """``family_names`` for a registry already chosen."""
    sex = sex if sex in SEXES else "male"
    key = (reg["id"], sex)
    if key not in _FAMILY_CACHE:
        rule = reg.get("family_rule", "family")
        out: list[str] = []
        if rule in ("family", "family_or_patronymic"):
            out += [_feminine(reg.get("feminine", ""), name) if sex == "female" else name for name in reg["family"]]
        if rule in ("patronymic", "family_or_patronymic"):
            out += _patronymics(reg, sex)
        seen: set[str] = set()
        _FAMILY_CACHE[key] = [n for n in out if not (n in seen or seen.add(n))]
    return list(_FAMILY_CACHE[key])


def render(culture: Any, given: str, family: str = "", *, era: Any = "", first: str = "") -> str:
    """A full name written in the culture's order. ``first`` is Rome's praenomen."""
    return render_in(registry_for(culture, era), given, family, first)


def render_in(reg: dict[str, Any], given: str, family: str = "", first: str = "") -> str:
    """A full name written in one registry's order (``render`` for a registry already chosen)."""
    order = reg.get("order", "given family")
    parts = {"given": given or "", "family": family or "", "first": first or ""}
    return " ".join(parts[slot] for slot in order.split() if parts.get(slot))


# ---------------------------------------------------------------------------
# A household's second name, by registry (app/cast.py, app/census.py)
# ---------------------------------------------------------------------------
# A household keeps one *key*: its second name in the male (dictionary) form, the form a son of
# the house carries (Cornelius, Petrov, Nowicki, Ragnarsson, ibn Karim, Fletcher). Each member's
# own form is read from the key by their sex (Cornelia, Petrova, Nowicka, Ragnarsdottir, bint Karim).

_PATRONYMIC_FATHERS: dict[str, dict[str, str]] = {}


def patronymic_in(reg: dict[str, Any], father: str, sex: str = "male") -> str:
    """The second name a child of ``father`` carries in this registry ('' when it has no patronymic)."""
    pat = reg.get("patronymic") or {}
    form = pat.get(sex if sex in SEXES else "male") or ""
    if not form or not father:
        return ""
    stem = father[:-1] if pat.get("drop_final_s") and father.endswith("s") else father
    return form.replace("{father}", father).replace("{stem}", stem)


def person_form(reg: dict[str, Any], key: str, sex: str) -> str:
    """A household key (male form) in the form for a person of ``sex``."""
    if not key or sex != "female":
        return key or ""
    if reg.get("family_rule") in ("patronymic", "family_or_patronymic") and reg.get("patronymic"):
        fathers = _PATRONYMIC_FATHERS.get(reg["id"])
        if fathers is None:
            fathers = {}
            for father in reg["given"]["male"]:
                fathers.setdefault(patronymic_in(reg, father, "male"), father)
            _PATRONYMIC_FATHERS[reg["id"]] = fathers
        if key in fathers:
            return patronymic_in(reg, fathers[key], "female")
    return _feminine(reg.get("feminine", ""), key)


def _patronymic_markers(reg: dict[str, Any]) -> tuple[str, str, str]:
    """The part of a registry's patronymic that marks the sex: ('suffix'|'prefix', male, female) or ('', '', '').

    Norse '{stem}sson' / '{stem}sdottir' share '{stem}s': the marker is 'son' / 'dottir' at the end.
    'ibn {father}' / 'bint {father}' share ' {father}': the marker is 'ibn' / 'bint' at the front.
    """
    pat = reg.get("patronymic") or {}
    male, female = str(pat.get("male") or ""), str(pat.get("female") or "")
    if not male or not female or male == female:
        return "", "", ""
    for slot in ("{stem}", "{father}"):
        if male.startswith(slot) and female.startswith(slot):
            m, f = male[len(slot):], female[len(slot):]
            n = 0
            while n < min(len(m), len(f)) and m[n] == f[n]:
                n += 1
            if m[n:] and f[n:]:
                return "suffix", m[n:], f[n:]
        if male.endswith(slot) and female.endswith(slot):
            m, f = male[: -len(slot)].strip(), female[: -len(slot)].strip()
            if m and f:
                return "prefix", m, f
    return "", "", ""


def second_name_for_sex(reg: dict[str, Any], name: str, sex: str) -> str:
    """
    ``name`` with its second name in the form this registry gives a person of ``sex``.

    The registry's own rules, applied to a name it did not draw (a setup roll by the model):
    a patronymic culture's sex marker ("Sigrunarson" -> "Sigrunardottir" for a woman, Norse
    '-son' / '-dottir'; "ibn" / "bint"), and a family-name culture's feminine rule ("Nowicki"
    -> "Nowicka"). Unchanged when the culture marks no sex or the name already fits.
    """
    name = str(name or "").strip()
    if sex not in SEXES or not name or reg.get("kind") == "syllables":
        return name
    parts = name.split()
    if len(parts) < 2:
        return name
    rule = reg.get("family_rule", "family")
    # Where the second name sits: last in "given family", first in "family given".
    slots = str(reg.get("order") or "given family").split()
    if "family" in slots and len(parts) == len(slots):
        at = slots.index("family")
    else:
        at = 0 if slots[0] == "family" else -1
    if rule in ("patronymic", "family_or_patronymic"):
        where, male, female = _patronymic_markers(reg)
        want, other = (female, male) if sex == "female" else (male, female)
        if where == "suffix":
            last = parts[at]
            if last.lower().endswith(other.lower()) and not last.lower().endswith(want.lower()) \
                    and len(last) > len(other) + 1:
                parts[at] = last[: -len(other)] + want
                return " ".join(parts)
        elif where == "prefix":
            for i, word in enumerate(parts[1:-1], start=1):
                if word.lower() == other.lower():
                    parts[i] = want if word[:1].islower() else want[:1].upper() + want[1:]
                    return " ".join(parts)
    if rule in ("family", "family_or_patronymic") and sex == "female" and reg.get("feminine"):
        parts[at] = _feminine(str(reg.get("feminine") or ""), parts[at])
        return " ".join(parts)
    return name


def _is_used(name: str, used: Collection[str]) -> bool:
    return name in used or name.lower() in used


def draw_full_name(
    rand: random.Random,
    culture: Any,
    era: Any,
    sex: str,
    used: Collection[str] = (),
    family: str | None = None,
) -> str:
    """A full name not in ``used`` (checked as written and lower-cased), from the culture's registry.

    ``sex`` 'female' or 'male'; anything else is rolled. ``family`` keeps a household's second
    name (given in the male form; the feminine rule is applied for a woman). Deterministic for the
    state of ``rand``. Returns '' only when every combination is taken. ``used`` is not changed.
    """
    return draw_full_name_in(rand, registry_for(culture, era), sex, used, family)


def draw_full_name_in(
    rand: random.Random,
    reg: dict[str, Any],
    sex: str,
    used: Collection[str] = (),
    family: str | None = None,
) -> str:
    """``draw_full_name`` for a registry already chosen (an outsider named from the registry of the town's people:
    app/census_play.py)."""
    if sex not in SEXES:
        sex = SEXES[rand.randrange(2)]
    if reg["kind"] == "syllables":
        return _draw_syllables(reg, rand, sex, used, family)
    givens = reg["given"][sex]
    first_pool = (reg.get("first") or {}).get(sex) or []
    if family is not None:
        fam = _feminine(reg.get("feminine", ""), family) if sex == "female" else family
        families = [fam]
    else:
        families = family_names_in(reg, sex) or [""]

    def make(gi: int, fi: int, pi: int) -> str:
        first = first_pool[pi % len(first_pool)] if first_pool else ""
        return render_in(reg, givens[gi], families[fi], first=first)

    for _ in range(64):
        name = make(rand.randrange(len(givens)), rand.randrange(len(families)),
                    rand.randrange(len(first_pool)) if first_pool else 0)
        if not _is_used(name, used):
            return name
    # A full scan from a seeded start.
    g0, f0 = rand.randrange(len(givens)), rand.randrange(len(families))
    p0 = rand.randrange(len(first_pool)) if first_pool else 0
    for pj in range(max(1, len(first_pool))):
        for fj in range(len(families)):
            for gj in range(len(givens)):
                name = make((g0 + gj) % len(givens), (f0 + fj) % len(families), p0 + pj)
                if not _is_used(name, used):
                    return name
    return ""


def _draw_syllables(reg: dict[str, Any], rand: random.Random, sex: str, used: Collection[str],
                    family: str | None) -> str:
    spec = reg["spec"]
    for _ in range(512):
        given = _syllable_given(spec, rand, sex)
        fam = family if family is not None else _syllable_family(spec, rand)
        if not given:
            continue
        name = f"{given} {fam}".strip()
        if not _is_used(name, used):
            return name
    return ""


def all_name_parts() -> Iterable[str]:
    """Every listed given and family name in every registry (for checks)."""
    for reg in registries():
        for sex in SEXES:
            yield from reg["given"][sex]
        yield from reg["family"]
        for names in (reg.get("first") or {}).values():
            yield from names
