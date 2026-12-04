"""
People made before the game, slice A (docs/PremadePeople.md): the cast generator.

Stell (2026-12-05): "should we make all npcs before the game starts? that way
its literally impossible for the llm to change someones gender because the llm
can never create an npc". app/cast.py makes every keeper, worker and household
of a town cell from the seed and the plots, the way app/town_grid.py makes the
plots. These tests hold what the generator promises before anything reads it.
"""
from __future__ import annotations

import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-cast-"))
os.environ.update(isolated_data_env(str(_TMP)))

from app import cast, town_grid as tg, venues  # noqa: E402
from app.world_scale import build_city  # noqa: E402


def _world(seed: int, box: tuple[int, int] = (2, 2), *, band: str = "town") -> tuple[dict, dict]:
    city = build_city(random.Random(seed), origin=(1000, 1000), box_w=box[0], box_h=box[1],
                      single_side=None, slavery=False, city_id="C1", name="Ashford")
    city["band"] = band
    chart = {"id": f"cast-{seed}-{box[0]}x{box[1]}", "seed": seed * 7 + 1, "theme": "medieval", "cities": [city],
             "roads": [], "scale": "world"}
    return chart, city


def _centre(city: dict) -> dict:
    return max(city["cells"], key=lambda c: (int(c["side"]), -int(c["x"]), -int(c["y"])))


def _small(city: dict) -> dict:
    return min(city["cells"], key=lambda c: (int(c["side"]), int(c["x"]), int(c["y"])))


def _digest(people: list[dict]) -> str:
    return json.dumps(people, sort_keys=True)


# The subprocess builds the same village cell and prints its cast; a fresh
# interpreter has a different str hash seed, so any hash() use would show.
_CHILD = """
import json, os, random, sys
sys.path.insert(0, {root!r}); sys.path.insert(0, {tools!r})
from playtest_setup_presets import isolated_data_env
os.environ.update(isolated_data_env({tmp!r}))
from app import cast
from app.world_scale import build_city
city = build_city(random.Random(5), origin=(1000, 1000), box_w=1, box_h=1, single_side=None, slavery=False,
                  city_id="C1", name="Ashford")
city["band"] = "village"
chart = {{"id": "cast-5-1x1", "seed": 36, "theme": "medieval", "cities": [city], "roads": [], "scale": "world"}}
cell = city["cells"][0]
print(json.dumps(cast.cast_for_cell(chart, city, cell, "preindustrial"), sort_keys=True))
"""


class CastTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chart, cls.city = _world(3)
        cls.cell = _centre(cls.city)
        cls.town = tg.generate_cell(cls.chart, cls.city, cls.cell, "preindustrial")
        cast.clear_caches()
        cls.people = cast.cast_for_cell(cls.chart, cls.city, cls.cell, "preindustrial", town=cls.town)
        cls.plots = {int(p["n"]): p for p in cls.town["plots"]}
        cls.ids = {tg.plot_id("C1", cls.town["local"], n): p for n, p in cls.plots.items()}

    def test_same_inputs_same_people(self):
        cast.clear_caches()
        again = cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial", town=self.town)
        self.assertEqual(_digest(again), _digest(self.people))
        # Without a town row the cell is generated from the same inputs: same people.
        cast.clear_caches()
        generated = cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial")
        self.assertEqual(_digest(generated), _digest(self.people))

    def test_same_people_in_a_fresh_process(self):
        chart = {"id": "cast-5-1x1", "seed": 36, "theme": "medieval", "roads": [], "scale": "world"}
        city = build_city(random.Random(5), origin=(1000, 1000), box_w=1, box_h=1, single_side=None,
                          slavery=False, city_id="C1", name="Ashford")
        city["band"] = "village"
        chart["cities"] = [city]
        here = cast.cast_for_cell(chart, city, city["cells"][0], "preindustrial")
        code = _CHILD.format(root=str(ROOT), tools=str(ROOT / "tools"), tmp=str(_TMP / "child"))
        env = dict(os.environ, PYTHONHASHSEED="random")
        outs = set()
        for _ in range(2):
            done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            outs.add(done.stdout.strip())
        self.assertEqual(outs, {_digest(here)})

    def test_a_different_seed_makes_different_people(self):
        other = dict(self.chart, seed=int(self.chart["seed"]) + 1)
        people = cast.cast_for_cell(other, self.city, self.cell, "preindustrial", town=self.town)
        self.assertEqual({p["id"] for p in people} & {p["id"] for p in self.people}, set())
        same_seat = {p["seat"]: p["name"] for p in self.people}
        differ = sum(1 for p in people if same_seat.get(p["seat"]) not in (None, p["name"]))
        self.assertGreater(differ, len(people) // 2)

    def test_ids_are_unique_and_stable_strings(self):
        ids = [p["id"] for p in self.people]
        self.assertEqual(len(ids), len(set(ids)))
        seats = [p["seat"] for p in self.people]
        self.assertEqual(len(seats), len(set(seats)))
        self.assertTrue(all(i.startswith("P") and len(i) == 17 for i in ids))

    def test_every_workplace_plot_has_its_venue_keeper(self):
        keepers = {p["workplace_n"]: p for p in self.people if p["role"] == "keeper"}
        counts = Counter(p["workplace_n"] for p in self.people if p["role"] == "keeper")
        self.assertTrue(all(v == 1 for v in counts.values()))
        checked = 0
        for n, plot in self.plots.items():
            if plot["k"] not in cast.WORKPLACE_PLOT_KINDS:
                continue
            kind = cast.workplace_kind(plot)
            if kind == "well":
                self.assertNotIn(n, keepers)
                continue
            self.assertIn(n, keepers, (plot["k"], kind))
            keeper = keepers[n]
            venue_role = venues.keeper_role_for_kind(kind) if kind in venues.VENUE_KINDS else ""
            if venue_role:
                self.assertIn(keeper["trade"], {venue_role, cast.trade_for_sex(venue_role, keeper["sex"])}, kind)
            else:
                self.assertTrue(keeper["trade"], kind)
            self.assertIn(kind, venues.workplace_kinds_for_role(keeper["trade"], "preindustrial") or [kind])
            checked += 1
        self.assertGreater(checked, 50)

    def test_crew_sizes_follow_the_kind(self):
        crews = Counter(p["workplace_n"] for p in self.people if p["workplace_n"] is not None)
        for n, size in crews.items():
            lo, hi = cast.crew_range(cast.workplace_kind(self.plots[n]))
            self.assertTrue(lo <= size <= hi and 1 <= size <= 4, (n, size, lo, hi))

    def test_staff_trades_read_back_to_their_workplace(self):
        for p in self.people:
            if p["role"] != "staff":
                continue
            kind = cast.workplace_kind(self.plots[p["workplace_n"]])
            kinds = venues.workplace_kinds_for_role(p["trade"], "preindustrial")
            self.assertTrue(not kinds or kind in kinds, (p["trade"], kind, kinds))

    def test_names_are_unique_in_the_cell(self):
        names = Counter(p["name"].lower() for p in self.people)
        self.assertEqual([n for n, c in names.items() if c > 1], [])
        self.assertTrue(all(p["name"].strip() for p in self.people))

    def test_names_come_from_the_name_registry(self):
        from app import name_registry as nr

        # A medieval chart with no people profile, the plain culture: the common medieval list.
        self.assertEqual({p["name_registry"] for p in self.people}, {"common_medieval"})
        reg = nr.registry("common_medieval")
        for p in self.people:
            self.assertIn(p["given"], reg["given"][p["sex"]], p["name"])
            self.assertIn(p["family"], reg["family"], p["name"])
            self.assertEqual(p["name"], nr.render_in(reg, p["given"], p["family"]))

    def test_household_shares_a_family_name(self):
        by_home = {}
        for p in self.people:
            if p["role"] == "household":
                by_home.setdefault(p["home_n"], []).append(p)
        self.assertTrue(by_home)
        for members in by_home.values():
            self.assertEqual(len({p["family_key"] for p in members}), 1, members)
            # A plain family name: everyone in the house carries the key as it is.
            self.assertEqual({p["family"] for p in members}, {members[0]["family_key"]})

    def test_pronouns_agree_with_sex(self):
        for p in self.people:
            self.assertIn(p["sex"], ("female", "male"))
            self.assertEqual(p["pronouns"], {"female": "she", "male": "he"}[p["sex"]])
        sexes = Counter(p["sex"] for p in self.people)
        self.assertGreater(min(sexes.values()), len(self.people) // 3)

    def test_trades_agree_with_sex(self):
        for p in self.people:
            if p["trade"]:
                self.assertEqual(cast.trade_for_sex(p["trade"], p["sex"]), p["trade"], (p["trade"], p["sex"]))
        self.assertEqual(cast.trade_for_sex("priest", "female"), "priestess")
        self.assertEqual(cast.trade_for_sex("laundress", "male"), "launderer")
        self.assertEqual(cast.trade_for_sex("midwife", "male"), "")
        self.assertEqual(cast.trade_for_sex("brewery drayman", "female"), "")

    def test_homes_and_workplaces_are_real_plots_of_the_cell(self):
        for p in self.people:
            self.assertIn(p["home"], self.ids)
            home = self.ids[p["home"]]
            self.assertEqual(int(home["n"]), p["home_n"])
            self.assertTrue(home["k"] == "house" or home["k"] in cast.WORKPLACE_PLOT_KINDS, home["k"])
            if p["role"] in ("keeper", "staff"):
                self.assertIn(p["workplace"], self.ids)
                self.assertIn(self.ids[p["workplace"]]["k"], cast.WORKPLACE_PLOT_KINDS)
                if p["home"] != p["workplace"]:
                    self.assertEqual(home["k"], "house")
                    self.assertEqual(p["household"], "lodger")
            else:
                self.assertEqual(p["workplace"], "")
                self.assertIsNone(p["workplace_n"])
                self.assertEqual(home["k"], "house")
        for p in self.people:
            if p["role"] == "keeper":
                self.assertEqual(p["home"], p["workplace"])

    def test_every_house_holds_one_to_four(self):
        residents = Counter(p["home_n"] for p in self.people if self.plots[p["home_n"]]["k"] == "house")
        houses = [n for n, plot in self.plots.items() if plot["k"] == "house"]
        self.assertEqual(set(residents), set(houses))
        self.assertTrue(all(1 <= residents[n] <= cast.HOUSEHOLD_MAX for n in houses))
        heads = Counter(p["home_n"] for p in self.people if p["household"] == "head")
        self.assertTrue(all(heads[n] == 1 for n in houses))
        own = Counter(p["home_n"] for p in self.people if p["role"] == "household")
        self.assertGreater(len(set(own.values())), 2)  # sizes vary

    def test_children_only_in_households(self):
        for p in self.people:
            self.assertIn(p["age_band"], cast.AGE_BANDS)
            if p["age_band"] == "child":
                self.assertEqual(p["role"], "household")
                self.assertEqual(p["trade"], "")
        self.assertTrue(any(p["age_band"] == "child" for p in self.people))

    def test_traits_are_a_few_seeded_words(self):
        for p in self.people:
            self.assertTrue(2 <= len(p["traits"]) <= 3)
            self.assertEqual(len(set(p["traits"])), len(p["traits"]))

    def test_cast_for_plot_is_the_plots_people(self):
        keeper = next(p for p in self.people if p["role"] == "staff")
        shop = cast.cast_for_plot(self.chart, self.city, self.cell, "preindustrial", keeper["workplace_n"], town=self.town)
        self.assertIn(keeper["id"], {p["id"] for p in shop})
        self.assertTrue(all(keeper["workplace_n"] in (p["workplace_n"], p["home_n"]) for p in shop))
        house = cast.cast_for_plot(self.chart, self.city, self.cell, "preindustrial", keeper["home"], town=self.town)
        self.assertIn(keeper["id"], {p["id"] for p in house})
        self.assertLessEqual(len(house), cast.HOUSEHOLD_MAX)
        by_dict = cast.cast_for_plot(self.chart, self.city, self.cell, "preindustrial",
                                     self.plots[keeper["workplace_n"]], town=self.town)
        self.assertEqual([p["id"] for p in by_dict], [p["id"] for p in shop])

    def test_identity_fields_are_named(self):
        self.assertEqual(set(cast.identity_fields()), {"name", "sex", "pronouns", "trade", "workplace", "home"})
        for field in cast.identity_fields():
            self.assertIn(field, self.people[0])

    def test_returned_people_are_copies(self):
        first = cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial", town=self.town)
        first[0]["name"] = "Changed"
        first[0]["traits"].append("changed")
        again = cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial", town=self.town)
        self.assertNotEqual(again[0]["name"], "Changed")
        self.assertNotIn("changed", again[0]["traits"])

    def test_no_magic_trades_when_the_world_did_not_say_magic(self):
        trades = {p["trade"] for p in self.people}
        self.assertFalse(trades & {"hedge witch", "potion seller", "scryer", "sect disciple"}, trades)

    def test_speed(self):
        cast.clear_caches()
        start = time.perf_counter()
        people = cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial", town=self.town)
        elapsed = time.perf_counter() - start
        self.assertGreater(len(people), 1000)  # a dense centre cell
        self.assertLess(elapsed, 1.0)
        start = time.perf_counter()
        cast.cast_for_cell(self.chart, self.city, self.cell, "preindustrial", town=self.town)
        self.assertLess(time.perf_counter() - start, 0.2)  # cached


class EraTests(unittest.TestCase):
    OLD_ONLY = {"smith", "blacksmith", "farrier", "miller", "tanner", "alchemist", "scribe", "stablehand",
                "tavern keeper", "apprentice smith", "striker"}

    def test_a_modern_town_has_no_smith(self):
        chart, city = _world(3)
        cell = _centre(city)
        town = tg.generate_cell(chart, city, cell, "modern")
        people = cast.cast_for_cell(chart, city, cell, "modern", town=town)
        plots = {int(p["n"]): p for p in town["plots"]}
        self.assertFalse(any(p.get("vk") == "smithy" for p in plots.values()))
        trades = {p["trade"] for p in people}
        self.assertFalse(trades & self.OLD_ONLY, trades & self.OLD_ONLY)
        if any(p.get("vk") == "garage" for p in plots.values()):
            self.assertIn("mechanic", trades)
        for p in people:
            if p["workplace_n"] is None:
                continue
            kind = cast.workplace_kind(plots[p["workplace_n"]])
            self.assertTrue(venues.kind_fits_era(kind, "modern"), kind)
            kinds = venues.workplace_kinds_for_role(p["trade"], "modern")
            self.assertTrue(not kinds or kind in kinds, (p["trade"], kind, kinds))

    def test_a_preindustrial_town_has_no_mechanic(self):
        chart, city = _world(3)
        cell = _centre(city)
        people = cast.cast_for_cell(chart, city, cell, "preindustrial")
        trades = {p["trade"] for p in people}
        self.assertFalse(trades & {"mechanic", "bartender", "pharmacist", "doctor", "cook"}, trades)
        self.assertTrue(trades & {"smith", "tavern keeper", "baker"})


class CultureTests(unittest.TestCase):
    def test_small_name_pools_stay_unique(self):
        chart, city = _world(3)
        cell = _small(city)
        people = cast.cast_for_cell(chart, city, cell, "preindustrial", culture="japanese")
        names = Counter(p["name"].lower() for p in people)
        self.assertEqual([n for n, c in names.items() if c > 1], [])
        self.assertTrue(people)

    def test_household_family_follows_the_culture(self):
        from app import name_registry as nr

        chart, city = _world(4, (1, 1), band="village")
        cell = city["cells"][0]
        people = cast.cast_for_cell(chart, city, cell, "preindustrial", culture="chinese")
        families = set(nr.registry("chinese")["family"])
        heads = [p for p in people if p["household"] == "head"]
        self.assertTrue(heads)
        for p in heads:
            self.assertEqual(p["name_registry"], "chinese")
            self.assertIn(p["name"].split(" ", 1)[0], families, p["name"])  # family name first


# The last-resort forms a spent registry falls back on (of <street>, the Younger / Elder, a number).
_FALLBACK_FORM = re.compile(r"( of \S| the Younger$| the Elder$| \d+$)")

# A world with a people profile and two kinds of people, built in a fresh process too.
_CHILD_PEOPLES = """
import json, os, random, sys
sys.path.insert(0, {root!r}); sys.path.insert(0, {tools!r})
from playtest_setup_presets import isolated_data_env
os.environ.update(isolated_data_env({tmp!r}))
from app import cast
from app.world_scale import build_city
city = build_city(random.Random(5), origin=(1000, 1000), box_w=1, box_h=1, single_side=None, slavery=False,
                  city_id="C1", name="Ashford")
city["band"] = "village"
chart = {{"id": "cast-peoples", "seed": 36, "theme": "medieval", "preset_id": "frontier_any", "cities": [city],
          "roads": [], "scale": "world"}}
cell = city["cells"][0]
out = []
for culture in ("norse", "arabic", "latin", "common"):
    out += cast.cast_for_cell(chart, city, cell, "preindustrial", culture=culture)
print(json.dumps(out, sort_keys=True))
"""


class RegistryTests(unittest.TestCase):
    """The people are named from app/name_registry.py by culture, era and people (naming_plan)."""

    @classmethod
    def setUpClass(cls):
        # The densest cell of a 3x3 city: about 3,500 people (3,456 at this seed).
        cls.city = build_city(random.Random(33), origin=(1000, 1000), box_w=3, box_h=3, single_side=None,
                              slavery=False, city_id="C1", name="Ashford")
        cls.city["band"] = "city"
        cls.chart = {"id": "cast-dense-33", "seed": 33 * 7 + 1, "theme": "medieval", "cities": [cls.city],
                     "roads": [], "scale": "world"}
        cls.cell = _centre(cls.city)
        cls.town = tg.generate_cell(cls.chart, cls.city, cls.cell, "preindustrial")
        cls.by_registry: dict[str, list[dict]] = {}
        from app import name_registry as nr

        cls.nr = nr
        cast.clear_caches()
        for reg in nr.registries():
            cls.by_registry[reg["id"]] = cast.cast_for_cell(cls.chart, cls.city, cls.cell, "preindustrial",
                                                            town=cls.town, culture=reg["id"])
        cls.fallbacks = cast.name_fallbacks()

    def _households(self, people: list[dict]) -> list[list[dict]]:
        homes: dict[int, list[dict]] = {}
        for p in people:
            if p["role"] == "household":
                homes.setdefault(p["home_n"], []).append(p)
        return list(homes.values())

    def test_a_3500_person_tile_is_unique_without_a_fallback_form_in_every_registry(self):
        self.assertEqual(len(self.by_registry), len(self.nr.registries()))
        for reg_id, people in self.by_registry.items():
            self.assertGreater(len(people), 3400, reg_id)
            self.assertEqual({p["name_registry"] for p in people}, {reg_id})
            names = Counter(p["name"].lower() for p in people)
            self.assertEqual([n for n, c in names.items() if c > 1], [], reg_id)
            self.assertEqual([p["name"] for p in people if _FALLBACK_FORM.search(p["name"])], [], reg_id)
        self.assertEqual(self.fallbacks, 0)

    def test_every_given_name_is_the_registrys_for_that_sex(self):
        for reg_id, people in self.by_registry.items():
            reg = self.nr.registry(reg_id)
            for p in people[:400]:
                self.assertIn(p["given"], reg["given"][p["sex"]], (reg_id, p["name"]))
                self.assertIn(p["given"], p["name"].split(), (reg_id, p["name"]))
                if p["family"]:
                    self.assertIn(p["family"], p["name"], (reg_id, p["name"]))

    def test_a_household_shares_one_family_key_in_every_registry(self):
        for reg_id, people in self.by_registry.items():
            reg = self.nr.registry(reg_id)
            houses = self._households(people)
            self.assertGreater(len(houses), 500, reg_id)
            for members in houses:
                keys = {p["family_key"] for p in members}
                self.assertEqual(len(keys), 1, (reg_id, members))
                key = keys.pop()
                self.assertTrue(key, (reg_id, members))
                for p in members:
                    if p["household"] == "child" or not cast.follows_father(reg, key):
                        # Children always, and everyone in a family-name house: the key in their own form.
                        self.assertEqual(p["family"], self.nr.person_form(reg, key, p["sex"]), (reg_id, p))

    def test_a_womans_family_name_takes_the_feminine_form(self):
        seen = Counter()
        for reg_id, ending_pairs in (("slavic_east", (("ov", "ova"), ("ev", "eva"), ("in", "ina"), ("sky", "skaya"))),
                                     ("polish", (("ski", "ska"), ("cki", "cka"))),
                                     ("latin_roman", (("ius", "ia"),))):
            for members in self._households(self.by_registry[reg_id]):
                key = members[0]["family_key"]
                for p in members:
                    for male, female in ending_pairs:
                        if key.endswith(male):
                            want = key if p["sex"] == "male" else key[: -len(male)] + female
                            self.assertEqual(p["family"], want, (reg_id, p))
                            seen[(reg_id, p["sex"])] += 1
                            break
        for reg_id in ("slavic_east", "polish", "latin_roman"):
            self.assertGreater(seen[(reg_id, "female")], 50, reg_id)
            self.assertGreater(seen[(reg_id, "male")], 50, reg_id)

    def test_a_roman_man_has_three_names_and_a_woman_two(self):
        reg = self.nr.registry("latin_roman")
        for p in self.by_registry["latin_roman"]:
            parts = p["name"].split()
            if p["sex"] == "male":
                self.assertEqual(len(parts), 3, p["name"])
                self.assertIn(parts[0], reg["first"]["male"])
                self.assertEqual(parts[1:], [p["family"], p["given"]])
            else:
                self.assertEqual(parts, [p["family"], p["given"]])

    def test_norse_children_carry_their_fathers_name(self):
        reg = self.nr.registry("norse")
        houses = self._households(self.by_registry["norse"])
        checked = drawn_fathers = 0
        for members in houses:
            key = members[0]["family_key"]
            self.assertTrue(key.endswith("sson"), key)
            head = members[0]
            partner = members[1] if len(members) > 1 and members[1]["household"] == "partner" else None
            if head["sex"] == "male":
                self.assertEqual(key, self.nr.patronymic_in(reg, head["given"], "male"))
            elif partner and partner["sex"] == "male":
                self.assertEqual(key, self.nr.patronymic_in(reg, partner["given"], "male"))
            else:
                drawn_fathers += 1
            for p in members:
                self.assertTrue(p["family"].endswith("sdottir" if p["sex"] == "female" else "sson"), p["name"])
                if p["household"] == "child":
                    self.assertEqual(p["family"], self.nr.person_form(reg, key, p["sex"]))
                    checked += 1
        self.assertGreater(checked, 300)
        self.assertGreater(drawn_fathers, 10)
        # A father whose name ends in -s is not doubled (Magnus -> Magnusson).
        self.assertEqual(self.nr.patronymic_in(reg, "Magnus", "male"), "Magnusson")
        self.assertEqual(self.nr.person_form(reg, "Magnusson", "female"), "Magnusdottir")

    def test_arabic_houses_use_a_family_name_or_ibn_and_bint(self):
        reg = self.nr.registry("arabic")
        modes = Counter()
        for members in self._households(self.by_registry["arabic"]):
            key = members[0]["family_key"]
            if cast.follows_father(reg, key):
                modes["father"] += 1
                self.assertTrue(key.startswith("ibn "), key)
                for p in members:
                    if p["household"] == "child":
                        self.assertEqual(p["family"], ("bint " if p["sex"] == "female" else "ibn ") + key[4:])
            else:
                modes["family"] += 1
                self.assertIn(key, reg["family"])
                self.assertEqual({p["family"] for p in members}, {key})
        self.assertGreater(modes["father"], 100)
        self.assertGreater(modes["family"], 100)

    def test_staff_carry_their_own_key(self):
        for reg_id in ("common_medieval", "slavic_east", "norse"):
            reg = self.nr.registry(reg_id)
            for p in self.by_registry[reg_id]:
                if p["role"] in ("keeper", "staff"):
                    self.assertEqual(self.nr.person_form(reg, p["family_key"], p["sex"]), p["family"], p)

    def test_different_eras_name_from_different_registries(self):
        chart, city = _world(4, (1, 1), band="village")
        cell = city["cells"][0]
        got = {}
        for era in ("preindustrial", "industrial", "modern", "future"):
            town = tg.generate_cell(chart, city, cell, era)
            got[era] = {p["name_registry"] for p in cast.cast_for_cell(chart, city, cell, era, town=town)}
        self.assertEqual(got, {"preindustrial": {"common_medieval"}, "industrial": {"english_industrial"},
                               "modern": {"modern_census"}, "future": {"future_core"}})
        plan = lambda era, culture="common", setting="", **w: cast.naming_plan(  # noqa: E731
            dict({"seed": 3}, **w), {"x": 10, "y": 10}, era, culture, setting)
        self.assertEqual(plan("modern", "modern", "post_collapse"), [("post_collapse", 1.0)])
        self.assertEqual(plan("modern", theme="post_collapse"), [("post_collapse", 1.0)])
        self.assertEqual(plan("preindustrial", setting="post_collapse"), [("common_medieval", 1.0)])
        self.assertEqual(plan("preindustrial", setting="far_future"), [("future_core", 1.0)])
        self.assertEqual(plan("preindustrial", "norse"), [("norse", 1.0)])
        self.assertEqual(plan("preindustrial", "latin", theme="ancient"), [("latin_roman", 1.0)])
        self.assertEqual(plan("industrial", "slavic"), [("slavic_east", 1.0)])
        # The setup's world style gives the setting word.
        self.assertEqual(cast.naming_setting({"world_style": "post-collapse settlement"}), "post_collapse")
        self.assertEqual(cast.naming_setting({"world_style": "space frontier salvage"}), "far_future")
        self.assertEqual(cast.naming_setting({"world_style": "frontier dark fantasy"}), "")

    def test_peoples_of_the_map_get_their_own_sound(self):
        def plan(preset: str, era: str, theme: str, x: int = 1000, y: int = 1000):
            return dict(cast.naming_plan({"seed": 11, "preset_id": preset, "theme": theme}, {"x": x, "y": y}, era))

        forest = plan("forest_march", "preindustrial", "medieval")
        self.assertAlmostEqual(sum(forest.values()), 1.0, places=4)
        self.assertEqual(set(forest), {"common_medieval", "fantasy_vale", "fantasy_stone"})
        caverns = plan("deep_caverns", "preindustrial", "timeless")
        self.assertGreater(caverns.get("fantasy_stone", 0) + caverns.get("fantasy_frost", 0), 0.8)
        belt = plan("orbital_belt", "future", "far_future")
        self.assertEqual(set(belt), {"future_core", "future_frontier"})
        self.assertGreater(belt["future_frontier"], 0.5)
        # The same map in an industrial world: no invented sounds, one list.
        self.assertEqual(plan("coastal_scrap", "industrial", "industrial"), {"english_industrial": 1.0})
        # Different places of one world can lean to different peoples.
        plans = {tuple(sorted(plan("frontier_any", "preindustrial", "mixed", x, y).items()))
                 for x in range(0, 4800, 48) for y in (0, 480, 960)}
        self.assertGreater(len(plans), 1)
        # A mixed town: households roll their people from the shares.
        chart, city = _world(3)
        chart = dict(chart, preset_id="deep_caverns", theme="timeless")
        people = cast.cast_for_cell(chart, city, _centre(city), "preindustrial")
        regs = Counter(p["name_registry"] for p in people)
        self.assertGreater(len(regs), 2, regs)
        for members in self._households(people):
            self.assertEqual(len({p["name_registry"] for p in members}), 1)
        self.assertEqual(len({p["name"].lower() for p in people}), len(people))

    def test_same_names_in_a_fresh_process(self):
        city = build_city(random.Random(5), origin=(1000, 1000), box_w=1, box_h=1, single_side=None,
                          slavery=False, city_id="C1", name="Ashford")
        city["band"] = "village"
        chart = {"id": "cast-peoples", "seed": 36, "theme": "medieval", "preset_id": "frontier_any",
                 "cities": [city], "roads": [], "scale": "world"}
        here = []
        for culture in ("norse", "arabic", "latin", "common"):
            here += cast.cast_for_cell(chart, city, city["cells"][0], "preindustrial", culture=culture)
        code = _CHILD_PEOPLES.format(root=str(ROOT), tools=str(ROOT / "tools"), tmp=str(_TMP / "child-peoples"))
        outs = set()
        for hashseed in ("1", "2"):
            env = dict(os.environ, PYTHONHASHSEED=hashseed)
            done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=120)
            self.assertEqual(done.returncode, 0, done.stderr[-2000:])
            outs.add(done.stdout.strip())
        self.assertEqual(outs, {_digest(here)})


if __name__ == "__main__":
    unittest.main()
