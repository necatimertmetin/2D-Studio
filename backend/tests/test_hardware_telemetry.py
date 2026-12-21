"""Host counters must work without a ComfyUI/watchdog snapshot."""
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from host_hardware import _wddm_devices
import host_hardware
import host_thermal


class WddmMetricsTests(unittest.TestCase):
    def test_memory_without_engines(self):
        metrics = _wddm_devices({"engines": [], "memory": [
            {"Name": "luid_0x0_0x1_phys_0", "DedicatedUsage": 12 * 2**30, "SharedUsage": 2**30},
            {"Name": "luid_0x0_0x2_phys_0", "DedicatedUsage": 0, "SharedUsage": 0},
            {"Name": "_Total", "DedicatedUsage": 12 * 2**30, "SharedUsage": 2**30},
        ]})
        self.assertEqual(metrics["luid_0x0_0x1_phys_0"]["vram_used_gb"], 12)
        self.assertEqual(metrics["luid_0x0_0x1_phys_0"]["vram_shared_gb"], 1)
        self.assertEqual(metrics["luid_0x0_0x2_phys_0"]["vram_used_gb"], 0)
        self.assertEqual(len(metrics), 2)

    def test_zero_is_a_reading(self):
        metrics = _wddm_devices({"memory": [
            {"Name": "luid_0x0_0x1_phys_0", "DedicatedUsage": "0", "SharedUsage": "0"},
        ]})
        self.assertEqual(metrics["luid_0x0_0x1_phys_0"]["vram_used_gb"], 0)
        self.assertEqual(metrics["luid_0x0_0x1_phys_0"]["vram_shared_gb"], 0)

    def test_missing_is_not_zero(self):
        self.assertEqual(_wddm_devices({"memory": [], "engines": []}), {})

    def test_gpu_engines_are_grouped_per_adapter(self):
        metrics = _wddm_devices({"engines": [
            {"Name": "pid_1_luid_0x0_0x1_phys_0_eng_0_engtype_Compute", "UtilizationPercentage": 35},
            {"Name": "pid_2_luid_0x0_0x1_phys_0_eng_0_engtype_Compute", "UtilizationPercentage": 45},
            {"Name": "pid_3_luid_0x0000_0x0002_phys_0_eng_0_engtype_Compute", "UtilizationPercentage": 17},
        ]})
        self.assertEqual(metrics["luid_0x0_0x1_phys_0"], {"gpu_pct": 80, "gpu_source": "windows_wddm"})
        self.assertEqual(metrics["luid_0x0_0x2_phys_0"], {"gpu_pct": 17, "gpu_source": "windows_wddm"})


class ThermalFallbackTests(unittest.TestCase):
    def test_amd_when_optional_wmi_is_unavailable(self):
        with patch.object(host_thermal, "WINDOWS", True), \
             patch.object(host_thermal.subprocess, "CREATE_NO_WINDOW", 0, create=True), \
             patch.object(host_thermal.subprocess, "check_output", side_effect=OSError), \
             patch.object(host_thermal, "amd_snapshot", return_value={"temperatures": {"GPU": 58, "VRAM": 62}}):
            self.assertEqual(host_thermal.thermal_snapshot(), {"GPU": 58, "VRAM": 62})

    def test_keep_available_wmi_readings_and_fill_missing(self):
        with patch.object(host_thermal, "WINDOWS", True), \
             patch.object(host_thermal.subprocess, "CREATE_NO_WINDOW", 0, create=True), \
             patch.object(host_thermal.subprocess, "check_output", return_value=b'{"Name":"GPU Core","Identifier":"/gpu-amd/0/temperature/0","Value":55}'), \
             patch.object(host_thermal, "amd_snapshot", return_value={"temperatures": {"GPU": 58, "GPU_HOTSPOT": 75}}):
            self.assertEqual(host_thermal.thermal_snapshot(), {"GPU": 55, "GPU_HOTSPOT": 75})


