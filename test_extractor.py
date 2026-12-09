import unittest

from invoice_tool.extractor import (document_flags, grounding_flags, normalise_ai_data,
                                    parse_amount, parse_date, rule_extract)


class ParseAmount(unittest.TestCase):
    def test_plain_and_symbols(self):
        self.assertEqual(parse_amount("$1,320.00"), (1320.0, None))
        self.assertEqual(parse_amount("£12.5"), (12.5, None))
        self.assertEqual(parse_amount(-3), (-3.0, None))

    def test_negative(self):
        self.assertEqual(parse_amount("-$150.00")[0], -150.0)
        self.assertEqual(parse_amount("(50.00)")[0], -50.0)

    def test_ocr_letter_in_number_is_flagged_not_guessed(self):
        value, problem = parse_amount("$1,2O0.00")
        self.assertIsNone(value)
        self.assertIn("letter", problem)

    def test_european_format_is_flagged(self):
        value, problem = parse_amount("1.234,56")
        self.assertIsNone(value)
        self.assertIsNotNone(problem)

    def test_blank_is_not_zero(self):
        self.assertEqual(parse_amount(""), (None, None))
        self.assertEqual(parse_amount(None), (None, None))


class ParseDate(unittest.TestCase):
    def test_clear_dates(self):
        self.assertEqual(parse_date("2026-11-01"), ("2026-11-01", None))
        self.assertEqual(parse_date("14 November 2026"), ("2026-11-14", None))
        self.assertEqual(parse_date("25/12/2026"), ("2026-12-25", None))

    def test_ambiguous_day_month(self):
        value, problem = parse_date("03/04/2026")
        self.assertEqual(value, "03/04/2026")
        self.assertIn("either way", problem)

    def test_two_dates_written(self):
        self.assertIsNotNone(parse_date("11/1/26 or 11/7/26")[1])

    def test_impossible_date(self):
        self.assertIsNotNone(parse_date("31/02/2026")[1])


class RuleExtract(unittest.TestCase):
    def test_subtotal_is_not_mistaken_for_total(self):
        """Regression: the first version read 'Subtotal $100' as the Total."""
        text = "Vendor: A Ltd\nInvoice Number: X-1\nSubtotal: $100.00\nTax: $10.00\nGrand Total: $110.00\n"
        d = rule_extract(text)["data"]
        self.assertEqual((d["subtotal"], d["tax"], d["total"]), (100.0, 10.0, 110.0))

    def test_amount_due_is_not_a_due_date(self):
        d = rule_extract("Bright Star\nInvoice\nAmount due $480.00\n")["data"]
        self.assertIsNone(d["due_date"])
        self.assertEqual(d["total"], 480.0)

    def test_hyphenated_subtotal(self):
        d = rule_extract("Sub-total $700.02\nVAT 20% $140.00\nTotal due $840.02\n")["data"]
        self.assertEqual((d["subtotal"], d["tax"], d["total"]), (700.02, 140.0, 840.02))

    def test_vat_registration_number_is_not_tax(self):
        d = rule_extract("VAT Reg No: GB 123456789\nTotal: $10.00\n")["data"]
        self.assertIsNone(d["tax"])

    def test_two_different_totals_are_flagged(self):
        r = rule_extract("Grand Total: $110.00\nAmount due: $120.00\n")
        self.assertIn("total", r["flags"])

    def test_line_items_both_styles(self):
        text = "2 x Printer paper $50.00 = $100.00\nStapler 1 25.00 25.00\nSubtotal 125.00\n"
        items = rule_extract(text)["data"]["line_items"]
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["amount"], 100.0)
        self.assertEqual(items[1]["description"], "Stapler")

    def test_ocr_junk_trimmed_from_invoice_number(self):
        d = rule_extract("Invoice No: A-771 :\n")["data"]
        self.assertEqual(d["invoice_number"], "A-771")

    def test_question_mark_in_number_flagged(self):
        self.assertIn("invoice_number", rule_extract("Inv No: A-77?\n")["flags"])

    def test_credit_note_and_reminder_detected(self):
        self.assertEqual(document_flags("CREDIT NOTE")[0]["level"], "error")
        self.assertIn("REMINDER", document_flags("Reminder - overdue")[0]["message"])


class AIOutputIsNeverTrusted(unittest.TestCase):
    def test_strings_and_junk_are_cleaned(self):
        data, flags = normalise_ai_data({"vendor": "A", "total": "1,320.00", "tax": "ten",
                                         "invoice_date": "03/04/2026",
                                         "line_items": ["junk", {"description": "x", "amount": "5.00"}]})
        self.assertEqual(data["total"], 1320.0)
        self.assertIsNone(data["tax"])
        self.assertIn("tax", flags)
        self.assertIn("invoice_date", flags)
        self.assertEqual(len(data["line_items"]), 1)

    def test_non_object_raises(self):
        with self.assertRaises(ValueError):
            normalise_ai_data(["not", "a", "dict"])

    def test_invented_values_are_caught(self):
        text = "Acme Ltd\nInvoice 55\nTotal 100.00"
        flags = grounding_flags({"vendor": "Acme Ltd", "invoice_number": "99", "total": 250.0}, text)
        self.assertIn("invoice_number", flags)
        self.assertIn("total", flags)
        self.assertNotIn("vendor", flags)


if __name__ == "__main__":
    unittest.main()
