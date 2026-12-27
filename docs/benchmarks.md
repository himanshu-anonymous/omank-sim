# Benchmarks

Results recorded by the maintainer during development in late 2026. Treat them as indicative:

- They come from single runs on one RTX 3050 6 GB laptop GPU and one 16-core Xeon CPU server.
- The evaluation scripts, datasets and trained models are not in this repository, so the figures cannot yet be reproduced from it.
- Low action error on recorded data does not show that a policy completes a task.

New results should include the commit, command, dataset, hardware and number of runs.

## SO-101 Dual-Camera Manipulation (`ACT`, CPU Training & OpenVINO CPU Inference)

- **CPU Step Cost:** `9.73 s/step` @ `batch_size=8` (`4.33 s` fwd + `5.40 s` bwd, ~`1.22 s/sample`).
- **Training Lineage Loss Progression:** `ACT v1` (`val/loss` `7.5238 -> 5.3248`) -> `ACT v2` (`4.2254 -> 3.3996`) -> `ACT v3` (**`2.9468`**, `-60.8%` vs v1 ep 0).
- **Held-Out Evaluation (`OpenVINO CPU`, compiled in `2.1–3.5 s`):** `ACT v2` reduced Ep 4 Mean MAE to **`16.8527`** (`-9.4%` vs v1 `18.5942`, RMSE `25.4787`, steady-state latency **`79.16–79.71 ms` = `~12.5 Hz`**). `PushTGym` completed `25/25` steps cleanly (`max_reward=0.0598`).

## Unitree Fleet — RTX 3050 6 GB CUDA (`bf16-mixed`, `bs=16`) & Closed-Loop MuJoCo `4.0.1`

All models trained via Omank backend and evaluated over `50` closed-loop `10 Hz` policy steps (`500 Hz` MuJoCo rigid-body physics):

| Model Name & Lineage                    | Dataset & Robot (`DOF`) | Final `train / val` Loss | Backend (`Device`) |    Mean / p95 Inf Latency (ms)    |       Action RMSE (rad)       | MuJoCo Track RMSE (rad) | Min Pelvis `z` (m) |
| :-------------------------------------- | :---------------------- | :----------------------: | :----------------- | :-------------------------------: | :---------------------------: | :---------------------: | :----------------: |
| **H1 Warehouse ACT v1**                 | H1 Warehouse (`19`)     |   `2.7236` / `2.8560`    | OpenVINO (`CPU`)   |        `131.21` / `166.35`        |           `0.3963`            |      **`0.0240`**       |      `1.002`       |
| **H1 Warehouse ACT v2** _(from v1)_     | H1 Warehouse (`19`)     |   `2.4033` / `2.4340`    | Torch (`cuda:0`)   |         `59.34` / `58.79`         |           `0.2601`            |        `0.0310`         |      `0.975`       |
| **H1 Warehouse ACT v2**                 | H1 Warehouse (`19`)     |   `2.4033` / `2.4340`    | OpenVINO (`CPU`)   |        `140.66` / `189.86`        |           `0.2601`            |        `0.0310`         |      `0.975`       |
| **H1 Warehouse ACT v3** _(from v2+aug)_ | H1 Warehouse (`19`)     | **`1.7535` / `1.8232`**  | Torch (`cuda:0`)   | **`48.96`** (`20.4 Hz`) / `70.19` | **`0.1714`** (`2.31x` better) |        `0.0403`         |      `0.981`       |
| **H1 Warehouse ACT v3**                 | H1 Warehouse (`19`)     | **`1.7535` / `1.8232`**  | OpenVINO (`CPU`)   |        `143.30` / `174.76`        |         **`0.1714`**          |        `0.0402`         |      `0.981`       |
| **G1 Everyday ACT v1**                  | G1 Everyday (`29`)      |   `3.0246` / `3.3937`    | Torch (`cuda:0`)   |         `35.85` / `55.52`         |           `0.1744`            |        `0.4793`         |      `0.821`       |
| **G1 Everyday ACT v1**                  | G1 Everyday (`29`)      |   `3.0246` / `3.3937`    | OpenVINO (`CPU`)   |        `75.51` / `104.49`         |           `0.1743`            |        `0.5727`         |      `0.812`       |
| **G1 Everyday ACT v2** _(from v1+aug)_  | G1 Everyday (`29`)      | **`2.0101` / `2.0181`**  | Torch (`cuda:0`)   | **`33.49`** (`29.9 Hz`) / `49.09` |         **`0.1704`**          |        `0.4449`         |      `0.822`       |
| **G1 Everyday ACT v2**                  | G1 Everyday (`29`)      | **`2.0101` / `2.0181`**  | OpenVINO (`CPU`)   |         `77.69` / `98.35`         |           `0.1808`            |        `0.4327`         |      `0.822`       |
| **Go2 Trotting ACT v1** _(unassisted)_  | Go2 Trot (`12`)         | `3.1893` / **`3.0167`**  | Torch (`cuda:0`)   | **`28.10`** (`35.6 Hz`) / `36.73` |         **`0.1282`**          |        `0.1542`         |      `0.254`       |
| **Go2 Trotting ACT v1** _(unassisted)_  | Go2 Trot (`12`)         | `3.1893` / **`3.0167`**  | OpenVINO (`CPU`)   |        `75.48` / `101.63`         |         **`0.1282`**          |        `0.1542`         |      `0.254`       |

