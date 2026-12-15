"""
The pre-made people are the save's own choice, and the Clerk is on by default (Stell, 2026-12-15).

Stell chose "New-game, ON": a toggle on the new-game screen, on by default; every new game made through the
page uses the pre-made people (the census, app/census.py) unless the player turns it off, and old saves keep
playing as they were. And for the Clerk, "On by default"; AI_RPG_CLERK still turns it off.

So census.enabled() is: AI_RPG_CENSUS when it says on or off (the harnesses and the tests); otherwise the open
save's playthrough_options.census_enabled, absent = off. The answer is cached per database file and read again
where the open save changes: Start, a restore or a loaded slot, a rewind, init_db, a failed Start. These tests
hold each of those, the page's default, and one real Start that makes the people of the start city.

Run:  cd tests && PYTHONPATH=.. ../.venv/bin/python -m unittest test_census_switch
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-census-switch-"))
_ENV = isolated_data_env(str(_TMP))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    _ENV.setdefault(_key, str(_TMP / _name))
_ENV.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
_SAVED: dict[str, str | None] = {}
MAP_PRESET, MAP_SEED = "forest_march", 4242
_DBS = [0]


def setUpModule():
    _SAVED.update({k: os.environ.get(k) for k in list(_ENV) + ["AI_RPG_CENSUS", "AI_RPG_DB", "AI_RPG_CLERK"]})
    os.environ.update(_ENV)
    os.environ.pop("AI_RPG_CENSUS", None)
    os.environ.pop("AI_RPG_CLERK", None)
    assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]


def tearDownModule():
    from app import census

    census.forget_save_flag()
    for key, value in _SAVED.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value
    shutil.rmtree(_TMP, ignore_errors=True)


def _setup() -> dict:
    return json.loads((ROOT / "docs" / "showcase" / "thornhallow-setup.json").read_text(encoding="utf-8"))


def _new_db(name: str | None = None) -> Path:
    from app import day_plan, town_grid as tg
    from app.db import init_db

    if name is None:
        _DBS[0] += 1
        name = f"switch-{_DBS[0]}.db"
    path = _TMP / name
    os.environ["AI_RPG_DB"] = str(path)
    tg.clear_caches()
    day_plan.clear_caches()
    init_db()
    return path


def _write_flag(value) -> None:
    """Write (or with None, drop) census_enabled in the open save, behind the cache's back."""
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
        options = json.loads(row[0]) if row and row[0] else {}
        if value is None:
            options.pop("census_enabled", None)
        else:
            options["census_enabled"] = value
        conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('playthrough_options', ?)",
                     (json.dumps(options),))
        conn.commit()


def _cast_count() -> int:
    from app.db import connect

    with connect().closing() as conn:
        try:
            return int(conn.execute("SELECT COUNT(*) FROM cast").fetchone()[0])
        except Exception:
            return 0


def _stored_options() -> dict:
    from app.db import connect

    with connect().closing() as conn:
        row = conn.execute("SELECT value FROM settings WHERE key = 'playthrough_options'").fetchone()
    return json.loads(row[0]) if row and row[0] else {}


@contextlib.contextmanager
def _env(**values):
    with mock.patch.dict(os.environ, {}):
        for key, value in values.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value
        yield


@contextlib.contextmanager
def _start_city_only():
    """write_world for the city the map starts the player in (the same code as the whole world, faster)."""
    from app import census
    from app import town_grid as tg
    from app import town_moves as tm

    real = census.write_world

    def one_city(conn, world, *args, **kwargs):
        located = tg._locate(world, *tm.player_cell(world))
        return real(conn, {**world, "cities": [located[0]] if located else []}, *args, **kwargs)

    with mock.patch.object(census, "write_world", side_effect=one_city):
        yield


