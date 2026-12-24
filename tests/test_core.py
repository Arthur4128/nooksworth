import json
import os
import tempfile
import time
import unittest
from unittest import mock
from pathlib import Path

from nooksworth.core import Journal, Move, make_plan

LATER = time.time() + 3600  # pretend an hour has passed, so new test files are "settled"


class TidyTest(unittest.TestCase):
    def setUp(self):
        self._temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self._temporary.cleanup)
        root = Path(self._temporary.name)
        self.folder = root / "Downloads"
        self.folder.mkdir()
        self.journal = Journal(root / "journal")

    def put(self, name, content="x", age=None):
        path = self.folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(content, encoding="utf-8")
        if age is not None:
            os.utime(path, (age, age))
        return path

    def snapshot(self):
        return {
            str(p.relative_to(self.folder)): p.read_bytes()
            for p in self.folder.rglob("*") if p.is_file()
        }

    def plan(self, language="en"):
        return make_plan(self.folder, language, now=LATER)

    def test_planning_changes_nothing(self):
        self.put("a.jpg")
        before = self.snapshot()
        self.plan()
        self.assertEqual(before, self.snapshot())

    def test_sorts_by_type_ignoring_case(self):
        self.put("a.JPG", "1"); self.put("b.pdf", "2"); self.put("c.weird", "3")
        self.assertEqual(self.journal.apply(self.plan()), (3, []))
        self.assertEqual(
            set(self.snapshot()),
            {str(Path("Images/a.JPG")), str(Path("Documents/b.pdf")), str(Path("Others/c.weird"))},
        )

    def test_portuguese_folder_names(self):
        self.put("a.mp4")
        self.assertEqual(self.plan("pt")[0].target.parent.name, "Vídeos")

    def test_leaves_special_files_and_folders_alone(self):
        for name in ("app.lnk", "site.url", "desktop.ini", ".secret", "~$draft.docx",
                     "film.mp4.crdownload", "x.part", "Project/inside.jpg"):
            self.put(name)
        self.assertEqual(self.plan(), [])

    def test_leaves_files_that_are_still_fresh(self):
        self.put("a.jpg")
        self.assertEqual(make_plan(self.folder, "en"), [])

    def test_exact_copies_go_to_duplicates_and_oldest_stays_original(self):
        self.put("photo (1).jpg", "same", age=2000)
        self.put("photo.jpg", "same", age=1000)
        self.put("other.jpg", "diff", age=1000)  # same size, different content
        categories = {m.source.name: m.category for m in self.plan()}
        self.assertEqual(categories, {
            "photo (1).jpg": "duplicates", "photo.jpg": "images", "other.jpg": "images"})

    def test_empty_files_are_not_duplicates(self):
        self.put("a.txt", ""); self.put("b.txt", "")
        self.assertEqual({m.category for m in self.plan()}, {"documents"})

    def test_never_overwrites_an_existing_name(self):
        self.put("Images/a.jpg", "old"); self.put("a.jpg", "new")
        self.journal.apply(self.plan())
        files = self.snapshot()
        self.assertEqual(files[str(Path("Images/a.jpg"))], b"old")
        self.assertEqual(files[str(Path("Images/a (2).jpg"))], b"new")

    def test_target_that_appears_after_planning_is_not_overwritten(self):
        self.put("a.jpg", "new")
        plan = self.plan()
        self.put("Images/a.jpg", "old")
        self.assertEqual(self.journal.apply(plan), (0, ["a.jpg"]))
        self.assertEqual(self.snapshot(), {"a.jpg": b"new", str(Path("Images/a.jpg")): b"old"})

    def test_undo_restores_everything_and_removes_empty_folders(self):
        for number in range(25):
            self.put(f"f{number}.{'jpg' if number % 2 else 'pdf'}", str(number % 7))
        before = self.snapshot()
        moved, _ = self.journal.apply(self.plan())
        self.assertEqual(moved, 25)
        self.assertEqual(self.journal.undo_last(), (25, []))
        self.assertEqual(before, self.snapshot())
        self.assertEqual([p for p in self.folder.iterdir() if p.is_dir()], [])
        self.assertFalse(self.journal.can_undo())

    def test_undo_goes_back_one_tidy_up_at_a_time(self):
        self.put("a.jpg", "1"); self.journal.apply(self.plan())
        self.put("b.jpg", "2"); self.journal.apply(self.plan())
        self.journal.undo_last()
        self.assertEqual(set(self.snapshot()), {str(Path("Images/a.jpg")), "b.jpg"})
        self.journal.undo_last()
        self.assertEqual(set(self.snapshot()), {"a.jpg", "b.jpg"})

    def test_undo_does_not_overwrite_and_can_be_retried(self):
        self.put("a.jpg", "tidied"); self.journal.apply(self.plan())
        blocker = self.put("a.jpg", "newer")
        self.assertEqual(self.journal.undo_last(), (0, ["a.jpg"]))
        self.assertEqual(blocker.read_text(), "newer")
        blocker.rename(self.folder / "b.jpg")
        self.assertEqual(self.journal.undo_last(), (1, []))

    def test_undo_works_after_being_interrupted_halfway(self):
        first, second = self.put("a.jpg", "1"), self.put("b.jpg", "2")
        plan = self.plan()
        record = {"undone": False,
                  "moves": [{"from": str(m.source), "to": str(m.target)} for m in plan]}
        (self.journal.folder / "1.json").write_text(json.dumps(record), encoding="utf-8")
        plan[0].target.parent.mkdir()
        first.rename(plan[0].target)  # the program "crashed" before moving the second file
        self.assertEqual(self.journal.undo_last(), (1, []))
        self.assertTrue(first.exists() and second.exists())

    def test_order_does_not_depend_on_the_clock(self):
        with mock.patch("nooksworth.core.time.time_ns", return_value=5):
            for name in "abcdef":
                self.put(name + ".jpg", name)
                self.journal.apply(self.plan())
        for name in "fedcba":
            self.journal.undo_last()
            self.assertTrue((self.folder / (name + ".jpg")).exists())

    def test_damaged_journal_is_ignored(self):
        (self.journal.folder / "1.json").write_text("{broken", encoding="utf-8")
        self.assertFalse(self.journal.can_undo())
        self.assertEqual(self.journal.undo_last(), (0, []))

    def test_missing_source_is_reported(self):
        gone = self.folder / "gone.jpg"
        plan = [Move(gone, self.folder / "Images" / "gone.jpg", "images")]
        self.assertEqual(self.journal.apply(plan), (0, ["gone.jpg"]))
        self.assertFalse(self.journal.can_undo())


if __name__ == "__main__":
    unittest.main()
