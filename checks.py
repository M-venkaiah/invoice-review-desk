"""Checks that do NOT depend on the AI or OCR being right.

The idea: if independent numbers agree (line items add up to the subtotal,
subtotal + tax = total), a misread digit is very unlikely. If they disagree,
or a number appears only once, a person has to look.
"""
import re
from datetime import date, datetime

TOLERANCE = 0.02   # assumption: 2 cents of rounding is fine (ask the council)

REQUIRED = {"vendor": "vendor", "invoice_number": "invoice number",
            "invoice_date": "invoice date", "total": "total", "currency": "currency"}

_COMPANY_WORDS = {"ltd", "limited", "inc", "llc", "plc", "co", "company", "corp", "the", "and", "services"}


def vendor_key(name):
    words = re.sub(r"[^a-z0-9 ]", " ", str(name or "").lower()).split()
    return " ".join(w for w in words if w not in _COMPANY_WORDS)


def number_key(number):
    """NW-104, nw 104 and NW104 all become the same key. O/I/L map to digits
    because OCR confuses them."""
    s = re.sub(r"[^A-Z0-9]", "", str(number or "").upper())
    return s.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def _finding(level, message, field=None):
    return {"level": level, "field": field, "message": message}


def review_invoice(data, prior_records=None, flags=None, doc_flags=None,
                   file_hash=None, today=None, tolerance=TOLERANCE):
    """Return a list of findings: {"level": "error"|"warning", "field", "message"}."""
    prior_records = prior_records or []
    today = today or date.today()
    out = []

    for d in (doc_flags or []):
        out.append(_finding(d["level"], d["message"]))

    for field, messages in (flags or {}).items():
        for m in messages:
            out.append(_finding("warning", m, field))

    # 1. required fields
    for field, label in REQUIRED.items():
        v = data.get(field)
        if v in (None, "") or (field == "total" and v == 0):
            out.append(_finding("error" if field != "currency" else "warning",
                                f"Missing {label}.", field))

    subtotal, tax, total = _num(data.get("subtotal")), _num(data.get("tax")), _num(data.get("total"))

    # 2. arithmetic
    if total is not None:
        if total < 0:
            out.append(_finding("error", "Total is negative. This may be a credit note.", "total"))
        if subtotal is not None and tax is not None:
            if abs(subtotal + tax - total) > tolerance:
                out.append(_finding("error",
                    f"Totals do not add up: subtotal {subtotal:.2f} + tax {tax:.2f} = {subtotal + tax:.2f}, "
                    f"but the invoice total is {total:.2f}.", "total"))
        elif subtotal is None and tax is None:
            out.append(_finding("warning", "The total appears only once, so it cannot be cross-checked.", "total"))
        else:
            out.append(_finding("warning", "Subtotal or tax is missing, so the total cannot be fully cross-checked.", "total"))

    # 3. line items
    items = data.get("line_items") or []
    if not items:
        out.append(_finding("warning", "No line items were read. Check what is being bought.", "line_items"))
    else:
        amounts = []
        for i, it in enumerate(items, 1):
            q, u, a = _num(it.get("quantity")), _num(it.get("unit_price")), _num(it.get("amount"))
            if a is None:
                out.append(_finding("warning", f"Line {i}: amount is missing or unreadable.", "line_items"))
                continue
            amounts.append(a)
            if q is not None and u is not None and abs(q * u - a) > tolerance:
                out.append(_finding("error",
                    f"Line {i}: {q:g} x {u:.2f} = {q * u:.2f}, but the line says {a:.2f}.", "line_items"))
        if amounts and len(amounts) == len(items):
            net = subtotal if subtotal is not None else (total - tax if total is not None and tax is not None else None)
            if net is not None and abs(sum(amounts) - net) > tolerance:
                out.append(_finding("error",
                    f"The line items read add up to {sum(amounts):.2f}, but the subtotal is {net:.2f}. A line may have been missed or misread.", "line_items"))

    # 4. dates
    def as_date(v):
        try:
            return datetime.strptime(str(v), "%Y-%m-%d").date()
        except ValueError:
            return None
    inv_d, due_d = as_date(data.get("invoice_date")), as_date(data.get("due_date"))
    if data.get("invoice_date") and inv_d is None and not (flags or {}).get("invoice_date"):
        out.append(_finding("warning", "Invoice date is not in YYYY-MM-DD form.", "invoice_date"))
    if inv_d and inv_d > today:
        out.append(_finding("warning", "Invoice date is in the future.", "invoice_date"))
    if inv_d and due_d and due_d < inv_d:
        out.append(_finding("error", "Due date is before the invoice date.", "due_date"))

    # 5. duplicates
    vk, nk = vendor_key(data.get("vendor")), number_key(data.get("invoice_number"))
    for rec in prior_records:
        label = f"approved on {rec['approved_at'][:10]} (file {rec['filename']}, total {rec['total']})"
        if file_hash and rec.get("file_hash") == file_hash:
            out.append(_finding("error", f"This exact file was already {label}.")); break
        same_vendor = bool(vk) and rec["vendor_key"] == vk
        same_number = bool(nk) and rec["number_key"] == nk
        same_total = total is not None and rec["total"] is not None and abs(rec["total"] - total) < 0.005
        if same_vendor and same_number:
            out.append(_finding("error", f"Possible DUPLICATE: same vendor and invoice number already {label}.", "invoice_number")); break
        if same_number and same_total:
            out.append(_finding("warning", f"Same invoice number and total as an invoice already {label}, but the vendor name differs. Possible duplicate.", "invoice_number")); break
        if same_vendor and same_total and data.get("invoice_date") and rec["invoice_date"] == data.get("invoice_date"):
            out.append(_finding("warning", f"Same vendor, date and total as invoice {rec['invoice_number']} already {label}. It may be the same invoice with a new number.", "invoice_number")); break
    return out


def verdict(findings):
    """'block' (a problem), 'check' (needs a look) or 'ok'."""
    if any(f["level"] == "error" for f in findings):
        return "block"
    if findings:
        return "check"
    return "ok"
