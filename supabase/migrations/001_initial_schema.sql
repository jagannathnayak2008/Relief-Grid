-- ReliefGrid Initial Supabase PostgreSQL Schema
-- Simulated Disaster Intelligence & Resource Allocation Platform
-- Run via Supabase SQL Editor or `supabase db push`

create extension if not exists "pgcrypto";

-- 1. scenarios
create table if not exists public.scenarios (
  id text primary key,
  title text not null,
  basin_name text not null,
  simulation_notice text not null default 'Illustrative simulation values, not real disaster data',
  is_simulated boolean not null default true,
  map_center jsonb not null,
  map_zoom integer not null default 12,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 2. zones
create table if not exists public.zones (
  id text not null,
  scenario_id text not null references public.scenarios(id) on delete cascade,
  name text not null,
  short_name text not null,
  lat double precision not null,
  lng double precision not null,
  population integer not null check (population >= 0),
  severity text not null check (severity in ('Critical', 'High', 'Medium', 'Low')),
  severity_score integer not null check (severity_score between 0 and 100),
  vulnerability text not null,
  vulnerability_score integer not null check (vulnerability_score between 0 and 100),
  access_score integer not null check (access_score between 0 and 100),
  radius integer not null check (radius > 0),
  water_depth_m double precision not null check (water_depth_m >= 0),
  notes text not null default '',
  created_at timestamptz not null default now(),
  primary key (scenario_id, id)
);

-- 3. warehouses
create table if not exists public.warehouses (
  id text not null,
  scenario_id text not null references public.scenarios(id) on delete cascade,
  name text not null,
  location text not null,
  lat double precision not null,
  lng double precision not null,
  active boolean not null default true,
  water_stock integer not null check (water_stock >= 0),
  food_stock integer not null check (food_stock >= 0),
  medical_stock integer not null check (medical_stock >= 0),
  created_at timestamptz not null default now(),
  primary key (scenario_id, id)
);

-- 4. roads
create table if not exists public.roads (
  id text not null,
  scenario_id text not null references public.scenarios(id) on delete cascade,
  from_node text not null,
  to_node text not null,
  label text not null,
  open boolean not null default true,
  distance_km double precision not null check (distance_km > 0),
  created_at timestamptz not null default now(),
  primary key (scenario_id, id)
);

-- 5. plans
create table if not exists public.plans (
  id uuid primary key default gen_random_uuid(),
  scenario_id text not null references public.scenarios(id) on delete cascade,
  name text not null,
  parent_plan_id uuid references public.plans(id) on delete set null,
  total_water_allocated integer not null default 0 check (total_water_allocated >= 0),
  total_food_allocated integer not null default 0 check (total_food_allocated >= 0),
  total_medical_allocated integer not null default 0 check (total_medical_allocated >= 0),
  total_unmet_demand integer not null default 0 check (total_unmet_demand >= 0),
  metrics jsonb not null default '{}'::jsonb,
  fairness_summary jsonb not null default '{}'::jsonb,
  verification_summary jsonb not null default '{}'::jsonb,
  ai_used boolean not null default false,
  fallback_used boolean not null default false,
  created_at timestamptz not null default now()
);

-- 6. agent_runs
create table if not exists public.agent_runs (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid references public.plans(id) on delete cascade,
  scenario_id text not null references public.scenarios(id) on delete cascade,
  agent_name text not null,
  stage_order integer not null,
  status text not null check (status in ('idle', 'running', 'completed', 'failed', 'fallback')),
  tool_calls jsonb not null default '[]'::jsonb,
  structured_output jsonb not null default '{}'::jsonb,
  duration_ms integer check (duration_ms >= 0),
  error_message text,
  created_at timestamptz not null default now()
);

-- 7. plan_allocations
create table if not exists public.plan_allocations (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid not null references public.plans(id) on delete cascade,
  zone_id text not null,
  priority_rank integer not null check (priority_rank > 0),
  priority_score double precision not null check (priority_score between 0 and 100),
  water_required integer not null check (water_required >= 0),
  water_allocated integer not null check (water_allocated >= 0),
  food_required integer not null check (food_required >= 0),
  food_allocated integer not null check (food_allocated >= 0),
  medical_required integer not null check (medical_required >= 0),
  medical_allocated integer not null check (medical_allocated >= 0),
  warehouse_source text not null,
  route_id text,
  route_feasible boolean not null default true,
  unmet_demand integer not null check (unmet_demand >= 0),
  evidence jsonb not null default '[]'::jsonb,
  created_at timestamptz not null default now()
);

-- 8. approvals (stored separately from generated plans for auditability)
create table if not exists public.approvals (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid not null references public.plans(id) on delete cascade,
  decision text not null check (decision in ('Pending', 'Approved', 'Rejected')),
  actor_name text not null,
  actor_role text not null default 'Emergency Operations Commander',
  notes text not null default '',
  decided_at timestamptz not null default now()
);

-- 9. scenario_changes (What-If Simulator mutations)
create table if not exists public.scenario_changes (
  id uuid primary key default gen_random_uuid(),
  scenario_id text not null references public.scenarios(id) on delete cascade,
  base_plan_id uuid references public.plans(id) on delete set null,
  resulting_plan_id uuid references public.plans(id) on delete set null,
  mutations jsonb not null,
  comparison_diff jsonb not null default '{}'::jsonb,
  explanation text not null default '',
  created_at timestamptz not null default now()
);

-- 10. decision_reports
create table if not exists public.decision_reports (
  id uuid primary key default gen_random_uuid(),
  plan_id uuid not null references public.plans(id) on delete cascade,
  scenario_id text not null references public.scenarios(id) on delete cascade,
  title text not null,
  report_payload jsonb not null,
  created_at timestamptz not null default now()
);

-- Indexes for query performance
create index if not exists idx_zones_scenario on public.zones(scenario_id);
create index if not exists idx_warehouses_scenario on public.warehouses(scenario_id);
create index if not exists idx_roads_scenario on public.roads(scenario_id);
create index if not exists idx_plans_scenario_created on public.plans(scenario_id, created_at desc);
create index if not exists idx_agent_runs_plan on public.agent_runs(plan_id, stage_order);
create index if not exists idx_plan_allocations_plan on public.plan_allocations(plan_id, priority_rank);
create index if not exists idx_approvals_plan_time on public.approvals(plan_id, decided_at desc);
create index if not exists idx_scenario_changes_scenario on public.scenario_changes(scenario_id, created_at desc);
create index if not exists idx_decision_reports_plan on public.decision_reports(plan_id);

-- Enable Row Level Security on all tables
alter table public.scenarios enable row level security;
alter table public.zones enable row level security;
alter table public.warehouses enable row level security;
alter table public.roads enable row level security;
alter table public.plans enable row level security;
alter table public.agent_runs enable row level security;
alter table public.plan_allocations enable row level security;
alter table public.approvals enable row level security;
alter table public.scenario_changes enable row level security;
alter table public.decision_reports enable row level security;

-- Read-only policies for authenticated clients (backend uses service_role key for writes)
create policy "Authenticated read scenarios" on public.scenarios for select to authenticated using (true);
create policy "Authenticated read zones" on public.zones for select to authenticated using (true);
create policy "Authenticated read warehouses" on public.warehouses for select to authenticated using (true);
create policy "Authenticated read roads" on public.roads for select to authenticated using (true);
create policy "Authenticated read plans" on public.plans for select to authenticated using (true);
create policy "Authenticated read agent_runs" on public.agent_runs for select to authenticated using (true);
create policy "Authenticated read plan_allocations" on public.plan_allocations for select to authenticated using (true);
create policy "Authenticated read approvals" on public.approvals for select to authenticated using (true);
create policy "Authenticated read scenario_changes" on public.scenario_changes for select to authenticated using (true);
create policy "Authenticated read decision_reports" on public.decision_reports for select to authenticated using (true);
