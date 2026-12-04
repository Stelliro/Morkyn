"""
The cast of a town cell: people made by the engine before the game (docs/PremadePeople.md, slice A).

Stell (2026-12-05): "should we make all npcs before the game starts? that way
its literally impossible for the llm to change someones gender because the llm
can never create an npc". A person is a pure function of the campaign seed and
the plot they belong to, the way plots are (app/town_grid.py), so they exist
from the first turn without a row.

What one town cell holds:

  * every workplace plot (shop, service, temple, office, barracks, gate) gets
    its keeper and staff, 1 to 4 people by kind. The keeper's trade is
    ``venues.keeper_role_for_kind`` for the plot's venue kind, so it agrees with
    the venue rules the engine already runs; kinds that table has no word for
    (bar, guardhouse, office, ...) take one from ``_KEEPER_FALLBACK`` here.
    A staff trade is only kept when it reads back to the same venue kind (or to
    none), so a cook is never filed at an inn and read as a diner's;
  * every house plot gets a household of 1 to 4. Staff lodge in the nearest
    house of the cell that still has room (a house never holds more than 4);
    with none free they live above the shop. Keepers live above their shop.

Names come from the name registries (app/name_registry.py, app/names/), by the
world's culture and era, unique within the cell (``naming_plan`` below says which
registry a cell draws from). Trades are era-fitted the same way the plots are: a
modern town has no smithy plot, so it has no smith.

One family, by the registry's second-name rule. Every person carries ``family``
(their own second name, as written in their name) and ``family_key`` (the
household's second name in its male, dictionary form: the form a son of the house
carries). Household members share ``family_key``, so "who is related" is a plain
equality; ``family`` may differ by sex or by line:

  * a family name (English, modern, post-collapse, Chinese, Japanese, Persian, the
    invented settings): everyone in the house carries the same name;
  * a family name that changes for a woman (Roman, East Slavic, Polish): the key is
    the man's form (Cornelius, Petrov, Nowicki); a wife and daughter carry the
    woman's form (Cornelia, Petrova, Nowicka). A Roman man also has a praenomen
    (Lucius Cornelius Rufus; ``given`` holds the cognomen);
  * a patronymic (Norse): the key is the father's line, the name the house's sons
    carry (Ragnarsson); a daughter is Ragnarsdottir. The father is the head when he
    is a man, else a male partner, else a father drawn from the seed (dead or gone).
    The head and the partner carry their own fathers' names, so their ``family``
    differs from the key;
  * a family name or ibn / bint (Arabic): the head's own second name decides. A
    family name: the house shares it as above. ``ibn`` / ``bint``: the house follows
    the patronymic rule (key ``ibn Karim``, a daughter ``bint Karim``).

Staff and keepers are not of a household: their key is their own name's male form.
``name_registry`` holds the registry id, so a newborn (app/census.py) is named
from the same list and by the same rule.

Pure and unwired: no database, no prompt text. ``identity_fields()`` names the
fields the later writer locks.
"""
from __future__ import annotations

import random
import threading
import zlib
from collections import OrderedDict
from typing import Any, Iterable

from app import example_pools, venues
from app import name_registry as nr
from app import town_grid as tg
from app.rng import seed_from

CAST_VERSION = 1
CAST_LRU_SIZE = 9

# Fields written once by the engine and never changed by an op or the prose (PremadePeople.md 4.2).
IDENTITY_FIELDS: tuple[str, ...] = ("name", "sex", "pronouns", "trade", "workplace", "home")

# The pronoun key npcs.pronouns stores ("he" / "she"; app/world.py PRONOUN_SETS).
PRONOUNS_FOR_SEX = {"female": "she", "male": "he"}

AGE_BANDS: tuple[str, ...] = ("child", "young", "adult", "older")

HOUSEHOLD_MAX = 4
# Household sizes 1..4, weighted toward two and three.
_HOUSEHOLD_WEIGHTS: tuple[tuple[int, int], ...] = ((1, 20), (2, 35), (3, 27), (4, 18))

# Plot kinds whose people work there. A shop or service plot is read by its venue kind.
WORKPLACE_PLOT_KINDS = frozenset({"shop", "service", "temple", "office", "barracks", "gate"})
HOUSE_PLOT_KINDS = frozenset({"house"})

# Trades for the kinds venues._ROLE_KINDS has no word for. Plot kinds without a
# venue kind (office, barracks, gate) are keyed by the plot kind.
_KEEPER_FALLBACK: dict[str, str] = {
    "bar": "bartender",
    "guardhouse": "guard",
    "barracks": "soldier",
    "gate": "gatekeeper",
    "office": "clerk",
    "guild_hall": "guild steward",
    "market_hall": "market warden",
    "bathhouse": "bath attendant",
    "counting_house": "moneylender",
    "shrine": "shrine keeper",
}

