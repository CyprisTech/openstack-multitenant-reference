"""Retries, scenes, the runner's dry run and the end steps, without a cloud."""

import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from landing_zone import retry, style
from landing_zone.context import INPUTS, Context, StepFailed
from landing_zone.report import Report, StepReport, run_title
from landing_zone.scenario import Scenario
from landing_zone.steps import load
from landing_zone.tools import CommandError, Result, Runner


def context(fake=None, dry_run=True, stacks=None, config=None):
    root = Path(tempfile.mkdtemp())
    stacks = stacks or {"planes": "stacks/shared/planes", "vm": "stacks/tenants/vm"}
    for path in stacks.values():
        (root / path).mkdir(parents=True)
    s = Scenario("t", "private-cloud", ["gateway"], stacks, {})
    runner = Runner(dry_run=dry_run, echo=lambda line: None, fake=fake)
    return Context(s, "gateway", config or {}, runner, root, root / "work")


class SharedDirectoryTest(unittest.TestCase):
    def test_a_stack_alone_in_its_directory_keeps_the_auto_file(self):
        stack = context().stack("vm")
        self.assertEqual((stack.inputs, stack.env(), stack.var_files()), (INPUTS, None, []))


class RetryTest(unittest.TestCase):
    def test_returns_the_first_true_value(self):
        values = iter([None, False, "ok"])
        self.assertEqual(retry.retry(retry.Policy(5, 0), lambda: next(values), sleep=lambda s: None), "ok")

    def test_exceptions_are_retried_then_reported(self):
        def fail():
            raise ConnectionError("refused")

        with self.assertRaisesRegex(retry.GaveUp, "refused"):
            retry.retry(retry.Policy(3, 0), fail, sleep=lambda s: None)

    def test_named_policies_exist(self):
        for name in ("ssh", "octavia", "entry-point"):
            self.assertIn(name, retry.POLICIES)


class RunnerTest(unittest.TestCase):
    def test_dry_run_records_and_fakes(self):
        runner = Runner(dry_run=True, echo=lambda line: None, fake=lambda cmd: Result(2))
        result = runner.run(["tofu", "plan"], check=False)
        self.assertEqual(result.returncode, 2)
        self.assertEqual(runner.commands, [(["tofu", "plan"], None)])

    def test_check_raises_on_failure(self):
        runner = Runner(dry_run=True, echo=lambda line: None, fake=lambda cmd: Result(1, stderr="boom"))
        with self.assertRaisesRegex(CommandError, "boom"):
            runner.run(["false"])

    def test_stream_prints_each_line_and_keeps_the_output(self):
        printed = []
        cmd = [sys.executable, "-c", "print('one'); import sys; print('two', file=sys.stderr); sys.exit(3)"]
        result = Runner(echo=printed.append).run(cmd, check=False, quiet=True, stream=True)
        self.assertEqual(result.returncode, 3)
        self.assertEqual(sorted(printed), ["one", "two"])
        self.assertIn("one", result.stdout)

    def test_real_run(self):
        result = Runner(echo=lambda line: None).run([sys.executable, "-c", "print('hi')"])
        self.assertEqual(result.stdout.strip(), "hi")

    def test_paths_under_the_root_and_the_home_are_printed_short(self):
        printed = []
        runner = Runner(dry_run=True, echo=printed.append, root="/srv/ref")
        home = str(Path.home())
        runner.run(["ssh", "-F", "/srv/ref/work/ssh.cfg", "host"], env={"TF_DATA_DIR": "/srv/ref/.terraform/t"})
        runner.run(["tofu", f"-var-file={home}/lz/shop.tfvars"])
        self.assertEqual(printed, ["$ TF_DATA_DIR=.terraform/t ssh -F work/ssh.cfg host", "$ tofu '-var-file=~/lz/shop.tfvars'"])
        self.assertEqual(runner.commands[0][0][2], "/srv/ref/work/ssh.cfg")  # what runs is unchanged


