import { logReportExport } from '../api';

/**
 * Download a Markdown situation report generated from real run data and log the export audit event.
 */
export async function downloadRunSituationReport(runObj) {
  if (!runObj?.plan) return null;

  const approvalStatus = runObj.approval_state?.dispatched
    ? 'dispatched (simulated)'
    : runObj.approval_state?.latest_decision || 'pending';
  const approver = runObj.approval_state?.latest_approval?.approver_name || 'N/A';
  const fairness = runObj.fairness || {};
  const verification = runObj.verification || {};

  const mdLines = [
    `# ReliefGrid Situation Report — ${runObj.plan.name}`,
    '',
    `> **Notice:** ${runObj.plan.simulationNotice || 'Illustrative simulation values, not real disaster data.'}`,
    '',
    `- **Run ID:** \`${runObj.run_id}\``,
    `- **Scenario:** ${runObj.plan.scenarioId}`,
    `- **Goal:** ${runObj.plan.goal}`,
    `- **Generated At:** ${runObj.plan.generatedAt}`,
    `- **Run Status:** ${runObj.status}`,
    `- **Approval Status:** ${approvalStatus} (Approver: ${approver})`,
    '',
    '## Plan Metrics',
    `- Active Warehouses: ${runObj.plan.metrics?.warehouses ?? 0}`,
    `- Open Corridors: ${runObj.plan.metrics?.routes ?? 0} / ${runObj.plan.metrics?.totalRoads ?? 0}`,
    `- Water Inventory: ${runObj.plan.metrics?.waterInventory ?? 0} (Emergency Reserve: ${runObj.plan.metrics?.emergencyReserveWater ?? 0})`,
    `- Allocated Water: ${runObj.plan.metrics?.totalAllocatedWater ?? 0} (Shortage: ${runObj.plan.metrics?.totalWaterShortage ?? 0})`,
    '',
    '## Fairness Summary',
    `- Min Coverage: ${Math.round((fairness.minCoverage ?? 0) * 100)}%`,
    `- Average Coverage: ${Math.round((fairness.averageCoverage ?? 0) * 100)}%`,
    `- Max Coverage: ${Math.round((fairness.maxCoverage ?? 0) * 100)}%`,
    `- Fairness Gap: ${Math.round((fairness.gap ?? 0) * 100)}%`,
    '',
    `## Verification (${verification.passed ? 'PASSED' : 'FAILED'})`,
    ...(verification.checks || []).map(
      (c) => `- **${c.name}**: ${c.passed ? 'PASS' : 'FAIL'} — ${c.detail}`
    ),
    '',
    '## Zone Allocations',
    '| Rank | Zone | Score | Need (W/F/M) | Allocated (W/F/M) | Source | Route | ETA |',
    '| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |',
    ...(runObj.plan.zones || []).map(
      (z) =>
        `| #${z.rank} | ${z.name} | ${z.score} | ${z.need.water}/${z.need.food}/${z.need.medical} | ${z.allocated.water}/${z.allocated.food}/${z.allocated.medical} | ${z.warehouse} | ${z.route} | ${z.routeOpen && z.etaMinutes != null ? `${z.etaMinutes} min` : 'Inaccessible'} |`
    ),
  ];

  const filename = `${runObj.run_id}-situation-report.md`;
  const blob = new Blob([mdLines.join('\n')], { type: 'text/markdown;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);

  try {
    await logReportExport(runObj.run_id, { actor: 'Ops Commander', format: 'markdown' });
  } catch {
    // non-fatal audit logging failure
  }

  return filename;
}
