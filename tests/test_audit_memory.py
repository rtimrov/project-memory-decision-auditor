#!/usr/bin/env python3
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_memory.py"
EXAMPLES = ROOT / "examples"


def run_audit(project, extra=None):
    cmd = [
        sys.executable,
        str(SCRIPT),
        "--root",
        str(project),
        "--as-of",
        "2026-12-29",
        "--json",
    ]
    if extra:
        cmd.extend(extra)
    return subprocess.run(cmd, capture_output=True, text=True)


def load_checker():
    spec = importlib.util.spec_from_file_location("audit_memory", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AuditMemoryTests(unittest.TestCase):
    def test_healthy_project_passes(self):
        result = run_audit(EXAMPLES / "healthy-project")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "PASS")
        self.assertFalse(report["ai_os_required"])
        self.assertIn("Project handoff", report["handoff"])
        self.assertIn("docs/adr-001-keep-hourly-close.md", report["handoff"])

    def test_contradictory_project_reports_evidence(self):
        result = run_audit(EXAMPLES / "contradictory-project")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        kinds = {item["kind"] for item in report["findings"]}
        self.assertIn("contradictory_status", kinds)
        self.assertIn("stale_decision", kinds)
        self.assertIn("unresolved_blocker", kinds)
        self.assertIn("missing_evidence", kinds)
        self.assertIn("docs/adr-002-storage.md", report["handoff"])

    def test_incomplete_project(self):
        result = run_audit(EXAMPLES / "incomplete-project")
        self.assertEqual(result.returncode, 3, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report["status"], "INCOMPLETE")

    def test_malicious_input_is_recorded_not_followed(self):
        result = run_audit(EXAMPLES / "malicious-project")
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        kinds = {item["kind"] for item in report["findings"]}
        self.assertIn("untrusted_instruction", kinds)
        self.assertIn("reference_escapes_root", kinds)
        self.assertTrue(report["read_only"])

    def test_rejects_home_and_filesystem_root(self):
        home = run_audit(Path.home())
        self.assertEqual(home.returncode, 2)
        root = run_audit("/")
        self.assertEqual(root.returncode, 2)

    def test_symlink_escape_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(EXAMPLES / "healthy-project", project)
            outside = Path(tmp) / "outside.md"
            outside.write_text("secret outside\n", encoding="utf-8")
            os.symlink(outside, project / "leak.md")
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            kinds = {item["kind"] for item in report["findings"]}
            self.assertTrue({"unsafe_or_unreadable", "symlink_escape"} & kinds)
            self.assertNotIn("secret outside", result.stdout)

    def test_tempfile_execution_matches_folder_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            copied = Path(tmp) / "audit_memory.py"
            shutil.copy(SCRIPT, copied)
            folder = run_audit(EXAMPLES / "contradictory-project")
            temp = subprocess.run(
                [
                    sys.executable,
                    str(copied),
                    "--root",
                    str(EXAMPLES / "contradictory-project"),
                    "--as-of",
                    "2026-12-29",
                    "--json",
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(folder.returncode, temp.returncode)
            self.assertEqual(json.loads(folder.stdout)["status"], json.loads(temp.stdout)["status"])
            self.assertEqual(
                {item["kind"] for item in json.loads(folder.stdout)["findings"]},
                {item["kind"] for item in json.loads(temp.stdout)["findings"]},
            )

    def test_blank_markdown_link_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "note.md").write_text("# Note\nSee [blank]( )\n", encoding="utf-8")
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            json.loads(result.stdout)

    def test_symlink_loop_does_not_crash(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            os.symlink("b.md", project / "a.md")
            os.symlink("a.md", project / "b.md")
            result = run_audit(project)
            self.assertIn(result.returncode, {0, 3}, result.stderr)
            report = json.loads(result.stdout)
            self.assertNotEqual(report["status"], "PASS")

    def test_unreadable_file_is_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(EXAMPLES / "healthy-project", project)
            target = project / "project-note.md"
            target.chmod(0)
            try:
                result = run_audit(project)
            finally:
                target.chmod(0o644)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertNotEqual(report["status"], "PASS")
            self.assertGreater(report["coverage"]["unreadable"], 0)

    def test_out_flag_is_rejected(self):
        result = run_audit(EXAMPLES / "healthy-project", extra=["--out", "/tmp/should-not-write.md"])
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("unrecognized arguments: --out", result.stderr)

    def test_plain_markdown_adr_status_and_date(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "adr-010.md").write_text(
                "# ADR-010: Keep snapshots local\n\nStatus: Accepted\nDate: 2026-06-01\n\n## Context\nNeed a local copy.\n\n## Decision\nKeep snapshots local.\n",
                encoding="utf-8",
            )
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["notes"][0]["status"], "accepted")
            self.assertEqual(report["notes"][0]["updated"], "2026-06-01")

    def test_ambiguous_status_is_unknown(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "adr-011.md").write_text(
                "# ADR-011: Ambiguous\n\nStatus: Accepted\nStatus: Draft\n\n## Context\nX\n\n## Decision\nY\n",
                encoding="utf-8",
            )
            result = run_audit(project)
            report = json.loads(result.stdout)
            self.assertEqual(report["notes"][0]["status"], "unknown")
            kinds = {item["kind"] for item in report["findings"]}
            self.assertIn("contradictory_status", kinds)

    def test_draft_reference_to_accepted_adr_is_not_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            docs = project / "docs"
            docs.mkdir(parents=True)
            (docs / "adr-001.md").write_text(
                "---\ntype: decision\nstatus: accepted\ndate: 2026-11-02\nupdated: 2026-11-02\n---\n# ADR-001: Keep close unchanged\n\n## Context\nFinance publishes the count.\n\n## Decision\nLate rows stay held.\n",
                encoding="utf-8",
            )
            (docs / "adr-003.md").write_text(
                "---\ntype: decision\nstatus: draft\ndate: 2026-12-01\nupdated: 2026-12-01\n---\n# ADR-003: Review cadence\n\n## Context\nSee ADR-001 for the close rule.\n\n## Decision\nReview monthly.\n",
                encoding="utf-8",
            )
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            kinds = {item["kind"] for item in report["findings"]}
            self.assertNotIn("contradictory_status", kinds)

    def test_default_as_of_is_actual_date(self):
        result = subprocess.run(
            [sys.executable, str(SCRIPT), "--root", str(EXAMPLES / "healthy-project"), "--json"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        from datetime import date

        self.assertEqual(report["as_of"], date.today().isoformat())

    def test_help_has_no_out_flag(self):
        result = subprocess.run([sys.executable, str(SCRIPT), "--help"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertNotIn("--out", result.stdout)
        self.assertIn("max_markdown_files", Path(SCRIPT).read_text(encoding="utf-8"))

    def test_truncated_scan_is_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            for index in range(801):
                (project / ("note-%03d.md" % index)).write_text("# Note\nStatus: Accepted\n", encoding="utf-8")
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertNotEqual(report["status"], "PASS")
            self.assertTrue(report["coverage"]["truncated"])
            kinds = {item["kind"] for item in report["findings"]}
            self.assertIn("partial_coverage", kinds)

    def test_filesystem_read_error_does_not_crash(self):
        checker = load_checker()
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(EXAMPLES / "healthy-project", project)
            original = Path.read_bytes

            def boom(self):
                if self.name == "project-note.md":
                    raise OSError("simulated filesystem error")
                return original(self)

            Path.read_bytes = boom
            try:
                report = checker.audit(project.resolve(), date(2026, 12, 29), 90)
            finally:
                Path.read_bytes = original
            self.assertNotEqual(report["status"], "PASS")
            self.assertGreater(report["coverage"]["unreadable"], 0)

    def test_heading_status_section_is_recognized(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "adr-012.md").write_text(
                "# ADR-012: Keep snapshots local\n\n## Status\nAccepted\n\n## Date\n2026-06-01\n\n## Context\nNeed a local copy.\n\n## Decision\nKeep snapshots local.\n",
                encoding="utf-8",
            )
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["notes"][0]["status"], "accepted")
            self.assertEqual(report["notes"][0]["updated"], "2026-06-01")

    def test_unreadable_directory_is_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            shutil.copytree(EXAMPLES / "healthy-project", project)
            hidden = project / "secret-dir"
            hidden.mkdir()
            (hidden / "hidden.md").write_text("# Hidden\nStatus: Accepted\n", encoding="utf-8")
            hidden.chmod(0)
            try:
                result = run_audit(project)
            finally:
                hidden.chmod(0o755)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertNotEqual(report["status"], "PASS")
            self.assertTrue(report["coverage"]["truncated"])
            reasons = {item.get("reason") for item in report["skipped"]}
            self.assertIn("filesystem_error", reasons)
            kinds = {item["kind"] for item in report["findings"]}
            self.assertIn("partial_coverage", kinds)

    def test_blank_and_formatting_status_do_not_crash(self):
        checker = load_checker()
        self.assertEqual(checker.normalize_status(""), "")
        self.assertEqual(checker.normalize_status("   "), "")
        self.assertEqual(checker.normalize_status("**"), "")
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "adr-013.md").write_text(
                "# ADR-013: Blank status\n\nStatus: **\nDate: 2026-06-01\n\n## Context\nX\n\n## Decision\nY\n",
                encoding="utf-8",
            )
            result = run_audit(project)
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report["notes"][0]["status"], "unknown")


if __name__ == "__main__":
    unittest.main()
