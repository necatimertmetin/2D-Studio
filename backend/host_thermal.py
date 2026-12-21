"""Shared optional host temperature sensors."""
import ctypes as C
import json
import subprocess
import sys
import psutil

WINDOWS = sys.platform == 'win32'

def amd_snapshot():
    """Optional read-only AMD driver sensors; no ComfyUI or WMI server needed."""
    # ADL SDK: adl_structures.h, adl_defines.h. Only 64-bit Windows is
    # supported here. Load the driver DLL from System32, not the working dir.
    if C.sizeof(C.c_void_p) != 8:
        return {}
    chars = C.c_char * 256

    class Adapter(C.Structure):
        _fields_ = [("size", C.c_int), ("index", C.c_int), ("udid", chars),
                    ("bus", C.c_int), ("device", C.c_int), ("function", C.c_int),
                    ("vendor", C.c_int), ("name", chars), ("display", chars),
                    ("present", C.c_int), ("exists", C.c_int), ("driver", chars),
                    ("driver_ext", chars), ("pnp", chars), ("os_index", C.c_int)]

    class Sensor(C.Structure):
        _fields_ = [("supported", C.c_int), ("value", C.c_int)]

    class PMLog(C.Structure):
        _fields_ = [("size", C.c_int), ("sensors", Sensor * 256)]

    class MemoryInfo(C.Structure):
        _fields_ = [("size", C.c_longlong), ("type", chars), ("bandwidth", C.c_longlong)]

    result = {}
    ctx = C.c_void_p()
    # Keep callback memory alive until the ADL context is destroyed.
    buffers = []
    try:
        dll = C.WinDLL("atiadlxx.dll", winmode=0x800)
        allocator_type = C.WINFUNCTYPE(C.c_void_p, C.c_int)

        @allocator_type
        def allocate(size):
            buffer = C.create_string_buffer(size)
            buffers.append(buffer)
            return C.addressof(buffer)

        def proc(name, *args):
            f = getattr(dll, name)
            f.argtypes = args
            f.restype = C.c_int
            return f

        create = proc("ADL2_Main_Control_Create", allocator_type, C.c_int, C.POINTER(C.c_void_p))
        destroy = proc("ADL2_Main_Control_Destroy", C.c_void_p)
        count = proc("ADL2_Adapter_NumberOfAdapters_Get", C.c_void_p, C.POINTER(C.c_int))
        info = proc("ADL2_Adapter_AdapterInfo_Get", C.c_void_p, C.POINTER(Adapter), C.c_int)
        if create(allocate, 1, C.byref(ctx)) != 0:
            return {}
        try:
            n = C.c_int()
            if count(ctx, C.byref(n)) != 0 or not 0 < n.value <= 128:
                return {}
            adapters = (Adapter * n.value)()
            for adapter in adapters:
                adapter.size = C.sizeof(Adapter)
            if info(ctx, adapters, C.sizeof(adapters)) != 0:
                return {}
            try:
                pm = proc("ADL2_New_QueryPMLogData_Get", C.c_void_p, C.c_int, C.POINTER(PMLog))
            except AttributeError:
                pm = None
            try:
                odn = proc("ADL2_OverdriveN_Temperature_Get", C.c_void_p, C.c_int, C.c_int, C.POINTER(C.c_int))
            except AttributeError:
                odn = None
            try:
                memory_info = proc("ADL2_Adapter_MemoryInfo_Get", C.c_void_p, C.c_int, C.POINTER(MemoryInfo))
            except AttributeError:
                memory_info = None
            seen = set()
            readings_by_adapter = {}
            largest = -1
            for adapter in adapters:
                physical = (adapter.bus, adapter.device, adapter.function) if adapter.bus >= 0 else adapter.index
                if physical in seen:
                    continue
                seen.add(physical)
                readings = {}
                metrics = {}
                if adapter.name:
                    metrics["gpu_name"] = adapter.name.decode("utf-8", errors="replace").strip()
                capacity = MemoryInfo()
                if memory_info and memory_info(ctx, adapter.index, C.byref(capacity)) == 0 and capacity.size > 0:
                    metrics["vram_total_gb"] = round(capacity.size / 2**30, 2)
                data = PMLog()
                data.size = C.sizeof(PMLog)
                if pm and pm(ctx, adapter.index, C.byref(data)) == 0:
                    activity = data.sensors[19]
                    if activity.supported == 1 and 0 <= activity.value <= 100:
                        metrics.update(gpu_pct=activity.value, gpu_source="amd_adl")
                    for key, sensor_id, maximum in (
                        ("core_clock_mhz", 1, 15000), ("memory_clock_mhz", 2, 15000),
                        ("fan_rpm", 14, 20000), ("fan_pct", 15, 100), ("power_w", 23, 2500),
                    ):
                        sensor = data.sensors[sensor_id]
                        if sensor.supported == 1 and 0 <= sensor.value <= maximum:
                            metrics[key] = sensor.value
                    for key, sensor_id in (("GPU", 8), ("VRAM", 9), ("GPU_HOTSPOT", 27)):
                        sensor = data.sensors[sensor_id]
                        if sensor.supported == 1 and 0 < sensor.value < 150:
                            readings[key] = sensor.value
                if odn:
                    for key, sensor_id in (("GPU", 1), ("VRAM", 2), ("GPU_HOTSPOT", 7)):
                        if key in readings:
                            continue
                        value = C.c_int()
                        if odn(ctx, adapter.index, sensor_id, C.byref(value)) == 0 and 0 < value.value < 150000:
                            readings[key] = value.value / 1000
                if adapter.bus >= 0 and adapter.device >= 0 and adapter.function >= 0:
                    pci = f"{adapter.bus:02x}:{adapter.device:02x}.{adapter.function}"
                    readings_by_adapter[pci] = {**metrics, "temperatures": readings}
                # Prefer the adapter with the largest dedicated memory. Display
                # adapter aliases must not multiply that GPU's memory usage.
                if (metrics or readings) and capacity.size > largest:
                    largest = capacity.size
                    result = {**metrics, "temperatures": readings}
            result["adapters"] = readings_by_adapter
        finally:
            destroy(ctx)
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return result


