<p align="center">
  <img src="docs/assets/omank-banner.svg" alt="Omank: teach robots by demonstration" width="100%">
</p>

<div align="center">

**Record a demonstration. Train a policy. Run it on a robot. All from one place.**

[![Backend](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/backend.yml/badge.svg?branch=main)](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/backend.yml)
[![Library](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/library.yml/badge.svg?branch=main)](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/library.yml)
[![UI](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/ui.yml/badge.svg?branch=main)](https://github.com/himanshu-anonymous/omank-sim/actions/workflows/ui.yml)
[![Python](https://img.shields.io/badge/Python-3.12%20%7C%203.13-7c3aed)](./library/README.md)
[![License](https://img.shields.io/badge/License-Apache%202.0-7c3aed)](./LICENSE)

[Results](#results) · [Algorithms](#algorithms) · [Tech stack](#tech-stack) · [Quick start](#quick-start) · [Server images](#server-images) · [Architecture](./architecture.md)

</div>

![Setting up a Unitree Go2 in Omank](./docs/assets/screenshots/robot-setup.webp)

> [!NOTE]
> Omank is a portfolio project. It has been tested with recorded datasets and simulation, not on a physical robot.

## What is Omank?

Omank teaches robots by example. It takes recordings of a robot being guided through a task, trains a policy on them, and exports that policy to run on a robot. You can try it without a robot by replaying existing datasets. A web app covers the whole loop, and a Python library and command line cover training and export in code.

```mermaid
flowchart LR
    A["Record<br/>demonstrations"] --> B["Curate<br/>datasets"] --> C["Train<br/>policies"] --> D["Export<br/>for your hardware"] --> E["Run<br/>on the robot"]
    E -. "record more" .-> A
    classDef step fill:#2e1065,stroke:#a78bfa,color:#fff
    class A,B,C,D,E step
```

<table>
  <tr>
    <td width="50%"><img src="./docs/assets/screenshots/robot-viewer.webp" alt="Unitree G1 in the 3D robot viewer"></td>
    <td width="50%"><img src="./docs/assets/screenshots/train-model.webp" alt="Choosing a policy to train"></td>
  </tr>
  <tr>
    <td align="center">Live 3D view with joint state</td>
    <td align="center">Six policies, with the GPU memory each needs</td>
  </tr>
</table>

## Results

Measured by the maintainer on an RTX 3050 6 GB laptop and a 16-core Xeon server.

| Achieved                                                           | How                                                                                                |
| ------------------------------------------------------------------ | -------------------------------------------------------------------------------------------------- |
| **2.3× lower action error** on the Unitree H1 (0.396 → 0.171 rad)  | Continued ACT training over three model versions, adding image augmentation in the last            |
| **29.9 Hz humanoid policy on a 6 GB laptop GPU**                   | ACT for the 29-joint Unitree G1, trained in `bf16` mixed precision; 33.5 ms mean inference         |
| **61% lower validation loss** on two-camera SO-101 manipulation    | Three generations of ACT, each continuing from the last, trained on CPU                            |
| **2.0–2.2× faster CPU inference** \*                               | Exporting PyTorch policies to OpenVINO (0.84 → 0.38 ms and 0.85 → 0.42 ms)                         |
| **1.78 million frames, 245 tasks, trained in under 12 minutes** \* | Task-conditioned residual network predicting 8-step action chunks, with the dataset held in memory |

\* From separate experiment scripts that are not in this repository.

These are single development runs on recorded datasets. Low action error does not prove that a robot completes a task. Full tables are in [benchmarks](./docs/benchmarks.md).

### What makes it work

| Capability                          | How it is built                                                                                                      |
| ----------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| **Control that survives a refresh** | Each live robot runs in its own process, held by an operating-system lock and connected over Zenoh                   |
| **No robot required**               | Dataset replay feeds recorded joints and video through the same screens and inference path as real hardware          |
| **Reproducible training**           | Every run trains on a frozen snapshot, so later dataset edits cannot change past results                             |
| **Train anywhere**                  | One job interface for this computer, a remote trainer, or a GPU server over SSH with signature-checked Docker images |
| **Portable models**                 | Every policy exports to Torch and OpenVINO; ACT and RLDX-1 add ONNX, and ACT adds ExecuTorch                         |
| **Extensible robots**               | Robots are plugins. SO-101 and WidowX AI arms are built in, with Unitree H1, G1 and Go2 for replay                   |

## Algorithms

| Policy                                        | Published by          | Method                                                           |
| --------------------------------------------- | --------------------- | ---------------------------------------------------------------- |
| [ACT](https://arxiv.org/abs/2304.13705)       | Zhao et al.           | Transformer with a variational encoder, predicting action chunks |
| [SmolVLA](https://arxiv.org/abs/2506.01844)   | Hugging Face          | Compact vision-language-action model built on SmolVLM2           |
| [Pi0.5](https://arxiv.org/abs/2504.16054)     | Physical Intelligence | Flow-matching VLA with discrete state encoding                   |
| [MolmoAct2](https://arxiv.org/abs/2605.02881) | Ai2                   | VLA with flow-matching action generation                         |
| [RLDX-1](https://github.com/RLWRLD/RLDX-1)    | RLWRLD                | Flow-matching VLA on Qwen3-VL for dexterous manipulation         |
| XR0                                           | Xiaomi                | Qwen3-VL backbone with a flow-matching action expert             |

ACT trains on GPUs from 2 GB and SmolVLA from 3 GB; the others need 40 GB or more. Other [LeRobot](https://github.com/huggingface/lerobot) policies work through a wrapper.

- **Fine-tuning:** LoRA and [DoRA](https://arxiv.org/abs/2402.09353), mixed precision, image augmentation
- **Faster inference:** [SnapFlow](https://arxiv.org/abs/2604.05656) distillation to a single step, action chunking, NNCF weight compression
- **Evaluation:** [LIBERO](https://libero-project.github.io/), [PushT](https://diffusion-policy.cs.columbia.edu/) and [RoboCasa](https://robocasa.ai/) simulation benchmarks

## Tech stack

| Layer             | Technologies                                                                      |
| ----------------- | --------------------------------------------------------------------------------- |
| **Interface**     | React 19, TypeScript, React Spectrum, Three.js, TanStack Query, Recharts, Rsbuild |
| **Backend**       | Python, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite                            |
| **Real time**     | Eclipse Zenoh, WebSocket, server-sent events                                      |
| **Learning**      | PyTorch, Lightning, LeRobot, Transformers, PEFT                                   |
| **Deployment**    | OpenVINO, ONNX, ExecuTorch, NNCF                                                  |
| **Robot runtime** | [physicalai](https://github.com/openvinotoolkit/physicalai) drivers and inference |
| **Remote**        | Docker, AsyncSSH, Sigstore                                                        |
| **Quality**       | Pytest, Vitest, Playwright, Ruff, mypy, Pyrefly, CodeQL, GitHub Actions           |

## Quick start

> [!IMPORTANT]
> Use Linux; a clean Windows install does not start yet. The API has no login, so run it only on a network you trust.

### Docker

```bash
git clone https://github.com/himanshu-anonymous/omank-sim.git
cd omank-sim/application/docker
cp .env.example .env
./setup-devices.sh --cuda   # or --xpu, --cpu
docker compose up -d --build
```

Open <http://localhost:7860>. Hardware options are in the [Docker guide](./application/docker/README.md).

### From source

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), [Node.js 24](https://nodejs.org/en/download) and the [system libraries](./application/docs/01-installation.md#prerequisites).

```bash
# Terminal 1: backend
cd application/backend
uv run --extra cuda omank serve   # or --extra xpu, --extra cpu

# Terminal 2: interface
cd application/ui
npm install
npm run start
```

Open <http://localhost:3000>. To download gated models, add a [Hugging Face token](./application/backend/docs/huggingface_integration.md).

### Python

Install the library from source with `uv sync --extra cpu` in `library/`, then:

```python test="skip" reason="requires dataset download"
from physicalai.data import LeRobotDataModule
from physicalai.policies import ACT
from physicalai.train import Trainer

model = ACT()
data = LeRobotDataModule(repo_id="lerobot/aloha_sim_transfer_cube_human")

Trainer(max_epochs=100).fit(model=model, datamodule=data)
model.export("./policy", backend="openvino")
```

Load the exported policy and ask it for actions:

```python test="skip" reason="requires exported model and environment"
from physicalai.inference import InferenceModel

policy = InferenceModel("./policy")
action = policy.select_action(observation)
```

The `physicalai` command covers training and benchmarks too. See the [library guide](./library/README.md).

## Server images

The Omank server is one Docker image holding the API and web app. Separate trainer images run training jobs on remote GPU machines.

| Image                                           | Purpose                  | Hardware   |
| ----------------------------------------------- | ------------------------ | ---------- |
| `ghcr.io/himanshu-anonymous/omank-cpu`          | Omank server             | Any x86-64 |
| `ghcr.io/himanshu-anonymous/omank-cuda`         | Omank server             | NVIDIA GPU |
| `ghcr.io/himanshu-anonymous/omank-xpu`          | Omank server             | Intel GPU  |
| `ghcr.io/himanshu-anonymous/omank-trainer-cuda` | Remote training over SSH | NVIDIA GPU |
| `ghcr.io/himanshu-anonymous/omank-trainer-xpu`  | Remote training over SSH | Intel GPU  |

The images are not published yet; the Docker steps above build the server from source. The [release process](./docs/development/releasing.md) builds, signs and publishes them. It listens on port `7860` and keeps its data in the `omank-storage` volume.

## Documentation

| Guide                                     | What it covers                                    |
| ----------------------------------------- | ------------------------------------------------- |
| [Architecture](./architecture.md)         | System design, data flow, security and trade-offs |
| [Application](./application/README.md)    | Setting up robots, recording, training, running   |
| [Library](./library/README.md)            | Python API, command line and examples             |
| [Benchmarks](./docs/benchmarks.md)        | Full results and their limits                     |
| [Blueprints](./docs/blueprints/README.md) | Ten drawings, from the idea down to single joints |
| [Roadmap and terms](./context.md)         | Where Omank is going, and what its words mean     |
| [Contributing](./CONTRIBUTING.md)         | Development setup and pull requests               |
| [Security](./SECURITY.md)                 | Reporting a vulnerability                         |

## License

Omank is released under the [Apache License 2.0](./LICENSE). See [NOTICE](./NOTICE) for third-party software.
