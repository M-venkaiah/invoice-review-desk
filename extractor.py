"""Turns invoice text into structured fields.

Two ways to do it:
  1. AI extraction (needs OPENAI_API_KEY) - handles many layouts.
  2. Rule-based fallback - works with no key, but only on simple layouts.

Either way, we never trust a value silently. Every extractor returns:
  data       - the fields
  flags      - {field: [reasons the value is doubtful]}
  doc_flags  - [{"level": ..., "message": ...}] about the whole document
"""
import json
import os
import re
from datetime import datetime

from .reader import read_document

FIELDS = ["vendor", "invoice_number", "invoice_date", "due_date",
          "currency", "subtotal", "tax", "total"]

# A money-looking token. It allows the letters O/o/l/I because OCR often
# reads 0 and 1 as letters - we want to catch those, not skip them.
AMOUNT = r"[-(]?\s?[$£€₹]?\s?-?[0-9OolI][0-9OolI,]*(?:\.[0-9OolI]{1,2})?\)?"


# ---------------------------------------------------------------- parsing --
def parse_amount(raw):
    """Return (number or None, problem or None). Never guesses."""
    if raw is None:
        return None, None
    if isinstance(raw, bool):
        return None, "not a valid amount"
    if isinstance(raw, (int, float)):
        return float(raw), None
    s = str(raw).strip()
    if not s:
        return None, None
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative, s = True, s[1:-1]
    if s.startswith("-"):
        negative, s = True, s[1:]
    for sym in "$£€₹ ":
        s = s.replace(sym, "")
    if re.fullmatch(r"\d{1,3}(\.\d{3})+,\d{2}", s):
        return None, f"'{raw}' looks like European number format (1.234,56) - check it"
    s = s.replace(",", "")
    if re.fullmatch(r"\d+(\.\d{1,2})?", s):
        value = float(s)
        return (-value if negative else value), None
    if re.search(r"\d", s) and re.fullmatch(r"[0-9OolI.]+", s):
        return None, f"'{raw}' has a letter where a digit should be (OCR error?)"
    return None, f"'{raw}' is not a valid amount"


def parse_date(raw):
    """Return (value, problem). value is ISO (YYYY-MM-DD) only when we are sure."""
    if raw is None or not str(raw).strip():
        return None, None
    s = str(raw).strip()
    if re.search(r"\bor\b", s, re.I):
        return s, "two different dates are written here - pick the right one"
    for fmt in ("%Y-%m-%d", "%d %B %Y", "%d %b %Y", "%B %d, %Y", "%b %d, %Y",
                "%d-%b-%Y", "%d-%B-%Y", "%d %b, %Y"):
        try:
            return datetime.strptime(s, fmt).strftime("%Y-%m-%d"), None
        except ValueError:
            pass
    m = re.fullmatch(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2}|\d{4})", s)
    if m:
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        if a > 12 and b <= 12:
            day, month = a, b
        elif b > 12 and a <= 12:
            day, month = b, a
        elif a == b:
            day, month = a, b
        else:
            return s, "day and month could be either way round (e.g. 03/04) - check the original"
        try:
            return datetime(y, month, day).strftime("%Y-%m-%d"), None
        except ValueError:
            return s, "this is not a real calendar date"
    return s, "could not read this as a date"


# ------------------------------------------------------------ rule-based --
def _rest_of_line(text, label_re, lookahead="", lookbehind=""):
    """Yield the text after each occurrence of a label."""
    pat = re.compile(rf"{lookbehind}(?<![\w-])(?:{label_re}){lookahead}[ \t]*:?[ \t]*([^\n]*)", re.I)
    for m in pat.finditer(text):
        yield m.group(1)


def _first_amount(rest):
    rest = re.sub(r"\d+(?:\.\d+)?\s*%", " ", rest)            # drop "20%"
    rest = re.sub(r"\([^)]*[a-zA-Z][^)]*\)", " ", rest)         # drop "(3 items)"
    for token in re.findall(AMOUNT, rest):
        token = token.strip()
        if not re.search(r"\d", token):
            continue
        has_decimals = re.search(r"\.[0-9OolI]{1,2}\)?$", token)
        has_symbol = re.search(r"[$£€₹]", token)
        if has_decimals or has_symbol:   # avoids picking up IDs like "VAT 123456"
            return token
    return None


