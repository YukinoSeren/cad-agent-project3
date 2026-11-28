from collections.abc import Mapping
from hashlib import sha256
from math import isfinite
from typing import NamedTuple, TypeGuard


Dimensions = tuple[tuple[str, float], ...]
T1_DATUM = "bottom-left"
T1_MOCK_SOURCE = "plate(length,width,thickness);through_hole(diameter,left,bottom)"


def is_nonblank_string(value: object) -> TypeGuard[str]:
    return type(value) is str and bool(value.strip())


def is_finite_number(value: object) -> TypeGuard[float]:
    try:
        return type(value) in (int, float) and isfinite(value)
    except OverflowError:
        return False


def within_tolerance(target: float, measured: float, tolerance: float) -> bool:
    return target - tolerance <= measured <= target + tolerance


class Confirmation(NamedTuple):
    id: str
    baseline: str | None
    targets: Dimensions
    tolerance: float
    unit: str
    datum: str


class Attempt(NamedTuple):
    id: str
    confirmation_id: str


def is_attempt(value: object) -> TypeGuard[Attempt]:
    return type(value) is Attempt and is_nonblank_string(value.id) and is_nonblank_string(value.confirmation_id)


class Build(NamedTuple):
    attempt: Attempt
    source: str
    parameters: Dimensions

    @property
    def inputs_ref(self) -> str:
        return sha256(repr((self.source, self.parameters)).encode()).hexdigest()


class Candidate(NamedTuple):
    attempt: Attempt
    step_ref: str
    inputs_ref: str


def is_candidate(value: object) -> TypeGuard[Candidate]:
    return (
        type(value) is Candidate
        and is_attempt(value.attempt)
        and is_nonblank_string(value.step_ref)
        and is_nonblank_string(value.inputs_ref)
    )


class InvalidStepWrite(ValueError):
    pass


class StepReadback(NamedTuple):
    candidate: Candidate
    readings: tuple[object, ...] | None


class Measurement(NamedTuple):
    target: float
    measured: float | None
    delta: float | None
    passed: bool
    failure: str | None = None


class Verification(NamedTuple):
    attempt: Attempt
    step_ref: str
    measurements: Mapping[str, Measurement]
    tolerance: float
    passed: bool
    failure: str | None = None
    readback_failure: str | None = None
