"""lazy.py — import heavy libraries on first use, so `morph --help` stays fast."""

from __future__ import annotations

import importlib
from typing import Any


class lazy:  # noqa: N801 — reads as `pd = lazy("pandas")`
    def __init__(self, name: str) -> None:
        self.__dict__["_name"] = name

    def __getattr__(self, attr: str) -> Any:
        module = importlib.import_module(self.__dict__["_name"])
        self.__dict__.update({k: v for k, v in vars(module).items() if not k.startswith("__")})
        return getattr(module, attr)
