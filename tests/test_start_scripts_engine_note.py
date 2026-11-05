"""The start scripts say plainly that the default engine needs llama-cpp-python (playtest #63).

They used to call it "only needed for the built-in GGUF server; MLE and cloud
APIs do not need it", but MLE loads the GGUF with it in-process, so a default
install got fallback turns and no word why.
"""
from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class EngineNoteTests(unittest.TestCase):
    def test_neither_script_says_mle_does_not_need_it(self):
        for name in ("start.sh", "start.bat"):
            text = (ROOT / name).read_text(encoding="ascii")
            self.assertNotIn("MLE and cloud APIs do not need it", text, name)
            self.assertNotIn("MLE and cloud APIs need none of it", text, name)
            self.assertIn("the local model engine", text.lower(), name)

    def test_both_scripts_warn_before_launch_when_the_engine_is_missing(self):
        sh = (ROOT / "start.sh").read_text(encoding="ascii")
        self.assertIn("import llama_cpp", sh)
        self.assertLess(sh.index("import llama_cpp"), sh.index("# --- run ---"))
        self.assertIn("./start.sh --full", sh)
        bat = (ROOT / "start.bat").read_bytes()
        self.assertNotIn(b"\n", bat.replace(b"\r\n", b""))  # still CRLF throughout
        text = bat.decode("ascii")
        self.assertIn('-c "import llama_cpp"', text)
        self.assertLess(text.index(":launch\r\n"), text.index('-c "import llama_cpp"'))
        self.assertIn("start.bat --full", text)


if __name__ == "__main__":
    unittest.main()
