<p align="center">
  <img src="docs/assets/omank-banner.svg" alt="Omank" width="100%">
</p>

# Architecture

> **In one sentence:** a web app and API that keep each live robot in its own process, train policies on frozen copies of recorded data, and export them to run on the hardware you have.

This document describes how Omank is built, which parts own which decisions, and where the current design stops short. It is for contributors and reviewers. Setup is in the [README](./README.md), and measured results are in [docs/benchmarks.md](./docs/benchmarks.md).

Everything here should be checkable against the code. If a change makes a statement false, update it in the same pull request.

## At a glance

| Question                      | Answer                                                                          |
| ----------------------------- | ------------------------------------------------------------------------------- |
| What is it?                   | One loop: record demonstrations, train a policy, export it, run it on a robot   |
| Who is it for?                | One trusted user on one workstation, with optional remote GPU machines          |
| What must never break?        | Control of a live robot, which is why each session runs outside the API process |
| Where is state kept?          | SQLite for metadata, the file system for datasets and models                    |
| How is a result reproducible? | Training reads a frozen snapshot, never the live dataset                        |
| What is the main risk?        | The API has no login; see the [security model](#10-security-model)              |

## Contents

1. [System overview](#1-system-overview)
2. [Components and ownership](#2-components-and-ownership)
3. [Processes and concurrency](#3-processes-and-concurrency)
4. [Live robot sessions](#4-live-robot-sessions)
5. [Dataset replay](#5-dataset-replay)
6. [Data and storage](#6-data-and-storage)
7. [Training](#7-training)
8. [Policies and export](#8-policies-and-export)
9. [HTTP and WebSocket API](#9-http-and-websocket-api)
10. [Security model](#10-security-model)
11. [Delivery and quality gates](#11-delivery-and-quality-gates)
12. [Known limitations](#12-known-limitations)
13. [Design decisions](#13-design-decisions)

## 1. System overview

Omank covers one loop: record robot demonstrations, train a policy on them, export it, and run it on a robot. It is designed for a single trusted user on their own workstation, with optional GPU machines for training.

```mermaid
flowchart LR
    Browser["Browser<br/>React UI"]

    subgraph Host["Workstation"]
        API["API process<br/>FastAPI"]
        Train["Training worker"]
        Import["Dataset import worker"]
        Session["Runtime session<br/>one process per live robot"]
        DB[("SQLite")]
        Files[("Datasets, snapshots,<br/>models, logs")]
    end

    Robot["Robot and cameras"]
    Remote["Remote trainer<br/>HTTP or SSH + Docker"]

    Browser <-->|"REST, SSE, WebSocket"| API
    API --> DB
    API --> Files
    API <-->|"events, cancel flags"| Train
    API <-->|"events"| Import
    API <-->|"Zenoh"| Session
    Train --> Files
    Import --> Files
    Train <-->|"HTTP, optionally tunnelled"| Remote
    Session <--> Robot
    Session --> Files

    classDef app fill:#2e1065,stroke:#a78bfa,color:#fff
    classDef store fill:#1f2937,stroke:#9ca3af,color:#fff
    classDef ext fill:#14532d,stroke:#86efac,color:#fff
    class Browser,API,Train,Import,Session app
    class DB,Files store
    class Robot,Remote ext
```

Purple parts are Omank, grey is stored data, and green is outside the application.

| Area     | Main technologies                                                   |
| -------- | ------------------------------------------------------------------- |
| UI       | React 19, TypeScript, Rsbuild, Three.js, Dockview, Recharts         |
| Backend  | Python 3.12 or 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite |
| Realtime | Eclipse Zenoh, MessagePack, WebSocket, server-sent events           |
| ML       | PyTorch, Lightning, LeRobot 0.6, OpenVINO, ONNX, ExecuTorch         |
| Remote   | AsyncSSH, Docker, Sigstore                                          |

Exact versions live in the `pyproject.toml`, `package.json` and lock files.

## 2. Components and ownership

| Component                                                                        | Owns                                                                           | Must not own                            |
| -------------------------------------------------------------------------------- | ------------------------------------------------------------------------------ | --------------------------------------- |
| `library/` (`omank-train`)                                                       | Policies, data modules, training, evaluation, export                           | Robot control, HTTP, persistence        |
| `application/backend/`                                                           | API, database, job orchestration, robot catalog, live sessions                 | Model architecture                      |
| `application/ui/`                                                                | Presentation and client state                                                  | Business rules; types come from OpenAPI |
| [`physicalai`](https://github.com/openvinotoolkit/physicalai) runtime (external) | The `physicalai` command, `Config`, `InferenceModel`, robot and camera drivers | Training                                |

```mermaid
flowchart TB
    UI["application/ui"] -->|"generated OpenAPI types"| BE["application/backend"]
    BE -->|"trains with"| LIB["library<br/>omank-train"]
    BE -->|"runs policies and robots with"| RT["physicalai runtime"]
    LIB -->|"writes exports/ + manifest.json"| ART[("Exported policy")]
    ART -->|"InferenceModel(...)"| RT
    PLUG["Robot plugins"] -->|"entry point"| BE

    classDef app fill:#2e1065,stroke:#a78bfa,color:#fff
    classDef store fill:#1f2937,stroke:#9ca3af,color:#fff
    classDef ext fill:#14532d,stroke:#86efac,color:#fff
    class UI,BE,LIB app
    class ART store
    class RT,PLUG ext
```

Three contracts keep these parts independent:

- **Export and load.** The library writes `exports/<backend>/` with a `manifest.json`. The runtime loads that directory with `InferenceModel(...)`. Neither side reads the other's internals.
- **CLI.** The library adds `fit`, `validate`, `test`, `predict`, `benchmark` and `export` to the runtime's command through the `physicalai.cli.subcommands` entry point.
- **API types.** The UI's TypeScript types are generated from the backend's OpenAPI schema and are not committed. CI regenerates them for every UI change.

Robot support is a plugin interface. Built-in robots live in `robots/catalog/`; packages can add more through the `physicalai.studio.catalog_plugins` entry point. A plugin that fails to load is skipped, not fatal.

## 3. Processes and concurrency

| Process                | Lifetime                          | Responsibility                                           |
| ---------------------- | --------------------------------- | -------------------------------------------------------- |
| API                    | Application                       | Requests, streaming, camera previews, orchestration      |
| Training worker        | Application                       | Runs jobs and dispatches them to local or remote targets |
| Dataset import worker  | Application                       | Validates and ingests uploaded archives                  |
| Runtime session worker | One live robot, then idle timeout | Control loop, policy inference, recording                |

- Workers use the `spawn` start method because CUDA and XPU cannot be safely re-initialised in a forked process.
- The API and the application-lifetime workers share an event queue, a stop event, and a per-job interrupt map. Cancelling one job therefore cannot cancel another.
- Runtime sessions are detached and hold their own robot connection. A page refresh does not drop the robot.
- SQLite is opened with pooling disabled, since connections cannot be shared across processes.

## 4. Live robot sessions

```mermaid
sequenceDiagram
    participant UI
    participant API
    participant W as Session worker
    participant R as Robot

    UI->>API: WebSocket handshake (follower, leader, cameras)
    API->>API: Claim cameras, build runtime config
    alt session already running
        API->>W: Attach over Zenoh
    else no session
        API->>W: Spawn, send config on stdin
        W->>W: Take the per-robot name lock
        W-->>API: READY or ERROR on stdout
    end
    W->>R: Connect
    loop 30 Hz
        R-->>W: Observation
        W->>R: Hold, teleop or policy action
        W-->>API: Observation and state events
        API-->>UI: Forward
    end
```

- **One owner per robot.** An operating-system file lock, keyed by follower ID, is released when the process dies. A second client attaches to the running session instead of starting another.
- **Action sources.** The session is always in `hold`, `teleop` or `policy`. Models load and warm up off the control thread.
- **Abandonment.** When the last client leaves, the session switches to `hold`, finalises the recording, and exits after an idle timeout (45 seconds by default).
- **Failures.** Errors before `READY` return through the startup handshake; later errors are published over Zenoh. Each command with a request ID gets an acknowledgement carrying success or the error.
- **Cameras.** An in-memory registry pins the settings of cameras used by a session, so a preview cannot reconfigure them mid-recording.

Software limits do not replace a physical emergency stop.

## 5. Dataset replay

A robot whose connection string is `sim://<dataset-id>`, or a camera with a `simulated_video` fingerprint, replays a recorded dataset. This makes the UI and inference path usable without hardware. The implementation is `robots/sim_replay.py`.

Replay is **open-loop**. A loaded policy always receives recorded states and frames. Its actions move the displayed robot but never affect the next observation, so replay **cannot show whether a policy completes a task**. Use the library's gym environments for that.

Replay runs inside the API process and skips the Zenoh worker. Dataset IDs must be UUIDs, and videos must be MP4 files inside the datasets directory.

The Unitree H1, G1 and Go2 entries are replay-only: the catalog has their models, but no hardware driver exists.

## 6. Data and storage

SQLite holds metadata; large artifacts stay on disk under one storage directory.

| Directory         | Contents                                                                 |
| ----------------- | ------------------------------------------------------------------------ |
| `data/`           | SQLite database                                                          |
| `datasets/`       | LeRobot datasets: Parquet, MP4 and metadata                              |
| `snapshots/`      | Dataset copies used by training, so later edits do not change a past run |
| `models/`         | Checkpoints and `exports/<backend>/`                                     |
| `robots/`         | Robot-specific files                                                     |
| `cache/`, `logs/` | Disposable caches; application and job logs                              |

```mermaid
erDiagram
    projects ||--o{ project_robots : has
    projects ||--o{ project_cameras : has
    projects ||--o{ project_environments : has
    projects ||--o{ datasets : has
    projects ||--o{ models : has
    projects ||--o{ jobs : has
    project_environments ||--o{ environment_robots : uses
    project_environments ||--o{ environment_cameras : uses
    project_robots ||--o{ environment_robots : "follower or leader"
    project_cameras ||--o{ environment_cameras : "in"
    project_environments ||--o{ datasets : "recorded in"
    datasets ||--o{ snapshots : "frozen as"
    snapshots |o--o{ models : trained
    models |o--o{ models : "parent of"
    jobs |o--o{ models : produced
    jobs ||--o| job_provisioning : "remote state"
    remote_servers ||--o{ job_provisioning : runs
```

`remote_trainers` is the thirteenth table and stands alone.

- Foreign keys are enforced on every connection. A robot or camera used by an environment cannot be deleted, nor can a server with provisioning records.
- Schema changes go through Alembic; see [MIGRATIONS.md](./application/backend/MIGRATIONS.md).
- Uploaded archives are untrusted. They are checked for unsafe paths and file counts before anything enters `datasets/`.

## 7. Training

A job is queued in SQLite, claimed by the training worker, and sent to one of three targets behind a common interface in `services/training_backends/`:

| Target | Where it runs                        | How it is reached                                        |
| ------ | ------------------------------------ | -------------------------------------------------------- |
| Local  | Training worker                      | In process, on CPU, CUDA or XPU                          |
| Direct | A trainer service the user operates  | HTTP, optionally through an SSH tunnel                   |
| SSH    | A container Omank starts and removes | SSH and Docker, then the same HTTP protocol via a tunnel |

```mermaid
sequenceDiagram
    participant UI
    participant API
    participant W as Training worker
    participant T as Local, direct or SSH target
    participant FS as Storage

    UI->>API: Start training
    API->>FS: Queue the job in SQLite
    W->>FS: Claim the job
    W->>FS: Freeze a dataset snapshot
    W->>T: Train on the snapshot
    loop Until finished or cancelled
        T-->>W: Progress and metrics
        W-->>API: Job event
        API-->>UI: Live update
    end
    T->>FS: Checkpoint and exports
    W->>FS: Save the model record
```

All three finish in `training/job.py`, so the training logic is the same everywhere. For SSH targets, Omank checks the server first, verifies the trainer image's signature, and pins the image by protocol version. Dropped tunnels are retried against the container that is still running.

## 8. Policies and export

```mermaid
flowchart LR
    O["Observation<br/>joints, images, instruction"] --> P["Preprocess<br/>resize, normalise, tokenise"] --> M["Policy<br/>predicts an action chunk"] --> Q["Postprocess<br/>denormalise"] --> A["Robot action<br/>one per control step"]

    classDef app fill:#2e1065,stroke:#a78bfa,color:#fff
    classDef store fill:#1f2937,stroke:#9ca3af,color:#fff
    classDef ext fill:#14532d,stroke:#86efac,color:#fff
    class P,M,Q app
    class O,A ext
```

A policy predicts several future actions at once. The robot plays them one per control step, so slow models can still drive a fast control loop.

Backends each policy declares in code:

| Policy      | Torch | OpenVINO | ONNX | ExecuTorch |
| ----------- | :---: | :------: | :--: | :--------: |
| `act`       |  Yes  |   Yes    | Yes  |    Yes     |
| `pi05`      |  Yes  |   Yes    |  No  |     No     |
| `smolvla`   |  Yes  |   Yes    |  No  |     No     |
| `molmoact2` |  Yes  |   Yes    |  No  |     No     |
| `rldx1`     |  Yes  |   Yes    | Yes  |     No     |
| `xr0`       |  Yes  |   Yes    |  No  |     No     |

Other LeRobot policies are available through a wrapper in `policies/lerobot/`. PushT, LIBERO and RoboCasa environments support closed-loop evaluation through `Benchmark`.

To add a policy, follow the [adding a policy skill](./skills/library/omank-train-adding-a-policy/SKILL.md).

## 9. HTTP and WebSocket API

Routers live in `application/backend/src/api/`, services hold the logic, and repositories hold the queries. The running backend serves the full schema through OpenAPI.

| Transport          | Used for                                                                   |
| ------------------ | -------------------------------------------------------------------------- |
| REST               | Projects, robots, cameras, environments, datasets, models, jobs, settings  |
| Server-sent events | Logs and training metrics                                                  |
| WebSocket          | Camera frames, joint observations, robot setup, live sessions, job updates |

Expected failures use typed application exceptions with a stable error code, which the UI relies on. `GET /api/health` reports liveness and whether a restart is pending after a plugin change.

## 10. Security model

**The API has no authentication.** Anyone who can reach it can control robots, read datasets and start jobs. The supported deployment is one trusted user on one machine.

| Boundary           | Control                                                                                     |
| ------------------ | ------------------------------------------------------------------------------------------- |
| Network            | The native server binds to `127.0.0.1` by default                                           |
| SSH training       | Disabled automatically when the server is bound to a non-loopback address                   |
| SSH credentials    | Read from the user's SSH configuration and agent; unknown or changed host keys are rejected |
| Trainer images     | Signature must match the expected publisher before the image runs                           |
| Uploads            | Size guard, path and file-count checks, staged before import                                |
| Local video replay | Limited to MP4 files inside the datasets directory                                          |
| Supply chain       | Actions pinned by commit, lock files enforced, dependency, secret and code scanning         |

**The Docker setup is more exposed.** The container listens on every interface, Compose publishes its port, and the default profile runs privileged for device access. `docker-compose.yaml` documents a non-privileged alternative. Before using it on a shared network, restrict access with a firewall or an authenticating reverse proxy. SSH training is unavailable in that configuration.

Report vulnerabilities as described in [SECURITY.md](./SECURITY.md).

## 11. Delivery and quality gates

Every pull request runs checks for the areas it touches: lint, types, unit and integration tests, UI builds, image builds, and security scans. Each area ends in one `Required Check` job for branch protection. GPU tests and publishing are off until a maintainer enables them. See [docs/development/ci.md](./docs/development/ci.md).

## 12. Known limitations

| Limitation                                                                                                              | Effect                                                                                                 | Direction                                                                             |
| ----------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------- |
| The `physicalai` runtime package imports the Unix-only `fcntl` module and polls pipes in a way Windows does not support | A clean Windows install does not start; with a local `fcntl` shim only replay works, not real hardware | Fix upstream in `physicalai`                                                          |
| Stopping a session on Windows ends the process immediately                                                              | Normal robot shutdown may be skipped                                                                   | Add a stop command that does not rely on signals                                      |
| No authentication                                                                                                       | Unsafe on shared networks                                                                              | Add login before supporting multiple users                                            |
| Replay is open-loop                                                                                                     | Cannot measure task success in the app                                                                 | MuJoCo-backed sessions                                                                |
| Unitree robots have no driver                                                                                           | Replay only                                                                                            | SDK2 driver with limits, watchdog and stop                                            |
| One SQLite file, one API process                                                                                        | Does not scale horizontally                                                                            | Accepted for a single-user workstation                                                |
| No Omank trainer images are published yet                                                                               | Training over SSH fails until they are; local training works                                           | Set `ENABLE_IMAGE_PUBLISH`, or set a different registry and signer in the environment |

## 13. Design decisions

| Decision                                   | Why                                                                 | Cost                                        |
| ------------------------------------------ | ------------------------------------------------------------------- | ------------------------------------------- |
| Live sessions run in their own process     | Control survives page reloads and is isolated from API load         | Slower start; needs inter-process messaging |
| SQLite rather than a database server       | Nothing to install or operate                                       | One host only                               |
| Train on a snapshot, not the live dataset  | Results stay reproducible after the dataset is edited               | Extra disk use                              |
| Keep the `physicalai` import name          | Existing plugins, checkpoints and the external runtime depend on it | Package names differ from the product name  |
| Download robot meshes at a pinned revision | Keeps large third-party files out of Git                            | First run needs network access              |
