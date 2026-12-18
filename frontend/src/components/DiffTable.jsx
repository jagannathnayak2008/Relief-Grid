import React from 'react';
import { ArrowUpRight, ArrowDownRight, ArrowRight } from 'lucide-react';
import EmptyState from './EmptyState';

export default function DiffTable({ diff = [] }) {
  if (!diff.length) {
    return (
      <EmptyState
        title="No plan changes detected"
        description="Adjust one or more disruption controls and click Replan to inspect before-and-after differences."
      />
    );
  }

  return (
    <div className="table-wrap">
      <table className="data-table responsive-table">
        <thead>
          <tr>
            <th>Zone</th>
            <th>Changed Field</th>
            <th>Before (Plan A)</th>
            <th>After (Plan B)</th>
            <th>Impact</th>
          </tr>
        </thead>
        <tbody>
          {diff.map((row, idx) => {
            const isUp = row.direction === 'up';
            const isDown = row.direction === 'down';
            return (
              <tr key={`${row.zoneId}-${row.field}-${idx}`}>
                <td data-label="Zone">
                  <strong>{row.zoneName || `Zone ${row.zoneId}`}</strong>
                </td>
                <td data-label="Changed Field">{row.field}</td>
                <td data-label="Before">{row.from}</td>
                <td data-label="After">
                  <span className={isUp ? 'diff-up' : isDown ? 'diff-down' : ''}>
                    {row.to}
                  </span>
                </td>
                <td data-label="Impact">
                  {isUp && (
                    <span className="diff-up" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <ArrowUpRight size={15} /> Improved / Increased
                    </span>
                  )}
                  {isDown && (
                    <span className="diff-down" style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <ArrowDownRight size={15} /> Reduced / Delayed
                    </span>
                  )}
                  {!isUp && !isDown && (
                    <span style={{ color: '#1D5FA8', fontWeight: 600, display: 'inline-flex', alignItems: 'center', gap: 4 }}>
                      <ArrowRight size={15} /> Rerouted
                    </span>
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