class SwitchReadsTheSave(unittest.TestCase):
    def setUp(self):
        from app import census

        census.forget_save_flag()
        _new_db()

    def test_env_on_and_off_override_the_save(self):
        from app import census

        for flag in (True, False, None):
            _write_flag(flag)
            census.forget_save_flag()
            with _env(AI_RPG_CENSUS="on"):
                self.assertTrue(census.enabled(), flag)
            with _env(AI_RPG_CENSUS="off"):
                self.assertFalse(census.enabled(), flag)

    def test_unset_env_reads_the_saves_flag(self):
        from app import census

        _write_flag(True)
        census.forget_save_flag()
        with _env(AI_RPG_CENSUS=None):
            self.assertTrue(census.enabled())
        _write_flag(False)
        census.forget_save_flag()
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())

    def test_an_absent_flag_is_off(self):
        """An old save, or one made under the env switch with no key: off without the env variable."""
        from app import census

        _write_flag(None)
        census.forget_save_flag()
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())
        self.assertEqual(census.DEFAULT_SWITCH, "off")

    def test_census_data_alone_does_not_turn_it_on(self):
        from app import census
        from app.db import connect

        _write_flag(None)
        with connect().closing() as conn:
            conn.execute("INSERT OR REPLACE INTO cast_meta (key, value) VALUES ('world_key', 'seed:1')")
            conn.commit()
        census.forget_save_flag()
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())

    def test_other_env_values_leave_it_to_the_save(self):
        from app import census

        _write_flag(True)
        census.forget_save_flag()
        for raw in ("", "maybe"):
            with _env(AI_RPG_CENSUS=raw):
                self.assertTrue(census.enabled(), raw)

    def test_no_database_file_is_off(self):
        from app import census

        with _env(AI_RPG_CENSUS=None, AI_RPG_DB=str(_TMP / "never-made" / "world.db")):
            self.assertFalse(census.enabled())
            self.assertFalse((_TMP / "never-made" / "world.db").exists())


class TheCache(unittest.TestCase):
    def setUp(self):
        from app import census

        census.forget_save_flag()

    def test_one_read_per_save(self):
        from app import census

        _new_db()
        _write_flag(True)
        census.forget_save_flag()
        with _env(AI_RPG_CENSUS=None), mock.patch.object(census, "_read_save_flag", wraps=census._read_save_flag) as read:
            for _ in range(50):
                self.assertTrue(census.enabled())
        self.assertEqual(read.call_count, 1)

    def test_another_database_path_reads_its_own_answer(self):
        from app import census

        a = _new_db()
        _write_flag(True)
        b = _new_db()
        _write_flag(None)
        with _env(AI_RPG_CENSUS=None):
            os.environ["AI_RPG_DB"] = str(a)
            self.assertTrue(census.enabled())
            os.environ["AI_RPG_DB"] = str(b)
            self.assertFalse(census.enabled())
            os.environ["AI_RPG_DB"] = str(a)
            self.assertTrue(census.enabled())

    def test_init_db_forgets(self):
        from app import census
        from app.db import init_db

        _new_db()
        _write_flag(False)
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())
            _write_flag(True)
            self.assertFalse(census.enabled())  # cached: the write went behind its back
            init_db()
            self.assertTrue(census.enabled())

    def test_import_world_reads_the_restored_save(self):
        """A restore (import_world; a loaded slot and a full-snapshot rewind go the same way)."""
        from app import census, world

        _new_db()
        world.start_playthrough({"player_name": "Ada", "start_location": "Ashford", "census_enabled": True,
                                 "special_ability_origin": "none"})
        with _env(AI_RPG_CENSUS="off"):
            exported = world.export_world()
        _new_db()
        world.start_playthrough({"player_name": "Bo", "start_location": "Ashford", "special_ability_origin": "none"})
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())
            with mock.patch.object(census, "import_slot") as imported:
                world.import_world(exported)
            self.assertTrue(census.enabled())
            imported.assert_not_called()  # the export (env off) carried no census to import
        self.assertTrue(_stored_options().get("census_enabled"))

    def test_load_campaign_slot_reads_the_loaded_save(self):
        from app import census, world

        _new_db()
        world.start_playthrough({"player_name": "Ada", "start_location": "Ashford", "census_enabled": True,
                                 "special_ability_origin": "none"})
        with _env(AI_RPG_CENSUS="off"):
            world.save_campaign_slot("switch-slot")
        world.start_playthrough({"player_name": "Bo", "start_location": "Ashford", "special_ability_origin": "none"})
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())
            with _env(AI_RPG_CENSUS="off"):
                world.load_campaign_slot("switch-slot")
            self.assertTrue(census.enabled())

    def test_a_rewind_reads_the_rewound_settings(self):
        from app import census, world
        from app.db import connect

        _new_db()
        world.start_playthrough({"player_name": "Ada", "start_location": "Ashford", "special_ability_origin": "none"})
        options = _stored_options()
        with _env(AI_RPG_CENSUS=None):
            self.assertFalse(census.enabled())
            with connect().closing() as conn:
                snapshot = {
                    "format": "ai-rpg-delta-v1",
                    "rows": {"settings": [{"key": "playthrough_options",
                                           "value": json.dumps({**options, "census_enabled": True})}]},
                    "max_ids": {},
                }
                conn.execute("INSERT INTO turn_snapshots (turn, snapshot) VALUES (?, ?)", (1, json.dumps(snapshot)))
                conn.commit()
            world.rewind_last_turn()
            self.assertTrue(census.enabled())

    def test_a_failed_start_forgets_its_answer(self):
        from app import census, world

        _new_db()
        world.start_playthrough({"player_name": "Ada", "start_location": "Ashford", "census_enabled": True,
                                 "special_ability_origin": "none"})
        real = world._set_setting

        def fail_on_options(conn, key, value):
            if key == "playthrough_options":
                raise RuntimeError("disk full")
            return real(conn, key, value)

        with _env(AI_RPG_CENSUS=None):
            self.assertTrue(census.enabled())
            with mock.patch.object(world, "_set_setting", side_effect=fail_on_options):
                with self.assertRaises(RuntimeError):
                    world.start_playthrough({"player_name": "Bo", "start_location": "Ashford",
                                             "census_enabled": False, "special_ability_origin": "none"})
            # The failed Start rolled back: the save on disk is still the first one, and so is the answer.
            self.assertTrue(census.enabled())


