# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Dataset replay standing in for robots and cameras that are not connected.

This is open-loop: a loaded policy always sees recorded states and frames, and
its actions only move the displayed robot. It exercises the UI and inference
path; it does not measure whether a policy can complete a task.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import math
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import UUID

import cv2
import numpy as np
import pyarrow.parquet as pq
from fastapi.websockets import WebSocketDisconnect
from loguru import logger
from pydantic import ValidationError

from runtime.contract import (
    AckData,
    AckEvent,
    CommandAdapter,
    DisconnectCommand,
    LoadModelCommand,
    ObservationEvent,
    SetFollowerSourceCommand,
    StartTaskCommand,
    StateData,
    StateEvent,
    StopTaskCommand,
)
from workers.base import run_at_frequency

if TYPE_CHECKING:
    from fastapi import WebSocket
    from physicalai.inference import InferenceModel

SIM_CONNECTION_PREFIX = "sim://"
_DEFAULT_JOINTS = (
    "shoulder_pan.pos",
    "shoulder_lift.pos",
    "elbow_flex.pos",
    "wrist_flex.pos",
    "wrist_roll.pos",
    "gripper.pos",
)


def is_sim_connection(connection_string: str | None) -> bool:
    """Return True when a robot connection string requests dataset-backed simulation."""
    return isinstance(connection_string, str) and connection_string.startswith(SIM_CONNECTION_PREFIX)


def is_sim_robot(robot: Any) -> bool:
    """Return True when a robot schema uses a simulated connection string."""
    payload = getattr(robot, "payload", None)
    return is_sim_connection(getattr(payload, "connection_string", None))


def resolve_sim_dataset_dir(connection_string: str, datasets_dir: Path) -> Path | None:
    """Resolve ``sim://<dataset_uuid>`` safely within ``datasets_dir``."""
    if not is_sim_connection(connection_string):
        return None
    raw_id = connection_string.removeprefix(SIM_CONNECTION_PREFIX).strip().strip("/")
    if not raw_id:
        return None
    try:
        dataset_uuid = UUID(raw_id)
    except ValueError:
        return None

    candidate = (datasets_dir / str(dataset_uuid)).resolve()
    base = datasets_dir.resolve()
    if not candidate.is_relative_to(base) or not candidate.is_dir():
        return None
    return candidate


def resolve_sim_video_path(fingerprint: dict[str, Any] | None, datasets_dir: Path) -> Path | None:
    """Return the simulated camera's MP4 when it lies inside ``datasets_dir``, else None."""
    if not fingerprint:
        return None
    raw = fingerprint.get("simulated_video")
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw).resolve()
    if not path.is_relative_to(datasets_dir.resolve()):
        logger.warning("Rejected simulated_video outside datasets_dir: {}", path)
        return None
    if path.suffix.lower() != ".mp4" or not path.is_file():
        return None
    return path


class SimDatasetTrajectory:
    """Smooth looping joint trajectory backed by a LeRobot v3 parquet dataset."""

    def __init__(
        self,
        states: np.ndarray,
        fps: float,
        joint_names: list[str],
        *,
        angle_scale_to_deg: float = 1.0,
    ) -> None:
        if len(states) == 0:
            raise ValueError("Dataset trajectory is empty")
        self.states = states.astype(np.float32)
        self.fps = max(1.0, float(fps))
        self.joint_names = joint_names
        self.angle_scale_to_deg = float(angle_scale_to_deg)
        self.duration_s = max(1.0 / self.fps, len(self.states) / self.fps)

    @classmethod
    def from_dataset_dir(cls, dataset_dir: Path) -> SimDatasetTrajectory:
        """Load joint names, FPS, and state trajectory from a LeRobot v3 directory."""
        info_path = dataset_dir / "meta" / "info.json"
        fps = 5.0
        joint_names = list(_DEFAULT_JOINTS)
        angle_scale_to_deg = 1.0
        if info_path.is_file():
            info = json.loads(info_path.read_text(encoding="utf-8"))
            fps = float(info.get("fps") or 5.0)
            state_feature = info.get("features", {}).get("observation.state", {})
            names = state_feature.get("names")
            if isinstance(names, list) and names:
                joint_names = [str(n) for n in names]
            robot_type = str(info.get("robot_type") or "")
            unit = str(state_feature.get("unit") or "").lower()
            if unit == "rad" or robot_type.lower().startswith("unitree_"):
                angle_scale_to_deg = 180.0 / math.pi

        parquet_files = sorted((dataset_dir / "data").rglob("*.parquet"))
        if not parquet_files:
            raise FileNotFoundError(f"No parquet files found under {dataset_dir / 'data'}")

        frames: list[np.ndarray] = []
        for pq_path in parquet_files:
            df = pq.read_table(pq_path, columns=["observation.state"]).to_pandas()
            frames.append(np.stack(df["observation.state"].to_numpy(), axis=0).astype(np.float32))
        return cls(
            np.concatenate(frames, axis=0),
            fps=fps,
            joint_names=joint_names,
            angle_scale_to_deg=angle_scale_to_deg,
        )

    def sample_vector_at(self, elapsed_s: float) -> np.ndarray:
        """Linearly interpolate a joint state vector at ``elapsed_s`` (wrapping around)."""
        n = len(self.states)
        if n == 1:
            return self.states[0].copy()
        pos = (elapsed_s * self.fps) % n
        i0 = int(pos) % n
        i1 = (i0 + 1) % n
        alpha = float(pos - int(pos))
        return ((1.0 - alpha) * self.states[i0] + alpha * self.states[i1]).astype(np.float32)

    def vector_to_obs_dict(self, vec: np.ndarray) -> dict[str, float]:
        """Map a joint vector to an ``ObservationEvent`` dict scaled to viewer degrees."""
        scale = self.angle_scale_to_deg
        return {name: float(vec[i]) * scale for i, name in enumerate(self.joint_names[: len(vec)])}

    def sample_dict_at(self, elapsed_s: float) -> dict[str, float]:
        """Return named joint dict compatible with ``ObservationEvent``."""
        return self.vector_to_obs_dict(self.sample_vector_at(elapsed_s))


