import React, { useEffect, useState } from 'react';
import {
  Cpu,
  Play,
  Square,
  AlertTriangle,
  CloudRain,
  RefreshCw,
  History,
  CheckCircle2,
  XCircle,
} from 'lucide-react';
import { usePlan } from '../context/PlanContext';
import AgentCard from '../components/AgentCard';
import AgentTrace from '../components/AgentTrace';
import ApprovalBanner from '../components/ApprovalBanner';
import PriorityBadge from '../components/PriorityBadge';
import EmptyState from '../components/EmptyState';

function formatFriendlyDegradedMessage(rawMsg) {
  const text = String(rawMsg || '').trim();
  if (!text) {
    return 'AI quota reached. Showing the verified deterministic plan.';
  }
  if (/resource.?exhausted|429|quota|rate.?limit/i.test(text)) {
    return 'AI quota reached. Showing the verified deterministic plan.';
  }
  if (/Error\)|Exception\)|unavailable|\(.*Error.*\)/i.test(text)) {
    return 'AI service unavailable. Showing the verified deterministic plan.';
  }
  return text;
}

export default function AgentControl({ onToast }) {
  const {
    scenarioId,
    scenario,
    goalText,
    setGoalText,
    latestRun,
    isSavedRun,
    hasSavedRun,
    runLoading,
    activeRun,
    isRunActive,
    elapsedSec,
    runError,
    runStopped,
    runDurationSec,
    startAgentRun,
    stopAgentRun,
    loadSavedRun,
  } = usePlan();

  const [visibleCount, setVisibleCount] = useState(0);
  const [conflictNotice, setConflictNotice] = useState(false);

  useEffect(() => {
    if (!isRunActive) {
      setConflictNotice(false);
    }
  }, [isRunActive]);

  // Progressive reveal of real trace entries once returned (never fabricated)
  useEffect(() => {
    const traceLen = latestRun?.trace?.length || 0;
    if (!traceLen) {
      setVisibleCount(0);
      return;
    }
    setVisibleCount(1);
    if (traceLen === 1) return;
    const timer = setInterval(() => {
      setVisibleCount((prev) => {
        if (prev >= traceLen) {
          clearInterval(timer);
          return traceLen;
        }
        return prev + 1;
      });
    }, 140);
    return () => clearInterval(timer);
  }, [latestRun?.run_id, latestRun?.trace?.length]);

  const handleRun = async () => {
    const cleanGoal = (goalText || '').trim() || 'Prepare a relief plan for the flood';
    const res = await startAgentRun({
      targetScenarioId: scenario?.id || scenarioId,
      goal: cleanGoal,
    });
    if (res.ok) {
      setConflictNotice(false);
      onToast?.({
        type: res.result?.degraded ? 'warning' : 'success',
        title: res.result?.degraded ? 'Completed in degraded fallback mode' : 'Agent run completed',
        message: `Run ${res.result?.run_id} finished in ${res.elapsed}s.`,
      });
    } else if (res.busy) {
      setConflictNotice(true);
      onToast?.({
        type: 'warning',
        title: 'Run already in progress',
        message: res.error,
      });
    } else if (res.cancelled) {
      onToast?.({
        type: 'info',
        title: 'Stopped',
        message: 'Agent run cancelled by operator.',
      });
    } else {
      onToast?.({
        type: 'warning',
        title: 'Agent run failed',
        message: res.error,
      });
    }
  };

  const handleStop = async () => {
    setConflictNotice(false);
    await stopAgentRun();
    onToast?.({
      type: 'info',
      title: 'Stopped',
      message: 'Active agent run cancelled and server lock released.',
    });
  };

  const handleLoadSaved = () => {
    if (loadSavedRun()) {
      onToast?.({
        type: 'info',
        title: 'Saved run loaded',
        message: 'Showing last saved run from browser storage.',
      });
    }
  };

  const trace = latestRun?.trace || [];
  const visibleTrace = trace.slice(0, visibleCount || trace.length);
  const reviewRounds = latestRun?.review_rounds || [];
  const weather = latestRun?.weather;
  const riverDischarge = latestRun?.river_discharge;
  const retrySteps = trace.filter((t) => t.status === 'retried').length;
  const failedSteps = trace.filter((t) => t.status === 'failed').length;

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Agent Control Centre</h1>
            {isSavedRun && <PriorityBadge level="Medium" label="Saved run" />}
            {runStopped && <PriorityBadge level="Critical" label="Stopped" />}
          </div>
          <p className="page-description">
            Master Orchestrator executes <code>POST /api/agent/run</code> across specialist tools and a max-2-round Allocate-Review loop.
          </p>
        </div>

        <div className="page-header-actions">
          {hasSavedRun && (
            <button
              type="button"
              className="btn btn-secondary"
              onClick={handleLoadSaved}
              disabled={isRunActive}
            >
              <History size={15} />
              <span>Load last saved run</span>
            </button>
          )}
        </div>
      </div>

      {/* Goal Input */}
      <section className="card" style={{ marginBottom: 20 }}>
        <label htmlFor="agent-goal-input" className="control-label">
          Operator Goal (Plain Language · max 500 chars)
        </label>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <input
            id="agent-goal-input"
            type="text"
            className="select-input"
            style={{ flex: 1, minWidth: 240 }}
            value={goalText}
            maxLength={500}
            onChange={(e) => setGoalText(e.target.value)}
            placeholder="Prepare a relief plan for the flood"
          />
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleRun}
            disabled={isRunActive}
          >
            <Play size={15} />
            <span>{isRunActive ? `Running (${elapsedSec.toFixed(1)}s)...` : 'Run'}</span>
          </button>
          {isRunActive && (
            <button type="button" className="btn btn-secondary" onClick={handleStop}>
              <Square size={15} />
              <span>Stop</span>
            </button>
          )}
        </div>
      </section>

      {/* Honest active-run / polling / 409 state with live elapsed-time counter */}
      {isRunActive && (
        <section
          className="card"
          role="status"
          style={{
            marginBottom: 20,
            borderColor: conflictNotice || (activeRun && !runLoading) ? '#FCD34D' : '#99F6E4',
            background: conflictNotice || (activeRun && !runLoading) ? '#FFFBEB' : '#E6F6F4',
          }}
        >
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
            <div>
              <div style={{ fontWeight: 700, color: '#0F172A' }}>
                {conflictNotice || (activeRun && !runLoading)
                  ? `A run is already in progress (started ${Math.max(0, Math.round(elapsedSec))} s ago). Wait for it, or cancel it.`
                  : 'Running multi-agent pipeline on backend...'}
              </div>
              <div style={{ fontSize: 13, color: '#475569' }}>
                {activeRun?.run_id
                  ? `Tracking active run ${activeRun.run_id} via GET /api/agent/runs/${activeRun.run_id}.`
                  : 'Server is waking up, this can take up to 2 minutes. Waiting for real tool calls, Open-Meteo weather fetch, and review loop completion.'}
              </div>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <strong style={{ fontSize: 16, color: '#0F766E' }}>{elapsedSec.toFixed(1)} s</strong>
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleStop}>
                <Square size={14} />
                <span>Stop</span>
              </button>
            </div>
          </div>
        </section>
      )}

      {/* Error state with Retry */}
      {runError && (
        <div style={{ marginBottom: 20 }}>
          <EmptyState
            isError
            title="Agent run failed"
            description={runError}
            actionLabel="Retry"
            onAction={handleRun}
            actionDisabled={isRunActive}
          />
        </div>
      )}

      {/* Stopped notice */}
      {runStopped && !isRunActive && (
        <section className="card" style={{ marginBottom: 20, borderColor: '#FCA5A5', background: '#FEF2F2' }}>
          <div style={{ fontSize: 13, color: '#7F1D1D', fontWeight: 600 }}>
            Stopped — Operator cancelled the active agent request.
          </div>
        </section>
      )}

      {!latestRun && !isRunActive && !runError && (
        <EmptyState
          title="No plan yet, generate one"
          description="Enter a goal above and click Run to execute the multi-agent pipeline on the live backend."
        />
      )}

      {latestRun && (
        <>
          {/* Degraded Banner */}
          {latestRun.degraded && (
            <section
              className="card"
              style={{ marginBottom: 20, borderColor: '#FCD34D', background: '#FFFBEB' }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  flexWrap: 'wrap',
                  gap: 12,
                }}
              >
                <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
                  <AlertTriangle size={18} color="#D97706" style={{ marginTop: 2, flexShrink: 0 }} />
                  <div style={{ fontSize: 13, color: '#1E293B' }}>
                    <strong>Degraded Mode Active:</strong>{' '}
                    {formatFriendlyDegradedMessage(latestRun.message)}
                  </div>
                </div>
                <button
                  type="button"
                  className="btn btn-secondary btn-sm"
                  onClick={handleRun}
                  disabled={isRunActive}
                >
                  <RefreshCw size={14} />
                  <span>Retry with AI</span>
                </button>
              </div>
            </section>
          )}

          {latestRun.plan && (
            <ApprovalBanner
              planName={latestRun.plan.name}
              status={latestRun.status || latestRun.plan.status}
              approvalState={latestRun.approval_state}
            />
          )}

          {/* Master Coordinator + Run Summary */}
          <section className="coordinator-card" aria-label="Master Orchestrator">
            <div style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
              <span
                className="agent-icon-box"
                style={{ backgroundColor: 'rgba(255,255,255,0.18)', width: 44, height: 44 }}
                aria-hidden="true"
              >
                <Cpu size={22} />
              </span>
              <div>
                <div style={{ fontSize: 17, fontWeight: 700 }}>
                  Master Orchestrator · <code>{latestRun.run_id}</code>
                </div>
                <div style={{ fontSize: 13, color: 'rgba(255,255,255,0.88)', marginTop: 2 }}>
                  {isSavedRun
                    ? 'Loaded from Saved run (browser localStorage).'
                    : runDurationSec != null
                    ? `Run completed in ${runDurationSec} s`
                    : 'Run completed'}
                  {' · '}Status: <strong>{latestRun.status}</strong>
                </div>
                {latestRun.step_plan && (
                  <div style={{ fontSize: 12, color: '#CCFBF1', marginTop: 6 }}>
                    <strong>Step Plan:</strong> {latestRun.step_plan}
                  </div>
                )}
              </div>
            </div>

            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', alignItems: 'center' }}>
              <PriorityBadge
                level={retrySteps > 0 ? 'Medium' : 'Low'}
                label={`Retries: ${retrySteps}`}
              />
              <PriorityBadge
                level={failedSteps > 0 ? 'Critical' : 'Low'}
                label={`Errors: ${failedSteps}`}
              />
              <PriorityBadge
                level={latestRun.degraded ? 'Medium' : 'Low'}
                label={latestRun.degraded ? 'Degraded Fallback' : 'Live ADK + Gemini'}
              />
            </div>
          </section>

          {/* Review Loop + Weather Panels */}
          <div className="equal-two-col" style={{ marginBottom: 24 }}>
            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Review &amp; Critique Loop</h2>
                  <p className="card-subtitle">Max 2 rounds · Allocation vs Verification</p>
                </div>
                <PriorityBadge level="Medium" label="Max 2 rounds" />
              </div>
              {reviewRounds.length === 0 ? (
                <p style={{ margin: 0, fontSize: 13, color: '#64748B' }}>No review rounds recorded.</p>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                  {reviewRounds.map((rr) => (
                    <div
                      key={rr.round}
                      style={{
                        padding: 12,
                        borderRadius: 8,
                        border: `1px solid ${rr.passed ? '#BBF7D0' : '#FECACA'}`,
                        background: rr.passed ? '#F0FDF4' : '#FEF2F2',
                      }}
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: 8, fontWeight: 700, fontSize: 13 }}>
                        {rr.passed ? (
                          <CheckCircle2 size={16} color="#2E7D32" />
                        ) : (
                          <XCircle size={16} color="#C62828" />
                        )}
                        <span>
                          Round {rr.round} ({rr.strategy}): {rr.passed ? 'Passed' : 'Failed'}
                        </span>
                      </div>
                      {Array.isArray(rr.issues) && rr.issues.length > 0 && (
                        <ul style={{ margin: '6px 0 0 0', paddingLeft: 18, fontSize: 12, color: '#7F1D1D' }}>
                          {rr.issues.map((iss, idx) => (
                            <li key={idx}>{iss}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </section>

            <section className="card">
              <div className="card-header">
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <CloudRain size={18} color="#0F766E" />
                  <h2 className="card-title">Weather Context (Open-Meteo)</h2>
                </div>
                <span className={`status-chip ${weather?.available ? 'status-chip--live' : 'status-chip--amber'}`}>
                  <span className="status-chip__dot" aria-hidden="true" />
                  <span>{weather?.available ? 'Live data' : 'Unavailable'}</span>
                </span>
              </div>
              {weather?.available ? (
                <div style={{ fontSize: 13, color: '#334155', lineHeight: 1.7 }}>
                  <div>Observed at: <strong>{weather.observedAt}</strong></div>
                  <div>Precipitation: <strong>{weather.precipitationMm} mm</strong> · Rain: <strong>{weather.rainMm} mm</strong></div>
                  <div>Wind speed: <strong>{weather.windSpeedKmh} km/h</strong> · Coordinates: ({weather.latitude}, {weather.longitude})</div>
                  {riverDischarge && (
                    <div style={{ marginTop: 6, paddingTop: 6, borderTop: '1px solid #E2E8F0' }}>
                      {riverDischarge.available && riverDischarge.data ? (
                        <div>
                          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                            <span>
                              River discharge (Open-Meteo Flood):{' '}
                              <strong>
                                {riverDischarge.data.todayDischarge ?? 'N/A'} {riverDischarge.data.unit}
                              </strong>{' '}
                              · 7-day peak:{' '}
                              <strong>
                                {riverDischarge.data.peak7DayDischarge ?? 'N/A'} {riverDischarge.data.unit}
                              </strong>
                            </span>
                            <span className="status-chip status-chip--live">
                              <span className="status-chip__dot" aria-hidden="true" />
                              <span>Live data</span>
                            </span>
                          </div>
                          <div style={{ fontSize: 12, color: '#64748B' }}>
                            Live context only; flood gauges are independent.
                          </div>
                        </div>
                      ) : (
                        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 8, fontSize: 12, color: '#64748B' }}>
                          <span>River discharge API unavailable ({riverDischarge.error || 'offline'}).</span>
                          <span className="status-chip status-chip--amber">
                            <span className="status-chip__dot" aria-hidden="true" />
                            <span>Unavailable</span>
                          </span>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              ) : (
                <div style={{ fontSize: 13, color: '#64748B' }}>
                  Weather API unavailable ({weather?.error || 'no data'}). Continued safely with scenario gauges.
                </div>
              )}
            </section>
          </div>

          {/* Agent Cards in Pipeline Order */}
          <div className="agents-grid" style={{ marginBottom: 24 }}>
            {visibleTrace.map((stepItem) => (
              <AgentCard
                key={`${stepItem.step}-${stepItem.agent}-${stepItem.tool || 'note'}`}
                stepItem={stepItem}
              />
            ))}
          </div>

          {/* Full Timeline */}
          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Step-by-Step Execution Trace</h2>
                <p className="card-subtitle">
                  Exact trace returned by <code>POST /api/agent/run</code>.
                </p>
              </div>
              <button type="button" className="btn btn-secondary btn-sm" onClick={handleRun} disabled={isRunActive}>
                <RefreshCw size={14} />
                <span>Re-run</span>
              </button>
            </div>
            <AgentTrace trace={visibleTrace} />
          </section>
        </>
      )}
    </div>
  );
}
