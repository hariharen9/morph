"""
registry.py — morph's multi-edge weighted conversion graph router.

Every converter registers itself as a directed edge `(src, dst)` with explicit
metadata: backend, family, intent ("convert" | "extract" | "ocr" | "qr" |
"render" | "vectorize"), priority, lossiness level, optional caveats, and
multi-output capability.

Multiple backends/intents can coexist for the same `(src, dst)` pair without
alphabetical import-order overwriting (for example, `png -> txt` offers both
Tesseract OCR and pyzbar QR/barcode decoding). Route selection uses cost-aware
Dijkstra search that prefers direct -> lossless -> high-priority -> same-domain
paths, while allowing users to explicitly select `--backend` or `--intent`.
"""

from __future__ import annotations

import heapq
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Literal, Optional

IntentType = Literal["convert", "extract", "ocr", "qr", "render", "vectorize"]
LossinessLevel = Literal["lossless", "metadata_loss", "visual_loss", "structural_loss"]

_LOSSINESS_PENALTY: dict[str, float] = {
    "lossless": 0.0,
    "metadata_loss": 0.8,
    "visual_loss": 1.6,
    "structural_loss": 2.4,
}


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
    intent_rank = {
        "convert": 0,
        "render": 1,
        "vectorize": 1,
        "extract": 2,
        "ocr": 2,
        "qr": 3,
    }.get(spec.intent, 4)
    loss_rank = _LOSSINESS_PENALTY.get(spec.lossiness, 2.0)
    return (-spec.priority, intent_rank, loss_rank, spec.backend, spec.edge_id)


def _edge_cost(spec: ConverterSpec, prev_family: Optional[str] = None) -> float:
    """Cost heuristic for Dijkstra shortest-quality path selection.

    Direct hops dominate (base cost 10), then quality/lossiness, priority,
    intent, and cross-domain transitions add small tie-breaking penalties.
    """
    cost = 10.0
    cost += _LOSSINESS_PENALTY.get(spec.lossiness, 2.0)
    cost += max(-3.0, min(3.0, (10 - spec.priority) * 0.1))
    if spec.intent == "qr":
        cost += 0.9
    elif spec.intent == "ocr":
        cost += 0.6
    elif spec.intent == "extract":
        cost += 0.3
    if prev_family and prev_family != spec.family:
        cost += 2.5
    return max(0.1, cost)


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
}


class _PrimaryEdgesView(dict):
    """Backward-compatible mapping returning the highest-priority edge per (src, dst)."""
    pass


