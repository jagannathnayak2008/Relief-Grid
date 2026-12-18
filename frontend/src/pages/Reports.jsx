import React, { useEffect, useState, useCallback } from 'react';
import { Eye, Download, RefreshCw, CheckCircle2, XCircle, GitCompare } from 'lucide-react';
import {
  getRun,
  listApprovals,
  listAudit,
  listRuns,
  logReportExport,
} from '../api';
import SimulatedBadge from '../components/SimulatedBadge';
import PriorityBadge from '../components/PriorityBadge';
import ApprovalBanner from '../components/ApprovalBanner';
import PlanTable from '../components/PlanTable';
import AgentTrace from '../components/AgentTrace';
import DiffTable from '../components/DiffTable';
import Skeleton from '../components/Skeleton';
import EmptyState from '../components/EmptyState';

function buildClientDiff(leftPlan, rightPlan) {
  if (!leftPlan?.zones || !rightPlan?.zones) return [];
  const leftById = Object.fromEntries(leftPlan.zones.map((z) => [z.id, z]));
  const rows = [];
  rightPlan.zones.forEach((rz) => {
    const lz = leftById[rz.id];
    if (!lz) return;
    if (lz.rank !== rz.rank) {
      rows.push({
        zoneId: rz.id,
        zoneName: rz.name,
        field: 'Priority Rank',
        from: `#${lz.rank}`,
        to: `#${rz.rank}`,
        direction: rz.rank < lz.rank ? 'up' : 'down',
      });
    }
    if (lz.warehouse !== rz.warehouse) {
      rows.push({
        zoneId: rz.id,
        zoneName: rz.name,
        field: 'Source Warehouse',
        from: lz.warehouse,
        to: rz.warehouse,
        direction: rz.warehouse === 'None' ? 'down' : 'changed',
      });
    }
    if (lz.allocated?.water !== rz.allocated?.water) {
      rows.push({
        zoneId: rz.id,
        zoneName: rz.name,
        field: 'Allocated Water (units)',
        from: lz.allocated?.water ?? 0,
        to: rz.allocated?.water ?? 0,
        direction: (rz.allocated?.water ?? 0) > (lz.allocated?.water ?? 0) ? 'up' : 'down',
      });
    }
  });
  return rows;
}

