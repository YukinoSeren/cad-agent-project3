"""Exercise the standalone verifier against real STEP files in a temporary directory."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from plate import build
from simplecadapi.kernel.ocp_export import export_step_shapes


CLI = Path(__file__).with_name("verify_t1_step.py")
PLATE = Path(__file__).with_name("plate.py")
TARGET = dict(length=80, width=50, thickness=8, diameter=14, hole_x=20, hole_y=15)


class VerifyT1StepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        for x in (20, 25):
            part = build(80, 50, 8, 14, x, 15)
            export_step_shapes([part.wrapped], str(cls.root / f"hole-{x}.step"))
        (cls.root / "unreadable.step").write_text("not a STEP file", encoding="utf-8")

    def verify(self, step, target=TARGET, *, preexisting_report=False):
        with TemporaryDirectory() as work:
            conditions = Path(work) / "conditions.json"
            report = Path(work) / "report.json"
            conditions.write_text(json.dumps({"target_mm": target, "absolute_tolerance_mm": 0.01}), encoding="utf-8")
            if preexisting_report:
                report.write_text('"keep this"', encoding="utf-8")
            result = subprocess.run(
                [sys.executable, "-B", str(CLI), "--step", str(self.root / step),
                 "--conditions", str(conditions), "--report", str(report)],
                capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=work,
            )
            return result, json.loads(report.read_text(encoding="utf-8")) if report.exists() else None

    def test_correct_step_passes(self):
        result, report = self.verify("hole-20.step")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(report["accepted"])
        self.assertEqual(report["measured_mm"], TARGET)
        self.assertEqual(report["failed_checks"], [])
        self.assertEqual(report["bore_clearance"]["diameter_mm"], 13.99)
        self.assertEqual(report["bore_clearance"]["start_mm"], [20, 15, 0])
        self.assertEqual(report["bore_clearance"]["end_mm"], [20, 15, 8])
        self.assertEqual(report["bore_clearance"]["status"], "clear")

    def test_contact_with_bore_wall_is_not_obstruction(self):
        result, report = self.verify("hole-20.step", {**TARGET, "diameter": 14.01})
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(report["bore_clearance"]["diameter_mm"], 14)
        self.assertEqual(report["bore_clearance"]["overlap_volume_mm3"], 0)

    def test_offset_step_is_rejected_against_unchanged_target(self):
        result, report = self.verify("hole-25.step")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["target_mm"]["hole_x"], 20)
        self.assertEqual(report["measured_mm"]["hole_x"], 25)
        self.assertEqual(report["deviation_mm"]["hole_x"], 5)
        self.assertEqual(report["failed_checks"], ["hole_x"])
        self.assertEqual(report["bore_clearance"]["start_mm"], [25, 15, 0])
        self.assertEqual(report["bore_clearance"]["status"], "clear")

    def test_length_tolerance_includes_both_boundaries(self):
        for length, expected in ((79.989, 1), (79.99, 0), (80.01, 0), (80.011, 1)):
            with self.subTest(length=length):
                step = self.root / f"length-{length}.step"
                part = build(length, 50, 8, 14, 20, 15)
                export_step_shapes([part.wrapped], str(step))
                result, report = self.verify(step.name)
                self.assertEqual(report["measured_mm"]["length"], length)
                self.assertEqual(report["failed_checks"], ["length"] if expected else [])
                self.assertEqual(result.returncode, expected, result.stderr)

    def test_blocked_bore_is_rejected_despite_openings_and_dimensions(self):
        step = self.root / "blocked.step"
        export = subprocess.run(
            [sys.executable, "-B", str(PLATE), "--blocked-step", str(step)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=self.root,
        )
        self.assertEqual(export.returncode, 0, export.stderr)
        result, report = self.verify(step.name)
        self.assertEqual(report["measured_mm"], TARGET)
        self.assertTrue(report["geometry_checks"]["through_hole"])  # Legacy opening/axis check.
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(report["failed_checks"], ["bore_clearance"])
        self.assertEqual(report["bore_clearance"]["status"], "overlap")
        self.assertGreater(report["bore_clearance"]["overlap_volume_mm3"], 0)

    def test_blocked_export_does_not_overwrite_existing_step(self):
        step = self.root / "existing.step"
        step.write_bytes(b"keep previous evidence")
        result = subprocess.run([sys.executable, "-B", str(PLATE), "--blocked-step", str(step)],
                                capture_output=True, cwd=self.root)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(step.read_bytes(), b"keep previous evidence")

    def test_unreadable_step_is_rejected_without_inventing_measurements(self):
        result, report = self.verify("unreadable.step")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertFalse(report["accepted"])
        self.assertEqual(report["measured_mm"], {})
        self.assertEqual(report["failed_checks"], ["step_readback"])

    def test_incomplete_confirmation_is_not_a_verdict(self):
        result, report = self.verify("hole-20.step", {"hole_x": 20})
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("target_mm", result.stderr)
        self.assertIsNone(report)

    def test_existing_report_is_not_overwritten(self):
        result, report = self.verify("hole-20.step", preexisting_report=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn("cannot write report", result.stderr)
        self.assertEqual(report, "keep this")
