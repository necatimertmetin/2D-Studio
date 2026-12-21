import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from generation.model_files import missing_models, registered_lora


class ModelFilesTests(unittest.TestCase):
    def test_local_files_need_no_server(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "models" / "vae" / "model.safetensors"
            path.parent.mkdir(parents=True)
            path.touch()
            with patch("generation.model_files.urllib.request.urlopen") as request:
                self.assertEqual(missing_models(directory, [("vae", path.name)], "http://localhost"), [])
            request.assert_not_called()

    def test_registered_paths_and_missing_files(self):
        with tempfile.TemporaryDirectory() as directory:
            response = io.BytesIO(json.dumps(["nested\\model.safetensors"]).encode())
            with patch("generation.model_files.urllib.request.urlopen", return_value=response) as request:
                missing = missing_models(directory, [("vae", "nested/model.safetensors"), ("vae", "missing.safetensors")], "http://localhost")
            self.assertEqual(missing, [("vae", "missing.safetensors")])
            request.assert_called_once_with("http://localhost/models/vae", timeout=1)

    def test_offline_and_invalid_response_report_missing(self):
        for response in (OSError(), io.BytesIO(b'{"unexpected": true}')):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as directory:
                options = {"side_effect": response} if isinstance(response, OSError) else {"return_value": response}
                with patch("generation.model_files.urllib.request.urlopen", **options):
                    self.assertEqual(missing_models(directory, [("vae", "missing")], "http://localhost"), [("vae", "missing")])

    def test_lora_names_resolve_only_when_unambiguous(self):
        registered = {"loras": {"edit/a.safetensors", "one/b.safetensors", "two/b.safetensors"}}
        self.assertEqual(registered_lora("a.safetensors", "http://localhost", registered), "edit/a.safetensors")
        self.assertIsNone(registered_lora("b.safetensors", "http://localhost", registered))
        self.assertEqual(registered_lora("two/b.safetensors", "http://localhost", registered), "two/b.safetensors")
