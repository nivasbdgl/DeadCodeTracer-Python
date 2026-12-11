"""Unit tests for deadtrace indexer, report builder, tracker, and exporter."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from deadtrace.exporter import FileExporter, write_report_atomic
from deadtrace.indexer import index_directory
from deadtrace.report import build_report_dict, normalize_rel_path, resolve_git_sha
from deadtrace.tracker import DeadCodeTracker


class IndexerTests(unittest.TestCase):
    def test_indexes_functions_methods_and_excludes_tests_and_venv(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "billing").mkdir()
            (root / ".venv").mkdir()
            (root / "tests").mkdir()

            (root / "billing" / "discounts.py").write_text(
                "class Pricing:\n"
                "    def calc(self, x):\n"
                "        if x > 0:\n"
                "            return x * 2\n"
                "        return 0\n\n"
                "async def async_unused():\n"
                "    return 42\n",
                encoding="utf-8",
            )
            (root / ".venv" / "ignored.py").write_text("def venv_fn(): pass\n", encoding="utf-8")
            (root / "tests" / "test_ignored.py").write_text("def test_fn(): pass\n", encoding="utf-8")

            idx = index_directory(root, track_lines=True)
            names = [f.function for f in idx.functions]
            self.assertEqual(names, ["Pricing.calc", "async_unused"])
            self.assertEqual(idx.functions[0].file, "billing/discounts.py")
            self.assertIn(4, idx.functions[0].executable_lines)
            self.assertIn(5, idx.functions[0].executable_lines)


class ReportAndGitShaTests(unittest.TestCase):
    def test_resolve_git_sha_priority(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(resolve_git_sha(root, explicit_sha="abc1234"), "abc1234")

            with mock.patch.dict(os.environ, {"DEADTRACE_GIT_SHA": "env9999"}, clear=False):
                self.assertEqual(resolve_git_sha(root), "env9999")

            git_dir = root / ".git"
            (git_dir / "refs" / "heads").mkdir(parents=True)
            (git_dir / "HEAD").write_text("ref: refs/heads/main\n", encoding="utf-8")
            (git_dir / "refs" / "heads" / "main").write_text("deadbeef1234\n", encoding="utf-8")
            with mock.patch.dict(os.environ, {}, clear=True):
                self.assertEqual(resolve_git_sha(root), "deadbeef1234")

    def test_build_report_schema_and_partial_lines(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "app.py").write_text(
                "def used(flag):\n"
                "    if flag:\n"
                "        return 1\n"
                "    return 2\n\n"
                "def unused():\n"
                "    return 3\n",
                encoding="utf-8",
            )
            idx = index_directory(root, track_lines=True)
            report = build_report_dict(
                idx,
                hit_code_starts={("app.py", 1)},
                hit_lines={("app.py", 2), ("app.py", 4)},
                started_at=datetime(2026, 11, 27, 10, 0, 0, tzinfo=timezone.utc),
                uptime_seconds=65.5,
                mode="file",
                git_sha="abc123",
                host="node-1",
                track_lines=True,
            )
            self.assertEqual(report["schema_version"], 1)
            self.assertEqual(report["started_at"], "2026-11-27T10:00:00Z")
            self.assertEqual(report["uptime_seconds"], 65.5)
            self.assertEqual(report["source"]["git_sha"], "abc123")
            self.assertEqual([f["function"] for f in report["unused_functions"]], ["unused"])
            self.assertEqual(len(report["partially_used_functions"]), 1)
            self.assertEqual(report["partially_used_functions"][0]["unused_lines"], [3])

    def test_normalize_rel_path_rejects_external_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            self.assertIsNone(normalize_rel_path("<frozen importlib>", root))
            self.assertIsNone(normalize_rel_path("/etc/passwd", root))


class ExporterTests(unittest.TestCase):
    def test_atomic_write_and_file_exporter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "mod.py").write_text("def hello():\n    return 'hi'\n", encoding="utf-8")
            tracker = DeadCodeTracker(app_root=root, mode="file", git_sha="sha1")
            out_file = root / "out" / "deadtrace_report.json"

            written = write_report_atomic(tracker.build_report(), out_file)
            self.assertTrue(written.is_file())
            data = json.loads(written.read_text(encoding="utf-8"))
            self.assertEqual(data["schema_version"], 1)
            self.assertEqual(data["source"]["mode"], "file")

            exporter = FileExporter(tracker, output_path=out_file, interval_seconds=None, flush_on_exit=False)
            exporter.start()
            exporter.stop()
            self.assertTrue(out_file.is_file())


class TrackerMonitoringTests(unittest.TestCase):
    def test_safe_mode_on_older_python_or_monitoring_mock(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample.py").write_text("def fn():\n    return 1\n", encoding="utf-8")

            if sys.version_info < (3, 12):
                tracker = DeadCodeTracker(app_root=root, safe_mode=True)
                self.assertFalse(tracker.start())

                # Verify callback registration logic with a mocked sys.monitoring
                fake_mon = types.SimpleNamespace(
                    DISABLE=object(),
                    events=types.SimpleNamespace(PY_START=1, LINE=2),
                    callbacks={},
                    use_tool_id=mock.Mock(),
                    free_tool_id=mock.Mock(),
                    register_callback=mock.Mock(),
                    set_events=mock.Mock(),
                )
                with mock.patch.object(sys, "version_info", (3, 12, 0)), mock.patch.object(
                    sys, "monitoring", fake_mon, create=True
                ):
                    t2 = DeadCodeTracker(app_root=root, safe_mode=False)
                    self.assertTrue(t2.start())
                    self.assertTrue(t2.is_active)
                    t2.stop()
                    self.assertFalse(t2.is_active)
                    fake_mon.free_tool_id.assert_called_once()
            else:
                with DeadCodeTracker(app_root=root, safe_mode=False) as tracker:
                    self.assertTrue(tracker.is_active)


if __name__ == "__main__":
    unittest.main()
