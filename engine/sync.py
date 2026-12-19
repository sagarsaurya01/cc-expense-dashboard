"""
sync.py  —  PC engine bridge for the Card Expense Dashboard (Phase 1 scaffold)
==============================================================================
This is the glue that connects the existing CC Statement Manager sorting logic
to Supabase. It is a SCAFFOLD: the parse/sort calls point at the existing
scripts; the Supabase calls are stubbed until we wire the project keys.

Loop (runs on the PC, e.g. every 2 minutes via Task Scheduler):
  1. Find uploads with status = 'pending'  (Supabase or, for now, a local inbox)
  2. For each: download the file, run the existing parser + sorter
  3. Insert the sorted rows into `transactions`
  4. Update `statement_tracker` (received + balance-chain)
  5. Rebuild CC_Mastersheet.xlsx -> upload to the 'workbooks' bucket
  6. Mark the upload 'parsed'

Reuses (no rewrite):
  ../../Sagars Apps Development/Systems-Agents-Automation/CC Statement Manager/
      process_statements.py   -> read a statement into rows
      build_mastersheet.py    -> build the workbook in the standard format
"""

import os, json, time, pathlib

# --- config (fill when we go live) ---
SUPABASE_URL = os.environ.get("SUPABASE_URL", "")
SUPABASE_KEY = os.environ.get("SUPABASE_SERVICE_KEY", "")   # service key stays on the PC only
POLL_SECONDS = 120

LOCAL_INBOX  = pathlib.Path(__file__).parent.parent / "data" / "inbox"
LOCAL_OUT    = pathlib.Path(__file__).parent.parent / "data" / "transactions.json"


def fetch_pending():
    """Phase 1 local mode: read any files dropped in data/inbox/.
       Live mode: SELECT * FROM uploads WHERE status='pending'."""
    if not SUPABASE_URL:
        LOCAL_INBOX.mkdir(parents=True, exist_ok=True)
        return [p for p in LOCAL_INBOX.iterdir() if p.is_file()]
    raise NotImplementedError("wire supabase-py select here")


def parse_and_sort(file_path):
    """Call the existing CC Statement Manager logic.
       Returns a list of transaction dicts in the standard shape."""
    # from process_statements import parse_statement
    # from build_mastersheet import classify_row
    # rows = parse_statement(file_path); return [classify_row(r) for r in rows]
    raise NotImplementedError("import the existing CC Statement Manager functions here")


def push_rows(rows):
    """Phase 1 local mode: append to transactions.json (what the dashboard reads).
       Live mode: INSERT into transactions + update statement_tracker + upload workbook."""
    if not SUPABASE_URL:
        existing = json.loads(LOCAL_OUT.read_text("utf-8")) if LOCAL_OUT.exists() else []
        existing.extend(rows)
        LOCAL_OUT.write_text(json.dumps(existing, ensure_ascii=False, indent=0), "utf-8")
        return
    raise NotImplementedError("wire supabase-py insert here")


def run_once():
    for f in fetch_pending():
        try:
            rows = parse_and_sort(f)
            push_rows(rows)
            print(f"[ok] parsed {getattr(f,'name',f)} -> {len(rows)} rows")
        except NotImplementedError as e:
            print(f"[scaffold] {e}")
        except Exception as e:
            print(f"[error] {f}: {e}")


if __name__ == "__main__":
    print("CC dashboard sync — local mode" if not SUPABASE_URL else "CC dashboard sync — live")
    while True:
        run_once()
        time.sleep(POLL_SECONDS)
