"""The Linux build leaves libstdc++ and libgcc_s to the system.

A packaged Linux build runs with LD_LIBRARY_PATH on its own _internal folder. When it carried the build
machine's libstdc++ (GLIBCXX 3.4.30), Mesa's Vulkan drivers on a newer system could not load ("version
GLIBCXX_3.4.32 not found") and the Vulkan engine pack saw no AMD or Intel card (0.11.8, 2026-12-13).

Run:  .venv/bin/python -m unittest tests.test_linux_build_system_libs
"""
from __future__ import annotations

import os
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SPEC = (ROOT / "packaging" / "morkyn.spec").read_text(encoding="utf-8")
WORKFLOW = (ROOT / ".github" / "workflows" / "package.yml").read_text(encoding="utf-8")


def spec_names() -> tuple[str, ...]:
    found = re.search(r"^SYSTEM_ONLY_LIBS = \(([^)]*)\)", SPEC, re.M)
    return tuple(re.findall(r'"([^"]+)"', found.group(1))) if found else ()


def kept(binaries: list[tuple[str, str, str]]) -> list[str]:
    """The spec's own filter, run on a list of collected binaries."""
    names = spec_names()
    return [entry[0] for entry in binaries if not os.path.basename(entry[0]).startswith(names)]


class SystemLibsStayOut(unittest.TestCase):
    def test_the_spec_names_both_libraries(self):
        self.assertEqual(set(spec_names()), {"libstdc++.so", "libgcc_s.so"})

    def test_the_filter_is_applied_on_linux_before_the_bundle_is_collected(self):
        applied = SPEC.index("a.binaries = [entry for entry in a.binaries")
        self.assertLess(SPEC.index('sys.platform.startswith("linux")'), applied)
        self.assertLess(applied, SPEC.index("coll = COLLECT("))

    def test_only_those_two_are_dropped(self):
        binaries = [
            ("libstdc++.so.6", "/lib/x86_64-linux-gnu/libstdc++.so.6", "BINARY"),
            ("libgcc_s.so.1", "/lib/x86_64-linux-gnu/libgcc_s.so.1", "BINARY"),
            ("libz.so.1", "/lib/x86_64-linux-gnu/libz.so.1", "BINARY"),
            ("libssl.so.3", "/lib/x86_64-linux-gnu/libssl.so.3", "BINARY"),
            ("lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so", "/usr/lib/python3.12/lib-dynload/_ssl.so", "EXTENSION"),
        ]
        self.assertEqual(kept(binaries), ["libz.so.1", "libssl.so.3", "lib-dynload/_ssl.cpython-312-x86_64-linux-gnu.so"])

    def test_the_build_workflow_fails_a_linux_build_that_carries_them(self):
        self.assertIn(r"grep -E '^(libstdc\+\+|libgcc_s)\.so'", WORKFLOW)


if __name__ == "__main__":
    unittest.main()
