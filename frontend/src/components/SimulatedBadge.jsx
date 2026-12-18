import React from 'react';
import { FlaskConical } from 'lucide-react';

export default function SimulatedBadge({ dark = false, label = 'Simulated scenario' }) {
  return (
    <span
      className={`simulated-badge ${dark ? 'simulated-badge--dark' : ''}`}
      title="Simulated scenario for demonstration. Not real disaster data."
    >
      <FlaskConical size={13} aria-hidden="true" />
      <span>{label}</span>
    </span>
  );
}
