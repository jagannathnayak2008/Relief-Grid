import { mockPlanA } from './plan';
import { mockWhatIfDefault } from './whatif';

export const mockHistory = [
  {
    id: 'hist-001',
    createdAt: '2026-12-18 00:16 UTC',
    scenario: 'Kestrel River Basin — Baseline Flood (Plan A)',
    status: 'Draft',
    reviewer: 'Pending Commander Review',
    plan: mockPlanA,
  },
  {
    id: 'hist-002',
    createdAt: '2026-12-17 21:40 UTC',
    scenario: 'Kestrel River Basin — Delta Bridge Closure & W2 Offline (Plan B)',
    status: 'Approved',
    reviewer: 'Duty Ops Lead (Sim)',
    plan: mockWhatIfDefault.newPlan,
  },
  {
    id: 'hist-003',
    createdAt: '2026-12-17 16:05 UTC',
    scenario: 'Kestrel River Basin — Early Warning Pre-Positioning',
    status: 'Approved',
    reviewer: 'Regional Coordinator (Sim)',
    plan: {
      ...mockPlanA,
      id: 'plan-pre-000',
      name: 'Plan 0 — Early Warning Pre-Positioning',
      status: 'Approved',
      metrics: {
        warehouses: 3,
        routes: 8,
        waterInventory: 600,
        emergencyReserveWater: 120,
        totalAllocatedWater: 480,
        totalWaterNeed: 500,
      },
      report:
        'RELIEFGRID SITUATION REPORT — PLAN 0 (SIMULATED)\n' +
        'Pre-positioned 480 water units ahead of peak monsoon surge across 8 open routes.',
    },
  },
];
