from collections.abc import Callable
from types import MappingProxyType
from typing import NamedTuple
from uuid import uuid4

from .handoff import (
    T1_DATUM,
    Attempt,
    Build,
    Candidate,
    Confirmation,
    Dimensions,
    InvalidStepWrite,
    Measurement,
    Verification,
    is_attempt,
    is_candidate,
    is_finite_number,
    is_nonblank_string,
    within_tolerance,
)


_T1_DIMENSIONS = {"length", "width", "thickness", "diameter", "left", "bottom"}


def _has_t1_dimensions(dimensions: Dimensions) -> bool:
    return (
        type(dimensions) is tuple
        and len(dimensions) == len(_T1_DIMENSIONS)
        and all(type(row) is tuple and len(row) == 2 and type(row[0]) is str and is_finite_number(row[1]) for row in dimensions)
        and dict(dimensions).keys() == _T1_DIMENSIONS
    )


def _valid_t1_targets(dimensions: Dimensions) -> bool:
    if not _has_t1_dimensions(dimensions):
        return False
    targets = dict(dimensions)
    radius = targets["diameter"] / 2
    return (
        targets["thickness"] > 0
        and radius > 0
        and radius < targets["left"] < targets["length"] - radius
        and radius < targets["bottom"] < targets["width"] - radius
    )


def _measurement_matches(item: Measurement, target: float, tolerance: float) -> bool:
    if type(item) is not Measurement or not is_finite_number(item.target) or item.target != target:
        return False
    if item.failure is not None:
        return (
            type(item.failure) is str
            and item.failure in ("duplicate_reading", "missing_reading", "invalid_reading")
            and item.measured is None
            and item.delta is None
            and item.passed is False
        )
    return (
        is_finite_number(item.measured)
        and is_finite_number(item.delta)
        and item.delta == item.measured - target
        and item.passed is within_tolerance(target, item.measured, tolerance)
    )


class AttemptResult(NamedTuple):
    current: str | None
    build: Build | None = None
    candidate: Candidate | None = None
    report: Verification | None = None
    failure: str | None = None


def run_attempt(
    confirmed: Confirmation | None,
    current: str | None,
    *,
    generate: Callable[[Confirmation, Attempt], Build | str],
    execute: Callable[[Build], Candidate | str],
    verify: Callable[[Candidate, Confirmation], Verification | str],
) -> AttemptResult:
    if (
        type(confirmed) is not Confirmation
        or not is_nonblank_string(confirmed.id)
        or (confirmed.baseline is not None and not is_nonblank_string(confirmed.baseline))
        or type(confirmed.unit) is not str
        or confirmed.unit != "mm"
        or type(confirmed.datum) is not str
        or confirmed.datum != T1_DATUM
        or not is_finite_number(confirmed.tolerance)
        or confirmed.tolerance < 0
        or not _valid_t1_targets(confirmed.targets)
    ):
        return AttemptResult(current, failure="unconfirmed")

    attempt = Attempt(uuid4().hex, confirmed.id)
    build = generate(confirmed, attempt)
    if isinstance(build, str):
        return AttemptResult(current, failure=build.strip() or "generation")
    if (
        type(build) is not Build
        or not is_attempt(build.attempt)
        or build.attempt != attempt
        or not is_nonblank_string(build.source)
        or not _has_t1_dimensions(build.parameters)
    ):
        return AttemptResult(current, failure="handoff_mismatch")

    inputs_ref = build.inputs_ref
    try:
        candidate = execute(build)
    except FileExistsError:
        return AttemptResult(current, build, failure="step_ref_conflict")
    except InvalidStepWrite:
        return AttemptResult(current, build, failure="handoff_mismatch")
    if isinstance(candidate, str):
        return AttemptResult(current, build, failure=candidate.strip() or "execution_error")
    if not is_candidate(candidate) or candidate.attempt != attempt or candidate.inputs_ref != inputs_ref:
        return AttemptResult(current, build, failure="handoff_mismatch")

    report = verify(candidate, confirmed)
    if isinstance(report, str):
        return AttemptResult(current, build, candidate, failure=report.strip() or "handoff_mismatch")
    if (
        type(report) is not Verification
        or not is_attempt(report.attempt)
        or report.attempt != attempt
        or not is_nonblank_string(report.step_ref)
        or report.step_ref != candidate.step_ref
        or not is_finite_number(report.tolerance)
        or report.tolerance != confirmed.tolerance
        or (report.failure is not None and type(report.failure) is not str)
        or (report.readback_failure is not None and (
            type(report.readback_failure) is not str or report.readback_failure != "invalid_readback"
        ))
        or type(report.measurements) is not dict
    ):
        return AttemptResult(current, build, candidate, failure="handoff_mismatch")

    targets = dict(confirmed.targets)
    measurements = dict(report.measurements)
    if measurements.keys() != targets.keys() or any(
        type(key) is not str or not _measurement_matches(item, targets[key], confirmed.tolerance)
        for key, item in measurements.items()
    ):
        return AttemptResult(current, build, candidate, failure="handoff_mismatch")
    unmeasurable = report.readback_failure is not None or any(item.failure is not None for item in measurements.values())
    passed = not unmeasurable and all(item.passed for item in measurements.values())
    failure = "unmeasurable" if unmeasurable else None
    if report.passed is not passed or report.failure != failure:
        return AttemptResult(current, build, candidate, failure="handoff_mismatch")
    report = report._replace(measurements=MappingProxyType(measurements))
    if not passed:
        return AttemptResult(current, build, candidate, report, failure or "rejected")
    if confirmed.baseline != current:
        return AttemptResult(current, build, candidate, report, "stale_baseline")
    return AttemptResult(candidate.step_ref, build, candidate, report)
