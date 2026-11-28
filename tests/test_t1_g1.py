import json
import subprocess
import sys
import unittest
from collections import UserList, UserString
from contextlib import redirect_stdout
from functools import partial
from io import StringIO
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from unittest.mock import patch

from cad_agent import __main__ as cli
from cad_agent.execution import execute_stub, write_step_once
from cad_agent.generation import generate_stub
from cad_agent.handoff import Confirmation
from cad_agent.session import run_attempt
from cad_agent.verification import verify_stub


TARGETS = (("length", 80), ("width", 50), ("thickness", 8), ("diameter", 10), ("left", 20), ("bottom", 15))
CONFIRMED = Confirmation("confirmed-1", "v1", TARGETS, 0.01, "mm", "bottom-left")
GENERATE_NORMAL = partial(generate_stub, case="normal")


def rehearse(confirmed=CONFIRMED, current="v1", *, generate=GENERATE_NORMAL, execute=execute_stub, verify=verify_stub, step_readbacks=None):
    if step_readbacks is None:
        step_readbacks = {}
    return run_attempt(
        confirmed,
        current,
        generate=generate,
        execute=partial(execute, write_step=partial(write_step_once, step_readbacks)),
        verify=partial(verify, read_step=step_readbacks.get),
    )


class T1HandoffTests(unittest.TestCase):
    def unexpected_stage(self, *_, **__):
        self.fail("A downstream stage ran after the handoff stopped")

    def test_normal_handoffs_publish_same_attempt(self):
        result = rehearse()
        build, candidate, report = result.build, result.candidate, result.report
        self.assertEqual(build.parameters, TARGETS)
        self.assertEqual(candidate.attempt, build.attempt)
        self.assertEqual(report.attempt, candidate.attempt)
        self.assertEqual(candidate.inputs_ref, build.inputs_ref)
        self.assertEqual(report.step_ref, candidate.step_ref)
        self.assertEqual(result.current, candidate.step_ref)

    def test_offset_keeps_confirmed_target_and_old_version(self):
        result = rehearse(generate=partial(generate_stub, case="offset"))
        self.assertEqual(result.report.measurements["left"], (20, 25, 5, False, None))
        self.assertEqual(result.report.tolerance, 0.01)
        self.assertEqual(result.failure, "rejected")
        self.assertEqual(result.current, "v1")

    def test_wrong_attempt_cannot_publish(self):
        def from_other_attempt(artifact):
            return artifact._replace(attempt=artifact.attempt._replace(id="other-attempt"))

        for stage, overrides in (
            ("generate", {"generate": lambda *args: from_other_attempt(GENERATE_NORMAL(*args)), "execute": self.unexpected_stage}),
            ("execute", {
                "execute": lambda build, **kwargs: from_other_attempt(execute_stub(build, **kwargs)),
                "verify": self.unexpected_stage,
            }),
            ("verify", {"verify": lambda *args, **kwargs: from_other_attempt(verify_stub(*args, **kwargs))}),
        ):
            with self.subTest(stage=stage):
                result = rehearse(**overrides)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_wrong_confirmation_cannot_publish(self):
        def verify(candidate, confirmed, **kwargs):
            report = verify_stub(candidate, confirmed, **kwargs)
            return report._replace(attempt=report.attempt._replace(confirmation_id="other-confirmation"))

        result = rehearse(verify=verify)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertEqual(result.current, "v1")

    def test_step_built_from_different_inputs_cannot_publish(self):
        def execute(build, **kwargs):
            candidate = execute_stub(build, **kwargs)
            return candidate._replace(inputs_ref=build._replace(**changes).inputs_ref)

        for changes in ({"source": "other source"}, {"parameters": (*TARGETS[:-1], ("bottom", 16))}):
            with self.subTest(changes=changes):
                result = rehearse(execute=execute, verify=self.unexpected_stage)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_colliding_candidate_cannot_overwrite_published_readback(self):
        step_readbacks = {}
        first = rehearse(CONFIRMED._replace(baseline=None), None, step_readbacks=step_readbacks)
        old_ref = first.current
        self.assertIsNone(first.failure)
        old_step = step_readbacks[old_ref]

        def execute(build, *, write_step):
            def write_at_old_ref(_, step):
                write_step(old_ref, step._replace(candidate=step.candidate._replace(step_ref=old_ref)))

            return execute_stub(build, write_step=write_at_old_ref)._replace(step_ref=old_ref)

        result = rehearse(
            CONFIRMED._replace(id="confirmed-2", baseline=old_ref), old_ref,
            generate=partial(generate_stub, case="offset"), execute=execute, step_readbacks=step_readbacks,
        )
        self.assertEqual(step_readbacks[old_ref], old_step)
        self.assertEqual(result.current, old_ref)
        self.assertEqual(result.failure, "step_ref_conflict")
        self.assertIsNone(result.candidate)
        self.assertIsNone(result.report)

    def test_reused_reading_lists_cannot_change_a_published_step(self):
        step_readbacks = {}
        shared_rows = [list(row) for row in TARGETS]

        def execute_first(build, *, write_step):
            return execute_stub(build, write_step=lambda ref, step: write_step(ref, step._replace(readings=shared_rows)))

        first = rehearse(CONFIRMED._replace(baseline=None), None, execute=execute_first, step_readbacks=step_readbacks)
        self.assertIsNone(first.failure)
        old_ref = first.current

        def execute_second(build, *, write_step):
            shared_rows[4][1] = 25
            shared_rows.append(["left", 25])

            def write_at_old_ref(_, step):
                write_step(old_ref, step._replace(candidate=step.candidate._replace(step_ref=old_ref), readings=shared_rows))

            return execute_stub(build, write_step=write_at_old_ref)

        second = rehearse(
            CONFIRMED._replace(id="confirmed-2", baseline=old_ref), old_ref,
            generate=partial(generate_stub, case="offset"), execute=execute_second, step_readbacks=step_readbacks,
        )
        self.assertEqual(second.failure, "step_ref_conflict")
        self.assertEqual(second.current, old_ref)
        self.assertIsNone(second.candidate)
        self.assertIsNone(second.report)
        self.assertEqual(step_readbacks[old_ref].candidate, first.candidate)
        self.assertEqual(step_readbacks[old_ref].readings, TARGETS)

    def test_reused_measurement_dict_cannot_change_a_published_report(self):
        shared_measurements = {}

        def verify(*args, **kwargs):
            report = verify_stub(*args, **kwargs)
            shared_measurements.update(report.measurements)
            return report._replace(measurements=shared_measurements)

        first = rehearse(CONFIRMED._replace(baseline=None), None, verify=verify)
        self.assertIsNone(first.failure)
        second = rehearse(
            CONFIRMED._replace(id="confirmed-2", baseline=first.current), first.current,
            generate=partial(generate_stub, case="offset"), verify=verify,
        )
        self.assertEqual(second.failure, "rejected")
        self.assertEqual(second.current, first.current)
        self.assertEqual(second.report.measurements["left"], (20, 25, 5, False, None))
        self.assertEqual(first.report.measurements["left"], (20, 20, 0, True, None))
        self.assertTrue(first.report.passed)
        self.assertEqual(len(first.report.measurements), 6)
        with self.assertRaises(TypeError):
            first.report.measurements["left"] = second.report.measurements["left"]

    def test_verification_must_use_bound_confirmation(self):
        def verify(candidate, confirmed, **kwargs):
            return verify_stub(candidate, confirmed._replace(id="other-confirmation"), **kwargs)

        result = rehearse(verify=verify)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertIsNone(result.report)
        self.assertEqual(result.current, "v1")

    def test_readable_step_from_another_attempt_cannot_publish(self):
        def execute(build, *, write_step):
            old_build = build._replace(attempt=build.attempt._replace(id="prior-attempt"), parameters=TARGETS)
            old = execute_stub(old_build, write_step=write_step)
            candidate = execute_stub(build, write_step=write_step)
            return candidate._replace(step_ref=old.step_ref)

        result = rehearse(generate=partial(generate_stub, case="offset"), execute=execute)
        self.assertEqual(result.current, "v1")
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertIsNone(result.report)

    def test_malformed_readback_binding_cannot_pass_verification(self):
        def verify(candidate, confirmed, *, read_step):
            def read_bad_binding(ref):
                step = read_step(ref)
                return step._replace(candidate=tuple(step.candidate))

            return verify_stub(candidate, confirmed, read_step=read_bad_binding)

        result = rehearse(verify=verify)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertIsNone(result.report)
        self.assertEqual(result.current, "v1")

    def test_readback_binding_cannot_be_backfilled_on_candidate(self):
        def execute(build, **kwargs):
            actual = build._replace(parameters=TARGETS)
            return execute_stub(actual, **kwargs)._replace(inputs_ref=build.inputs_ref)

        result = rehearse(generate=partial(generate_stub, case="offset"), execute=execute)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertIsNone(result.report)
        self.assertEqual(result.current, "v1")

    def test_actual_parameter_mismatch_stops_before_verification(self):
        def execute(build, **kwargs):
            actual = build._replace(parameters=(*TARGETS[:4], ("left", 25), TARGETS[-1]))
            return execute_stub(actual, **kwargs)

        result = rehearse(execute=execute, verify=self.unexpected_stage)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertIsNone(result.candidate)
        self.assertEqual(result.current, "v1")

    def test_missing_source_cannot_publish(self):
        for source in (None, "", " "):
            with self.subTest(source=source):
                result = rehearse(
                    generate=lambda *args: GENERATE_NORMAL(*args)._replace(source=source),
                    execute=self.unexpected_stage,
                )
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_unrecognized_source_has_no_candidate(self):
        result = rehearse(
            generate=lambda *args: GENERATE_NORMAL(*args)._replace(source="unresolved/source.py"),
            verify=self.unexpected_stage,
        )
        self.assertEqual(result.failure, "input_mismatch")
        self.assertIsNone(result.candidate)
        self.assertIsNone(result.report)
        self.assertEqual(result.current, "v1")

    def test_verification_uses_readback_when_build_parameters_match_targets(self):
        def execute(build, *, write_step):
            def write_offset(ref, step):
                readings = tuple((key, 25 if key == "left" else value) for key, value in step.readings)
                write_step(ref, step._replace(readings=readings))

            return execute_stub(build, write_step=write_offset)

        result = rehearse(execute=execute)
        self.assertEqual(dict(result.build.parameters)["left"], 20)
        self.assertEqual(result.report.measurements["left"], (20, 25, 5, False, None))
        self.assertEqual(result.failure, "rejected")
        self.assertEqual(result.current, "v1")

    def test_verification_does_not_depend_on_candidate_filename(self):
        def execute(build, *, write_step):
            location = "different/location.step"
            def write_at_location(_, step):
                write_step(location, step._replace(candidate=step.candidate._replace(step_ref=location)))

            candidate = execute_stub(build, write_step=write_at_location)
            return candidate._replace(step_ref=location)

        result = rehearse(execute=execute)
        self.assertTrue(result.report.passed)
        self.assertEqual(result.report.step_ref, "different/location.step")
        self.assertEqual(result.current, "different/location.step")

    def test_report_about_different_step_cannot_publish(self):
        result = rehearse(verify=lambda *args, **kwargs: verify_stub(*args, **kwargs)._replace(step_ref="other.step"))
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertEqual(result.current, "v1")

    def test_incomplete_or_inconsistent_pass_report_cannot_publish(self):
        def alter_report(candidate, confirmed, **kwargs):
            report = verify_stub(candidate, confirmed, **kwargs)
            return report._replace(**alter(report))

        def wrong_left(report, **changes):
            left = report.measurements["left"]._replace(**changes)
            return {"measurements": {**report.measurements, "left": left}}

        for fault, alter in (
            ("missing all items", lambda _: {"measurements": {}}),
            ("missing one item", lambda r: {"measurements": {**r.measurements, "left": None}}),
            ("claimed failure", lambda _: {"failure": "unmeasurable"}),
            ("wrong tolerance", lambda _: {"tolerance": 0.02}),
            ("failed item", lambda r: wrong_left(r, passed=False)),
            ("out of tolerance but marked passed", lambda r: wrong_left(r, measured=25, delta=5)),
            ("incorrect delta", lambda r: wrong_left(r, delta=1)),
        ):
            with self.subTest(fault=fault):
                result = rehearse(verify=alter_report)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_inconsistent_rejection_is_a_handoff_mismatch(self):
        def alter_report(*args, **kwargs):
            report = verify_stub(*args, **kwargs)
            return report._replace(**changes)

        for case, changes in (
            ("normal", {"passed": False}),
            ("offset", {"failure": "unmeasurable"}),
            ("offset", {"tolerance": 0.02}),
            ("offset", {"measurements": {}}),
        ):
            with self.subTest(case=case, changes=changes):
                result = rehearse(generate=partial(generate_stub, case=case), verify=alter_report)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_mutable_report_failure_fields_are_not_retained(self):
        for alter in (
            lambda report: report._replace(failure=UserString("unmeasurable")),
            lambda report: report._replace(readback_failure=UserString("invalid_readback")),
            lambda report: report._replace(measurements={
                **report.measurements,
                "left": report.measurements["left"]._replace(failure=UserString("missing_reading")),
            }),
        ):
            with self.subTest(alter=alter):
                def verify(candidate, confirmed, **_):
                    report = verify_stub(candidate, confirmed, read_step=lambda _: None)
                    return alter(report)

                result = rehearse(verify=verify)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertIsNone(result.report)
                self.assertEqual(result.current, "v1")

    def test_incorrect_delta_on_rejection_is_a_handoff_mismatch(self):
        def verify(*args, **kwargs):
            report = verify_stub(*args, **kwargs)
            left = report.measurements["left"]._replace(delta=4)
            return report._replace(measurements={**report.measurements, "left": left})

        result = rehearse(generate=partial(generate_stub, case="offset"), verify=verify)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertEqual(result.current, "v1")

    def test_unconfirmed_conditions_do_not_start_generation(self):
        result = rehearse(confirmed=None, generate=self.unexpected_stage)
        self.assertEqual(result.failure, "unconfirmed")
        self.assertEqual(result.current, "v1")

    def test_incomplete_or_invalid_confirmation_does_not_start_generation(self):
        for changes in (
            {"baseline": ["v1"]}, {"baseline": UserString("v2")}, {"baseline": " "},
            {"unit": UserString("mm")}, {"datum": UserString("bottom-left")},
            {"targets": ()}, {"targets": TARGETS[:-1]}, {"unit": ""}, {"datum": ""},
            {"id": ""}, {"id": None}, {"datum": "top-right"}, {"tolerance": float("inf")}, {"tolerance": -0.01},
            {"targets": (*TARGETS[:-1], ("bottom", float("nan")))},
            {"targets": (*TARGETS[:2], ("thickness", -8), *TARGETS[3:])},
            {"targets": (*TARGETS[:4], ("left", 79), TARGETS[-1])},
            {"targets": list(TARGETS)}, {"targets": (*TARGETS[:-1], list(TARGETS[-1]))},
        ):
            with self.subTest(changes=changes):
                result = rehearse(confirmed=CONFIRMED._replace(**changes), generate=self.unexpected_stage)
                self.assertEqual(result.failure, "unconfirmed")
                self.assertEqual(result.current, "v1")

    def test_incomplete_or_invalid_parameters_do_not_reach_execution(self):
        for parameters in (
            (), TARGETS[:-1], (*TARGETS[:-1], ("bottom", float("inf"))),
            list(TARGETS), (*TARGETS[:-1], list(TARGETS[-1])),
        ):
            with self.subTest(parameters=parameters):
                result = rehearse(
                    generate=lambda *args: GENERATE_NORMAL(*args)._replace(parameters=parameters),
                    execute=self.unexpected_stage,
                )
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertEqual(result.current, "v1")

    def test_mutable_build_does_not_reach_execution(self):
        def generate(*args):
            build = GENERATE_NORMAL(*args)
            return SimpleNamespace(**build._asdict(), inputs_ref=build.inputs_ref)

        result = rehearse(generate=generate, execute=self.unexpected_stage)
        self.assertEqual(result.failure, "handoff_mismatch")
        self.assertEqual(result.current, "v1")

    def test_malformed_attempt_bindings_stop_at_their_handoff(self):
        for corrupt in (
            tuple,
            lambda attempt: attempt._replace(id=UserString(attempt.id)),
            lambda attempt: attempt._replace(confirmation_id=UserString(attempt.confirmation_id)),
        ):
            def replace_attempt(record):
                return record._replace(attempt=corrupt(record.attempt))

            for stage, overrides in (
                ("generate", {
                    "generate": lambda *args: replace_attempt(GENERATE_NORMAL(*args)),
                    "execute": self.unexpected_stage,
                }),
                ("execute", {
                    "execute": lambda build, **kwargs: replace_attempt(execute_stub(build, **kwargs)),
                    "verify": self.unexpected_stage,
                }),
                ("verify", {"verify": lambda *args, **kwargs: replace_attempt(verify_stub(*args, **kwargs))}),
            ):
                with self.subTest(stage=stage, corrupt=corrupt):
                    result = rehearse(**overrides)
                    self.assertEqual(result.failure, "handoff_mismatch")
                    self.assertIsNone(result.report)
                    self.assertEqual(result.current, "v1")

    def test_writer_rejects_malformed_reference_or_candidate_binding(self):
        for alter in (
            lambda ref, step: (" ", step._replace(candidate=step.candidate._replace(step_ref=" "))),
            lambda ref, step: (17, step._replace(candidate=step.candidate._replace(step_ref=17))),
            lambda ref, step: ([], step._replace(candidate=step.candidate._replace(step_ref=[]))),
            lambda ref, step: (ref, step._replace(candidate=step.candidate._replace(step_ref="other.step"))),
            lambda ref, step: (ref, step._replace(candidate=step.candidate._replace(inputs_ref=UserString(step.candidate.inputs_ref)))),
            lambda ref, step: (ref, step._replace(candidate=tuple(step.candidate))),
        ):
            with self.subTest(alter=alter):
                def execute(build, *, write_step):
                    return execute_stub(build, write_step=lambda ref, step: write_step(*alter(ref, step)))

                step_readbacks = {}
                result = rehearse(execute=execute, verify=self.unexpected_stage, step_readbacks=step_readbacks)
                self.assertEqual(result.failure, "handoff_mismatch")
                self.assertIsNone(result.candidate)
                self.assertEqual(result.current, "v1")
                self.assertEqual(step_readbacks, {})

    def test_generation_failure_has_no_candidate(self):
        result = rehearse(generate=lambda *_: "generation", execute=self.unexpected_stage)
        self.assertEqual(result.failure, "generation")
        self.assertIsNone(result.candidate)
        self.assertEqual(result.current, "v1")

    def test_execution_failure_has_no_candidate_or_report(self):
        for fault in ("input_mismatch", "execution_error", "timeout", "incomplete_export"):
            with self.subTest(fault=fault):
                result = rehearse(execute=lambda _, **__: fault, verify=self.unexpected_stage)
                self.assertEqual(result.failure, fault)
                self.assertIsNotNone(result.build)
                self.assertIsNone(result.candidate)
                self.assertIsNone(result.report)
                self.assertEqual(result.current, "v1")

    def test_unmeasurable_step_is_rejected(self):
        result = rehearse(
            execute=lambda build, **kwargs: execute_stub(build, **kwargs)._replace(step_ref="missing.step"),
        )
        self.assertEqual(result.failure, "unmeasurable")
        self.assertEqual(result.current, "v1")

    def test_invalid_step_readings_are_rejected(self):
        for invalid in (("bottom", None), ("bottom", float("nan")), ("bottom", float("inf")), ("bottom", 10**400), ("bottom",)):
            with self.subTest(invalid=invalid):
                def execute(build, *, write_step):
                    def write_invalid(ref, step):
                        write_step(ref, step._replace(readings=(*step.readings[:-1], invalid)))

                    return execute_stub(build, write_step=write_invalid)

                result = rehearse(execute=execute)
                self.assertEqual(result.failure, "unmeasurable")
                self.assertEqual(result.current, "v1")
                self.assertEqual(result.report.measurements["bottom"].failure, "invalid_reading")
                self.assertEqual(result.report.measurements["left"].measured, 20)

    def test_conflicting_step_readings_are_rejected(self):
        def execute(build, *, write_step):
            def write_duplicate(ref, step):
                write_step(ref, step._replace(readings=(("left", 25), *step.readings)))

            return execute_stub(build, write_step=write_duplicate)

        result = rehearse(execute=execute)
        self.assertEqual(result.failure, "unmeasurable")
        self.assertEqual(result.current, "v1")
        self.assertEqual(result.report.measurements["left"].failure, "duplicate_reading")

    def test_missing_step_reading_preserves_other_measurements(self):
        def execute(build, *, write_step):
            def write_incomplete(ref, step):
                write_step(ref, step._replace(readings=step.readings[:-1]))

            return execute_stub(build, write_step=write_incomplete)

        result = rehearse(execute=execute)
        self.assertEqual(result.failure, "unmeasurable")
        self.assertEqual(result.current, "v1")
        self.assertEqual(len(result.report.measurements), 6)
        self.assertEqual(result.report.measurements["left"].measured, 20)
        self.assertEqual(result.report.measurements["bottom"].failure, "missing_reading")

    def test_unrecognized_reading_rejects_but_preserves_valid_readings(self):
        for invalid in (None, ("left_mm", 25)):
            with self.subTest(invalid=invalid):
                def execute(build, *, write_step):
                    def write_extra(ref, step):
                        write_step(ref, step._replace(readings=(*step.readings, invalid)))

                    return execute_stub(build, write_step=write_extra)

                result = rehearse(execute=execute)
                self.assertEqual(result.failure, "unmeasurable")
                self.assertEqual(result.current, "v1")
                self.assertFalse(result.report.passed)
                self.assertEqual(result.report.failure, "unmeasurable")
                self.assertEqual(result.report.readback_failure, "invalid_readback")
                self.assertEqual(len(result.report.measurements), 6)
                self.assertTrue(all(item.passed for item in result.report.measurements.values()))
                self.assertEqual(result.report.measurements["left"].measured, 20)

    def test_passing_candidate_cannot_replace_a_newer_baseline(self):
        result = rehearse(current="v2")
        self.assertTrue(result.report.passed)
        self.assertEqual(result.failure, "stale_baseline")
        self.assertEqual(result.current, "v2")

    def test_attempts_under_same_confirmation_have_distinct_bindings(self):
        first = rehearse().build.attempt
        second = rehearse().build.attempt
        self.assertEqual(first.confirmation_id, second.confirmation_id)
        self.assertNotEqual(first.id, second.id)


