"""Opens every drawer in the real window, on temporary folders."""
import sys
import tempfile
import time
import tkinter as tk
import unittest
from pathlib import Path

from nooksworth.drawers import DRAWERS, TEXT, DrawerWindow


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class DrawersTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        base = Path(temporary.name).resolve()
        self.folder = base / "work"
        self.folder.mkdir()
        for name in ("IMG 1.jpg", "IMG 2.jpg"):
            (self.folder / name).write_text(name)
        try:
            self.root = tk.Tk()
        except tk.TclError as problem:
            self.skipTest(f"no display: {problem}")
        self.addCleanup(self.root.destroy)
        self.root.withdraw()
        self.w = DrawerWindow(self.root, "pt", base / "home")

    def settle(self):
        limit = time.time() + 20
        while time.time() < limit:
            self.root.update()
            if not self.w.busy:
                return self.w.status.cget("text")
            time.sleep(0.02)
        self.fail("still busy")

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def test_every_drawer_opens_without_an_error(self):
        for name in DRAWERS:
            self.w.open(name)
            self.assertNotIn("Não deu certo", self.settle(), name)

    def test_looking_drawers(self):
        self.w.look_space(self.folder); self.settle()
        self.assertEqual(len(self.w.table.get_children()), 2)
        self.w.look_copies(self.folder); self.settle()
        with (self.folder / "IMG 1.jpg").open():
            self.w.look_locked(self.folder / "IMG 1.jpg"); self.settle()
            self.assertEqual(len(self.w.table.get_children()), 1)

    def test_rename_needs_a_preview_and_can_be_undone(self):
        self.w.open("rename")
        self.w.do_rename()
        self.w.find.set("IMG"); self.w.by.set("Praia")
        self.w.choose_rename(self.folder); self.settle()
        self.assertEqual(self.names(), ["IMG 1.jpg", "IMG 2.jpg"])
        self.w.do_rename(); self.settle()
        self.assertEqual(self.names(), ["Praia 1.jpg", "Praia 2.jpg"])
        self.w.undo_rename(); self.settle()
        self.assertEqual(self.names(), ["IMG 1.jpg", "IMG 2.jpg"])

    def test_time_tunnel(self):
        self.w.open("past")
        self.w.save_version(self.folder); self.settle()
        self.w.bring_back()
        self.assertEqual(self.w.status.cget("text"), TEXT["pt"]["choose_one"])
        self.w.table.focus(self.w.table.get_children()[0])
        self.w.bring_back(); self.settle()
        self.assertEqual(len(list(self.folder.parent.glob("work (*"))), 1)

    def test_awake_switch(self):
        self.w.open("awake")
        self.w.toggle_awake(); self.assertTrue(self.w.awake)
        self.w.toggle_awake(); self.assertFalse(self.w.awake)

    def test_languages_match(self):
        self.assertEqual(set(TEXT["pt"]), set(TEXT["en"]))


if __name__ == "__main__":
    unittest.main()
