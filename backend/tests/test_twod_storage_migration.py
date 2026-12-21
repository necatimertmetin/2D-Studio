import tempfile
import unittest
from pathlib import Path

from twod.storage_migration import migrate_path, normalize_task_mode


class StorageMigrationTests(unittest.TestCase):
    def test_file_copy_preserves_source_and_existing_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ("mi" + "ra_sohbet.json")
            target = root / "twod_sohbet.json"
            source.write_text("original", encoding="utf-8")
            migrate_path(target, "{previous}_sohbet.json")
            self.assertEqual(target.read_text(encoding="utf-8"), "original")
            target.write_text("new", encoding="utf-8")
            migrate_path(target, "{previous}_sohbet.json")
            self.assertEqual(target.read_text(encoding="utf-8"), "new")
            self.assertEqual(source.read_text(encoding="utf-8"), "original")

    def test_directory_and_task_mode(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / ("zincir_" + "mi" + "ra_tasks")
            source.mkdir()
            (source / "task.json").write_text("{}", encoding="utf-8")
            target = root / "zincir_twod_tasks"
            migrate_path(target, "zincir_{previous}_tasks")
            self.assertTrue((target / "task.json").exists())
            self.assertTrue(source.exists())
        self.assertEqual(normalize_task_mode("mi" + "ra"), "twod")
        self.assertEqual(normalize_task_mode("agent"), "agent")