class StartWritesTheChoice(unittest.TestCase):
    def setUp(self):
        from app import census

        census.forget_save_flag()

    def _start(self, census_value, *, env=None, people=False) -> dict:
        from app import census, world

        _new_db()
        setup = _setup()
        setup.pop("census_enabled", None)
        if census_value is not None:
            setup["census_enabled"] = census_value
        seen: dict = {}
        real = census.on_new_game

        def watch():
            seen["enabled_at_census"] = census.enabled()
            return real() if people else None

        with _env(AI_RPG_CENSUS=env), contextlib.ExitStack() as stack:
            if people:
                from api_bridge_playtest import roll_world_map

                setup = roll_world_map(setup, MAP_PRESET, MAP_SEED)
                stack.enter_context(_start_city_only())
            stack.enter_context(mock.patch.object(census, "on_new_game", side_effect=watch))
            world.start_playthrough(setup)
            seen["enabled_after"] = census.enabled()
        return seen

    def test_a_start_with_the_toggle_on_makes_the_people(self):
        seen = self._start(True, people=True)
        self.assertTrue(seen["enabled_at_census"])
        self.assertTrue(seen["enabled_after"])
        self.assertTrue(_stored_options().get("census_enabled"))
        self.assertGreater(_cast_count(), 0)

    def test_a_start_with_the_toggle_off_makes_none(self):
        seen = self._start(False)
        self.assertNotIn("enabled_at_census", seen)  # on_new_game is not even called
        self.assertFalse(seen["enabled_after"])
        self.assertIs(_stored_options().get("census_enabled"), False)
        self.assertEqual(_cast_count(), 0)

    def test_a_start_without_the_option_makes_none(self):
        """The API and the harnesses send no key: off, as before."""
        seen = self._start(None)
        self.assertNotIn("enabled_at_census", seen)
        self.assertFalse(seen["enabled_after"])
        self.assertFalse(_stored_options().get("census_enabled"))
        self.assertEqual(_cast_count(), 0)

    def test_a_start_that_follows_a_census_save_reads_its_own_choice(self):
        self._start(True)
        seen = self._start(False)
        self.assertFalse(seen["enabled_after"])

    def test_the_env_wins_and_the_flag_is_still_written(self):
        seen = self._start(True, env="off")
        self.assertNotIn("enabled_at_census", seen)
        self.assertTrue(_stored_options().get("census_enabled"))
        with _env(AI_RPG_CENSUS=None):
            from app import census

            self.assertTrue(census.enabled())
        seen = self._start(None, env="on")
        self.assertTrue(seen["enabled_at_census"])
        self.assertFalse(_stored_options().get("census_enabled"))

    def test_the_setup_request_carries_it(self):
        from app.main import SetupRequest

        self.assertFalse(SetupRequest().model_dump()["census_enabled"])
        self.assertTrue(SetupRequest(**{"census_enabled": True}).model_dump()["census_enabled"])
        self.assertTrue(SetupRequest.model_validate({"census_enabled": "true"}).model_dump()["census_enabled"])


