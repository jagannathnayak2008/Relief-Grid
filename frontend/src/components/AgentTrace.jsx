import React from 'react';
import PriorityBadge from './PriorityBadge';

export default function AgentTrace({ trace = [] }) {
  if (!trace.length) return null;

  return (
    <div className="trace-timeline" aria-label="Agent tool execution timeline">
      {trace.map((item) => {
        const status = item.status || 'done';
        const badgeLevel =
          status === 'done'
            ? 'Low'
            : status === 'retried'
            ? 'Medium'
            : 'Critical';

        const argsStr =
          item.arguments && Object.keys(item.arguments).length > 0
            ? JSON.stringify(item.arguments)
            : '{}';

        const formatSec = (ms) => `${(Number(ms || 0) / 1000).toFixed(1)} s`;
        const timingLabel = item.tool
          ? `tool ${formatSec(item.duration_ms ?? 0)} · agent ${formatSec(item.agentDurationMs ?? item.duration_ms ?? 0)}`
          : `step ${formatSec(item.duration_ms ?? 0)} · agent ${formatSec(item.agentDurationMs ?? item.duration_ms ?? 0)}`;

        return (
          <div key={`${item.step}-${item.agent}-${item.tool || 'note'}`} className="trace-item">
            <span
              className="trace-dot"
              style={{
                backgroundColor:
                  status === 'done'
                    ? '#0F766E'
                    : status === 'retried'
                    ? '#F59E0B'
                    : '#DC2626',
              }}
              aria-hidden="true"
            />
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                gap: 8,
                flexWrap: 'wrap',
              }}
            >
              <div style={{ fontWeight: 700, fontSize: 14, color: '#0F172A' }}>
                {item.step}. {item.agent} — <code>{item.tool || 'reasoning'}()</code>
                {item.review_round ? ` · Round ${item.review_round}` : ''}
              </div>
              <PriorityBadge
                level={badgeLevel}
                label={`${status} (${timingLabel})`}
              />
            </div>
            <div style={{ fontSize: 12, color: '#64748B', marginTop: 2 }}>
              <strong>Args:</strong> <code>{argsStr}</code> · <span>{item.timestamp}</span>
            </div>
            {item.note && (
              <div style={{ fontSize: 13, color: '#1E3A63', marginTop: 4 }}>
                <strong>
                  {item.noteSource === 'system' || item.agent === 'deterministic_plan_builder'
                    ? 'System note:'
                    : 'Plan / Note (Gemini):'}
                </strong>{' '}
                {item.note}
              </div>
            )}
            {item.observation && (
              <div style={{ fontSize: 13, color: '#0F766E', marginTop: 2 }}>
                <strong>Observation:</strong> {item.observation}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