def _amounts(text, label_re, lookahead="", lookbehind=""):
    """All (value, problem, raw) found after a label."""
    found = []
    for rest in _rest_of_line(text, label_re, lookahead, lookbehind):
        token = _first_amount(rest)
        if token:
            value, problem = parse_amount(token)
            found.append((value, problem, token))
    return found


def _trim_junk(value):
    """OCR often adds stray punctuation at the end of a line."""
    return re.sub(r"[\s:;|_\-.,'\u2018\u2019\"~]+$", "", value)


def _add_flag(flags, field, message):
    flags.setdefault(field, [])
    if message not in flags[field]:
        flags[field].append(message)


TOTAL_LABELS = [
    (r"grand\s*total", ""),
    (r"total\s*(?:amount\s*)?(?:due|payable)", ""),
    (r"(?:amount|balance)\s*(?:due|payable)", ""),
    (r"total", r"(?!\s*(?:vat|tax|gst|excl|before|items?|qty|quantity))"),
]
EXCLUDED_TAX_PREFIX = "".join(f"(?<!{w} )" for w in
                              ("excl.", "excl", "incl.", "incl", "excluding", "including", "ex", "inc"))


def _pick_amount(text, label_re, lookahead, lookbehind, field, flags):
    """First usable amount for a label, with flags for problems."""
    results = _amounts(text, label_re, lookahead, lookbehind)
    for value, problem, token in results:
        if problem:
            _add_flag(flags, field, problem)
    good = [r for r in results if r[0] is not None]
    return good[0][0] if good else None


def _guess_vendor(text):
    for line in text.splitlines()[:8]:
        line = re.split(r"\s{3,}", line.strip())[0].strip()
        if not (3 <= len(line) <= 60):
            continue
        if re.fullmatch(r"(tax\s+)?(invoice|credit note|statement|reminder)\W*", line, re.I):
            continue
        letters = sum(c.isalpha() for c in line)
        if letters >= 3 and letters / len(line) > 0.6:
            return line
    return None


def _extract_line_items(text):
    skip = re.compile(r"^\s*(sub[\s\-]?total|total|grand|tax|vat|gst|amount|balance|net)\b", re.I)
    a = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*[x×]\s*(.+?)\s+[$£€₹]?\s?([\d,]+\.\d{2})\s*(?:=|\s)\s*[$£€₹]?\s?([\d,]+\.\d{2})\s*$")
    b = re.compile(r"^\s*(.+?)\s+(\d+(?:\.\d+)?)\s+[$£€₹]?\s?([\d,]+\.\d{2})\s+[$£€₹]?\s?([\d,]+\.\d{2})\s*$")
    num = lambda s: float(s.replace(",", ""))
    items = []
    for line in text.splitlines():
        line = re.sub(r"\s{3,}", "  ", line)
        if skip.match(line):
            continue
        m = a.match(line)
        if m:
            items.append({"description": m.group(2).strip(), "quantity": num(m.group(1)),
                          "unit_price": num(m.group(3)), "amount": num(m.group(4))})
            continue
        m = b.match(line)
        if m and re.search(r"[A-Za-z]", m.group(1)):
            items.append({"description": m.group(1).strip(), "quantity": num(m.group(2)),
                          "unit_price": num(m.group(3)), "amount": num(m.group(4))})
    return items


def document_flags(text):
    """Warnings about the whole document, whichever reader was used."""
    out = []
    if re.search(r"credit\s*note", text, re.I):
        out.append({"level": "error", "message": "This looks like a CREDIT NOTE, not an invoice. It reduces what the council owes - do not pay it."})
    m = re.search(r"\b(duplicate\s+(?:invoice|copy)|copy\s+invoice|invoice\s+copy|reminder|overdue|final\s+notice|(?:2nd|second)\s+notice)\b", text, re.I)
    if m:
        out.append({"level": "warning", "message": f"The document says '{m.group(1).upper()}'. It may be a re-send of an invoice that was already paid."})
    return out


