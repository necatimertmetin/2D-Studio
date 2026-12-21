import importlib.util
import os
import json
import unittest
from pathlib import Path
from unittest.mock import patch


class LlmPathsTests(unittest.TestCase):
    def test_qwen4_fits_to_device_budget_without_fixed_gpu_layers(self):
        source = Path(__file__).resolve().parents[2] / "comfy_nodes/prompt_translation/translator.py"
        spec = importlib.util.spec_from_file_location("test_cevirici_fit", source)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        args = module.gpu_device_args(module.LLM_MODELLER["qwen4"][3])
        self.assertNotIn("-ngl", args)
        self.assertEqual(args[args.index("-fit") + 1], "on")
        self.assertEqual(args[args.index("-fitt") + 1], "1024")
        self.assertIn("-ngl", module.gpu_device_args({}))

    def test_environment_overrides(self):
        root = Path.cwd() / "test studio"
        env = {
            "STUDIO_COMFY_ROOT": str(root / "comfy"),
            "STUDIO_LLM_SERVER": str(root / "llama-server"),
            "STUDIO_LLM_MODELS": str(root / "models"),
            "STUDIO_LLM_MMPROJ": str(root / "vision.gguf"),
            "STUDIO_LLM_OMNI_MMPROJ": str(root / "audio.gguf"),
            "STUDIO_LLM_GPU_DEVICE": "CUDA0",
        }
        source = Path(__file__).resolve().parents[2] / "comfy_nodes/prompt_translation/translator.py"
        spec = importlib.util.spec_from_file_location("test_cevirici_paths", source)
        module = importlib.util.module_from_spec(spec)
        with patch.dict(os.environ, env):
            spec.loader.exec_module(module)
        self.assertEqual(module.SUNUCU_EXE, root / "llama-server")
        self.assertEqual(module.MODEL.parent, root / "models")
        self.assertEqual(module.MMPROJ, root / "vision.gguf")
        self.assertEqual(module.OMNI_MMPROJ, root / "audio.gguf")
        self.assertEqual(module.GPU_CIHAZ, "CUDA0")
        self.assertEqual(module.LLM_SECIM, root / "comfy/user/zincir_llm.json")
        self.assertEqual(module.ONBELLEK, root / "comfy/user/prompt_cevir_onbellek.json")

    def test_independent_model_and_projection_paths(self):
        root = Path.cwd() / "model paths"
        source = Path(__file__).resolve().parents[2] / "comfy_nodes/prompt_translation/translator.py"
        spec = importlib.util.spec_from_file_location("test_cevirici_mapping", source)
        module = importlib.util.module_from_spec(spec)
        env = {"STUDIO_LLM_MODEL_PATHS": json.dumps({"qwen38h": str(root / "model.gguf")}),
               "STUDIO_LLM_PROJECTION_PATHS": json.dumps({"qwen38h": str(root / "vision.gguf")})}
        with patch.dict(os.environ, env):
            spec.loader.exec_module(module)
        self.assertEqual(module.LLM_MODELLER["qwen38h"][1:3], (root / "model.gguf", root / "vision.gguf"))
