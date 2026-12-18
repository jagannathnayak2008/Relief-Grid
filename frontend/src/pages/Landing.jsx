import React from 'react';
import { Link } from 'react-router-dom';
import {
  ShieldAlert,
  ArrowRight,
  Radar,
  TrendingUp,
  PackageCheck,
  Truck,
  Activity,
  ShieldCheck,
} from 'lucide-react';
import SimulatedBadge from '../components/SimulatedBadge';

const SPECIALISTS = [
  {
    name: 'Disaster Intelligence',
    color: '#1D5FA8',
    icon: Radar,
    summary: 'Maps flood depth gauges, affected zones, shelter capacity, and road closures in real time.',
  },
  {
    name: 'Demand Prediction',
    color: '#0284C7',
    icon: TrendingUp,
    summary: 'Forecasts 48-hour potable water, food pack, and medical kit requirements per zone.',
  },
  {
    name: 'Priority Assessment',
    color: '#C62828',
    icon: ShieldAlert,
    summary: 'Ranks affected zones using transparent weighted factors and audits allocation fairness.',
  },
  {
    name: 'Resource Allocation',
    color: '#E65100',
    icon: PackageCheck,
    summary: 'Distributes limited depot stock across ranked zones while preserving an emergency reserve.',
  },
  {
    name: 'Logistics',
    color: '#2E7D32',
    icon: Truck,
    summary: 'Plans open convoy corridors, calculates ETAs, and tracks simulated dispatch progress.',
  },
  {
    name: 'Monitoring',
    color: '#6D28D9',
    icon: Activity,
    summary: 'Event-triggered watchdog that detects disruptions and recomputes contingency plans.',
  },
];

export default function Landing() {
  return (
    <div className="landing-page">
      <section className="landing-hero">
        <div className="landing-hero-inner">
          <div
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: 12,
              marginBottom: 28,
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
              <span className="sidebar-logo" aria-hidden="true">
                <ShieldAlert size={20} />
              </span>
              <span style={{ fontSize: 18, fontWeight: 700 }}>ReliefGrid</span>
            </div>
            <SimulatedBadge dark label="Simulated data · Illustrative values only" />
          </div>

          <h1
            style={{
              margin: '0 0 12px 0',
              fontSize: 'clamp(28px, 4vw, 42px)',
              lineHeight: 1.15,
              letterSpacing: '-0.02em',
              maxWidth: '22ch',
            }}
          >
            From disaster information to intelligent action.
          </h1>
          <p
            style={{
              margin: '0 0 24px 0',
              fontSize: 16,
              color: '#CBD5E1',
              maxWidth: '64ch',
            }}
          >
            ReliefGrid coordinates a Master Coordinator and 6 specialist AI agents to analyse flood zones, estimate supply demand, allocate constrained relief stocks, plan convoy routes, and replan rapidly when conditions change — with mandatory human approval at every step.
          </p>

          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <Link to="/dashboard" className="btn btn-primary" style={{ padding: '12px 20px', fontSize: 15 }}>
              <span>Launch dashboard</span>
              <ArrowRight size={17} />
            </Link>
          </div>
        </div>
      </section>

      <main className="landing-content">
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            flexWrap: 'wrap',
            gap: 12,
            marginBottom: 20,
          }}
        >
          <div>
            <h2 style={{ margin: 0, fontSize: 22, color: '#0B1F3A' }}>
              Multi-Agent Relief Architecture
            </h2>
            <p style={{ margin: '4px 0 0 0', fontSize: 14, color: '#475569' }}>
              Six specialist agents guided by the Master Coordinator and gated by authorised human review.
            </p>
          </div>
          <div style={{ display: 'inline-flex', alignItems: 'center', gap: 6, fontSize: 13, color: '#1D5FA8', fontWeight: 600 }}>
            <ShieldCheck size={17} />
            <span>Human-in-the-loop required</span>
          </div>
        </div>

        <div className="three-col-grid">
          {SPECIALISTS.map((agent) => {
            const Icon = agent.icon;
            return (
              <article key={agent.name} className="card">
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 }}>
                  <span
                    className="agent-icon-box"
                    style={{ backgroundColor: agent.color }}
                    aria-hidden="true"
                  >
                    <Icon size={19} />
                  </span>
                  <h3 style={{ margin: 0, fontSize: 16, color: '#0B1F3A' }}>{agent.name}</h3>
                </div>
                <p style={{ margin: 0, fontSize: 14, color: '#475569' }}>{agent.summary}</p>
              </article>
            );
          })}
        </div>
      </main>
    </div>
  );
}