class ApplicationEntrypointTests(unittest.TestCase):
    def run_demo(self, case):
        result = subprocess.run(
            [sys.executable, "-B", "-m", "cad_agent", case],
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            text=True,
            timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def test_normal_case_publishes_from_application_entrypoint(self):
        result = self.run_demo("normal")
        self.assertEqual(result["mode"], "stub")
        self.assertEqual(result["status"], "published")
        self.assertTrue(result["current"].endswith("/candidate.step"))

    def test_stage_failure_text_cannot_report_publication(self):
        for stage, blank_failure in (("generate_stub", "generation"), ("execute_stub", "execution_error")):
            for response, failure in (("", blank_failure), ("published", "published")):
                with self.subTest(stage=stage, response=response):
                    stdout = StringIO()
                    with patch.object(cli, stage, return_value=response), patch.object(sys, "argv", ["cad_agent", "normal"]):
                        with redirect_stdout(stdout):
                            cli.main()
                    output = json.loads(stdout.getvalue())
                    self.assertEqual(output["status"], "failed")
                    self.assertEqual(output["failure"], failure)
                    self.assertEqual(output["current"], "v1")

    def test_reserved_baseline_reference_is_not_writable(self):
        def execute(build, *, write_step):
            def write_at_baseline(_, step):
                write_step("v1", step._replace(candidate=step.candidate._replace(step_ref="v1")))

            return execute_stub(build, write_step=write_at_baseline)._replace(step_ref="v1")

        stdout = StringIO()
        with patch.object(cli, "execute_stub", execute), patch.object(sys, "argv", ["cad_agent", "normal"]):
            with redirect_stdout(stdout):
                cli.main()
        output = json.loads(stdout.getvalue())
        self.assertEqual(output["status"], "failed")
        self.assertEqual(output["failure"], "step_ref_conflict")
        self.assertEqual(output["current"], "v1")

    def test_malformed_candidate_yields_cli_failure(self):
        def unexpected_verify(*_, **__):
            self.fail("Verification ran after receiving a malformed candidate")

        for alter in (
            lambda _: None,
            lambda _: {},
            lambda candidate: candidate._replace(step_ref=" "),
            lambda candidate: candidate._replace(step_ref=17),
            lambda candidate: candidate._replace(step_ref=UserString(candidate.step_ref)),
            lambda candidate: candidate._replace(inputs_ref=UserString(candidate.inputs_ref)),
        ):
            with self.subTest(alter=alter):
                def execute(build, **kwargs):
                    return alter(execute_stub(build, **kwargs))

                stdout = StringIO()
                with (
                    patch.object(cli, "execute_stub", execute),
                    patch.object(cli, "verify_stub", unexpected_verify),
                    patch.object(sys, "argv", ["cad_agent", "normal"]),
                    redirect_stdout(stdout),
                ):
                    cli.main()
                output = json.loads(stdout.getvalue())
                self.assertEqual(output["status"], "failed")
                self.assertEqual(output["failure"], "handoff_mismatch")
                self.assertEqual(output["current"], "v1")
                self.assertNotIn("left_mm", output)

    def test_malformed_report_yields_cli_failure(self):
        def malformed_item(*args, **kwargs):
            report = verify_stub(*args, **kwargs)
            return report._replace(measurements={**report.measurements, "left": None})

        def malformed_measurement_proxy(*args, **kwargs):
            report = verify_stub(*args, **kwargs)
            return report._replace(measurements=MappingProxyType(UserList(report.measurements.items())))

        for verify in (malformed_item, malformed_measurement_proxy, lambda *_, **__: None, lambda *_, **__: {"passed": True}):
            with self.subTest(verify=verify):
                stdout = StringIO()
                with patch.object(cli, "verify_stub", verify), patch.object(sys, "argv", ["cad_agent", "normal"]):
                    with redirect_stdout(stdout):
                        cli.main()
                output = json.loads(stdout.getvalue())
                self.assertEqual(output["status"], "failed")
                self.assertEqual(output["failure"], "handoff_mismatch")
                self.assertEqual(output["current"], "v1")
                self.assertNotIn("left_mm", output)

    def test_malformed_readings_container_yields_cli_rejection(self):
        def execute(build, *, write_step):
            def write_unreadable(ref, step):
                write_step(ref, step._replace(readings=None))

            return execute_stub(build, write_step=write_unreadable)

        stdout = StringIO()
        with patch.object(cli, "execute_stub", execute), patch.object(sys, "argv", ["cad_agent", "normal"]):
            with redirect_stdout(stdout):
                cli.main()
        output = json.loads(stdout.getvalue())
        self.assertEqual(output["status"], "rejected")
        self.assertEqual(output["current"], "v1")
        self.assertEqual(output["failure"], "unmeasurable")
        self.assertEqual(output["readback_failure"], "invalid_readback")
        self.assertEqual(output["left_mm"], {"target": 20, "measured": None, "delta": None})

    def test_offset_case_keeps_previous_version(self):
        result = self.run_demo("offset")
        self.assertEqual(result["status"], "rejected")
        self.assertEqual(result["current"], "v1")
        self.assertEqual(result["left_mm"], {"target": 20, "measured": 25, "delta": 5})