# How many people work a plot, keeper included: (fewest, most).
_CREW: dict[str, tuple[int, int]] = {
    "inn": (2, 4), "tavern": (2, 4), "bar": (2, 4), "diner": (2, 4), "temple": (2, 4),
    "guardhouse": (2, 4), "barracks": (3, 4), "clinic": (2, 4), "market_hall": (2, 4),
    "bathhouse": (2, 3), "guild_hall": (1, 3), "office": (1, 3), "gate": (1, 2),
    "shrine": (1, 1), "well": (0, 0),
}
_CREW_DEFAULT = (1, 3)

# Staff trades by kind, tried in order of the seeded draw. A trade that reads
# back (venues.workplace_kinds_for_role) to another venue kind is dropped.
_STAFF_ROLES: dict[str, tuple[str, ...]] = {
    "inn": ("innkeep", "porter", "cook", "server", "stablehand"),
    "tavern": ("barkeep", "brewer", "server"),
    "bar": ("bartender", "server", "bouncer"),
    "diner": ("cook", "server", "dishwasher"),
    "smithy": ("apprentice smith", "striker"),
    "bakery": ("apprentice baker", "oven hand"),
    "butcher": ("apprentice butcher", "carter"),
    "general_store": ("shop assistant", "porter"),
    "tailor": ("apprentice tailor", "dressmaker"),
    "tanner": ("apprentice tanner", "leatherworker"),
    "carpenter": ("joiner", "apprentice carpenter"),
    "temple": ("acolyte", "priest"),
    "guardhouse": ("guard",),
    "barracks": ("soldier",),
    "gate": ("guard",),
    "office": ("clerk",),
    "clinic": ("nurse", "doctor", "medic"),
    "garage": ("mechanic", "apprentice mechanic"),
    "apothecary": ("herbalist", "apprentice apothecary"),
    "pharmacy": ("pharmacist", "shop assistant"),
    "stable": ("stablehand", "groom"),
    "mill": ("apprentice miller", "carter"),
    "market_hall": ("market porter", "stallholder"),
    "bathhouse": ("bath attendant",),
    "guild_hall": ("guild clerk",),
    "library": ("archivist", "apprentice librarian"),
    "scribe": ("scrivener", "apprentice scribe"),
    "jeweller": ("apprentice jeweller", "goldsmith"),
    "armorer": ("apprentice armorer",),
    "alchemist": ("apprentice alchemist",),
    "counting_house": ("clerk", "tally keeper"),
    "salvage_yard": ("scrapper", "salvager"),
    "laundromat": ("attendant",),
}

# Trades with a man's and a woman's word: the word follows the person's sex.
_SEX_PAIRS: tuple[tuple[str, str], ...] = (
    ("priest", "priestess"), ("launderer", "laundress"), ("waiter", "waitress"), ("watchman", "watchwoman"),
    ("fisherman", "fisherwoman"), ("repairman", "repairwoman"), ("postman", "postwoman"),
    ("cabman", "cabwoman"), ("brakeman", "brakewoman"),
)
_FOR_FEMALE = {m: f for m, f in _SEX_PAIRS}
_FOR_MALE = {f: m for m, f in _SEX_PAIRS}
# Words that name one sex and have no pair here: a trade holding one is only given to that sex.
_FEMALE_ONLY_WORDS = frozenset({
    "midwife", "seamstress", "chambermaid", "milkmaid", "alewife", "fishwife", "washerwoman", "hostess",
    "governess", "abbess", "matron", "nun",
})
_MALE_ONLY_WORDS = frozenset({"potboy", "monk", "abbot", "doorman", "drayman", "foreman"})
_NOT_SEXED = frozenset({"human", "shaman", "talisman", "caiman"})

# A few plain words for how a person comes across. Seeded, never shown as a
# rule; the facade traits of todo p12 are not built here.
_TRAIT_WORDS: tuple[str, ...] = (
    "patient", "gruff", "cheerful", "wary", "talkative", "quiet", "proud", "kindly", "shrewd", "stubborn",
    "nervous", "curious", "blunt", "gentle", "careful", "restless", "devout", "sharp-tongued", "generous",
    "tight-fisted", "honest", "sly", "tired", "warm", "short-tempered", "easygoing", "superstitious",
    "practical", "dreamy", "orderly", "gossipy", "reserved", "brave", "timid", "hard-working", "lazy",
    "polite", "rough-mannered", "forgetful", "watchful",
)

