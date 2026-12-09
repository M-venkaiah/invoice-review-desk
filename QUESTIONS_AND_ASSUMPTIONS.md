# Questions & Assumptions

The council is a real customer, so I wrote down what I would ask before building. I had no answers when I built this, so each question has the assumption I used instead. If an answer turns out different, the last column says what would change.

## 1. The duplicate payment (the reason this project exists)

| Question | What I assumed instead | If I'm wrong |
|---|---|---|
| How exactly was the invoice paid twice last month? Same PDF sent twice, a "reminder" copy, or the same invoice re-typed with a new number? | All three can happen. The tool catches all three (same file, same vendor + invoice number, same vendor + date + total). | If it was something else (for example two different suppliers' records for the same company), the matching rules need to change. |
| Where is the list of already-paid invoices? Can the tool read it (database or API)? | No access. The tool remembers only invoices a clerk approves in this tool (SQLite file). | This is the biggest gap. A duplicate that was paid outside the tool is NOT caught. |
| What counts as "the same invoice"? | Same vendor and invoice number, ignoring spaces, dashes, capitals and "Ltd". | Might be too loose or too strict for their suppliers. |

## 2. What the clerk needs to trust

| Question | What I assumed instead | If I'm wrong |
|---|---|---|
| Which fields must be present before an invoice can go to payment? | Vendor, invoice number, invoice date, total, currency. | Change one list in `checks.py`. |
| How much rounding difference is OK between line items, tax and total? | 2 cents. | Change one number in `checks.py`. |
| Is there a Purchase Order (PO) number? Should the invoice be matched to a PO and a "goods received" note? | Not in scope. I only check the invoice against itself. | In many councils this is the most important check. Without it, an invoice can be perfectly consistent and still be for something never ordered. |
| Who is allowed to approve, and is there a spending limit? | Any clerk can approve. A clerk must type a reason to approve past a warning. | Needs sign-in, roles and limits. |
| What do they do with credit notes, pro-forma invoices and statements? | The tool blocks credit notes and warns on "reminder / overdue / copy" documents. | They may want these handled in a separate flow. |

## 3. The documents

| Question | What I assumed instead | If I'm wrong |
|---|---|---|
| Which formats do suppliers use: text PDFs, scans, phone photos, emails, Excel? | PDF, JPG, PNG. One invoice per file. English. | Multi-invoice PDFs, other languages and handwriting will not work. |
| Roughly how many invoices a week, and how bad are the scans? | "Hundreds a week", mixed quality. | Affects cost, speed and whether OCR is good enough. |
| Which currencies and date formats? Does the council use day/month or month/day? | One currency per invoice. If a date like 03/04/2026 could be read two ways, the tool does not guess; it asks the clerk. | If the council always uses day-first, I can remove those warnings. |
| Do they get invoices with several VAT/tax rates? | One tax total per invoice. If the tool finds different tax lines, it leaves tax blank and flags it. | Needs per-line tax. |

## 4. Rules and risk

| Question | What I assumed instead | If I'm wrong |
|---|---|---|
| Can invoice contents be sent to an outside AI service? Any data-protection rules (for example UK GDPR), or must it stay inside the council? | Optional. AI is OFF unless someone sets an API key. The tool works without it, but only on simple layouts. | If the answer is "never leave the council network", the AI part must be replaced with a model hosted by the council. |
| How long must invoices be kept, who can see them? | The demo stores no files. It stores only vendor, number, date, total and file fingerprint of approved invoices. | Needs retention rules and an audit log. |
| What is more costly: a wrong "OK" (paying a bad invoice) or a wrong "check" (a clerk wastes 2 minutes)? | A wrong "OK" is much worse. So the tool leans to "check", and never says "OK" when a number appears only once. | If clerks get too many false alarms they will ignore all of them. This needs real numbers to tune. |
| How will we know the tool works? | Not defined. | I would agree a target with the accounts team (for example: no duplicate payments, and 70% of invoices need no manual retyping). |

## Assumptions in one list
- English PDF / JPG / PNG, one invoice per file, up to 10 MB and 10 pages.
- The tool helps a clerk; it never approves or pays by itself.
- A missing value stays blank and is flagged. The tool never fills in a guess.
- Duplicate memory only covers invoices approved in this tool.
- Rounding tolerance is 2 cents.
- AI reading is optional and off by default.
