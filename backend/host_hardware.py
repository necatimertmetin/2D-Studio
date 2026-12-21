"""Cached host telemetry, independent of the generation watchdog."""
import json
import ctypes as C
import csv
import platform
import re
import shlex
import struct
import subprocess
import sys
import threading
import time
from functools import lru_cache
from pathlib import Path
from uuid import UUID

import psutil
from host_thermal import amd_snapshot, thermal_snapshot

_lock = threading.Lock()
_sample = {}
_next = 0.0
_running = False
_thermal = {}
_thermal_next = 0.0
_GIB = 2**30
_VENDORS = {0x1002: "AMD", 0x10DE: "NVIDIA", 0x8086: "Intel"}
_WDDM_ID = re.compile(r"^luid_(0x[0-9a-f]+)_(0x[0-9a-f]+)_phys_(\d+)(?:_|$)", re.I)


@lru_cache(maxsize=1)
def _cpu_name():
    if sys.platform == "win32":
        import winreg

        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
                return winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    elif sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                key, _, value = line.partition(":")
                if key.strip() in ("model name", "Hardware") and value.strip():
                    return value.strip()
        except OSError:
            pass
    return platform.processor().strip() or platform.machine() or None


def _luid(high, low, physical=0):
    return f"luid_0x{high & 0xffffffff:x}_0x{low:x}_phys_{physical}"


def _dxgi_adapters():
    """Get GPU identities and dedicated capacity using their WDDM LUIDs."""
    class Description(C.Structure):
        _fields_ = [
            ("name", C.c_wchar * 128), ("vendor", C.c_uint), ("device", C.c_uint),
            ("subsystem", C.c_uint), ("revision", C.c_uint), ("dedicated", C.c_size_t),
            ("system", C.c_size_t), ("shared", C.c_size_t),
            ("low", C.c_uint), ("high", C.c_int), ("flags", C.c_uint),
        ]

    def method(obj, index, result, *arguments):
        table = C.cast(obj, C.POINTER(C.POINTER(C.c_void_p))).contents
        return C.WINFUNCTYPE(result, C.c_void_p, *arguments)(table[index])

    factory = C.c_void_p()
    iid = (C.c_uint32 * 4).from_buffer_copy(UUID("770aae78-f26f-4dba-a829-253c83d1b387").bytes_le)
    try:
        create = C.WinDLL("dxgi.dll", winmode=0x800).CreateDXGIFactory1
        create.argtypes = [C.c_void_p, C.POINTER(C.c_void_p)]
        if create(iid, C.byref(factory)) != 0:
            return []
    except (OSError, AttributeError):
        return []

    result = []
    try:
        # IUnknown::Release = 2, IDXGIFactory1::EnumAdapters1 = 12,
        # IDXGIAdapter1::GetDesc1 = 10.
        enumerate_adapter = method(factory, 12, C.c_long, C.c_uint, C.POINTER(C.c_void_p))
        for index in range(128):
            adapter = C.c_void_p()
            if enumerate_adapter(factory, index, C.byref(adapter)) != 0:
                break
            try:
                desc = Description()
                get_desc = method(adapter, 10, C.c_long, C.POINTER(Description))
                if get_desc(adapter, C.byref(desc)) != 0 or desc.flags & 2:
                    continue
                gpu = {"id": _luid(desc.high, desc.low), "name": desc.name.strip(),
                       "vendor": _VENDORS.get(desc.vendor)}
                if desc.dedicated:
                    gpu["vram_total_gb"] = round(desc.dedicated / _GIB, 2)
                result.append(gpu)
            finally:
                method(adapter, 2, C.c_ulong)(adapter)
    finally:
        method(factory, 2, C.c_ulong)(factory)
    return result


