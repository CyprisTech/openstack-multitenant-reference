"""The rows of the isolation test, produced from the members of a deployment (lz check)."""

import re
import unittest
from pathlib import Path

from landing_zone.isolation import RULES, Member, matrix, rows


def scenario():
    """The members of the reference scenario, as the outputs of a campaign give them."""
    return [
        Member("entry-point", "entry-point", {"publication": "shared", "observability": "tenant"},
               instances={"t1-edge-1": "10.20.0.196"}, bastion="192.0.2.85", public_address="203.0.113.35"),
        Member("web", "tenant", {"publication": "tenant", "observability": "tenant", "internal": "tenant"},
               instances={"t1-web-1": "10.21.0.68"}, bastion="192.0.2.123", service_address="10.21.0.127",
               egress="router"),
        Member("private", "tenant", {"observability": "tenant", "internal": "tenant"},
               instances={"t1-private-1": "10.22.0.102"}, bastion="192.0.2.67", egress="none"),
        Member("shared", "service", {"internal": "shared", "observability": "tenant"},
               services={"ingress": ["192.0.2.52:443"], "echo": ["192.0.2.33:7000"]}, consumers=["web"]),
    ]  # fmt: skip


def key(r):
    return (r["source"]["label"], r["target"]["address"], r["port"], r["expected"])


class ScenarioTest(unittest.TestCase):
    """The rows of the campaign that the rules must produce (isolation-shared.txt, 2026-11-26)."""

    def test_the_generic_rows_of_the_campaign_are_produced(self):
        produced = {key(r) for r in rows(scenario(), receiver="10.34.0.8:9090")}
        expected = {
            ("test runner", "203.0.113.35", 443, "open"), ("test runner", "203.0.113.35", 80, "open"),
            ("test runner", "10.21.0.127", 443, "closed"),
            ("entry-point t1-edge-1", "10.21.0.127", 443, "open"),
            ("entry-point t1-edge-1", "10.21.0.68", 443, "closed"),
            ("private t1-private-1", "10.21.0.127", 443, "closed"),
            ("web t1-web-1", "10.20.0.196", 443, "closed"),
            ("entry-point t1-edge-1", "10.34.0.8", 9090, "open"), ("web t1-web-1", "10.34.0.8", 9090, "open"),
            ("private t1-private-1", "10.34.0.8", 9090, "open"),
            ("web t1-web-1", "10.22.0.102", 22, "closed"), ("private t1-private-1", "10.21.0.68", 443, "closed"),
            ("private t1-private-1", "1.1.1.1", 443, "closed"),
            ("web t1-web-1", "192.0.2.52", 443, "open"), ("web t1-web-1", "192.0.2.33", 7000, "open"),
            ("private t1-private-1", "192.0.2.52", 443, "closed"), ("entry-point t1-edge-1", "192.0.2.52", 443, "closed"),
        }  # fmt: skip
        self.assertEqual(expected - produced, set())

    def test_every_source_has_a_positive_control(self):
        listed = rows(scenario(), receiver="10.34.0.8:9090")
        for source in {r["source"]["label"] for r in listed}:
            results = {r["expected"] for r in listed if r["source"]["label"] == source}
            self.assertIn("open", results, f"{source} has closed rows only: they would prove nothing")


class DeploymentTest(unittest.TestCase):
    def test_a_consumer_reaches_its_service_and_nobody_else_does(self):
        members = [
            Member("shop", "tenant", {"internal": "tenant", "observability": "tenant"},
                   instances={"shop-1": "10.21.0.5"}, bastion="192.0.2.1"),
            Member("legacy", "tenant", {"internal": "tenant", "observability": "tenant"},
                   instances={"legacy-1": "10.25.0.5"}, bastion="192.0.2.2"),
            Member("registry", "service", {"internal": "shared", "observability": "tenant"},
                   instances={"registry-1": "10.37.0.5"}, bastion="192.0.2.3",
                   services={"registry": ["203.0.113.5:443"]}, consumers=["shop"]),
        ]  # fmt: skip
        produced = {key(r) for r in rows(members, receiver="198.51.100.9:443")}
        self.assertIn(("shop shop-1", "203.0.113.5", 443, "open"), produced)
        self.assertIn(("legacy legacy-1", "203.0.113.5", 443, "closed"), produced)
        self.assertIn(("shop shop-1", "10.37.0.5", 443, "closed"), produced)  # its instance: through the address only
        self.assertIn(("registry registry-1", "10.21.0.5", 22, "closed"), produced)

    def test_a_project_of_type_existing_without_access_is_a_target_only(self):
        members = [
            Member("shop", "tenant", {"internal": "tenant", "observability": "tenant"}, instances={"shop-1": "10.21.0.5"},
                   bastion="192.0.2.1"),
            Member("legacy", "tenant", {"internal": "tenant"}, instances={"legacy": "10.25.0.5"}),
        ]  # fmt: skip
        listed = rows(members, receiver="198.51.100.9:443")
        self.assertNotIn("legacy", {r["source"]["label"].split()[0] for r in listed})
        self.assertIn(("shop shop-1", "10.25.0.5", 22, "closed"), {key(r) for r in listed})


