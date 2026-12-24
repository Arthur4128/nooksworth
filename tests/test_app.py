"""Drives the real window against a temporary folder."""
import os
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path

from nooksworth.app import TEXT, App


class WindowTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        self.folder = root / "Downloads"
        self.folder.mkdir()
        for name in ("a.jpg", "b.pdf", "c.mp4"):
            (self.folder / name).write_text(name)
        # Files count as "fresh" for a minute after creation, so relax that here.
        import nooksworth.core as core
        original = core.SETTLE_SECONDS
        core.SETTLE_SECONDS = -5
        self.addCleanup(setattr, core, "SETTLE_SECONDS", original)
        try:
            self.app = App(self.folder, "pt", root / "home")
        except tk.TclError as problem:
            self.skipTest(f"no display: {problem}")
        self.addCleanup(self.app.root.destroy)

    def settle(self):
        limit = time.time() + 10
        while time.time() < limit:
            self.app.root.update()
            if not self.app.busy and self.app.results.empty():
                self.app.draw()
                return
            time.sleep(0.02)
        self.fail("still busy after 10 seconds")

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_look_tidy_and_undo(self):
        self.app.toggle_panel()
        self.settle()
        self.assertEqual(len(self.app.plan), 3)
        self.assertEqual(self.names(), ["a.jpg", "b.pdf", "c.mp4"])  # looking moves nothing
        self.app.tidy()
        self.settle()
        self.assertEqual(self.names(), ["Documentos", "Imagens", "Vídeos"])
        self.assertTrue(self.app.journal_has_undo)
        self.app.undo()
        self.settle()
        self.assertEqual(self.names(), ["a.jpg", "b.pdf", "c.mp4"])

    def test_automatic_tidies_and_undo_switches_it_off(self):
        self.app.toggle_auto()
        self.settle()
        self.assertEqual(self.names(), ["Documentos", "Imagens", "Vídeos"])
        self.app.undo()
        self.settle()
        self.assertFalse(self.app.auto)
        self.assertEqual(self.names(), ["a.jpg", "b.pdf", "c.mp4"])

    def test_missing_folder_shows_a_message_and_recovers(self):
        self.app.folder = self.folder / "nowhere"
        self.app.look()
        self.settle()
        self.assertIn("nowhere", self.app.message)

    def test_both_languages_have_the_same_messages(self):
        self.assertEqual(set(TEXT["pt"]), set(TEXT["en"]))


if __name__ == "__main__":
    unittest.main()
