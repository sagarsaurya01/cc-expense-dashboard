"""
sync.py — PC engine for the Card Expense Dashboard (LIVE, Supabase).
=====================================================================
Watches the Supabase `uploads` table for status='pending', downloads each
statement from the `statements` bucket, parses + categorises it with the
proven per-bank parsers in the CC Statement Manager, applies the dashboard's
approved `rules`, inserts rows into `transactions`, and marks the upload done.

Run once:     python sync.py --once
Loop:         python sync.py              (every POLL_SECONDS)
Test a file:  python sync.py --file "C:\\path\\to\\Statement.pdf"   (parse only, no DB)

Config comes from engine/.env (SUPABASE_URL, SUPABASE_SERVICE_KEY, CCSM_DIR).
The service key stays on the PC and is never committed.
"""

import os, sys, re, json, time, datetime, importlib.util, pathlib, tempfile
import requests

HERE = pathlib.Path(__file__).parent.resolve()

# ── config ──────────────────────────────────────────────────────────────────
def load_env():
    env = {}
    f = HERE / ".env"
    if f.exists():
        for line in f.read_text("utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    # allow real env vars to override
    for k in ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "CCSM_DIR", "POLL_SECONDS"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    return env

ENV = load_env()
URL = ENV.get("SUPABASE_URL", "").rstrip("/")
KEY = ENV.get("SUPABASE_SERVICE_KEY", "")
CCSM_DIR = ENV.get("CCSM_DIR", "")
POLL = int(ENV.get("POLL_SECONDS", "120"))

H = {"apikey": KEY, "Authorization": "Bearer " + KEY}
HJSON = {**H, "Content-Type": "application/json"}

# ── import the proven parsers ───────────────────────────────────────────────
def load_parsers():
    path = pathlib.Path(CCSM_DIR) / "process_statements.py"
    spec = importlib.util.spec_from_file_location("cc_parsers", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["cc_parsers"] = mod
    spec.loader.exec_module(mod)
    return mod

P = None  # set in main

BANK_PARSER = {   # card-id prefix -> parser attr name
    "HDFC": "parse_hdfc", "AMEX": "parse_amex", "AXIS": "parse_axis",
    "ICICI": "parse_icici", "SBI": "parse_sbi", "RBL": "parse_rbl",
}

def parser_for(card_id):
    if not card_id:
        return None
    pref = card_id.split()[0].upper()
    name = BANK_PARSER.get(pref)
    return getattr(P, name) if name else None

# ── helpers ─────────────────────────────────────────────────────────────────
def merchant_key(m):
    t = re.sub(r"[^A-Z0-9 ]", " ", str(m or "").upper()).strip().split()
    first = t[0] if t else "(blank)"
    second = (" " + t[1]) if (len(t) > 1 and len(t[1]) > 2) else ""
    return first + second

def norm_date(s):
    s = str(s or "").strip()
    if not s:
        return None
    for f in ("%d/%m/%Y", "%d-%b-%Y", "%d/%m/%y", "%d-%b-%y", "%Y-%m-%d", "%d %B %Y", "%d %b %Y"):
        try:
            return datetime.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None

def month_label(d):
    return d.strftime("%b-%y") if d else None   # e.g. Apr-26

def num(x):
    try:
        return float(str(x).replace(",", "")) if str(x).strip() else 0.0
    except ValueError:
        return 0.0

def load_rules():
    r = requests.get(f"{URL}/rest/v1/rules?select=keyword,sub1", headers=H)
    r.raise_for_status()
    return {row["keyword"]: row["sub1"] for row in r.json() if row.get("keyword")}

# ── statement -> transaction rows ───────────────────────────────────────────
def statement_to_rows(file_path, file_name, rules):
    card = P.detect_card(file_name)
    if not card:
        raise ValueError(f"could not detect card from name '{file_name}'")
    fn = parser_for(card)
    if not fn:
        raise ValueError(f"no parser for card '{card}'")
    raw = fn(str(file_path))
    rows = []
    for t in raw:
        d = norm_date(t.get("txn_date"))
        desc = (t.get("description") or "").strip()
        sub1, sub2 = P.auto_categorise(desc)
        rk = merchant_key(desc)
        if rk in rules:                 # dashboard-approved category wins
            sub1 = rules[rk]
        rows.append({
            "card": card,
            "month": month_label(d),
            "txn_date": d.isoformat() if d else None,
            "merchant": desc,
            "db": num(t.get("debit")),
            "cr": num(t.get("credit")),
            "fees": 0,
            "sub1": sub1 or None,
            "sub2": sub2 or None,
        })
    return card, rows

# ── Supabase I/O ────────────────────────────────────────────────────────────
def fetch_pending():
    r = requests.get(f"{URL}/rest/v1/uploads?status=eq.pending&select=*&order=uploaded_at", headers=H)
    r.raise_for_status()
    return r.json()

def download(file_path):
    r = requests.get(f"{URL}/storage/v1/object/statements/{file_path}", headers=H)
    r.raise_for_status()
    return r.content

def insert_transactions(rows, upload_id):
    if not rows:
        return
    for r in rows:
        r["upload_id"] = upload_id
    resp = requests.post(f"{URL}/rest/v1/transactions", headers={**HJSON, "Prefer": "return=minimal"},
                         data=json.dumps(rows))
    resp.raise_for_status()

def upsert_tracker(card, months):
    body = [{"card": card, "month": m, "received": True} for m in sorted(months) if m]
    if not body:
        return
    requests.post(f"{URL}/rest/v1/statement_tracker",
                  headers={**HJSON, "Prefer": "resolution=merge-duplicates,return=minimal"},
                  params={"on_conflict": "card,month"}, data=json.dumps(body))

def mark_upload(upload_id, status, message, card=None):
    patch = {"status": status, "message": message,
             "parsed_at": datetime.datetime.now(datetime.timezone.utc).isoformat()}
    if card:
        patch["card"] = card
    requests.patch(f"{URL}/rest/v1/uploads?id=eq.{upload_id}",
                   headers={**HJSON, "Prefer": "return=minimal"}, data=json.dumps(patch))

# ── one upload ──────────────────────────────────────────────────────────────
def process_upload(u, rules):
    uid = u["id"]
    name = u.get("file_name") or u.get("file_path") or ""
    ext = pathlib.Path(name).suffix.lower()
    if ext != ".pdf":
        mark_upload(uid, "error", f"unsupported format {ext or '?'} — parse manually (engine handles PDF)")
        print(f"[skip] {name}: not a PDF")
        return
    data = download(u["file_path"])
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tf:
        tf.write(data)
        tmp = tf.name
    try:
        card, rows = statement_to_rows(tmp, name, rules)
        insert_transactions(rows, uid)
        upsert_tracker(card, {r["month"] for r in rows})
        mark_upload(uid, "parsed", f"{len(rows)} rows", card=card)
        print(f"[ok] {name} -> {card}: {len(rows)} rows")
    except Exception as e:
        mark_upload(uid, "error", str(e)[:300])
        print(f"[error] {name}: {e}")
    finally:
        try: os.unlink(tmp)
        except OSError: pass

def run_once():
    pending = fetch_pending()
    if not pending:
        print("[idle] no pending uploads")
        return
    rules = load_rules()
    for u in pending:
        process_upload(u, rules)

# ── entry ───────────────────────────────────────────────────────────────────
def main():
    global P
    if not URL or not KEY:
        sys.exit("Missing SUPABASE_URL / SUPABASE_SERVICE_KEY in engine/.env")
    P = load_parsers()

    if "--file" in sys.argv:                    # local parse test, no DB
        fp = sys.argv[sys.argv.index("--file") + 1]
        card, rows = statement_to_rows(fp, pathlib.Path(fp).name, {})
        print(f"card={card}  rows={len(rows)}")
        for r in rows[:8]:
            print("  ", r["txn_date"], r["card"], f"{r['db']:>10.2f}", r["sub1"], "|", r["merchant"][:40])
        return

    if "--once" in sys.argv:
        run_once(); return

    print(f"CC engine — live, polling every {POLL}s")
    while True:
        try:
            run_once()
        except Exception as e:
            print(f"[loop-error] {e}")
        time.sleep(POLL)

if __name__ == "__main__":
    main()