_(Go2 Trotting ACT v1 runs completely unassisted (`balance_assist=False`) with zero quantization accuracy loss between CUDA `torch` and OpenVINO `CPU`, sustaining `6` foot-ground contacts at `0.254 m` clearance.)_

## High-RAM / `16`-Core Xeon Server Benchmarks

All `4` server models exported **TorchScript `.pt` + ONNX + OpenVINO IR**:

| Server Policy                                      | Training Corpus & Scale                                               |            Compute Time            | Validation / Physics Benchmark                                                                                                                |   PyTorch CPU Mean (ms)    |      OpenVINO CPU Mean (ms)       |
| :------------------------------------------------- | :-------------------------------------------------------------------- | :--------------------------------: | :-------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------: | :-------------------------------: |
| **`g1_rl_iql_walker`** (IQL + AWR `512×3`)         | `377,719` G1 RL transitions (`71 -> 29`)                              |             `871.16 s`             | `best_val_mse = 0.6656` (`25` ep)                                                                                                             |  `0.8422` (`0.6412` p95)   | **`0.3795`** (**`2.22x` faster**) |
| **`g1_mujoco_es_walker`** (`14`-core ES V2)        | Live `g1_29dof.xml` (`50` gens × `56` pop @ `50 Hz`)                  |           **`54.22 s`**            | Unassisted bipedal walk: **`3.40 s`** (`170` steps, `dx=+0.664 m`, `R=624.93` vs `349.11` base); Local OV rollout: **`2.64 s`** (`132` steps) |     `0.0806` (v1 net)      |  **`0.5124`** (full local step)   |
| **`h1_fold_clothes_chunk16`** (ResMLP `Chunk=16`)  | `unitreeh1_fold_clothes` (`19,000` f / `38` ep @ `50 Hz`)             |           **`95.29 s`**            | `train_smooth_l1 = 0.0049`, **`best_val_rmse = 0.0943 rad`**; `150`-step MuJoCo RMSE `0.1564 rad`                                             |          `0.8530`          | **`0.4182`** (**`2.04x` faster**) |
| **`g1_everyday_1_78m_chunk8`** (`TaskEmb Chunk=8`) | `Humanoid-Everyday-G1` (**`4,064` ep / `1,779,287` f / `245` tasks**) | **`691.94 s`** (`15.7 s` RAM load) | `train_smooth_l1 = 0.0457`, **`best_val_rmse = 1.0859`** (`8` ep)                                                                             | **`0.4088`** (`~2,446 Hz`) |      `0.5637` (`~1,774 Hz`)       |
