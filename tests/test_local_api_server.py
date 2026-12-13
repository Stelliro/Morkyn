"""A server the player runs themselves (KoboldCpp, LM Studio, a gateway) takes no key.

A player asked on 2026-12-13 to connect Mørkyn to KoboldCpp; the API provider
refused every call without a key, while docs/ConnectAPIs.md said the key is
optional for a local gateway.

Run:  .venv/bin/python -m unittest tests.test_local_api_server
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import llm  # noqa: E402

_NO_KEYS = {name: "" for name in ("AI_RPG_API_KEY", "XAI_API_KEY", "OPENAI_API_KEY", "OPENROUTER_API_KEY")}


def _cfg(address: str) -> dict:
    return {"provider": "openai", "api_base_url": address, "api_model": "local", "api_key": ""}


class WhichAddressesAreLocal(unittest.TestCase):
    def test_this_machine_and_the_home_network_are_local(self):
        for address in ("http://localhost:5001/v1", "http://127.0.0.1:5001", "localhost:5001",
                        "http://192.168.1.20:5001/v1", "http://10.0.0.4:1234/v1", "http://[::1]:5001/v1",
                        "http://gaming-pc.local:5001/v1"):
            self.assertTrue(llm.api_address_is_local(address), address)

    def test_a_service_on_the_internet_is_not(self):
        for address in ("https://api.x.ai/v1", "https://api.openai.com/v1", "https://localhost.example.com/v1",
                        "http://8.8.8.8/v1", ""):
            self.assertFalse(llm.api_address_is_local(address), address)


class ALocalServerNeedsNoKey(unittest.TestCase):
    def test_a_turn_is_sent_to_a_local_server_without_a_key(self):
        sent = []

        def fake(req, timeout):
            sent.append(req)
            return {"choices": [{"message": {"content": "The gate creaks."}}]}

        with mock.patch.dict(os.environ, _NO_KEYS), mock.patch.object(llm, "_urlopen_json", fake):
            text = llm._chat_content_openai_compatible(
                _cfg("http://localhost:5001/v1"), "system", "user", 30, 0.7, response_format=None)
        self.assertEqual(text, "The gate creaks.")
        self.assertEqual(sent[0].full_url, "http://localhost:5001/v1/chat/completions")
        self.assertIsNone(sent[0].get_header("Authorization"))

    def test_a_cloud_service_without_a_key_is_still_refused_before_any_request(self):
        def fake(req, timeout):
            raise AssertionError("no request may leave without a key")

        with mock.patch.dict(os.environ, _NO_KEYS), mock.patch.object(llm, "_urlopen_json", fake):
            with self.assertRaises(llm.LlmError) as caught:
                llm._chat_content_openai_compatible(_cfg("https://api.x.ai/v1"), "system", "user", 30, 0.7)
        self.assertIn("needs an API key", str(caught.exception))

    def test_ready_means_a_key_or_a_local_address(self):
        with mock.patch.dict(os.environ, _NO_KEYS):
            self.assertTrue(llm.api_can_connect(_cfg("http://127.0.0.1:5001/v1")))
            self.assertFalse(llm.api_can_connect(_cfg("https://api.x.ai/v1")))
            self.assertTrue(llm.api_can_connect({**_cfg("https://api.x.ai/v1"), "api_key": "xai-test-0000"}))


if __name__ == "__main__":
    unittest.main()
