-- GovernedDesk, week 8 pilot: record what each capped model call produced and how long it took,
-- so the pilot report can count answers vs refusals and p50/p95 latency from the database.
-- outcome: "answered", "refused:<reason>" for /ask; the request status for /assist.
-- Still written only by the API (secret key); users have no access to model_usage (RLS checks 41-42).
alter table public.model_usage
  add column outcome    text check (outcome is null or char_length(outcome) <= 60),
  add column latency_ms integer check (latency_ms is null or latency_ms >= 0);
