import json
import os
import sys
import studio_config
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from studio_config import check_setup, comfy_python, import_legacy_settings, llm_environment, load_config, output_directory, restore_config_backup, save_config, validate_config
from studio_paths import comfy_root


class StudioConfigTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "config.json"
        self.env = patch.dict(os.environ, {"STUDIO_CONFIG": str(self.path)}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_missing_and_unversioned_config(self):
        self.assertEqual(load_config()["schema_version"], 1)
        root = str(Path(self.temp.name) / "örnek yol")
        self.path.write_text(json.dumps({"comfyui": {"root": root}}), encoding="utf-8")
        self.assertEqual(load_config()["comfyui"]["root"], root)

    def test_invalid_config_fails(self):
        for data in ({"schema_version": 2}, {"comfyui": {"launch_args": [1]}},
                     {"llm": {"gpu_device": ""}}, {"unknown": {}}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                validate_config(data)
        self.path.write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            load_config()

    def test_save_preserves_backup(self):
        before, after = str(Path(self.temp.name) / "önce"), str(Path(self.temp.name) / "sonra")
        save_config({"comfyui": {"root": before}})
        save_config({"comfyui": {"root": after}})
        backup = json.loads(self.path.with_suffix(".json.bak").read_text(encoding="utf-8"))
        self.assertEqual(backup["comfyui"]["root"], before)
        self.assertEqual(load_config()["comfyui"]["root"], after)

    def test_restore_swaps_valid_config_and_backup(self):
        save_config({"comfyui": {"profile": "amd"}})
        save_config({"comfyui": {"profile": "nvidia"}})
        restored = restore_config_backup()
        self.assertEqual(restored["comfyui"]["profile"], "amd")
        self.assertEqual(load_config()["comfyui"]["profile"], "amd")
        save_config(restored)
        self.assertEqual(restore_config_backup()["comfyui"]["profile"], "nvidia")

    def test_restore_preserves_corrupt_config_and_valid_backup(self):
        save_config({"comfyui": {"profile": "amd"}})
        save_config({"comfyui": {"profile": "nvidia"}})
        self.path.write_text("broken", encoding="utf-8")
        with self.assertRaises(ValueError):
            save_config({})
        restore_config_backup()
        self.assertEqual(load_config()["comfyui"]["profile"], "amd")
        invalid = list(self.path.parent.glob("*.invalid"))
        self.assertEqual(len(invalid), 1)
        self.assertEqual(invalid[0].read_text(encoding="utf-8"), "broken")
        self.assertEqual(load_config(self.path.with_suffix(".json.bak"))["comfyui"]["profile"], "amd")

    def test_invalid_or_missing_backup_leaves_current_untouched(self):
        save_config({"comfyui": {"profile": "cpu"}})
        with self.assertRaises(ValueError):
            restore_config_backup()
        self.path.with_suffix(".json.bak").write_text("{", encoding="utf-8")
        with self.assertRaises(ValueError):
            restore_config_backup()
        self.assertEqual(load_config()["comfyui"]["profile"], "cpu")

    def test_failed_restore_preserves_both_versions(self):
        save_config({"comfyui": {"profile": "amd"}})
        save_config({"comfyui": {"profile": "nvidia"}})
        write = studio_config._write_config

        def fail_current(data, path):
            if path == self.path:
                raise OSError("write failed")
            write(data, path)

        with patch.object(studio_config, "_write_config", side_effect=fail_current), self.assertRaises(OSError):
            restore_config_backup()
        self.assertEqual(load_config()["comfyui"]["profile"], "nvidia")
        self.assertEqual(load_config(self.path.with_suffix(".json.bak"))["comfyui"]["profile"], "amd")

    def test_environment_wins(self):
        root = Path(self.temp.name)
        save_config({"comfyui": {"root": str(root / "configured"), "python": str(root / "python")},
                     "llm": {"gpu_device": "CUDA0"}})
        with patch.dict(os.environ, {"STUDIO_COMFY_ROOT": str(root / "override"), "STUDIO_LLM_GPU_DEVICE": "Vulkan0"}):
            self.assertEqual(comfy_root(root / "studio"), root / "override")
            self.assertEqual(comfy_python(root), root / "python")
            self.assertNotIn("STUDIO_LLM_GPU_DEVICE", llm_environment())
        self.assertEqual(llm_environment()["STUDIO_LLM_GPU_DEVICE"], "CUDA0")

    def test_output_directory_is_independent_of_root(self):
        root = Path(self.temp.name)
        self.assertEqual(output_directory(root), root / "output")
        save_config({"storage": {"output_directory": str(root / "başka disk")}})
        self.assertEqual(output_directory(root), root / "başka disk")

    def test_import_preserves_existing_choices(self):
        root = Path(self.temp.name)
        with patch.dict(os.environ, {"STUDIO_COMFY_ROOT": str(root / "env"), "STUDIO_LLM_GPU_DEVICE": "CUDA0"}):
            config = import_legacy_settings(root / "studio", {"comfyui": {"root": str(root / "saved")}})
        self.assertEqual(config["comfyui"]["root"], str(root / "saved"))
        self.assertEqual(config["llm"]["gpu_device"], "CUDA0")
        self.assertFalse(self.path.exists())

    def test_model_mappings_round_trip_without_overriding_environment(self):
        model = str(Path(self.temp.name) / "model.gguf")
        mapping = {"qwen38h": model}
        with patch.dict(os.environ, {"STUDIO_LLM_MODEL_PATHS": json.dumps(mapping)}):
            config = import_legacy_settings(Path(self.temp.name) / "studio", {})
        save_config(config)
        self.assertEqual(load_config()["llm"]["model_paths"], mapping)
        self.assertEqual(json.loads(llm_environment()["STUDIO_LLM_MODEL_PATHS"]), mapping)
        with patch.dict(os.environ, {"STUDIO_LLM_MODEL_PATHS": "{}"}):
            self.assertNotIn("STUDIO_LLM_MODEL_PATHS", llm_environment())
        with self.assertRaises(ValueError):
            validate_config({"llm": {"model_paths": {"qwen": "relative.gguf"}}})

    def test_import_detects_existing_python_without_overwriting_choices(self):
        root = Path(self.temp.name)
        (root / "main.py").touch()
        python = root / "venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
        python.parent.mkdir(parents=True)
        python.touch()
        config = import_legacy_settings(root / "studio", {})
        self.assertEqual(config["comfyui"]["root"], str(root.resolve()))
        self.assertEqual(config["comfyui"]["python"], str(python.resolve()))
        chosen = str(root / "custom-python")
        config = import_legacy_settings(root / "studio", {"comfyui": {"python": chosen}})
        self.assertEqual(config["comfyui"]["python"], chosen)
        self.assertFalse(self.path.exists())

    def test_setup_reports_missing_components_without_starting_services(self):
        with patch("studio_config.socket.create_connection", side_effect=OSError):
            checks = check_setup(Path(self.temp.name) / "studio")
        self.assertFalse(next(item for item in checks if item["name"] == "ComfyUI")["ok"])
        self.assertFalse(next(item for item in checks if item["name"] == "ComfyUI bağlantısı (8188)")["ok"])