def _windows_video_memory():
    """Read resident memory across processes via WDDM, without a GPU context."""
    if C.sizeof(C.c_void_p) != 8:
        return {}

    class Adapter(C.Structure):
        _fields_ = [("handle", C.c_uint), ("luid", C.c_uint * 2),
                    ("sources", C.c_uint), ("precise", C.c_int)]

    class AdapterList(C.Structure):
        _fields_ = [("count", C.c_uint), ("adapters", C.POINTER(Adapter))]

    # Windows SDK d3dkmthk.h: x64 D3DKMT_QUERYSTATISTICS is 0x328 bytes.
    # The result union starts at 0x18; QuerySegment is at 0x320.
    class Statistics(C.Structure):
        _fields_ = [("type", C.c_uint), ("luid", C.c_uint * 2), ("process", C.c_void_p),
                    ("data", C.c_ubyte * 0x308), ("index", C.c_uint)]

    class AdapterInfo(C.Structure):
        _fields_ = [("handle", C.c_uint), ("type", C.c_uint), ("data", C.c_void_p), ("size", C.c_uint)]

    try:
        gdi = C.WinDLL("gdi32.dll", winmode=0x800)
        enumerate_adapters = gdi.D3DKMTEnumAdapters2
        enumerate_adapters.argtypes = [C.POINTER(AdapterList)]
        query = gdi.D3DKMTQueryStatistics
        query.argtypes = [C.POINTER(Statistics)]
        query_info = gdi.D3DKMTQueryAdapterInfo
        query_info.argtypes = [C.POINTER(AdapterInfo)]
        close = gdi.D3DKMTCloseAdapter
        close.argtypes = [C.POINTER(C.c_uint)]
    except (OSError, AttributeError):
        return {}
    adapters = (Adapter * 32)()
    listing = AdapterList(len(adapters), adapters)
    if enumerate_adapters(C.byref(listing)) != 0:
        return {}
    result = {}
    try:
        for adapter in adapters[:listing.count]:
            low, high = adapter.luid
            device = result.setdefault(_luid(high, low), {})
            address = (C.c_uint * 3)()
            info = AdapterInfo(adapter.handle, 6, C.addressof(address), C.sizeof(address))  # ADAPTERADDRESS
            if query_info(C.byref(info)) == 0:
                bus, slot, function = address
                device["pci"] = f"{bus:02x}:{slot:02x}.{function}"
            stats = Statistics(0, adapter.luid)  # ADAPTER
            if query(C.byref(stats)) != 0:
                continue
            count = struct.unpack_from("<I", stats.data)[0]
            if not 0 < count <= 64:
                continue
            dedicated = shared = capacity = 0
            for index in range(count):
                stats = Statistics(3, adapter.luid)  # SEGMENT
                stats.index = index
                if query(C.byref(stats)) != 0:
                    break
                limit, _, resident = struct.unpack_from("<QQQ", stats.data)
                aperture = struct.unpack_from("<I", stats.data, 40)[0]
                if aperture:
                    shared += resident
                else:
                    capacity += limit
                    dedicated += resident
            else:
                device.update({
                    "vram_used_gb": round(dedicated / _GIB, 2),
                    "vram_shared_gb": round(shared / _GIB, 2),
                    "vram_source": "windows_wddm_resident",
                })
                if capacity > 0:
                    device["vram_total_gb"] = round(capacity / _GIB, 2)
    finally:
        for adapter in adapters[:listing.count]:
            close(C.byref(C.c_uint(adapter.handle)))
    return result

def _wddm_devices(data):
    """Group GPU counters by adapter LUID and physical node."""
    devices = {}
    engines = {}
    for row in data.get("engines") or []:
        if not row:
            continue
        name = re.sub(r"^pid_\d+_", "", row.get("Name", ""), flags=re.I)
        match = _WDDM_ID.match(name)
        value = row.get("UtilizationPercentage")
        if match and value is not None:
            gpu_id = _luid(int(match[1], 16), int(match[2], 16), int(match[3]))
            key = (gpu_id, name[match.end():].lower())
            engines[key] = engines.get(key, 0.0) + float(value)
    for (gpu_id, _), usage in engines.items():
        gpu = devices.setdefault(gpu_id, {})
        gpu["gpu_pct"] = round(min(100, max(0, gpu.get("gpu_pct", 0), usage)), 1)
        gpu["gpu_source"] = "windows_wddm"

    for row in data.get("memory") or []:
        if not row:
            continue
        match = _WDDM_ID.fullmatch(row.get("Name", ""))
        if not match:
            continue
        gpu_id = _luid(int(match[1], 16), int(match[2], 16), int(match[3]))
        gpu = devices.setdefault(gpu_id, {})
        for field, counter in (("vram_used_gb", "DedicatedUsage"), ("vram_shared_gb", "SharedUsage")):
            if row.get(counter) is not None and int(row[counter]) >= 0:
                gpu[field] = round(int(row[counter]) / _GIB, 2)
                gpu["vram_source"] = "windows_wddm"
    return devices


