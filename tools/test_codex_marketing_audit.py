"""Contract regressions for the two independent review sessions in #516."""

import unittest
from uuid import uuid4

from marketing_audit import marketing_details


class MarketingAuditTests(unittest.TestCase):
    def setUp(self):
        self.reviews = [
            (number, {"code": 0, "data": {"claim_no": number, "status": "rejected"}})
            for number in ("Q026", "Q024")
        ]
        self.legacy = [f"{number}:reject:rejected" for number, _ in self.reviews]

    def test_two_missing_ids_are_only_valid_for_explicit_legacy(self):
        with self.assertRaises(AssertionError):
            marketing_details(self.reviews, tracked=True)
        self.assertEqual(marketing_details(self.reviews, tracked=False), self.legacy)

    def test_one_missing_id_fails_both_contracts(self):
        self.reviews[0][1]["request_id"] = str(uuid4())
        for tracked in (False, True):
            with self.subTest(tracked=tracked), self.assertRaises(AssertionError):
                marketing_details(self.reviews, tracked=tracked)

    def test_pairing_and_unique_ids(self):
        first, second = str(uuid4()), str(uuid4())
        self.reviews[0][1]["request_id"] = first
        self.reviews[1][1]["request_id"] = second
        self.assertEqual(
            marketing_details(self.reviews),
            [
                f"request_id={first} {self.legacy[0]}",
                f"request_id={second} {self.legacy[1]}",
            ],
        )
        with self.assertRaises(AssertionError):
            marketing_details(self.reviews, tracked=False)
        for invalid in (first, None, "", "00000000-0000-0000-0000-000000000000"):
            self.reviews[1][1]["request_id"] = invalid
            with (
                self.subTest(invalid=invalid),
                self.assertRaises((AssertionError, ValueError)),
            ):
                marketing_details(self.reviews)
        self.reviews[1][1]["request_id"] = second
        self.reviews[1][1]["data"]["claim_no"] = "Q026"
        with self.assertRaises(AssertionError):
            marketing_details(self.reviews)
