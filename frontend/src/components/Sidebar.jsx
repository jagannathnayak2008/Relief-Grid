import React from 'react';
import { NavLink, Link } from 'react-router-dom';
import {
  LayoutDashboard,
  Cpu,
  BarChart3,
  Package,
  SlidersHorizontal,
  FileText,
  X,
} from 'lucide-react';

export const NAV_GROUPS = [
  {
    group: 'Command',
    items: [
      { to: '/dashboard', label: 'Command Dashboard', shortLabel: 'Dashboard', icon: LayoutDashboard },
      { to: '/agents', label: 'Agent Control Centre', shortLabel: 'Agents', icon: Cpu },
    ],
  },
  {
    group: 'Analysis',
    items: [
      { to: '/demand', label: 'Demand & Priority', shortLabel: 'Demand', icon: BarChart3 },
      { to: '/resources', label: 'Resources & Logistics', shortLabel: 'Resources', icon: Package },
      { to: '/what-if', label: 'What-if Simulator', shortLabel: 'What-if', icon: SlidersHorizontal },
    ],
  },
  {
    group: 'Records',
    items: [
      { to: '/reports', label: 'Reports & History', shortLabel: 'Reports', icon: FileText },
    ],
  },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items);

export default function Sidebar({ mobileOpen, onCloseMobile }) {
  return (
    <>
      <div
        className={`drawer-backdrop ${mobileOpen ? 'open' : ''}`}
        onClick={onCloseMobile}
        aria-hidden="true"
      />

      <aside className={`sidebar ${mobileOpen ? 'open' : ''}`} aria-label="Primary navigation">
        <div className="sidebar-brand" style={{ justifyContent: 'space-between' }}>
          <Link to="/" className="header-left" onClick={onCloseMobile}>
            <span className="sidebar-logo">
              <img src="/brand/reliefgrid-logo.png" alt="ReliefGrid logo" width="40" height="40" />
            </span>
            <div>
              <div className="sidebar-brand-title">ReliefGrid</div>
              <div className="sidebar-brand-sub">Disaster Intelligence</div>
            </div>
          </Link>
          {mobileOpen && (
            <button
              type="button"
              className="mobile-menu-btn"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
            >
              <X size={18} />
            </button>
          )}
        </div>

        <nav className="sidebar-nav">
          {NAV_GROUPS.map((grp) => (
            <div key={grp.group} className="sidebar-group">
              <div className="sidebar-group-label">{grp.group}</div>
              {grp.items.map(({ to, label, icon: Icon }) => (
                <NavLink
                  key={to}
                  to={to}
                  onClick={onCloseMobile}
                  className={({ isActive }) => `sidebar-link ${isActive ? 'active' : ''}`}
                >
                  <Icon size={18} aria-hidden="true" />
                  <span>{label}</span>
                </NavLink>
              ))}
            </div>
          ))}
        </nav>

        <div className="sidebar-footer">
          <div style={{ fontWeight: 700, color: '#0F172A', marginBottom: 4 }}>
            Human-in-the-loop active
          </div>
          <div>Engine calculates · AI explains · Humans approve.</div>
        </div>
      </aside>

      <nav className="mobile-bottom-nav" aria-label="Quick navigation">
        {NAV_ITEMS.map(({ to, shortLabel, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) => `mobile-bottom-link ${isActive ? 'active' : ''}`}
          >
            <Icon size={17} aria-hidden="true" />
            <span>{shortLabel}</span>
          </NavLink>
        ))}
      </nav>
    </>
  );
}
