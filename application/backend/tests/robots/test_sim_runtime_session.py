# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Tests for the dataset-replay runtime session behind ``/runtime/ws``."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import cv2
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient

from robots.sim_replay import SimDatasetTrajectory, _LoopingVideoSet, _SimRuntimeSession, run_sim_runtime_session
from runtime.contract import LoadModelCommand, SetFollowerSourceCommand

if TYPE_CHECKING:
    from pathlib import Path


def _session(models_dir: Path, video_set: Any = None) -> _SimRuntimeSession:
    states = np.array([[0.0], [10.0], [20.0], [30.0]], dtype=np.float32)
    return _SimRuntimeSession(
        AsyncMock(),
        trajectory=SimDatasetTrajectory(states, fps=1, joint_names=["j0"]),
        video_set=video_set or _LoopingVideoSet({}),
        models_dir=models_dir,
        fps=15,
    )


async def _step(session: _SimRuntimeSession, dt: float) -> float:
    session.current_joint_vec = await session._compute_next_joints(dt)
    return float(session.current_joint_vec[0])


async def test_hold_keeps_position_and_teleop_resumes_in_place(tmp_path: Path) -> None:
    session = _session(tmp_path)
    assert await _step(session, 1.0) == pytest.approx(0.0)

    await session._handle_command(SetFollowerSourceCommand(follower_source="teleop"))
    assert await _step(session, 1.0) == pytest.approx(10.0)

    await session._handle_command(SetFollowerSourceCommand(follower_source="hold"))
    assert await _step(session, 5.0) == pytest.approx(10.0)

    await session._handle_command(SetFollowerSourceCommand(follower_source="teleop"))
    assert await _step(session, 0.5) == pytest.approx(15.0)


async def test_policy_output_drives_the_displayed_joints(tmp_path: Path) -> None:
    video_set = MagicMock(captures={"front": object()})
    video_set.read_chw.return_value = np.zeros((1, 3, 4, 4), dtype=np.float32)
    session = _session(tmp_path, video_set)
    session.loaded_model = MagicMock()
    session.loaded_model.predict_action_chunk.return_value = np.array([[[100.0], [0.0]]], dtype=np.float32)
    session.state = session.state.model_copy(update={"follower_source": "policy"})

    assert await _step(session, 1.0) == pytest.approx(35.0)
    observation = session.loaded_model.predict_action_chunk.call_args.args[0]
    assert set(observation) == {"state", "images.front"}


def _load_command() -> LoadModelCommand:
    return LoadModelCommand.model_validate(
        {"model_id": str(uuid4()), "inference_device": {"backend": "torch", "device": "cpu"}, "request_id": "r1"}
    )


async def test_failed_model_load_is_acked_and_keeps_the_previous_model(tmp_path: Path) -> None:
    session = _session(tmp_path)
    previous = MagicMock()
    session.loaded_model = previous

    assert await session._handle_command(_load_command()) is True

    ack = session.websocket.send_json.call_args.args[0]
    assert ack["event"] == "ack"
    assert ack["data"]["request_id"] == "r1"
    assert ack["data"]["ok"] is False
    assert "Model directory not found" in ack["data"]["error"]
    assert session.loaded_model is previous


async def test_successful_model_load_is_acked(tmp_path: Path) -> None:
    session = _session(tmp_path)
    command = _load_command()
    (tmp_path / str(command.model_id) / "exports" / "torch").mkdir(parents=True)

    with patch("physicalai.inference.InferenceModel"):
        await session._handle_command(command)

    assert session.state.model_loaded is True
    assert session.websocket.send_json.call_args.args[0]["data"]["ok"] is True


def test_session_survives_a_failed_load_over_a_real_websocket(tmp_path: Path) -> None:
    dataset_dir = tmp_path / "datasets" / "d1"
    (dataset_dir / "data").mkdir(parents=True)
    states = pa.array([[1.0], [2.0]], type=pa.list_(pa.float32()))
    pq.write_table(pa.table({"observation.state": states}), dataset_dir / "data" / "file.parquet")
    app = FastAPI()

    @app.websocket("/ws")
    async def endpoint(websocket: WebSocket) -> None:
        await websocket.accept()
        await run_sim_runtime_session(
            websocket,
            dataset_dir=dataset_dir,
            cameras=[],
            models_dir=tmp_path / "models",
            datasets_dir=tmp_path / "datasets",
        )

    def next_event(kind: str) -> dict[str, Any]:
        for _ in range(100):
            event = websocket.receive_json()
            if event["event"] == kind:
                return event
        raise AssertionError(f"no {kind} event received")

    with TestClient(app).websocket_connect("/ws") as websocket:
        assert next_event("state")["data"]["connected"] is True
        command = _load_command().model_dump(mode="json")
        websocket.send_json({"event": "load_model", "request_id": "r1", "data": command})
        assert next_event("ack")["data"]["ok"] is False
        assert next_event("observation")["data"] == {"shoulder_pan.pos": 1.0}
        websocket.send_json({"event": "disconnect"})


def test_simulated_camera_streams_frames_from_its_video(tmp_path: Path) -> None:
    from multiprocessing import Event

    from schemas.project_camera import CameraAdapter
    from workers.camera_worker import CameraWorker

    video = tmp_path / "front.mp4"
    writer = cv2.VideoWriter(str(video), cv2.VideoWriter.fourcc(*"mp4v"), 10, (160, 120))
    for _ in range(3):
        writer.write(np.full((120, 160, 3), 200, dtype=np.uint8))
    writer.release()
    config = CameraAdapter.validate_python(
        {
            "driver": "usb_camera",
            "name": "front",
            "fingerprint": {"simulated_video": str(video)},
            "hardware_name": None,
            "payload": {"width": 160, "height": 120, "fps": 30},
        }
    )

    stop = Event()
    worker = CameraWorker(config, stop_event=stop, datasets_dir=tmp_path)
    assert worker.camera is None
    worker.setup()
    assert worker._sim_cap is not None
    ok, frame = worker._sim_cap.read()
    worker._sim_cap.release()
    assert ok
    assert frame.mean() > 150
