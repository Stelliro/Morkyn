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

Names come from the world's naming culture (example_pools._NAMES, the pools
engine_person_name draws from), unique within the cell; a household shares one
family name. Trades are era-fitted the same way the plots are: a modern town
has no smithy plot, so it has no smith.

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


class _Names:
    """Unique full names within one cell, from the world's naming culture."""

    def __init__(self, culture: str) -> None:
        self.culture = culture if culture in example_pools._NAMES else "common"
        self.given = {sex: example_pools._given_names(self.culture, sex) for sex in ("female", "male")}
        self.family = {sex: example_pools._family_names(self.culture, sex) for sex in ("female", "male")}
        self.used: set[str] = set()
        self.fallbacks = 0

    def _render(self, given: str, family: str) -> str:
        return example_pools._render_name(self.culture, given, family)

    def _free(self, name: str) -> bool:
        return name.lower() not in self.used

    def _take(self, name: str) -> str:
        self.used.add(name.lower())
        return name

    def draw(self, rng: random.Random, sex: str, family_index: int | None, byname: str) -> tuple[str, str, int]:
        """(full name, given name, family index). ``family_index`` given: keep that family."""
        givens = self.given[sex]
        families = self.family[sex]
        for _attempt in range(16):
            given = givens[rng.randrange(len(givens))]
            if family_index is None and families:
                fi = rng.randrange(len(families))
            else:
                fi = family_index if family_index is not None else -1
            family = families[fi] if families and 0 <= fi < len(families) else ""
            name = self._render(given, family)
            if self._free(name):
                return self._take(name), given, fi
        # A full scan from a seeded start: every given (and, for a new family, every family).
        g0 = rng.randrange(len(givens))
        fams = [family_index] if family_index is not None else list(range(len(families))) or [-1]
        f0 = rng.randrange(len(fams))
        for j in range(len(fams)):
            fi = fams[(f0 + j) % len(fams)]
            family = families[fi] if families and fi is not None and 0 <= fi < len(families) else ""
            for i in range(len(givens)):
                given = givens[(g0 + i) % len(givens)]
                name = self._render(given, family)
                if self._free(name):
                    return self._take(name), given, (fi if fi is not None else -1)
        # The culture's pool is spent in this cell: tell them apart by their street.
        self.fallbacks += 1
        given = givens[g0]
        fi = fams[f0] if fams[f0] is not None else -1
        family = families[fi] if families and 0 <= fi < len(families) else ""
        base = self._render(given, family)
        for suffix in ((f" of {byname}",) if byname else ()) + (" the Younger", " the Elder"):
            if self._free(base + suffix):
                return self._take(base + suffix), given, fi
        n = 2
        while not self._free(f"{base} {n}"):
            n += 1
        return self._take(f"{base} {n}"), given, fi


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
) -> list[dict[str, Any]]:
    """Every person of one town cell, in plot order, then seat order. Pure.

    ``town`` is the cell's town grid (a stored row from town_grid.get_cell, or
    generate_cell's result); without it the cell is generated here from the
    same inputs generate_cell takes. Pass the stored row when there is one:
    it is the authority for its campaign.

    ``era`` and ``culture`` are what town_grid.get_cell passes generate_cell
    (example_pools.world_context of the world's options); ``magic`` is the same
    context's magic level. Unknown magic is read as none, so a householder is
    never a hedge witch in a world that did not say it has magic.
    """
    era = str(era or "")
    culture = str(culture or "common")
    magic = str(magic or world.get("magic") or "none").strip().lower()
    if town is None:
        town = tg.generate_cell(world, city, cell, era, culture=culture, used_names=used_names,
                                extra_joins=extra_joins)
    world_seed = int(world.get("seed") or 1)
    city_id = str(city.get("id") or town.get("city_id") or "")
    cx, cy = int(cell.get("x") or town.get("cx") or 0), int(cell.get("y") or town.get("cy") or 0)
    key = (str(world.get("id") or ""), world_seed, city_id, cx, cy, era, culture, magic, CAST_VERSION,
           _plot_signature(town))
    cached = _CAST_CACHE.get(key)
    if cached is not None:
        return [dict(p, traits=list(p["traits"])) for p in cached]
    people = _build(world_seed, city, town, city_id, cx, cy, era, culture, magic)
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
           era: str, culture: str, magic: str) -> list[dict[str, Any]]:
    plots = sorted(town.get("plots") or [], key=lambda p: int(p.get("n") or 0))
    local = town.get("local") or [0, 0]
    pid = {int(p["n"]): tg.plot_id(city_id, local, int(p["n"])) for p in plots}
    size = tg.settlement_size_for_band(str(city.get("band") or ""))
    ctx = {"era": era or "preindustrial", "culture": culture, "size": size, "place": "settlement",
           "water": False, "magic": magic}
    house_jobs = _household_trades(ctx)
    names = _Names(culture)

    def roll(n: int, seat: int, what: str) -> random.Random:
        return random.Random(seed_from(world_seed, _TAG_ROLL, city_id, cx, cy, n, seat, what))

    def person(plot: dict[str, Any], seat: int, *, sex: str, age: str, trade: str, workplace: int | None,
               home: int, role: str, relation: str, family_index: int | None) -> dict[str, Any]:
        n = int(plot["n"])
        name_rng = random.Random(seed_from(world_seed, _TAG_NAME, city_id, cx, cy, n, seat))
        name, given, fi = names.draw(name_rng, sex, family_index, _street_of(plot, town))
        # The family name as rendered for this person (read back, the draw is unchanged).
        families = names.family[sex]
        family = families[fi] if families and fi is not None and 0 <= fi < len(families) else ""
        trait_rng = roll(n, seat, "traits")
        traits = trait_rng.sample(_TRAIT_WORDS, 2 + trait_rng.randrange(2))
        return {
            "id": f"P{seed_from(world_seed, _TAG_ID, city_id, cx, cy, n, seat):016x}",
            "seat": f"{pid[n]}/{seat}",
            "name": name,
            "given": given,
            "family": family,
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
            "_family": fi,
        }

    # Households first, so staff can lodge where there is room.
    homes: dict[int, list[dict[str, Any]]] = {}
    houses = [p for p in plots if p.get("k") in HOUSE_PLOT_KINDS]
    for plot in houses:
        n = int(plot["n"])
        r = roll(n, 0, "household")
        size_here = _weighted(r, _HOUSEHOLD_WEIGHTS)
        members: list[dict[str, Any]] = []
        family: int | None = None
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
            one = person(plot, seat, sex=sex, age=age, trade=trade, workplace=None, home=n,
                         role="household", relation=relation, family_index=family)
            if family is None:
                family = one["_family"]
            members.append(one)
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
                         role=role, relation=("lodger" if home != n else ""), family_index=None)
            workers.append(one)

    out: list[dict[str, Any]] = []
    for plot in plots:
        n = int(plot["n"])
        out.extend(homes.get(n, ()))
    out.extend(workers)
    for p in out:
        p.pop("_family", None)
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
