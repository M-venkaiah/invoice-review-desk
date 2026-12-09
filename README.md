# The Invoice That Almost Got Paid: Venkaiah Manda

## The problem, in my words
- A council accounts team gets hundreds of supplier invoices a week as PDFs and scans. Staff retype them into the payment system.
- Retyping causes mistakes. Last month one invoice was paid twice.
- They want a tool that reads an invoice with AI and gives data a clerk can trust.
- The hard part is not reading the invoice. It is **knowing when the reading is wrong**. AI and OCR can sound confident and still be wrong, and a wrong digit means wrong money paid.
- So I built the tool around one question: *"Is this safe to approve, or does a person need to look?"* Every upload ends in a green, amber or red result.

## Questions I asked (and the answers), and questions I'd still ask
- I did not have answers from the council when I built this. The full list, with what I assumed instead, is in [`QUESTIONS_AND_ASSUMPTIONS.md`](QUESTIONS_AND_ASSUMPTIONS.md).
- The three questions that matter most:
  1. **How exactly was the invoice paid twice?** (same PDF twice, a reminder copy, or re-typed with a new number?) This decides what "duplicate" means.
  2. **Where is the list of invoices already paid, and can the tool read it?** Without it, the tool can only catch duplicates of invoices it has seen itself.
  3. **Is there a purchase order to match each invoice against?** An invoice can add up perfectly and still be for something nobody ordered.
- Others: data protection (can invoices go to an outside AI?), formats and scan quality, who can approve, rounding rules.

