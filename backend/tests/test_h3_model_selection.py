import unittest

from generation import h3


class H3ModelSelectionTests(unittest.TestCase):
    def test_default_is_learned_hq(self):
        self.assertEqual(h3._stage_two("condition", "latent", 123)["unet"]["inputs"]["unet_name"], h3.UNETS["learned_hq"])

    def test_learned_checkpoint_is_selected_without_requantization(self):
        workflow = h3._stage_two("condition", "latent", 123, {"unet": "learned_hq"})
        self.assertEqual(workflow["unet"]["inputs"], {
            "unet_name": h3.UNETS["learned_hq"], "weight_dtype": "default",
        })
        self.assertEqual(workflow["noise"]["inputs"]["noise_seed"], 123)

    def test_unknown_checkpoint_is_rejected(self):
        with self.assertRaises(ValueError):
            h3.select_unet({"unet": "../other.safetensors"})

    def test_memory_optimization_is_opt_in(self):
        default = h3._stage_two("condition", "latent", 123)
        self.assertNotIn("memory", default)
        patched = h3._stage_two("condition", "latent", 123, {"memory_optimization": True})
        self.assertEqual(patched["memory"]["class_type"], "H3MemoryOptimization")
        self.assertEqual(patched["shift"]["inputs"]["model"], ["memory", 0])

    def test_sparse_attention_is_opt_in(self):
        patched = h3._stage_two("condition", "latent", 123, {
            "memory_optimization": True, "sparse_attention": True,
        })
        self.assertEqual(patched["sparse"]["class_type"], "H3SparseAttention")
        self.assertEqual(patched["sparse"]["inputs"]["model"], ["memory", 0])
        self.assertEqual(patched["shift"]["inputs"]["model"], ["sparse", 0])
