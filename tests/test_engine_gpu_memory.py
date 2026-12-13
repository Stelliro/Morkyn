"""A card nvidia-smi does not know is read from the engine itself.

With the Vulkan engine on an AMD or Intel GPU the game had no memory reading,
so every layer was sent to a card of any size (2026-12-13, with the first
Vulkan pack). The device lists below are what the Vulkan engine reported on a
PC with an RTX 4070 Ti and a Ryzen's integrated graphics.

Run:  .venv/bin/python -m unittest tests.test_engine_gpu_memory
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import model_limits as ml  # noqa: E402

GB = 1024 ** 3
CPU = {"name": "CPU", "description": "a processor", "type": 0, "total_bytes": 32 * GB, "free_bytes": 32 * GB}
CARD = {"name": "Vulkan0", "description": "a card with its own memory", "type": 1, "total_bytes": 8 * GB, "free_bytes": 7 * GB}
SHARED = {"name": "Vulkan1", "description": "integrated graphics", "type": 2, "total_bytes": 16 * GB, "free_bytes": 15 * GB}


class TheEngineIsAskedWhenNvidiaSmiHasNoAnswer(unittest.TestCase):
    def setUp(self):
        ml._gpu_cache.update({"at": 0.0, "value": None})
        self.addCleanup(lambda: ml._gpu_cache.update({"at": 0.0, "value": None}))

    def _memory(self, smi, devices):
        with mock.patch.dict("os.environ", {"AI_RPG_MODEL_LIMITS_NO_GPU": ""}), \
                mock.patch.object(ml, "_query_nvidia_smi", return_value=smi), \
                mock.patch.object(ml, "engine_devices", return_value=devices) as asked:
            return ml.gpu_memory(refresh=True), asked

    def test_nvidia_smi_still_answers_first(self):
        value, asked = self._memory({"total_bytes": 12 * GB, "free_bytes": 9 * GB}, [CPU, CARD])
        self.assertEqual(value, {"total_bytes": 12 * GB, "free_bytes": 9 * GB})
        asked.assert_not_called()

    def test_a_card_with_its_own_memory_comes_before_integrated_graphics(self):
        value, _ = self._memory(None, [SHARED, CARD, CPU])
        self.assertEqual(value, {"total_bytes": 8 * GB, "free_bytes": 7 * GB})

    def test_integrated_graphics_alone_are_read(self):
        value, _ = self._memory(None, [SHARED, CPU])
        self.assertEqual(value, {"total_bytes": 16 * GB, "free_bytes": 15 * GB})

    def test_the_processor_is_never_taken_for_a_card(self):
        value, _ = self._memory(None, [CPU])
        self.assertIsNone(value)

    def test_no_engine_installed_is_no_reading(self):
        value, _ = self._memory(None, [])
        self.assertIsNone(value)
        # The real reader, in an environment without llama_cpp, answers [] without raising.
        with mock.patch("importlib.util.find_spec", return_value=None):
            self.assertEqual(ml.engine_devices(), [])


class AModelBiggerThanTheCardIsSplit(unittest.TestCase):
    def test_a_14_gb_model_on_an_8_gb_card_keeps_some_layers_in_ram(self):
        # A 24B model at Q4 beside an 8 GB card: before, no reading meant all layers (-1).
        facts = {"layers": 40, "file_bytes": 14 * GB, "kv_bytes_per_token": 160_000}
        self.assertEqual(ml.gpu_layers_for(facts, None, 16384), -1)
        layers = ml.gpu_layers_for(facts, {"total_bytes": CARD["total_bytes"], "free_bytes": CARD["free_bytes"]}, 16384)
        self.assertGreater(layers, 0)
        self.assertLess(layers, 40)


if __name__ == "__main__":
    unittest.main()
