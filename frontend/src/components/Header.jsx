import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Menu,
  ArrowLeft,
  ChevronRight,
  Download,
} from 'lucide-react';
import SimulatedBadge from './SimulatedBadge';
import { isMockMode } from '../api';
import { downloadRunSituationReport } from '../utils/reportExport';

const BREADCRUMB_MAP = {
  '/dashboard': ['Command', 'Dashboard'],
  '/agents': ['Command', 'Agent Control Centre'],
  '/demand': ['Analysis', 'Demand & Priority'],
  '/resources': ['Analysis', 'Resources & Logistics'],
  '/what-if': ['Analysis', 'What-if Simulator'],
  '/reports': ['Records', 'Reports & History'],
};

export default function Header({
  onOpenMobileMenu,
  activePlanName,
  planStatus,
  backendHealth,
  isSavedRun = false,
  scenario,
  onSelectScenario,
  latestRun,
  onToast,
}) {
  const location = useLocation();
  const navigate = useNavigate();
  const apiConnected = backendHealth?.status === 'ok';
  const apiChecking = backendHealth?.checking;
  const mockActive = isMockMode();
  const isDegraded = Boolean(latestRun?.degraded || planStatus === 'degraded');
  const [groupLabel, pageLabel] = BREADCRUMB_MAP[location.pathname] || ['ReliefGrid', 'Workspace'];
  const availableScenarios = scenario?.availableScenarios || [];

  const handleDownloadReport = async () => {
    if (!latestRun?.plan) return;
    const filename = await downloadRunSituationReport(latestRun);
    if (filename) {
      onToast?.({
        type: 'success',
        title: 'Situation report downloaded',
        message: `Saved ${filename}`,
      });
    }
  };

  return (
    <header className="top-header">
      <div className="header-left">
        <button
          type="button"
          className="mobile-menu-btn"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
        >
          <Menu size={18} />
        </button>

        <button
          type="button"
          className="header-pill header-pill--btn"
          onClick={() => navigate(-1)}
          aria-label="Go back"
          title="Back to previous page"
        >
          <ArrowLeft size={14} aria-hidden="true" />
          <span className="header-desktop-only">Back</span>
        </button>

        <nav className="header-breadcrumb" aria-label="Breadcrumb">
          <span>{groupLabel}</span>
          <ChevronRight size={14} aria-hidden="true" />
          <strong>{pageLabel}</strong>
        </nav>
      </div>

      <div className="header-actions">
        {availableScenarios.length > 0 && onSelectScenario && (
          <select
            aria-label="Select simulated scenario"
            className="select-input header-desktop-only"
            style={{ width: 'auto', maxWidth: 185, padding: '4px 9px', fontSize: 12 }}
            value={scenario?.id || ''}
            onChange={(e) => onSelectScenario(e.target.value)}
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
          className="header-pill header-pill--btn"
          onClick={handleDownloadReport}
          disabled={!latestRun?.plan}
          title={
            latestRun?.plan
              ? 'Download situation report (.md) from current run'
              : 'Generate or load an agent run first to download a report'
          }
        >
          <Download size={13} aria-hidden="true" />
          <span className="header-desktop-only">Download situation report</span>
        </button>

        <div className="header-status-group" role="status" aria-label="System and plan status">
          {mockActive && (
            <span className="status-chip status-chip--amber">
              <span className="status-chip__dot" aria-hidden="true" />
              <span>Sample data</span>
            </span>
          )}

          <span
            className={`status-chip ${
              apiConnected
                ? 'status-chip--green'
                : apiChecking
                ? 'status-chip--neutral'
                : 'status-chip--danger'
            }`}
            title={
              apiChecking
                ? 'Checking FastAPI backend health'
                : apiConnected
                ? `Connected to ${backendHealth.service} (${backendHealth.supabaseStatus})`
                : backendHealth?.error || 'Backend unreachable'
            }
          >
            <span className="status-chip__dot" aria-hidden="true" />
            <span>
              {apiChecking
                ? 'API: Checking'
                : apiConnected
                ? 'API: Connected'
                : 'API: Offline'}
            </span>
          </span>

          {activePlanName && (
            <span
              className={`status-chip header-desktop-only ${
                isDegraded || isSavedRun
                  ? 'status-chip--amber'
                  : 'status-chip--neutral'
              }`}
              title={activePlanName}
            >
              <span className="status-chip__dot" aria-hidden="true" />
              <span>
                {isSavedRun ? 'Saved · ' : 'Plan: '}
                {planStatus || 'draft'}
              </span>
            </span>
          )}
        </div>

        <SimulatedBadge label="Simulated scenario" />

        <span className="header-pill header-desktop-only" title="Authorised human operator role">
          <span className="header-avatar" aria-hidden="true">OC</span>
          <span>Ops Commander</span>
        </span>
      </div>
    </header>
  );
}
