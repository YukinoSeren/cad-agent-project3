"""Check a T1 STEP against confirmed dimensions without running its modeling source."""

import argparse
import json
from math import isfinite
from pathlib import Path

if __package__:
    from .plate import check
else:
    from plate import check
from simplecadapi import make_cylinder_rsolid
from simplecadapi._cpp.occt.BRepAlgoAPI import BRepAlgoAPI_Common
from simplecadapi._cpp.occt.BRepCheck import BRepCheck_Analyzer
from simplecadapi._cpp.occt.Precision import Precision
from simplecadapi._cpp.occt.TopAbs import TopAbs_SOLID
from simplecadapi._cpp.occt.TopExp import TopExp_Explorer
from simplecadapi.inspect.brep import inspect_shape_rbrepinspection
from simplecadapi.inspect.brep.io import load_step_rshape, measure_shape_mass_rtuple


DIMENSIONS = {"length", "width", "thickness", "diameter", "hole_x", "hole_y"}


def load_conditions(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or data.keys() != {"target_mm", "absolute_tolerance_mm"}:
        raise ValueError("conditions must contain only target_mm and absolute_tolerance_mm")
    target = data["target_mm"]
    if not isinstance(target, dict) or target.keys() != DIMENSIONS:
        raise ValueError("target_mm must contain length, width, thickness, diameter, hole_x and hole_y")
    tolerance = data["absolute_tolerance_mm"]
    if not all(type(value) in (int, float) and isfinite(value) for value in [*target.values(), tolerance]):
        raise ValueError("target_mm and absolute_tolerance_mm must use finite numbers")
    if tolerance < 0:
        raise ValueError("absolute_tolerance_mm must be nonnegative")
    return target, tolerance


def check_bore_clearance(shape, inspection, openings_ok, diameter):
    evidence = {
        "openings_ok": openings_ok,
        "diameter_mm": diameter,
        "kernel_confusion_mm": Precision.Confusion_s(),
        "status": "indeterminate",
        "overlap_volume_mm3": None,
    }
    if not openings_ok or not isfinite(diameter) or diameter <= 0:
        return {**evidence, "reason": "requires two openings and a positive clearance diameter"}

    wall = next(face for face in inspection.faces if face["surface"]["type"] == "Cylinder")
    surface = wall["surface"]
    z0, z1 = sorted(
        edge["center"][2] for edge in inspection.edges
        if edge["type"] == "Circle" and wall["index"] in edge["face_indices"]
    )
    sign = 1 if surface["axis"][2] > 0 else -1
    axis = tuple(sign * value for value in surface["axis"])
    origin = surface["location"]
    start = tuple(value + direction * ((z0 - origin[2]) / axis[2]) for value, direction in zip(origin, axis))
    span = (z1 - z0) / axis[2]
    end = tuple(value + direction * span for value, direction in zip(start, axis))
    evidence.update(axis=axis, start_mm=start, end_mm=end, span_mm=span)
    try:
        probe = make_cylinder_rsolid(diameter / 2, span, start, axis)
        common = BRepAlgoAPI_Common(shape, probe.wrapped)
        evidence["boolean_fuzzy_mm"] = common.FuzzyValue()
        if not common.IsDone():
            return {**evidence, "reason": "BRep intersection did not complete"}
        intersection = common.Shape()
        if intersection.IsNull() or not BRepCheck_Analyzer(intersection).IsValid():
            return {**evidence, "reason": "BRep intersection is null or invalid"}
        if not TopExp_Explorer(intersection, TopAbs_SOLID).More():
            # An empty intersection or contact alone contains no solid material.
            return {**evidence, "status": "clear", "overlap_volume_mm3": 0.0}
        volume, _ = measure_shape_mass_rtuple(intersection, "volume")
    except (ValueError, RuntimeError) as exc:
        return {**evidence, "reason": f"BRep intersection could not be evaluated: {exc}"}
    if not isfinite(volume) or volume <= 0:
        return {**evidence, "reason": "intersection contains a solid with indeterminate volume"}
    return {**evidence, "status": "overlap", "overlap_volume_mm3": volume, "reason": "material in clearance probe"}


def verify_t1_geometry(shape, inspection, target, tolerance):
    verdict = check(inspection, target, tolerance)
    clearance = check_bore_clearance(
        shape, inspection, verdict["geometry_checks"]["through_hole"], target["diameter"] - tolerance,
    )
    verdict["bore_clearance"] = clearance
    if clearance["status"] != "clear":
        verdict["failed_checks"].append("bore_clearance")
        verdict["accepted"] = False
    return verdict


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--step", type=Path, required=True)
    parser.add_argument("--conditions", type=Path, required=True, help="Confirmed T1 conditions in JSON")
    parser.add_argument("--report", type=Path, required=True, help="New JSON report; must not already exist")
    args = parser.parse_args()
    try:
        target, tolerance = load_conditions(args.conditions)
    except (OSError, ValueError, OverflowError) as exc:
        parser.error(f"invalid conditions: {exc}")

    try:
        shape = load_step_rshape(args.step)
        inspection = inspect_shape_rbrepinspection(shape, source=args.step)
    except (OSError, ValueError, RuntimeError) as exc:
        verdict = {
            "accepted": False,
            "failed_checks": ["step_readback"],
            "measured_mm": {},
            "deviation_mm": {},
            "geometry_checks": {},
            "readback_error": str(exc),
        }
    else:
        verdict = verify_t1_geometry(shape, inspection, target, tolerance)

    report = {"step": str(args.step), "target_mm": target, "absolute_tolerance_mm": tolerance, **verdict}
    try:
        with args.report.open("x", encoding="utf-8") as output:
            output.write(json.dumps(report, indent=2) + "\n")
    except OSError as exc:
        parser.error(f"cannot write report: {exc}")
    return 0 if verdict["accepted"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
