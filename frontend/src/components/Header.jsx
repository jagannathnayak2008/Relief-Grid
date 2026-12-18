import React from 'react';
import { Menu, Server, UserCheck, History } from 'lucide-react';
import SimulatedBadge from './SimulatedBadge';
import { isMockMode } from '../api';

export default function Header({
  onOpenMobileMenu,
  activePlanName,
  planStatus,
  backendHealth,
  isSavedRun = false,
  hasSavedRun = false,
  onLoadSavedRun,
}) {
  const apiConnected = backendHealth?.status === 'ok';
  const apiChecking = backendHealth?.checking;
  const mockActive = isMockMode();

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
        <div className="header-tagline">
          From disaster information to intelligent action.
        </div>
      </div>

      <div className="header-actions">
        {mockActive && (
          <span
            style={{
              fontSize: 12,
              fontWeight: 600,
              color: '#FDE68A',
              background: '#78350F',
              border: '1px solid #B45309',
              padding: '4px 10px',
              borderRadius: 999,
              whiteSpace: 'nowrap',
            }}
          >
            Sample data
          </span>
        )}

        {hasSavedRun && onLoadSavedRun && (
          <button
            type="button"
            onClick={onLoadSavedRun}
            title="Restore last successful run from browser storage"
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: 5,
              fontSize: 12,
              color: '#E2E8F0',
              background: '#122B4E',
              border: '1px solid #2A4D7F',
              padding: '4px 10px',
              borderRadius: 999,
              cursor: 'pointer',
              whiteSpace: 'nowrap',
            }}
          >
            <History size={12} aria-hidden="true" />
            <span>Load last saved run</span>
          </button>
        )}

        <span
          title={
            apiChecking
              ? 'Checking FastAPI backend health'
              : apiConnected
              ? `Connected to ${backendHealth.service} (${backendHealth.supabaseStatus})`
              : backendHealth?.error || 'Backend unreachable'
          }
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 6,
            fontSize: 12,
            color: apiConnected ? '#A7F3D0' : apiChecking ? '#CBD5E1' : '#FECACA',
            background: '#122B4E',
            border: `1px solid ${
              apiConnected ? 'rgba(52, 211, 153, 0.35)' : apiChecking ? '#1E3A63' : 'rgba(248, 113, 113, 0.45)'
            }`,
            padding: '4px 10px',
            borderRadius: 999,
            whiteSpace: 'nowrap',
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
            style={{
              fontSize: 12,
              color: isSavedRun ? '#FDE68A' : '#CBD5E1',
              background: '#122B4E',
              border: `1px solid ${isSavedRun ? '#B45309' : '#1E3A63'}`,
              padding: '4px 10px',
              borderRadius: 999,
              whiteSpace: 'nowrap',
            }}
          >
            {isSavedRun ? 'Saved run · ' : ''}
            {activePlanName.split('—')[0].trim()} · {planStatus}
          </span>
        )}

        <span
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: 5,
            fontSize: 12,
            color: '#CBD5E1',
            whiteSpace: 'nowrap',
          }}
          className="header-tagline"
        >
          <UserCheck size={13} aria-hidden="true" />
          <span>Ops Commander</span>
        </span>

        <SimulatedBadge dark />
      </div>
    </header>
  );
}
