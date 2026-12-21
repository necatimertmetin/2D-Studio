import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as launcher


class ModeChangeTests(unittest.TestCase):
    def test_local_restarts_running_backend_only(self):
        center = SimpleNamespace(pending=None, stop=Mock())
        with patch.object(launcher, "processes", return_value=[Mock()]):
            launcher.Center.change_mode(center, "local")
        center.stop.assert_called_once_with(["Backend"], restart="Backend", confirm=False, mode_change=True)

    def test_public_declined_restores_selection(self):
        center = SimpleNamespace(pending=None, restore_mode=Mock(), stop=Mock())
        with patch.object(launcher, "processes", return_value=[Mock()]), \
             patch.object(launcher.QMessageBox, "question", return_value=launcher.QMessageBox.StandardButton.No):
            launcher.Center.change_mode(center, "public")
        center.restore_mode.assert_called_once()
        center.stop.assert_not_called()

    def test_public_approved_restarts(self):
        center = SimpleNamespace(pending=None, stop=Mock())
        with patch.object(launcher, "processes", return_value=[Mock()]), \
             patch.object(launcher.QMessageBox, "question", return_value=launcher.QMessageBox.StandardButton.Yes):
            launcher.Center.change_mode(center, "public")
        center.stop.assert_called_once_with(["Backend"], restart="Backend", confirm=False, mode_change=True)

    def test_stopped_backend_is_left_stopped(self):
        center = SimpleNamespace(pending=None, stop=Mock())
        with patch.object(launcher, "processes", return_value=[]):
            launcher.Center.change_mode(center, "local")
        center.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
