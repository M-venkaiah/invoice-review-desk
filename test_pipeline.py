"""End to end: real files in sample_invoices/ through reader -> extractor -> checks."""
import hashlib
import shutil
import unittest
from pathlib import Path

from invoice_tool.checks import review_invoice, verdict
from invoice_tool.extractor import extract_invoice
from invoice_tool.store import InvoiceStore

SAMPLES = Path(__file__).resolve().parent.parent / "sample_invoices"
HAS_TESSERACT = shutil.which("tesseract") is not None


def process(name, store=None):
    raw = (SAMPLES / name).read_bytes()
    r = extract_invoice(raw, name, use_ai=False)
    f = review_invoice(r["data"], store.all() if store else [], r["flags"], r["doc_flags"],
                       hashlib.sha256(raw).hexdigest())
    return r, f


class Pipeline(unittest.TestCase):
    def test_clean_invoice_is_ok(self):
        r, f = process("01_clean_invoice.pdf")
        self.assertEqual(verdict(f), "ok", f)
        self.assertEqual(r["data"]["total"], 137.5)
        self.assertEqual(len(r["data"]["line_items"]), 2)

    def test_total_mismatch_is_blocked(self):
        _, f = process("02_total_mismatch.pdf")
        self.assertEqual(verdict(f), "block")
        self.assertIn("do not add up", " ".join(x["message"] for x in f))

    def test_missing_fields_are_blocked(self):
        _, f = process("03_missing_fields.pdf")
        text = " ".join(x["message"] for x in f)
        self.assertEqual(verdict(f), "block")
        self.assertIn("Missing invoice number", text)
        self.assertIn("Missing invoice date", text)

    def test_resent_reminder_is_caught_as_duplicate(self):
        store = InvoiceStore(":memory:")
        r, _ = process("01_clean_invoice.pdf")
        store.add(r["data"], "01_clean_invoice.pdf", "some-hash")
        _, f = process("04_duplicate_reminder.pdf", store)
        text = " ".join(x["message"] for x in f)
        self.assertEqual(verdict(f), "block")
        self.assertIn("DUPLICATE", text)
        self.assertIn("REMINDER", text)

    def test_credit_note_is_blocked(self):
        _, f = process("06_credit_note.pdf")
        self.assertEqual(verdict(f), "block")
        self.assertIn("CREDIT NOTE", " ".join(x["message"] for x in f))

    def test_wrong_line_amount_is_caught_even_though_totals_add_up(self):
        r, f = process("07_line_item_error.pdf")
        d = r["data"]
        self.assertAlmostEqual(d["subtotal"] + d["tax"], d["total"])   # totals look fine
        self.assertEqual(verdict(f), "block")
        self.assertIn("Line 3", " ".join(x["message"] for x in f))

    @unittest.skipUnless(HAS_TESSERACT, "Tesseract not installed")
    def test_messy_scan_is_never_marked_ok(self):
        r, f = process("05_messy_scan.jpg")
        self.assertNotEqual(verdict(f), "ok")
        self.assertEqual(r["data"]["total"], 840.02)


if __name__ == "__main__":
    unittest.main()
