"""The Linux game window runs Chromium without Vulkan (issue 166, 2026-11-05) and without GPU compositing (issue 167).

On Pop!_OS COSMIC (Wayland, no GBM) Qt WebEngine fell back to Vulkan and the
window process grew about 230 MB a second until earlyoom killed it; the
character pop-out only looked like the cause. With Vulkan off the process held
flat at about 600 MB. The window also warns in the launcher log when it passes
WINDOW_MEMORY_WARN_MB.
"""
from __future__ import annotations

import sys
import unittest
from types import SimpleNamespace

import morkyn_app


class VulkanFlagTests(unittest.TestCase):
    def test_linux_adds_the_flag_once_and_keeps_what_was_there(self):
        both = "--disable-features=Vulkan --disable-gpu-compositing"
        self.assertEqual(morkyn_app.linux_chromium_flags("", platform="linux"), both)
        flags = morkyn_app.linux_chromium_flags("--no-sandbox", platform="linux")
        self.assertEqual(flags, "--no-sandbox " + both)
        self.assertEqual(morkyn_app.linux_chromium_flags(flags, platform="linux"), flags)

    def test_the_black_window_flag_is_added_beside_one_already_set(self):
        # 0.11.6 on Pop!_OS COSMIC (issue 167): Vulkan off alone left the window black.
        flags = morkyn_app.linux_chromium_flags("--disable-features=Vulkan", platform="linux")
        self.assertEqual(flags, "--disable-features=Vulkan --disable-gpu-compositing")
        self.assertEqual(morkyn_app.linux_chromium_flags("--disable-gpu-compositing", platform="linux"),
                         "--disable-gpu-compositing --disable-features=Vulkan")

    def test_vulkan_joins_a_disable_features_list_the_player_already_set(self):
        # Chromium keeps only the last --disable-features switch: a second one dropped the player's own.
        flags = morkyn_app.linux_chromium_flags("--disable-features=Foo --no-sandbox", platform="linux")
        self.assertEqual(flags, "--disable-features=Foo,Vulkan --no-sandbox --disable-gpu-compositing")
        self.assertEqual(morkyn_app.linux_chromium_flags(flags, platform="linux"), flags)
        listed = "--disable-features=Foo,Vulkan,Bar --disable-gpu-compositing"
        self.assertEqual(morkyn_app.linux_chromium_flags(listed, platform="linux"), listed)
        # With two lists, the last one is the one Chromium reads.
        self.assertEqual(
            morkyn_app.linux_chromium_flags("--disable-features=Vulkan --disable-features=Foo", platform="linux"),
            "--disable-features=Vulkan --disable-features=Foo,Vulkan --disable-gpu-compositing")

    def test_other_platforms_and_the_escape_hatch_leave_the_flags_alone(self):
        self.assertEqual(morkyn_app.linux_chromium_flags("--no-sandbox", platform="win32"), "--no-sandbox")
        self.assertEqual(morkyn_app.linux_chromium_flags("--no-sandbox", platform="darwin"), "--no-sandbox")
        self.assertEqual(morkyn_app.linux_chromium_flags("", platform="linux", keep_vulkan="1"), "")

    def test_memory_watch_warns_once_past_the_limit(self):
        if morkyn_app.window_rss_mb() is None:
            self.skipTest("no /proc here")
        self.assertGreater(morkyn_app.window_rss_mb(), 0)
        lines: list[str] = []
        thread = morkyn_app.watch_window_memory(lines.append, every=0.01, warn_mb=0)
        self.assertIsNotNone(thread)
        thread.join(timeout=5)
        self.assertFalse(thread.is_alive())
        self.assertEqual(len(lines), 1)
        self.assertIn("MB", lines[0])
        quiet: list[str] = []
        thread = morkyn_app.watch_window_memory(quiet.append, every=0.01, warn_mb=10**9)
        thread.join(timeout=0.2)
        self.assertTrue(thread.is_alive())
        self.assertEqual(quiet, [])

    def test_the_default_limit_is_well_under_what_the_leak_reached(self):
        self.assertLessEqual(morkyn_app.WINDOW_MEMORY_WARN_MB, 2048)
        self.assertGreaterEqual(morkyn_app.WINDOW_MEMORY_WARN_MB, 1024)
        self.assertTrue(sys.platform)


if __name__ == "__main__":
    unittest.main()


class NativePopoutTests(unittest.TestCase):
    """On Linux a tab never opens as a second native window; the page floats it (issue 166)."""

    def test_linux_declines_other_platforms_allow_and_the_env_forces(self):
        self.assertFalse(morkyn_app.native_popouts_supported("linux"))
        self.assertTrue(morkyn_app.native_popouts_supported("win32"))
        self.assertTrue(morkyn_app.native_popouts_supported("darwin"))
        self.assertTrue(morkyn_app.native_popouts_supported("linux", force="1"))

    def test_the_shell_opens_no_window_on_linux(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("Linux only")

        class Boom:
            def create_window(self, *a, **k):
                raise AssertionError("a native pop-out window was created on Linux")

        shell = SimpleNamespace(popouts={}, webview=Boom(), main=None, showing="game", quitting=False, frame_colors={})
        self.assertFalse(morkyn_app.Shell.open_popout(shell, "character"))
        self.assertEqual(shell.popouts, {})
        status = {"native_popouts": morkyn_app.native_popouts_supported()}
        self.assertFalse(status["native_popouts"])

    def test_the_character_sheet_has_a_pop_out_title(self):
        self.assertEqual(morkyn_app.POPOUT_TITLES["character"], "Character")