class UniqueTest(unittest.TestCase):
    def test_a_row_two_rules_expect_is_probed_once(self):
        listed = rows(scenario(), receiver="10.34.0.8:9090")
        keys = [(r["source"]["label"], r["target"]["address"], r["port"]) for r in listed]
        self.assertEqual(len(keys), len(set(keys)))

    def test_a_source_without_positive_control_is_a_target_only(self):
        members = scenario() + [
            Member("internal", "service", {"internal": "shared"}, instances={"t1-internal-1": "10.35.0.5"},
                   bastion="192.0.2.90", services={"internal": ["192.0.2.60:8080"]}, consumers=["published"]),
        ]  # fmt: skip
        listed = rows(members, receiver="10.34.0.8:9090")
        self.assertNotIn("internal t1-internal-1", {r["source"]["label"] for r in listed})
        self.assertIn(("web t1-web-1", "192.0.2.60", 8080, "closed"), {key(r) for r in listed})


class MatrixTest(unittest.TestCase):
    MATRIX = Path(__file__).resolve().parents[2] / "docs" / "reference" / "isolation-matrix.md"

    def test_the_matrix_shows_the_rules_as_they_are(self):
        found = re.search(r"<!-- BEGIN_RULES[^>]*-->\n(.*?)<!-- END_RULES -->", self.MATRIX.read_text(), re.S)
        self.assertIsNotNone(found, "the markers of the rules are in the isolation matrix")
        self.assertEqual(found.group(1).strip(), matrix().strip(),
                         "regenerate the table: python3 -c 'from landing_zone import isolation; print(isolation.matrix())'")

    def test_every_row_names_a_rule_of_the_table(self):
        listed = rows(scenario(), receiver="10.34.0.8:9090")
        self.assertEqual({r["rule"] for r in listed} - set(RULES), set())


class OwnRowsTest(unittest.TestCase):
    def test_the_adopters_rows_from_its_file(self):
        import tempfile  # noqa: PLC0415

        from landing_zone.commands import own_rows  # noqa: PLC0415

        base = Path(tempfile.mkdtemp())
        rows_file = '[[rows]]\nfrom = "web"\nto = "192.0.2.80"\nport = 5432\nexpected = "closed"\n'
        rows_file += '[[rows]]\nfrom = "local"\nto = "192.0.2.81"\nport = 443\nexpected = "open"\n'
        (base / "rows.toml").write_text(rows_file)
        listed = own_rows({"base": str(base), "check": {"rows": "rows.toml"}}, scenario())
        expected = [("web t1-web-1", "192.0.2.80", 5432, "closed"), ("test runner", "192.0.2.81", 443, "open")]
        self.assertEqual([key(r) for r in listed], expected)
        self.assertEqual({r["rule"] for r in listed}, {"own"})


class CheckWithRowsTest(unittest.TestCase):
    def test_a_file_of_rows_needs_no_private_tenant(self):
        import json
        import subprocess
        import sys
        import tempfile

        root = Path(__file__).resolve().parents[2]
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump([], f)
        done = subprocess.run([sys.executable, str(root / "tests/isolation/check.py"), "--rows", f.name, "--key", "k"],
                              capture_output=True, text=True)  # fmt: skip
        self.assertNotIn("--private is required", done.stderr)


class ColumnsTest(unittest.TestCase):
    def test_the_columns_are_as_wide_as_their_longest_label(self):
        import importlib.util
        import sys

        path = Path(__file__).resolve().parents[2] / "tests/isolation/check.py"
        spec = importlib.util.spec_from_file_location("check", path)
        check = importlib.util.module_from_spec(spec)
        saved, sys.argv = sys.argv, ["check.py"]
        try:
            spec.loader.exec_module(check)
        finally:
            sys.argv = saved
        rows = [("entry-point demo-edge-1", "shop service address", 443, "open", None), ("a", "b", 22, "closed", None)]
        self.assertEqual(check.widths(rows), (23, 20, 8))


class CheckColoursTest(unittest.TestCase):
    def load(self):
        import importlib.util
        import sys

        path = Path(__file__).resolve().parents[2] / "tests/isolation/check.py"
        spec = importlib.util.spec_from_file_location("check", path)
        check = importlib.util.module_from_spec(spec)
        saved, sys.argv = sys.argv, ["check.py"]
        try:
            spec.loader.exec_module(check)
        finally:
            sys.argv = saved
        return check

    def test_no_colour_without_a_terminal_or_with_no_color(self):
        import os
        from unittest import mock

        check = self.load()
        plain = {"NO_COLOR": "", "FORCE_COLOR": ""}
        with mock.patch.dict(os.environ, plain), mock.patch("sys.stdout.isatty", return_value=False):
            self.assertEqual(check.paint("open    ", True), "open    ")
        with mock.patch.dict(os.environ, {"NO_COLOR": "1", "FORCE_COLOR": "1"}):
            self.assertEqual(check.paint("open    ", True), "open    ")

    def test_colours_keep_the_padding_of_the_cell(self):
        import os
        import re
        from unittest import mock

        check = self.load()
        with mock.patch.dict(os.environ, {"NO_COLOR": "", "FORCE_COLOR": "1"}):
            ok, ko = check.paint("open    ", True), check.paint("closed  ", False)
        self.assertTrue(ok.startswith("\033[32m") and ko.startswith("\033[31m"))
        self.assertEqual(re.sub(r"\033\[[0-9;]*m", "", ok), "open    ")
