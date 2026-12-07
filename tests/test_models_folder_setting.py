"""The models folder can be chosen in Settings, and the settings window offers it.

Stell (2026-12-07): "theres no way to browse the file or directory, or type it in,
the location of the models", and the "LLM details" button moves up beside Hard
response tokens as "LLM Configuration".
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import launcher_prefs, mle  # noqa: E402


class ModelsFolderSetting(unittest.TestCase):
    def test_empty_means_the_default_folder(self):
        env = launcher_prefs.prefs_to_env({**launcher_prefs.default_prefs(), "mle_models_dir": "  "})
        self.assertIsNone(env["MORKYN_MODELS_DIR"])
        root = Path(tempfile.mkdtemp(prefix="morkyn-root-"))
        with mock.patch.dict(os.environ, {"MORKYN_MODELS_DIR": ""}), mock.patch("app.paths.ROOT", root):
            self.assertEqual(mle.models_dir(), root / "LLM")

    def test_a_chosen_folder_is_where_models_are_found_and_downloaded(self):
        folder = tempfile.mkdtemp(prefix="morkyn-models-folder-")
        env = launcher_prefs.prefs_to_env({**launcher_prefs.default_prefs(), "mle_models_dir": f" {folder} "})
        self.assertEqual(env["MORKYN_MODELS_DIR"], folder)
        with mock.patch.dict(os.environ, {"MORKYN_MODELS_DIR": folder}):
            from app import model_catalog

            self.assertEqual(mle.models_dir(), Path(folder))
            self.assertEqual(model_catalog.status()["folder"], folder)


class DefaultLlmFolder(unittest.TestCase):
    """Stell (2026-12-07): "default install location for models is in the root folder as LLM
    or somewhere else easily accessable"."""

    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="morkyn-home-"))
        self.env = mock.patch.dict(os.environ, {"MORKYN_MODELS_DIR": "", "XDG_DATA_HOME": str(self.home / ".local" / "share")})
        self.env.start()
        self.homepatch = mock.patch("pathlib.Path.home", return_value=self.home)
        self.homepatch.start()

    def tearDown(self):
        self.homepatch.stop()
        self.env.stop()

    def test_beside_the_game_it_is_the_llm_folder_in_the_root(self):
        root = self.home / "Games" / "Morkyn"
        with mock.patch("app.paths.ROOT", root):
            self.assertEqual(mle.default_models_dir(), root / "LLM")

    def test_a_linux_install_with_a_hidden_home_gets_a_visible_folder(self):
        root = self.home / ".local" / "share" / "morkyn"
        root.mkdir(parents=True)
        with mock.patch("app.paths.ROOT", root):
            self.assertEqual(mle.default_models_dir(), self.home / "Morkyn" / "LLM")

    def test_models_in_the_old_folder_are_moved_once_and_still_found(self):
        root = self.home / "game"
        old = root / "data" / "mle-models"
        old.mkdir(parents=True)
        (old / "hermes.gguf").write_bytes(b"model")
        (old / "qwen.gguf.part").write_bytes(b"half")
        (old / "notes.txt").write_text("mine")
        with mock.patch("app.paths.ROOT", root):
            folder = mle.models_dir()
            self.assertEqual(folder, root / "LLM")
            self.assertEqual((folder / "hermes.gguf").read_bytes(), b"model")
            self.assertEqual((folder / "qwen.gguf.part").read_bytes(), b"half")
            self.assertFalse((old / "hermes.gguf").exists())
            self.assertTrue((old / "notes.txt").exists())  # only models move
            self.assertIn(str(folder), (old / "MOVED_TO_LLM_FOLDER.txt").read_text(encoding="utf-8"))
            self.assertEqual(mle._named_model_file("hermes"), folder / "hermes.gguf")

    def test_a_name_already_taken_in_the_new_folder_is_left_and_still_found(self):
        root = self.home / "game2"
        old = root / "data" / "mle-models"
        old.mkdir(parents=True)
        (old / "a.gguf").write_bytes(b"old")
        (old / "b.gguf").write_bytes(b"b")
        (root / "LLM").mkdir()
        (root / "LLM" / "a.gguf").write_bytes(b"new")
        with mock.patch("app.paths.ROOT", root):
            mle.models_dir()
            self.assertEqual((root / "LLM" / "a.gguf").read_bytes(), b"new")
            self.assertEqual((old / "a.gguf").read_bytes(), b"old")
            (root / "LLM" / "b.gguf").unlink()  # as if b had stayed behind on another drive
            os.replace(old / "a.gguf", old / "b.gguf")
            self.assertEqual(mle._named_model_file("b"), old / "b.gguf")


class SettingsWindow(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")

    def test_llm_configuration_sits_after_hard_response_tokens(self):
        self.assertNotIn("LLM details", self.html)
        hard = self.html.index('name="hard_response_tokens"')
        button = self.html.index('id="settingsOpenLlm"')
        actions = self.html.index('class="appSettingsActions"')
        self.assertLess(hard, button)
        self.assertLess(button, actions)
        self.assertIn(">LLM Configuration</button>", self.html)

    def test_model_file_and_folder_can_be_typed_or_browsed(self):
        for marker in ('name="mle_models_dir"', 'id="settingsBrowseModelsDir"', 'id="settingsBrowseModelFile"'):
            self.assertIn(marker, self.html)
        interact = (ROOT / "static" / "ui" / "interact.js").read_text(encoding="utf-8")
        self.assertIn('mle: ["mle_model", "mle_models_dir"]', interact)


if __name__ == "__main__":
    unittest.main()
