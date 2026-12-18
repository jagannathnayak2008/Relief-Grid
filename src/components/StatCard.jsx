import React from 'react';

export default function StatCard({ label, value, hint, icon: Icon, iconBg, iconColor }) {
  return (
    <div className="stat-card">
      <div>
        <div className="stat-card__label">{label}</div>
        <div className="stat-card__value">{value}</div>
        {hint && <div className="stat-card__hint">{hint}</div>}
      </div>
      {Icon && (
        <div
          className="stat-card__icon"
          style={{
            backgroundColor: iconBg || undefined,
            color: iconColor || undefined,
          }}
          aria-hidden="true"
        >
          <Icon size={20} />
        </div>
      )}
    </div>
  );
}
