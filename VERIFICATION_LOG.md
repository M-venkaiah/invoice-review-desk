# Verification log

**How I ran this:** I put each of the 7 files in `sample_invoices/` through the same code the web page uses (reader, extractor, checks), and I drove the real Streamlit page with Streamlit's test runner (`python tests/ui_smoke.py`). On 9 December 2026, Python 3.12, Tesseract 5.3.4, Streamlit 1.68.
**Mode:** rule-based reader only (no AI key). I have **not** run the AI mode against the live OpenAI service. See "What I did not test".
**Every row below is what the tool actually printed.** If you re-run it and see something different, trust your run and update this file.

## Results

| # | File | What is tricky | Verdict shown | What the tool read / said | What it got wrong |
|---|---|---|---|---|---|
| 01 | `01_clean_invoice.pdf` | Normal invoice with a table of 2 lines | 🟢 No problems | NW-104, 2026-11-01, subtotal 125.00 + tax 12.50 = total 137.50, 2 lines read correctly. Added a note that the vendor came from the letterhead. | Nothing. This is the easy case. |
| 02 | `02_total_mismatch.pdf` | Subtotal 200 + tax 20 = 220, but the invoice says total 250 | 🔴 Do not approve | "Totals do not add up: subtotal 200.00 + tax 20.00 = 220.00, but the invoice total is 250.00." | Nothing. All fields read correctly. |
| 03 | `03_missing_fields.pdf` | No invoice number, no date, no line detail, only "Amount due $480" | 🔴 Do not approve | Errors: missing invoice number, missing invoice date. Warnings: total appears only once (cannot be cross-checked), no line items. | Nothing wrong. It left blanks and did not invent values. |
| 04 | `04_duplicate_reminder.pdf` | Same invoice as 01, re-sent as a "REMINDER - PAYMENT OVERDUE", number written `NW 104`, vendor `Northwind Supplies Ltd`, different layout | 🟠 Needs a look on its own. 🔴 Do not approve once 01 has been approved | Alone: warning "document says REMINDER". After 01 is approved: "Possible DUPLICATE: same vendor and invoice number already approved on 2026-12-09". | It only catches the duplicate **after** 01 was approved in this tool. If 01 was paid some other way, it is invisible. |
| 05 | `05_messy_scan.jpg` | Low-resolution JPEG, rotated 2.6 degrees, heavy noise and blur, date `03/04/2026` (March or April?) | 🔴 Do not approve | OCR read vendor, number A-771, subtotal 700.02, VAT 140.00 and total 840.02 correctly. Warnings: date could be read two ways. Error: "line items read add up to 580.02, but the subtotal is 700.02". | **OCR dropped the "Pens box" line** (a stray `2` at the end of the row broke it) and added junk characters after the invoice number and date. The tool did not know it lost a line. The sum check caught it. |
| 06 | `06_credit_note.pdf` | A credit note (negative total), not an invoice | 🔴 Do not approve | "This looks like a CREDIT NOTE... do not pay it." and "Total is negative". | Nothing. |
| 07 | `07_line_item_error.pdf` | Different layout (£, "Supplier:", "Issued:", "Amount payable"). Totals add up, but one line says 1 x 35.00 = 45.00 | 🔴 Do not approve | "Line 3: 1 x 35.00 = 35.00, but the line says 45.00." | Nothing. This shows why checking only subtotal + tax = total is not enough. |

Also checked:
- The exact same file uploaded again after approval is blocked ("This exact file was already approved").
- After approval the page shows a confirmation and the record appears in the sidebar list.
- The page loaded with no Python errors for all 7 files.

## Mistakes the first version of the tool made (and how I found them)

Items 1 to 3 I found by running the first sample files through the first version of the code. Items 4 to 6 I found by reading the code, then confirmed by thinking through what the page does when it re-runs.

1. **It read "Subtotal" as the "Total".** The pattern for "total" also matched inside the word "Subtotal". Result: a perfectly good invoice (subtotal 100, tax 10, total 110) was reported as "total = 100" and flagged as wrong. On the mismatch invoice it reported total 200 instead of the real 250, so the warning message showed the wrong number. Fixed by matching whole words only. Now covered by the test `test_subtotal_is_not_mistaken_for_total`.
2. **The sample files could not be uploaded.** They were `.txt` files but the page only accepts PDF, PNG and JPG. Replaced with real PDFs and a scan (`make_samples.py` rebuilds them).
3. **Without an AI key, nothing could ever be "safe".** The fallback reader never read line items, so the warning "No line items" always appeared. Fixed: the fallback now reads simple line-item rows.
4. **A blank amount became 0.00.** The old form used number boxes, so a missing subtotal turned into 0 and then produced a confusing "totals do not add up". Fixed: amounts are text boxes, blank stays blank.
5. **The "duplicate" check forgot everything when the page refreshed**, which defeats the purpose. Fixed: approved invoices are kept in a small SQLite file.
6. **It would re-run OCR and the AI call on every keystroke** (Streamlit re-runs the script). Fixed with caching.
7. While testing the new version I found 4 more bugs: "Amount due $480" was read as a due date; a vendor guess pulled in the word "INVOICE" from the next column; stray `:` and `-` from OCR stuck to the invoice number and date; the credit note number was not read. All fixed.

## Automated tests
- `python -m unittest discover -s tests -v` → **47 tests, all pass.** They cover number and date parsing, the reader rules, the checks, duplicate matching, how AI output is cleaned, and the 7 sample files end to end.
- Tests do not prove the tool reads real supplier invoices correctly. See below.

## What I did not test (honest limits)
- **The AI mode.** There was no API key or internet access to OpenAI where I tested. I tested the code around it (cleaning the AI's answer, rejecting values that are not on the page) with fake data only.
- **Real supplier invoices.** I wrote the 7 samples myself, so the rule-based reader does well on them. Real layouts will be harder. A fair next test is 30+ real, anonymised invoices from the council.
- Multi-page invoices, phone photos taken at an angle, handwriting, non-English invoices, invoices with several tax rates.
- Many people using it at the same time.
- The deployed version (see README for the link, if I managed to deploy it).
