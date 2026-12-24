import os
import socket
import sys
import tempfile
import unittest
from pathlib import Path

from nooksworth import tools
from nooksworth.core import Journal

on_windows = unittest.skipUnless(sys.platform == "win32", "Windows only")


class ToolsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.folder = self.root / "work"
        self.folder.mkdir()

    def put(self, name, content="x"):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_biggest_files_skips_dependency_folders(self):
        self.put("small.txt", "1"); self.put("sub/big.txt", "1" * 500)
        self.put("node_modules/huge.js", "1" * 900)
        found = tools.biggest_files(self.folder)
        self.assertEqual([(s, p.name) for s, p in found], [(500, "big.txt"), (1, "small.txt")])

    def test_duplicate_groups(self):
        self.put("a.bin", "same"); self.put("sub/b.bin", "same"); self.put("c.bin", "diff")
        groups = tools.duplicate_groups(self.folder, minimum=1)
        self.assertEqual([[p.name for p in paths] for _, paths in groups], [["a.bin", "b.bin"]])

    def test_sizes(self):
        self.assertEqual([tools.human_size(n) for n in (5, 1536, 3 * 1024 ** 3)],
                         ["5 B", "1.5 KB", "3.0 GB"])

    @on_windows
    def test_who_uses_finds_this_program(self):
        path = self.put("open.txt")
        self.assertEqual(tools.who_uses(path), [])
        with path.open():
            self.assertIn(os.getpid(), [pid for pid, _ in tools.who_uses(path)])

    @on_windows
    def test_ports_finds_ours_on_both_protocols(self):
        for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
            with socket.socket(family) as server:
                server.bind((address, 0))
                server.listen()
                port = server.getsockname()[1]
                match = [r for r in tools.listening_ports() if r[0] == port]
            self.assertEqual([(r[1], r[2]) for r in match], [(address, os.getpid())])
            self.assertTrue(match[0][3].lower().startswith("python"))

    @on_windows
    def test_startup_and_awake_can_be_called(self):
        self.assertIsInstance(tools.startup_entries(), dict)
        self.assertTrue(tools.keep_awake(True))
        self.assertTrue(tools.keep_awake(False))

    def test_startup_changes(self):
        memory = self.root / "startup.json"
        self.assertEqual(tools.startup_changes({"A": "1"}, memory), ([], True))
        self.assertEqual(tools.startup_changes({"A": "1"}, memory), ([], False))
        self.assertEqual(tools.startup_changes({"A": "2", "B": "1"}, memory), (["A", "B"], False))

    def test_rename_and_undo(self):
        for name in ("IMG 1.jpg", "IMG 2.jpg", "other.jpg"):
            self.put(name, name)
        plan, skipped = tools.rename_plan(self.folder, "IMG", "Beach", True)
        self.assertEqual([m.target.name for m in plan], ["01 Beach 1.jpg", "02 Beach 2.jpg"])
        self.assertEqual(skipped, [])
        journal = Journal(self.root / "journal")
        self.assertEqual(journal.apply(plan), (2, []))
        self.assertEqual(journal.undo_last(), (2, []))
        self.assertEqual(sorted(os.listdir(self.folder)), ["IMG 1.jpg", "IMG 2.jpg", "other.jpg"])

    def test_rename_leaves_out_conflicts_and_bad_names(self):
        self.put("a1.txt"); self.put("b1.txt")
        plan, skipped = tools.rename_plan(self.folder, "a", "b", False)
        self.assertEqual((plan, skipped), ([], ["a1.txt"]))
        for bad in ("x/y", "..\\", "what?"):
            self.assertEqual(tools.rename_plan(self.folder, "a", bad, False), ([], ["a1.txt"]))

    def test_snapshot_restores_old_version_beside_the_original(self):
        shots = tools.Snapshots(self.root / "home")
        path = self.put("src/código.py", "old"); self.put("copy.py", "old")
        self.assertEqual(shots.take(self.folder), (2, []))
        self.assertEqual(len(list(shots.objects.iterdir())), 1)  # same content, stored once
        path.write_text("new", encoding="utf-8")
        shots.take(self.folder)
        target, count = shots.restore(shots.all()[-1][0])
        self.assertEqual(count, 2)
        self.assertNotEqual(target, self.folder)
        self.assertEqual((target / "src/código.py").read_text(encoding="utf-8"), "old")
        self.assertEqual(path.read_text(encoding="utf-8"), "new")
        again, _ = shots.restore(shots.all()[-1][0])
        self.assertNotEqual(again, target)

    def test_snapshot_reports_large_files_and_refuses_its_own_folder(self):
        shots = tools.Snapshots(self.root / "home")
        shots.BIGGEST = 3
        self.put("big.txt", "12345")
        self.assertEqual(shots.take(self.folder), (0, ["big.txt"]))
        with self.assertRaises(ValueError):
            shots.take(self.root)


if __name__ == "__main__":
    unittest.main()
