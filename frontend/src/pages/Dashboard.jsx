import React from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Users,
  MapPin,
  AlertTriangle,
  Warehouse,
  Play,
  RefreshCw,
} from 'lucide-react';
import { usePlan } from '../context/PlanContext';
import SimulatedBadge from '../components/SimulatedBadge';
import StatCard from '../components/StatCard';
import ZoneMap from '../components/ZoneMap';
import PriorityBadge from '../components/PriorityBadge';
import ApprovalBanner from '../components/ApprovalBanner';
import Skeleton from '../components/Skeleton';
import EmptyState from '../components/EmptyState';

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
    runLoading,
    startAgentRun,
  } = usePlan();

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
              <SimulatedBadge />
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
            <SimulatedBadge />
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
        description="Load the simulated flood scenario to inspect affected zones and routes."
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

  return (
    <div>
      <div className="page-header">
        <div>
          <div className="page-title-row">
            <h1 className="page-title">Command Dashboard</h1>
            <SimulatedBadge />
          </div>
          <p className="page-description">
            Disaster Intelligence synthesises flood severity, population exposure, warehouse stock, and road access across {scenario.basinName}. Updated: {scenario.updatedAt}.
          </p>
        </div>

        <div className="page-header-actions">
          {availableScenarios.length > 0 && (
            <select
              aria-label="Select simulated disaster scenario"
              className="select-input"
              style={{ width: 'auto', minWidth: 230 }}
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
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleGeneratePlan}
            disabled={runLoading}
          >
            <Play size={16} />
            <span>{runLoading ? 'Running agents...' : 'Generate plan'}</span>
          </button>
        </div>
      </div>

      <section className="card" style={{ marginBottom: 20 }}>
        <label htmlFor="dashboard-goal-input" className="control-label">
          Operator Goal (Plain Language)
        </label>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          <input
            id="dashboard-goal-input"
            type="text"
            className="select-input"
            style={{ flex: 1, minWidth: 240 }}
            value={goalText}
            onChange={(e) => setGoalText(e.target.value)}
            maxLength={500}
            placeholder="Prepare a relief plan for the flood"
          />
          <button
            type="button"
            className="btn btn-primary"
            onClick={handleGeneratePlan}
            disabled={runLoading}
          >
            <Play size={15} />
            <span>{runLoading ? 'Starting...' : 'Generate plan'}</span>
          </button>
        </div>
      </section>

      {activePlan && (
        <ApprovalBanner
          planName={activePlan.name}
          status={latestRun?.status || activePlan.status}
          approvalState={latestRun?.approval_state}
        />
      )}

      <div className="stats-grid">
        <StatCard
          label="Affected population"
          value={totalPop.toLocaleString()}
          hint={`Across ${scenario.zones.length} flood zones (simulated)`}
          icon={Users}
          iconBg="#EBF3FC"
          iconColor="#1D5FA8"
        />
        <StatCard
          label="Zones affected"
          value={scenario.zones.length}
          hint={`${criticalZones} Critical · ${highZones} High · ${mediumZones} Medium`}
          icon={MapPin}
          iconBg="#FFF3E0"
          iconColor="#E65100"
        />
        <StatCard
          label="Critical & high alerts"
          value={criticalAlerts}
          hint={`${scenario.alerts.length} total situation alerts`}
          icon={AlertTriangle}
          iconBg="#FDECEA"
          iconColor="#C62828"
        />
        <StatCard
          label="Warehouses active"
          value={`${activeWarehousesList.length} / ${scenario.warehouses.length}`}
          hint={`${totalActiveWater.toLocaleString()} active water units available`}
          icon={Warehouse}
          iconBg="#E8F5E9"
          iconColor="#2E7D32"
        />
      </div>

      <div className="two-col-grid">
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
      </div>
    </div>
  );
}
