import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import main as launcher


class LifecycleTests(unittest.TestCase):
    def test_start_comfy_releases_managed_llm_instead_of_spawning(self):
        center = SimpleNamespace(pending=None)
        with patch.object(launcher, "processes", return_value=[]), \
             patch.object(launcher, "urlopen", side_effect=OSError), \
             patch.object(launcher, "backend_gpu_session", return_value="acik"), \
             patch.object(launcher, "release_gpu_session", return_value=True) as release, \
             patch.object(launcher, "start_comfy") as start, \
             patch.object(launcher, "start_watchdog") as watchdog:
            self.assertTrue(launcher.Center.start(center, "ComfyUI"))
            release.assert_called_once()
            start.assert_not_called()
            watchdog.assert_not_called()

    def test_closed_service_is_not_skipped_due_to_old_health_snapshot(self):
        center = SimpleNamespace(pending=None, health={"Backend": True}, mode=Mock(), refresh=Mock())
        center.mode.currentText.return_value = "local"
        with patch.object(launcher, "processes", return_value=[]), \
             patch.object(launcher, "urlopen", side_effect=OSError), \
             patch.object(launcher, "start_backend") as start:
            self.assertTrue(launcher.Center.start(center, "Backend"))
            start.assert_called_once_with(launcher.COMFY, launcher.ROOT, "local")

    def test_stopping_backend_preserves_comfy_and_watchdog(self):
        backend, comfy, watchdog, llm = [Mock(pid=pid) for pid in range(1, 5)]
        backend.children.return_value = [comfy, watchdog, llm]
        for child in (comfy, watchdog, llm):
            child.children.return_value = []
        services = {"Backend": [backend], "ComfyUI": [comfy], "Bekçi": [watchdog]}
        with patch.object(launcher, "processes", side_effect=services.get), \
             patch.object(launcher.psutil, "wait_procs", return_value=([], [])):
            launcher.Center.terminate_group("Backend")
        backend.terminate.assert_called_once()
        llm.terminate.assert_called_once()
        comfy.terminate.assert_not_called()
        watchdog.terminate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
