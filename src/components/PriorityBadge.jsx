import React from 'react';

const LEVEL_MAP = {
  critical: 'critical',
  high: 'high',
  medium: 'medium',
  moderate: 'medium',
  low: 'low',
};

export default function PriorityBadge({ level = 'Medium', label }) {
  const normalized = String(level).toLowerCase();
  const variant = LEVEL_MAP[normalized] || 'medium';

  return (
    <span className={`priority-badge priority-badge--${variant}`}>
      <span className="priority-badge__dot" aria-hidden="true" />
      <span>{label || level}</span>
    </span>
  );
}
