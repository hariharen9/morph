#!/usr/bin/env python3
"""Regenerate FORMATS.md and docs/formats-map.html from the live registry."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from scripts import generate_formats_map, generate_formats_md


def main() -> None:
    generate_formats_md.main()
    generate_formats_map.main()


if __name__ == "__main__":
    main()