# Seed tags (stable strings: changing one changes every person).
_TAG_ID = "cast_id"
_TAG_ROLL = "cast_roll"
_TAG_NAME = "cast_name"
_TAG_PEOPLE = "cast_people"
_TAG_FATHER = "cast_father"


def identity_fields() -> tuple[str, ...]:
    """The person fields the engine writes once and nothing changes afterwards."""
    return IDENTITY_FIELDS


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------


class _LRU:
    def __init__(self, size: int) -> None:
        self.size = size
        self._data: OrderedDict = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key):
        with self._lock:
            if key not in self._data:
                return None
            self._data.move_to_end(key)
            return self._data[key]

    def put(self, key, value) -> None:
        with self._lock:
            self._data[key] = value
            self._data.move_to_end(key)
            while len(self._data) > self.size:
                self._data.popitem(last=False)

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


_CAST_CACHE = _LRU(CAST_LRU_SIZE)
_ROLE_CHECK: dict[tuple[str, str, str], bool] = {}


def clear_caches() -> None:
    _CAST_CACHE.clear()
    _ROLE_CHECK.clear()
    _KEYS.clear()
    _FALLBACKS[0] = 0


# ---------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------


def _reads_as(role: str, kind: str, era: str) -> bool:
    """Does this trade read back to this venue kind, or to no venue at all?"""
    key = (role, kind, era)
    found = _ROLE_CHECK.get(key)
    if found is None:
        kinds = venues.workplace_kinds_for_role(role, era)
        found = _ROLE_CHECK[key] = (not kinds) or (kind in kinds)
    return found


def _words(trade: str) -> list[str]:
    return [w for w in str(trade or "").lower().replace("-", " ").split() if w]


def trade_for_sex(trade: str, sex: str) -> str:
    """The trade in this person's own word ("priest" -> "priestess"), or "" when it names the other sex only."""
    words = _words(trade)
    if not words:
        return trade
    swap = _FOR_FEMALE if sex == "female" else _FOR_MALE
    if any(w in swap for w in words):
        return " ".join(swap.get(w, w) for w in words)
    other = _MALE_ONLY_WORDS if sex == "female" else _FEMALE_ONLY_WORDS
    if any(w in other for w in words):
        return ""
    if sex == "female" and any(w.endswith("man") and not w.endswith("woman") and len(w) > 4
                               and w not in _NOT_SEXED for w in words):
        return ""
    if sex == "male" and any(w.endswith("woman") for w in words):
        return ""
    return trade


def workplace_kind(plot: dict[str, Any]) -> str:
    """The kind a plot's crew is chosen by: its venue kind, or the plot kind (office, barracks, gate)."""
    vk = str(plot.get("vk") or "")
    if vk:
        return vk
    k = str(plot.get("k") or "")
    return k if k in WORKPLACE_PLOT_KINDS else ""


def keeper_trade(kind: str, era: str = "") -> str:
    """The keeper's trade for a workplace kind: venues' own word first, then this module's."""
    role = venues.keeper_role_for_kind(kind) if kind in venues.VENUE_KINDS else ""
    if role:
        return role
    role = _KEEPER_FALLBACK.get(kind, "")
    return role if role and _reads_as(role, kind, era) else ""


def staff_trades(kind: str, era: str = "") -> list[str]:
    """Staff trades for a kind that read back to the same kind (or none) in this era."""
    keeper = keeper_trade(kind, era)
    rows = list(_STAFF_ROLES.get(kind, ()))
    if not rows and keeper:
        rows = [f"apprentice {keeper}", "assistant"]
    out = [role for role in rows if _reads_as(role, kind, era)]
    return out or ([keeper] if keeper else [])


def crew_range(kind: str) -> tuple[int, int]:
    return _CREW.get(kind, _CREW_DEFAULT)


def _household_trades(ctx: dict[str, Any]) -> list[str]:
    """Jobs a householder may hold: the world's role pool, minus any that names a shop of its own."""
    try:
        pool = example_pools._pool("npc_role", ctx)
    except Exception:
        pool = []
    era = str(ctx.get("era") or "")
    return [role for role in pool if not venues.workplace_kinds_for_role(role, era)]


