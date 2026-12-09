import unittest
from datetime import date

from invoice_tool.checks import number_key, review_invoice, vendor_key, verdict
from invoice_tool.store import InvoiceStore


def good():
    return {"vendor": "Northwind Supplies", "invoice_number": "NW-104", "invoice_date": "2026-11-01",
            "due_date": "2026-12-01", "currency": "USD", "subtotal": 100.0, "tax": 10.0, "total": 110.0,
            "line_items": [{"description": "Paper", "quantity": 2, "unit_price": 50, "amount": 100}]}


def messages(findings):
    return " | ".join(f["message"] for f in findings)


class Checks(unittest.TestCase):
    TODAY = date(2026, 12, 9)

    def run_checks(self, data, **kw):
        return review_invoice(data, today=self.TODAY, **kw)

    def test_clean_invoice_is_ok(self):
        self.assertEqual(verdict(self.run_checks(good())), "ok")

    def test_missing_invoice_number_blocks(self):
        d = good(); d["invoice_number"] = ""
        self.assertEqual(verdict(self.run_checks(d)), "block")

    def test_total_mismatch_blocks(self):
        d = good(); d["total"] = 120.0
        self.assertIn("do not add up", messages(self.run_checks(d)))

    def test_total_alone_cannot_be_crosschecked(self):
        d = good(); d["subtotal"] = None; d["tax"] = None
        self.assertEqual(verdict(self.run_checks(d)), "check")

    def test_line_arithmetic(self):
        d = good(); d["line_items"][0]["amount"] = 90
        self.assertIn("2 x 50.00 = 100.00", messages(self.run_checks(d)))

    def test_line_items_must_add_to_subtotal(self):
        d = good(); d["subtotal"] = 130.0; d["total"] = 140.0
        self.assertIn("line items", messages(self.run_checks(d)).lower())

    def test_no_line_items_needs_a_look(self):
        d = good(); d["line_items"] = []
        self.assertEqual(verdict(self.run_checks(d)), "check")

    def test_negative_total(self):
        d = good(); d["total"] = -110.0; d["subtotal"] = -100.0; d["tax"] = -10.0
        self.assertEqual(verdict(self.run_checks(d)), "block")

    def test_due_before_invoice_date(self):
        d = good(); d["due_date"] = "2026-10-01"
        self.assertIn("Due date is before", messages(self.run_checks(d)))

    def test_future_invoice_date(self):
        d = good(); d["invoice_date"] = "2027-01-01"; d["due_date"] = "2027-02-01"
        self.assertIn("future", messages(self.run_checks(d)))

    def test_extraction_flags_become_warnings(self):
        f = self.run_checks(good(), flags={"invoice_date": ["day and month unclear"]})
        self.assertEqual(verdict(f), "check")


class Keys(unittest.TestCase):
    def test_invoice_number_variants_match(self):
        self.assertEqual(number_key("NW-104"), number_key("nw 104"))
        self.assertEqual(number_key("NW-104"), number_key("NW104"))

    def test_ocr_letter_confusion(self):
        self.assertEqual(number_key("A-1O4"), number_key("A-104"))

    def test_vendor_suffixes_ignored(self):
        self.assertEqual(vendor_key("Northwind Supplies Ltd."), vendor_key("NORTHWIND SUPPLIES"))


class Duplicates(unittest.TestCase):
    def setUp(self):
        self.store = InvoiceStore(":memory:")
        self.store.add(good(), "first.pdf", "hash-1")

    def check(self, data, file_hash="hash-2"):
        return review_invoice(data, self.store.all(), file_hash=file_hash, today=date(2026, 12, 9))

    def test_same_vendor_same_number(self):
        d = good(); d["vendor"] = "NORTHWIND SUPPLIES LTD"; d["invoice_number"] = "nw 104"
        self.assertIn("DUPLICATE", messages(self.check(d)))

    def test_same_file(self):
        self.assertIn("exact file", messages(self.check(good(), file_hash="hash-1")))

    def test_renumbered_invoice_same_vendor_date_total(self):
        d = good(); d["invoice_number"] = "NW-999"
        self.assertIn("new number", messages(self.check(d)))

    def test_vendor_misread_but_number_and_total_match(self):
        d = good(); d["vendor"] = "Northwlnd Supplles"
        self.assertEqual(verdict(self.check(d)), "check")

    def test_different_invoice_is_fine(self):
        d = good(); d["invoice_number"] = "NW-105"; d["invoice_date"] = "2026-11-20"
        d["subtotal"], d["tax"], d["total"] = 200.0, 20.0, 220.0
        d["line_items"][0].update(quantity=4, amount=200)
        self.assertEqual(verdict(self.check(d)), "ok")


if __name__ == "__main__":
    unittest.main()
