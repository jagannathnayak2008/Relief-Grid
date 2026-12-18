import React from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import {
  Menu,
  ArrowLeft,
  ChevronRight,
  Download,
  History,
  Server,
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
  hasSavedRun = false,
  onLoadSavedRun,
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
            style={{ width: 'auto', minWidth: 190, padding: '5px 10px', fontSize: 12 }}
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

        {mockActive ? (
          <span
            className="header-pill"
            style={{
              color: '#92400E',
              background: '#FEF3C7',
              borderColor: '#F59E0B',
            }}
          >
            Sample data
          </span>
        ) : (
          <span
            className="header-pill header-desktop-only"
            style={{
              color: '#0F766E',
              background: '#E6F6F4',
              borderColor: '#99F6E4',
            }}
          >
            Live data
          </span>
        )}

        {hasSavedRun && onLoadSavedRun && (
          <button
            type="button"
            className="header-pill header-pill--btn"
            onClick={onLoadSavedRun}
            title="Restore last successful run from browser storage"
          >
            <History size={13} aria-hidden="true" />
            <span className="header-desktop-only">Load last saved run</span>
          </button>
        )}

        <span
          className="header-pill"
          title={
            apiChecking
              ? 'Checking FastAPI backend health'
              : apiConnected
              ? `Connected to ${backendHealth.service} (${backendHealth.supabaseStatus})`
              : backendHealth?.error || 'Backend unreachable'
          }
          style={{
            color: apiConnected ? '#15803D' : apiChecking ? '#475569' : '#DC2626',
            background: apiConnected ? '#E8F5E9' : apiChecking ? '#F8FAFC' : '#FDEBEC',
            borderColor: apiConnected ? '#86EFAC' : apiChecking ? '#CBD5E1' : '#FECACA',
          }}
        >
          <Server size={12} aria-hidden="true" />
          <span>
            {apiChecking
              ? 'API: Checking...'
              : apiConnected
              ? 'API: Connected'
              : 'API: Offline'}
          </span>
        </span>

        {activePlanName && (
          <span
            className="header-pill header-desktop-only"
            style={{
              color: isSavedRun ? '#92400E' : '#0B3C5D',
              background: isSavedRun ? '#FEF3C7' : '#E8F0FE',
              borderColor: isSavedRun ? '#F59E0B' : '#BFDBFE',
            }}
          >
            {isSavedRun ? 'Saved run · ' : ''}
            {activePlanName.split('—')[0].trim()} · {planStatus}
          </span>
        )}

        <SimulatedBadge label="Simulated scenario" />

        <span className="header-pill header-desktop-only" title="Authorised human operator role">
          <span className="header-avatar" aria-hidden="true">OC</span>
          <span>Ops Commander</span>
        </span>
      </div>
    </header>
  );
}
