"""The #234 page fixture uses a synthetic in-memory database, no application imports."""

import json
import runpy
import sqlite3
import unittest
from pathlib import Path

WORKER = Path(__file__).resolve().parents[1] / "docs/development/replay-234/orders.py"
page_lists = runpy.run_path(str(WORKER))["page_lists"]


class CouponFixtureTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.execute("create table marketing_coupons(code text, user_id integer)")
        self.codes = {"legacy": "original-A", "valid": "original-B"}
        self.db.executemany("insert into marketing_coupons values (?, 87654)",
                            [(code,) for code in self.codes.values()])
        self.rows = {
            code: {
                "code": code, "kind": "discount", "status": "active", "locked_ref": "original-order",
                "value": {"days": 1, "units": 1} if label == "legacy" else {"percent_off": 20},
            }
            for label, code in self.codes.items()
        }

    def test_keeps_missing_fields_and_replaces_identifiers(self):
        admin = {k: dict(v, user_id=87654) for k, v in self.rows.items()}
        admin["original-A"]["user_id"] = None
        result = page_lists(self.db, self.codes, self.rows, admin)
        self.assertNotIn("original", json.dumps(result))
        self.assertNotIn("87654", json.dumps(result))
        legacy, valid = result["member"]
        self.assertNotIn("user_id", legacy)
        self.assertNotIn("percent_off", legacy["value"])
        self.assertEqual(valid["value"]["percent_off"], 20)
        self.assertIsNone(result["operator"][0]["user_id"])
        self.assertEqual(result["operator"][1]["user_id"], 101)
        self.assertEqual([legacy["code"], valid["code"]], ["LEGACY", "VALID"])

    def test_unbound_coupon_cannot_be_evidence_for_owner_label(self):
        self.db.execute("update marketing_coupons set user_id = null")
        with self.assertRaisesRegex(AssertionError, "member-bound"):
            page_lists(self.db, self.codes, self.rows, self.rows)

    def test_mismatched_owner_cannot_be_masked_by_projection(self):
        self.rows["original-B"]["user_id"] = 234
        with self.assertRaises(AssertionError):
            page_lists(self.db, self.codes, self.rows, self.rows)
