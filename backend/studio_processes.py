"""Shared process startup for backend and desktop launcher."""
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

from studio_config import comfy_python, llm_environment, load_config, media_path, output_directory


def comfy_profile(python):
    profile = load_config()["comfyui"].get("profile", "auto")
    if profile != "auto":
        return profile
    probe = "import torch; print('amd' if torch.version.hip else 'nvidia' if torch.version.cuda else 'cpu')"
    try:
        result = subprocess.run([str(python), "-c", probe], capture_output=True, text=True, timeout=30,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if result.returncode == 0 and result.stdout.strip() in {"amd", "nvidia", "cpu"}:
            return result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        pass
    return "amd"  # Preserve the existing installation's launch flags if probing fails.


def start_comfy(root, extra=()):
    root = Path(root).resolve()
    windows = sys.platform == "win32"
    python = comfy_python(root)
    log = root / "user" / "crashlog"
    log.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = media_path()
    env.update(llm_environment())
    env["STUDIO_COMFY_ROOT"] = str(root)
    if windows:
        env.pop("PYTORCH_CUDA_ALLOC_CONF", None)
        env.pop("PYTORCH_ALLOC_CONF", None)
    cache = shlex.split(env.get("COMFY_CACHE") or "--cache-none")
    flags = root / "user" / "comfy_ek_bayrak.txt"
    lines = flags.read_text(encoding="utf-8-sig").splitlines() if flags.exists() else []
    additional = shlex.split(lines[0]) if lines else []
    # RX 9070 XT / ROCm: H3 1 MP, 10 s completed with 13.74 GiB peak RAM.
    launch_args = load_config()["comfyui"].get("launch_args")
    if launch_args is None:
        profile = comfy_profile(python)
        if profile == "amd":
            launch_args = ["--reserve-vram", "1.5", *cache, "--enable-dynamic-vram", "--disable-pinned-memory", *additional]
        else:
            launch_args = [*cache, *additional]
    output_args = ["--output-directory", str(output_directory(root))] if load_config()["storage"].get("output_directory") else []
    args = [str(python), "-u", "main.py", *launch_args, *output_args, *extra]
    with (log / "comfyui-console.log").open("ab") as out:
        return subprocess.Popen(args, cwd=root, env=env, stdin=subprocess.DEVNULL,
            stdout=out, stderr=subprocess.STDOUT,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if windows else {"start_new_session": True}))

def migrate_watchdog_recovery(root):
    """Replace only the known legacy recovery command; retain all protection rules."""
    root = Path(root).resolve()
    script = root / "user" / "crashlog" / "watchdog.ps1"
    if not script.is_file():
        return False
    original = script.read_bytes()
    old = b'& (Join-Path $proje "sekme.ps1") -Baslik ComfyUI -Dosya (Join-Path $proje "ComfyUI Baslat.bat")'
    # In a frozen launcher __file__ may refer to a temporary extraction directory.
    source = Path(__file__).resolve()
    if getattr(sys, "frozen", False):
        source = Path(sys.executable).resolve().parent.parent / "backend" / "studio_processes.py"
    helper = str(source).replace("'", "''")
    python = str(comfy_python(root)).replace("'", "''")
    escaped_root = str(root).replace("'", "''")
    new = (f"& '{python}' '{helper}' comfy --root '{escaped_root}' --recover\n"
           "            if ($LASTEXITCODE -ne 0) { W 'Direct recovery failed'; break }").encode("utf-8")
    if old not in original:
        return False
    if original.count(old) != 1:
        raise RuntimeError("Ambiguous watchdog recovery command")
    backup = script.with_suffix(".ps1.legacy-backup")
    if not backup.exists():
        backup.write_bytes(original)
    temp = script.with_suffix(".ps1.tmp")
    temp.write_bytes(original.replace(old, new, 1))
    os.replace(temp, script)
    return True

