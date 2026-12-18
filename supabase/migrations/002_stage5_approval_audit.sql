-- ReliefGrid Stage 5 Migration: Approval Hashes, Append-Only Audit Events, and Simulated Dispatches
-- Keeps 001_initial_schema.sql untouched.

alter table public.approvals
  add column if not exists run_id text,
  add column if not exists plan_hash text,
  add column if not exists risk_level text not null default 'high',
  add column if not exists revoked boolean not null default false,
  add column if not exists revoked_at timestamptz;

alter table public.approvals
  drop constraint if exists approvals_decision_check;

alter table public.approvals
  add constraint approvals_decision_check
  check (decision in ('Pending', 'Approved', 'Rejected', 'Changes Requested', 'Revoked', 'approve', 'reject', 'request_changes'));

create table if not exists public.audit_events (
  id uuid primary key default gen_random_uuid(),
  run_id text,
  event_type text not null,
  actor text not null,
  risk_level text not null check (risk_level in ('low', 'medium', 'high')),
  detail text not null default '',
  created_at timestamptz not null default now()
);

create table if not exists public.simulated_dispatches (
  id uuid primary key default gen_random_uuid(),
  run_id text not null,
  plan_hash text not null,
  orders jsonb not null default '[]'::jsonb,
  approved_by text not null,
  approved_at timestamptz not null,
  dispatched_at timestamptz not null default now()
);

create index if not exists idx_audit_events_run_time on public.audit_events(run_id, created_at desc);
create index if not exists idx_audit_events_risk on public.audit_events(risk_level, created_at desc);
create index if not exists idx_simulated_dispatches_run on public.simulated_dispatches(run_id);

alter table public.audit_events enable row level security;
alter table public.simulated_dispatches enable row level security;

create policy "Authenticated read audit_events" on public.audit_events for select to authenticated using (true);
create policy "Authenticated read simulated_dispatches" on public.simulated_dispatches for select to authenticated using (true);
