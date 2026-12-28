# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Literal

from physicalai_studio_plugin import RobotAdapterOptions, RobotAsset, RobotCatalogDefinition, robot_payload_ui
from pydantic import BaseModel, ConfigDict, Field

from robots.sim_replay import is_sim_connection
from schemas.robot_type import BaseRobot

from ._network import ping_host

if TYPE_CHECKING:
    from physicalai.robot import Robot
    from physicalai_studio_plugin import CatalogRobot, CatalogRobotFactory, PortScanner

    from schemas import SerialPortInfo

UnitreeTypes = Literal[
    "Unitree_H1_Humanoid",
    "Unitree_G1_Humanoid",
    "Unitree_Go2_Quadruped",
]


class UnitreeRobotPayload(BaseModel):
    """Connection configuration for Unitree humanoid and quadruped robots."""

    connection_string: str = Field(
        ...,
        description="Robot DDS/Ethernet IP address or sim://<dataset_id> simulation URI",
    )

    model_config = ConfigDict(
        json_schema_extra={  # pyrefly: ignore[bad-argument-type]
            "example": {
                "connection_string": "192.168.123.161",
            },
            **robot_payload_ui(  # type: ignore[dict-item]
                [
                    {
                        "kind": "ip_address",
                        "name": "connection_string",
                        "label": "Robot IP or sim:// URI",
                        "identify": False,
                    },
                ]
            ),
        },
    )


class UnitreeRobot(BaseRobot):
    """Unitree legged/humanoid robot configured via Ethernet IP or simulated dataset URI."""

    type: UnitreeTypes = Field(..., description="Type of Unitree robot configuration")
    payload: UnitreeRobotPayload = Field(..., description="Unitree connection configuration")


def _build_joint_map(urdf_joint_names: tuple[str, ...]) -> dict[str, list[str]]:
    """Map ``<joint_stem>.pos`` observation keys to their URDF joint names."""
    mapping: dict[str, list[str]] = {}
    for urdf_name in urdf_joint_names:
        stem = urdf_name[:-6] if urdf_name.endswith("_joint") else urdf_name
        mapping[f"{stem}.pos"] = [urdf_name]
    return mapping


_H1_URDF_JOINTS = (
    "left_hip_yaw_joint",
    "left_hip_roll_joint",
    "left_hip_pitch_joint",
    "left_knee_joint",
    "left_ankle_joint",
    "right_hip_yaw_joint",
    "right_hip_roll_joint",
    "right_hip_pitch_joint",
    "right_knee_joint",
    "right_ankle_joint",
    "torso_joint",
    "left_shoulder_pitch_joint",
    "left_shoulder_roll_joint",
    "left_shoulder_yaw_joint",
    "left_elbow_joint",
    "right_shoulder_pitch_joint",
    "right_shoulder_roll_joint",
    "right_shoulder_yaw_joint",
    "right_elbow_joint",
)

_G1_URDF_JOINTS = (
    "left_hip_pitch_joint",
    "left_hip_roll_joint",
    "left_hip_yaw_joint",
    "left_knee_joint",
    "left_ankle_pitch_joint",
    "left_ankle_roll_joint",
    "right_hip_pitch_joint",
    "right_hip_roll_joint",
    "right_hip_yaw_joint",
    "right_knee_joint",
    "right_ankle_pitch_joint",
    "right_ankle_roll_joint",
    "waist_yaw_joint",
    "waist_roll_joint",
    "waist_pitch_joint",
    "left_shoulder_pitch_joint",
    "left_shoulder_roll_joint",
    "left_shoulder_yaw_joint",
    "left_elbow_joint",
    "left_wrist_roll_joint",
    "left_wrist_pitch_joint",
    "left_wrist_yaw_joint",
    "right_shoulder_pitch_joint",
    "right_shoulder_roll_joint",
    "right_shoulder_yaw_joint",
    "right_elbow_joint",
    "right_wrist_roll_joint",
    "right_wrist_pitch_joint",
    "right_wrist_yaw_joint",
)

_GO2_URDF_JOINTS = (
    "FL_hip_joint",
    "FL_thigh_joint",
    "FL_calf_joint",
    "FR_hip_joint",
    "FR_thigh_joint",
    "FR_calf_joint",
    "RL_hip_joint",
    "RL_thigh_joint",
    "RL_calf_joint",
    "RR_hip_joint",
    "RR_thigh_joint",
    "RR_calf_joint",
)

_H1_ASSET = RobotAsset(
    urdf_relative_path=Path("unitree_h1/urdf/h1.urdf"),
    packages={"h1_description": Path("unitree_h1")},
    joint_map=_build_joint_map(_H1_URDF_JOINTS),
)

_G1_ASSET = RobotAsset(
    urdf_relative_path=Path("unitree_g1/g1_29dof.urdf"),
    packages={"g1_description": Path("unitree_g1")},
    joint_map=_build_joint_map(_G1_URDF_JOINTS),
)

_GO2_ASSET = RobotAsset(
    urdf_relative_path=Path("unitree_go2/urdf/go2_description.urdf"),
    packages={"go2_description": Path("unitree_go2")},
    joint_map=_build_joint_map(_GO2_URDF_JOINTS),
)


async def _build_unitree_driver(
    robot: CatalogRobot[UnitreeRobotPayload],
    _factory: CatalogRobotFactory,
) -> Robot:
    """Hardware driver placeholder; ``sim://`` robots run via ``sim_replay`` and MuJoCo."""
    raise RuntimeError(
        f"Physical DDS driver is not configured for {robot.type} ({robot.payload.connection_string}); "
        "use a sim://<dataset_id> URI for software/MuJoCo simulation or attach a Unitree SDK2 bridge."
    )


class UnitreeProbe:
    """Probe for Unitree robots supporting both ``sim://`` datasets and physical Ethernet IPs."""

    async def discover(self, manager: PortScanner) -> list[SerialPortInfo]:  # noqa: ARG002
        return []

    async def identify(
        self,
        payload: UnitreeRobotPayload,  # noqa: ARG002
        manager: PortScanner | None = None,  # noqa: ARG002
        joint: str | None = None,  # noqa: ARG002
    ) -> None:
        return None

    async def is_online(
        self,
        payload: UnitreeRobotPayload,
        manager: PortScanner | None = None,  # noqa: ARG002
    ) -> bool:
        if not payload.connection_string:
            return False
        if is_sim_connection(payload.connection_string):
            return True
        return await ping_host(payload.connection_string)


_UNITREE_PROBE = UnitreeProbe()
_UNITREE_ADAPTER_OPTIONS = RobotAdapterOptions(
    include_velocities=False,
    goal_time_scale=1.0,
    external_effort_gain=None,
)


def get_definitions() -> list[RobotCatalogDefinition]:
    """Return built-in Unitree humanoid and quadruped catalog definitions."""
    specs = (
        ("Unitree_H1_Humanoid", "Unitree H1 Humanoid (19 DOF)", _H1_ASSET),
        ("Unitree_G1_Humanoid", "Unitree G1 Humanoid (29 DOF)", _G1_ASSET),
        ("Unitree_Go2_Quadruped", "Unitree Go2 Quadruped (12 DOF)", _GO2_ASSET),
    )
    return [
        RobotCatalogDefinition(
            type=robot_type,
            display_name=display_name,
            role="follower",
            robot_builder=_build_unitree_driver,
            robot_payload=UnitreeRobotPayload,
            asset=asset,
            adapter_options=_UNITREE_ADAPTER_OPTIONS,
            probe=_UNITREE_PROBE,
        )
        for robot_type, display_name, asset in specs
    ]
