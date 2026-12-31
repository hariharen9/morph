"""
config.py — scoped configuration loader & generator for ~/.morphrc.

Supports hierarchical sections so options sharing a name across domains
(e.g. `quality`, `fps`, `password`, `encoding`) never clobber each other:

    global:
      yes: false
      verify: false
    family:
      image:
        quality: 85
      video:
        fps: 30
    backend:
      ffmpeg:
        crf: 22
    route:
      "csv->xlsx":
        table_style: TableStyleMedium2

Backward compatible with older flat `~/.morphrc` files where family names were
top-level keys (e.g. `data: { table_style: ... }`).

Precedence (highest wins):
    CLI flag > route > backend > family > global > OptionSpec.default
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Optional

import yaml

from .registry import ConverterSpec, Registry


def home_dir() -> Path:
    """Where settings and history live. MORPH_HOME overrides the user's home folder."""
    return Path(os.environ.get("MORPH_HOME") or Path.home())


def get_config_path() -> Path:
    return home_dir() / ".morphrc"


def load_raw_config(path: Optional[Path] = None) -> tuple[dict[str, Any], Optional[str]]:
    """Load raw YAML dict from ~/.morphrc, returning (data, error_message)."""
    cfg_path = path or get_config_path()
    if not cfg_path.exists():
        return {}, None
    try:
        data = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
        if data is None:
            return {}, None
        if not isinstance(data, dict):
            return {}, f"Expected a YAML mapping at top level of {cfg_path}"
        return data, None
    except Exception as exc:
        return {}, f"Failed to load {cfg_path}: {exc}"


def resolve_global_config(raw: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Return global-level defaults from config."""
    if raw is None:
        raw, _ = load_raw_config()
    out: dict[str, Any] = {}
    if isinstance(raw.get("global"), dict):
        out.update(raw["global"])
    for k, v in raw.items():
        if not isinstance(v, dict):
            out[k] = v
    return out


def resolve_options_for_spec(
    spec: ConverterSpec,
    raw: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Resolve scoped defaults for a single converter hop."""
    if raw is None:
        raw, _ = load_raw_config()

    resolved: dict[str, Any] = {}
    valid_names = {opt.name for opt in spec.options}
    if not valid_names:
        return resolved

    def _apply(section: Any) -> None:
        if isinstance(section, dict):
            for k, v in section.items():
                if k in valid_names:
                    resolved[k] = v

    # 1. global defaults
    _apply(raw.get("global"))

    # 2. legacy top-level family section (e.g. `data: { ... }`)
    reserved = {"global", "family", "backend", "route"}
    if spec.family not in reserved:
        _apply(raw.get(spec.family))

    # 3. scoped family section
    family_sec = raw.get("family")
    if isinstance(family_sec, dict):
        _apply(family_sec.get(spec.family))

    # 4. backend section
    backend_sec = raw.get("backend")
    if isinstance(backend_sec, dict):
        _apply(backend_sec.get(spec.backend))

    # 5. route section ("src->dst" or "src->dst:backend")
    route_sec = raw.get("route")
    if isinstance(route_sec, dict):
        _apply(route_sec.get(f"{spec.src}->{spec.dst}"))
        _apply(route_sec.get(f"{spec.src}->{spec.dst}:{spec.backend}"))
        _apply(route_sec.get(f"{spec.src}->{spec.dst}:{spec.backend}:{spec.intent}"))

    return resolved


def resolve_options_for_path(
    path: list[ConverterSpec],
    raw: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    """Flatten scoped defaults for every hop in a path (used for CLI help/defaults)."""
    if raw is None:
        raw, _ = load_raw_config()
    out: dict[str, Any] = {}
    for spec in path:
        out.update(resolve_options_for_spec(spec, raw))
    return out


def render_default_config(reg: Registry) -> str:
    """Generate a fully documented, collision-free scoped ~/.morphrc template."""
    options_by_family = reg.all_options()
    lines = [
        "# Morph Configuration File (~/.morphrc)",
        "# ------------------------------------",
        "# Scoped defaults prevent option names (like quality, fps, password)",
        "# from colliding across families.",
        "#",
        "# Precedence (highest wins):",
        "#   CLI flag > route > backend > family > global > built-in default",
        "",
        "global:",
        "  # Auto-confirm dependency installs.",
        "  # yes: false",
        "  # Print SHA-256 checksums after conversions.",
        "  # verify: false",
        "  # Default collision policy: overwrite | skip | rename",
        "  # if_exists: overwrite",
        "",
        "family:",
    ]

    for family, options in sorted(options_by_family.items()):
        if not options:
            continue
        lines.append(f"  {family}:")
        for opt in sorted(options, key=lambda x: x.name):
            if opt.help:
                lines.append(f"    # {opt.help}")
            default_val = opt.default
            if default_val is None:
                yaml_val = "null"
            elif isinstance(default_val, bool):
                yaml_val = str(default_val).lower()
            elif isinstance(default_val, str):
                yaml_val = repr(default_val)
            else:
                yaml_val = str(default_val)
            lines.append(f"    # {opt.name}: {yaml_val}")
        lines.append("")

    lines.extend([
        "backend:",
        "  # ffmpeg:",
        "  #   crf: 22",
        "",
        "route:",
        "  # \"csv->xlsx\":",
        "  #   table_style: TableStyleMedium2",
        "  # \"png->webp\":",
        "  #   quality: 85",
        "",
    ])
    return "\n".join(lines)
