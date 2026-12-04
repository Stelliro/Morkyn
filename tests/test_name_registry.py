"""Name registries (app/name_registry.py, app/names/*.json): large name lists by culture and era.

Stell, 2026-12-05: "the engine [names everyone], we should write and download large name
registries for different time periods and different themes". A dense town tile holds about 2,700
people, so every registry must give 3,000 unique full names from one seed with no fallback form
("<name> of <street>", "the Younger", a number), and the existing example_pools draws must not move.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import os  # noqa: E402
import tempfile  # noqa: E402

from playtest_setup_presets import isolated_data_env  # noqa: E402

# engine_person_name reads the save's used names: never the live data folder, also when run alone.
os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-names-")))
NAMES_DIR = ROOT / "app" / "names"

# The same check as tests/test_no_other_games_names_in_shipped_content.py.
OTHER_SETTINGS = re.compile(
    r"new vegas|deathclaw|vault-?\s?tec|pip-?boy|nuka|brotherhood of steel|power armou?r|super mutant|"
    r"skyrim|elder scrolls|tamriel|hogwarts|middle-earth|tolkien|\bjedi\b|star wars|pok[eé]mon|"
    r"dungeons (?:&|and) dragons|forgotten realms|baldur'?s gate|warhammer 40|cyberpunk 2077|night city|"
    r"mad max|game of thrones|westeros|azeroth|hyrule",
    re.I,
)

GIVEN_TARGET = 300
FAMILY_TARGET = 500
# Cultures whose real stock of family names is smaller (Roman nomina, Chinese surnames) say so in
# the file; their full names stay unique through the given names.
SMALL_FAMILY_TARGET = 200

FALLBACK = re.compile(r" of |\bthe (?:younger|elder)\b|\d", re.I)


def _draw_3000(reg_id: str, seed: str = "tile-seed") -> list[str]:
    from app import name_registry as nr

    reg = nr.registry(reg_id)
    culture, era = reg["cultures"][0], reg["eras"][0]
    rand = random.Random(seed)
    used: set[str] = set()
    out = []
    for i in range(3000):
        name = nr.draw_full_name(rand, culture, era, ("female", "male")[rand.randrange(2)] if i % 3 else "", used)
        out.append(name)
        used.add(name.lower())
    return out


class ExistingPoolsUnchanged(unittest.TestCase):
    """Run first in a fresh process (no name_registry import) and here after importing it."""

    PIN_SCRIPT = (
        "import hashlib, random, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from app import example_pools as ep\n"
        "print(hashlib.sha256(repr(ep._NAMES).encode('utf-8')).hexdigest())\n"
        "for c in ('common', 'japanese', 'norse', 'latin'):\n"
        "    print(ep.draw_names({'culture': c, 'era': 'preindustrial'}, 4, random.Random('pin-' + c)))\n"
        "print(repr(ep.engine_person_name(None, 'pin-seed')))\n"
        "print('app.name_registry' in sys.modules)\n"
    )
    EXPECTED = [
        "5909dea28a8ccd3993efbe934ec937f5ed93336460f18713db9a499794762f74",
        "['Matilda Forester', 'Gareth Radley', 'Gwenllian Colley', 'Odo Sallow']",
        "['Kosuke Murakami', 'Yae Tamura', 'Kenta Kato', 'Kotone Hasegawa']",
        "['Thordis Snorrisdottir', 'Bjorn Thorvaldsson', 'Frida Einarsdottir', 'Ragnar Hakonsson']",
        "['Flavia Vettia', 'Fabia Licinia', 'Vitus Sulpicius', 'Servius Marcius']",
        "'Lionel'",
    ]

    def _here(self) -> list[str]:
        import hashlib

        from app import example_pools as ep
        from app import name_registry as nr

        nr.registries()  # loaded and cached before the draws
        lines = [hashlib.sha256(repr(ep._NAMES).encode("utf-8")).hexdigest()]
        for c in ("common", "japanese", "norse", "latin"):
            lines.append(str(ep.draw_names({"culture": c, "era": "preindustrial"}, 4, random.Random("pin-" + c))))
        lines.append(repr(ep.engine_person_name(None, "pin-seed")))
        return lines

    def test_a_fresh_process_without_the_registry_draws_the_pinned_names(self):
        out = subprocess.run([sys.executable, "-I", "-c", self.PIN_SCRIPT, str(ROOT)], capture_output=True,
                             text=True, check=True, timeout=120).stdout.splitlines()
        self.assertEqual(out[:-1], self.EXPECTED)
        self.assertEqual(out[-1], "False", "example_pools must not import name_registry")

    def test_after_importing_the_registry_the_draws_are_the_same(self):
        self.assertEqual(self._here(), self.EXPECTED)


class RegistryFiles(unittest.TestCase):
    def test_every_file_is_utf8_lf_valid_json_sorted_and_without_duplicates(self):
        files = sorted(NAMES_DIR.glob("*.json"))
        self.assertGreaterEqual(len(files), 10)
        for path in files:
            raw = path.read_bytes()
            self.assertNotIn(b"\r", raw, path.name)
            text = raw.decode("utf-8")
            data = json.loads(text)
            self.assertEqual(path.stem, data["id"])
            lists = [data["given"]["female"], data["given"]["male"], data.get("family", [])]
            lists += list((data.get("first") or {}).values())
            for names in lists:
                self.assertEqual(names, sorted(names), path.name)
                self.assertEqual(len(names), len({n.lower() for n in names}), path.name)
            for line in text.splitlines():
                self.assertIsNone(OTHER_SETTINGS.search(line), f"{path.name}: {line}")

    def test_every_file_names_its_source_and_licence(self):
        for path in sorted(NAMES_DIR.glob("*.json")):
            data = json.loads(path.read_text(encoding="utf-8"))
            for key in ("source", "licence", "cultures", "eras", "order", "family_rule"):
                self.assertTrue(data.get(key), f"{path.name}: {key}")


class Registries(unittest.TestCase):
    def setUp(self):
        from app import name_registry as nr

        nr.clear_caches()
        self.nr = nr

    def test_every_registry_loads_and_meets_the_size_target(self):
        regs = self.nr.registries()
        ids = {r["id"] for r in regs}
        for need in ("common_medieval", "english_early_modern", "english_industrial", "modern_census",
                     "post_collapse", "norse", "latin_roman", "slavic_east", "arabic", "japanese", "chinese",
                     "fantasy_vale", "future_core"):
            self.assertIn(need, ids)
        for reg in regs:
            for sex in ("female", "male"):
                self.assertGreaterEqual(len(reg["given"][sex]), GIVEN_TARGET, f"{reg['id']} {sex}")
            rule = reg["family_rule"]
            if rule == "none":
                continue
            seconds = self.nr.family_names(reg["cultures"][0], reg["eras"][0])
            target = SMALL_FAMILY_TARGET if reg.get("small_family_stock") else FAMILY_TARGET
            if rule == "patronymic":
                target = GIVEN_TARGET
            self.assertGreaterEqual(len(seconds), target, reg["id"])

    def test_no_empty_whitespace_or_duplicate_names(self):
        for reg in self.nr.registries():
            lists = [reg["given"]["female"], reg["given"]["male"], reg["family"]]
            for names in lists:
                self.assertEqual(len(names), len({n.lower() for n in names}), reg["id"])
                for name in names:
                    self.assertTrue(name and name == name.strip() and not re.search(r"\s", name), (reg["id"], name))
                    self.assertRegex(name, r"^[A-Z][A-Za-z'\-]*$", reg["id"])

    def test_the_sex_lists_barely_overlap(self):
        for reg in self.nr.registries():
            female = {n.lower() for n in reg["given"]["female"]}
            both = [n for n in reg["given"]["male"] if n.lower() in female]
            self.assertLessEqual(len(both), 10, (reg["id"], both))
            if reg["kind"] == "list":
                self.assertEqual(sorted(both), sorted(reg.get("unisex", [])), reg["id"])

    def test_3000_unique_names_from_one_seed_without_a_fallback_form(self):
        for reg in self.nr.registries():
            names = _draw_3000(reg["id"])
            self.assertEqual(len({n.lower() for n in names}), 3000, reg["id"])
            for name in names:
                self.assertTrue(name, reg["id"])
                self.assertIsNone(FALLBACK.search(name), (reg["id"], name))
                self.assertIsNone(OTHER_SETTINGS.search(name), (reg["id"], name))

    def test_a_household_keeps_its_family_name(self):
        nr = self.nr
        rand = random.Random(3)
        self.assertTrue(nr.draw_full_name(rand, "common", "medieval", "male", (), family="Fletcher").endswith(" Fletcher"))
        self.assertTrue(nr.draw_full_name(rand, "slavic", "", "female", (), family="Petrov").endswith(" Petrova"))
        self.assertTrue(nr.draw_full_name(rand, "polish", "", "female", (), family="Nowicki").endswith(" Nowicka"))
        self.assertTrue(nr.draw_full_name(rand, "chinese", "", "female", (), family="Wang").startswith("Wang "))
        roman_man = nr.draw_full_name(rand, "latin", "ancient", "male", (), family="Cornelius")
        self.assertEqual(roman_man.split()[1], "Cornelius")
        self.assertEqual(len(roman_man.split()), 3)
        roman_woman = nr.draw_full_name(rand, "latin", "ancient", "female", (), family="Cornelius")
        self.assertTrue(roman_woman.startswith("Cornelia "))

    def test_second_name_rules(self):
        nr = self.nr
        self.assertTrue(all(n.endswith("sdottir") for n in nr.family_names("norse", "", "female")))
        self.assertTrue(all(n.endswith("son") for n in nr.family_names("norse", "", "male")))
        arabic = nr.family_names("arabic", "", "female")
        self.assertTrue(any(n.startswith("bint ") for n in arabic))
        self.assertTrue(any(" " not in n for n in arabic))
        self.assertIn("Petrova", nr.family_names("slavic", "", "female"))
        self.assertIn("Belskaya", nr.family_names("slavic", "", "female"))
        self.assertEqual(nr.render("chinese", "Meilin", "Wang"), "Wang Meilin")
        self.assertEqual(nr.render("latin", "Rufus", "Cornelius", first="Lucius"), "Lucius Cornelius Rufus")
        self.assertEqual(nr.render("common", "Agnes", "Fletcher"), "Agnes Fletcher")

    def test_used_names_are_never_returned(self):
        nr = self.nr
        rand = random.Random(9)
        first = nr.draw_full_name(rand, "common", "medieval", "female", ())
        rand = random.Random(9)
        second = nr.draw_full_name(rand, "common", "medieval", "female", {first.lower()})
        self.assertNotEqual(first, second)
        # A household whose family is spent: every given name already taken.
        reg = nr.registry("japanese")
        used = {f"{g} Sato" for g in reg["given"]["male"]}
        self.assertEqual(nr.draw_full_name(random.Random(1), "japanese", "", "male", used, family="Sato"), "")

    def test_registry_for_falls_back_culture_then_era_then_common(self):
        nr = self.nr
        rf = lambda c, e="": nr.registry_for(c, e)["id"]  # noqa: E731
        self.assertEqual(rf("common", "preindustrial"), "common_medieval")
        self.assertEqual(rf("common", "medieval"), "common_medieval")
        self.assertEqual(rf("common", "early modern"), "english_early_modern")
        self.assertEqual(rf("common", "industrial"), "english_industrial")
        self.assertEqual(rf("common", "early industrial"), "english_industrial")
        self.assertEqual(rf("modern", "modern"), "modern_census")
        self.assertEqual(rf("modern", "future"), "modern_census")  # culture first
        self.assertEqual(rf("japanese", "far_future"), "japanese")  # culture first, whatever the era
        self.assertEqual(rf("slavic"), "slavic_east")
        self.assertEqual(rf("latin", "ancient"), "latin_roman")
        self.assertEqual(rf("unknown-culture", "post_collapse"), "post_collapse")
        self.assertEqual(rf("unknown-culture", "post-apocalyptic"), "post_collapse")
        self.assertEqual(rf("unknown-culture", "far_future"), "future_core")
        self.assertEqual(rf("unknown-culture", "spacefaring"), "future_core")
        self.assertEqual(rf("", "industrial"), "english_industrial")
        self.assertEqual(rf("unknown-culture", "unknown-era"), "common_medieval")
        self.assertEqual(rf("", ""), "common_medieval")
        self.assertEqual(rf("fantasy_stone", "medieval"), "fantasy_stone")

    def test_every_culture_key_of_example_pools_has_a_registry(self):
        from app import example_pools as ep

        for culture in ep._NAMES:
            reg = self.nr.registry_for(culture, "")
            self.assertIn(culture, reg["cultures"], culture)

    def test_caches_clear_and_reload_the_same(self):
        nr = self.nr
        before = nr.given_names("japanese", "", "female")
        nr.clear_caches()
        self.assertEqual(nr.given_names("japanese", "", "female"), before)
        both = nr.given_names("japanese", "")
        self.assertEqual(len(both), len(before) + len(nr.given_names("japanese", "", "male")))


class Determinism(unittest.TestCase):
    SCRIPT = (
        "import random, sys\n"
        "sys.path.insert(0, sys.argv[1])\n"
        "from app import name_registry as nr\n"
        "for reg in nr.registries():\n"
        "    r = random.Random('det-' + reg['id'])\n"
        "    used = set()\n"
        "    for i in range(40):\n"
        "        n = nr.draw_full_name(r, reg['cultures'][0], reg['eras'][0], ('female', 'male')[i % 2], used)\n"
        "        used.add(n.lower())\n"
        "        print(reg['id'], n)\n"
        "    print(reg['id'], 'given', '|'.join(reg['given']['female'][:20]))\n"
    )

    def _run(self, hashseed: str) -> str:
        import os

        env = dict(os.environ, PYTHONHASHSEED=hashseed)
        return subprocess.run([sys.executable, "-c", self.SCRIPT, str(ROOT)], capture_output=True, text=True,
                              check=True, env=env, timeout=120).stdout

    def test_same_seed_same_names_in_this_process(self):
        self.assertEqual(_draw_3000("norse", "s1")[:200], _draw_3000("norse", "s1")[:200])
        self.assertNotEqual(_draw_3000("norse", "s1")[:50], _draw_3000("norse", "s2")[:50])

    def test_same_names_in_fresh_processes_with_different_hash_seeds(self):
        first = self._run("1")
        self.assertTrue(first.strip())
        self.assertEqual(first, self._run("4242"))


if __name__ == "__main__":
    unittest.main()