# ---------------------------------------------------------------------------
# Names
# ---------------------------------------------------------------------------
# Which registry a cell's people are named from (naming_plan):
#
#   1. The era the names follow: the world's tier (example_pools.ERAS, from the
#      setup), refined by the map's theme when the two agree (a preindustrial world
#      on a medieval / ancient / timeless / mixed map, an industrial one on an
#      industrial map, a future one on a far-future / space-opera map, a modern one
#      on a post-collapse map). A setting word from the setup's world style
#      (``naming_setting``: far future, post-collapse) comes first.
#   2. The base registry: a named culture (example_pools.detect_culture: norse,
#      latin, slavic, arabic, japanese, chinese) picks its own
#      (name_registry.registry_for); the plain ones (common, modern) go by the era
#      (_GENERIC_REGISTRY).
#   3. The peoples: when the world map has a people profile (world_scale), the
#      cell's leaning (people_leaning at the cell) is its main people at the
#      profile's majority share; the profile's other peoples share the rest. In a
#      preindustrial world elves, dwarves, orcs, scaled, deep and dark peoples get
#      the invented fantasy sounds (_PEOPLE_REGISTRY_OLD); in a future one spacers
#      get the frontier sound. Humans and smallfolk keep the base registry. Each
#      household (and each worker) rolls its people from these shares.

GENERIC_CULTURES = frozenset({"", "common", "modern"})

# Map theme (world_scale.theme_key) -> the era tier it belongs to.
_THEME_TIER: dict[str, str] = {
    "medieval": "preindustrial", "ancient": "preindustrial", "timeless": "preindustrial",
    "mixed": "preindustrial", "industrial": "industrial", "post_collapse": "modern",
    "far_future": "future", "space_opera": "future",
}

# A plain culture's registry by the names' era.
_GENERIC_REGISTRY: dict[str, str] = {
    "preindustrial": "common_medieval", "medieval": "common_medieval", "ancient": "common_medieval",
    "timeless": "common_medieval", "mixed": "common_medieval", "early_modern": "english_early_modern",
    "industrial": "english_industrial", "modern": "modern_census", "post_collapse": "post_collapse",
    "future": "future_core", "far_future": "future_core", "space_opera": "future_core",
}

# World-scale people kinds (world_scale._KINDS) -> registry, by era tier. Absent: the base.
_PEOPLE_REGISTRY_OLD: dict[str, str] = {
    "elven": "fantasy_vale", "dwarven": "fantasy_stone", "orcish": "fantasy_ember", "scaled": "fantasy_ember",
    "deep": "fantasy_frost", "darkling": "fantasy_frost",
}
_PEOPLE_REGISTRY_FUTURE: dict[str, str] = {"spacer": "future_frontier"}

# Setting words in the setup's world style, first match wins.
_SETTING_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("far_future", ("space frontier", "spacefaring", "starship", "interstellar", "space opera", "space station",
                    "far future", "far-future")),
    ("post_collapse", ("post-collapse", "post collapse", "postcollapse", "post-apocalyptic", "post apocalyptic",
                       "postapocalyptic", "wasteland")),
)


def naming_setting(options: dict[str, Any] | None) -> str:
    """A setting word the setup's world style gives the names ('far_future', 'post_collapse' or '')."""
    opts = options if isinstance(options, dict) else {}
    blob = " ".join(str(opts.get(key) or "") for key in ("world_style", "custom_style")).lower()
    for word, hints in _SETTING_WORDS:
        if any(hint in blob for hint in hints):
            return word
    return ""


def name_era(era: str, theme: str = "", setting: str = "") -> str:
    """The era word the names follow (see the comment above).

    A post-collapse setting in a preindustrial world (a fallen kingdom) keeps the
    preindustrial names; the post-collapse list is of modern names worn down.
    """
    tier = era if era in example_pools.ERAS else "preindustrial"
    if setting and not (setting == "post_collapse" and tier == "preindustrial"):
        return str(setting)
    theme = str(theme or "")
    return theme if _THEME_TIER.get(theme) == tier else tier


def base_registry(culture: str, era_word: str) -> str:
    """The registry id for a culture and a names' era word. A registry id names itself."""
    culture = str(culture or "")
    if culture not in GENERIC_CULTURES and nr.registry(culture):
        return culture
    if culture not in GENERIC_CULTURES:
        return nr.registry_for(culture, era_word)["id"]
    reg_id = _GENERIC_REGISTRY.get(era_word, "")
    if reg_id and nr.registry(reg_id):
        return reg_id
    return nr.registry_for("", era_word)["id"]


def _people_profile(world: dict[str, Any]) -> dict[str, Any]:
    profile = world.get("people_profile")
    if isinstance(profile, dict) and profile.get("majority"):
        return profile
    try:
        from app.world_scale import people_profile_for

        return people_profile_for(str(world.get("preset_id") or ""))
    except Exception:
        return {}


