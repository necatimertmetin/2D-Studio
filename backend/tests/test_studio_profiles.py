import os
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio_config import save_config
from studio_processes import comfy_profile, start_comfy


class StudioProfileTests(unittest.TestCase):
    def test_explicit_profile_skips_probe(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"STUDIO_CONFIG": str(Path(directory) / "config.json")}):
            save_config({"comfyui": {"profile": "nvidia"}})
            with patch("studio_processes.subprocess.run") as run:
                self.assertEqual(comfy_profile("python"), "nvidia")
                run.assert_not_called()

    def test_auto_uses_torch_build(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"STUDIO_CONFIG": str(Path(directory) / "config.json")}):
            with patch("studio_processes.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "amd\n")):
                self.assertEqual(comfy_profile("python"), "amd")
            with patch("studio_processes.subprocess.run", return_value=subprocess.CompletedProcess([], 0, "nvidia\n")):
                self.assertEqual(comfy_profile("python"), "nvidia")

    def test_launch_uses_configured_output_and_arguments(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {"STUDIO_CONFIG": str(Path(directory) / "config.json")}):
            root = Path(directory) / "comfy"
            output = Path(directory) / "output"
            save_config({"comfyui": {"python": str(root / "python"), "launch_args": ["--cpu"]},
                         "storage": {"output_directory": str(output)}})
            with patch("studio_processes.subprocess.Popen") as popen:
                start_comfy(root)
            args = popen.call_args.args[0]
            self.assertEqual(Path(args[0]), root / "python")
            self.assertEqual(args[1:-1], ["-u", "main.py", "--cpu", "--output-directory"])
            self.assertEqual(Path(args[-1]), output)

    def test_legacy_amd_flags_and_llm_mapping_reach_comfy(self):
        with tempfile.TemporaryDirectory() as directory, patch.dict(os.environ, {
            "STUDIO_CONFIG": str(Path(directory) / "config.json"), "COMFY_CACHE": "--cache-none"
        }, clear=True):
            root = Path(directory) / "comfy"
            flags = root / "user/comfy_ek_bayrak.txt"
            flags.parent.mkdir(parents=True)
            flags.write_text("--force-fp16", encoding="utf-8")
            mapping = {"qwen": str(Path(directory) / "model.gguf")}
            save_config({"comfyui": {"profile": "amd"}, "llm": {"model_paths": mapping}})
            with patch("studio_processes.subprocess.Popen") as popen:
                start_comfy(root)
            args = popen.call_args.args[0]
            self.assertIn("--enable-dynamic-vram", args)
            self.assertIn("--disable-pinned-memory", args)
            self.assertIn("--force-fp16", args)
            self.assertEqual(json.loads(popen.call_args.kwargs["env"]["STUDIO_LLM_MODEL_PATHS"]), mapping)
            self.assertEqual(popen.call_args.kwargs["env"]["STUDIO_COMFY_ROOT"], str(root.resolve()))
