"""
registry.py — the conversion graph and the router that searches it.

Every converter registers itself as a directed edge `(src, dst)` with facts
about itself: which tool it uses, how much it loses, how good it is compared
with other ways of doing the same thing. Several edges can exist for one pair.

The router finds the cheapest path, where cost means "how much worse is the
result", not just "how many steps":

  • an edge whose tool is not installed costs far more than one that can run
  • visual and structural losses add up along the path
  • an edge can be `terminal` (its output is for people, not for converting on)
  • once content has been flattened into pixels or sound, edges that read text
    or audio back out are off limits, so a 3D render is never OCR'd to "text"
  • edges that are only right on request (QR codes) are never picked silently
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Literal, Optional

from .formats import detect_format, normalize  # noqa: F401  (detect_format re-exported)

IntentType = Literal["convert", "extract", "ocr", "transcribe", "qr", "render", "speak", "vectorize"]
LossinessLevel = Literal["lossless", "metadata_loss", "visual_loss", "structural_loss"]

_LOSSINESS_PENALTY: dict[str, float] = {
    "lossless": 0.0,
    "metadata_loss": 1.0,
    "visual_loss": 4.0,
    "structural_loss": 9.0,
}

# Intents that turn content into pixels or sound, and those that read it back.
_FLATTENING = {"render", "speak"}
_EXTRACTIVE = {"ocr", "transcribe", "extract", "vectorize"}

WILDCARD = "*"
_UNAVAILABLE_PENALTY = 60.0


@dataclass
class ConversionResult:
    """What every converter function returns.

    `output` stays the primary output path for backward compatibility.
    `outputs` holds all produced files (multi-sheet CSVs, redirected zips, etc.).
    """
    output: Path
    rows: Optional[int] = None          # for tabular data
    pages: Optional[int] = None         # for documents
    duration: Optional[float] = None    # seconds, for audio/video
    extra: dict = field(default_factory=dict)
    outputs: list[Path] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    commands: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.output = Path(self.output)
        if not self.outputs:
            self.outputs = [self.output]
        else:
            self.outputs = [Path(p) for p in self.outputs]
            if self.output not in self.outputs:
                self.outputs.insert(0, self.output)


@dataclass(frozen=True)
class OptionSpec:
    """One CLI flag a converter accepts, e.g. --table-style or --no-header.

    `name` must match the keyword argument the converter function expects.
    `action` mirrors argparse: "store_true"/"store_false" for flags, None for
    a value-taking option (parsed as `type`).
    """
    name: str
    flags: tuple[str, ...]
    help: str = ""
    default: object = None
    type: type = str
    action: Optional[str] = None
    choices: Optional[tuple[str, ...]] = None


@dataclass(frozen=True)
class ConverterSpec:
    src: str
    dst: str
    func: Callable[..., ConversionResult]
    backend: str                       # "native" | "pandoc" | "ffmpeg" | ...
    requires_binary: Optional[str] = None
    family: str = "data"               # data | document | image | audio | video | archive | font | ebook | ocr | subtitle | web | 3d_model
    description: str = ""
    lossy: bool = False                # backward-compatible coarse lossy flag
    options: tuple[OptionSpec, ...] = field(default_factory=tuple)
    supports_progress: bool = False    # True if func accepts a `_progress(frac, status)` kwarg
    intent: str = "convert"            # convert | extract | ocr | qr | render | vectorize
    priority: int = 10                 # higher wins ties for same (src, dst)
    lossiness: str = ""                # lossless | metadata_loss | visual_loss | structural_loss
    multi_output: bool = False         # True if conversion may emit multiple files or a zip
    caveats: tuple[str, ...] = field(default_factory=tuple)
    requires_module: Optional[str] = None                # optional Python package this edge needs
    available: Optional[Callable[[], bool]] = None       # extra runtime check, e.g. "is Word installed"
    terminal: bool = False             # output is a dead end for further conversion
    auto: bool = True                  # False: only used when asked for by backend/intent

    def __post_init__(self) -> None:
        if not self.lossiness:
            resolved = "structural_loss" if self.lossy else "lossless"
            object.__setattr__(self, "lossiness", resolved)
        if self.lossiness != "lossless" and not self.lossy:
            object.__setattr__(self, "lossy", True)

    @property
    def key(self) -> tuple[str, str]:
        return (self.src, self.dst)

    @property
    def edge_id(self) -> str:
        return f"{self.src}->{self.dst}:{self.backend}:{self.intent}"


def _edge_sort_key(spec: ConverterSpec) -> tuple:
    """Lower tuple = more preferred edge."""
    return (not spec.auto, -spec.priority, _LOSSINESS_PENALTY.get(spec.lossiness, 4.0), spec.backend, spec.edge_id)


def _edge_cost(spec: ConverterSpec) -> float:
    """How much worse the result gets by taking this edge. Lower is better."""
    cost = 10.0 + _LOSSINESS_PENALTY.get(spec.lossiness, 4.0)
    # Below-par converters are fallbacks: a good two-step route should beat them.
    cost += (10 - spec.priority) * 1.5 if spec.priority < 10 else -min(3.0, (spec.priority - 10) * 0.1)
    return cost


# Cross-domain transitions that make sense automatically even when
# allow_cross_domain=False (i.e. normal user-expected conversions).
_NATURAL_CROSS_FAMILY: set[tuple[str, str]] = {
    ("video", "audio"),
    ("video", "image"),
    ("video", "subtitle"),
    ("document", "image"),
    ("image", "document"),
    ("image", "ocr"),
    ("ocr", "document"),
    ("web", "document"),
    ("web", "data"),
    ("data", "document"),
    ("document", "data"),
    ("ebook", "document"),
    ("document", "ebook"),
    ("3d_model", "image"),
    ("font", "font"),
    ("audio", "subtitle"), ("audio", "document"), ("video", "document"), ("document", "audio"),
    ("subtitle", "document"), ("subtitle", "data"), ("ebook", "image"), ("image", "video"), ("audio", "video"),
}


AvailabilityCheck = Callable[[ConverterSpec], bool]


class _PrimaryEdgesView(dict):
    """Backward-compatible mapping returning the highest-priority edge per (src, dst)."""
    pass


class Registry:
    def __init__(self) -> None:
        self._multi_edges: dict[tuple[str, str], list[ConverterSpec]] = {}
        self._edges: dict[tuple[str, str], ConverterSpec] = _PrimaryEdgesView()
        self._graph: Optional[dict[str, list[ConverterSpec]]] = None

    def register(
        self,
        src: str,
        dst: str,
        *,
        backend: str,
        requires_binary: Optional[str] = None,
        family: str = "data",
        description: str = "",
        lossy: bool = False,
        options: Optional[list[OptionSpec]] = None,
        supports_progress: bool = False,
        intent: str = "convert",
        priority: int = 10,
        lossiness: str = "",
        multi_output: bool = False,
        caveats: Optional[Iterable[str]] = None,
        requires_module: Optional[str] = None,
        available: Optional[Callable[[], bool]] = None,
        terminal: bool = False,
        auto: bool = True,
    ):
        """Decorator: register `func` as a converter edge for src -> dst."""
        def deco(func: Callable[..., ConversionResult]):
            spec = ConverterSpec(
                src=_norm(src),
                dst=_norm(dst),
                func=func,
                backend=backend,
                requires_binary=requires_binary,
                family=family,
                description=description,
                lossy=lossy,
                options=tuple(options or ()),
                supports_progress=supports_progress,
                intent=intent,
                priority=priority,
                lossiness=lossiness,
                multi_output=multi_output,
                caveats=tuple(caveats or ()),
                requires_module=requires_module,
                available=available,
                terminal=terminal,
                auto=auto,
            )
            bucket = self._multi_edges.setdefault(spec.key, [])
            # Replace only if exact same (src, dst, backend, intent) is re-registered
            bucket[:] = [
                existing for existing in bucket
                if not (existing.backend == spec.backend and existing.intent == spec.intent)
            ]
            bucket.append(spec)
            bucket.sort(key=_edge_sort_key)
            self._edges[spec.key] = bucket[0]
            self._graph = None
            return func
        return deco

    def all_specs(self) -> list[ConverterSpec]:
        specs: list[ConverterSpec] = []
        for bucket in self._multi_edges.values():
            specs.extend(bucket)
        return specs

    def all_formats(self) -> set[str]:
        fmts = {f for pair in self._multi_edges for f in pair}
        fmts.discard(WILDCARD)
        return fmts

    def direct_edges(
        self,
        src: str,
        dst: str,
        *,
        backend: Optional[str] = None,
        intent: Optional[str] = None,
    ) -> list[ConverterSpec]:
        """All direct converter specs for (src, dst), ranked best-first."""
        bucket = list(self._multi_edges.get((_norm(src), _norm(dst)), ()))
        if not bucket and _norm(src) != _norm(dst):
            bucket = list(self._multi_edges.get((WILDCARD, _norm(dst)), ()))
        if backend:
            b = backend.lower()
            bucket = [s for s in bucket if s.backend.lower() == b]
        if intent:
            it = intent.lower()
            bucket = [s for s in bucket if s.intent.lower() == it]
        return bucket

    def direct(
        self,
        src: str,
        dst: str,
        *,
        backend: Optional[str] = None,
        intent: Optional[str] = None,
    ) -> Optional[ConverterSpec]:
        edges = self.direct_edges(src, dst, backend=backend, intent=intent)
        return edges[0] if edges else None

    def _build_graph(self) -> dict[str, list[ConverterSpec]]:
        if self._graph is None:
            graph: dict[str, list[ConverterSpec]] = {}
            for bucket in self._multi_edges.values():
                for spec in bucket:
                    graph.setdefault(spec.src, []).append(spec)
            self._graph = graph
        return self._graph

    def _is_transition_allowed(
        self,
        spec: ConverterSpec,
        prev_family: Optional[str],
        allow_cross_domain: bool,
    ) -> bool:
        if allow_cross_domain or prev_family is None or prev_family == spec.family:
            return True
        return (prev_family, spec.family) in _NATURAL_CROSS_FAMILY

    def _search(
        self,
        src: str,
        dst: Optional[str],
        *,
        backend: Optional[str] = None,
        intent: Optional[str] = None,
        allow_cross_domain: bool = True,
        max_hops: int = 4,
        is_available: Optional[AvailabilityCheck] = None,
        exclude: frozenset[str] = frozenset(),
        require_available: bool = False,
    ) -> dict[str, list[ConverterSpec]]:
        """Dijkstra from `src`. Returns {format: best path}, stopping early at `dst`."""
        graph = self._build_graph()
        usable: dict[str, bool] = {}

        def can_run(spec: ConverterSpec) -> bool:
            if is_available is None:
                return True
            if spec.edge_id not in usable:
                usable[spec.edge_id] = is_available(spec)
            return usable[spec.edge_id]

        found: dict[str, list[ConverterSpec]] = {}
        done: set[tuple] = set()
        counter = 0
        # (cost, tiebreak, node, backend seen, intent seen, flattened, path)
        heap: list[tuple] = [(0.0, 0, src, backend is None, intent is None, False, [])]
        while heap:
            cost, _, node, ok_b, ok_i, flat, path = heapq.heappop(heap)
            state = (node, ok_b, ok_i, flat, bool(path and path[-1].terminal))
            if state in done:
                continue
            done.add(state)
            if path and ok_b and ok_i and node not in found:
                found[node] = path
                if node == dst:
                    return found
            if len(path) >= max_hops or (path and path[-1].terminal):
                continue

            visited = {src, *(s.dst for s in path)}
            for spec in graph.get(node, ()):
                if spec.dst in visited or spec.edge_id in exclude:
                    continue
                hit_b = backend is not None and spec.backend.lower() == backend
                hit_i = intent is not None and spec.intent.lower() == intent
                if not spec.auto and not (hit_b or hit_i):
                    continue
                if flat and spec.intent in _EXTRACTIVE:
                    continue
                if spec.intent == "speak" and any(s.intent == "transcribe" for s in path):
                    continue  # speech -> text -> computer voice is never what anyone wants
                if spec.terminal and dst is not None and spec.dst != dst:
                    continue
                if not self._is_transition_allowed(spec, path[-1].family if path else None, allow_cross_domain):
                    continue
                step = _edge_cost(spec)
                if not can_run(spec):
                    if require_available:
                        continue
                    step += _UNAVAILABLE_PENALTY
                if hit_b or hit_i:
                    step = max(0.1, step - 5.0)
                counter += 1
                heapq.heappush(heap, (
                    cost + step, counter, spec.dst, ok_b or hit_b, ok_i or hit_i,
                    flat or spec.intent in _FLATTENING, path + [spec],
                ))
        return found

    def find_path(
        self,
        src: str,
        dst: str,
        *,
        backend: Optional[str] = None,
        intent: Optional[str] = None,
        allow_cross_domain: bool = True,
        max_hops: int = 4,
        is_available: Optional[AvailabilityCheck] = None,
        exclude: Iterable[str] = (),
        require_available: bool = False,
    ) -> Optional[list[ConverterSpec]]:
        """Best conversion path from src to dst, or None.

        `backend` / `intent` must be satisfied by at least one hop. Pass
        `is_available` to prefer converters whose tools are installed, and
        `exclude` (edge ids) to route around converters that already failed.
        """
        src, dst = _norm(src), _norm(dst)
        if src == dst:
            return []
        backend = backend.lower() if backend else None
        intent = intent.lower() if intent else None
        excluded = frozenset(exclude)

        # An installed, first-class direct converter always beats a chain.
        for spec in self.direct_edges(src, dst, backend=backend, intent=intent):
            if spec.edge_id in excluded or not (spec.auto or backend or intent):
                continue
            if spec.priority >= 8 and (is_available is None or is_available(spec)):
                return [spec]

        found = self._search(
            src, dst, backend=backend, intent=intent, allow_cross_domain=allow_cross_domain,
            max_hops=max_hops, is_available=is_available, exclude=excluded, require_available=require_available,
        )
        if dst in found:
            return found[dst]
        # Last resorts: a direct edge that is not normally automatic.
        for spec in self.direct_edges(src, dst, backend=backend, intent=intent):
            if spec.edge_id not in excluded and not (require_available and is_available and not is_available(spec)):
                return [spec]
        return None

    def find_alternatives(
        self,
        src: str,
        dst: str,
        *,
        limit: int = 6,
        allow_cross_domain: bool = True,
        is_available: Optional[AvailabilityCheck] = None,
    ) -> list[list[ConverterSpec]]:
        """Distinct ways to get from src to dst, best first."""
        src, dst = _norm(src), _norm(dst)
        if src == dst:
            return []
        results: list[list[ConverterSpec]] = []
        seen: set[tuple[str, ...]] = set()

        def add(path: Optional[list[ConverterSpec]]) -> None:
            if path and len(results) < limit:
                # A detour through the same tools (mp4 → mkv → gif) is not a real alternative.
                if any(len(r) < len(path) and {s.backend for s in path} <= {s.backend for s in r} for r in results):
                    return
                sig = tuple(s.edge_id for s in path)
                if sig not in seen:
                    seen.add(sig)
                    results.append(path)

        opts: dict = {"allow_cross_domain": allow_cross_domain, "is_available": is_available}
        add(self.find_path(src, dst, **opts))
        for spec in self.direct_edges(src, dst):
            add([spec])
        # Knock out one edge of each known route at a time to surface the next-best chain.
        frontier = list(results)
        while frontier and len(results) < limit:
            for spec in frontier.pop(0):
                before = len(results)
                blocked = {s.edge_id for s in self.direct_edges(src, dst)} | {spec.edge_id}
                add(self.find_path(src, dst, exclude=blocked, require_available=is_available is not None, **opts))
                if len(results) > before:
                    frontier.append(results[-1])
        return results

    def reachable_targets(
        self,
        src: str,
        *,
        allow_cross_domain: bool = True,
        is_available: Optional[AvailabilityCheck] = None,
    ) -> dict[str, list[ConverterSpec]]:
        """Every format reachable from src, mapped to its best path."""
        src = _norm(src)
        results = self._search(src, None, allow_cross_domain=allow_cross_domain, is_available=is_available)
        for (s, d), bucket in self._multi_edges.items():
            if s not in (src, WILDCARD) or d == src:
                continue
            best = next((e for e in bucket if e.priority >= 8 and (e.auto or d not in results)
                         and (is_available is None or is_available(e))), None)
            if s == src and best:
                results[d] = [best]
            elif d not in results:
                results[d] = [bucket[0]]
        return results

    def combined_options(self, path: list[ConverterSpec]) -> list[OptionSpec]:
        """All options across every hop in a path, flattened for parsing.

        If two hops share the exact same option name & flags (e.g. a shared
        option across hops), deduplicate cleanly instead of crashing.
        """
        combined: list[OptionSpec] = []
        seen_by_flag: dict[str, OptionSpec] = {}
        seen_names: set[str] = set()
        for spec in path:
            for opt in spec.options:
                if opt.name in seen_names:
                    continue
                colliding_other = None
                for fl in opt.flags:
                    if fl in seen_by_flag and seen_by_flag[fl].name != opt.name:
                        colliding_other = fl
                        break
                if colliding_other:
                    continue  # the earlier hop keeps the flag; this one uses its default
                for fl in opt.flags:
                    seen_by_flag[fl] = opt
                seen_names.add(opt.name)
                combined.append(opt)
        return combined

    def all_options(self) -> dict[str, list[OptionSpec]]:
        """All options across the entire registry, grouped by family."""
        families: dict[str, list[OptionSpec]] = {}
        seen_by_family: dict[str, set[str]] = {}
        for spec in self.all_specs():
            seen = seen_by_family.setdefault(spec.family, set())
            for opt in spec.options:
                if opt.name not in seen:
                    seen.add(opt.name)
                    families.setdefault(spec.family, []).append(opt)
        return families

    def known_binaries(self) -> set[str]:
        return {spec.requires_binary for spec in self.all_specs() if spec.requires_binary}

    def required_binaries(self, path: list[ConverterSpec]) -> list[str]:
        seen: list[str] = []
        for spec in path:
            if spec.requires_binary and spec.requires_binary not in seen:
                seen.append(spec.requires_binary)
        return seen

    def formats_by_family(self) -> dict[str, set[str]]:
        """All formats grouped by their primary converter family."""
        families: dict[str, set[str]] = {}
        for spec in self._edges.values():
            if spec.src != WILDCARD:
                families.setdefault(spec.family, set()).add(spec.src)
            families.setdefault(spec.family, set()).add(spec.dst)
        return families

    def edges_by_family(self, *, include_alternates: bool = False) -> dict[str, list[ConverterSpec]]:
        """Edges grouped by family."""
        families: dict[str, list[ConverterSpec]] = {}
        source = self.all_specs() if include_alternates else list(self._edges.values())
        for spec in source:
            families.setdefault(spec.family, []).append(spec)
        return families

    def family_backends(self) -> dict[str, set[str]]:
        result: dict[str, set[str]] = {}
        for spec in self.all_specs():
            result.setdefault(spec.family, set()).add(spec.backend)
        return result

    def validate(self) -> list[str]:
        """Validate registry invariants and return any issue descriptions."""
        issues: list[str] = []
        for key, bucket in self._multi_edges.items():
            if not bucket:
                issues.append(f"Empty edge bucket for {key}")
                continue
            seen_ids: set[tuple[str, str]] = set()
            for spec in bucket:
                ident = (spec.backend, spec.intent)
                if ident in seen_ids:
                    issues.append(f"Duplicate edge {key} backend={spec.backend} intent={spec.intent}")
                seen_ids.add(ident)
                flag_owner: dict[str, str] = {}
                for opt in spec.options:
                    for fl in opt.flags:
                        if fl in flag_owner and flag_owner[fl] != opt.name:
                            issues.append(
                                f"Intra-edge flag collision on {spec.edge_id}: {fl} "
                                f"({flag_owner[fl]} vs {opt.name})"
                            )
                        flag_owner[fl] = opt.name
        return issues


def _norm(fmt: str) -> str:
    return normalize(fmt)


# Single shared instance every converter module registers against.
registry = Registry()
register = registry.register