def _leaning_kind(world: dict[str, Any], cell: dict[str, Any]) -> str:
    """The world-scale people kind id leaning at this cell ('' when none)."""
    try:
        from app import world_scale

        leaning = world_scale.people_leaning(world, int(cell.get("x") or 0), int(cell.get("y") or 0))
        word = str(leaning.get("kind") or "")
        for kind_id, spec in world_scale._KINDS.items():
            if spec.get("leaning") == word:
                return kind_id
    except Exception:
        pass
    return ""


def naming_plan(world: dict[str, Any], cell: dict[str, Any], era: str, culture: str = "common",
                setting: str = "") -> list[tuple[str, float]]:
    """(registry id, share) for a cell's people, shares summing to 1, in registry-id order."""
    era_word = name_era(era, str(world.get("theme") or ""), setting)
    base = base_registry(culture, era_word)
    profile = _people_profile(world)
    if not profile:
        return [(base, 1.0)]
    tier = _THEME_TIER.get(era_word, era_word)
    table = _PEOPLE_REGISTRY_OLD if tier == "preindustrial" else (
        _PEOPLE_REGISTRY_FUTURE if tier == "future" else {})
    majority = [str(k) for k in profile.get("majority") or []]
    minority = [str(k) for k in profile.get("minority") or []]
    kind = _leaning_kind(world, cell)
    main = [kind] if kind else majority
    others = [k for k in majority + minority if k not in main]
    share = float(profile.get("majority_share") or 0.75) if others else 1.0
    shares: dict[str, float] = {}
    for kinds, weight in ((main, share), (others, 1.0 - share)):
        for k in kinds:
            reg_id = table.get(k, base)
            reg_id = reg_id if nr.registry(reg_id) else base
            shares[reg_id] = shares.get(reg_id, 0.0) + weight / len(kinds)
    return sorted((r, round(w, 6)) for r, w in shares.items() if w > 0)


def _pick_registry(plan: list[tuple[str, float]], rng: random.Random) -> str:
    if len(plan) == 1:
        return plan[0][0]
    return _weighted(rng, plan)


# A registry's second names in the male (key) form: its family names and/or the
# patronymics of its men's names, by its rule.
_KEYS: dict[str, tuple[list[str], frozenset]] = {}
_FALLBACKS = [0]


def name_fallbacks() -> int:
    """How many people since clear_caches() got a fallback form (of <street>, the Younger, a number)."""
    return _FALLBACKS[0]


def _keys(reg: dict[str, Any]) -> tuple[list[str], frozenset]:
    """(every key, the family-name keys) for a registry."""
    found = _KEYS.get(reg["id"])
    if found is None:
        rule = reg.get("family_rule", "family")
        families = list(reg.get("family") or []) if rule in ("family", "family_or_patronymic") else []
        keys = list(families)
        if rule in ("patronymic", "family_or_patronymic"):
            seen = set(keys)
            for father in reg["given"]["male"]:
                key = nr.patronymic_in(reg, father, "male")
                if key and key not in seen:
                    seen.add(key)
                    keys.append(key)
        found = _KEYS[reg["id"]] = (keys, frozenset(families))
    return found


def follows_father(reg: dict[str, Any], head_key: str) -> bool:
    """Does a household whose head carries ``head_key`` name its children by their father?"""
    rule = reg.get("family_rule", "family")
    if rule == "patronymic":
        return True
    return rule == "family_or_patronymic" and head_key not in _keys(reg)[1]


class _Names:
    """Unique full names within one cell, from the name registries."""

    def __init__(self) -> None:
        self.used: set[str] = set()
        self.fallbacks = 0

    def _free(self, name: str) -> bool:
        return name.lower() not in self.used

    def _take(self, name: str) -> str:
        self.used.add(name.lower())
        return name

    def draw(self, rng: random.Random, reg: dict[str, Any], sex: str, key: str | None,
             byname: str) -> tuple[str, str, str, str]:
        """(full name, given name, own second name, key). ``key`` given: keep that household line."""
        givens = reg["given"][sex]
        keys = _keys(reg)[0] if key is None else [key]
        keys = keys or [""]
        firsts = list((reg.get("first") or {}).get(sex) or [])

        def make(gi: int, ki: int, pi: int) -> tuple[str, str, str, str]:
            k = keys[ki % len(keys)]
            own = nr.person_form(reg, k, sex)
            first = firsts[pi % len(firsts)] if firsts else ""
            return nr.render_in(reg, givens[gi % len(givens)], own, first), givens[gi % len(givens)], own, k

        for _attempt in range(16):
            got = make(rng.randrange(len(givens)), rng.randrange(len(keys)) if len(keys) > 1 else 0,
                       rng.randrange(len(firsts)) if firsts else 0)
            if self._free(got[0]):
                self._take(got[0])
                return got
        # A full scan from a seeded start: every given (and praenomen, and for a new line every key).
        g0 = rng.randrange(len(givens))
        k0 = rng.randrange(len(keys))
        p0 = rng.randrange(len(firsts)) if firsts else 0
        for kj in range(len(keys)):
            for pj in range(max(1, len(firsts))):
                for gj in range(len(givens)):
                    got = make(g0 + gj, k0 + kj, p0 + pj)
                    if self._free(got[0]):
                        self._take(got[0])
                        return got
        # The registry is spent in this cell: tell them apart by their street (a last resort).
        self.fallbacks += 1
        base, given, own, k = make(g0, k0, p0)
        for suffix in ((f" of {byname}",) if byname else ()) + (" the Younger", " the Elder"):
            if self._free(base + suffix):
                return self._take(base + suffix), given, own, k
        n = 2
        while not self._free(f"{base} {n}"):
            n += 1
        return self._take(f"{base} {n}"), given, own, k


