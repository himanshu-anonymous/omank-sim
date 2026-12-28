# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Resolve the LeRobot video decoding backend for environments without native torchcodec libraries."""

from __future__ import annotations


def resolve_video_backend() -> str | None:
    """Return ``'pyav'`` when ``torchcodec`` cannot load native FFmpeg libraries, else ``None``."""
    try:
        import torchcodec.decoders  # noqa: F401
    except (ImportError, OSError, RuntimeError):
        return "pyav"
    return None
