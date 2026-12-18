import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users,
  MapPin,
  AlertTriangle,
  Warehouse,
  Play,
  RefreshCw,
  CloudRain,
  BarChart3,
} from 'lucide-react';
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
import { usePlan } from '../context/PlanContext';
import StatCard from '../components/StatCard';
import ZoneMap from '../components/ZoneMap';
import PriorityBadge from '../components/PriorityBadge';
import ApprovalBanner from '../components/ApprovalBanner';
import Skeleton from '../components/Skeleton';
import EmptyState from '../components/EmptyState';

function ReliefGridHeroGraphic() {
  return (
    <svg
      width="220"
      height="136"
      viewBox="0 0 220 136"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
    >
      <rect x="8" y="8" width="204" height="120" rx="18" fill="rgba(255,255,255,0.08)" stroke="rgba(255,255,255,0.2)" />
      <path d="M24 96C52 72 78 106 108 76C136 48 164 68 194 42" stroke="#99F6E4" strokeWidth="2.5" strokeLinecap="round" />
      <path d="M24 110C58 92 88 118 122 92C150 70 176 84 196 66" stroke="rgba(255,255,255,0.35)" strokeWidth="2" strokeDasharray="5 5" strokeLinecap="round" />
      <line x1="48" y1="42" x2="108" y2="76" stroke="rgba(255,255,255,0.4)" strokeWidth="1.5" />
      <line x1="108" y1="76" x2="164" y2="38" stroke="rgba(255,255,255,0.4)" strokeWidth="1.5" />
      <circle cx="48" cy="42" r="10" fill="#FDE68A" fillOpacity="0.92" />
      <circle cx="48" cy="42" r="16" stroke="#FDE68A" strokeOpacity="0.35" strokeWidth="2" />
      <circle cx="108" cy="76" r="11" fill="#FFFFFF" fillOpacity="0.95" />
      <circle cx="108" cy="76" r="18" stroke="#99F6E4" strokeOpacity="0.45" strokeWidth="2" />
      <circle cx="164" cy="38" r="9" fill="#99F6E4" />
      <circle cx="164" cy="38" r="15" stroke="#FFFFFF" strokeOpacity="0.35" strokeWidth="2" />
    </svg>
  );
}