export default function Reports({ onToast }) {
  const [activeTab, setActiveTab] = useState('runs');
  const [runs, setRuns] = useState([]);
  const [approvals, setApprovals] = useState([]);
  const [auditEvents, setAuditEvents] = useState([]);
  const [riskFilter, setRiskFilter] = useState('all');
  const [runFilter, setRunFilter] = useState('');

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [selectedRun, setSelectedRun] = useState(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [compareIds, setCompareIds] = useState(['', '']);
  const [compareLeft, setCompareLeft] = useState(null);
  const [compareRight, setCompareRight] = useState(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [runsData, approvalsData, auditData] = await Promise.all([
        listRuns(),
        listApprovals(),
        listAudit({ risk_level: riskFilter, run_id: runFilter }),
      ]);
      const list = Array.isArray(runsData) ? runsData : [];
      setRuns(list);
      setApprovals(Array.isArray(approvalsData) ? approvalsData : []);
      setAuditEvents(Array.isArray(auditData) ? auditData : []);

      if (list.length > 0 && !selectedRun) {
        setDetailLoading(true);
        try {
          const full = await getRun(list[0].id);
          setSelectedRun(full);
        } finally {
          setDetailLoading(false);
        }
      }
      if (list.length >= 2) {
        setCompareIds((prev) => (prev[0] && prev[1] ? prev : [list[0].id, list[1].id]));
      } else if (list.length === 1) {
        setCompareIds([list[0].id, list[0].id]);
      }
    } catch (err) {
      setError(err.message || 'Failed to load reports and audit history.');
    } finally {
      setLoading(false);
    }
  }, [riskFilter, runFilter, selectedRun]);

  useEffect(() => {
    loadAll();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (loading) return;
    let active = true;
    const refreshAuditOnly = async () => {
      try {
        const auditData = await listAudit({ risk_level: riskFilter, run_id: runFilter });
        if (active) {
          setAuditEvents(Array.isArray(auditData) ? auditData : []);
        }
      } catch {
        // Keep existing events if transient filter call fails
      }
    };
    refreshAuditOnly();
    return () => {
      active = false;
    };
  }, [riskFilter, runFilter, loading]);

  useEffect(() => {
    let active = true;
    const loadCompareRuns = async () => {
      if (activeTab !== 'compare' || !compareIds[0] || !compareIds[1]) return;
      try {
        const [left, right] = await Promise.all([
          getRun(compareIds[0]),
          compareIds[1] === compareIds[0] ? getRun(compareIds[0]) : getRun(compareIds[1]),
        ]);
        if (active) {
          setCompareLeft(left);
          setCompareRight(right);
        }
      } catch {
        // ignore transient errors
      }
    };
    loadCompareRuns();
    return () => {
      active = false;
    };
  }, [activeTab, compareIds]);

  const handleOpenRun = async (runId) => {
    setDetailLoading(true);
    try {
      const full = await getRun(runId);
      setSelectedRun(full);
    } catch (err) {
      onToast?.({
        type: 'warning',
        title: 'Failed to load run details',
        message: err.message,
      });
    } finally {
      setDetailLoading(false);
    }
  };

  const handleDownloadMarkdown = async (runObj) => {
    if (!runObj?.plan) return;
    const approvalStatus = runObj.approval_state?.latest_decision || 'pending';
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

    const blob = new Blob([mdLines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${runObj.run_id}-situation-report.md`;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);

    try {
      await logReportExport(runObj.run_id, { actor: 'Ops Commander', format: 'markdown' });
      loadAll();
    } catch {
      // non-fatal
    }
    onToast?.({
      type: 'success',
      title: 'Markdown report downloaded',
      message: `Saved ${a.download}`,
    });
  };

  if (loading) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">Reports &amp; History</h1>
            <SimulatedBadge />
          </div>
        </div>
        <Skeleton rows={4} />
      </div>
    );
  }

  if (error) {
    return (
      <EmptyState
        isError
        title="Unable to load reports and audit history"
        description={error}
        actionLabel="Retry"
        onAction={loadAll}
      />
    );
  }

  const compareDiff = buildClientDiff(compareLeft?.plan, compareRight?.plan);

  return (
    <div>
      <div className="page-header no-print">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Reports &amp; History</h1>
            <SimulatedBadge />
          </div>
          <p className="page-description">
            Inspect persisted agent runs, human approval history, append-only risk-tagged audit events, and run comparisons.
          </p>
        </div>

        <div className="page-header-actions">
          <button type="button" className="btn btn-secondary" onClick={loadAll}>
            <RefreshCw size={15} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Tabs */}
      <div className="tabs-row no-print" role="tablist" aria-label="Reports sections" style={{ marginBottom: 20 }}>
        {[
          { id: 'runs', label: `Runs (${runs.length})` },
          { id: 'approvals', label: `Approvals (${approvals.length})` },
          { id: 'audit', label: `Audit log (${auditEvents.length})` },
          { id: 'compare', label: 'Compare' },
        ].map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={activeTab === t.id}
            className={`tab-btn ${activeTab === t.id ? 'active' : ''}`}
            onClick={() => setActiveTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === 'runs' && (
        <>
          {!runs.length ? (
            <EmptyState
              title="No plan yet, generate one"
              description="Run the multi-agent pipeline to persist runs here."
            />
          ) : (
            <>
              <section className="card no-print" style={{ marginBottom: 24 }}>
                <div className="card-header">
                  <div>
                    <h2 className="card-title">Saved Agent Runs</h2>
                    <p className="card-subtitle">Latest 20 runs from GET /api/agent/runs.</p>
                  </div>
                </div>
                <div className="table-wrap">
                  <table className="data-table responsive-table">
                    <thead>
                      <tr>
                        <th>Run ID</th>
                        <th>Scenario</th>
                        <th>Goal</th>
                        <th>Status</th>
                        <th>Approval</th>
                        <th>Verification</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {runs.map((r) => (
                        <tr
                          key={r.id}
                          className={selectedRun?.run_id === r.id ? 'selected-row' : ''}
                        >
                          <td data-label="Run ID"><code>{r.id}</code></td>
                          <td data-label="Scenario">{r.scenario}</td>
                          <td data-label="Goal">{r.goal}</td>
                          <td data-label="Status">
                            <PriorityBadge
                              level={r.degraded ? 'Medium' : r.status === 'completed' ? 'Low' : 'Critical'}
                              label={r.status}
                            />
                          </td>
                          <td data-label="Approval">
                            <PriorityBadge
                              level={r.approval_status === 'approve' ? 'Low' : 'Medium'}
                              label={r.dispatched ? 'dispatched (sim)' : r.approval_status}
                            />
                          </td>
                          <td data-label="Verification">
                            <PriorityBadge
                              level={r.verification_passed ? 'Low' : 'Critical'}
                              label={r.verification_passed ? 'PASSED' : 'FAILED'}
                            />
                          </td>
                          <td data-label="Action">
                            <button
                              type="button"
                              className="btn btn-secondary btn-sm"
                              onClick={() => handleOpenRun(r.id)}
                            >
                              <Eye size={14} />
                              <span>Open</span>
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>

              {detailLoading && <Skeleton rows={3} />}

              {selectedRun && !detailLoading && (
                <section className="card">
                  <div className="card-header">
                    <div>
                      <h2 className="card-title">
                        Run {selectedRun.run_id} — {selectedRun.plan?.name}
                      </h2>
                      <p className="card-subtitle">
                        Goal: <strong>{selectedRun.plan?.goal}</strong> · Status: {selectedRun.status}
                      </p>
                    </div>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm no-print"
                      onClick={() => handleDownloadMarkdown(selectedRun)}
                    >
                      <Download size={14} />
                      <span>Download situation report (.md)</span>
                    </button>
                  </div>

                  {selectedRun.plan && (
                    <ApprovalBanner
                      planName={selectedRun.plan.name}
                      status={selectedRun.status}
                      approvalState={selectedRun.approval_state}
                    />
                  )}

                  {selectedRun.verification?.checks && (
                    <div style={{ marginBottom: 16 }}>
                      <h3 style={{ fontSize: 14, fontWeight: 700, color: '#0B1F3A', marginBottom: 8 }}>
                        Verification Result ({selectedRun.verification.passed ? 'PASSED' : 'FAILED'})
                      </h3>
                      <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8 }}>
                        {selectedRun.verification.checks.map((chk) => (
                          <span
                            key={chk.name}
                            style={{
                              display: 'inline-flex',
                              alignItems: 'center',
                              gap: 5,
                              fontSize: 12,
                              padding: '4px 10px',
                              borderRadius: 999,
                              background: chk.passed ? '#E8F5E9' : '#FDECEA',
                              color: chk.passed ? '#2E7D32' : '#C62828',
                              fontWeight: 600,
                            }}
                          >
                            {chk.passed ? <CheckCircle2 size={13} /> : <XCircle size={13} />}
                            {chk.name}
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  <pre className="code-snippet" style={{ marginBottom: 16 }}>
                    {selectedRun.report || selectedRun.plan?.report}
                  </pre>

                  <PlanTable zones={selectedRun.plan?.zones || []} mode="allocation" />

                  <h3 style={{ fontSize: 14, fontWeight: 700, color: '#0B1F3A', margin: '20px 0 8px 0' }}>
                    Trace Summary ({(selectedRun.trace || []).length} steps)
                  </h3>
                  <AgentTrace trace={selectedRun.trace || []} />
                </section>
              )}
            </>
          )}
        </>
      )}

      {activeTab === 'approvals' && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Approval History</h2>
              <p className="card-subtitle">Human-in-the-loop decisions with SHA-256 plan hashes.</p>
            </div>
          </div>
          {!approvals.length ? (
            <EmptyState
              title="No approval decisions recorded yet"
              description="Approve, reject, or request changes on a verified plan from Resources & Logistics."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table responsive-table">
                <thead>
                  <tr>
                    <th>Time</th>
                    <th>Run ID</th>
                    <th>Decision</th>
                    <th>Approver</th>
                    <th>Plan Hash</th>
                    <th>Note</th>
                  </tr>
                </thead>
                <tbody>
                  {approvals.map((apr) => (
                    <tr key={apr.id}>
                      <td data-label="Time">{apr.decided_at}</td>
                      <td data-label="Run ID"><code>{apr.run_id}</code></td>
                      <td data-label="Decision">
                        <PriorityBadge
                          level={apr.decision === 'approve' ? 'Low' : apr.decision === 'reject' ? 'Critical' : 'Medium'}
                          label={apr.decision}
                        />
                      </td>
                      <td data-label="Approver">{apr.approver_name}</td>
                      <td data-label="Plan Hash"><code>{(apr.plan_hash || '').slice(0, 12)}...</code></td>
                      <td data-label="Note">{apr.note || '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {activeTab === 'audit' && (
        <section className="card">
          <div className="card-header" style={{ flexWrap: 'wrap', gap: 12 }}>
            <div>
              <h2 className="card-title">Append-Only Audit Log</h2>
              <p className="card-subtitle">Chronological record of agent runs, reviews, approvals, dispatches, and exports.</p>
            </div>
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              <select
                aria-label="Filter audit by risk level"
                className="select-input"
                style={{ width: 'auto' }}
                value={riskFilter}
                onChange={(e) => setRiskFilter(e.target.value)}
              >
                <option value="all">All risk levels</option>
                <option value="low">Low risk</option>
                <option value="medium">Medium risk</option>
                <option value="high">High risk</option>
              </select>
              <select
                aria-label="Filter audit by run"
                className="select-input"
                style={{ width: 'auto' }}
                value={runFilter}
                onChange={(e) => setRunFilter(e.target.value)}
              >
                <option value="">All runs</option>
                {runs.map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id}
                  </option>
                ))}
              </select>
            </div>
          </div>

          {!auditEvents.length ? (
            <EmptyState
              title="No matching audit events"
              description="Adjust filters or run the agent pipeline to generate audit events."
            />
          ) : (
            <div className="table-wrap">
              <table className="data-table responsive-table">
                <thead>
                  <tr>
                    <th>Timestamp</th>
                    <th>Run ID</th>
                    <th>Event</th>
                    <th>Actor</th>
                    <th>Risk</th>
                    <th>Detail</th>
                  </tr>
                </thead>
                <tbody>
                  {auditEvents.map((ev) => (
                    <tr key={ev.id}>
                      <td data-label="Timestamp">{ev.timestamp}</td>
                      <td data-label="Run ID"><code>{ev.run_id || '—'}</code></td>
                      <td data-label="Event"><code>{ev.event_type}</code></td>
                      <td data-label="Actor">{ev.actor}</td>
                      <td data-label="Risk">
                        <PriorityBadge
                          level={ev.risk_level === 'high' ? 'Critical' : ev.risk_level === 'medium' ? 'Medium' : 'Low'}
                          label={ev.risk_level}
                        />
                      </td>
                      <td data-label="Detail">{ev.detail}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {activeTab === 'compare' && (
        <section className="card">
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <GitCompare size={18} color="#1D5FA8" />
              <h2 className="card-title">Compare Two Runs</h2>
            </div>
          </div>

          {runs.length < 1 ? (
            <EmptyState
              title="Need saved runs to compare"
              description="Execute at least one agent run or replan to compare."
            />
          ) : (
            <>
              <div className="equal-two-col" style={{ marginBottom: 16 }}>
                <div>
                  <label htmlFor="cmp-left" className="control-label">Baseline / Left Run</label>
                  <select
                    id="cmp-left"
                    className="select-input"
                    value={compareIds[0]}
                    onChange={(e) => setCompareIds([e.target.value, compareIds[1]])}
                  >
                    {runs.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.id} — {r.goal}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label htmlFor="cmp-right" className="control-label">Target / Right Run</label>
                  <select
                    id="cmp-right"
                    className="select-input"
                    value={compareIds[1]}
                    onChange={(e) => setCompareIds([compareIds[0], e.target.value])}
                  >
                    {runs.map((r) => (
                      <option key={r.id} value={r.id}>
                        {r.id} — {r.goal}
                      </option>
                    ))}
                  </select>
                </div>
              </div>

              <DiffTable diff={compareDiff} />
            </>
          )}
        </section>
      )}
    </div>
  );
}
