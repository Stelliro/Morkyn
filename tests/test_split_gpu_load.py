"""A model larger than the card loads split: some layers on the GPU, the rest in RAM.

Qwen3-30B-A3B UD-Q3_K_XL is 13.8 GB; a 12 GB card has ~9.5 GB free. With every
layer sent to the GPU (the old -1) the load fails.
"""
import os
import unittest
from unittest import mock

from app import mle, model_limits as ml

GB = 1024**3
CARD = {"total_bytes": 12 * GB, "free_bytes": int(9.3 * GB)}
MOE = {
    "kind": "gguf",
    "layers": 48,
    "file_bytes": 13_833_048_480,
    "kv_bytes_per_token": 2 * 48 * 4 * 128 * 2,
    "n_ctx_train": 262144,
    "params_b": 30.5,
}
EIGHT_B = {"kind": "gguf", "layers": 32, "file_bytes": 4_920_733_824, "kv_bytes_per_token": 131072, "n_ctx_train": 131072}


class SplitGpuLoad(unittest.TestCase):
    def test_model_that_fits_keeps_all_layers(self):
        self.assertEqual(ml.gpu_layers_for(EIGHT_B, CARD, 16384), -1)

    def test_larger_model_gets_a_partial_count(self):
        layers = ml.gpu_layers_for(MOE, CARD, 16384)
        self.assertGreater(layers, 0)
        self.assertLess(layers, 48)
        per_layer = MOE["file_bytes"] / 49
        used = layers * per_layer + MOE["kv_bytes_per_token"] * 16384 + ml.runtime_overhead_bytes(16384)
        self.assertLessEqual(used, ml._gpu_budget_bytes(CARD))

    def test_unknown_facts_or_no_gpu_mean_all(self):
        self.assertEqual(ml.gpu_layers_for({}, CARD, 16384), -1)
        self.assertEqual(ml.gpu_layers_for(MOE, None, 16384), -1)

    def test_auto_context_for_a_split_model_holds_the_full_contract(self):
        chosen, why = ml.auto_context_tokens(MOE, CARD)
        self.assertGreaterEqual(chosen, ml.turn_minimum_context())
        self.assertLessEqual(chosen, ml.AUTO_CONTEXT_CEILING)
        self.assertIn("system RAM", why)

    def test_loader_default_uses_the_split_and_a_set_count_wins(self):
        with mock.patch.dict(os.environ, {"AI_RPG_LLAMA_CPP_GPU_LAYERS": "-1"}), \
                mock.patch.object(ml, "model_facts", return_value=MOE), \
                mock.patch.object(ml, "gpu_memory", return_value=CARD):
            self.assertEqual(mle._gpu_layers("x.gguf", 16384), ml.gpu_layers_for(MOE, CARD, 16384))
        with mock.patch.dict(os.environ, {"AI_RPG_LLAMA_CPP_GPU_LAYERS": "20"}):
            self.assertEqual(mle._gpu_layers("x.gguf", 16384), 20)

    def test_shipped_default_with_nothing_set_still_means_all_without_a_path(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("AI_RPG_LLAMA_CPP_GPU_LAYERS", None)
            self.assertEqual(mle._gpu_layers(), -1)


if __name__ == "__main__":
    unittest.main()
