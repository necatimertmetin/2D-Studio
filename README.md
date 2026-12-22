<div align="center">

<img src="docs/assets/readme/studio-banner.webp" alt="2D Studio — Local Creative Workspace" width="100%">

# 2D Studio

**A local-first creative workspace for images, video, and music.**

Run ComfyUI workflows, manage a generation queue, and work with 2D, a theatrical creative assistant, from one interface.

![Development preview](https://img.shields.io/badge/status-development_preview-8b1935)
![Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![License](https://img.shields.io/badge/license-MIT-b59a70)

[Workspace](#workspace) · [Features](#features) · [Getting started](#getting-started) · [Architecture](#architecture) · [Development](#development)

</div>

## Workspace

### Image workspace

<img src="docs/assets/readme/studio-create.jpg" alt="Image generation workspace with a fictional landscape prompt" width="100%">

### LoRA library

<img src="docs/assets/readme/studio-lora.jpg" alt="LoRA library with fictional landscape examples" width="100%">

*Interface screenshots use fictional sample text and artwork. Reference thumbnails are blurred.*

## Features

| Area | What it does |
|---|---|
| Image | Generate and edit images, manage references and LoRAs |
| Video | Create video from images and configure generation workflows |
| Music | Generate audio and browse the music library |
| 2D assistant | Discuss ideas, prepare prompts and drafts, and submit authorized jobs |
| Queue and gallery | Track jobs and organize generated media |
| System | View hardware and service status, and manage local configuration |
| Integrations | Windows control center and Chrome extension |

## Getting started

**Need help from ChatGPT, Gemini or Claude?** See [Working with an AI assistant](#working-with-an-ai-assistant) for a copyable diagnostic prompt.

This guide helps you install and diagnose 2D Studio. It is written for people and for assistants such as ChatGPT, Gemini and Claude. Start with the Windows quick start, then use the diagnostic sections if something fails. Studio is a development preview and clean installations still need broader verification.

### Contents

- [Before you begin](#before-you-begin)
- [Windows quick start](#windows-quick-start)
- [Configuration](#configuration)
- [Models and custom nodes](#models-and-custom-nodes)
- [Verify the installation](#verify-the-installation)
- [Troubleshooting](#troubleshooting)
- [Working with an AI assistant](#working-with-an-ai-assistant)
- [Development and Linux](#development-and-linux)

### Before you begin

You need a local ComfyUI installation with a working Python environment and a GPU backend compatible with your hardware. Confirm that ComfyUI itself starts and can run a basic workflow before adding Studio. GPU support and available memory depend on your device, drivers, models and workflow. Follow the [official ComfyUI installation guide](https://github.com/Comfy-Org/ComfyUI/blob/master/docs/installation.md) for your hardware.

Install Node.js and npm for the frontend build. Use a supported release from [Node.js](https://nodejs.org/en/download) that satisfies the Vite version in `frontend/package-lock.json`. The current project requires Node.js 20.19+ within the 20.x line, or 22.12+ for later lines. Python must be compatible with your ComfyUI environment and Studio dependencies. The launcher guide recommends Python 3.12 for the separate launcher environment.

You also need `ffmpeg` and `ffprobe` on PATH for media operations. Obtain model weights separately from trusted sources and review their licenses. An optional local LLM is needed for relevant assistant features. Start with image generation if you want to verify the basic setup first.

### Windows quick start

Run commands from the repository root, the directory containing `backend`, `frontend` and `launcher`. Use PowerShell unless a step says otherwise.

1. Place Studio and ComfyUI in separate directories. The default lookup expects a `ComfyUI` directory beside the Studio repository. You can select another location in the setup wizard.
2. Verify ComfyUI using its own installation instructions. Identify the Python executable used by that installation. The default Studio lookup expects `ComfyUI/venv/Scripts/python.exe`. Other layouts can be configured in Settings.
3. Install Studio's backend dependencies into the Python environment used by ComfyUI. Replace the example path below with the actual executable. Review the environment before installing packages because dependency changes can affect ComfyUI. Back up a working environment if needed.

   ```powershell
   $comfyPython = 'C:\\path\\to\\ComfyUI\\venv\\Scripts\\python.exe'
   & $comfyPython --version
   & $comfyPython -m pip install -r backend/requirements.txt
   ```

4. Build the frontend.

   ```powershell
   cd frontend
   npm ci
   npm run build
   cd ..
   ```

5. Run the launcher installer. It creates a separate launcher environment and installs its dependencies. It also checks for FFmpeg and may invoke WinGet to install it if missing. Review any installation prompts before proceeding.

   ```powershell
   .\launcher\install-windows.bat
   ```

6. Open `launcher/start-windows.vbs`. In the first-run wizard or Settings, select your ComfyUI root and Python executable. Run the setup check. Configure optional paths only when needed.
7. Start Backend and ComfyUI from the control center. Open Studio at [http://localhost/](http://localhost/). The API catalogue is at [http://localhost/api/v1/docs](http://localhost/api/v1/docs). ComfyUI normally listens on `127.0.0.1:8188`.

The launcher uses the configured ComfyUI Python for the backend. Installing packages only into a different system Python will not fix imports in that environment. If the frontend changes, rebuild it to refresh `frontend/dist`.

### Configuration

Use the launcher Settings or Studio's System → Configuration screen. On Windows the default configuration is `%APPDATA%\2D Studio\config.json`. On Linux it is `$XDG_CONFIG_HOME/2d-studio/config.json`, falling back to `~/.config/2d-studio/config.json`. `STUDIO_CONFIG` selects a different file.

The following example shows the shape of a configuration. Replace placeholders with absolute paths appropriate to your OS. Keep the real file outside Git.

```json
{
  "schema_version": 1,
  "comfyui": {
    "root": "C:\\path\\to\\ComfyUI",
    "python": "C:\\path\\to\\ComfyUI\\venv\\Scripts\\python.exe",
    "profile": "auto"
  },
  "llm": {},
  "storage": {}
}
```

`comfyui.profile` accepts `auto`, `amd`, `nvidia` or `cpu`. `comfyui.launch_args`, when set, replaces the default launch argument list. `comfyui.model_files` maps registered model-relative paths to other relative paths in the same model directory. Do not put absolute paths or `..` in these mappings.

`STUDIO_COMFY_ROOT` and `STUDIO_COMFY_PYTHON` override the corresponding paths. LLM configuration can be overridden with `STUDIO_LLM_SERVER`, `STUDIO_LLM_MODELS`, `STUDIO_LLM_MMPROJ`, `STUDIO_LLM_OMNI_MMPROJ`, `STUDIO_LLM_GPU_DEVICE`, `STUDIO_LLM_MODEL_PATHS` and `STUDIO_LLM_PROJECTION_PATHS`. The last two accept JSON objects mapping model IDs to absolute file paths. LLM startup remains a separate action.

Set `storage.output_directory` to change where new outputs go. Existing files remain in their original location. Finish active jobs before restarting affected services to apply changes. Settings saves a backup; if an invalid configuration prevents startup, use `python backend/studio_config.py --restore-backup` with the intended Python. This swaps the current configuration with its backup after validation.

#### Network access

Use local mode for normal installation and troubleshooting. The backend binds to loopback in local mode. Public mode can expose Studio to the network and uses HTTP Basic authentication for remote clients. HTTP does not encrypt credentials or media. Do not expose the service to the internet. Consult a qualified administrator before configuring encrypted remote access and firewall rules. Never share the password file or authorization headers.

### Models and custom nodes

Models are not bundled with Studio. Select a workflow first, then identify its required checkpoints, diffusion models, text encoders, VAEs and LoRAs. ComfyUI normally stores them under its `models` directory in corresponding subdirectories, or in paths registered with ComfyUI. Follow the model publisher's instructions and license. Keep private LoRAs and generated media outside Git.

The repository includes Studio node sources under `comfy_nodes/`. Check the selected workflow for required third-party nodes as well. Install only trusted nodes into the ComfyUI installation's `custom_nodes` directory according to their instructions, using that installation's Python for dependencies. Restart ComfyUI after installing nodes. Do not assume the launcher downloads every model or node.

The setup check can probe a running ComfyUI instance for `KSampler`, `CLIPLoaderGGUF` and `TextEncodeAceStepAudio1.5`. Availability of optional nodes depends on the workflow. If a node is missing, identify its provider from the workflow or error message before installing anything.

### Verify the installation

In PowerShell, check the tools and configured Python. Replace the example executable with your own path.

```powershell
node --version
npm --version
ffmpeg -version
ffprobe -version
& 'C:\\path\\to\\ComfyUI\\venv\\Scripts\\python.exe' --version
```

With the services running locally, check the endpoints.

```powershell
Invoke-WebRequest -Uri http://localhost/ -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest -Uri http://localhost/api/v1/system/status -UseBasicParsing | Select-Object StatusCode
Invoke-WebRequest -Uri http://127.0.0.1:8188/system_stats -UseBasicParsing | Select-Object StatusCode
```

Expected results are HTTP 200 when the corresponding service is available. Open Studio, submit a small SFW test prompt using an installed model, and check the queue and gallery. A successful HTTP response alone does not verify GPU generation. Test video, music or the assistant separately after configuring their dependencies.

### Troubleshooting

| Symptom | Checks and next action |
| --- | --- |
| `python` or `npm` is not recognized | Verify installation and PATH in a new terminal. Check the exact executable selected in Studio Settings. |
| `ModuleNotFoundError` in backend logs | Confirm which Python launched the backend. Install `backend/requirements.txt` using that interpreter and retry. Avoid changing an unrelated environment. |
| Launcher cannot find ComfyUI | Select the folder containing ComfyUI's `main.py` and the Python executable in Settings. Run the setup check. |
| `ffmpeg` or `ffprobe` missing | Install the tools from a trusted source, open a new terminal, and verify both commands. Restart the launcher to refresh PATH. |
| Studio shows a build missing error | Run `npm ci` and `npm run build` in `frontend/`. Check that `frontend/dist/index.html` exists. |
| Port 80 is unavailable | Check whether another process is listening using `Get-NetTCPConnection -LocalPort 80 -State Listen`. Identify the process before changing or stopping it. |
| ComfyUI is unreachable | Check the launcher status and ComfyUI console log. Verify `http://127.0.0.1:8188/system_stats` and check for a port conflict. |
| Missing model or node | Read the exact ComfyUI error. Verify the file location and workflow requirements, install the trusted dependency in the correct environment, then restart ComfyUI. |
| GPU out of memory | Wait for active jobs, try a smaller resolution or shorter clip, and check available VRAM and RAM. Avoid changing GPU drivers or Torch versions without checking compatibility. |
| Assistant cannot start | Check the configured LLM executable, model and projection paths when required. Verify the model format matches the intended feature. The assistant is optional for basic generation. |
| Output missing | Verify the configured output directory and write permissions. Changing the directory does not move earlier files. Check queue status and logs. |
| Access denied | Confirm you are using local mode and the loopback address. Do not disable authentication or expose the service as a workaround. |

On Windows, the backend console log is `user/crashlog/zincir-web-console.log` under the configured ComfyUI root. The ComfyUI console log is `user/crashlog/comfyui-console.log`. The launcher can also show service status. Logs may contain prompts, filenames, paths and other private information. Review and redact them before sharing.

### Working with an AI assistant

Give the assistant this guide and the relevant error message. Provide your OS, GPU model, Python and Node versions, selected workflow, which step failed, and whether ComfyUI works independently. Replace personal paths with placeholders and remove passwords, tokens, prompts and private media. Share only the smallest useful log excerpt.

Copy this request and fill in the brackets.

```text
I am installing 2D Studio. Use docs/guides/installation-and-troubleshooting.md.
OS and GPU: [details]
Python and Node versions: [versions]
ComfyUI works independently: [yes/no]
Failed step: [step]
Redacted error: [error]

Explain the likely cause and give one safe diagnostic command at a time.
Ask before installing packages, changing configuration, stopping services,
or deleting files. Do not request credentials or private media.
```

Review generated commands before running them. Prefer read-only checks first. Back up configuration before changing it. If an assistant has terminal access, ask it to inspect the repository and propose changes before executing commands that alter your environment. Never paste secrets or full unreviewed logs into a chat.

### Development and Linux

For frontend development, run `npm run dev` from `frontend/` after `npm ci`. Vite serves the development interface on port 5173 and proxies API requests to `http://127.0.0.1:80` by default. Set `ZINCIR_URL` to override that development proxy target.

For checks, run `npm run tip` and `npm run build` in `frontend/`. Backend unit tests can be run from `backend/` with `python -m unittest discover -s tests -q` in an environment with the backend dependencies. Tests do not establish that GPU workflows work.

Linux support is preliminary. Install FFmpeg with your distribution's package manager and prepare a compatible ComfyUI Python environment. `launcher/start-linux.sh` creates the separate launcher environment if needed. The backend and watchdog lifecycle is not fully ported. See [the launcher guide](launcher/README.md) for current limitations and configuration details.

## Architecture

```mermaid
flowchart TD
    UI["React interface"] --> API["Python API"]
    EXT["Chrome extension"] --> UI
    LC["Control center"] --> API
    LC --> COMFY["ComfyUI"]
    API --> ASSIST["2D assistant"]
    ASSIST --> LLM["Local language model"]
    ASSIST --> QUEUE["Job queue"]
    API --> QUEUE
    QUEUE --> GEN["Generation engine"]
    GEN --> COMFY
    COMFY --> MEDIA["Media library"]
    MEDIA --> API
```

| Directory | Purpose |
|---|---|
| `frontend/` | React, TypeScript and Vite interface |
| `backend/` | API, generation, queue, media and assistant |
| `launcher/` | Desktop control center |
| `chrome-extension/` | Browser integration |
| `comfy_nodes/` | ComfyUI custom nodes |
| `maintenance/` | Release checks and license inventory |
| `docs/` | Technical guides and design documents |

## Development

Run the frontend checks from `frontend/`.

```sh
npm run tip
npm run build
```

Run the backend tests from `backend/` with its dependencies installed.

```sh
python -m unittest discover -s tests -q
```

The independent Core API tests use pytest. See `backend/core2/pyproject.toml` and the [Core workflow](.github/workflows/core2-foundation.yml) for setup.

Before committing, review staged files with `python maintenance/release_audit.py --staged --assets --block-private`. Keep credentials, personal settings, model weights and generated outputs outside Git.

## Documentation

- [Installation and troubleshooting](docs/guides/installation-and-troubleshooting.md) — setup, diagnostics and AI assistant prompt

- [LoRA types](docs/guides/lora-types.md)
- [Batch image guide](docs/guides/batch-image-guide.md)
- [Generation engine design](docs/architecture/production-engine-architecture.md)
- [External LLM design](docs/architecture/external-llm-provider-architecture.md)

## License

Source code is distributed under the [MIT License](LICENSE). Third-party components retain their own licenses. See the [frontend notices](docs/guides/frontend-third-party-notices.txt) and [Python dependency inventory](docs/guides/python-license-inventory.csv).
