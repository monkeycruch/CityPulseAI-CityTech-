-- Apply only to a separate Supabase test project after review.
create table if not exists public.citypulse_311_staging (
 unique_key text primary key, created_date timestamp not null, closed_date timestamp,
 complaint_type text not null, descriptor text, borough text not null,
 latitude double precision, longitude double precision, source_status text,
 source text not null check (source = '311'), days_to_311_closure double precision,
 severity double precision check (severity between 1 and 5),
 weather double precision check (weather between 1 and 1.5),
 impact double precision check (impact between 0 and 3),
 complaints double precision check (complaints between 0 and 2),
 accessibility double precision check (accessibility between 0 and 2),
 priority_score double precision check (priority_score between 1 and 14.5),
 priority_tier text check (priority_tier in ('Low','Medium','High','Critical')),
 scoring_version text not null, feature_version text not null, calibration_id text not null
);
alter table public.citypulse_311_staging enable row level security;
-- No public read/write policy. Use a server-only key in a test project.
