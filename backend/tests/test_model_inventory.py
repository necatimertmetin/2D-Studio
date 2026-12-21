import io
import json
import tempfile
import unittest
from collections import Counter
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from twod import task_tools


class ModelInventoryTests(unittest.TestCase):
    def test_krea_and_wan_use_registered_paths_without_default_folders(self):
        files = {"checkpoints": ["krea.safetensors"], "text_encoders": ["clip.gguf"],
                 "vae": ["vae.safetensors"], "diffusion_models": ["wan.gguf"],
                 "loras": ["edit/edit.safetensors", "wan/high.safetensors"]}
        requests = Counter()

        def response(url, timeout):
            folder = url.rsplit("/", 1)[-1]
            requests[folder] += 1
            return io.BytesIO(json.dumps(files.get(folder, [])).encode())

        krea = {"c": {"inputs": {"ckpt_name": "krea.safetensors"}},
                "t": {"inputs": {"clip_name": "clip.gguf"}},
                "v": {"inputs": {"vae_name": "vae.safetensors"}}}
        wan = {"u": {"inputs": {"unet_name": "wan.gguf"}},
               "v": {"inputs": {"vae_name": "vae.safetensors"}}}
        with tempfile.TemporaryDirectory() as directory, ExitStack() as stack:
            for obj, name, value in (
                (task_tools.engine, "KOK", Path(directory)), (task_tools.engine, "DUZENLE_MODELLER", {"krea": {"yukle": krea}}),
                (task_tools.engine, "KREA2EDIT", {"edit": ({}, "edit.safetensors")}),
                (task_tools.engine, "MODELLER", {"wan": None, "acik": {"lora": {"high": "high.safetensors"}}}),
                (task_tools, "LLM_MODELLER", {}),
            ):
                stack.enter_context(patch.object(obj, name, value))
            stack.enter_context(patch.object(task_tools.engine, "krea2edit_wf", return_value=krea))
            stack.enter_context(patch.object(task_tools.engine, 'load_saved_i2v_workflow', return_value=wan))
            for name, value in (("lora_files", {}), ("list_image_loras", []), ("chat_character_loras", {})):
                stack.enter_context(patch.object(task_tools, name, return_value=value))
            stack.enter_context(patch("generation.model_files.urllib.request.urlopen", side_effect=response))
            models = task_tools.inventory()["models"]
        self.assertEqual(set(models), {"krea", "edit", "wan", "acik"})
        self.assertTrue(all(count == 1 for count in requests.values()))
