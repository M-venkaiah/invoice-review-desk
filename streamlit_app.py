import hashlib
import os

import pandas as pd
import streamlit as st

from invoice_tool.checks import review_invoice, verdict
from invoice_tool.extractor import extract_invoice, parse_amount
from invoice_tool.reader import ReaderError, render_preview
from invoice_tool.store import InvoiceStore

st.set_page_config(page_title="Invoice Review Desk", page_icon="🧾", layout="wide")


@st.cache_resource
def get_store():
    return InvoiceStore()


@st.cache_data(show_spinner=False, max_entries=20)
def cached_extract(file_bytes, filename, use_ai):
    """Cached so that typing in a field does not re-run OCR or call the AI again."""
    try:
        return extract_invoice(file_bytes, filename, use_ai=use_ai)
    except ReaderError as exc:
        return {"error": str(exc)}


def show(v):
    if v is None:
        return ""
    return f"{v:.2f}" if isinstance(v, float) else str(v)


store = get_store()
ai_available = bool(os.getenv("OPENAI_API_KEY"))

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.header("How it works")
    st.write("1. Upload a PDF or image.")
    st.write("2. Look at the result at the top: green, amber or red.")
    st.write("3. Fix any wrong field. Checks re-run as you type.")
    st.write("4. Approve. Approved invoices are remembered, so a re-sent copy is caught.")
    st.divider()
    if ai_available:
        st.success("AI reading is ON. Invoice text is sent to the AI service.")
    else:
        st.info("AI reading is OFF (no API key). Using the basic rule-based reader. "
                "It only understands simple layouts.")
    records = store.all()
    st.metric("Approved invoices remembered", len(records))
    if records:
        with st.expander("Show them"):
            st.dataframe(pd.DataFrame(records)[["vendor", "invoice_number", "invoice_date", "total", "approved_at"]])
        if st.checkbox("I want to delete all remembered invoices (demo only)"):
            if st.button("Delete all"):
                store.clear()
                st.rerun()

st.title("Invoice Review Desk")
st.caption("Reads a supplier invoice and tells the clerk what looks safe and what needs a human look. "
           "It never pays anything.")

uploaded = st.file_uploader("Upload a supplier invoice", type=["pdf", "png", "jpg", "jpeg"])

if not uploaded:
    st.session_state.pop("just_approved", None)
    st.markdown("#### No file yet")
    st.write("Upload an invoice above. The `sample_invoices/` folder in the repository has 7 to try, "
             "including a total that does not add up, a re-sent duplicate, a credit note and a messy scan.")
    st.stop()

raw = uploaded.getvalue()
file_hash = hashlib.sha256(raw).hexdigest()

if st.session_state.get("just_approved") == file_hash:
    st.success("Approved and recorded. If this supplier sends the same invoice again, it will be flagged.")
    st.stop()

with st.spinner("Reading the invoice..."):
    result = cached_extract(raw, uploaded.name, ai_available)

if "error" in result:
    st.error(result["error"])
    st.stop()

data = result["data"]
verdict_box = st.container()
if result.get("ai_error"):
    st.warning(result["ai_error"])
st.caption(f"Read with: {result['method']} ({result['source']})")

form, document = st.columns([1.1, 1])
fid = file_hash[:10]

# ------------------------------------------------------------- fields
original = {f: show(data.get(f)) for f in
            ["vendor", "invoice_number", "invoice_date", "due_date", "currency", "subtotal", "tax", "total"]}
current, problems = {}, []


def text_field(label, key, container):
    current[key] = container.text_input(label, original[key], key=f"{key}_{fid}").strip()


def amount_field(label, key, container):
    typed = container.text_input(label, original[key], key=f"{key}_{fid}").strip()
    current[key] = typed
    value, problem = parse_amount(typed) if typed else (None, None)
    if problem:
        problems.append({"level": "error", "field": key, "message": f"{label}: {problem}"})
    return value


