from .handoff import T1_MOCK_SOURCE, Attempt, Build, Confirmation


def generate_stub(confirmed: Confirmation, attempt: Attempt, *, case: str) -> Build:
    parameters = dict(confirmed.targets)
    if case == "offset":
        parameters["left"] = 25
    return Build(attempt, T1_MOCK_SOURCE, tuple(parameters.items()))