def thermal_snapshot(amd=None):
    """Read available sensors without inventing values or requiring elevation."""
    result = {}
    if WINDOWS:
        try:
            # Optional LibreHardwareMonitor WMI provider; no automatic elevation.
            query = ("Get-CimInstance -Namespace root/LibreHardwareMonitor "
                     "-ClassName Sensor -Filter \"SensorType='Temperature'\" "
                     "-ErrorAction Stop | Select-Object Name,Identifier,Value | ConvertTo-Json -Compress")
            raw = subprocess.check_output(
                ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", query],
                timeout=3, creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.DEVNULL)
            rows = json.loads(raw.decode("utf-8-sig")) if raw.strip() else []
            for sensor in rows if isinstance(rows, list) else [rows]:
                name = str(sensor.get("Name", "")).lower()
                ident = str(sensor.get("Identifier", "")).lower()
                value = sensor.get("Value")
                if not isinstance(value, (int, float)) or not -10 < value < 150:
                    continue
                key = None
                if "gpu" in ident:
                    key = "VRAM" if "memory" in name or "vram" in name else "GPU_HOTSPOT" if "hot spot" in name or "hotspot" in name or "junction" in name else "GPU" if "core" in name else None
                elif "cpu" in ident and ("package" in name or "tctl" in name or "tdie" in name):
                    key = "CPU"
                elif "dimm" in ident or "dimm" in name or "spd" in ident:
                    key = "RAM"
                if key:
                    result[key] = max(result.get(key, -10), value)
        except (OSError, ValueError, TypeError, AttributeError, subprocess.SubprocessError):
            pass
        # WMI is optional. AMD's own driver may expose GPU readings even
        # when LibreHardwareMonitor is not installed/running.
        if any(key not in result for key in ("GPU", "GPU_HOTSPOT", "VRAM")):
            if amd is None:
                amd = amd_snapshot()
            for key, value in amd.get("temperatures", {}).items():
                result.setdefault(key, value)
        return result
    try:
        if hasattr(psutil, "sensors_temperatures"):
            for name, entries in psutil.sensors_temperatures().items():
                for entry in entries:
                    label = (name + " " + entry.label).lower()
                    if not -10 < entry.current < 150:
                        continue
                    key = ("GPU" if "amdgpu" in label or "gpu" in label else
                           "RAM" if "dimm" in label or "spd" in label else
                           "CPU" if "k10temp" in label or "coretemp" in label or "cpu" in label else None)
                    if key:
                        result[key] = max(result.get(key, -10), entry.current)
    except (OSError, ValueError, psutil.Error):
        pass
    return result