class Registry:
    def __init__(self) -> None:
        self._multi_edges: dict[tuple[str, str], list[ConverterSpec]] = {}
        self._edges: dict[tuple[str, str], ConverterSpec] = _PrimaryEdgesView()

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
            return func
        return deco

    def all_specs(self) -> list[ConverterSpec]:
        specs: list[ConverterSpec] = []
        for bucket in self._multi_edges.values():
            specs.extend(bucket)
        return specs

    def all_formats(self) -> set[str]:
        fmts: set[str] = set()
        for s, d in self._multi_edges:
            fmts.add(s)
            fmts.add(d)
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
        graph: dict[str, list[ConverterSpec]] = {}
        for bucket in self._multi_edges.values():
            for spec in bucket:
                graph.setdefault(spec.src, []).append(spec)
        return graph

    def _is_transition_allowed(
        self,
        spec: ConverterSpec,
        prev_family: Optional[str],
        allow_cross_domain: bool,
    ) -> bool:
        if allow_cross_domain or prev_family is None or prev_family == spec.family:
            return True
        return (prev_family, spec.family) in _NATURAL_CROSS_FAMILY

    def find_path(
        self,
        src: str,
        dst: str,
        *,
        backend: Optional[str] = None,
        intent: Optional[str] = None,
        allow_cross_domain: bool = True,
        max_hops: int = 5,
    ) -> Optional[list[ConverterSpec]]:
        """Cost-aware shortest conversion path from src to dst.

        If `backend` or `intent` is specified, the selected path must include
        at least one hop matching that constraint (or match directly for 1-hop).
        """
        src, dst = _norm(src), _norm(dst)
        if src == dst:
            return []

        want_backend = backend.lower() if backend else None
        want_intent = intent.lower() if intent else None

        # Fast-path direct edge when available
        direct_matches = self.direct_edges(src, dst, backend=want_backend, intent=want_intent)
        if direct_matches:
            return [direct_matches[0]]

        graph = self._build_graph()
        counter = 0
        # heap entries: (cost, hops, counter, node, matched_backend, matched_intent, prev_family, path)
        heap: list[tuple[float, int, int, str, bool, bool, Optional[str], list[ConverterSpec]]] = [
            (0.0, 0, counter, src, want_backend is None, want_intent is None, None, [])
        ]
        best_cost: dict[tuple[str, bool, bool], float] = {}

        while heap:
            cost, hops, _, node, ok_b, ok_i, prev_fam, path = heapq.heappop(heap)
            state = (node, ok_b, ok_i)
            if state in best_cost and cost >= best_cost[state]:
                continue
            best_cost[state] = cost

            if node == dst and ok_b and ok_i:
                return path
            if hops >= max_hops:
                continue

            for spec in graph.get(node, []):
                if any(s.src == spec.dst for s in path) or spec.dst == src:
                    continue
                if not self._is_transition_allowed(spec, prev_fam, allow_cross_domain):
                    continue
                new_ok_b = ok_b or (spec.backend.lower() == want_backend)
                new_ok_i = ok_i or (spec.intent.lower() == want_intent)
                # Keep direct-style search tight: don't take a hop that passes through dst
                # without satisfying constraints
                step_cost = _edge_cost(spec, prev_fam)
                if want_backend and spec.backend.lower() == want_backend:
                    step_cost -= 3.0
                if want_intent and spec.intent.lower() == want_intent:
                    step_cost -= 3.0
                step_cost = max(0.1, step_cost)
                new_cost = cost + step_cost
                new_state = (spec.dst, new_ok_b, new_ok_i)
                if new_state in best_cost and new_cost >= best_cost[new_state]:
                    continue
                counter += 1
                heapq.heappush(
                    heap,
                    (new_cost, hops + 1, counter, spec.dst, new_ok_b, new_ok_i, spec.family, path + [spec]),
                )
        return None

    def find_alternatives(
        self,
        src: str,
        dst: str,
        *,
        limit: int = 6,
        allow_cross_domain: bool = True,
    ) -> list[list[ConverterSpec]]:
        """Return distinct direct/alternate routes from src to dst, ranked best-first."""
        src, dst = _norm(src), _norm(dst)
        if src == dst:
            return []

        results: list[list[ConverterSpec]] = []
        seen_sigs: set[tuple[str, ...]] = set()

        # First include all direct edges
        for spec in self.direct_edges(src, dst):
            sig = (spec.edge_id,)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                results.append([spec])
            if len(results) >= limit:
                return results

        # Then best overall route if not yet listed
        primary = self.find_path(src, dst, allow_cross_domain=allow_cross_domain)
        if primary:
            sig = tuple(s.edge_id for s in primary)
            if sig not in seen_sigs:
                seen_sigs.add(sig)
                results.append(primary)

        # Also check distinct intent/backend single-constraint variants
        for spec in self._build_graph().get(src, []):
            if len(results) >= limit:
                break
            if spec.dst == dst:
                continue
            tail = self.find_path(spec.dst, dst, allow_cross_domain=allow_cross_domain, max_hops=3)
            if tail and not any(t.src == src or t.dst == src for t in tail):
                candidate = [spec] + tail
                sig = tuple(s.edge_id for s in candidate)
                if sig not in seen_sigs:
                    seen_sigs.add(sig)
                    results.append(candidate)

        return results[:limit]

    def reachable_targets(
        self,
        src: str,
        *,
        allow_cross_domain: bool = True,
    ) -> dict[str, list[ConverterSpec]]:
        """Every format reachable from src, mapped to its best path."""
        src = _norm(src)
        graph = self._build_graph()

        results: dict[str, list[ConverterSpec]] = {}
        best_cost: dict[str, float] = {src: 0.0}
        counter = 0
        heap: list[tuple[float, int, str, Optional[str], list[ConverterSpec]]] = [
            (0.0, counter, src, None, [])
        ]

        while heap:
            cost, _, node, prev_fam, path = heapq.heappop(heap)
            if cost > best_cost.get(node, float("inf")):
                continue
            if node != src and node not in results:
                results[node] = path
            if len(path) >= 5:
                continue
            for spec in graph.get(node, []):
                if spec.dst == src or any(s.src == spec.dst for s in path):
                    continue
                if not self._is_transition_allowed(spec, prev_fam, allow_cross_domain):
                    continue
                new_cost = cost + _edge_cost(spec, prev_fam)
                if new_cost < best_cost.get(spec.dst, float("inf")):
                    best_cost[spec.dst] = new_cost
                    results[spec.dst] = path + [spec]
                    counter += 1
                    heapq.heappush(heap, (new_cost, counter, spec.dst, spec.family, path + [spec]))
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
                    raise ValueError(
                        f"Flag collision on {colliding_other!r} between "
                        f"{seen_by_flag[colliding_other].name!r} and {opt.name!r}"
                    )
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
    return fmt.lower().lstrip(".")


# extensions where the true format spans more than one suffix
_COMPOUND_EXTENSIONS = {
    ".tar.gz": "tar.gz", ".tgz": "tar.gz",
    ".tar.bz2": "tar.bz2", ".tbz2": "tar.bz2",
    ".tar.xz": "tar.xz", ".txz": "tar.xz",
}


def detect_format(path: Path) -> str:
    """Format id for a file path, correctly handling compound extensions
    like .tar.gz (where Path.suffix alone would only see '.gz')."""
    name = path.name.lower()
    for ext, fmt in _COMPOUND_EXTENSIONS.items():
        if name.endswith(ext):
            return fmt
    return _norm(path.suffix)


# Single shared instance every converter module registers against.
registry = Registry()
register = registry.register
