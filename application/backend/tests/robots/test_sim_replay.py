# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Unit tests for virtual dataset-replay simulation helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch

import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from robots.catalog.so101 import SO101Probe, SO101RobotPayload
from robots.sim_replay import SimDatasetTrajectory, is_sim_connection, resolve_sim_dataset_dir, resolve_sim_video_path

if TYPE_CHECKING:
    from pathlib import Path


def test_is_sim_connection_and_dataset_resolution(tmp_path: Path) -> None:
    ds_id = "1470d008-34c6-4e2c-8b56-8a5bfbcf64a6"
    ds_dir = tmp_path / ds_id
    (ds_dir / "data").mkdir(parents=True)

    assert is_sim_connection(f"sim://{ds_id}")
    assert not is_sim_connection("COM3")
    assert resolve_sim_dataset_dir(f"sim://{ds_id}", tmp_path) == ds_dir.resolve()
    assert resolve_sim_dataset_dir("sim://../escape", tmp_path) is None
    assert resolve_sim_dataset_dir("sim://not-a-uuid", tmp_path) is None


def test_resolve_sim_video_path_enforces_mp4_and_root(tmp_path: Path) -> None:
    ds_dir = tmp_path / "datasets"
    vid = ds_dir / "d1" / "up.mp4"
    vid.parent.mkdir(parents=True)
    vid.write_bytes(b"mp4")

    other = tmp_path / "outside.mp4"
    other.write_bytes(b"mp4")

    assert resolve_sim_video_path({"simulated_video": str(vid)}, ds_dir) == vid.resolve()
    assert resolve_sim_video_path({"simulated_video": str(other)}, ds_dir) is None
    assert resolve_sim_video_path({"simulated_video": str(vid.with_suffix(".txt"))}, ds_dir) is None


def test_sim_dataset_trajectory_loads_and_interpolates(tmp_path: Path) -> None:
    ds_dir = tmp_path / "ds"
    (ds_dir / "meta").mkdir(parents=True)
    (ds_dir / "data" / "chunk-000").mkdir(parents=True)
    (ds_dir / "meta" / "info.json").write_text(
        '{"fps": 2, "features": {"observation.state": {"names": ["j0", "j1"]}}}',
        encoding="utf-8",
    )
    table = pa.table({"observation.state": pa.array([[0.0, 10.0], [20.0, 30.0]], type=pa.list_(pa.float32()))})
    pq.write_table(table, ds_dir / "data" / "chunk-000" / "file-000.parquet")

    traj = SimDatasetTrajectory.from_dataset_dir(ds_dir)
    assert traj.joint_names == ["j0", "j1"]
    assert traj.sample_dict_at(0.0) == pytest.approx({"j0": 0.0, "j1": 10.0})
    assert traj.sample_dict_at(0.25) == pytest.approx({"j0": 10.0, "j1": 20.0})


def test_sim_dataset_trajectory_converts_unitree_radians_to_degrees(tmp_path: Path) -> None:
    import math

    ds_dir = tmp_path / "ds_h1"
    (ds_dir / "meta").mkdir(parents=True)
    (ds_dir / "data" / "chunk-000").mkdir(parents=True)
    (ds_dir / "meta" / "info.json").write_text(
        (
            '{"fps": 10, "robot_type": "Unitree_H1_Humanoid",'
            ' "features": {"observation.state": {"names": ["left_knee.pos"]}}}'
        ),
        encoding="utf-8",
    )
    table = pa.table({"observation.state": pa.array([[math.pi / 2]], type=pa.list_(pa.float32()))})
    pq.write_table(table, ds_dir / "data" / "chunk-000" / "file-000.parquet")

    traj = SimDatasetTrajectory.from_dataset_dir(ds_dir)
    assert traj.sample_vector_at(0.0) == pytest.approx([math.pi / 2], abs=1e-4)
    assert traj.sample_dict_at(0.0) == pytest.approx({"left_knee.pos": 90.0}, abs=1e-3)


@pytest.mark.asyncio
async def test_so101_probe_online_for_sim_connection_only() -> None:
    probe = SO101Probe()
    sim_payload = SO101RobotPayload(connection_string="sim://1470d008-34c6-4e2c-8b56-8a5bfbcf64a6", serial_number="S1")
    hw_payload = SO101RobotPayload(connection_string="COM99", serial_number="")

    assert await probe.is_online(sim_payload) is True
    with patch("serial.tools.list_ports.comports", return_value=[]):
        assert await probe.is_online(hw_payload) is False
