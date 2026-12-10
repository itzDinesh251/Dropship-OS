-- TrendScout discovery history (run this ONCE in the Supabase Dashboard → SQL editor).
-- Server-side access only (service-role key) — like the existing review_queue table.

create table if not exists discovery_runs (
    id               text primary key,
    finished_at      text not null,
    mode             text not null,              -- 'test' | 'live'
    feed_mode        text not null,              -- 'demo' | 'live'
    status           text not null,              -- 'ok' | 'ok_empty' | 'failed'
    limit_per_source integer,
    candidate_count  integer default 0,
    sources          jsonb default '[]'::jsonb,  -- per-source stats + rejection_reasons
    created_at       timestamptz default now()
);

create table if not exists discovery_candidates (
    id              bigserial primary key,
    run_id          text not null references discovery_runs (id) on delete cascade,
    candidate_id    text,
    source_key      text,
    source_platform text,
    title           text,
    product_name    text,                        -- nullable on purpose
    post_url        text,
    product_url     text,
    thumbnail_url   text,                        -- URL string only; NEVER image bytes
    platforms       jsonb default '[]'::jsonb,
    engagement      jsonb default '{}'::jsonb,
    score_total     double precision default 0,
    score_breakdown jsonb default '{}'::jsonb,
    created_at      timestamptz default now()
);

create index if not exists idx_disc_candidates_run on discovery_candidates (run_id);
create index if not exists idx_disc_candidates_source on discovery_candidates (source_key);