def archive_watchdog_console(path):
    if not path.is_file() or path.stat().st_size < 16 * 1024 * 1024:
        return
    archive = path.with_name(f"{path.stem}.{time.time_ns()}{path.suffix}")
    path.rename(archive)


def start_watchdog(root, *, recovery=False):
    """Preserve existing Windows memory protection until its Python port is verified."""
    if sys.platform != "win32":
        return None
    import psutil
    root = Path(root).resolve()
    script = root / "user" / "crashlog" / "watchdog.ps1"
    if not script.is_file():
        return None
    for p in psutil.process_iter(["cmdline"]):
        if not recovery and any(str(a).casefold() == str(script).casefold() for a in p.info["cmdline"] or []):
            return None
    migrate_watchdog_recovery(root)
    console = script.parent / "watchdog-console.log"
    if not recovery:
        archive_watchdog_console(console)
    with console.open("ab") as out:
        return subprocess.Popen(["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)],
            cwd=root, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW)

def start_backend(root, project, mode="local"):
    root, project = Path(root).resolve(), Path(project).resolve()
    windows = sys.platform == "win32"
    python = comfy_python(root)
    log = root / "user" / "crashlog"
    log.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["PATH"] = media_path()
    env.update(llm_environment())
    env.update(STUDIO_COMFY_ROOT=str(root), ZINCIR_ERISIM=mode, STUDIO_CORE_SYSTEM_OVERVIEW="1", STUDIO_CORE_SYSTEM_WRITES="0")
    core_src = str(project / "backend" / "core2" / "src")
    env["PYTHONPATH"] = os.pathsep.join(filter(None, (core_src, env.get("PYTHONPATH"))))
    (root / "user" / "zincir_erisim.txt").write_text(mode, encoding="ascii")
    with (log / "zincir-web-console.log").open("ab") as out:
        return subprocess.Popen([str(python), "-u", str(project / "backend/studio_server.py")],
            cwd=root, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            **({"creationflags": subprocess.CREATE_NO_WINDOW} if windows else {"start_new_session": True}))


def schedule_backend_restart(root, project, mode, pid, *, restart_comfy=False):
    import psutil
    root, project = Path(root).resolve(), Path(project).resolve()
    windows = sys.platform == "win32"
    python = comfy_python(root)
    log = root / "user" / "crashlog"
    log.mkdir(parents=True, exist_ok=True)
    args = [str(python), "-u", str(project / "backend/studio_processes.py"),
            "restart-backend", "--root", str(root), "--project", str(project),
            "--mode", mode, "--pid", str(pid), "--created", str(psutil.Process(pid).create_time())]
    if restart_comfy:
        args.append("--restart-comfy")
    with (log / "service-restart.log").open("ab") as out:
        return subprocess.Popen(args, cwd=root, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
            **({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if windows else {"start_new_session": True}))


def restart_backend_after_exit(args):
    import psutil
    try:
        old = psutil.Process(args.pid)
        if abs(old.create_time() - args.created) < 0.01:
            old.wait(timeout=60)
    except psutil.NoSuchProcess:
        pass
    if args.restart_comfy:
        start_watchdog(args.root)
        start_comfy(args.root)
    start_backend(args.root, args.project, args.mode)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Studio service startup")
    parser.add_argument("service", choices=["comfy", "restart-backend", "backend"])
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--recover", action="store_true")
    parser.add_argument("--project", type=Path)
    parser.add_argument("--mode", choices=["local", "lan", "public"], default="local")
    parser.add_argument("--pid", type=int)
    parser.add_argument("--created", type=float)
    parser.add_argument("--restart-comfy", action="store_true")
    args = parser.parse_args()
    if args.service == "restart-backend":
        restart_backend_after_exit(args)
    elif args.service == "backend":
        start_backend(args.root, args.project, args.mode)
    else:
        start_comfy(args.root)
        if args.recover:
            start_watchdog(args.root, recovery=True)
