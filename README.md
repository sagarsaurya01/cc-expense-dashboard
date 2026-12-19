# Card Expense Dashboard

Upload credit-card statements → the engine sorts every transaction → you get the
worksheet in the standard `CC_Mastersheet` format, plus spend views on a dashboard.

Built **locally first** (this folder in Downloads). GitHub Pages deploy comes later.

## Status — Phase 1 (local)
- [x] Dashboard UI — tiles, spend by card / month / category / person, transaction table, filters
- [x] Upload page — drag-drop queue (local)
- [x] Supabase schema (`supabase/schema.sql`) — ready for when we go online
- [x] PC engine bridge scaffold (`engine/sync.py`) — reuses the existing CC Statement Manager logic
- [ ] Wire the engine to the real parser/sorter
- [ ] Connect Supabase (storage + tables)
- [ ] Push to GitHub Pages

## Run it locally
The dashboard reads `data/transactions.json`, so it needs a tiny web server
(opening the file directly is blocked by the browser for `fetch`).

```
cd "cc-expense-dashboard"
python -m http.server 8080
```
Then open http://localhost:8080

Current demo data = 408 real rows pulled from your existing `CC_Mastersheet.xlsx`.

## How it will work (Option B)
```
Browser upload ─► Supabase Storage ─► PC engine (CC Statement Manager)
      parses & sorts ─► Supabase tables + CC_Mastersheet.xlsx
          ─► GitHub Pages dashboard reads ─► views + download
```
- **GitHub Pages** — the dashboard UI (static)
- **Supabase** — storage + database (the glue)
- **Your PC** — the engine that does the parsing/sorting

## Folder layout
```
cc-expense-dashboard/
├── index.html          dashboard
├── upload.html         upload page
├── css/styles.css
├── js/
│   ├── data.js         loads transactions (json now, Supabase later)
│   └── views.js        tiles, charts, table, filters
├── data/
│   └── transactions.json   408 real rows from CC_Mastersheet
├── engine/sync.py      PC bridge to the sorting logic (scaffold)
└── supabase/schema.sql tables + buckets + RLS
```