def _windows_gpus(amd):
    adapters = {gpu["id"]: gpu for gpu in _dxgi_adapters()}
    has_inventory = bool(adapters)
    native = _windows_video_memory()
    counters = {}
    script = ("$ErrorActionPreference='SilentlyContinue'; "
              "$e=@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine | "
              "Select-Object Name,UtilizationPercentage); "
              "$m=@(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory | "
              "Select-Object Name,DedicatedUsage,SharedUsage); "
              "@{engines=$e;memory=$m} | ConvertTo-Json -Depth 4 -Compress")
    try:
        raw = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            timeout=8, creationflags=subprocess.CREATE_NO_WINDOW, stderr=subprocess.DEVNULL)
        counters = _wddm_devices(json.loads(raw.decode("utf-8-sig")))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError):
        pass

    for gpu_id in sorted(native.keys() | counters.keys()):
        parent_id = gpu_id.rsplit("_", 1)[0] + "_0"
        parent = adapters.get(parent_id)
        # Ignore counters for software adapters absent from DXGI when it
        # supplied an inventory. Keep physical nodes of linked adapters.
        if parent is None and has_inventory:
            continue
        gpu = adapters.setdefault(gpu_id, {"id": gpu_id, "name": parent.get("name") if parent else None,
                                         "vendor": parent.get("vendor") if parent else None})
        for key, value in native.get(gpu_id, {}).items():
            if key != "pci":
                gpu.setdefault(key, value)
        for key, value in counters.get(gpu_id, {}).items():
            if key == "vram_source" and gpu.get("vram_source"):
                continue
            gpu.setdefault(key, value)
    amd_cards = [gpu for gpu in adapters.values() if gpu.get("vendor") == "AMD"]
    for gpu in amd_cards:
        pci = native.get(gpu["id"], {}).get("pci")
        sensors = amd.get("adapters", {}).get(pci)
        if not sensors and len(amd_cards) == 1:
            sensors = amd
        for key, value in (sensors or {}).items():
            if key == "gpu_name":
                if not gpu.get("name"):
                    gpu["name"] = value
            elif key != "adapters":
                gpu.setdefault(key, value)
    nvidia_cards = [gpu for gpu in adapters.values() if gpu.get("vendor") == "NVIDIA"]
    if nvidia_cards:
        sensor_cards = list(_nvidia_sensors().values())
        for gpu in nvidia_cards:
            name = gpu.get("name")
            pci = native.get(gpu["id"], {}).get("pci")
            matches = [sensor for sensor in sensor_cards if sensor["id"].partition(":")[2] == pci]
            if not matches:
                if len(nvidia_cards) == len(sensor_cards) == 1:
                    matches = sensor_cards
                elif sum(card.get("name") == name for card in nvidia_cards) == 1:
                    matches = [sensor for sensor in sensor_cards if sensor["name"] == name]
            if len(matches) == 1:
                for key, value in matches[0].items():
                    gpu.setdefault(key, value)
    return list(adapters.values())


@lru_cache(maxsize=1)
def _pci_names():
    try:
        raw = subprocess.check_output(["lspci", "-Dmm"], timeout=3, text=True, errors="replace",
                                      stderr=subprocess.DEVNULL)
        return {columns[0]: " ".join(columns[2:4]) for line in raw.splitlines()
                if len(columns := shlex.split(line)) >= 4}
    except (OSError, ValueError, subprocess.SubprocessError):
        return {}


def _nvidia_sensors():
    fields = ("pci.bus_id,name,utilization.gpu,memory.total,memory.used,temperature.gpu,"
              "fan.speed,power.draw,clocks.gr,clocks.mem")
    try:
        raw = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
            timeout=3, text=True, errors="replace", stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError):
        return {}

    def number(value):
        try:
            value = float(value)
            return value if 0 <= value < float("inf") else None
        except ValueError:
            return None

    result = {}
    for row in csv.reader(raw.splitlines(), skipinitialspace=True):
        if len(row) != 10:
            continue
        bus, name, *values = row
        match = re.fullmatch(r"([0-9a-f]+):([0-9a-f]{2}:[0-9a-f]{2}\.[0-7])", bus.lower())
        if not match:
            continue
        gpu = {"id": f"{int(match[1], 16):04x}:{match[2]}", "name": name, "vendor": "NVIDIA"}
        keys = ("gpu_pct", "vram_total_gb", "vram_used_gb", "temperature_c",
                "fan_pct", "power_w", "core_clock_mhz", "memory_clock_mhz")
        for key, value in zip(keys, values):
            if (reading := number(value)) is not None:
                gpu[key] = round(reading / 1024, 2) if key.startswith("vram_") else reading
        result[gpu["id"]] = gpu
    return result


