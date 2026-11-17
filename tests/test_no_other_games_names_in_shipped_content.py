"""What ships to players carries no other game's or setting's names (TODO g1, 2026-10-24).

A player typing "New Vegas" into their own game is fine; a shipped preset,
example pool, ability template, pack or page text carrying it is not. Code
comments, tests and the showcase docs quote a tester's own game as evidence and
are not checked here.
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# Files whose text reaches a player: content packs and templates, the page, and
# the modules that hold presets, example pools and setting templates.
SHIPPED_DIRS = ("content", "static", "config")
SHIPPED_FILES = (
    "app/example_pools.py",
    "app/setting_templates.py",
    "app/setup_composer.py",
    "app/model_catalog.py",
    "README.md",
)
TEXT_SUFFIXES = {".json", ".js", ".html", ".css", ".md", ".txt", ".py", ".yaml", ".yml", ".toml"}

NAMES = re.compile(
    r"new vegas|deathclaw|vault-?\s?tec|pip-?boy|nuka|brotherhood of steel|power armou?r|super mutant|"
    r"skyrim|elder scrolls|tamriel|hogwarts|middle-earth|tolkien|\bjedi\b|star wars|pok[eé]mon|"
    r"dungeons (?:&|and) dragons|forgotten realms|baldur'?s gate|warhammer 40|cyberpunk 2077|night city|"
    r"mad max|game of thrones|westeros|azeroth|hyrule",
    re.I,
)


def _shipped_files() -> list[Path]:
    files = [ROOT / name for name in SHIPPED_FILES]
    for folder in SHIPPED_DIRS:
        base = ROOT / folder
        if base.is_dir():
            files += [p for p in base.rglob("*") if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES]
    return [p for p in files if p.is_file()]


class NoOtherGamesNames(unittest.TestCase):
    def test_the_shipped_files_are_found(self):
        names = {p.relative_to(ROOT).as_posix() for p in _shipped_files()}
        self.assertIn("static/index.html", names)
        self.assertIn("app/example_pools.py", names)
        self.assertTrue(any(n.startswith("content/") for n in names))

    def test_no_shipped_text_names_another_game_or_setting(self):
        found = []
        for path in _shipped_files():
            text = path.read_text(encoding="utf-8", errors="replace")
            for number, line in enumerate(text.splitlines(), 1):
                hit = NAMES.search(line)
                if hit:
                    found.append(f"{path.relative_to(ROOT).as_posix()}:{number}: {hit.group(0)}")
        self.assertEqual(found, [], "another game's name in text that ships to players")


if __name__ == "__main__":
    unittest.main()
