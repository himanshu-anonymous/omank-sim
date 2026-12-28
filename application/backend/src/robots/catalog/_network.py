# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

from __future__ import annotations

import asyncio
import sys


async def ping_host(ip: str, ping_timeout: float = 1.0) -> bool:
    """Return True when an ICMP echo probe to ``ip`` succeeds within ``ping_timeout``."""
    param = "-n" if sys.platform.lower().startswith("win") else "-c"
    timeout_arg = str(int(ping_timeout * 1000)) if param == "-n" else str(max(1, int(ping_timeout)))
    wait_flag = "-w" if param == "-n" else "-W"
    command = ["ping", param, "1", wait_flag, timeout_arg, ip]
    proc = await asyncio.create_subprocess_exec(
        *command,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.DEVNULL,
    )
    try:
        return (await asyncio.wait_for(proc.wait(), timeout=ping_timeout + 0.5)) == 0
    except TimeoutError:
        proc.kill()
        await proc.wait()
        return False
