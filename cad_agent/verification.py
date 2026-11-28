from collections.abc import Callable
from typing import Literal

from .handoff import (
    Candidate, Confirmation, Measurement, StepReadback, Verification, is_candidate, is_finite_number, within_tolerance,
)


def verify_stub(
    candidate: Candidate, confirmed: Confirmation, *, read_step: Callable[[str], StepReadback | None]
) -> Verification | Literal["handoff_mismatch"]:
    if not is_candidate(candidate) or candidate.attempt.confirmation_id != confirmed.id:
        return "handoff_mismatch"
    step = read_step(candidate.step_ref)
    if step is not None and (type(step) is not StepReadback or not is_candidate(step.candidate) or step.candidate != candidate):
        return "handoff_mismatch"

    targets = dict(confirmed.targets)
    tolerance = confirmed.tolerance
    rows = () if step is None else step.readings
    readback_failure = None
    if not isinstance(rows, (tuple, list)):
        rows = ()
        readback_failure = "invalid_readback"
    readings = {}
    duplicates = set()
    for row in rows:
        if not isinstance(row, (tuple, list)) or not row or type(row[0]) is not str or row[0] not in targets:
            readback_failure = "invalid_readback"
            continue
        key = row[0]
        if key in readings:
            duplicates.add(key)
        readings[key] = row[1] if len(row) == 2 else None

    measurements = {}
    for key, target in targets.items():
        measured = readings.get(key)
        if key in duplicates:
            failure = "duplicate_reading"
        elif key not in readings:
            failure = "missing_reading"
        elif not is_finite_number(measured):
            failure = "invalid_reading"
        else:
            delta = measured - target
            measurements[key] = Measurement(target, measured, delta, within_tolerance(target, measured, tolerance))
            continue
        measurements[key] = Measurement(target, None, None, False, failure)

    unmeasurable = readback_failure is not None or any(item.failure is not None for item in measurements.values())
    passed = not unmeasurable and all(item.passed for item in measurements.values())
    failure = "unmeasurable" if unmeasurable else None
    return Verification(candidate.attempt, candidate.step_ref, measurements, tolerance, passed, failure, readback_failure)