def _read_int(path):
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return None


def _linux_gpus():
    adapters = _nvidia_sensors()
    for device in sorted(Path("/sys/class/drm").glob("card[0-9]*/device")):
        try:
            pci_device = device.resolve(strict=True)
            vendor_id = int((device / "vendor").read_text(), 16)
            device_id = int((device / "device").read_text(), 16)
        except (OSError, ValueError):
            continue
        gpu_id = pci_device.name
        vendor = _VENDORS.get(vendor_id)
        fallback = f"{vendor or f'{vendor_id:04x}'} {device_id:04x}"
        gpu = adapters.setdefault(gpu_id, {"id": gpu_id, "name": _pci_names().get(gpu_id, fallback),
                                           "vendor": vendor})
        for key, filename, divisor in (
            ("gpu_pct", "gpu_busy_percent", 1),
            ("vram_total_gb", "mem_info_vram_total", _GIB),
            ("vram_used_gb", "mem_info_vram_used", _GIB),
        ):
            value = _read_int(device / filename)
            if value is not None and value >= 0:
                gpu.setdefault(key, round(value / divisor, 2))
        for sensor in sorted((device / "hwmon").glob("hwmon*")):
            for key, filename, divisor in (
                ("temperature_c", "temp1_input", 1000), ("fan_rpm", "fan1_input", 1),
                ("power_w", "power1_average", 1_000_000),
            ):
                value = _read_int(sensor / filename)
                if value is not None and value >= 0:
                    gpu.setdefault(key, round(value / divisor, 2))
    return list(adapters.values())


def _collect():
    global _sample, _next, _running, _thermal, _thermal_next
    result = {}
    amd = {}
    gpus = []
    try:
        ram = psutil.virtual_memory()
        result.update(ram_pct=ram.percent, ram_free_gb=round(ram.available / _GIB, 2),
                      ram_total_gb=round(ram.total / _GIB, 2), cpu_pct=psutil.cpu_percent(interval=0.1),
                      cpu_name=_cpu_name(), cpu_cores=psutil.cpu_count(logical=False),
                      cpu_threads=psutil.cpu_count())
        if sys.platform.startswith("linux"):
            gpus = _linux_gpus()
        elif sys.platform == "win32":
            amd = amd_snapshot()
            gpus = _windows_gpus(amd)
    except (OSError, ValueError, TypeError, KeyError, psutil.Error, subprocess.SubprocessError):
        pass
    finally:
        if time.monotonic() >= _thermal_next:
            try:
                _thermal = thermal_snapshot({} if sys.platform == "win32" else None)
            except Exception:
                _thermal = {}
            _thermal_next = time.monotonic() + (10 if _thermal else 60)
        result["temperatures"] = dict(_thermal)
        result["temperatures"].update(amd.get("temperatures", {}))
        if len(gpus) == 1:
            gpu = gpus[0]
            temperatures = gpu.setdefault("temperatures", {})
            for key in ("GPU", "GPU_HOTSPOT", "VRAM"):
                if key in result["temperatures"]:
                    temperatures.setdefault(key, result["temperatures"][key])
        result["gpus"] = gpus
        if gpus:
            primary = max(gpus, key=lambda gpu: gpu.get("vram_total_gb", 0))
            result["gpu_name"] = " · ".join(gpu["name"] for gpu in gpus if gpu.get("name"))
            for key in ("gpu_pct", "gpu_source", "vram_used_gb", "vram_shared_gb", "vram_total_gb", "vram_source"):
                if key in primary:
                    result[key] = primary[key]
        with _lock:
            _sample = result
            _next = time.monotonic() + 2
            _running = False


def hardware_snapshot():
    """Return cached data immediately; at most one background sample in flight."""
    global _running
    with _lock:
        if not _running and time.monotonic() >= _next:
            _running = True
            threading.Thread(target=_collect, daemon=True, name="hardware-sampler").start()
        return dict(_sample)