class SummaryTest(unittest.TestCase):
    def test_the_guides_are_listed_one_per_line_below_the_table(self):
        report = Report("deploy", "private-cloud", "gateway", True)
        step = report.step("planes")
        step.status, step.measures = "ok", {"attachments": 6, "guide": "docs/a.md, docs/b.md"}
        lines = report.summary().splitlines()
        self.assertEqual(lines[1].split(), ["ok", "planes", "0", "s", "attachments=6"])
        self.assertEqual(lines[2:], ["guides:", "  planes docs/a.md", "         docs/b.md"])

    def test_the_name_column_is_as_wide_as_the_longest_name(self):
        report = Report("deploy", "private-cloud", "gateway", True)
        for name in ("prep", "deploy-entry-point"):
            report.step(name).status = "ok"
        lines = report.summary().splitlines()[1:]
        self.assertEqual(lines[0].index(" 0 s"), lines[1].index(" 0 s"))


class StyleTest(unittest.TestCase):
    def setUp(self):
        self.saved = {k: os.environ.pop(k, None) for k in ("NO_COLOR", "FORCE_COLOR")}

    def tearDown(self):
        for k, v in self.saved.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v

    def test_no_colours_without_a_terminal_nor_with_no_color(self):
        self.assertEqual(style.paint("x", style.GREEN, io.StringIO()), "x")
        os.environ["FORCE_COLOR"], os.environ["NO_COLOR"] = "1", "1"
        self.assertEqual(style.paint("x", style.GREEN), "x")

    def test_force_color_colours_and_strip_removes_them(self):
        os.environ["FORCE_COLOR"] = "1"
        painted = style.status("Apply complete! Resources: 1 added")
        self.assertNotEqual(painted, "Apply complete! Resources: 1 added")
        self.assertEqual(style.strip(painted), "Apply complete! Resources: 1 added")
        self.assertIn("\x1b[31m", style.status("step planes failed: boom"))


class SceneTest(unittest.TestCase):
    def test_inputs_are_restored_even_when_the_step_fails(self):
        ctx = context(dry_run=False)
        ctx.set_inputs("vm", exposure="entry-point")
        path = ctx.root / "stacks/tenants/vm" / INPUTS
        with self.assertRaises(RuntimeError):
            with ctx.scene("vm") as inputs:
                inputs.write_text(json.dumps({"exposure": "public"}))
                raise RuntimeError("the change failed")
        self.assertEqual(json.loads(path.read_text()), {"exposure": "entry-point"})

    def test_a_scene_run_again_starts_from_the_kept_inputs(self):
        ctx = context(dry_run=False)
        ctx.set_inputs("vm", exposure="entry-point")
        path = ctx.root / "stacks/tenants/vm" / INPUTS
        backup = ctx.work / "vm.inputs.bak"
        backup.write_text(json.dumps({"exposure": "entry-point"}))
        path.write_text(json.dumps({"exposure": "public"}))  # a run that stopped mid-scene
        with ctx.scene("vm") as inputs:
            self.assertEqual(json.loads(inputs.read_text()), {"exposure": "entry-point"})
        ctx.scene_done("vm")
        self.assertFalse(backup.exists())


class ProfileInputsTest(unittest.TestCase):
    def test_the_profile_inputs_join_those_of_the_other_stacks(self):
        ctx = context(dry_run=False)
        ctx.scenario.options = {"inputs": {"vm": {"bastion_placement": "stack-network"}}}
        ctx.set_inputs("vm", cloud="web")
        written = json.loads((ctx.root / "stacks/tenants/vm" / INPUTS).read_text())
        self.assertEqual(written, {"bastion_placement": "stack-network", "cloud": "web"})

    def test_the_public_scenario_sets_the_bastion_placement(self):
        from landing_zone.scenario import load as load_scenario

        public = load_scenario(Path(__file__).resolve().parents[2] / "tools" / "landing-zone" / "scenarios" / "public-cloud.toml")
        for key in ("entry-point", "web", "receiver"):
            self.assertEqual(public.options["inputs"][key]["bastion_placement"], "stack-network")


