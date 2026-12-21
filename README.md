<div align="center">

<img src="frontend/public/images/2d-throne.webp" alt="2D Studio — creative director" width="260">

# 2D Studio

**A creative comedy of errors that somehow works.**

*A comedy of errors in several GPU-accelerated acts.*

ComfyUI-powered image, video, and music generation.<br>
One studio, one queue, and one creative assistant.

![Status](https://img.shields.io/badge/STATUS-IN_DEVELOPMENT-990000?style=for-the-badge)
![Local first](https://img.shields.io/badge/LOCAL_FIRST-2D_STUDIO-B59A70?style=for-the-badge)

![Python](https://img.shields.io/badge/Python-202020?style=flat-square&logo=python&logoColor=B59A70)
![React](https://img.shields.io/badge/React-202020?style=flat-square&logo=react&logoColor=B59A70)
![TypeScript](https://img.shields.io/badge/TypeScript-202020?style=flat-square&logo=typescript&logoColor=B59A70)
![ComfyUI](https://img.shields.io/badge/ComfyUI-202020?style=flat-square)
![Windows](https://img.shields.io/badge/Windows-202020?style=flat-square)

[Features](#features) · [Getting started](#getting-started) · [Architecture](#architecture) · [Documentation](#documentation)

</div>

---

> [!NOTE]
> **Development preview.** 2D Studio is in active development. Clean Windows installation and different GPU profiles still need end-to-end verification.

## Welcome to the stage

2D Studio brings local generation models into one workspace. Create images, turn them into videos, generate music, queue jobs, and manage the results in one gallery.

**2D** is the studio’s theatrical creative assistant. She turns ideas into prompts and production drafts and can use the studio’s generation tools.

## Features

| | Area | Capabilities |
|:--:|:--|:--|
| 🖼️ | **Images** | Text-to-image and reference-based generation, editing, and LoRA management |
| 🎬 | **Video** | Image-to-video, generation settings, and workflows |
| 🎼 | **Music** | Music generation, audio gallery, and radio |
| 🎭 | **2D** | Chat, prompt writing, drafts, and generation tools |
| ⏳ | **Queue** | Job ordering, progress, and time estimates |
| 🖼 | **Gallery** | Image, video, and audio library |
| ⚙️ | **Live Core** | GPU, VRAM, temperature, and generation status |
| 🧩 | **Integration** | Browser extension and desktop control center |

---

## Getting started

> [!IMPORTANT]
> Install ComfyUI and its models first. You can choose separate Studio and ComfyUI directories in the launcher settings. A clean Windows installation still needs end-to-end verification.

**Prerequisites.** A working ComfyUI environment, the required models and custom nodes, Python dependencies, and Node.js with npm. Studio lists its Python dependencies in `backend/requirements.txt`. The [launcher guide](launcher/README.md) covers local settings and first-time setup. A language model is optional.

### 1. Build the frontend

```sh
cd frontend
npm ci
npm run build
cd ..
```

### 2. Install the control center

On Windows, run `launcher/install-windows.bat`. Then use `launcher/start-windows.vbs` or the desktop shortcut.

### 3. Open Studio

Start the services from the control center, then open Studio.

| Service | Address |
|---|---|
| Studio | [localhost](http://localhost/) |
| API documentation | [localhost/api/v1/docs](http://localhost/api/v1/docs) |

See the [launcher guide](launcher/README.md). Linux support is experimental, and full installation still needs verification.

> [!WARNING]
> Review your network and access settings before enabling public access.

---

## Architecture

```mermaid
flowchart TD
    UI["2D Studio · React"] --> API["Python HTTP API"]
    EXT["Browser extension"] --> UI
    LC["Control center"] --> API
    LC --> COMFY["ComfyUI"]
    API --> A["2D assistant"]
    API --> Q["Job queue"]
    A --> Q
    A --> LLM["Local LLM"]
    Q --> G["Generation engine"]
    G --> COMFY
    COMFY --> M["Media outputs"]
    M --> API
    classDef stage fill:#430c1d,stroke:#b59a70,color:#efe4d2
    class UI,A,G stage
```

<details>
<summary><b>Project directories</b></summary>

| Directory | Responsibility |
|---|---|
| `frontend/` | React, TypeScript, Vite, and MUI |
| `backend/` | Python backend and generation services |
| `launcher/` | Desktop control center |
| `chrome-extension/` | Browser integration |
| `comfy_nodes/` | ComfyUI custom nodes |
| `maintenance/` | Analysis, benchmarks, and maintenance |
| `docs/` | Technical documentation |

</details>

<details>
<summary><b>Backend packages</b></summary>

| Package | Responsibility |
|---|---|
| `server/` | HTTP API and access control |
| `generation/` | ComfyUI workflows |
| `jobs/` | Queue and time estimates |
| `media/` | Gallery and media operations |
| `lora/` | LoRA catalog and training |
| `llm/` | Model sessions and prompt processing |
| `twod/` | 2D assistant and tools |
| `core/` | Shared state and paths |

The API serves `/api/v1/` alongside the compatibility routes. The server starts from `backend/studio_server.py`, and `backend/studio_processes.py` manages services.

</details>

## Local-first operation

Keep model weights, personal LoRAs, user settings, media outputs, and credentials outside the repository. The current installation may depend on a local watchdog and custom ComfyUI nodes. Portable installation is in development.

## Documentation

| Document | Contents |
|---|---|
| [Launcher](launcher/README.md) | Control center |
| [LoRA types](docs/guides/lora-types.md) | Training approaches |
| [Generation engine design](docs/architecture/production-engine-architecture.md) | Planned orchestration |
| [External LLM design](docs/architecture/external-llm-provider-architecture.md) | Planned provider architecture |

## Development

```sh
cd frontend
npm run tip
npm run build
```

Verify changes with the relevant tests and CI workflows.

Before committing, scan staged files with `python maintenance/release_audit.py --staged --assets --block-private`. Keep outputs, model files, and local configuration out of Git.

## License

2D Studio source code is distributed under the [MIT License](LICENSE). Third-party components retain their own licenses. See the [frontend notices](docs/guides/frontend-third-party-notices.txt) and [Python dependency inventory](docs/guides/python-license-inventory.csv). Obtain model weights separately.

---

<div align="center">

<img src="frontend/public/images/2D-chat-avatar-v2.webp" alt="2D" width="72">

*Every great show starts with a small idea.*

**2D Studio**

</div>
