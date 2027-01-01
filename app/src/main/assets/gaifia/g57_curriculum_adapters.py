"""G57: allowlisted typed curriculum adapter registry.

Adapters normalize bounded source streams into the shared Experience type.
Only registered format/version pairs may be invoked; adapters never train.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterable

from .core import GaifiaError
from .g25_curriculum import DatasetMetadata, Experience
from .g33_stream_intake import StreamIntakeResult, read_jsonl_experiences
from .g56_data_governance import SplitManifest, build_split_manifest


@dataclass(frozen=True, slots=True)
class AdapterRequest:
    metadata: DatasetMetadata
    lines: Iterable[bytes | str]
    expected_stream_sha256: str
    max_records: int = 100_000
    max_line_bytes: int = 1_000_000
    max_total_bytes: int = 100_000_000


@dataclass(frozen=True, slots=True)
class AdapterOutput:
    experiences: tuple[Experience, ...]
    rejected: tuple[str, ...]
    stream_sha256: str
    bytes_read: int
    lines_read: int


Adapter = Callable[[AdapterRequest], AdapterOutput]


@dataclass(frozen=True, slots=True)
class AdapterSpec:
    format_id: str
    schema_version: int
    supported_domains: tuple[str, ...]
    adapter_version: str
    decode: Adapter

    def __post_init__(self) -> None:
        if (not isinstance(self.format_id, str) or not self.format_id.strip()
                or not isinstance(self.adapter_version, str) or not self.adapter_version.strip()):
            raise GaifiaError("adapter identity and version are required")
        if isinstance(self.schema_version, bool) or not isinstance(self.schema_version, int) or self.schema_version < 1:
            raise GaifiaError("adapter schema version must be positive")
        domains = tuple(self.supported_domains)
        if not domains or any(not isinstance(x, str) or not x for x in domains) or len(set(domains)) != len(domains):
            raise GaifiaError("adapter must declare unique supported domains")
        object.__setattr__(self, "supported_domains", domains)
        if not callable(self.decode):
            raise GaifiaError("adapter decoder must be callable")


@dataclass(frozen=True, slots=True)
class PreparedCurriculum:
    format_id: str
    schema_version: int
    adapter_version: str
    experiences: tuple[Experience, ...]
    rejected: tuple[str, ...]
    stream_sha256: str
    bytes_read: int
    lines_read: int
    split_manifest: SplitManifest


def _jsonl_v1(request: AdapterRequest) -> AdapterOutput:
    result: StreamIntakeResult = read_jsonl_experiences(
        request.metadata, request.lines,
        expected_stream_sha256=request.expected_stream_sha256,
        max_records=request.max_records,
        max_line_bytes=request.max_line_bytes,
        max_total_bytes=request.max_total_bytes,
    )
    return AdapterOutput(result.experiences, result.rejected,
                         result.stream_sha256, result.bytes_read, result.lines_read)


class CurriculumAdapterRegistry:
    """Explicit in-process registry; no imports, eval, or dynamic code loading."""

    def __init__(self) -> None:
        self._adapters: dict[tuple[str, int], AdapterSpec] = {}

    def register(self, spec: AdapterSpec) -> None:
        key = (spec.format_id, spec.schema_version)
        if key in self._adapters:
            raise GaifiaError(f"adapter already registered: {key[0]} v{key[1]}")
        self._adapters[key] = spec

    def get(self, format_id: str, schema_version: int) -> AdapterSpec:
        try:
            return self._adapters[(format_id, schema_version)]
        except KeyError as exc:
            raise GaifiaError(f"unregistered curriculum adapter: {format_id} v{schema_version}") from exc

    def prepare(
        self,
        request: AdapterRequest,
        *,
        format_id: str,
        schema_version: int,
        seed: int = 0,
        train_fraction: float = 0.80,
        validation_fraction: float = 0.10,
        test_fraction: float = 0.10,
    ) -> PreparedCurriculum:
        spec = self.get(format_id, schema_version)
        if request.metadata.domain not in spec.supported_domains:
            raise GaifiaError("adapter does not support dataset domain")
        for limit in (request.max_records, request.max_line_bytes, request.max_total_bytes):
            if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
                raise GaifiaError("adapter request budgets must be positive integers")
        output = spec.decode(request)
        if not isinstance(output, AdapterOutput):
            raise GaifiaError("adapter returned an invalid output type")
        if not isinstance(output.experiences, tuple) or any(
                not isinstance(item, Experience) for item in output.experiences):
            raise GaifiaError("adapter returned an invalid Experience collection")
        if output.stream_sha256 != request.expected_stream_sha256:
            raise GaifiaError("adapter output stream digest mismatch")
        split = build_split_manifest(
            request.metadata, output.experiences, seed=seed,
            train_fraction=train_fraction,
            validation_fraction=validation_fraction,
            test_fraction=test_fraction,
            max_records=request.max_records,
        )
        return PreparedCurriculum(
            spec.format_id, spec.schema_version, spec.adapter_version,
            output.experiences, output.rejected, output.stream_sha256,
            output.bytes_read, output.lines_read, split,
        )


def default_curriculum_registry() -> CurriculumAdapterRegistry:
    registry = CurriculumAdapterRegistry()
    from .g25_curriculum import DOMAINS
    registry.register(AdapterSpec(
        "jsonl", 1, tuple(DOMAINS), "gaifia-jsonl-adapter/1", _jsonl_v1,
    ))
    return registry


__all__ = [
    "AdapterOutput", "AdapterRequest", "AdapterSpec", "CurriculumAdapterRegistry",
    "PreparedCurriculum", "default_curriculum_registry",
]
