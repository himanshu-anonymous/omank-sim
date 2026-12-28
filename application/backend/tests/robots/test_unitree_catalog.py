# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Tests for built-in Unitree H1, G1, and Go2 robot catalog definitions and URDF assets."""

from __future__ import annotations

import pytest

from robots.catalog import assets, unitree
from robots.catalog.registry import RobotCatalogRegistry
from robots.catalog.unitree import UnitreeProbe, UnitreeRobotPayload
from robots.sim_replay import is_sim_robot
from schemas.robot import RobotAdapter


@pytest.mark.parametrize(
    ("robot_type", "expected_joint_count", "sample_obs_key", "sample_urdf_joint"),
    [
        ("Unitree_H1_Humanoid", 19, "left_knee.pos", "left_knee_joint"),
        ("Unitree_G1_Humanoid", 29, "waist_yaw.pos", "waist_yaw_joint"),
        ("Unitree_Go2_Quadruped", 12, "FL_calf.pos", "FL_calf_joint"),
    ],
)
def test_unitree_catalog_definitions(
    robot_type: str,
    expected_joint_count: int,
    sample_obs_key: str,
    sample_urdf_joint: str,
) -> None:
    registry = RobotCatalogRegistry()
    definition = registry.get_definition(robot_type)
    assert definition is not None
    assert definition.role == "follower"
    assert definition.asset is not None
    assert len(definition.asset.joint_map) == expected_joint_count
    assert definition.asset.joint_map[sample_obs_key] == [sample_urdf_joint]


@pytest.mark.skipif(
    not assets.builtin_robot_assets_are_available(),
    reason="robot models are not downloaded (run `omank sync-robot-assets`)",
)
@pytest.mark.parametrize("robot_type", ["Unitree_H1_Humanoid", "Unitree_G1_Humanoid", "Unitree_Go2_Quadruped"])
def test_unitree_urdfs_resolve_when_downloaded(robot_type: str) -> None:
    definition = RobotCatalogRegistry().get_definition(robot_type)
    assert definition is not None
    assert assets.resolve_robot_urdf_path(definition).is_file()


def test_unitree_robot_adapter_validates_sim_connection() -> None:
    robot = RobotAdapter.validate_python(
        {
            "id": "11111111-1111-1111-1111-111111111111",
            "name": "H1 Locomotion",
            "type": "Unitree_H1_Humanoid",
            "payload": {"connection_string": "sim://22222222-2222-2222-2222-222222222222"},
        }
    )
    assert is_sim_robot(robot) is True


@pytest.mark.asyncio
async def test_unitree_probe_online_for_sim_connection() -> None:
    probe = UnitreeProbe()
    assert await probe.is_online(UnitreeRobotPayload(connection_string="sim://22222222-2222-2222-2222-222222222222"))
    assert not await probe.is_online(UnitreeRobotPayload(connection_string=""))
    assert len(unitree.get_definitions()) == 3
