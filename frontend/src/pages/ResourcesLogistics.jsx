import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Legend,
  CartesianGrid,
} from 'recharts';
import {
  Warehouse,
  Shield,
  AlertTriangle,
  Truck,
  Send,
  CheckCircle2,
  XCircle,
  ShieldAlert,
  RotateCcw,
} from 'lucide-react';
import { usePlan } from '../context/PlanContext';
import { approveRun, dispatchRun, getRun, revokeApproval } from '../api';
import SimulatedBadge from '../components/SimulatedBadge';
import ApprovalBanner from '../components/ApprovalBanner';
import PlanTable from '../components/PlanTable';
import PriorityBadge from '../components/PriorityBadge';
import Skeleton from '../components/Skeleton';
import EmptyState from '../components/EmptyState';

export default function ResourcesLogistics({ onToast }) {
  const navigate = useNavigate();
  const {
    scenarioId,
    scenario,
    scenarioLoading,
    scenarioError,
    fetchScenario,
    latestRun,
    setLatestRun,
    runLoading,
  } = usePlan();

  const [approverName, setApproverName] = useState('Ops Commander');
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);

  // Sync approval & dispatch state from backend when viewing a run
  useEffect(() => {
    let active = true;
    const syncRunState = async () => {
      if (!latestRun?.run_id) return;
      try {
        const fresh = await getRun(latestRun.run_id);
        if (active && fresh?.approval_state) {
          setLatestRun((prev) =>
            prev && prev.run_id === fresh.run_id
              ? { ...prev, approval_state: fresh.approval_state }
              : prev
          );
        }
      } catch {
        // Ignore if run is sample/offline
      }
    };
    syncRunState();
    return () => {
      active = false;
    };
  }, [latestRun?.run_id, setLatestRun]);

  if (scenarioLoading || runLoading) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">Resources &amp; Logistics</h1>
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
        title="Failed to load warehouse inventory"
        description={scenarioError}
        actionLabel="Retry"
        onAction={() => fetchScenario(scenarioId)}
      />
    );
  }

  const activePlan = latestRun?.plan || null;
  if (!activePlan) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">Resources &amp; Logistics</h1>
            <SimulatedBadge />
          </div>
        </div>
        <EmptyState
          title="No plan yet, generate one"
          description="Generate an agent plan first to review stock, open corridors, approval gates, and simulated dispatch."
          actionLabel="Go to Dashboard"
          onAction={() => navigate('/dashboard')}
        />
      </div>
    );
  }

  const warehouses = scenario?.warehouses || [];
  const zones = activePlan.zones || [];
  const verification = latestRun?.verification || activePlan.verification;
  const verificationPassed = Boolean(verification?.passed);
  const approvalState = latestRun?.approval_state || {};
  const latestDecision = approvalState.latest_decision;
  const latestApproval = approvalState.latest_approval;
  const dispatched = Boolean(approvalState.dispatched);
  const dispatchRecord = approvalState.dispatch_record;
  const isApproved = latestDecision === 'approve';

  const inaccessibleZones = zones.filter((z) => !z.routeOpen);
  const totalWaterShortage = activePlan.metrics?.totalWaterShortage ?? 0;
  const reserveWater = activePlan.metrics?.emergencyReserveWater ?? 0;
  const totalInventoryWater = activePlan.metrics?.waterInventory ?? 0;
  const totalAllocatedWater = activePlan.metrics?.totalAllocatedWater ?? 0;
  const totalAllocatedFood = activePlan.metrics?.totalAllocatedFood ?? 0;
  const totalAllocatedMedical = activePlan.metrics?.totalAllocatedMedical ?? 0;
  const reservePct = Math.round((reserveWater / Math.max(1, totalInventoryWater)) * 100);

  const singleDepotAlloc = {};
  zones.forEach((z) => {
    const used = z.usedWarehouses || [];
    if (used.length === 1) {
      const wid = used[0];
      if (!singleDepotAlloc[wid]) singleDepotAlloc[wid] = { water: 0, food: 0, medical: 0 };
      singleDepotAlloc[wid].water += z.allocated.water;
      singleDepotAlloc[wid].food += z.allocated.food;
      singleDepotAlloc[wid].medical += z.allocated.medical;
    }
  });

  const chartData = zones.map((z) => ({
    zone: `Zone ${z.id}`,
    need: z.need.water,
    allocated: z.allocated.water,
  }));

  const submitDecision = async (decision) => {
    setSubmitting(true);
    try {
      const res = await approveRun(latestRun.run_id, {
        decision,
        note,
        approver_name: approverName.trim() || 'Ops Commander',
      });
      setLatestRun((prev) => (prev ? { ...prev, approval_state: res.approval_state } : prev));
      setConfirmOpen(false);
      onToast?.({
        type: decision === 'approve' ? 'success' : 'warning',
        title:
          decision === 'approve'
            ? 'Plan approved'
            : decision === 'reject'
            ? 'Plan rejected'
            : 'Changes requested',
        message: `High-risk audit event logged by ${res.approval.approver_name}.`,
      });
    } catch (err) {
      onToast?.({
        type: 'warning',
        title: 'Approval action failed',
        message: err.message,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleRevoke = async () => {
    setSubmitting(true);
    try {
      const res = await revokeApproval(latestRun.run_id, {
        approver_name: approverName.trim() || 'Ops Commander',
        note: 'Revoked before dispatch',
      });
      setLatestRun((prev) => (prev ? { ...prev, approval_state: res.approval_state } : prev));
      onToast?.({
        type: 'info',
        title: 'Approval revoked',
        message: 'Dispatch locked until re-approved.',
      });
    } catch (err) {
      onToast?.({
        type: 'warning',
        title: 'Revoke failed',
        message: err.message,
      });
    } finally {
      setSubmitting(false);
    }
  };

  const handleDispatch = async () => {
    setSubmitting(true);
    try {
      const res = await dispatchRun(latestRun.run_id);
      setLatestRun((prev) => (prev ? { ...prev, approval_state: res.approval_state } : prev));
      onToast?.({
        type: 'success',
        title: 'Simulated dispatch orders created',
        message: `${res.orders?.length || 0} simulated orders logged (no real-world action taken).`,
      });
    } catch (err) {
      onToast?.({
        type: 'warning',
        title: 'Dispatch refused by backend',
        message: err.message,
      });
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Resources &amp; Logistics</h1>
            <SimulatedBadge />
          </div>
          <p className="page-description">
            Review warehouse allocations, verification checks, human approval, and simulated convoy dispatch.
          </p>
        </div>

        <div className="page-header-actions">
          {isApproved && !dispatched && (
            <button
              type="button"
              className="btn btn-secondary"
              disabled={submitting}
              onClick={handleRevoke}
            >
              <RotateCcw size={15} />
              <span>Revoke approval</span>
            </button>
          )}
          <button
            type="button"
            className="btn btn-primary"
            disabled={!isApproved || !verificationPassed || dispatched || submitting}
            onClick={handleDispatch}
            title={
              dispatched
                ? 'Already dispatched (simulated)'
                : !verificationPassed
                ? 'Plan verification must pass before dispatch'
                : !isApproved
                ? 'Requires human approval before dispatch'
                : 'Create simulated dispatch orders'
            }
          >
            <Send size={15} />
            <span>{dispatched ? 'Dispatched (Simulated)' : 'Dispatch Convoys (Simulated)'}</span>
          </button>
        </div>
      </div>

      <ApprovalBanner
        planName={activePlan.name}
        status={latestRun?.status || activePlan.status}
        approvalState={approvalState}
      />

      {/* Stage 5 Human Approval Panel */}
      <section className="card" style={{ marginBottom: 24, borderColor: '#CBD5E1' }}>
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <ShieldAlert size={18} color="#C62828" />
            <h2 className="card-title">Human Approval Gate</h2>
          </div>
          <PriorityBadge level="Critical" label="HIGH RISK ACTION" />
        </div>

        <div style={{ fontSize: 13, color: '#334155', marginBottom: 12 }}>
          <strong>Dispatch Summary:</strong> {zones.filter((z) => z.routeOpen).length} reachable zone(s) ·{' '}
          {totalAllocatedWater} water / {totalAllocatedFood} food / {totalAllocatedMedical} medical units ·{' '}
          Emergency water reserve kept: {reserveWater} units.
        </div>

        {isApproved && latestApproval && (
          <div
            style={{
              marginBottom: 14,
              padding: '10px 14px',
              borderRadius: 8,
              background: '#E8F5E9',
              border: '1px solid #A5D6A7',
              color: '#1B5E20',
              fontSize: 13,
              fontWeight: 600,
              display: 'flex',
              alignItems: 'center',
              gap: 8,
            }}
          >
            <CheckCircle2 size={16} />
            <span>
              Approved by {latestApproval.approver_name} at {latestApproval.decided_at}
              {latestApproval.plan_hash ? ` · Hash ${latestApproval.plan_hash.slice(0, 12)}...` : ''}
            </span>
          </div>
        )}

        <div className="equal-two-col" style={{ marginBottom: 12 }}>
          <div>
            <label htmlFor="approver-name-input" className="control-label">
              Approver Name (Plain Text)
            </label>
            <input
              id="approver-name-input"
              type="text"
              className="select-input"
              maxLength={100}
              value={approverName}
              onChange={(e) => setApproverName(e.target.value)}
              disabled={dispatched}
            />
          </div>
          <div>
            <label htmlFor="approval-note-input" className="control-label">
              Decision Note (Optional · max 500 chars)
            </label>
            <input
              id="approval-note-input"
              type="text"
              className="select-input"
              maxLength={500}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. Verified Zone C reserve and open R2 route"
              disabled={dispatched}
            />
          </div>
        </div>

        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn btn-success"
            disabled={!verificationPassed || !approverName.trim() || dispatched || submitting}
            title={!verificationPassed ? 'Verification failed — cannot approve' : 'Approve plan for simulated dispatch'}
            onClick={() => setConfirmOpen(true)}
          >
            <CheckCircle2 size={15} />
            <span>Approve</span>
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={!approverName.trim() || dispatched || submitting}
            onClick={() => submitDecision('request_changes')}
          >
            <span>Request changes</span>
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            disabled={!approverName.trim() || dispatched || submitting}
            onClick={() => submitDecision('reject')}
          >
            <span>Reject</span>
          </button>
        </div>
      </section>

      {/* Simulated Dispatch Orders Table */}
      {dispatched && dispatchRecord?.orders && (
        <section className="card" style={{ marginBottom: 24, borderColor: '#86EFAC', background: '#F0FDF4' }}>
          <div className="card-header">
            <div>
              <h2 className="card-title">Simulated Dispatch Orders ({dispatchRecord.orders.length})</h2>
              <p className="card-subtitle">{dispatchRecord.notice}</p>
            </div>
            <PriorityBadge level="Low" label="SIMULATED" />
          </div>
          <div className="table-wrap">
            <table className="data-table responsive-table">
              <thead>
                <tr>
                  <th>Order ID</th>
                  <th>Zone</th>
                  <th>Resource</th>
                  <th>Quantity</th>
                  <th>Warehouse</th>
                  <th>Route</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {dispatchRecord.orders.map((ord) => (
                  <tr key={ord.order_id}>
                    <td data-label="Order ID"><code>{ord.order_id}</code></td>
                    <td data-label="Zone">{ord.zone_name}</td>
                    <td data-label="Resource">{ord.resource}</td>
                    <td data-label="Quantity"><strong>{ord.quantity}</strong></td>
                    <td data-label="Warehouse">{ord.warehouse}</td>
                    <td data-label="Route">{ord.route}</td>
                    <td data-label="Status">
                      <PriorityBadge level="Low" label={ord.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {inaccessibleZones.length > 0 && (
        <section
          className="card"
          style={{ marginBottom: 20, borderColor: '#FCA5A5', background: '#FEF2F2' }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
            <AlertTriangle size={18} color="#C62828" />
            <div style={{ fontSize: 13, color: '#7F1D1D' }}>
              <strong>Inaccessible Zones ({inaccessibleZones.length}):</strong>{' '}
              {inaccessibleZones.map((z) => z.name).join(', ')} — no open road from active warehouses; 0 road units dispatched.
            </div>
          </div>
        </section>
      )}

      {/* Warehouse stock before and after allocation */}
      <div className="three-col-grid" style={{ marginBottom: 24 }}>
        {warehouses.map((wh) => {
          const directUsed = singleDepotAlloc[wh.id];
          const hasSplit = zones.some(
            (z) => (z.usedWarehouses || []).length > 1 && z.usedWarehouses.includes(wh.id)
          );
          return (
            <article key={wh.id} className="card">
              <div className="card-header" style={{ marginBottom: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <Warehouse size={18} color="#0F766E" aria-hidden="true" />
                  <h2 className="card-title" style={{ fontSize: 15 }}>{wh.name}</h2>
                </div>
                <PriorityBadge
                  level={wh.active ? 'Low' : 'Critical'}
                  label={wh.active ? 'Active' : 'Inactive'}
                />
              </div>

              <div className="three-col-grid" style={{ gap: 8 }}>
                {['water', 'food', 'medical'].map((res) => {
                  const before = wh.stock?.[res] ?? 0;
                  const after = !wh.active
                    ? before
                    : hasSplit
                    ? null
                    : Math.max(0, before - (directUsed?.[res] ?? 0));
                  return (
                    <div key={res} style={{ background: '#F8FAFC', padding: 10, borderRadius: 8 }}>
                      <div style={{ fontSize: 11, color: '#64748B', fontWeight: 600 }}>
                        {res.toUpperCase()}
                      </div>
                      <div style={{ fontSize: 18, fontWeight: 700, color: '#0B1F3A' }}>
                        {before}
                      </div>
                      <div style={{ fontSize: 11, color: '#475569' }}>
                        {!wh.active ? 'Offline' : after !== null ? `After: ${after}` : 'Shared pool'}
                      </div>
                    </div>
                  );
                })}
              </div>
            </article>
          );
        })}
      </div>

      {/* Reserve + Shortage */}
      <div className="equal-two-col" style={{ marginBottom: 24 }}>
        <section className="card">
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
            <div className="stat-card__icon" style={{ background: '#E6F6F4', color: '#0F766E' }}>
              <Shield size={20} />
            </div>
            <div style={{ flex: 1 }}>
              <div style={{ fontWeight: 700, color: '#0F172A' }}>
                Emergency Reserve: {reserveWater} water units ({reservePct}% of {totalInventoryWater})
              </div>
              <p style={{ margin: '4px 0 10px 0', fontSize: 13, color: '#475569' }}>
                Before allocation: {totalInventoryWater} · Allocated: {totalAllocatedWater} · Remaining:{' '}
                {Math.max(0, totalInventoryWater - totalAllocatedWater)}
              </p>
              <div className="score-bar-track" style={{ height: 10 }}>
                <div
                  className="score-bar-fill"
                  style={{ width: `${Math.min(100, reservePct * 3)}%`, backgroundColor: '#0F766E' }}
                />
              </div>
            </div>
          </div>
        </section>

        <section className="card">
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
            <div className="stat-card__icon" style={{ background: '#FDECEA', color: '#C62828' }}>
              <AlertTriangle size={20} />
            </div>
            <div>
              <div style={{ fontWeight: 700, color: '#C62828' }}>
                Shortage Alert: {totalWaterShortage} water units unmet
              </div>
              <p style={{ margin: '4px 0 0 0', fontSize: 13, color: '#475569' }}>
                Total 48-hour basin water need ({activePlan.metrics?.totalWaterNeed ?? 0}) exceeds allocatable supply ({Math.max(0, totalInventoryWater - reserveWater)}).
              </p>
            </div>
          </div>
        </section>
      </div>

      {/* Allocation Table */}
      <section className="card" style={{ marginBottom: 24 }}>
        <div className="card-header">
          <div>
            <h2 className="card-title">Zone Allocation &amp; Route Assignment</h2>
            <p className="card-subtitle">
              Units shown as Water / Food / Medical (W/F/M). Illustrative simulation values.
            </p>
          </div>
        </div>
        <PlanTable zones={zones} mode="allocation" />
      </section>

      {/* Verification Checklist */}
      {verification && (
        <section className="card" style={{ marginBottom: 24 }}>
          <div className="card-header">
            <div>
              <h2 className="card-title">Verification Checklist</h2>
              <p className="card-subtitle">Deterministic constraint audit required prior to approval.</p>
            </div>
            <PriorityBadge
              level={verification.passed ? 'Low' : 'Critical'}
              label={verification.passed ? 'PASSED' : 'FAILED'}
            />
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {(verification.checks || []).map((chk) => (
              <div
                key={chk.name}
                style={{
                  display: 'flex',
                  alignItems: 'flex-start',
                  gap: 10,
                  padding: 10,
                  borderRadius: 8,
                  background: chk.passed ? '#F0FDF4' : '#FEF2F2',
                  border: `1px solid ${chk.passed ? '#BBF7D0' : '#FECACA'}`,
                }}
              >
                {chk.passed ? (
                  <CheckCircle2 size={17} color="#2E7D32" style={{ marginTop: 2 }} />
                ) : (
                  <XCircle size={17} color="#C62828" style={{ marginTop: 2 }} />
                )}
                <div style={{ fontSize: 13 }}>
                  <strong style={{ color: '#0B1F3A' }}>{chk.name}</strong>
                  <div style={{ color: '#475569' }}>{chk.detail}</div>
                </div>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Bar chart + Route list */}
      <div className="equal-two-col">
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Water Need vs Allocated by Zone</h2>
              <p className="card-subtitle">Comparison of predicted 48h water demand and allocated units.</p>
            </div>
          </div>
          <div style={{ width: '100%', height: 270 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="zone" tick={{ fontSize: 12 }} />
                <YAxis tick={{ fontSize: 12 }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="need" name="Predicted need" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="allocated" name="Allocated" fill="#0F766E" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </section>

        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Planned Convoy Routes</h2>
              <p className="card-subtitle">Simulated convoy corridors ready after approval.</p>
            </div>
          </div>
          <div className="alert-list">
            {zones.map((z) => (
              <div
                key={z.id}
                className="alert-item"
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  gap: 12,
                  flexWrap: 'wrap',
                }}
              >
                <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                  <Truck size={18} color={z.routeOpen ? '#2E7D32' : '#C62828'} aria-hidden="true" />
                  <div>
                    <div style={{ fontWeight: 700, fontSize: 14, color: '#0B1F3A' }}>{z.route}</div>
                    <div style={{ fontSize: 12, color: '#64748B' }}>
                      Source: {z.warehouse} ·{' '}
                      {z.routeOpen && z.etaMinutes != null ? `ETA ${z.etaMinutes} min` : 'Inaccessible'}
                    </div>
                  </div>
                </div>
                <PriorityBadge
                  level={z.routeOpen ? 'Low' : 'Critical'}
                  label={dispatched && z.routeOpen ? 'Simulated' : z.routeOpen ? 'Planned' : 'Inaccessible'}
                />
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* High-Risk Confirmation Dialog */}
      {confirmOpen && (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Confirm High-Risk Approval"
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.55)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 1000,
            padding: 16,
          }}
        >
          <div className="card" style={{ maxWidth: 480, width: '100%', boxShadow: '0 20px 50px rgba(0,0,0,0.25)' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
              <ShieldAlert size={22} color="#C62828" />
              <h2 className="card-title" style={{ margin: 0 }}>Confirm Plan Approval</h2>
            </div>
            <p style={{ fontSize: 14, color: '#0F172A', fontWeight: 600, marginTop: 0 }}>
              High-risk action. This will create SIMULATED dispatch orders. No real-world action is taken.
            </p>
            <p style={{ fontSize: 13, color: '#475569' }}>
              Approver: <strong>{approverName}</strong> · Note: {note || 'None'}
            </p>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 10 }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setConfirmOpen(false)}
                disabled={submitting}
              >
                Cancel
              </button>
              <button
                type="button"
                className="btn btn-success"
                onClick={() => submitDecision('approve')}
                disabled={submitting}
              >
                {submitting ? 'Recording...' : 'Confirm Approval'}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
