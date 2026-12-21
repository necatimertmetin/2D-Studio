import tempfile
import unittest
from pathlib import Path

from studio_processes import archive_watchdog_console


class BekciLogTests(unittest.TestCase):
    def test_small_log_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "watchdog-console.log"
            log.write_bytes(b"previous")
            archive_watchdog_console(log)
            self.assertEqual(log.read_bytes(), b"previous")

    def test_large_log_is_archived_without_deletion(self):
        with tempfile.TemporaryDirectory() as directory:
            log = Path(directory) / "watchdog-console.log"
            with log.open("wb") as output:
                output.truncate(16 * 1024 * 1024)
            archive_watchdog_console(log)
            self.assertFalse(log.exists())
            archives = list(Path(directory).glob("watchdog-console.*.log"))
            self.assertEqual(len(archives), 1)
            self.assertEqual(archives[0].stat().st_size, 16 * 1024 * 1024)
