"""One-click local models download whole, resume, and never leave a bad file as a model.

Stell (2026-10-23): "is it possible to add a one click install to a good 8b
model?" app/model_catalog.py downloads a catalog GGUF into MLE's folder. A
5 GB download gets cut; it must resume from its .part file, start over when the
server ignores the range, and drop a file whose SHA-256 does not match instead
of renaming it into place where MLE would load it.
"""
from __future__ import annotations

import errno
import hashlib
import http.server
import os
import ssl
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-model-catalog-")))

from app import model_catalog  # noqa: E402

PAYLOAD = bytes(range(256)) * 9000  # about 2.3 MB: several chunks


class _Handler(http.server.BaseHTTPRequestHandler):
    honour_range = True
    cuts = 0        # this many replies stop halfway and drop the connection
    refusals = 0    # this many requests get a 503 first
    status = 0      # a fixed error status for every request (404 ...)

    def do_GET(self):  # noqa: N802 - http.server's name
        if _Handler.status:
            self.send_error(_Handler.status)
            return
        if _Handler.refusals:
            _Handler.refusals -= 1
            self.send_error(503)
            return
        start = 0
        header = self.headers.get("Range")
        if header and self.honour_range:
            start = int(header.split("=")[1].split("-")[0])
            self.send_response(206)
        else:
            self.send_response(200)
        body = PAYLOAD[start:]
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if _Handler.cuts:
            _Handler.cuts -= 1
            self.wfile.write(body[: len(body) // 2])
            self.wfile.flush()
            self.connection.shutdown(2)  # the cut: the reader gets an IncompleteRead
            return
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class ModelCatalogDownload(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}/model.gguf"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix="morkyn-mle-models-"))
        self._dir = mock.patch.object(model_catalog, "models_dir", lambda: self.folder)
        self._dir.start()
        self.item = {"id": "test", "file": "test.gguf", "size": len(PAYLOAD), "sha256": hashlib.sha256(PAYLOAD).hexdigest()}
        _Handler.honour_range = True
        _Handler.cuts = _Handler.refusals = _Handler.status = 0
        self._waits = mock.patch.object(model_catalog, "WAIT_STEPS", (0.05,))
        self._waits.start()
        model_catalog._CANCEL.pop("test", None)

    def tearDown(self):
        self._waits.stop()
        self._dir.stop()

    # Stell (2026-12-07), after an SSL EOF stopped a download: "we need to ensure stable connection
    # and if cut off pause and wait, as well as ensuring no corruption occurs ... a clear error and
    # a cancel button".
    def test_a_cut_connection_waits_and_carries_on_to_a_whole_file(self):
        _Handler.cuts = 2
        self.assertEqual(model_catalog.download(self.item, self.url).read_bytes(), PAYLOAD)
        self.assertEqual(_Handler.cuts, 0)

    def test_a_busy_server_is_waited_out(self):
        _Handler.refusals = 2
        self.assertEqual(model_catalog.download(self.item, self.url).read_bytes(), PAYLOAD)

    def test_a_missing_file_fails_at_once_with_a_plain_reason(self):
        _Handler.status = 404
        with self.assertRaises(model_catalog.Fatal) as caught:
            model_catalog.download(self.item, self.url)
        self.assertIn("no longer on Hugging Face", str(caught.exception))

    def test_cancel_stops_and_keeps_what_was_fetched(self):
        _Handler.refusals = 10_000  # never comes back: only Cancel ends it
        with mock.patch.object(model_catalog, "WAIT_STEPS", (5,)):
            with mock.patch.object(model_catalog, "entry", lambda _id: dict(self.item)):
                (self.folder / "test.gguf.part").write_bytes(PAYLOAD[:700_000])
                model_catalog._PROGRESS.pop("test", None)
                model_catalog.install("test", url=self.url)
                for _ in range(100):
                    if (model_catalog._PROGRESS.get("test") or {}).get("state") == "waiting":
                        break
                    time.sleep(0.05)
                self.assertEqual(model_catalog._PROGRESS["test"]["state"], "waiting")
                self.assertTrue(model_catalog._PROGRESS["test"]["error"])
                self.assertTrue(model_catalog.cancel("test")["ok"])
                for _ in range(100):
                    if model_catalog._PROGRESS["test"]["state"] == "cancelled":
                        break
                    time.sleep(0.05)
        self.assertEqual(model_catalog._PROGRESS["test"]["state"], "cancelled")
        self.assertEqual((self.folder / "test.gguf.part").read_bytes(), PAYLOAD[:700_000])
        self.assertFalse((self.folder / "test.gguf").exists())

    def test_the_ssl_cut_reads_as_a_cut_connection(self):
        exc = urllib.error.URLError(ssl.SSLEOFError(8, "[SSL: UNEXPECTED_EOF_WHILE_READING] EOF occurred in violation of protocol (_ssl.c:1001)"))
        self.assertTrue(model_catalog._transient(exc))
        self.assertEqual(model_catalog.plain_error(exc), "The connection was cut.")

    def test_a_full_disk_is_not_waited_on(self):
        full = OSError(errno.ENOSPC, "No space left on device")
        self.assertFalse(model_catalog._transient(full))
        self.assertIn("disk is full", model_catalog.plain_error(full))

    def test_a_cut_download_resumes_and_lands_whole(self):
        (self.folder / "test.gguf.part").write_bytes(PAYLOAD[:700_000])
        target = model_catalog.download(self.item, self.url)
        self.assertEqual(target.read_bytes(), PAYLOAD)
        self.assertFalse((self.folder / "test.gguf.part").exists())

    def test_a_server_that_ignores_the_range_starts_over(self):
        _Handler.honour_range = False
        (self.folder / "test.gguf.part").write_bytes(PAYLOAD[:700_000])
        self.assertEqual(model_catalog.download(self.item, self.url).read_bytes(), PAYLOAD)

    def test_a_wrong_checksum_is_removed_not_renamed_into_a_model(self):
        bad = {**self.item, "sha256": "0" * 64}
        with self.assertRaises(model_catalog.Fatal) as caught:
            model_catalog.download(bad, self.url)
        self.assertIn("damaged", str(caught.exception))
        self.assertEqual(list(self.folder.iterdir()), [])

    def _install(self):
        with mock.patch.object(model_catalog, "entry", lambda _id: dict(self.item)), \
                mock.patch.object(model_catalog, "use") as use:
            model_catalog._PROGRESS.pop("test", None)
            result = model_catalog.install("test", wait=True, url=self.url)
        self.assertTrue(result["ok"], result)
        return use

    def test_the_first_model_installed_is_used_straight_away(self):
        # "morkyn requests a model, but doesnt say where it expects it or how to download it" (2026-12-07)
        self._install().assert_called_once_with("test")

    def test_a_later_install_does_not_switch_the_model_in_use(self):
        (self.folder / "mine.gguf").write_bytes(b"x")
        self._install().assert_not_called()

    def test_status_says_whether_any_model_is_on_disk(self):
        with mock.patch("app.launcher_prefs.load_prefs", return_value={}):
            self.assertFalse(model_catalog.status()["any_model"])
            (self.folder / "mine.gguf").write_bytes(b"x")
            self.assertTrue(model_catalog.status()["any_model"])

    def test_every_catalog_entry_is_complete(self):
        for item in model_catalog.CATALOG:
            self.assertTrue(item["file"].endswith(".gguf"), item["id"])
            self.assertRegex(item["sha256"], r"^[0-9a-f]{64}$")
            self.assertGreater(item["size"], 1 << 30)
            self.assertIn("/", item["repo"])
        self.assertEqual(sum(1 for item in model_catalog.CATALOG if item.get("recommended")), 1)


if __name__ == "__main__":
    unittest.main()
