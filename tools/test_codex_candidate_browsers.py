"""Check selection and report handling without launching browsers."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET

from check_candidate_browsers import (
    EXPECTED,
    IMAGES,
    ORDERS,
    PENDING,
    SFU,
    select_checks,
    verify_report,
)


class CandidateChecks(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for path in (
            "web/src/sync/attachments.js",
            "web/src/views/RoomsView.vue",
            "server/app/routers/admin.py",
            "web/src/views/AdminCockpitView.vue",
            ORDERS,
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
        self.assertEqual(select_checks(self.root, False), ([IMAGES, SFU, ORDERS], True))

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
