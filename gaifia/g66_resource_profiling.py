"""G66: collect raw multi-dimensional resource measurements without guessing CCU."""
from __future__ import annotations

from dataclasses import dataclass
import math
import os
from pathlib import Path
import platform
import statistics
import sys
import time
from typing import Iterable

try:
    import resource as _resource
except ImportError:  # pragma: no cover - platform dependent
    _resource = None

from .capacity import DIMENSIONS, ResourceVector
from .core import GaifiaError, stable_digest


def _read_process_io() -> tuple[int, int] | None:
    try:
        values = {}
        for line in Path("/proc/self/io").read_text(encoding="ascii").splitlines():
            key, value = line.split(":", 1)
            if key in {"rchar", "wchar"}:
                values[key] = int(value.strip())
        if set(values) == {"rchar", "wchar"}:
            return values["rchar"], values["wchar"]
    except (OSError, ValueError):
        return None
    return None


def _peak_rss_bytes() -> int | None:
    try:
        for line in Path("/proc/self/status").read_text(encoding="ascii").splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    if _resource is None:
        return None
    try:
        value = _resource.getrusage(_resource.RUSAGE_SELF).ru_maxrss
        return int(value * (1024 if sys.platform.startswith("linux") else 1))
    except (AttributeError, OSError, ValueError):
        return None


def _durable_bytes(paths: tuple[Path, ...]) -> int:
    total = 0
    for path in paths:
        if path.is_file():
            total += path.stat().st_size
        elif path.is_dir():
            total += sum(item.stat().st_size for item in path.rglob("*") if item.is_file())
    return total


