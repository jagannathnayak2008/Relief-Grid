import React, { useState } from 'react';
import {
  Cpu,
  Radar,
  TrendingUp,
  ShieldAlert,
  PackageCheck,
  Truck,
  Activity,
  ChevronDown,
  ChevronUp,
  Loader2,
  CheckCircle2,
  AlertCircle,
  Clock,
} from 'lucide-react';

const AGENT_STYLE_MAP = {
  orchestrator_planner: { label: 'Master Orchestrator (Planner)', color: '#0B3C5D', icon: Cpu },
  disaster_intelligence_agent: { label: 'Disaster Intelligence', color: '#0F766E', icon: Radar },
  demand_agent: { label: 'Demand Prediction', color: '#0284C7', icon: TrendingUp },
  priority_agent: { label: 'Priority Assessment', color: '#DC2626', icon: ShieldAlert },
  logistics_agent: { label: 'Logistics', color: '#16A34A', icon: Truck },
  allocation_agent: { label: 'Resource Allocation', color: '#EA580C', icon: PackageCheck },
  review_agent: { label: 'Review & Monitoring', color: '#0F766E', icon: Activity },
  orchestrator_reporter: { label: 'Master Orchestrator (Report)', color: '#0B3C5D', icon: Cpu },
  deterministic_plan_builder: { label: 'Deterministic Fallback Engine', color: '#475569', icon: Cpu },
};

export default function AgentCard({ stepItem }) {
  const [expanded, setExpanded] = useState(false);
  const meta = AGENT_STYLE_MAP[stepItem.agent] || {
    label: stepItem.agent,
    color: '#1D5FA8',
    icon: Activity,
  };
  const Icon = meta.icon;
  const status = stepItem.status || 'done';

  const StatusIcon =
    status === 'running'
      ? Loader2
      : status === 'done'
      ? CheckCircle2
      : status === 'failed'
      ? AlertCircle
      : Clock;

  const argsSummary =
    stepItem.arguments && Object.keys(stepItem.arguments).length > 0
      ? Object.entries(stepItem.arguments)
          .map(([k, v]) => `${k}=${JSON.stringify(v)}`)
          .join(', ')
      : 'session_state';

  const formatSec = (ms) => `${(Number(ms || 0) / 1000).toFixed(1)} s`;
  const toolDurationLabel = formatSec(stepItem.duration_ms ?? 0);
  const agentDurationLabel = formatSec(stepItem.agentDurationMs ?? stepItem.duration_ms ?? 0);
  const timingSummary = stepItem.tool
    ? `tool ${toolDurationLabel} · agent ${agentDurationLabel}`
    : `step ${toolDurationLabel} · agent ${agentDurationLabel}`;

  return (
    <article className={`agent-card ${status === 'running' ? 'agent-card--running' : ''}`}>
      <div className="agent-card__head">
        <div className="agent-card__identity">
          <span
            className="agent-icon-box"
            style={{ backgroundColor: meta.color }}
            aria-hidden="true"
          >
            <Icon size={20} />
          </span>
          <div>
            <div style={{ fontWeight: 700, fontSize: 15, color: '#0F172A' }}>
              Step {stepItem.step}: {meta.label}
            </div>
            <div style={{ fontSize: 12, color: '#64748B' }}>
              {stepItem.review_round ? `Round ${stepItem.review_round}` : 'Sequential Pipeline'}
            </div>
          </div>
        </div>

        <span className={`agent-status-pill agent-status-pill--${status === 'failed' ? 'error' : status}`}>
          <StatusIcon size={13} aria-hidden="true" />
          <span>{status}</span>
        </span>
      </div>

      {stepItem.note && (
        <p style={{ margin: 0, fontSize: 13, color: '#1E3A63' }}>
          <strong>
            {stepItem.noteSource === 'system' || stepItem.agent === 'deterministic_plan_builder'
              ? 'System note:'
              : 'Plan / Note (Gemini):'}
          </strong>{' '}
          {stepItem.note}
        </p>
      )}

      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
          gap: 8,
          fontSize: 12,
          paddingTop: 4,
        }}
      >
        <div>
          <span style={{ color: '#64748B' }}>Tool: </span>
          <code style={{ fontWeight: 600, color: '#0B1F3A' }}>
            {stepItem.tool || 'LLM reasoning'}
          </code>
        </div>
        <div style={{ textAlign: 'right' }}>
          <span style={{ color: '#64748B' }}>Timing: </span>
          <strong>{timingSummary}</strong>
        </div>
      </div>

      <div className="code-snippet">
        <strong>Args:</strong> {argsSummary}
      </div>

      <div style={{ fontSize: 12, color: '#0F766E' }}>
        <strong>Observation:</strong> {stepItem.observation || '—'}
      </div>

      <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
        <button
          type="button"
          className="btn btn-secondary btn-sm"
          onClick={() => setExpanded((prev) => !prev)}
          aria-expanded={expanded}
        >
          {expanded ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
          <span>{expanded ? 'Hide details' : 'Step JSON'}</span>
        </button>
      </div>

      {expanded && (
        <pre className="code-snippet" style={{ margin: 0 }}>
          {JSON.stringify(stepItem, null, 2)}
        </pre>
      )}
    </article>
  );
}
