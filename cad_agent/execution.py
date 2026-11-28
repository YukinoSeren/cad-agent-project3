from collections.abc import Callable

from .handoff import T1_MOCK_SOURCE, Build, Candidate, InvalidStepWrite, StepReadback, is_candidate, is_nonblank_string


_NORMAL = dict(length=80, width=50, thickness=8, diameter=10, left=20, bottom=15)
_FIXTURES = {frozenset(dimensions.items()): tuple(dimensions.items()) for dimensions in (_NORMAL, {**_NORMAL, "left": 25})}


def write_step_once(readbacks: dict[str, StepReadback | None], ref: str, step: StepReadback) -> None:
    if not is_nonblank_string(ref) or type(step) is not StepReadback or not is_candidate(step.candidate) or step.candidate.step_ref != ref:
        raise InvalidStepWrite()
    if ref in readbacks:
        raise FileExistsError(ref)

    rows = step.readings
    readings = None
    if type(rows) in (tuple, list):
        snapshot = []
        for row in rows:
            if type(row) not in (tuple, list) or not row or type(row[0]) is not str:
                snapshot.append(None)
                continue
            value = row[1] if len(row) == 2 and type(row[1]) in (int, float) else None
            snapshot.append((row[0], value))
        readings = tuple(snapshot)
    readbacks[ref] = step._replace(readings=readings)


def execute_stub(build: Build, *, write_step: Callable[[str, StepReadback], None]) -> Candidate | str:
    if build.source != T1_MOCK_SOURCE:
        return "input_mismatch"
    readings = _FIXTURES.get(frozenset(build.parameters))
    if readings is None:
        return "unsupported_fixture"
    candidate = Candidate(build.attempt, f"{build.attempt.id}/candidate.step", build.inputs_ref)
    write_step(candidate.step_ref, StepReadback(candidate, readings))
    return candidate