## Assumptions I made
- English-language PDF, JPG and PNG invoices. One invoice per file. Max 10 MB and 10 pages.
- The tool helps a clerk. It never approves or pays anything by itself.
- A value the tool cannot read stays **blank**. It never guesses.
- Duplicates are only caught against invoices approved in this tool (no access to the council's payment data).
- 2 cents of rounding difference is fine.
- AI is optional and **off** unless someone sets an API key, because I do not know if the council allows sending invoices outside.

## What I built and how to run it

### What it does
1. The clerk uploads a PDF or image.
2. The tool reads the text (directly from the PDF, or with OCR for scans and photos).
3. It pulls out vendor, invoice number, dates, currency, line items, subtotal, tax and total.
4. It runs checks and shows a result at the top of the page:
   - 🟢 **No problems found**: all checks passed (a clerk still glances at the original).
   - 🟠 **Needs a human look**: something is uncertain.
   - 🔴 **Do not approve yet**: something is clearly wrong.
5. The original document is shown next to the fields. The clerk can fix any field, and the checks re-run as they type.
6. Approving records the invoice, so a re-sent copy gets caught later. Approving past a warning needs a written reason.

### The checks (these do not depend on the AI being right)
- Missing vendor, invoice number, date, total or currency.
- Subtotal + tax must equal total.
- Each line: quantity x price must equal the line amount.
- All lines must add up to the subtotal.
- A total that appears only once cannot be cross-checked, so it is flagged.
- Due date before invoice date, or invoice date in the future.
- Day/month that could be read two ways (03/04/2026). The tool does not guess.
- Credit notes (blocked) and documents marked REMINDER / OVERDUE / COPY (warned).
- Duplicates: same file, same vendor + invoice number (ignoring spaces, dashes, "Ltd"), same number + total with a different vendor spelling, or same vendor + date + total with a new number.
- If the AI is used: any value that is not actually in the document text is flagged, so an invented value is caught.

### Design choices
- **Checks over confidence.** If separate numbers agree (lines, subtotal, tax, total), a misread digit is very unlikely. If they disagree, a person looks. This works the same for OCR, rule-based and AI output.
- **Lean towards "look".** A wrong "OK" costs real money. A wrong "look" costs a clerk two minutes.
- **Blank beats a guess.** An OCR error like `1,2O0.00` becomes a flagged blank, not a made-up number.
- **Works without AI.** The rule-based reader means the tool runs on free hosting with no key and no data leaving the server. It is weaker on unusual layouts.
- **Streamlit + Python.** Fastest way to get a working tool in the time. Not what I would pick for a big production system.
- **SQLite for memory.** Simple. In production this should be the council's finance system.

### Run it on your computer
1. Install Python 3.10 or newer.
2. `python -m venv .venv` and activate it.
3. `pip install -r requirements.txt`
4. For scans and photos, install the Tesseract program: Windows: https://github.com/UB-Mannheim/tesseract/wiki (add it to PATH). Mac: `brew install tesseract`. Ubuntu: `sudo apt install tesseract-ocr`.
5. Optional AI: set `OPENAI_API_KEY` (and `OPENAI_MODEL` if you want a model other than `gpt-4o-mini`). In PowerShell: `$env:OPENAI_API_KEY="your-key"`.
6. `streamlit run streamlit_app.py`

Run the tests: `python -m unittest discover -s tests -v`
Drive the real page without a browser: `python tests/ui_smoke.py`
Rebuild the sample invoices: `python make_samples.py`

### Deploy on free hosting (Streamlit Community Cloud)
1. Push this repo to GitHub.
2. On share.streamlit.io choose the repo and set the main file to `streamlit_app.py`.
3. `packages.txt` installs Tesseract automatically. Optional: add `OPENAI_API_KEY` under Secrets.
4. Do not put real invoices in the repo.

### Known limits
- **Duplicate memory is small.** It only knows invoices approved in this tool. On free hosting the file can be wiped when the app restarts.
- **No sign-in, no audit trail, no roles.** Anyone with the link can approve.
- **No purchase-order matching.**
- The rule-based reader only understands simple layouts and needs amounts with two decimals. Real invoices will break it more often than my samples do.
- OCR can lose or change text. The checks catch many of these but not all. For example, two errors that cancel each other out would pass.
- If AI is on, invoice text goes to OpenAI. I have not tested the AI path against the live service.
- One currency per invoice, English only, no handwriting, no multi-invoice files.

## How I checked it works
- Full details and results are in [`VERIFICATION_LOG.md`](VERIFICATION_LOG.md).
- 7 sample invoices in `sample_invoices/`: clean, total mismatch, missing fields, re-sent duplicate, **messy scan**, credit note, and one with a wrong line amount where the totals still add up.
- 47 automated tests, all passing, plus a headless run of the real page.
- I found and fixed real bugs. The biggest: the first version read "Subtotal" as "Total", so a good invoice looked wrong. The log lists every bug and how I found it.
- Not tested: the live AI mode, real supplier invoices, and the deployed site. Those are the next things to test.

## How I used AI tools
- I used ChatGPT for the first draft of the app and documents.
- I then used Claude to review the whole project. It ran my sample files through the code, found the bugs listed in the verification log, and helped me rewrite the reader, checks, page, samples and tests.
- The tool itself can optionally use an OpenAI model to read invoices. It is off unless a key is set, and the app tells the clerk whether it is on.
- Checks I did myself: ran the tests, read the outputs in the verification log, and compared them with the sample files.
- AI got things wrong. Example: the first draft's tests all passed while the invoice reader was broken, because the tests only covered the checks and never the reader. I added tests that run real files end to end.

## What I'd do next with more time
- Get 30+ real, anonymised invoices from the council and measure how often each field is right.
- Connect duplicate checks to the council's finance data (supplier ID, number, amount, payment status).
- Match to purchase orders and goods received.
- Sign-in, roles, audit trail, spending limits.
- Show *where on the page* each value came from.
- Learn from clerk corrections.
- Tune the amber/red rules with real false-alarm numbers.
- Handle several tax rates, other languages and multi-page invoices.

## Demo: [add link to 3–5 minute video]
Suggested order for the video: upload 01 (green) → 02 (red, total) → 07 (red, line amount) → 05 (messy scan, shows the missing line) → approve 01, then upload 04 (caught as duplicate) → short tour of the verification log.
