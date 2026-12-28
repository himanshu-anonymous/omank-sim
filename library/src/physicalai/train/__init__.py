# Copyright (C) 2025 Intel Corporation
# Modifications Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Omank trainer."""

from importlib.metadata import version

import physicalai.devices.xpu  # noqa: F401 - ensure xpu device is registered if available

from .callbacks import IterationTimer, ProgressReportingCallback, RolloutVideoRecorderCallback, SnapFlowPhaseCallback
from .trainer import Trainer

__version__ = version("omank-train")

__all__ = [
    "IterationTimer",
    "ProgressReportingCallback",
    "RolloutVideoRecorderCallback",
    "SnapFlowPhaseCallback",
    "Trainer",
    "__version__",
]