def rule_extract(text):
    flags, info = {}, {}

    # vendor
    vendor = None
    for rest in _rest_of_line(text, r"vendor|supplier|sold\s*by|bill\s*from|issued\s*by|from"):
        rest = re.split(r"\s{3,}", rest.strip())[0].strip()
        if rest and re.search(r"[A-Za-z]{3}", rest):
            vendor = rest
            break
    if not vendor:
        vendor = _guess_vendor(text)
        if vendor:
            _add_flag(info, "vendor", "No 'Vendor' label on the page, so this is the first line (the letterhead). Check it against the document.")

    # invoice number
    invoice_number = None
    num_label = (r"invoice\s*(?:no\.?|number|num\.?|#|ref(?:erence)?\.?)|inv\.?\s*(?:no\.?|number|#)"
                 r"|reference\s*(?:no\.?|number)|credit\s*note\s*(?:no\.?|number|#)")
    for rest in _rest_of_line(text, num_label):
        value = re.split(r"\s{3,}", rest.strip())[0]
        value = re.split(r"\s+(?=(?:date|due|po|p\.o\.|vat|total|page|tel)\b)", value, flags=re.I)[0].strip()
        value = _trim_junk(value)
        if re.search(r"\d", value):
            invoice_number = value
            break
    if invoice_number and re.search(r"[?]", invoice_number):
        _add_flag(flags, "invoice_number", "Contains '?' - the scan was unclear, check the original.")

    # dates
    def date_field(field, label_re, lookbehind=""):
        for rest in _rest_of_line(text, label_re, lookbehind=lookbehind):
            raw = _trim_junk(re.split(r"\s{3,}", rest.strip())[0].strip())
            if raw:
                value, problem = parse_date(raw)
                if problem:
                    _add_flag(flags, field, problem)
                return value
        return None

    invoice_date = date_field("invoice_date", r"invoice\s*date|date\s*of\s*(?:issue|invoice)|issue\s*date|date\s*issued|issued|tax\s*point")
    if not invoice_date:
        invoice_date = date_field("invoice_date", r"date", lookbehind="(?<!due )(?<!payment )(?<!due\t)")
    due_date = date_field("due_date", r"due\s*date|date\s*due|payment\s*due(?:\s*date)?|pay\s*by")

    # money
    totals_seen = []
    total = None
    for label_re, lookahead in TOTAL_LABELS:
        for value, problem, token in _amounts(text, label_re, lookahead):
            if problem:
                _add_flag(flags, "total", problem)
            elif value is not None:
                totals_seen.append(value)
                if total is None:
                    total = value
    if len(set(totals_seen)) > 1:
        _add_flag(flags, "total", "More than one different total on the page (" +
                  ", ".join(f"{v:.2f}" for v in dict.fromkeys(totals_seen)) + ") - check which is right.")

    subtotal = _pick_amount(text, r"sub[\s\-]?total|net\s*(?:total|amount)", "", "", "subtotal", flags)

    tax_results = _amounts(text, r"vat|gst|sales\s*tax|tax",
                           lookahead=r"(?!\s*(?:id|reg|no\b|number|invoice|#))", lookbehind=EXCLUDED_TAX_PREFIX)
    for value, problem, token in tax_results:
        if problem:
            _add_flag(flags, "tax", problem)
    tax_values = [v for v, p, t in tax_results if v is not None]
    tax = None
    if len(set(tax_values)) == 1:
        tax = tax_values[0]
    elif len(set(tax_values)) > 1:
        _add_flag(flags, "tax", "Several different tax lines (" + ", ".join(f"{v:.2f}" for v in dict.fromkeys(tax_values)) +
                  ") - enter the correct total tax yourself.")

    # currency
    symbols = {CUR for sym, CUR in {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}.items() if sym in text}
    codes = set(re.findall(r"\b(USD|GBP|EUR|INR|CAD|AUD)\b", text))
    currencies = symbols | codes
    currency = next(iter(currencies)) if len(currencies) == 1 else None
    if len(currencies) > 1:
        _add_flag(flags, "currency", "More than one currency appears on the document: " + ", ".join(sorted(currencies)))

    data = {"vendor": vendor, "invoice_number": invoice_number, "invoice_date": invoice_date,
            "due_date": due_date, "currency": currency, "subtotal": subtotal, "tax": tax,
            "total": total, "line_items": _extract_line_items(text)}
    return {"data": data, "flags": flags, "doc_flags": document_flags(text), "info": info}


