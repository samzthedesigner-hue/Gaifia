import pytest

from gaifia.capacity import CCUCalibration, CapacityLedger, DIMENSIONS, ResourceVector
from gaifia.core import GaifiaError


def profile(*, calibrated=True):
    return CCUCalibration(
        "reference-cpu", "1", "declared-cpu-class", "bench-v1", "evidence-001",
        {name: index + 1 for index, name in enumerate(DIMENSIONS)},
        calibrated=calibrated,
    )


def test_resource_vector_validates_all_dimensions():
    with pytest.raises(GaifiaError):
        ResourceVector(work_units=-1)
    with pytest.raises(GaifiaError):
        ResourceVector(read_bytes=1.5)
    with pytest.raises(GaifiaError):
        ResourceVector(validation_checks=True)


def test_resource_vector_arithmetic_and_limits():
    left = ResourceVector(work_units=5, peak_memory_bytes=100)
    right = ResourceVector(work_units=3, peak_memory_bytes=20)
    assert (left + right).work_units == 8
    assert (left - right).peak_memory_bytes == 80
    assert right.fits_within(left)
    with pytest.raises(GaifiaError):
        right - left


def test_uncalibrated_profile_cannot_emit_ccu():
    with pytest.raises(GaifiaError, match="uncalibrated"):
        profile(calibrated=False).estimate_ccu(ResourceVector(work_units=10))


def test_profile_requires_exact_positive_dimension_rates():
    rates = {name: 1 for name in DIMENSIONS[:-1]}
    with pytest.raises(GaifiaError):
        CCUCalibration("p", "1", "cpu", "b1", "e1", rates, calibrated=True)
    rates = {name: 1 for name in DIMENSIONS}
    rates["work_units"] = 0
    with pytest.raises(GaifiaError):
        CCUCalibration("p", "1", "cpu", "b1", "e1", rates, calibrated=True)


def test_calibration_rates_are_immutable():
    p = profile()
    with pytest.raises(TypeError):
        p.micro_ccu_per_unit[\"work_units\"] = 99


def test_calibrated_estimate_is_deterministic_fixed_point():
    usage = ResourceVector(work_units=10, peak_memory_bytes=20, read_bytes=5)
    result = profile().estimate_micro_ccu(usage)
    assert result == 10 * 1 + 20 * 2 + 5 * 4
    assert profile().estimate_ccu(usage) == result / 1_000_000


def test_estimate_rejects_integer_overflow():
    p = profile()
    usage = ResourceVector(work_units=2**63 - 1, peak_memory_bytes=1)
    with pytest.raises(GaifiaError, match="range"):
        p.estimate_micro_ccu(usage)


def test_capacity_ledger_enforces_each_dimension_and_releases_once():
    ledger = CapacityLedger(ResourceVector(work_units=100, peak_memory_bytes=1000))
    ledger.reserve("r1", "learning-task", ResourceVector(work_units=40, peak_memory_bytes=600))
    assert ledger.available == ResourceVector(work_units=60, peak_memory_bytes=400)
    with pytest.raises(GaifiaError, match="exceeds"):
        ledger.reserve("r2", "another-task", ResourceVector(work_units=1, peak_memory_bytes=401))
    released = ledger.release("r1")
    assert released == ResourceVector(work_units=40, peak_memory_bytes=600)
    assert ledger.available == ledger.limit
    with pytest.raises(GaifiaError, match="unknown or already released"):
        ledger.release("r1")


def test_capacity_ledger_rejects_duplicate_reservation_ids():
    ledger = CapacityLedger(ResourceVector(work_units=20))
    usage = ResourceVector(work_units=2)
    ledger.reserve("same", "a", usage)
    with pytest.raises(GaifiaError, match="already exists"):
        ledger.reserve("same", "b", usage)