class ThePage(unittest.TestCase):
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "static" / "app.js").read_text(encoding="utf-8")

    def _fieldset(self) -> str:
        found = re.search(r'<fieldset class="toggleSet"[^>]*>\s*<legend>Pre-made people</legend>.*?</fieldset>',
                          self.html, re.S)
        self.assertIsNotNone(found)
        return found.group(0)

    def test_the_toggle_is_on_by_default(self):
        block = self._fieldset()
        self.assertRegex(block, r'name="census_enabled" value="true" checked')
        self.assertRegex(block, r'name="census_enabled" value="false" />')
        self.assertNotRegex(block, r'value="false" checked')

    def test_it_sits_in_the_rules_tab_beside_ironman(self):
        rules = self.html.index('id="setupBlockRules"')
        checks = self.html.index('id="setupBlockChecks"')
        at = self.html.index('name="census_enabled"')
        self.assertTrue(rules < at < checks)
        self.assertLess(self.html.index('name="ironman_mode"'), at)

    def test_the_line_under_it_says_what_it_does_and_costs(self):
        info = re.search(r"census_enabled: \{\s*description: \"([^\"]+)\"", self.js)
        self.assertIsNotNone(info)
        self.assertIn("made when the game starts", info.group(1))
        self.assertIn("half a minute", info.group(1))

    def test_the_start_payload_and_the_snapshot_send_it(self):
        self.assertIn('census_enabled: boolField(formData, "census_enabled"),', self.js)
        self.assertRegex(self.js, r'"ironman_mode", "census_enabled"\]\.includes\(name\)\) return boolField')

    def test_the_settings_search_finds_a_radio_set_by_its_legend(self):
        """Seen in a real page on 2026-12-15: searching "pre-made" or "ironman" found nothing, because a radio's
        own label is its option ("On"). The set's name is the legend."""
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        found = re.search(r"function setupFieldMatches\(el, needle\) \{.*?\n\}\n", self.js, re.S)
        self.assertIsNotNone(found)
        script = found.group(0) + """
const setupFieldLabel = () => "On";
const radio = { type: "radio", tagName: "INPUT", value: "true",
  closest: (sel) => (sel === "fieldset" ? { querySelector: () => ({ textContent: "Pre-made people" }) } : null) };
const bare = { type: "radio", tagName: "INPUT", value: "true", closest: () => null };
console.log(JSON.stringify([setupFieldMatches(radio, "pre-made"), setupFieldMatches(radio, "on"),
  setupFieldMatches(radio, "true"), setupFieldMatches(bare, "pre-made")]));
"""
        done = subprocess.run([node, "-e", script], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(done.stdout.strip(), "[true,true,false,false]")

    def test_app_js_parses(self):
        node = shutil.which("node")
        if not node:
            self.skipTest("node is not installed")
        done = subprocess.run([node, "--check", str(ROOT / "static" / "app.js")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)


class ClerkOnByDefault(unittest.TestCase):
    def test_the_mode(self):
        from app import world

        with _env(AI_RPG_CLERK=None):
            self.assertEqual(world._clerk_mode(), "on")
        for raw, mode in (("", "on"), ("on", "on"), ("shadow", "shadow"), ("off", "off"), ("0", "off")):
            with _env(AI_RPG_CLERK=raw):
                self.assertEqual(world._clerk_mode(), mode, raw)

    def test_a_take_is_applied_with_the_variable_unset(self):
        from app import clerk, clerk_read, clerk_scene, llm, world
        from app.db import connect

        _new_db()
        world.start_playthrough({"player_name": "Juno Vasquez", "start_location": "Rustwater",
                                 "special_ability_origin": "none", "dice_checks_enabled": False})
        with connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            clerk.hold(conn, "place", here, "multi-tool", 1)
            conn.commit()

        def gen(context, model_input):
            text = "You pick up the multi-tool and pocket it."
            return {
                "scene_plan": {"goal": "act", "focus_points": []},
                "narration_segments": [{"label": "scene", "text": text}],
                "narration": text,
                "player": {},
                "self_check": {"passed": True, "issues_found": [], "corrections_made": []},
                "turn_summary": "a beat",
                "scene_focus": "action",
                "scene_cast": {"present": [], "interacting": [], "off": []},
                "_interpreter_pending": {"config": {}},
                "_model_trace": [],
                "_model_usage": [],
            }

        clerk_read.ASK_OVERRIDE[0] = lambda phase, prompt, max_tokens: "yes"
        clerk_scene.ASK_OVERRIDE[0] = lambda phase, prompt, max_tokens: "none"
        try:
            with _env(AI_RPG_CLERK=None, AI_RPG_CENSUS=None), \
                    mock.patch.object(world, "generate_turn", side_effect=gen), \
                    mock.patch.object(llm, "_chat_content", return_value="No"):
                world.play_turn("I pick up the multi-tool.")
        finally:
            clerk_read.ASK_OVERRIDE[0] = None
            clerk_scene.ASK_OVERRIDE[0] = None
        with connect().closing() as conn:
            held = {r["name"]: r["quantity"] for r in conn.execute("SELECT name, quantity FROM inventory WHERE quantity > 0")}
            left = {h["item_name"]: int(h["qty"]) for h in clerk.holdings_of(conn, "place", here)}
        self.assertEqual(sum(q for name, q in held.items() if "multi-tool" in name), 1, held)
        self.assertEqual(left.get("multi-tool", 0), 0, left)


if __name__ == "__main__":
    unittest.main()