class SharedSamplerTests(unittest.TestCase):
    def test_identical_amd_cards_match_sensors_by_pci_address(self):
        first, second = "luid_0x0_0x1_phys_0", "luid_0x0_0x2_phys_0"
        with (
            patch.object(host_hardware, "_dxgi_adapters", return_value=[
                {"id": first, "name": "Same GPU", "vendor": "AMD"},
                {"id": second, "name": "Same GPU", "vendor": "AMD"},
            ]),
            patch.object(host_hardware, "_windows_video_memory", return_value={
                first: {"pci": "03:00.0"}, second: {"pci": "04:00.0"},
            }),
            patch.object(host_hardware.subprocess, "CREATE_NO_WINDOW", 0, create=True),
            patch.object(host_hardware.subprocess, "check_output", side_effect=OSError),
        ):
            gpus = host_hardware._windows_gpus({"adapters": {
                "04:00.0": {"temperatures": {"GPU": 67}, "gpu_pct": 32},
                "03:00.0": {"temperatures": {"GPU": 47}, "gpu_pct": 0},
            }})
        self.assertEqual([(gpu["gpu_pct"], gpu["temperatures"]["GPU"]) for gpu in gpus], [(0, 47), (32, 67)])

    def test_windows_two_gpus_keep_identity_and_data_separate(self):
        ids = ["luid_0x0_0x1_phys_0", "luid_0x0_0x2_phys_0"]
        with patch.object(host_hardware, "_dxgi_adapters", return_value=[
            {"id": ids[0], "name": "AMD card", "vendor": "AMD", "vram_total_gb": 16},
            {"id": ids[1], "name": "Intel card", "vendor": "Intel"},
        ]), patch.object(host_hardware, "_windows_video_memory", return_value={
            ids[1]: {"vram_shared_gb": 2},
        }), patch.object(host_hardware.subprocess, "CREATE_NO_WINDOW", 0, create=True), patch.object(
            host_hardware.subprocess, "check_output", return_value=b'''{
                    "engines":[{"Name":"pid_1_luid_0x0_0x1_phys_0_eng_0_engtype_Compute","UtilizationPercentage":0},
                               {"Name":"pid_2_luid_0x0_0x2_phys_0_eng_0_engtype_3D","UtilizationPercentage":23}],
                    "memory":[{"Name":"luid_0x0_0x1_phys_0","DedicatedUsage":4294967296}]
                }'''):
            amd, intel = host_hardware._windows_gpus({"temperatures": {"GPU": 61}})
        self.assertEqual((amd["name"], amd["gpu_pct"], amd["vram_used_gb"]), ("AMD card", 0, 4))
        self.assertEqual(amd["temperatures"], {"GPU": 61})
        self.assertEqual((intel["name"], intel["gpu_pct"], intel["vram_shared_gb"]), ("Intel card", 23, 2))
        self.assertNotIn("temperatures", intel)

    def test_native_metrics_survive_unavailable_counters(self):
        gpu_id = "luid_0x0_0x1_phys_0"
        with patch.object(host_hardware.sys, "platform", "win32"), \
             patch.object(host_hardware, "_cpu_name", return_value="Example CPU"), \
             patch.object(host_hardware, "_dxgi_adapters", return_value=[
                 {"id": gpu_id, "name": "AMD card", "vendor": "AMD"}]), \
             patch.object(host_hardware, "amd_snapshot", return_value={"gpu_pct": 0, "gpu_source": "amd_adl", "temperatures": {"GPU": 48}}), \
             patch.object(host_hardware, "_windows_video_memory", return_value={gpu_id: {"vram_used_gb": 0, "vram_source": "windows_wddm_resident"}}), \
             patch.object(host_hardware, "_thermal_next", float("inf")), \
             patch.object(host_hardware, "_thermal", {}), \
             patch.object(host_hardware, "_sample", {}), \
             patch.object(host_hardware.subprocess, "CREATE_NO_WINDOW", 0, create=True), \
             patch.object(host_hardware.subprocess, "check_output", side_effect=OSError):
            host_hardware._collect()
            self.assertEqual(host_hardware._sample["gpu_pct"], 0)
            self.assertEqual(host_hardware._sample["vram_used_gb"], 0)
            self.assertEqual(host_hardware._sample["temperatures"], {"GPU": 48})
            self.assertEqual(host_hardware._sample["cpu_name"], "Example CPU")


if __name__ == "__main__":
    unittest.main()
