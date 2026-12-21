import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio_paths import comfy_root


class ComfyRootTests(unittest.TestCase):
    def test_default_uses_comfyui_next_to_project(self):
        project = Path.cwd() / "studio"
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"STUDIO_CONFIG": str(Path(directory) / "config.json")}, clear=True):
            self.assertEqual(comfy_root(project), (project.parent / "ComfyUI").resolve())

    def test_override_is_independent_of_project(self):
        root = Path.cwd() / "Comfy UI"
        with patch.dict(os.environ, {"STUDIO_COMFY_ROOT": str(root)}):
            self.assertEqual(comfy_root(Path.cwd() / "studio"), root.resolve())

    def test_empty_override_uses_default(self):
        project = Path.cwd() / "studio"
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "STUDIO_COMFY_ROOT": "", "STUDIO_CONFIG": str(Path(directory) / "config.json")
        }):
            self.assertEqual(comfy_root(project), (project.parent / "ComfyUI").resolve())