async def stream_sim_observations(
    websocket: WebSocket,
    trajectory: SimDatasetTrajectory,
    fps: int,
) -> None:
    """Stream connected state and interpolated joint positions over WebSocket."""
    t0 = time.monotonic()
    await websocket.send_json({"event": "state", "data": {"connected": True}})
    while True:
        async with run_at_frequency(fps):
            data = trajectory.sample_dict_at(time.monotonic() - t0)
            await websocket.send_json(ObservationEvent(data=data).model_dump(mode="json"))


class _LoopingVideoSet:
    """Synchronized frame reader over camera simulated MP4 paths."""

    def __init__(self, video_paths: dict[str, Path]) -> None:
        self.captures: dict[str, cv2.VideoCapture] = {}
        self.counts: dict[str, int] = {}
        for cam_name, vp in video_paths.items():
            cap = cv2.VideoCapture(str(vp))
            if cap.isOpened():
                self.captures[cam_name] = cap
                self.counts[cam_name] = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 1))

    def read_chw(self, cam_name: str, frame_idx: int) -> np.ndarray | None:
        cap = self.captures.get(cam_name)
        if cap is None:
            return None
        total = self.counts[cam_name]
        cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx % total)
        ok, bgr = cap.read()
        if not ok or bgr is None:
            return None
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / np.float32(255.0)
        return np.transpose(rgb, (2, 0, 1))[None, ...]

    def close(self) -> None:
        for cap in self.captures.values():
            cap.release()
        self.captures.clear()


def _resolve_model_export_dir(models_dir: Path, model_id: UUID, preferred_backend: str) -> Path:
    model_root = (models_dir / str(model_id)).resolve()
    if not model_root.is_relative_to(models_dir.resolve()) or not model_root.is_dir():
        raise FileNotFoundError(f"Model directory not found for {model_id}")
    exports = model_root / "exports"
    preferred = preferred_backend.lower()
    candidates = ("torch", "openvino") if preferred == "torch" else ("openvino", "torch")
    for backend in candidates:
        cand = exports / backend
        if cand.is_dir():
            return cand
    raise FileNotFoundError(f"No exported inference artifact found for model {model_id}")


