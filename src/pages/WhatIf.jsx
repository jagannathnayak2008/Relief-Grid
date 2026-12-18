import React, { useEffect, useState } from 'react';
import {
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  ArrowRight,
  CheckCircle2,
  XCircle,
  Cpu,
} from 'lucide-react';
import { usePlan } from '../context/PlanContext';
import { runAgents } from '../api';
import SimulatedBadge from '../components/SimulatedBadge';
import StatCard from '../components/StatCard';
import DiffTable from '../components/DiffTable';
import ApprovalBanner from '../components/ApprovalBanner';
import PriorityBadge from '../components/PriorityBadge';
import AgentTrace from '../components/AgentTrace';
import Skeleton from '../components/Skeleton';
import EmptyState from '../components/EmptyState';

export default function WhatIf({ onToast }) {
  const {
    scenarioId,
    scenario,
    scenarioLoading,
    scenarioError,
    fetchScenario,
    latestRun,
    setLatestRun,
    whatIfResult,
    setWhatIfResult,
    whatIfLoading,
    whatIfError,
    runWhatIfSimulation,
  } = usePlan();

  const [closedRoadId, setClosedRoadId] = useState('');
  const [disabledWarehouseId, setDisabledWarehouseId] = useState('');
  const [severityZoneId, setSeverityZoneId] = useState('');
  const [newSeverity, setNewSeverity] = useState('Critical');
  const [invWarehouseId, setInvWarehouseId] = useState('');
  const [invResource, setInvResource] = useState('water');
  const [invDelta, setInvDelta] = useState(0);

  const [agentReplanning, setAgentReplanning] = useState(false);
  const [agentReplanError, setAgentReplanError] = useState(null);
  const [agentTrace, setAgentTrace] = useState([]);

  useEffect(() => {
    if (!scenario) return;
    const openRoad = (scenario.roads || []).find((r) => r.open);
    const activeWh = (scenario.warehouses || []).find((w) => w.active);
    if (!closedRoadId && openRoad) setClosedRoadId(openRoad.id);
    if (!invWarehouseId && activeWh) setInvWarehouseId(activeWh.id);
  }, [scenario, closedRoadId, invWarehouseId]);

  if (scenarioLoading) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">What-if Simulator</h1>
            <SimulatedBadge />
          </div>
        </div>
        <Skeleton rows={4} />
      </div>
    );
  }

  if (scenarioError) {
    return (
      <EmptyState
        isError
        title="Could not load scenario for What-if Simulator"
        description={scenarioError}
        actionLabel="Retry"
        onAction={() => fetchScenario(scenarioId)}
      />
    );
  }

  const buildChanges = () => {
    const changes = [];
    if (closedRoadId) changes.push({ type: 'close_road', roadId: closedRoadId });
    if (disabledWarehouseId) changes.push({ type: 'disable_warehouse', warehouseId: disabledWarehouseId });
    if (severityZoneId && newSeverity) {
      changes.push({ type: 'set_severity', zoneId: severityZoneId, severity: newSeverity });
    }
    if (invWarehouseId && Number(invDelta) !== 0) {
      changes.push({
        type: 'adjust_inventory',
        warehouseId: invWarehouseId,
        resource: invResource,
        delta: Number(invDelta),
      });
    }
    return changes;
  };

  const handleDeterministicReplan = async () => {
    setAgentReplanError(null);
    setAgentTrace([]);
    const res = await runWhatIfSimulation({
      targetScenarioId: scenario?.id || scenarioId,
      changes: buildChanges(),
    });
    if (res.ok) {
      onToast?.({
        type: res.result?.verification?.passed ? 'info' : 'warning',
        title: 'Deterministic replan complete',
        message: `Computed ${res.result?.diff?.length || 0} plan difference(s).`,
      });
    }
  };

  const handleAgentReplan = async () => {
    setAgentReplanning(true);
    setAgentReplanError(null);
    try {
      const targetId = scenario?.id || scenarioId;
      let baselineId = latestRun?.run_id;
      let baselineSummaryFallback = latestRun?.plan || null;

      if (!baselineId) {
        const baseRun = await runAgents({
          scenario_id: targetId,
          goal: 'Baseline run before What-if replanning',
        });
        baselineId = baseRun.run_id;
        baselineSummaryFallback = baseRun.plan;
      }

      const changes = buildChanges();
      const res = await runAgents({
        scenario_id: targetId,
        baseline_run_id: baselineId,
        goal: 'Replan relief operations under updated disruption conditions',
        changes,
      });

      setAgentTrace(res.trace || []);
      setLatestRun(res);
      setWhatIfResult({
        oldPlan: {
          ...(baselineSummaryFallback || {}),
          metrics: res.baseline_summary?.metrics || baselineSummaryFallback?.metrics || res.plan.metrics,
          name: 'Baseline Plan',
        },
        newPlan: res.plan,
        diff: res.diff || [],
        facts: res.facts || [],
        explanation: res.explanation || '',
        verification: res.verification,
        isAgentReplan: true,
      });
      onToast?.({
        type: res.verification?.passed ? 'success' : 'warning',
        title: 'Agent replan complete',
        message: `Run ${res.run_id} compared baseline vs new plan.`,
      });
    } catch (err) {
      setAgentReplanError(err.message || 'Agent replanning failed.');
      onToast?.({
        type: 'warning',
        title: 'Agent replanning failed',
        message: err.message,
      });
    } finally {
      setAgentReplanning(false);
    }
  };

  const handleReset = () => {
    setClosedRoadId('');
    setDisabledWarehouseId('');
    setSeverityZoneId('');
    setNewSeverity('Critical');
    setInvDelta(0);
    setWhatIfResult(null);
    setAgentTrace([]);
    setAgentReplanError(null);
    onToast?.({
      type: 'info',
      title: 'What-if controls reset',
      message: 'Cleared disruption selections.',
    });
  };

  const roads = scenario?.roads || [];
  const warehouses = scenario?.warehouses || [];
  const zones = scenario?.zones || [];
  const busy = whatIfLoading || agentReplanning;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">What-if Simulator</h1>
            <SimulatedBadge />
          </div>
          <p className="page-description">
            Run deterministic What-if checks (<code>POST /api/whatif</code>) or full multi-agent replanning (<code>POST /api/agent/run</code> with <code>baseline_run_id</code>).
          </p>
        </div>

        <div className="page-header-actions">
          <button type="button" className="btn btn-secondary" onClick={handleReset} disabled={busy}>
            <RotateCcw size={15} />
            <span>Reset</span>
          </button>
          <button type="button" className="btn btn-secondary" onClick={handleDeterministicReplan} disabled={busy}>
            <RefreshCw size={15} />
            <span>{whatIfLoading ? 'Replanning...' : 'Replan'}</span>
          </button>
          <button type="button" className="btn btn-primary" onClick={handleAgentReplan} disabled={busy}>
            <Cpu size={15} />
            <span>{agentReplanning ? 'Agents replanning...' : 'Replan with agents'}</span>
          </button>
        </div>
      </div>

      {agentReplanning && (
        <section className="card" style={{ marginBottom: 20, borderColor: '#93C5FD', background: '#EFF6FF' }}>
          <div style={{ fontSize: 13, color: '#0B1F3A', fontWeight: 600 }}>
            Running multi-agent replanning... Server is waking up, this can take up to 2 minutes.
          </div>
        </section>
      )}

      {whatIfResult?.newPlan && (
        <ApprovalBanner
          planName={whatIfResult.newPlan.name}
          status={latestRun?.status || whatIfResult.newPlan.status}
          approvalState={latestRun?.approval_state}
        />
      )}

      {(whatIfError || agentReplanError) && (
        <div style={{ marginBottom: 20 }}>
          <EmptyState
            isError
            title="What-if replanning failed"
            description={agentReplanError || whatIfError}
            actionLabel="Retry"
            onAction={agentReplanError ? handleAgentReplan : handleDeterministicReplan}
          />
        </div>
      )}

      <div className="two-col-grid" style={{ marginBottom: 24 }}>
        <section className="card">
          <div className="card-header">
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <SlidersHorizontal size={18} color="#1D5FA8" aria-hidden="true" />
              <h2 className="card-title">Disruption Controls ({scenario?.id})</h2>
            </div>
          </div>

          <div className="control-group">
            <label htmlFor="road-select" className="control-label">
              Close a road corridor
            </label>
            <select
              id="road-select"
              className="select-input"
              value={closedRoadId}
              onChange={(e) => setClosedRoadId(e.target.value)}
            >
              <option value="">None</option>
              {roads
                .filter((r) => r.open)
                .map((r) => (
                  <option key={r.id} value={r.id}>
                    {r.id} — {r.label}
                  </option>
                ))}
            </select>
          </div>

          <div className="control-group">
            <label htmlFor="wh-disable-select" className="control-label">
              Disable a warehouse
            </label>
            <select
              id="wh-disable-select"
              className="select-input"
              value={disabledWarehouseId}
              onChange={(e) => setDisabledWarehouseId(e.target.value)}
            >
              <option value="">None (keep active depots)</option>
              {warehouses
                .filter((w) => w.active)
                .map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.id} — {w.name} ({w.stock?.water ?? 0} water)
                  </option>
                ))}
            </select>
          </div>

          <div className="control-group">
            <label htmlFor="zone-sev-select" className="control-label">
              Change one zone&apos;s severity
            </label>
            <div className="equal-two-col">
              <select
                id="zone-sev-select"
                className="select-input"
                value={severityZoneId}
                onChange={(e) => setSeverityZoneId(e.target.value)}
              >
                <option value="">No zone change</option>
                {zones.map((z) => (
                  <option key={z.id} value={z.id}>
                    {z.name} (cur: {z.severity})
                  </option>
                ))}
              </select>
              <select
                aria-label="New severity level"
                className="select-input"
                value={newSeverity}
                onChange={(e) => setNewSeverity(e.target.value)}
                disabled={!severityZoneId}
              >
                <option value="Critical">Critical</option>
                <option value="High">High</option>
                <option value="Medium">Medium</option>
                <option value="Low">Low</option>
              </select>
            </div>
          </div>

          <div className="control-group" style={{ marginBottom: 0 }}>
            <label htmlFor="inv-delta-input" className="control-label">
              Adjust warehouse inventory (delta units)
            </label>
            <div className="three-col-grid" style={{ gap: 8 }}>
              <select
                aria-label="Warehouse for inventory adjustment"
                className="select-input"
                value={invWarehouseId}
                onChange={(e) => setInvWarehouseId(e.target.value)}
              >
                <option value="">Select warehouse</option>
                {warehouses.map((w) => (
                  <option key={w.id} value={w.id}>
                    {w.id}
                  </option>
                ))}
              </select>
              <select
                aria-label="Resource type"
                className="select-input"
                value={invResource}
                onChange={(e) => setInvResource(e.target.value)}
              >
                <option value="water">water</option>
                <option value="food">food</option>
                <option value="medical">medical</option>
              </select>
              <input
                id="inv-delta-input"
                type="number"
                className="select-input"
                value={invDelta}
                onChange={(e) => setInvDelta(Number(e.target.value))}
                placeholder="-50"
              />
            </div>
          </div>
        </section>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {!whatIfResult ? (
            <EmptyState
              title="No What-if comparison yet"
              description="Configure disruptions on the left and click Replan or Replan with agents."
              actionLabel="Replan with agents"
              onAction={handleAgentReplan}
            />
          ) : (
            <>
              <section className="card">
                <div className="card-header">
                  <h2 className="card-title">Before vs After Metrics</h2>
                  {whatIfResult.verification && (
                    <PriorityBadge
                      level={whatIfResult.verification.passed ? 'Low' : 'Critical'}
                      label={whatIfResult.verification.passed ? 'Verification PASSED' : 'Verification FAILED'}
                    />
                  )}
                </div>

                <div className="equal-two-col">
                  <StatCard
                    label="Available warehouses"
                    value={
                      <span>
                        {whatIfResult.oldPlan.metrics.warehouses}{' '}
                        <ArrowRight size={16} style={{ verticalAlign: 'middle' }} />{' '}
                        {whatIfResult.newPlan.metrics.warehouses}
                      </span>
                    }
                    hint="Active depots"
                  />
                  <StatCard
                    label="Open corridors"
                    value={
                      <span>
                        {whatIfResult.oldPlan.metrics.routes}{' '}
                        <ArrowRight size={16} style={{ verticalAlign: 'middle' }} />{' '}
                        {whatIfResult.newPlan.metrics.routes}
                      </span>
                    }
                    hint="Usable warehouse-to-zone roads"
                  />
                  <StatCard
                    label="Water inventory"
                    value={
                      <span>
                        {whatIfResult.oldPlan.metrics.waterInventory}{' '}
                        <ArrowRight size={16} style={{ verticalAlign: 'middle' }} />{' '}
                        {whatIfResult.newPlan.metrics.waterInventory}
                      </span>
                    }
                    hint={`Reserve kept: ${whatIfResult.newPlan.metrics.emergencyReserveWater}`}
                  />
                  <StatCard
                    label="Allocated water"
                    value={
                      <span>
                        {whatIfResult.oldPlan.metrics.totalAllocatedWater}{' '}
                        <ArrowRight size={16} style={{ verticalAlign: 'middle' }} />{' '}
                        {whatIfResult.newPlan.metrics.totalAllocatedWater}
                      </span>
                    }
                    hint={`Unmet shortage: ${whatIfResult.newPlan.metrics.totalWaterShortage}`}
                  />
                </div>
              </section>

              <section className="card">
                <h2 className="card-title" style={{ marginBottom: 6 }}>
                  AI explanation (based on calculated facts)
                </h2>
                <p style={{ margin: '0 0 12px 0', fontSize: 14, color: '#0F172A', lineHeight: 1.6 }}>
                  {whatIfResult.explanation}
                </p>

                <div style={{ fontSize: 12, fontWeight: 700, color: '#475569', marginBottom: 4 }}>
                  Calculated Facts (Deterministic)
                </div>
                <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: '#334155' }}>
                  {(whatIfResult.facts || []).map((fact, idx) => (
                    <li key={idx} style={{ marginBottom: 3 }}>{fact}</li>
                  ))}
                </ul>

                {whatIfResult.verification?.checks && (
                  <div style={{ marginTop: 12, display: 'flex', flexDirection: 'column', gap: 6 }}>
                    {whatIfResult.verification.checks.map((chk) => (
                      <div key={chk.name} style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12 }}>
                        {chk.passed ? <CheckCircle2 size={14} color="#2E7D32" /> : <XCircle size={14} color="#C62828" />}
                        <strong>{chk.name}:</strong>
                        <span style={{ color: '#475569' }}>{chk.detail}</span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          )}
        </div>
      </div>

      {agentTrace.length > 0 && (
        <section className="card" style={{ marginBottom: 24 }}>
          <div className="card-header">
            <div>
              <h2 className="card-title">Agent Replan Trace</h2>
              <p className="card-subtitle">Change detection + 2-round review loop execution.</p>
            </div>
          </div>
          <AgentTrace trace={agentTrace} />
        </section>
      )}

      {whatIfResult && (
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Plan A vs Plan B Diff</h2>
              <p className="card-subtitle">
                Green indicates an increase or improvement; red indicates a reduction or longer ETA.
              </p>
            </div>
          </div>
          <DiffTable diff={whatIfResult.diff || []} />
        </section>
      )}
    </div>
  );
}
