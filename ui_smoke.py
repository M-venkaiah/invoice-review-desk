"""Drives the real Streamlit app headlessly (no browser). Run: python tests/ui_smoke.py"""
import glob
import os
import sys
import tempfile

os.environ["INVOICE_DB"] = os.path.join(tempfile.mkdtemp(), "t.db")
os.environ.pop("OPENAI_API_KEY", None)
sys.path.insert(0, ".")
from streamlit.testing.v1 import AppTest

SCRIPT = '''
import streamlit as st
class Fake:
    def __init__(self, path):
        self.name = path.split("/")[-1]
        self._b = open(path, "rb").read()
    def getvalue(self):
        return self._b
st.file_uploader = lambda *a, **k: Fake("%s")
exec(open("streamlit_app.py").read())
'''


def run(path):
    return AppTest.from_string(SCRIPT % path, default_timeout=90).run()


def banner(at):
    texts = [m.value for m in at.error] + [m.value for m in at.warning] + [m.value for m in at.success]
    for t in texts:
        if t.startswith("###"):
            return t.split("\n")[0]
    return "(no banner)"


for path in sorted(glob.glob("sample_invoices/*")):
    at = run(path)
    print(f"{os.path.basename(path):28} exceptions={len(at.exception)}  {banner(at)}")

# approve 01, then 04 (the re-sent reminder) must be blocked as a duplicate
at = run("sample_invoices/01_clean_invoice.pdf")
at.button[0].click().run()
print("after approve 01:", [m.value for m in at.success][:1])
at = run("sample_invoices/04_duplicate_reminder.pdf")
print("04 after 01 approved:", banner(at))
print([m.value for m in at.error if "DUPLICATE" in m.value])
at = run("sample_invoices/01_clean_invoice.pdf")
print("01 again (same file):", [m.value for m in at.success][:1] or banner(at))
