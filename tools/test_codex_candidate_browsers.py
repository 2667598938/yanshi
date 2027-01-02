"""Check selection and report handling without launching browsers."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from xml.etree import ElementTree as ET

import check_candidate_browsers as runner
from check_candidate_browsers import (
    EXPECTED,
    IMAGES,
    ORDERS,
    PENDING,
    REVIEW_INPUTS,
    REVIEWS,
    SFU,
    select_checks,
    verify_report,
)


class CandidateChecks(unittest.TestCase):
    def setUp(self):
        # Synthetic reports must not print browser pass counts in coordination CI.
        self.enterContext(patch.object(runner, "print", create=True))
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for path in (
            "web/src/sync/attachments.js",
            "web/src/views/RoomsView.vue",
            "server/app/routers/admin.py",
            "web/src/views/AdminCockpitView.vue",
            ORDERS,
            REVIEWS,
        ):
            self.put(path)

    def put(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_text(text)

    def test_default_requires_every_slice_and_stable_slots(self):
        self.assertEqual(select_checks(self.root, True), ([], False))
        self.put(IMAGES)
        self.put(SFU)
        self.assertEqual(select_checks(self.root, True), ([IMAGES, SFU], False))
        with self.assertRaisesRegex(SystemExit, "pending_mistake_uploads"):
            select_checks(self.root, False)
        self.put(PENDING)
        with self.assertRaisesRegex(SystemExit, "review_pages"):
            select_checks(self.root, False)
        for path in REVIEW_INPUTS:
            self.put(path)
        self.assertEqual(
            select_checks(self.root, False), ([IMAGES, SFU, ORDERS, REVIEWS], True)
        )

    def test_draft_review_gate_requires_both_channels_and_the_browser_file(self):
        for path in REVIEW_INPUTS:
            self.put(path)
            self.assertNotIn(REVIEWS, select_checks(self.root, True)[0])
            (self.root / path).unlink()
        for path in REVIEW_INPUTS:
            self.put(path)
        self.assertEqual(select_checks(self.root, True), ([REVIEWS], False))
        (self.root / REVIEWS).unlink()
        with self.assertRaisesRegex(SystemExit, "pending_reviews_browser_check"):
            select_checks(self.root, True)

    def test_sfu_report_requires_both_viewports(self):
        xml = self.root / "sfu.xml"
        legacy = "test_disabled_legacy_room"
        phone, desktop = f"{legacy}[390]", f"{legacy}[1366]"

        def write_report(*names):
            report = ET.Element("testsuite")
            for name in names:
                ET.SubElement(
                    report,
                    "testcase",
                    name=name,
                    classname="web.tests.sfu_disabled_browser_check",
                )
            ET.ElementTree(report).write(xml)

        for names in ((legacy,), (phone,), (desktop,), (phone, phone)):
            with self.subTest(names=names):
                write_report(*names)
                with self.assertRaisesRegex(SystemExit, "missing cases"):
                    verify_report(xml, [SFU])
        write_report(phone, desktop)
        verify_report(xml, [SFU])

    def test_each_database_report_requires_both_distinct_review_cases(self):
        xml = self.root / "reviews.xml"
        report = ET.Element("testsuite")
        for name in ("refund", "refund", "marketing"):
            ET.SubElement(
                report,
                "testcase",
                name=f"test_pending_reviews[{name}]",
                classname="tools.pending_reviews_browser_check",
            )
            ET.ElementTree(report).write(xml)
            if name == "refund":
                with self.assertRaisesRegex(SystemExit, "marketing"):
                    verify_report(xml, [REVIEWS])
        verify_report(xml, [REVIEWS])

    def test_strict_entry_checks_postgres_again_after_complete_sqlite_report(self):
        for path in (*EXPECTED, *REVIEW_INPUTS, PENDING, "web/dist/index.html"):
            self.put(path)
        databases = []

        def run(command, *, cwd, env, check):
            self.assertTrue(check)
            database = env["REVIEW_TEST_DATABASE"]
            databases.append(database)
            xml = next(
                arg.split("=", 1)[1] for arg in command if arg.startswith("--junitxml=")
            )
            self.assertFalse(Path(xml).exists())
            report = ET.Element("testsuite")
            for path, names in EXPECTED.items():
                for name in names:
                    if (
                        database == "postgresql"
                        and name != "test_pending_reviews[refund]"
                    ):
                        continue
                    ET.SubElement(
                        report, "testcase", name=name, classname=Path(path).stem
                    )
            ET.ElementTree(report).write(xml)

        with (
            patch.object(runner, "ROOT", self.root),
            patch.object(runner.sys, "argv", ["check_candidate_browsers.py"]),
            patch.dict(runner.os.environ, {}, clear=True),
            patch.object(runner.subprocess, "run", side_effect=run),
            self.assertRaisesRegex(SystemExit, "marketing"),
        ):
            runner.main()
        self.assertEqual(databases, ["sqlite", "postgresql"])

    def test_postgres_requires_both_order_widths_even_with_complete_reviews(self):
        xml = self.root / "queues.xml"
        report = ET.Element("testsuite")
        for name in EXPECTED[REVIEWS]:
            ET.SubElement(report, "testcase", name=name, classname=Path(REVIEWS).stem)
        ET.SubElement(
            report, "testcase", name="test_confirmed[390]", classname=Path(ORDERS).stem
        )
        ET.ElementTree(report).write(xml)
        with (
            patch.object(runner.subprocess, "run") as run,
            self.assertRaisesRegex(SystemExit, "1280"),
        ):
            runner.run_queue_postgres({}, xml, [REVIEWS, ORDERS])
        command = run.call_args.args[0]
        for path in (REVIEWS, ORDERS):
            self.assertIn("../" + path, command)
            self.assertIn(Path(path).stem, command[command.index("-k") + 1])

    def test_missing_test_for_integrated_view_fails(self):
        self.put("web/src/views/RoomsView.vue", "sfuUnavailable")
        self.put("web/src/sync/attachments.js", "function releaseUploads(")
        with self.assertRaisesRegex(SystemExit, "mistake_recovery_browser_check"):
            select_checks(self.root, True)
        self.put(IMAGES)
        with self.assertRaisesRegex(SystemExit, "sfu_disabled_browser_check"):
            select_checks(self.root, True)

    def test_cockpit_needs_both_channels(self):
        self.put("web/src/views/AdminCockpitView.vue", "confirmed-orders")
        self.assertEqual(select_checks(self.root, True)[0], [])
        self.put("server/app/routers/admin.py", "MANUAL_PENDING")
        self.assertEqual(select_checks(self.root, True)[0], [ORDERS])

    def test_incomplete_or_skipped_reports_cannot_pass(self):
        xml = self.root / "report.xml"
        report = ET.Element("testsuite")
        for name in EXPECTED[ORDERS]:
            row = ET.SubElement(
                report,
                "testcase",
                name=name,
                classname="tools.confirmed_queue_browser_check",
            )
        ET.ElementTree(report).write(xml)
        verify_report(xml, [ORDERS])
        with self.assertRaisesRegex(SystemExit, "missing cases"):
            verify_report(xml, [IMAGES, ORDERS])
        for kind in ("failure", "skipped", "error"):
            marker = ET.SubElement(row, kind)
            ET.ElementTree(report).write(xml)
            with self.assertRaisesRegex(SystemExit, kind):
                verify_report(xml, [ORDERS])
            row.remove(marker)