# ---------------------------------------------------------------------------
# Generation
# ---------------------------------------------------------------------------


def _weighted(rng: random.Random, rows: Iterable[tuple[Any, int]]) -> Any:
    rows = list(rows)
    total = sum(w for _v, w in rows)
    pick = rng.random() * total
    for value, weight in rows:
        pick -= weight
        if pick < 0:
            return value
    return rows[-1][0]


def _centre(plot: dict[str, Any]) -> tuple[float, float]:
    r = plot.get("r") or [0, 0, 1, 1]
    return r[0] + (r[2] - 1) / 2, r[1] + (r[3] - 1) / 2


def _street_of(plot: dict[str, Any], town: dict[str, Any]) -> str:
    seg_id = plot.get("seg")
    segs = town.get("segments") or []
    streets = town.get("streets") or []
    if seg_id is None or not (0 <= int(seg_id) < len(segs)):
        return ""
    name_id = segs[int(seg_id)].get("name_id")
    if name_id is None or not (0 <= int(name_id) < len(streets)):
        return ""
    return str(streets[int(name_id)])


def _plot_signature(town: dict[str, Any]) -> int:
    parts = "|".join(f"{p.get('n')}:{p.get('k')}:{p.get('vk') or ''}" for p in town.get("plots") or [])
    return zlib.crc32(parts.encode("utf-8"))


def cast_for_cell(
    world: dict[str, Any],
    city: dict[str, Any],
    cell: dict[str, Any],
    era: str,
    *,
    culture: str = "common",
    magic: str = "",
    town: dict[str, Any] | None = None,
    used_names: Iterable[str] = (),
    extra_joins: dict | None = None,
    setting: str = "",
) -> list[dict[str, Any]]:
    """Every person of one town cell, in plot order, then seat order. Pure.

    ``town`` is the cell's town grid (a stored row from town_grid.get_cell, or
    generate_cell's result); without it the cell is generated here from the
    same inputs generate_cell takes. Pass the stored row when there is one:
    it is the authority for its campaign.

    ``era`` and ``culture`` are what town_grid.get_cell passes generate_cell
    (example_pools.world_context of the world's options); ``magic`` is the same
    context's magic level. Unknown magic is read as none, so a householder is
    never a hedge witch in a world that did not say it has magic. ``setting``
    is ``naming_setting`` of the same options; with the world map's theme and
    people profile it picks the name registries (``naming_plan``).
    """
    era = str(era or "")
    culture = str(culture or "common")
    magic = str(magic or world.get("magic") or "none").strip().lower()
    setting = str(setting or "")
    if town is None:
        town = tg.generate_cell(world, city, cell, era, culture=culture, used_names=used_names,
                                extra_joins=extra_joins)
    world_seed = int(world.get("seed") or 1)
    city_id = str(city.get("id") or town.get("city_id") or "")
    cx, cy = int(cell.get("x") or town.get("cx") or 0), int(cell.get("y") or town.get("cy") or 0)
    plan = naming_plan(world, cell, era, culture, setting)
    key = (str(world.get("id") or ""), world_seed, city_id, cx, cy, era, culture, magic, CAST_VERSION,
           _plot_signature(town), tuple(plan))
    cached = _CAST_CACHE.get(key)
    if cached is not None:
        return [dict(p, traits=list(p["traits"])) for p in cached]
    people = _build(world_seed, city, town, city_id, cx, cy, era, culture, magic, plan)
    _CAST_CACHE.put(key, people)
    return [dict(p, traits=list(p["traits"])) for p in people]


