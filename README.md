<div align="center">

<img src="frontend/public/images/2d-throne.webp" alt="2D Studio" width="240">

# 2D Studio

**A local-first creative workspace for images, video, and music.**

Run ComfyUI workflows, manage a generation queue, and work with 2D, a theatrical creative assistant, from one interface.

![Development preview](https://img.shields.io/badge/status-development_preview-8b1935)
![Windows](https://img.shields.io/badge/platform-Windows-0078D4)
![License](https://img.shields.io/badge/license-MIT-b59a70)

[Features](#features) · [Getting started](#getting-started) · [Architecture](#architecture) · [Development](#development)

</div>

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

2D Studio is a development preview. Windows is the primary target. Linux support is experimental, and clean installations across GPU profiles still need end-to-end verification.

### Requirements

- A working ComfyUI installation with the models and custom nodes needed for your workflows
- Python with the backend dependencies, Node.js and npm
- FFmpeg and ffprobe for video and audio
- An optional local language model and compatible server for the assistant

Model weights and personal outputs are kept outside this repository. Check the licenses of models and custom nodes you install.

### Windows setup

1. Clone this repository and open a terminal in its root.
2. Install `backend/requirements.txt` into the Python environment used by ComfyUI.

   ```sh
   python -m pip install -r backend/requirements.txt
   ```

3. Build the interface.

   ```sh
   cd frontend
   npm ci
   npm run build
   cd ..
   ```

4. Run `launcher/install-windows.bat`. The installer checks for FFmpeg and may offer to install it through WinGet.
5. Open `launcher/start-windows.vbs` and use the setup wizard to select your ComfyUI installation and optional model paths.
6. Start Studio from the control center.

The local interface is available at [http://localhost/](http://localhost/) and API documentation at [http://localhost/api/v1/docs](http://localhost/api/v1/docs).

See the [launcher guide](launcher/README.md) for configuration, environment variables, backup recovery, and Linux notes.

> Studio uses HTTP. Review access settings before enabling network access. Use an encrypted transport when accessing it remotely.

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
