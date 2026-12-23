"""Validation helpers for hardware facts consumed by synthetic ADT tooling.

This module deliberately contains no platform defaults. Values must be supplied
from a reviewed live FDT/register capture by the caller.
"""
from __future__ import annotations


class HardwareFactsError(ValueError):
    """A required hardware fact is absent, contradictory, or malformed."""


def validate_cpu_topology(
    mpidr_affinities: list[int] | None,
    cpu_compatibles: list[str] | None,
    cluster_types: list[str | None] | None = None,
) -> list[dict]:
    if not mpidr_affinities:
        raise HardwareFactsError(
            "CPU MPIDR affinities are required from a clean live FDT; no synthetic fallback is permitted"
        )
    if cpu_compatibles is None or len(cpu_compatibles) != len(mpidr_affinities):
        raise HardwareFactsError(
            "one CPU compatible string per MPIDR affinity must come from the same reviewed FDT"
        )
    if any(not isinstance(value, int) or value < 0 or value > 0xFFFFFFFFFFFFFFFF
           for value in mpidr_affinities):
        raise HardwareFactsError("MPIDR affinities must be unsigned 64-bit integers")
    if len(set(mpidr_affinities)) != len(mpidr_affinities):
        duplicates = sorted({
            value for value in mpidr_affinities
            if mpidr_affinities.count(value) > 1
        })
        rendered = ", ".join(f"0x{value:x}" for value in duplicates)
        raise HardwareFactsError(f"duplicate MPIDR affinities are forbidden: {rendered}")
    if any(not isinstance(value, str) or not value.strip() for value in cpu_compatibles):
        raise HardwareFactsError("CPU compatible strings must be non-empty FDT values")
    if cluster_types is not None:
        if len(cluster_types) != len(mpidr_affinities):
            raise HardwareFactsError("cluster_types length must match the CPU list")
        if any(value not in (None, "P", "E") for value in cluster_types):
            raise HardwareFactsError("cluster type must be explicit P/E or None; no affinity inference")
    return [
        {
            "mpidr_affinity": affinity,
            "compatible": compatible,
            "cluster_type": cluster_types[index] if cluster_types is not None else None,
        }
        for index, (affinity, compatible) in enumerate(zip(mpidr_affinities, cpu_compatibles))
    ]


def validate_optional_timebase_frequency(value_hz: int | None) -> int | None:
    if value_hz is None:
        return None
    if not isinstance(value_hz, int) or value_hz <= 0 or value_hz > 0xFFFFFFFF:
        raise HardwareFactsError(
            "ADT timebase-frequency must be a positive 32-bit value from an explicit reviewed source"
        )
    return value_hz
