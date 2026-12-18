import React, { useState } from 'react';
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
import PriorityBadge from './PriorityBadge';

const WEIGHTS = [
  { key: 'severity', label: 'Flood Severity', weight: 40, color: '#DC2626' },
  { key: 'population', label: 'Affected Population', weight: 30, color: '#0B3C5D' },
  { key: 'vulnerability', label: 'Social Vulnerability', weight: 20, color: '#EA580C' },
  { key: 'access', label: 'Access Isolation', weight: 10, color: '#0F766E' },
];

export default function WhyScorePanel({ zone, allZones = [], fairness = null }) {
  const [tab, setTab] = useState('factors');

  if (!zone) {
    return (
      <aside className="card">
        <h2 className="card-title">Why this score?</h2>
        <p className="card-subtitle">
          Select any zone row in the table to inspect Priority Assessment factor weights and fairness coverage.
        </p>
      </aside>
    );
  }

  const coverageMap = fairness?.coverageByZone || {};
  const fairnessData = allZones.map((z) => {
    const covEntry = coverageMap[z.id];
    const overallPct = covEntry
      ? Math.round((covEntry.overallCoverage ?? 0) * 100)
      : z.need?.water > 0
      ? Math.round((z.allocated.water / z.need.water) * 100)
      : 0;
    const waterPct = covEntry?.byResource
      ? Math.round((covEntry.byResource.water ?? 0) * 100)
      : z.need?.water > 0
      ? Math.round((z.allocated.water / z.need.water) * 100)
      : 0;
    return {
      zone: `Zone ${z.id}`,
      overallCoveragePct: overallPct,
      waterCoveragePct: waterPct,
    };
  });

  return (
    <aside className="card" aria-label="Zone score explanation and fairness check">
      <div className="card-header" style={{ marginBottom: 12 }}>
        <div>
          <h2 className="card-title">Why this score? — {zone.name}</h2>
          <p className="card-subtitle">
            Rank #{zone.rank} · Composite Score <strong>{zone.score}/100</strong> · Confidence {zone.confidence}%
          </p>
        </div>
        <PriorityBadge level={zone.severity} />
      </div>

      <div className="tabs-row" role="tablist" aria-label="Score explanation tabs">
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'factors'}
          className={`tab-btn ${tab === 'factors' ? 'active' : ''}`}
          onClick={() => setTab('factors')}
        >
          Factor weights
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={tab === 'fairness'}
          className={`tab-btn ${tab === 'fairness' ? 'active' : ''}`}
          onClick={() => setTab('fairness')}
        >
          Fairness
        </button>
      </div>

      {tab === 'factors' ? (
        <div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12, marginBottom: 16 }}>
            {WEIGHTS.map((w) => {
              const raw = zone.factors?.[w.key] ?? zone.score;
              const contribution = Math.round((raw * w.weight) / 100);
              return (
                <div key={w.key}>
                  <div
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      fontSize: 13,
                      marginBottom: 4,
                    }}
                  >
                    <span style={{ fontWeight: 600, color: '#0B1F3A' }}>
                      {w.label} ({w.weight}%)
                    </span>
                    <span style={{ color: '#475569' }}>
                      {raw}/100 (+{contribution} pts)
                    </span>
                  </div>
                  <div className="score-bar-track" style={{ height: 10 }}>
                    <div
                      className="score-bar-fill"
                      style={{ width: `${raw}%`, backgroundColor: w.color }}
                    />
                  </div>
                </div>
              );
            })}
          </div>

          <div style={{ borderTop: '1px solid #E2E8F0', paddingTop: 12 }}>
            <div style={{ fontSize: 13, fontWeight: 700, color: '#0B1F3A', marginBottom: 6 }}>
              Factor rationale
            </div>
            <ul style={{ margin: 0, paddingLeft: 18, fontSize: 13, color: '#475569' }}>
              {(zone.reasons || []).map((reason, idx) => (
                <li key={idx} style={{ marginBottom: 4 }}>
                  {reason}
                </li>
              ))}
            </ul>
          </div>
        </div>
      ) : (
        <div>
          <p style={{ margin: '0 0 10px 0', fontSize: 13, color: '#475569' }}>
            Coverage per zone (%) from the backend fairness engine. Min:{' '}
            <strong>{Math.round((fairness?.minCoverage ?? 0) * 100)}%</strong> · Avg:{' '}
            <strong>{Math.round((fairness?.averageCoverage ?? 0) * 100)}%</strong> · Max:{' '}
            <strong>{Math.round((fairness?.maxCoverage ?? 0) * 100)}%</strong> · Gap:{' '}
            <strong>{Math.round((fairness?.gap ?? 0) * 100)}%</strong>
          </p>
          <div style={{ width: '100%', height: 240 }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={fairnessData} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" />
                <XAxis dataKey="zone" tick={{ fontSize: 12 }} />
                <YAxis unit="%" domain={[0, 100]} tick={{ fontSize: 12 }} />
                <Tooltip formatter={(val) => `${val}%`} />
                <Legend wrapperStyle={{ fontSize: 12 }} />
                <Bar dataKey="overallCoveragePct" name="Overall coverage (%)" fill="#0F766E" radius={[6, 6, 0, 0]} />
                <Bar dataKey="waterCoveragePct" name="Water coverage (%)" fill="#0B3C5D" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}
    </aside>
  );
}
