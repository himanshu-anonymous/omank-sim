# Copyright (C) 2026 himanshu-anonymous
# SPDX-License-Identifier: Apache-2.0

"""Check that relative links and heading anchors in Markdown files resolve.

Usage: python .github/scripts/docs/check_links.py FILE [FILE ...]
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

_FENCE = re.compile(r"^(```|~~~).*?^\1", re.MULTILINE | re.DOTALL)
_LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*$", re.MULTILINE)
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.IGNORECASE)


def _read(path: Path) -> str:
    return _FENCE.sub("", path.read_text(encoding="utf-8"))


def _anchors(path: Path) -> set[str]:
    """Return heading anchors the way GitHub generates them."""
    anchors: set[str] = set()
    for heading in _HEADING.findall(_read(path)):
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading).lower()
        slug = re.sub(r"[^\w\- ]", "", text).replace(" ", "-")
        candidate, count = slug, 0
        while candidate in anchors:
            count += 1
            candidate = f"{slug}-{count}"
        anchors.add(candidate)
    return anchors


def check(path: Path) -> list[str]:
    """Return one message for each broken link in ``path``."""
    errors = []
    for link in _LINK.findall(_read(path)):
        if _EXTERNAL.match(link):
            continue
        target, _, anchor = unquote(link).partition("#")
        resolved = path.parent / target if target else path
        if not resolved.exists():
            errors.append(f"{path}: missing target {link}")
        elif anchor and resolved.suffix == ".md" and anchor not in _anchors(resolved):
            errors.append(f"{path}: missing heading {link}")
    return errors


if __name__ == "__main__":
    problems = [message for name in sys.argv[1:] for message in check(Path(name))]
    print("\n".join(problems) or "All links resolve.")
    sys.exit(bool(problems))