# -------------------------------------------------------------------- AI --
AI_PROMPT = """Extract invoice data from the text below. Return ONLY valid JSON with these keys:
vendor, invoice_number, invoice_date, due_date, currency, subtotal, tax, total, line_items.
line_items is an array of objects with description, quantity, unit_price, amount.
Rules: copy values exactly as written. Use null if a value is not clearly present. Do NOT guess or calculate.
Dates exactly as written on the invoice. Amounts as plain numbers.
Invoice text:
"""


def normalise_ai_data(raw):
    """Clean whatever the AI returned. Never crash on odd output."""
    flags = {}
    if not isinstance(raw, dict):
        raise ValueError("AI did not return a JSON object")
    data = {}
    for f in ("vendor", "invoice_number", "currency"):
        v = raw.get(f)
        data[f] = str(v).strip() if v not in (None, "") else None
    for f in ("invoice_date", "due_date"):
        value, problem = parse_date(raw.get(f))
        data[f] = value
        if problem:
            _add_flag(flags, f, problem)
    for f in ("subtotal", "tax", "total"):
        value, problem = parse_amount(raw.get(f))
        data[f] = value
        if problem:
            _add_flag(flags, f, problem)
    items = []
    for it in raw.get("line_items") or []:
        if not isinstance(it, dict):
            continue
        row = {"description": str(it.get("description") or "").strip()}
        for k in ("quantity", "unit_price", "amount"):
            row[k], _ = parse_amount(it.get(k))
        items.append(row)
    data["line_items"] = items
    return data, flags


def ai_extract(text):
    """Return (result or None, error message or None)."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        return None, None
    try:
        import requests
        response = requests.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": os.getenv("OPENAI_MODEL", "gpt-4o-mini"),
                  "messages": [{"role": "user", "content": AI_PROMPT + text[:12000]}],
                  "response_format": {"type": "json_object"}, "temperature": 0},
            timeout=60)
        response.raise_for_status()
        raw = json.loads(response.json()["choices"][0]["message"]["content"])
        data, flags = normalise_ai_data(raw)
        return {"data": data, "flags": flags, "doc_flags": [], "info": {}}, None
    except Exception as exc:
        return None, f"AI extraction failed ({type(exc).__name__}). Used the basic rule-based reader instead."


# ------------------------------------------------------------ safeguards --
def grounding_flags(data, text):
    """Check that key values really appear in the document text.

    This catches an AI model inventing a value that is not on the page.
    """
    flags = {}
    squashed = re.sub(r"[\s,]", "", text).lower()
    number = data.get("invoice_number")
    if number and re.sub(r"\s", "", str(number)).lower() not in squashed:
        _add_flag(flags, "invoice_number", "This invoice number was not found in the document text - check the original.")
    vendor = data.get("vendor")
    if vendor and str(vendor).split()[0].lower() not in text.lower():
        _add_flag(flags, "vendor", "This vendor name was not found in the document text - check the original.")
    for f in ("subtotal", "tax", "total"):
        v = data.get(f)
        if isinstance(v, (int, float)) and f"{abs(v):.2f}" not in squashed:
            _add_flag(flags, f, f"The amount {abs(v):.2f} was not found in the document text - check the original.")
    return flags


def merge_flags(*flag_dicts):
    out = {}
    for d in flag_dicts:
        for field, messages in d.items():
            for m in messages:
                _add_flag(out, field, m)
    return out


def extract_invoice(file_bytes, filename, use_ai=True):
    text, source = read_document(file_bytes, filename)
    if not text.strip():
        from .reader import ReaderError
        raise ReaderError("No readable text found. Try a clearer scan or a text-based PDF.")
    result, ai_error = (ai_extract(text) if use_ai else (None, None))
    method = "AI extraction" if result else "Rule-based reader"
    if not result:
        result = rule_extract(text)
    flags = merge_flags(result["flags"], grounding_flags(result["data"], text))
    return {"data": result["data"], "flags": flags, "info": result.get("info", {}), "doc_flags": document_flags(text),
            "method": method, "source": source, "ai_error": ai_error, "text": text}
