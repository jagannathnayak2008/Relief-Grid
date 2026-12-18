import React from 'react';
import { FlaskConical } from 'lucide-react';

export default function SimulatedBadge({ dark = false, label = 'Simulated data' }) {
  return (
    <span
      className={`simulated-badge ${dark ? 'simulated-badge--dark' : ''}`}
      title="Illustrative simulation values, not real disaster data"
    >
      <FlaskConical size={13} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
