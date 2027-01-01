"""G54: calibrated, multi-dimensional cognitive capacity accounting.

CCU is a profile-specific reference-capacity equivalent, not a neural
parameter count or a universal physical unit. Raw resource vectors remain
authoritative; scalar CCU is only a calibrated reporting projection.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping
from types import MappingProxyType

from .core import GaifiaError


DIMENSIONS = (
    "work_units",
    "peak_memory_bytes",
    "durable_bytes",
    "read_bytes",
    "written_bytes",
    "dependency_checks",
    "validation_checks",
)
MICRO_CCUS_PER_CCU = 1_000_000


@dataclass(frozen=True, slots=True)
class ResourceVector:
    work_units: int = 0
    peak_memory_bytes: int = 0
    durable_bytes: int = 0
    read_bytes: int = 0
    written_bytes: int = 0
    dependency_checks: int = 0
    validation_checks: int = 0

    def __post_init__(self) -> None:
        for name in DIMENSIONS:
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise GaifiaError(f"{name} must be a non-negative integer")

    def as_dict(self) -> dict[str, int]:
        return {name: getattr(self, name) for name in DIMENSIONS}

    def fits_within(self, limit: "ResourceVector") -> bool:
        return all(getattr(self, name) <= getattr(limit, name) for name in DIMENSIONS)

    def __add__(self, other: "ResourceVector") -> "ResourceVector":
        if not isinstance(other, ResourceVector):
            return NotImplemented
        return ResourceVector(**{
            name: getattr(self, name) + getattr(other, name) for name in DIMENSIONS
        })

    def __sub__(self, other: "ResourceVector") -> "ResourceVector":
        if not isinstance(other, ResourceVector):
            return NotImplemented
        values = {name: getattr(self, name) - getattr(other, name) for name in DIMENSIONS}
        if any(value < 0 for value in values.values()):
            raise GaifiaError("resource vector subtraction would become negative")
        return ResourceVector(**values)


@dataclass(frozen=True, slots=True)
class CCUCalibration:
    profile_id: str
    version: str
    device_class: str
    benchmark_revision: str
    evidence_id: str
    micro_ccu_per_unit: Mapping[str, int]
    calibrated: bool = False

    def __post_init__(self) -> None:
        for name in ("profile_id", "version", "device_class", "benchmark_revision", "evidence_id"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise GaifiaError(f"calibration {name} is required")
        rates = dict(self.micro_ccu_per_unit)
        if set(rates) != set(DIMENSIONS):
            raise GaifiaError("calibration must define exactly every resource dimension")
        for name, rate in rates.items():
            if isinstance(rate, bool) or not isinstance(rate, int) or rate <= 0:
                raise GaifiaError(f"calibration rate for {name} must be a positive integer")
        object.__setattr__(self, "micro_ccu_per_unit", MappingProxyType(rates))
        if not isinstance(self.calibrated, bool):
            raise GaifiaError("calibrated must be boolean")

    def estimate_micro_ccu(self, usage: ResourceVector) -> int:
        if not self.calibrated:
            raise GaifiaError("uncalibrated profile cannot produce a CCU estimate")
        total = sum(
            getattr(usage, name) * self.micro_ccu_per_unit[name]
            for name in DIMENSIONS
        )
        if total > 2**63 - 1:
            raise GaifiaError("CCU estimate exceeds supported integer range")
        return total

    def estimate_ccu(self, usage: ResourceVector) -> float:
        return self.estimate_micro_ccu(usage) / MICRO_CCUS_PER_CCU


@dataclass(frozen=True, slots=True)
class Reservation:
    reservation_id: str
    owner: str
    usage: ResourceVector


class CapacityLedger:
    """Dimension-wise reservation ledger; no automatic knowledge deletion."""

    def __init__(self, limit: ResourceVector):
        self.limit = limit
        self._reservations: dict[str, Reservation] = {}

    @property
    def reserved(self) -> ResourceVector:
        total = ResourceVector()
        for reservation in self._reservations.values():
            total = total + reservation.usage
        return total

    @property
    def available(self) -> ResourceVector:
        return self.limit - self.reserved

    def reserve(self, reservation_id: str, owner: str, usage: ResourceVector) -> Reservation:
        if not isinstance(reservation_id, str) or not reservation_id.strip():
            raise GaifiaError("reservation ID is required")
        if not isinstance(owner, str) or not owner.strip():
            raise GaifiaError("reservation owner is required")
        if not isinstance(usage, ResourceVector):
            raise GaifiaError("usage must be a ResourceVector")
        if reservation_id in self._reservations:
            raise GaifiaError("reservation ID already exists")
        if not usage.fits_within(self.available):
            raise GaifiaError("capacity reservation exceeds at least one resource limit")
        reservation = Reservation(reservation_id, owner, usage)
        self._reservations[reservation_id] = reservation
        return reservation

    def release(self, reservation_id: str) -> ResourceVector:
        if reservation_id not in self._reservations:
            raise GaifiaError("unknown or already released reservation")
        return self._reservations.pop(reservation_id).usage

    def snapshot(self) -> dict[str, object]:
        return {
            "limit": self.limit.as_dict(),
            "reserved": self.reserved.as_dict(),
            "available": self.available.as_dict(),
            "reservations": {
                key: {"owner": item.owner, "usage": item.usage.as_dict()}
                for key, item in sorted(self._reservations.items())
            },
        }


__all__ = [
    "CCUCalibration", "CapacityLedger", "DIMENSIONS", "MICRO_CCUS_PER_CCU",
    "Reservation", "ResourceVector",
]