def cast_for_plot(
    world: dict[str, Any],
    city: dict[str, Any],
    cell: dict[str, Any],
    era: str,
    plot: int | str | dict[str, Any],
    **kwargs: Any,
) -> list[dict[str, Any]]:
    """The people who work at or live in one plot (its n, its id, or the plot itself)."""
    if isinstance(plot, dict):
        plot = plot.get("id") if plot.get("id") else int(plot.get("n") or 0)
    people = cast_for_cell(world, city, cell, era, **kwargs)
    if isinstance(plot, str):
        return [p for p in people if plot in (p["workplace"], p["home"])]
    return [p for p in people if int(plot) in (p["workplace_n"], p["home_n"])]


def _build(world_seed: int, city: dict[str, Any], town: dict[str, Any], city_id: str, cx: int, cy: int,
           era: str, culture: str, magic: str, plan: list[tuple[str, float]]) -> list[dict[str, Any]]:
    plots = sorted(town.get("plots") or [], key=lambda p: int(p.get("n") or 0))
    local = town.get("local") or [0, 0]
    pid = {int(p["n"]): tg.plot_id(city_id, local, int(p["n"])) for p in plots}
    size = tg.settlement_size_for_band(str(city.get("band") or ""))
    ctx = {"era": era or "preindustrial", "culture": culture, "size": size, "place": "settlement",
           "water": False, "magic": magic}
    house_jobs = _household_trades(ctx)
    names = _Names()
    regs = {reg_id: nr.registry(reg_id) for reg_id, _share in plan}

    def roll(n: int, seat: int, what: str) -> random.Random:
        return random.Random(seed_from(world_seed, _TAG_ROLL, city_id, cx, cy, n, seat, what))

    def registry_of(n: int, seat: int) -> dict[str, Any]:
        """The registry a household (seat 0) or a worker is named from, rolled from the cell's plan."""
        if len(plan) == 1:
            return regs[plan[0][0]]
        return regs[_pick_registry(plan, random.Random(seed_from(world_seed, _TAG_PEOPLE, city_id, cx, cy, n, seat)))]

    def person(plot: dict[str, Any], seat: int, *, sex: str, age: str, trade: str, workplace: int | None,
               home: int, role: str, relation: str, reg: dict[str, Any], key: str | None) -> dict[str, Any]:
        n = int(plot["n"])
        name_rng = random.Random(seed_from(world_seed, _TAG_NAME, city_id, cx, cy, n, seat))
        name, given, family, own_key = names.draw(name_rng, reg, sex, key, _street_of(plot, town))
        trait_rng = roll(n, seat, "traits")
        traits = trait_rng.sample(_TRAIT_WORDS, 2 + trait_rng.randrange(2))
        return {
            "id": f"P{seed_from(world_seed, _TAG_ID, city_id, cx, cy, n, seat):016x}",
            "seat": f"{pid[n]}/{seat}",
            "name": name,
            "given": given,
            "family": family,
            "family_key": own_key,
            "name_registry": reg["id"],
            "sex": sex,
            "pronouns": PRONOUNS_FOR_SEX[sex],
            "age_band": age,
            "trade": trade,
            "role": role,
            "household": relation,
            "workplace": pid[workplace] if workplace is not None else "",
            "workplace_n": workplace,
            "home": pid[home],
            "home_n": home,
            "traits": traits,
            "city_id": city_id,
            "cx": cx,
            "cy": cy,
        }

    def father_line(reg: dict[str, Any], n: int, members: list[dict[str, Any]]) -> str:
        """A patronymic household's line: the head if a man, else a male partner, else a father from the seed."""
        father = ""
        if members and members[0]["sex"] == "male":
            father = members[0]["given"]
        elif len(members) > 1 and members[1]["household"] == "partner" and members[1]["sex"] == "male":
            father = members[1]["given"]
        if not father:
            men = reg["given"]["male"]
            father = men[random.Random(seed_from(world_seed, _TAG_FATHER, city_id, cx, cy, n)).randrange(len(men))]
        return nr.patronymic_in(reg, father, "male")

    # Households first, so staff can lodge where there is room.
    homes: dict[int, list[dict[str, Any]]] = {}
    houses = [p for p in plots if p.get("k") in HOUSE_PLOT_KINDS]
    for plot in houses:
        n = int(plot["n"])
        r = roll(n, 0, "household")
        size_here = _weighted(r, _HOUSEHOLD_WEIGHTS)
        members: list[dict[str, Any]] = []
        reg = registry_of(n, 0)
        by_father = False
        line = ""
        for seat in range(size_here):
            sex = "female" if r.random() < 0.5 else "male"
            if seat == 0:
                relation, age = "head", ("adult" if r.random() < 0.65 else "older")
            elif seat == 1 and r.random() < 0.75:
                relation, age = "partner", members[0]["age_band"]
            else:
                pick = r.random()
                relation, age = ("child", "child") if pick < 0.55 else (("child", "young") if pick < 0.8 else ("kin", "older"))
            trade = ""
            if age in ("adult", "older", "young") and house_jobs and r.random() < 0.7:
                for _try in range(4):
                    trade = trade_for_sex(house_jobs[r.randrange(len(house_jobs))], sex)
                    if trade:
                        break
            if seat == 0:
                key = None
            elif by_father:
                # Children carry the father's line; a partner or kin carries their own father's.
                if relation == "child" and not line:
                    line = father_line(reg, n, members)
                key = line if relation == "child" else None
            else:
                key = members[0]["family_key"]
            one = person(plot, seat, sex=sex, age=age, trade=trade, workplace=None, home=n,
                         role="household", relation=relation, reg=reg, key=key)
            if seat == 0:
                by_father = follows_father(reg, one["family_key"])
            members.append(one)
        house_key = (line or father_line(reg, n, members)) if by_father else members[0]["family_key"]
        for one in members:
            one["family_key"] = house_key
        homes[n] = members

    # Free rooms: houses with fewer than HOUSEHOLD_MAX people, nearest first by frontage.
    room = {n: HOUSEHOLD_MAX - len(m) for n, m in homes.items() if len(m) < HOUSEHOLD_MAX}
    house_pos = {int(p["n"]): _centre(p) for p in houses}

    def lodging(plot: dict[str, Any]) -> int:
        if not room:
            return int(plot["n"])
        x, y = _centre(plot)
        best = min(room, key=lambda h: (abs(house_pos[h][0] - x) + abs(house_pos[h][1] - y), h))
        room[best] -= 1
        if room[best] <= 0:
            del room[best]
        return best

    workers: list[dict[str, Any]] = []
    for plot in plots:
        if plot.get("k") not in WORKPLACE_PLOT_KINDS:
            continue
        kind = workplace_kind(plot)
        keeper = keeper_trade(kind, era)
        if not keeper:
            continue
        lo, hi = crew_range(kind)
        if hi <= 0:
            continue
        n = int(plot["n"])
        r = roll(n, 0, "crew")
        crew = lo + r.randrange(hi - lo + 1)
        staff_pool = staff_trades(kind, era)
        for seat in range(crew):
            sex = "female" if r.random() < 0.5 else "male"
            if seat == 0:
                trade, role, age, home = keeper, "keeper", ("adult" if r.random() < 0.7 else "older"), n
                trade = trade_for_sex(trade, sex) or trade
            else:
                trade = ""
                for _try in range(4):
                    trade = trade_for_sex(staff_pool[r.randrange(len(staff_pool))], sex)
                    if trade:
                        break
                trade = trade or trade_for_sex(keeper, sex) or keeper
                role = "staff"
                age = "young" if trade.startswith("apprentice") or r.random() < 0.45 else "adult"
                home = lodging(plot)
            one = person(plot, seat, sex=sex, age=age, trade=trade, workplace=n, home=home,
                         role=role, relation=("lodger" if home != n else ""), reg=registry_of(n, seat), key=None)
            workers.append(one)

    out: list[dict[str, Any]] = []
    for plot in plots:
        n = int(plot["n"])
        out.extend(homes.get(n, ()))
    out.extend(workers)
    _FALLBACKS[0] += names.fallbacks
    order = {int(p["n"]): i for i, p in enumerate(plots)}
    out.sort(key=lambda p: (order[p["workplace_n"] if p["workplace_n"] is not None else p["home_n"]],
                            int(p["seat"].rsplit("/", 1)[1])))
    return out


def cast_report(people: list[dict[str, Any]]) -> dict[str, Any]:
    """Counts for probes and tests: people, keepers, staff, householders, lodgers, homes above shops."""
    return {
        "people": len(people),
        "keepers": sum(1 for p in people if p["role"] == "keeper"),
        "staff": sum(1 for p in people if p["role"] == "staff"),
        "household": sum(1 for p in people if p["role"] == "household"),
        "lodgers": sum(1 for p in people if p["household"] == "lodger"),
        "above_the_shop": sum(1 for p in people if p["role"] == "staff" and p["home_n"] == p["workplace_n"]),
        "children": sum(1 for p in people if p["age_band"] == "child"),
    }
