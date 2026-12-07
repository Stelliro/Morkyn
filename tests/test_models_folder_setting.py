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
        with mock.patch.dict(os.environ, {"MORKYN_MODELS_DIR": ""}):
            self.assertEqual(mle.models_dir().parts[-2:], ("data", "mle-models"))

    def test_a_chosen_folder_is_where_models_are_found_and_downloaded(self):
        folder = tempfile.mkdtemp(prefix="morkyn-models-folder-")
        env = launcher_prefs.prefs_to_env({**launcher_prefs.default_prefs(), "mle_models_dir": f" {folder} "})
        self.assertEqual(env["MORKYN_MODELS_DIR"], folder)
        with mock.patch.dict(os.environ, {"MORKYN_MODELS_DIR": folder}):
            from app import model_catalog

            self.assertEqual(mle.models_dir(), Path(folder))
            self.assertEqual(model_catalog.status()["folder"], folder)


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
