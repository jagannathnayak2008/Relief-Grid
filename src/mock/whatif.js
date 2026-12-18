import { mockPlanA } from './plan';
import { SIMULATION_NOTICE } from './scenario';

export function buildWhatIfResult(controls = {}) {
  const {
    closedRoadId = 'R2',
    disableW2 = true,
    raiseZoneASeverity = false,
    waterReductionPct = 0,
  } = controls;

  const baseWater = 600;
  const availableWarehouses = disableW2 ? 2 : 3;
  const warehouseLostWater = disableW2 ? 300 : 0;
  const effectiveBeforeReduction = baseWater - warehouseLostWater;
  const reducedWater = Math.round(
    effectiveBeforeReduction * (1 - Math.min(Math.max(waterReductionPct, 0), 60) / 100)
  );
  const reserve = Math.max(20, Math.round(reducedWater * 0.1));
  const allocatableWater = Math.max(0, reducedWater - reserve);

  const openRoutesCount =
    7 - (closedRoadId ? 1 : 0) - (disableW2 ? 1 : 0);

  const scale = allocatableWater / 550;

  const newZones = mockPlanA.zones.map((z) => {
    const isZoneA = z.id === 'A';
    const isZoneC = z.id === 'C';
    const isZoneB = z.id === 'B';

    let severity = z.severity;
    let score = z.score;
    let need = { ...z.need };

    if (isZoneA && raiseZoneASeverity) {
      severity = 'Critical';
      score = 88;
      need = { water: 170, food: 155, medical: 80 };
    }

    let warehouse = z.warehouse;
    let route = z.route;
    let etaMinutes = z.etaMinutes;
    let routeOpen = z.routeOpen;

    if (isZoneC && (disableW2 || closedRoadId === 'R2')) {
      warehouse = 'W1';
      route = 'R6 (W1 -> Zone C via Riverfront Arterial)';
      etaMinutes = 34;
      routeOpen = closedRoadId !== 'R6';
    } else if (isZoneB && (disableW2 || closedRoadId === 'R3')) {
      warehouse = 'W1';
      route = 'R1 + Northern Connector (Detour from W1)';
      etaMinutes = 31;
    } else if (closedRoadId === 'R1' && isZoneA) {
      warehouse = disableW2 ? 'W3' : 'W2';
      route = disableW2
        ? 'R5 + Ridge Connector (W3 Detour)'
        : 'R2 + Causeway Bypass (W2 Detour)';
      etaMinutes = 32;
    } else if (closedRoadId === 'R4' && z.id === 'E') {
      warehouse = 'W1';
      route = 'R7 (W1 -> Zone E via Upper Valley Link)';
      etaMinutes = 29;
    } else if (closedRoadId === 'R5' && z.id === 'D') {
      warehouse = disableW2 ? 'W1' : 'W2';
      route = 'Secondary Valley Track (Detour)';
      etaMinutes = 36;
    }

    const priorityBoost = isZoneA && raiseZoneASeverity ? 1.15 : 1;
    const allocatedWater = Math.min(
      need.water,
      Math.max(10, Math.round(z.allocated.water * scale * priorityBoost))
    );
    const allocatedFood = Math.min(
      need.food,
      Math.max(10, Math.round(z.allocated.food * (disableW2 ? 0.56 : 1)))
    );
    const allocatedMedical = Math.min(
      need.medical,
      Math.max(5, Math.round(z.allocated.medical * (disableW2 ? 0.55 : 1)))
    );

    return {
      ...z,
      severity,
      score,
      need,
      allocated: {
        water: allocatedWater,
        food: allocatedFood,
        medical: allocatedMedical,
      },
      shortage: {
        water: Math.max(0, need.water - allocatedWater),
        food: Math.max(0, need.food - allocatedFood),
        medical: Math.max(0, need.medical - allocatedMedical),
      },
      warehouse,
      route,
      routeOpen,
      etaMinutes,
      deliveryStatus: 'Planned',
    };
  });

  // Re-rank by score descending
  newZones.sort((a, b) => b.score - a.score);
  newZones.forEach((z, idx) => {
    z.rank = idx + 1;
  });

  const newPlan = {
    id: 'plan-b-002',
    name: 'Plan B — Contingency Replan',
    status: 'Draft',
    generatedAt: '2026-12-18T00:22:00Z',
    simulationNotice: SIMULATION_NOTICE,
    zones: newZones,
    metrics: {
      warehouses: availableWarehouses,
      routes: Math.max(1, openRoutesCount),
      waterInventory: reducedWater,
      emergencyReserveWater: reserve,
      totalAllocatedWater: newZones.reduce((acc, z) => acc + z.allocated.water, 0),
      totalWaterNeed: newZones.reduce((acc, z) => acc + z.need.water, 0),
    },
    report:
      'RELIEFGRID CONTINGENCY REPORT — PLAN B (SIMULATED)\n' +
      'Notice: Illustrative simulation values, not real disaster data.\n' +
      `Active Warehouses: ${availableWarehouses} | Open Routes: ${Math.max(1, openRoutesCount)} | Water Inventory: ${reducedWater} units\n` +
      'Monitoring agent triggered replanning due to logistics disruption. Prioritisation protected Critical zones while rerouting deliveries from remaining depots.',
  };

  // Build diff against mockPlanA
  const diff = [];
  newPlan.zones.forEach((nz) => {
    const oz = mockPlanA.zones.find((item) => item.id === nz.id);
    if (!oz) return;

    if (oz.rank !== nz.rank) {
      diff.push({
        zoneId: nz.id,
        zoneName: nz.name,
        field: 'Priority Rank',
        from: `#${oz.rank}`,
        to: `#${nz.rank}`,
        direction: nz.rank < oz.rank ? 'up' : 'down',
      });
    }
    if (oz.warehouse !== nz.warehouse) {
      diff.push({
        zoneId: nz.id,
        zoneName: nz.name,
        field: 'Source Warehouse',
        from: oz.warehouse,
        to: nz.warehouse,
        direction: 'changed',
      });
    }
    if (oz.allocated.water !== nz.allocated.water) {
      diff.push({
        zoneId: nz.id,
        zoneName: nz.name,
        field: 'Allocated Water (units)',
        from: oz.allocated.water,
        to: nz.allocated.water,
        direction: nz.allocated.water > oz.allocated.water ? 'up' : 'down',
      });
    }
    if (oz.etaMinutes !== nz.etaMinutes) {
      diff.push({
        zoneId: nz.id,
        zoneName: nz.name,
        field: 'Route ETA (min)',
        from: `${oz.etaMinutes} min`,
        to: `${nz.etaMinutes} min`,
        direction: nz.etaMinutes <= oz.etaMinutes ? 'up' : 'down',
      });
    }
  });

  const reasons = [];
  if (closedRoadId) {
    reasons.push(
      `Road ${closedRoadId} closure forced Logistics to detour affected convoys onto longer secondary corridors.`
    );
  }
  if (disableW2) {
    reasons.push(
      'Disabling Warehouse W2 (Central Hub) removed 300 water units (50% of basin stock), shifting Zone C and Zone B deliveries onto Warehouse W1.'
    );
  }
  if (raiseZoneASeverity) {
    reasons.push(
      'Raising Zone A to Critical severity increased its priority score to 88, elevating its rank and protecting its supply share.'
    );
  }
  if (waterReductionPct > 0) {
    reasons.push(
      `An additional ${waterReductionPct}% water inventory reduction triggered proportional rationing while maintaining a 10% emergency reserve.`
    );
  }
  if (reasons.length === 0) {
    reasons.push('No disruption toggles active; Plan B mirrors baseline parameters.');
  }

  return {
    oldPlan: mockPlanA,
    newPlan,
    diff,
    explanation: reasons.join(' '),
  };
}

export const mockWhatIfDefault = buildWhatIfResult({
  closedRoadId: 'R2',
  disableW2: true,
  raiseZoneASeverity: false,
  waterReductionPct: 0,
});
