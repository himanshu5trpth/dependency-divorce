"""Comprehensive test suite for Dependency Divorce."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from dependency_divorce.benchmark import compare_benchmarks, measure_command, measure_python_import
from dependency_divorce.codemods import build_migration_plan, migrate_repository, supported_codemod_pairs
from dependency_divorce.hosts import install_host_adapter
from dependency_divorce.researcher import research_package
from dependency_divorce.scanner import audit_repository


class TestDependencyDivorce(unittest.TestCase):
    def test_audit_sample_repo_offline(self) -> None:
        sample = ROOT / "examples" / "legacy-py-app"
        report = audit_repository(
            sample,
            offline=True,
            supported_codemods=supported_codemod_pairs(),
        )
        names = {f["name"] for f in report["findings"]}
        self.assertIn("pytz", names)
        self.assertIn("simplejson", names)
        self.assertIn("mock", names)
        self.assertIn("optparse", names)
        self.assertGreaterEqual(report["flagged_count"], 4)
        self.assertGreaterEqual(report["codemod_ready_count"], 4)

    def test_research_python_and_js_offline(self) -> None:
        py_res = research_package("pytz", offline=True)
        self.assertTrue(py_res["in_catalog"])
        self.assertEqual(py_res["alternatives"][0]["name"], "zoneinfo")

        js_res = research_package("moment", ecosystem="javascript", offline=True)
        self.assertTrue(js_res["in_catalog"])
        self.assertEqual(js_res["alternatives"][0]["name"], "dayjs")

    def test_plan_and_dry_run_do_not_modify_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "app"
            shutil.copytree(ROOT / "examples" / "legacy-py-app", repo)
            before_src = (repo / "app.py").read_text(encoding="utf-8")

            plan = build_migration_plan(repo, "optparse", "argparse")
            self.assertTrue(plan["codemod_available"])
            self.assertIn("app.py", plan["affected_files"])

            dry = migrate_repository(repo, "optparse", "argparse", dry_run=True)
            self.assertTrue(dry["ok"])
            self.assertEqual(dry["files_changed"], 1)
            self.assertEqual((repo / "app.py").read_text(encoding="utf-8"), before_src)

    def test_migrate_apply_passes_tests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "app"
            shutil.copytree(ROOT / "examples" / "legacy-py-app", repo)

            res = migrate_repository(repo, "optparse", "argparse", dry_run=False)
            self.assertTrue(res["ok"], res)
            self.assertFalse(res["rolled_back"])
            self.assertEqual(res["files_changed"], 1)
            self.assertTrue(res["post_tests"]["passed"])
            updated = (repo / "app.py").read_text(encoding="utf-8")
            self.assertIn("import argparse", updated)
            self.assertIn("add_argument", updated)

    def test_migrate_rolls_back_when_post_tests_fail(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "failing-app"
            repo.mkdir()
            (repo / "mod.py").write_text("import optparse\nP = optparse.OptionParser()\n", encoding="utf-8")
            # A test that explicitly asserts the old module name so post-migration fails
            (repo / "test_mod.py").write_text(
                "import unittest\nfrom pathlib import Path\n"
                "class T(unittest.TestCase):\n"
                "    def test_still_legacy(self):\n"
                "        self.assertIn('optparse', Path('mod.py').read_text())\n",
                encoding="utf-8",
            )

            res = migrate_repository(repo, "optparse", "argparse", dry_run=False)
            self.assertFalse(res["ok"])
            self.assertTrue(res["rolled_back"])
            self.assertIn("import optparse", (repo / "mod.py").read_text(encoding="utf-8"))

    def test_pytz_and_moment_codemods(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            (repo / "requirements.txt").write_text("pytz==2021.1\n", encoding="utf-8")
            (repo / "tz.py").write_text(
                "import pytz\nfrom datetime import datetime\n"
                "tz = pytz.timezone('UTC')\ndt = tz.localize(datetime(2026, 1, 1))\n",
                encoding="utf-8",
            )
            res = migrate_repository(repo, "pytz", "zoneinfo", skip_tests=True)
            self.assertTrue(res["ok"])
            tz_out = (repo / "tz.py").read_text(encoding="utf-8")
            self.assertIn("from zoneinfo import ZoneInfo", tz_out)
            self.assertIn("ZoneInfo('UTC')", tz_out)
            self.assertIn("datetime(2026, 1, 1).replace(tzinfo=tz)", tz_out)
            self.assertNotIn("pytz", (repo / "requirements.txt").read_text(encoding="utf-8"))

            (repo / "package.json").write_text(json.dumps({"dependencies": {"moment": "^2.29.4"}}), encoding="utf-8")
            (repo / "date.js").write_text("import moment from 'moment';\nexport const d = moment().format('YYYY');\n", encoding="utf-8")
            js_res = migrate_repository(repo, "moment", "dayjs", skip_tests=True)
            self.assertTrue(js_res["ok"])
            self.assertIn("import dayjs from 'dayjs'", (repo / "date.js").read_text(encoding="utf-8"))
            pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
            self.assertIn("dayjs", pkg["dependencies"])
            self.assertNotIn("moment", pkg["dependencies"])

    def test_benchmark_import_and_command(self) -> None:
        b1 = measure_python_import("optparse", iterations=2)
        b2 = measure_python_import("argparse", iterations=2)
        self.assertTrue(b1["ok"] and b2["ok"])
        cmp_imp = compare_benchmarks(b1, b2)
        self.assertIn("median_pct", cmp_imp["delta"])
        self.assertIsNotNone(cmp_imp["delta"]["peak_memory_pct"])

        c1 = measure_command(f'"{sys.executable}" -c "x = 1 + 1"', ROOT, iterations=2, warmup=0)
        c2 = measure_command(f'"{sys.executable}" -c "x = 2 + 2"', ROOT, iterations=2, warmup=0)
        cmp_cmd = compare_benchmarks(c1, c2)
        self.assertEqual(cmp_cmd["before"]["returncode"], 0)
        self.assertEqual(cmp_cmd["after"]["returncode"], 0)

    def test_cli_flags_and_output_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "audit.json"
            cfg_file = Path(tmp) / "cfg.json"
            cfg_file.write_text(json.dumps({"offline": True}), encoding="utf-8")

            proc = subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "divorce.py"),
                    "audit",
                    str(ROOT / "examples" / "legacy-py-app"),
                    "--config",
                    str(cfg_file),
                    "--format",
                    "json",
                    "--output",
                    str(out_file),
                    "--verbose",
                ],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("Saved report", proc.stderr)
            loaded = json.loads(out_file.read_text(encoding="utf-8"))
            self.assertGreaterEqual(loaded["flagged_count"], 4)

            ver = subprocess.run(
                [sys.executable, str(ROOT / "divorce.py"), "--version"],
                capture_output=True,
                text=True,
                check=True,
            )
            self.assertIn("1.0.0", ver.stdout)

    def test_install_host_and_manifests(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for host in ("claude", "antigravity", "codex", "cursor"):
                res = install_host_adapter(host, Path(tmp))
                self.assertTrue(res["ok"])
                self.assertTrue((Path(res["installed_to"]) / "SKILL.md").exists())

        for manifest in (
            ROOT / "plugin.json",
            ROOT / ".claude-plugin" / "plugin.json",
            ROOT / ".claude-plugin" / "marketplace.json",
            ROOT / ".agents" / "plugins" / "marketplace.json",
        ):
            self.assertTrue(manifest.exists(), f"Missing {manifest}")
            json.loads(manifest.read_text(encoding="utf-8"))

        self.assertTrue((ROOT / "skills" / "divorce" / "SKILL.md").exists())
        self.assertTrue((ROOT / "dependency-divorce" / "SKILL.md").exists())


if __name__ == "__main__":
    unittest.main()
