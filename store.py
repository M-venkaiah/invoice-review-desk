"""Remembers invoices a clerk approved, so duplicates can be caught later.

SQLite file. On free hosting the disk may be wiped when the app restarts -
see README 'Known limits'. In production this would be the council's finance database.
"""
import os
import sqlite3
from datetime import datetime, timezone

from .checks import number_key, vendor_key

DEFAULT_PATH = os.getenv("INVOICE_DB", "data/invoices.db")


class InvoiceStore:
    def __init__(self, path=DEFAULT_PATH):
        if path != ":memory:":
            os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS approved (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            vendor TEXT, vendor_key TEXT, invoice_number TEXT, number_key TEXT,
            invoice_date TEXT, total REAL, currency TEXT, filename TEXT, file_hash TEXT,
            approved_at TEXT, override_reason TEXT)""")
        self.db.commit()

    def all(self):
        return [dict(r) for r in self.db.execute("SELECT * FROM approved ORDER BY id")]

    def add(self, data, filename, file_hash, override_reason=None):
        self.db.execute(
            "INSERT INTO approved (vendor, vendor_key, invoice_number, number_key, invoice_date, total, currency,"
            " filename, file_hash, approved_at, override_reason) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (data.get("vendor"), vendor_key(data.get("vendor")), data.get("invoice_number"),
             number_key(data.get("invoice_number")), data.get("invoice_date"), data.get("total"),
             data.get("currency"), filename, file_hash,
             datetime.now(timezone.utc).isoformat(timespec="seconds"), override_reason))
        self.db.commit()

    def clear(self):
        self.db.execute("DELETE FROM approved")
        self.db.commit()
