import argparse
import json
from functools import partial

from .execution import execute_stub, write_step_once
from .generation import generate_stub
from .handoff import T1_DATUM, Confirmation, StepReadback
from .session import run_attempt
from .verification import verify_stub


def main() -> None:
    parser = argparse.ArgumentParser(description="Rehearse a T1 handoff with simulated artifacts and measurements.")
    parser.add_argument("case", choices=("normal", "offset"))
    args = parser.parse_args()
    current = "v1"
    confirmed = Confirmation(
        id="confirmed-1",
        baseline=current,
        targets=(("length", 80), ("width", 50), ("thickness", 8), ("diameter", 10), ("left", 20), ("bottom", 15)),
        tolerance=0.01,
        unit="mm",
        datum=T1_DATUM,
    )
    step_readbacks: dict[str, StepReadback | None] = {current: None}
    result = run_attempt(
        confirmed,
        current,
        generate=partial(generate_stub, case=args.case),
        execute=partial(execute_stub, write_step=partial(write_step_once, step_readbacks)),
        verify=partial(verify_stub, read_step=step_readbacks.get),
    )
    if result.failure is None:
        status = "published"
    elif result.report is not None and result.failure in ("rejected", "unmeasurable"):
        status = "rejected"
    else:
        status = "failed"
    output = {"mode": "stub", "case": args.case, "status": status, "current": result.current}
    if result.failure is not None:
        output["failure"] = result.failure
    if status != "failed" and result.report is not None:
        left = result.report.measurements["left"]
        output["left_mm"] = {"target": left.target, "measured": left.measured, "delta": left.delta}
        if result.report.readback_failure is not None:
            output["readback_failure"] = result.report.readback_failure
    print(json.dumps(output))


if __name__ == "__main__":
    main()
