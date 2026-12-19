-- Card Expense Dashboard — Supabase schema (Phase 1)
-- Run this in the Supabase SQL editor when we move off local.

-- ============ TABLES ============

create table if not exists card_master (
  id          bigint generated always as identity primary key,
  card        text not null unique,      -- "HDFC 5449"
  name        text,                      -- "HDFC Infinia"
  bank        text,
  owner       text,                      -- Ajay / Mridula / Anjali / ...
  status      text default 'Active',
  created_at  timestamptz default now()
);

create table if not exists uploads (
  id          bigint generated always as identity primary key,
  file_path   text not null,             -- path in the 'statements' bucket
  file_name   text,
  card        text,
  month       text,                      -- "Apr-26"
  status      text default 'pending',    -- pending | parsed | error
  message     text,
  uploaded_at timestamptz default now(),
  parsed_at   timestamptz
);

create table if not exists transactions (
  id           bigint generated always as identity primary key,
  upload_id    bigint references uploads(id) on delete cascade,
  card         text not null,
  month        text,
  txn_date     date,
  merchant     text,
  db           numeric default 0,        -- debit
  cr           numeric default 0,        -- credit
  fees         numeric default 0,        -- annual card fees
  cost_centre  text,
  sub1         text,                     -- Sub Category 1
  sub2         text,                     -- Sub Category 2
  person       text,                     -- Name of Person
  proposed_ledger text,
  emi_flag     boolean default false,
  created_at   timestamptz default now()
);

create table if not exists statement_tracker (
  id          bigint generated always as identity primary key,
  card        text not null,
  month       text not null,
  received    boolean default false,
  opening     numeric,
  closing     numeric,
  chain_ok    boolean,                   -- opening = prev closing?
  note        text,
  unique(card, month)
);

create table if not exists rules (
  id          bigint generated always as identity primary key,
  keyword     text not null,             -- matched in merchant text
  sub1        text,
  sub2        text,
  ledger      text,
  person      text,
  created_at  timestamptz default now()
);

-- ============ STORAGE BUCKETS (create in dashboard or via API) ============
-- statements  : raw uploaded files
-- workbooks   : generated CC_Mastersheet.xlsx

-- ============ RLS ============
-- Shared workspace (internal use): enable RLS, allow authenticated full access.
alter table card_master       enable row level security;
alter table uploads           enable row level security;
alter table transactions      enable row level security;
alter table statement_tracker enable row level security;
alter table rules             enable row level security;

create policy "auth all" on card_master       for all to authenticated using (true) with check (true);
create policy "auth all" on uploads            for all to authenticated using (true) with check (true);
create policy "auth all" on transactions       for all to authenticated using (true) with check (true);
create policy "auth all" on statement_tracker  for all to authenticated using (true) with check (true);
create policy "auth all" on rules              for all to authenticated using (true) with check (true);