@dataclass(frozen=True, slots=True)
class ResourceObservation:
    observation_id: str
    benchmark_id: str
    benchmark_revision: str
    code_revision: str
    device_class: str
    python_version: str
    vector: ResourceVector
    cpu_seconds: float
    wall_seconds: float
    measurement_complete: bool
    missing_metrics: tuple[str, ...]

    def __post_init__(self) -> None:
        for name in ("observation_id", "benchmark_id", "benchmark_revision",
                     "code_revision", "device_class", "python_version"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"resource observation {name} is required")
        if not isinstance(self.vector, ResourceVector):
            raise GaifiaError("resource observation requires a raw ResourceVector")
        for name in ("cpu_seconds", "wall_seconds"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value < 0:
                raise GaifiaError(f"{name} must be finite and non-negative")
        if not isinstance(self.measurement_complete, bool):
            raise GaifiaError("measurement_complete must be boolean")
        object.__setattr__(self, "missing_metrics", tuple(self.missing_metrics))


class ResourceMeter:
    """Instrumented workload meter; counters are explicit and OS metrics are sampled."""

    def __init__(
        self,
        observation_id: str,
        benchmark_id: str,
        benchmark_revision: str,
        code_revision: str,
        device_class: str,
        *,
        tracked_paths: Iterable[str | os.PathLike[str]] = (),
    ):
        self.observation_id = observation_id
        self.benchmark_id = benchmark_id
        self.benchmark_revision = benchmark_revision
        self.code_revision = code_revision
        self.device_class = device_class
        self.tracked_paths = tuple(Path(path) for path in tracked_paths)
        self._started = False
        self._finished = False
        self._work_units = 0
        self._dependency_checks = 0
        self._validation_checks = 0
        self._cpu_start = 0.0
        self._wall_start = 0.0
        self._io_start: tuple[int, int] | None = None
        self._observation: ResourceObservation | None = None

    def start(self) -> "ResourceMeter":
        if self._started:
            raise GaifiaError("resource meter has already started")
        self._started = True
        self._cpu_start = time.process_time()
        self._wall_start = time.perf_counter()
        self._io_start = _read_process_io()
        return self

    def _ensure_active(self) -> None:
        if not self._started or self._finished:
            raise GaifiaError("resource counters require an active measurement")

    def record_work(self, units: int = 1) -> None:
        self._ensure_active()
        if isinstance(units, bool) or not isinstance(units, int) or units < 0:
            raise GaifiaError("work units must be a non-negative integer")
        self._work_units += units

    def record_dependency_checks(self, checks: int = 1) -> None:
        self._ensure_active()
        if isinstance(checks, bool) or not isinstance(checks, int) or checks < 0:
            raise GaifiaError("dependency checks must be a non-negative integer")
        self._dependency_checks += checks

    def record_validation_checks(self, checks: int = 1) -> None:
        self._ensure_active()
        if isinstance(checks, bool) or not isinstance(checks, int) or checks < 0:
            raise GaifiaError("validation checks must be a non-negative integer")
        self._validation_checks += checks

    def finish(self) -> ResourceObservation:
        if not self._started or self._finished:
            raise GaifiaError("resource meter must be started and can finish only once")
        self._finished = True
        cpu_seconds = max(0.0, time.process_time() - self._cpu_start)
        wall_seconds = max(0.0, time.perf_counter() - self._wall_start)
        io_end = _read_process_io()
        peak_rss = _peak_rss_bytes()
        missing = []
        read_bytes = written_bytes = 0
        if self._io_start is None or io_end is None:
            missing.extend(("read_bytes", "written_bytes"))
        else:
            read_bytes = max(0, io_end[0] - self._io_start[0])
            written_bytes = max(0, io_end[1] - self._io_start[1])
        if peak_rss is None:
            missing.append("peak_memory_bytes")
            peak_rss = 0
        vector = ResourceVector(
            work_units=self._work_units,
            peak_memory_bytes=peak_rss,
            durable_bytes=_durable_bytes(self.tracked_paths),
            read_bytes=read_bytes,
            written_bytes=written_bytes,
            dependency_checks=self._dependency_checks,
            validation_checks=self._validation_checks,
        )
        self._observation = ResourceObservation(
            self.observation_id, self.benchmark_id, self.benchmark_revision,
            self.code_revision, self.device_class,
            ".".join(platform.python_version_tuple()[:3]),
            vector, cpu_seconds, wall_seconds, not missing, tuple(missing),
        )
        return self._observation

    @property
    def observation(self) -> ResourceObservation | None:
        return self._observation

    def __enter__(self) -> "ResourceMeter":
        return self.start()

    def __exit__(self, exc_type, exc, traceback) -> bool:
        if self._started and not self._finished:
            self.finish()
        return False


@dataclass(frozen=True, slots=True)
class ResourceProfileSummary:
    benchmark_id: str
    benchmark_revision: str
    code_revision: str
    device_class: str
    sample_count: int
    median_vector: ResourceVector
    minimum_vector: ResourceVector
    maximum_vector: ResourceVector
    median_cpu_seconds: float
    median_wall_seconds: float
    p95_wall_seconds: float
    measurement_complete: bool
    summary_digest: str


def summarize_resource_observations(
    observations: Iterable[ResourceObservation],
    *,
    minimum_samples: int = 3,
) -> ResourceProfileSummary:
    rows = tuple(observations)
    if (isinstance(minimum_samples, bool) or not isinstance(minimum_samples, int)
            or minimum_samples < 3):
        raise GaifiaError("minimum_samples must be an integer of at least three")
    if len(rows) < minimum_samples:
        raise GaifiaError("resource profile requires at least three repeated observations")
    if any(not isinstance(row, ResourceObservation) for row in rows):
        raise GaifiaError("resource profile contains an invalid observation")
    if len({row.observation_id for row in rows}) != len(rows):
        raise GaifiaError("resource observation IDs must be unique")
    identity = {
        (row.benchmark_id, row.benchmark_revision, row.code_revision, row.device_class)
        for row in rows
    }
    if len(identity) != 1:
        raise GaifiaError("resource observations must share benchmark, revision and device class")
    values = {name: [getattr(row.vector, name) for row in rows] for name in DIMENSIONS}
    median_vector = ResourceVector(**{
        name: int(statistics.median(items)) for name, items in values.items()
    })
    minimum_vector = ResourceVector(**{name: min(items) for name, items in values.items()})
    maximum_vector = ResourceVector(**{name: max(items) for name, items in values.items()})
    cpu = statistics.median(row.cpu_seconds for row in rows)
    wall_values = sorted(row.wall_seconds for row in rows)
    p95_index = max(0, math.ceil(.95 * len(wall_values)) - 1)
    wall_median = statistics.median(wall_values)
    benchmark_id, benchmark_revision, code_revision, device_class = next(iter(identity))
    complete = all(row.measurement_complete for row in rows)
    payload = {
        "benchmark_id": benchmark_id, "benchmark_revision": benchmark_revision,
        "code_revision": code_revision, "device_class": device_class,
        "observations": [
            {
                "id": row.observation_id, "vector": row.vector.as_dict(),
                "cpu_seconds": row.cpu_seconds, "wall_seconds": row.wall_seconds,
                "complete": row.measurement_complete, "missing": row.missing_metrics,
            } for row in rows
        ],
        "median_vector": median_vector.as_dict(),
        "minimum_vector": minimum_vector.as_dict(),
        "maximum_vector": maximum_vector.as_dict(),
        "median_cpu_seconds": cpu, "median_wall_seconds": wall_median,
        "p95_wall_seconds": wall_values[p95_index], "measurement_complete": complete,
    }
    return ResourceProfileSummary(
        benchmark_id, benchmark_revision, code_revision, device_class,
        len(rows), median_vector, minimum_vector, maximum_vector,
        cpu, wall_median, wall_values[p95_index], complete, stable_digest(payload),
    )


__all__ = [
    "ResourceMeter", "ResourceObservation", "ResourceProfileSummary",
    "summarize_resource_observations",
]