export default function Dashboard({ onToast }) {
  const navigate = useNavigate();
  const {
    scenarioId,
    setScenarioId,
    scenario,
    scenarioLoading,
    scenarioError,
    fetchScenario,
    goalText,
    setGoalText,
    latestRun,
    isRunActive,
    elapsedSec,
    startAgentRun,
  } = usePlan();

  const [resourceMetric, setResourceMetric] = useState('water');

  const handleScenarioChange = (e) => {
    const nextId = e.target.value;
    setScenarioId(nextId);
    fetchScenario(nextId);
  };

  const handleGeneratePlan = async () => {
    const targetId = scenario?.id || scenarioId;
    const cleanGoal = (goalText || '').trim() || 'Prepare a relief plan for the flood';
    const promise = startAgentRun({ targetScenarioId: targetId, goal: cleanGoal });
    navigate('/agents');
    const res = await promise;
    if (res.ok) {
      onToast?.({
        type: res.result?.degraded ? 'warning' : 'success',
        title: res.result?.degraded ? 'Agent run completed (Degraded fallback)' : 'Multi-agent run complete',
        message: `Run ${res.result?.run_id} finished in ${res.elapsed}s.`,
      });
    } else if (res.busy) {
      onToast?.({
        type: 'warning',
        title: 'Run already in progress',
        message: res.error,
      });
    } else if (!res.cancelled) {
      onToast?.({
        type: 'warning',
        title: 'Agent run failed',
        message: res.error,
      });
    }
  };

  if (scenarioLoading) {
    return (
      <div>
        <div className="page-header">
          <div>
            <div className="page-title-row">
              <h1 className="page-title">Command Dashboard</h1>
            </div>
            <p className="page-description">
              Loading flood zones, warehouses, road corridors, and alerts from the FastAPI backend...
            </p>
          </div>
        </div>
        <Skeleton rows={4} />
      </div>
    );
  }

  if (scenarioError) {
    return (
      <div>
        <div className="page-header">
          <div className="page-title-row">
            <h1 className="page-title">Command Dashboard</h1>
          </div>
        </div>
        <EmptyState
          isError
          title="Could not load flood scenario from FastAPI backend"
          description={scenarioError}
          actionLabel="Retry"
          onAction={() => fetchScenario(scenarioId)}
        />
      </div>
    );
  }

  if (!scenario) {
    return (
      <EmptyState
        title="No active disaster scenario"
        description="Load the flood scenario to inspect affected zones and routes."
        actionLabel="Reload scenario"
        onAction={() => fetchScenario(scenarioId)}
      />
    );
  }

  const activePlan = latestRun?.plan || null;
  const totalPop = scenario.zones.reduce((sum, z) => sum + z.population, 0);
  const criticalZones = scenario.zones.filter((z) => z.severity === 'Critical').length;
  const highZones = scenario.zones.filter((z) => z.severity === 'High').length;
  const mediumZones = scenario.zones.filter((z) => z.severity === 'Medium').length;
  const criticalAlerts = scenario.alerts.filter(
    (a) => a.severity === 'Critical' || a.severity === 'High'
  ).length;
  const activeWarehousesList = scenario.warehouses.filter((w) => w.active);
  const totalActiveWater = activeWarehousesList.reduce(
    (sum, w) => sum + (w.stock?.water || 0),
    0
  );
  const availableScenarios = scenario.availableScenarios || [];
  const weather = latestRun?.weather;
  const riverDischarge = latestRun?.river_discharge;

  const chartData = (activePlan?.zones || []).map((z) => ({
    zone: `Zone ${z.id}`,
    need: z.need?.[resourceMetric] ?? 0,
    allocated: z.allocated?.[resourceMetric] ?? 0,
  }));

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Command Dashboard</h1>
          </div>
          <p className="page-description">
            {scenario.basinName} · Updated: {scenario.updatedAt}
          </p>
        </div>

        <div className="page-header-actions">
          {availableScenarios.length > 0 && (
            <select
              aria-label="Select simulated disaster scenario"
              className="select-input"
              style={{ width: 'auto', minWidth: 220 }}
              value={scenario.id}
              onChange={handleScenarioChange}
            >
              {availableScenarios.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.title}
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => fetchScenario(scenario.id)}
            aria-label="Refresh scenario data"
          >
            <RefreshCw size={15} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {/* Gradient Hero Welcome Banner with Goal Input + Generate Plan */}
      <section className="hero-banner" aria-label="Mission goal and plan generator">
        <div>
          <h2 className="hero-banner__title" style={{ marginTop: 0 }}>
            Coordinate flood relief with deterministic precision.
          </h2>
          <p className="hero-banner__sub">
            The engine calculates every demand, route, allocation and safety check; specialist AI agents review and explain the plan before human sign-off.
          </p>

          <div className="hero-goal-form">
            <label htmlFor="dashboard-goal-input" className="sr-only">
              Operator Goal (Plain Language)
            </label>
            <input
              id="dashboard-goal-input"
              type="text"
              className="hero-goal-input"
              value={goalText}
              onChange={(e) => setGoalText(e.target.value)}
              maxLength={500}
              placeholder="Prepare a relief plan for the flood"
            />
            <button
              type="button"
              className="btn btn-hero"
              onClick={handleGeneratePlan}
              disabled={isRunActive}
            >
              <Play size={16} />
              <span>{isRunActive ? `Running (${elapsedSec.toFixed(1)}s)...` : 'Generate plan'}</span>
            </button>
          </div>
        </div>

        <div className="hero-banner__graphic">
          <ReliefGridHeroGraphic />
        </div>
      </section>

      {activePlan && (
        <ApprovalBanner
          planName={activePlan.name}
          status={latestRun?.status || activePlan.status}
          approvalState={latestRun?.approval_state}
        />
      )}

      {/* Four Pastel Stat Cards */}
      <div className="stats-grid">
        <StatCard
          tone="blue"
          label="Affected population"
          value={totalPop.toLocaleString()}
          hint={`Across ${scenario.zones.length} flood zones`}
          icon={Users}
        />
        <StatCard
          tone="amber"
          label="Zones affected"
          value={scenario.zones.length}
          hint={`${criticalZones} Critical · ${highZones} High · ${mediumZones} Medium`}
          icon={MapPin}
        />
        <StatCard
          tone="rose"
          label="Critical & high alerts"
          value={criticalAlerts}
          hint={`${scenario.alerts.length} total situation alerts`}
          icon={AlertTriangle}
        />
        <StatCard
          tone="teal"
          label="Warehouses active"
          value={`${activeWarehousesList.length} / ${scenario.warehouses.length}`}
          hint={`${totalActiveWater.toLocaleString()} active water units available`}
          icon={Warehouse}
        />
      </div>

      {/* Map + Alerts + Live Signals */}
      <div className="two-col-grid" style={{ marginBottom: 24 }}>
        <section className="card">
          <div className="card-header">
            <div>
              <h2 className="card-title">Basin Situation Map</h2>
              <p className="card-subtitle">
                {activePlan
                  ? 'Zones coloured by priority from the latest agent run; grey lines are open routes and red dashed lines are closed.'
                  : 'Zones shown in neutral slate until an agent plan is generated; grey lines are open routes and red dashed lines are closed.'}
              </p>
            </div>
          </div>
          <ZoneMap scenario={scenario} planZones={activePlan?.zones} />
        </section>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <section className="card">
            <div className="card-header">
              <div>
                <h2 className="card-title">Incoming Situation Alerts</h2>
                <p className="card-subtitle">{scenario.simulationNotice}</p>
              </div>
            </div>

            {scenario.alerts.length === 0 ? (
              <EmptyState
                title="No active alerts"
                description="All monitored gauges and routes are operating within normal thresholds."
              />
            ) : (
              <div className="alert-list">
                {scenario.alerts.map((alert) => (
                  <article key={alert.id} className="alert-item">
                    <div className="alert-item__top">
                      <PriorityBadge level={alert.severity} />
                      <span className="alert-item__time">{alert.timestamp}</span>
                    </div>
                    <h3 className="alert-item__title">{alert.title}</h3>
                    <p className="alert-item__detail">{alert.detail}</p>
                  </article>
                ))}
              </div>
            )}
          </section>

          {weather && (
            <section className="card">
              <div className="card-header" style={{ marginBottom: 10 }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <CloudRain size={18} color="#0F766E" aria-hidden="true" />
                  <h2 className="card-title">Live Signals (Open-Meteo)</h2>
                </div>
                <span className={`status-chip ${weather.available ? 'status-chip--live' : 'status-chip--amber'}`}>
                  <span className="status-chip__dot" aria-hidden="true" />
                  <span>{weather.available ? 'Live data' : 'Unavailable'}</span>
                </span>
              </div>
              {weather.available ? (
                <div style={{ fontSize: 13, color: '#475569', lineHeight: 1.65 }}>
                  <div>
                    Precipitation: <strong style={{ color: '#0F172A' }}>{weather.precipitationMm} mm</strong> · Rain:{' '}
                    <strong style={{ color: '#0F172A' }}>{weather.rainMm} mm</strong> · Wind:{' '}
                    <strong style={{ color: '#0F172A' }}>{weather.windSpeedKmh} km/h</strong>
                  </div>
                  {riverDischarge?.available && riverDischarge?.data && (
                    <div style={{ marginTop: 4, display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 8 }}>
                      <span>
                        River discharge:{' '}
                        <strong style={{ color: '#0F172A' }}>
                          {riverDischarge.data.todayDischarge ?? 'N/A'} {riverDischarge.data.unit}
                        </strong>{' '}
                        (7d peak:{' '}
                        <strong style={{ color: '#0F172A' }}>
                          {riverDischarge.data.peak7DayDischarge ?? 'N/A'} {riverDischarge.data.unit}
                        </strong>
                        )
                      </span>
                      <span className="status-chip status-chip--live">
                        <span className="status-chip__dot" aria-hidden="true" />
                        <span>Live data</span>
                      </span>
                    </div>
                  )}
                  <div style={{ marginTop: 4, fontSize: 12 }}>
                    {weather.contextNote || 'Live weather & river discharge are background context only.'}
                  </div>
                </div>
              ) : (
                <p style={{ margin: 0, fontSize: 13, color: '#64748B' }}>
                  Live weather unavailable; planning continued using scenario gauges.
                </p>
              )}
            </section>
          )}
        </div>
      </div>

      {/* Need vs Allocated by Zone Chart Panel */}
      <section className="card">
        <div className="card-header">
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            <BarChart3 size={18} color="#0F766E" aria-hidden="true" />
            <div>
              <h2 className="card-title">Need vs Allocated by zone</h2>
              <p className="card-subtitle">
                Compare 48-hour predicted need against verified allocated supply per zone.
              </p>
            </div>
          </div>

          <select
            aria-label="Resource metric for chart"
            className="select-input"
            style={{ width: 'auto', minWidth: 140 }}
            value={resourceMetric}
            onChange={(e) => setResourceMetric(e.target.value)}
          >
            <option value="water">Water</option>
            <option value="food">Food</option>
            <option value="medical">Medical</option>
          </select>
        </div>

        {!chartData.length ? (
          <EmptyState
            title="No plan yet, generate one"
            description="Generate an agent plan above to compare Need vs Allocated quantities across every zone."
            actionLabel="Generate plan"
            onAction={handleGeneratePlan}
          />
        ) : (
          <div style={{ width: '100%', height: 280 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData} margin={{ top: 8, right: 12, left: -8, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="zone" tick={{ fontSize: 12, fill: '#475569' }} />
                <YAxis tick={{ fontSize: 12, fill: '#475569' }} />
                <Tooltip />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="need" name="Predicted need" fill="#94A3B8" radius={[6, 6, 0, 0]} />
                <Bar dataKey="allocated" name="Allocated" fill="#0F766E" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </section>
    </div>
  );
}
