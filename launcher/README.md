# 2D Studio Control Center (preview)

Install in a separate Python environment (Python 3.12 recommended):
```sh
python -m venv .launcher-venv
```
Windows:
```bat
.launcher-venv\Scripts\python.exe -m pip install -r launcher\requirements.txt
.launcher-venv\Scripts\pythonw.exe launcher\main.py
```
Linux:
```sh
.launcher-venv/bin/python -m pip install -r launcher/requirements.txt
.launcher-venv/bin/python launcher/main.py
```

Run from the repository root. STUDIO_COMFY_ROOT can override the default parent directory.

## Local configuration

ComfyUI model mappings use paths relative to the registered model directories. For example, set `{"vae/wan_2.1_vae.safetensors":"vae-alt/wan.safetensors"}` in `comfyui.model_files`. The target must be in the appropriate ComfyUI model directory or one registered in `extra_model_paths.yaml`. Absolute paths and parent directory traversal are rejected.

For local customization, use `backend/twod/prompts/local/<name>.md`. Git ignores that directory. Set `STUDIO_USER_NAME` to choose the name used in greetings.

The gallery reads local scenarios from ComfyUI’s `user/scenarios.md` by default. Set `STUDIO_SCENARIO_FILE` to use a different file.

Studio serves HTTP. The default local mode allows access only from this computer. LAN mode allows direct access from private IPv4 networks without a password; use it only on trusted networks. Windows Firewall may need to allow access on private networks. Public mode requires the Studio password from remote clients. HTTP sends the password and other traffic without encryption.

The first-run wizard opens if it cannot find ComfyUI or Python. It searches for installed paths, accepts optional LLM and output directories, shows hardware information, and can check a running ComfyUI connection. You can finish setup without an LLM or a running ComfyUI connection. On an existing valid installation, use **Settings** to make changes.

In Settings, map LLM model IDs to absolute paths for model and projection files. Supported IDs include `qwen`, `qwen38h`, and `qwen38_iq4_xs` for photo analysis. `STUDIO_LLM_MODEL_PATHS` and `STUDIO_LLM_PROJECTION_PATHS` accept the same JSON format and override the config file. The setup check verifies files and checks an active LLM connection if present. It leaves model startup to the user.

Use **Settings** in the launcher or **System → Configuration** in Studio. Settings are saved in `%APPDATA%\2D Studio\config.json` on Windows or `$XDG_CONFIG_HOME/2d-studio/config.json` on Linux, with `~/.config` as the default config directory. Set `STUDIO_CONFIG` to override the location.

The file picker opens on the host desktop. It requires Tkinter in the backend Python environment and an active desktop session. You can also enter a path manually.

Example configuration

```json
{
  "schema_version": 1,
  "comfyui": {"root": null, "python": null, "profile": "auto"},
  "llm": {"server_executable": null, "models_directory": null},
  "storage": {"output_directory": null}
}
```

`profile` accepts `auto`, `amd`, `nvidia`, and `cpu`. If supplied, `comfyui.launch_args` replaces the default ComfyUI arguments. `STUDIO_COMFY_ROOT`, `STUDIO_COMFY_PYTHON`, and `STUDIO_LLM_*` override settings from the file. Saving backs up the previous file as `.bak`. If you change the output directory, existing files stay in their original directory. Once all jobs finish, restart the affected services and the launcher to apply the changes.

Choose **Restore backup** in Settings to recover the previous configuration. If the current file is invalid and the launcher cannot open, run `python backend/studio_config.py --restore-backup`. An invalid file is kept with the `.invalid` extension. Restoring a valid configuration swaps the current file with its backup.
The ComfyUI environment must already exist. Local/public applies at next backend start.
Closing the window hides it when a tray is available; Exit closes only the launcher.
Stop All requests termination of detected processes, not a guaranteed process-tree shutdown.
Windows ComfyUI still uses the existing BAT/watchdog integration and may create the old tray.
Linux launcher support is preliminary; existing backend/watchdog lifecycle is not yet ported.
LLM detection is best-effort. No automatic model startup or restart is implemented.

# FFmpeg

Studio requires `ffmpeg` and `ffprobe` for video and audio operations. On Windows,
`install-windows.bat` checks both and installs `Gyan.FFmpeg` with WinGet if missing.
On Linux, install the `ffmpeg` package using the system package manager before
starting Studio. The launcher’s setup check reports missing tools.
