import React from 'react';
import PriorityBadge from './PriorityBadge';

export default function PlanTable({
  zones = [],
  selectedZoneId,
  onSelectZone,
  mode = 'priority',
}) {
  const handleKeyDown = (e, zone) => {
    if (!onSelectZone) return;
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      onSelectZone(zone);
    }
  };

  if (mode === 'allocation') {
    return (
      <div className="table-wrap">
        <table className="data-table responsive-table">
          <thead>
            <tr>
              <th>Zone</th>
              <th>Need (W/F/M)</th>
              <th>Allocated (W/F/M)</th>
              <th>Shortage (W/F/M)</th>
              <th>Source</th>
              <th>Route Status</th>
              <th>ETA</th>
            </tr>
          </thead>
          <tbody>
            {zones.map((z) => {
              const totalShortage = z.shortage.water + z.shortage.food + z.shortage.medical;
              return (
                <tr key={z.id}>
                  <td data-label="Zone">
                    <div style={{ fontWeight: 700, color: '#0B1F3A' }}>{z.name}</div>
                    <div style={{ fontSize: 12, color: '#64748B' }}>Rank #{z.rank}</div>
                  </td>
                  <td data-label="Need (W/F/M)">
                    {z.need.water} / {z.need.food} / {z.need.medical}
                  </td>
                  <td data-label="Allocated (W/F/M)">
                    <strong style={{ color: '#0B1F3A' }}>
                      {z.allocated.water} / {z.allocated.food} / {z.allocated.medical}
                    </strong>
                  </td>
                  <td data-label="Shortage (W/F/M)">
                    <span
                      style={{
                        color: totalShortage > 0 ? '#C62828' : '#2E7D32',
                        fontWeight: 600,
                      }}
                    >
                      {z.shortage.water} / {z.shortage.food} / {z.shortage.medical}
                    </span>
                  </td>
                  <td data-label="Source">{z.warehouse}</td>
                  <td data-label="Route Status">
                    <PriorityBadge
                      level={z.routeOpen ? 'Low' : 'Critical'}
                      label={z.routeOpen ? 'Open' : 'Inaccessible'}
                    />
                  </td>
                  <td data-label="ETA">
                    {z.routeOpen && z.etaMinutes != null ? `${z.etaMinutes} min` : 'Inaccessible'}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="table-wrap">
      <table className="data-table responsive-table">
        <thead>
          <tr>
            <th>Rank</th>
            <th>Zone</th>
            <th>Population</th>
            <th>Severity</th>
            <th>Vulnerability</th>
            <th>Predicted Needs (W/F/M)</th>
            <th>Priority Score</th>
            <th>Confidence</th>
          </tr>
        </thead>
        <tbody>
          {zones.map((z) => {
            const isSelected = selectedZoneId === z.id;
            const barColor =
              z.score >= 85
                ? '#C62828'
                : z.score >= 70
                ? '#E65100'
                : z.score >= 50
                ? '#F9A825'
                : '#2E7D32';

            return (
              <tr
                key={z.id}
                className={`${onSelectZone ? 'clickable-row' : ''} ${
                  isSelected ? 'selected-row' : ''
                }`}
                onClick={onSelectZone ? () => onSelectZone(z) : undefined}
                onKeyDown={(e) => handleKeyDown(e, z)}
                tabIndex={onSelectZone ? 0 : undefined}
                aria-selected={onSelectZone ? isSelected : undefined}
              >
                <td data-label="Rank">
                  <strong>#{z.rank}</strong>
                </td>
                <td data-label="Zone">
                  <div style={{ fontWeight: 700, color: '#0B1F3A' }}>{z.name}</div>
                </td>
                <td data-label="Population">{z.population.toLocaleString()}</td>
                <td data-label="Severity">
                  <PriorityBadge level={z.severity} />
                </td>
                <td data-label="Vulnerability">{z.vulnerability}</td>
                <td data-label="Needs (W/F/M)">
                  {z.need.water} / {z.need.food} / {z.need.medical}
                </td>
                <td data-label="Priority Score">
                  <div className="score-bar-wrap">
                    <div className="score-bar-track" aria-hidden="true">
                      <div
                        className="score-bar-fill"
                        style={{ width: `${z.score}%`, backgroundColor: barColor }}
                      />
                    </div>
                    <strong style={{ minWidth: 26, textAlign: 'right' }}>{z.score}</strong>
                  </div>
                </td>
                <td data-label="Confidence">{z.confidence}%</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