class _SimRuntimeSession:
    """In-memory controller for open-loop inference and teleop replay over a dataset."""

    def __init__(
        self,
        websocket: WebSocket,
        *,
        trajectory: SimDatasetTrajectory,
        video_set: _LoopingVideoSet,
        models_dir: Path,
        fps: int,
    ) -> None:
        self.websocket = websocket
        self.trajectory = trajectory
        self.video_set = video_set
        self.models_dir = models_dir
        self.fps = fps
        self.state = StateData(connected=True, follower_source="hold", model_loaded=False, task=None)
        self.loaded_model: InferenceModel | None = None
        self.loaded_identity: tuple[UUID, str] | None = None
        self.current_joint_vec = trajectory.sample_vector_at(0.0)
        # Position in the recording. Frozen during hold, so replay resumes in place.
        self.replay_s = 0.0

    async def _send_state(self) -> None:
        await self.websocket.send_json(StateEvent(data=self.state).model_dump(mode="json"))

    async def _send_ack(self, request_id: str | None, *, error: str | None = None) -> None:
        if request_id:
            ack = AckData(request_id=request_id, ok=error is None, error=error)
            await self.websocket.send_json(AckEvent(data=ack).model_dump(mode="json"))

    async def _load_model(self, cmd: LoadModelCommand) -> None:
        from physicalai.inference import InferenceModel

        backend = str(cmd.inference_device.backend)
        device = str(cmd.inference_device.device)
        identity = (cmd.model_id, f"{backend}:{device}")
        if cmd.force or self.loaded_identity != identity or self.loaded_model is None:
            try:
                export_dir = _resolve_model_export_dir(self.models_dir, cmd.model_id, backend)
                resolved_device = device.upper() if export_dir.name == "openvino" else device
                self.loaded_model = await asyncio.to_thread(
                    InferenceModel,
                    export_dir,
                    backend=export_dir.name,
                    device=resolved_device,
                )
            except Exception as exc:
                # Same contract as the hardware session: a failed load is
                # reported in its ack and any model already loaded stays usable.
                logger.exception("Simulated runtime failed to load model {}", cmd.model_id)
                await self._send_ack(cmd.request_id, error=str(exc) or "load_model failed")
                return
            self.loaded_identity = identity
        self.state = self.state.model_copy(update={"model_loaded": True})
        await self._send_state()
        await self._send_ack(cmd.request_id)

    async def _handle_command(self, cmd: Any) -> bool:
        """Apply one validated command; return False to close session."""
        if isinstance(cmd, DisconnectCommand):
            return False
        if isinstance(cmd, SetFollowerSourceCommand):
            self.state = self.state.model_copy(update={"follower_source": cmd.follower_source})
            await self._send_state()
        elif isinstance(cmd, LoadModelCommand):
            await self._load_model(cmd)
        elif isinstance(cmd, StartTaskCommand):
            if self.loaded_model is not None:
                self.loaded_model.reset()
            self.state = self.state.model_copy(update={"follower_source": "policy", "task": cmd.task})
            await self._send_state()
        elif isinstance(cmd, StopTaskCommand):
            self.state = self.state.model_copy(update={"follower_source": "hold", "task": None})
            await self._send_state()
        return True

    async def read_commands(self) -> None:
        try:
            while True:
                msg = await self.websocket.receive_json("text")
                ev = msg.get("event")
                if ev == "disconnect":
                    return
                payload = dict(msg.get("data") or {})
                payload["command"] = ev
                if msg.get("request_id") is not None:
                    payload["request_id"] = msg["request_id"]
                try:
                    cmd = CommandAdapter.validate_python(payload)
                except ValidationError as exc:
                    logger.warning("Rejected malformed sim runtime {} payload: {}", ev, exc)
                    continue
                if not await self._handle_command(cmd):
                    return
        except WebSocketDisconnect:
            return

    async def _compute_next_joints(self, dt: float) -> np.ndarray:
        """Advance the recording by ``dt`` seconds and return the joints to display."""
        source = self.state.follower_source
        if source == "teleop":
            self.replay_s += dt
            return self.trajectory.sample_vector_at(self.replay_s)
        if source != "policy" or self.loaded_model is None:
            return self.current_joint_vec

        self.replay_s += dt
        ref_state = self.trajectory.sample_vector_at(self.replay_s)
        frame_idx = int((self.replay_s * self.trajectory.fps) % len(self.trajectory.states))
        obs_dict: dict[str, np.ndarray] = {"state": ref_state[None, ...]}
        for cam_name in self.video_set.captures:
            img = self.video_set.read_chw(cam_name, frame_idx)
            if img is not None:
                obs_dict[f"images.{cam_name}"] = img
        if len(obs_dict) <= 1:
            return ref_state
        pred = await asyncio.to_thread(self.loaded_model.predict_action_chunk, obs_dict)
        target_vec = np.asarray(pred[0], dtype=np.float32).reshape(-1)
        return (0.65 * self.current_joint_vec + 0.35 * target_vec[: len(ref_state)]).astype(np.float32)

    async def stream_observations(self) -> None:
        await self._send_state()
        last = time.monotonic()
        while True:
            async with run_at_frequency(self.fps):
                now = time.monotonic()
                self.current_joint_vec = await self._compute_next_joints(now - last)
                last = now
                obs_map = self.trajectory.vector_to_obs_dict(self.current_joint_vec)
                await self.websocket.send_json(ObservationEvent(data=obs_map, actions=obs_map).model_dump(mode="json"))


async def run_sim_runtime_session(
    websocket: WebSocket,
    *,
    dataset_dir: Path,
    cameras: list[Any],
    models_dir: Path,
    datasets_dir: Path,
    fps: int = 15,
) -> None:
    """Handle ``/runtime/ws`` in software simulation mode without serial hardware."""
    trajectory = await asyncio.to_thread(SimDatasetTrajectory.from_dataset_dir, dataset_dir)
    cam_videos: dict[str, Path] = {}
    for cam in cameras:
        vp = resolve_sim_video_path(getattr(cam, "fingerprint", None), datasets_dir)
        if vp is not None:
            cam_videos[cam.name] = vp
    video_set = _LoopingVideoSet(cam_videos)

    session = _SimRuntimeSession(
        websocket,
        trajectory=trajectory,
        video_set=video_set,
        models_dir=models_dir,
        fps=fps,
    )
    reader_task = asyncio.create_task(session.read_commands())
    streamer_task = asyncio.create_task(session.stream_observations())
    try:
        done, pending = await asyncio.wait({reader_task, streamer_task}, return_when=asyncio.FIRST_COMPLETED)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)
        for task in done:
            with contextlib.suppress(asyncio.CancelledError):
                task.result()
    finally:
        video_set.close()
