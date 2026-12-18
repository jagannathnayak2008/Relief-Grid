import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { usePlan } from '../context/PlanContext';
import SimulatedBadge from '../components/SimulatedBadge';
import ApprovalBanner from '../components/ApprovalBanner';
import PlanTable from '../components/PlanTable';
import WhyScorePanel from '../components/WhyScorePanel';
import EmptyState from '../components/EmptyState';
import Skeleton from '../components/Skeleton';

export default function DemandPriority() {
  const navigate = useNavigate();
  const { latestRun, runLoading, runError, startAgentRun } = usePlan();
  const activePlan = latestRun?.plan || null;
  const zones = activePlan?.zones || [];
  const fairness = latestRun?.fairness || activePlan?.fairness || null;
  const [selectedZoneId, setSelectedZoneId] = useState(() => zones[0]?.id || null);

  const selectedZone =
    zones.find((z) => z.id === selectedZoneId) || (zones.length ? zones[0] : null);

  useEffect(() => {
    if (zones.length && (!selectedZoneId || !zones.some((z) => z.id === selectedZoneId))) {
      setSelectedZoneId(zones[0].id);
    } else if (!zones.length && selectedZoneId !== null) {
      setSelectedZoneId(null);
    }
  }, [zones, selectedZoneId]);

  if (runLoading) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">Demand &amp; Priority</h1>
            <SimulatedBadge />
          </div>
        </div>
        <Skeleton rows={4} />
      </div>
    );
  }

  if (runError && !activePlan) {
    return (
      <EmptyState
        isError
        title="Unable to compute demand and priority"
        description={runError}
        actionLabel="Retry"
        onAction={() => startAgentRun()}
      />
    );
  }

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Demand &amp; Priority</h1>
            <SimulatedBadge />
          </div>
          <p className="page-description">
            Demand Prediction estimates 48-hour water, food, and medical needs; Priority Assessment ranks zones with transparent factor weights and fairness checks.
          </p>
        </div>
      </div>

      {activePlan && (
        <ApprovalBanner
          planName={activePlan.name}
          status={latestRun?.status || activePlan.status}
          approvalState={latestRun?.approval_state}
        />
      )}

      {!zones.length ? (
        <EmptyState
          title="No plan yet, generate one"
          description="Run the multi-agent pipeline from the Command Dashboard or Agent Control Centre to inspect ranked priorities."
          actionLabel="Go to Dashboard"
          onAction={() => navigate('/dashboard')}
        />
      ) : (
        <>
          {fairness && (
            <section className="card" style={{ marginBottom: 20 }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 12 }}>
                <div>
                  <h2 className="card-title" style={{ marginBottom: 4 }}>Fairness &amp; Coverage Parity</h2>
                  <p className="card-subtitle" style={{ margin: 0 }}>
                    Min coverage: <strong>{Math.round((fairness.minCoverage ?? 0) * 100)}%</strong> ·{' '}
                    Avg coverage: <strong>{Math.round((fairness.averageCoverage ?? 0) * 100)}%</strong> ·{' '}
                    Max coverage: <strong>{Math.round((fairness.maxCoverage ?? 0) * 100)}%</strong> ·{' '}
                    Gap: <strong>{Math.round((fairness.gap ?? 0) * 100)}%</strong>
                  </p>
                </div>
                {Array.isArray(fairness.underServedZones) && fairness.underServedZones.length > 0 && (
                  <div style={{ fontSize: 13, color: '#C62828', fontWeight: 600 }}>
                    Underserved flagged:{' '}
                    {fairness.underServedZones.map((u) => `Zone ${u.zoneId} (${u.reason})`).join('; ')}
                  </div>
                )}
              </div>
            </section>
          )}

          <div className="demand-layout">
            <section className="card">
              <div className="card-header">
                <div>
                  <h2 className="card-title">Ranked Flood Zones</h2>
                  <p className="card-subtitle">
                    Click or press Enter on any row to inspect factor weights and fairness coverage.
                  </p>
                </div>
              </div>
              <PlanTable
                zones={zones}
                selectedZoneId={selectedZone?.id}
                onSelectZone={(z) => setSelectedZoneId(z?.id || null)}
                mode="priority"
              />
            </section>

            <WhyScorePanel zone={selectedZone} allZones={zones} fairness={fairness} />
          </div>
        </>
      )}
    </div>
  );
}