class MeasuresTest(unittest.TestCase):
    def test_steady_time_is_measured(self):
        from landing_zone.checks import https_probe, wait_https

        def fake(cmd):
            return Result(0, "Hostname: web-1\n")

        ctx = context(fake=fake, dry_run=False)
        ctx.runner = Runner(dry_run=False, echo=lambda line: None)
        ctx.runner.run = lambda cmd, **kwargs: fake(cmd)
        ctx.sleep = lambda seconds: None
        entry = StepReport("accept")
        wait_https(ctx, "site-a.example.org", "192.0.2.80", report=entry)
        https_probe(ctx, entry, "site-a.example.org", "192.0.2.80", requests=3)
        self.assertEqual(entry.measures["https site-a.example.org"], "3/3")
        self.assertIn("steady site-a.example.org", entry.measures)

    def test_the_durations_of_applies_are_kept(self):
        def fake(cmd):
            return Result(0, "")

        ctx = context(fake=fake, dry_run=False)
        ctx.runner = Runner(dry_run=False, echo=lambda line: None)
        ctx.runner.run = lambda cmd, **kwargs: fake(cmd)
        ctx.tofu.runner = ctx.runner
        ctx.apply("vm")
        self.assertEqual([(d["stack"], d["action"]) for d in ctx.durations], [("vm", "apply")])


class EndStepsTest(unittest.TestCase):
    def test_plans_reports_every_stack_and_fails_on_drift(self):
        steps = load()

        def fake(cmd):
            return Result(2 if "-chdir=stacks/tenants/vm" in cmd else 0)

        ctx = context(fake=fake)
        entry = StepReport("plans")
        with self.assertRaisesRegex(StepFailed, "vm"):
            steps["plans"](ctx, entry)
        self.assertEqual(entry.measures["plans"], "1/2 empty")
        planned = [c for c, _ in ctx.runner.commands if "plan" in c]
        self.assertEqual(len(planned), 2)

    def test_plans_skips_the_stacks_removed_before_the_end(self):
        steps = load()
        ctx = context()
        ctx.scenario.options = {"plans": {"skip": ["vm"]}}
        entry = StepReport("plans")
        steps["plans"](ctx, entry)
        self.assertEqual(entry.measures["plans"], "1/1 empty")

    def test_leftovers_counts_objects_and_failed_listings(self):
        steps = load()

        def fake(cmd):
            if "token" in cmd:
                return Result(0, "p1\n")
            if cmd[3:5] == ["server", "list"]:
                return Result(0, "a\nb\n")
            if cmd[3:5] == ["loadbalancer", "list"]:
                return Result(1, stderr="no plugin")
            if cmd[3:5] == ["security", "group"]:
                return Result(0, "default\n")
            return Result(0, "")

        ctx = context(fake=fake, config={"clouds": {"planes": "hub", "vm": "web"}})
        entry = StepReport("leftovers")
        with self.assertRaisesRegex(StepFailed, "2 leftovers, 2 failed listings"):
            steps["leftovers"](ctx, entry)
        self.assertEqual(entry.measures["leftovers"], 2)

    def test_leftovers_passes_when_projects_are_empty(self):
        steps = load()

        def fake(cmd):
            if "token" in cmd:
                return Result(0, "p1\n")
            if cmd[3:5] == ["security", "group"]:
                return Result(0, "default\n")
            return Result(0, "")

        ctx = context(fake=fake, config={"clouds": {"planes": "hub"}})
        entry = StepReport("leftovers")
        steps["leftovers"](ctx, entry)
        self.assertEqual(entry.measures["leftovers"], 0)


if __name__ == "__main__":
    unittest.main()


class RunTitleTest(unittest.TestCase):
    def test_the_scenario_is_not_repeated_when_named_after_the_command(self):
        self.assertEqual(run_title("deploy", "deploy"), "lz deploy")
        self.assertEqual(run_title("try", "private-cloud"), "lz try private-cloud")
        self.assertEqual(run_title("campaign", "private-cloud", campaign=True), "campaign private-cloud")