with form:
    st.subheader("Extracted fields")
    c1, c2 = st.columns(2)
    text_field("Vendor", "vendor", c1)
    text_field("Invoice number", "invoice_number", c1)
    text_field("Invoice date (YYYY-MM-DD)", "invoice_date", c1)
    text_field("Due date (YYYY-MM-DD)", "due_date", c1)
    text_field("Currency", "currency", c2)
    subtotal = amount_field("Subtotal", "subtotal", c2)
    tax = amount_field("Tax", "tax", c2)
    total = amount_field("Total", "total", c2)

    st.markdown("**Line items** (you can edit, add or delete rows)")
    cols = ["description", "quantity", "unit_price", "amount"]
    items_df = pd.DataFrame({
        "description": pd.Series([i.get("description") for i in data.get("line_items", [])], dtype="object"),
        "quantity": pd.Series([i.get("quantity") for i in data.get("line_items", [])], dtype="float"),
        "unit_price": pd.Series([i.get("unit_price") for i in data.get("line_items", [])], dtype="float"),
        "amount": pd.Series([i.get("amount") for i in data.get("line_items", [])], dtype="float"),
    })
    edited_df = st.data_editor(items_df, num_rows="dynamic", key=f"items_{fid}", hide_index=True)

items = []
for row in edited_df.to_dict("records"):
    if all(pd.isna(v) or v == "" for v in row.values()):
        continue
    items.append({"description": "" if pd.isna(row["description"]) else str(row["description"]),
                  **{k: (None if pd.isna(row[k]) else float(row[k])) for k in cols[1:]}})

edited = {
    "vendor": current["vendor"], "invoice_number": current["invoice_number"],
    "invoice_date": current["invoice_date"], "due_date": current["due_date"],
    "currency": current["currency"].upper(), "subtotal": subtotal, "tax": tax, "total": total,
    "line_items": items,
}

# A warning about a field only stays while the clerk has not changed that field.
still_unchanged = lambda f: current.get(f) == original.get(f)
live_flags = {f: m for f, m in result["flags"].items() if still_unchanged(f)}
live_info = {f: m for f, m in result.get("info", {}).items() if still_unchanged(f)}

findings = review_invoice(edited, store.all(), live_flags, result["doc_flags"], file_hash) + problems
state = verdict(findings)

# ---------------------------------------------------------- verdict (top)
with verdict_box:
    errors = sum(f["level"] == "error" for f in findings)
    if state == "block":
        st.error(f"### 🔴 DO NOT APPROVE YET\n{errors} problem(s) need a human decision. See below.")
    elif state == "check":
        st.warning(f"### 🟠 NEEDS A HUMAN LOOK\n{len(findings)} thing(s) to check against the original.")
    else:
        st.success("### 🟢 NO PROBLEMS FOUND\nAll checks passed. A clerk should still glance at the original before approving.")

# ------------------------------------------------------- findings + preview
with form:
    if findings:
        st.subheader("What to check")
        for f in findings:
            tag = f"**{f['field'].replace('_', ' ').title()}:** " if f["field"] else ""
            (st.error if f["level"] == "error" else st.warning)(tag + f["message"])
    for field, messages in live_info.items():
        for m in messages:
            st.info(f"{field.replace('_', ' ').title()}: {m}")

with document:
    st.subheader("Original document")
    preview = render_preview(raw, uploaded.name)
    if preview:
        st.image(preview)
    with st.expander("Text the reader saw"):
        st.code(result["text"][:4000] or "No readable text found.")

# ----------------------------------------------------------------- approve
with form:
    st.subheader("Decision")
    reason = ""
    if state != "ok":
        reason = st.text_area("Reason for approving despite the warnings (required)", key=f"reason_{fid}")
    label = "Approve and record" if state == "ok" else "Approve anyway and record"
    if st.button(label, type="primary", disabled=(state != "ok" and not reason.strip())):
        if not (edited["vendor"] and edited["invoice_number"]):
            st.error("Vendor and invoice number are needed to record this invoice.")
        else:
            store.add(edited, uploaded.name, file_hash, reason.strip() or None)
            st.session_state["just_approved"] = file_hash
            st.rerun()
