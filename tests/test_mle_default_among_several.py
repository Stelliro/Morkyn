"""The default model name among several GGUFs (issue 165, 2026-11-05).

A second download beside Hermes left the default name resolving to nothing:
the launcher said a model was loading, the opening turn came back as fallback
prose and the player learnt it from the fallback notice. The default now
resolves to the catalog's recommended model when it is one of the files, the
missing-model message names the files when it is not, and the launcher's
start line says what the name resolved to.
"""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.mle import missing_model_detail, resolve_model_path, substitution_note
from app.model_catalog import CATALOG

RECOMMENDED = next(item["file"] for item in CATALOG if item.get("recommended"))


class DefaultAmongSeveralTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.models = Path(self._tmp.name) / "models"
        self.models.mkdir()
        self._env = patch.dict(os.environ, {"MLE_MODEL": "", "MLE_GGUF": ""})
        self._dir = patch("app.mle.models_dir", return_value=self.models)
        self._env.start()
        self._dir.start()

    def tearDown(self):
        self._dir.stop()
        self._env.stop()
        self._tmp.cleanup()

    def _files(self, *names: str) -> list[Path]:
        out = []
        for name in names:
            path = self.models / name
            path.write_bytes(b"GGUF")
            out.append(path)
        return out

    def test_default_name_picks_the_recommended_model_among_several(self):
        hermes, _big = self._files(RECOMMENDED, "Qwen3-30B-A3B-Instruct-2507-UD-Q3_K_XL.gguf")
        self.assertEqual(resolve_model_path("qwen3:8b"), hermes)
        self.assertEqual(resolve_model_path(""), hermes)
        note = substitution_note("qwen3:8b")
        self.assertIn(RECOMMENDED, note)
        self.assertIn("recommended", note)

    def test_several_files_without_the_recommended_one_resolve_to_nothing_and_say_which(self):
        self._files("a-model.gguf", "b-model.gguf")
        self.assertIsNone(resolve_model_path("qwen3:8b"))
        detail = missing_model_detail("qwen3:8b")
        self.assertIn("2 GGUF files", detail)
        self.assertIn("a-model.gguf", detail)
        self.assertIn("b-model.gguf", detail)
        self.assertIn("LLM Settings", detail)

    def test_a_named_model_is_never_swapped_for_the_recommended_one(self):
        self._files(RECOMMENDED, "other.gguf")
        self.assertIsNone(resolve_model_path("qwen3-14b"))
        self.assertNotIn("GGUF files are in", missing_model_detail("qwen3-14b"))

    def test_one_file_still_stands_in_for_the_default(self):
        (only,) = self._files("other.gguf")
        self.assertEqual(resolve_model_path("qwen3:8b"), only)
        self.assertIn("the only GGUF there", substitution_note("qwen3:8b"))

    def test_launcher_line_says_what_the_name_resolved_to(self):
        from app.launcher import _mle_model_label, _mle_start_line

        self.assertEqual(_mle_model_label("qwen3:8b"), "")
        self.assertIn("no GGUF", _mle_start_line("qwen3:8b"))
        self.assertIn("LLM Settings", _mle_start_line("qwen3:8b"))
        self.assertNotIn("loads", _mle_start_line("qwen3:8b"))
        self._files(RECOMMENDED, "other.gguf")
        self.assertEqual(_mle_model_label("qwen3:8b"), f"qwen3:8b ({RECOMMENDED})")
        self.assertEqual(_mle_model_label(RECOMMENDED), RECOMMENDED)
        self.assertEqual(_mle_model_label(RECOMMENDED.removesuffix(".gguf")), RECOMMENDED.removesuffix(".gguf"))


if __name__ == "__main__":
    unittest.main()
