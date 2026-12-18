import React from 'react';

const TONE_MAP = {
  teal: { chipBg: '#CCFBF1', chipColor: '#0F766E' },
  blue: { chipBg: '#DBEAFE', chipColor: '#1D4ED8' },
  amber: { chipBg: '#FDE68A', chipColor: '#B45309' },
  rose: { chipBg: '#FECACA', chipColor: '#DC2626' },
};

export default function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone,
  iconBg,
  iconColor,
  badgeText,
}) {
  const palette = tone ? TONE_MAP[tone] : null;
  const resolvedChipBg = iconBg || palette?.chipBg;
  const resolvedChipColor = iconColor || palette?.chipColor;

  return (
    <div className={`stat-card ${tone ? `stat-card--${tone}` : ''}`}>
      <div style={{ minWidth: 0 }}>
        <div className="stat-card__label">{label}</div>
        <div className="stat-card__value">{value}</div>
        {badgeText && (
          <div style={{ marginTop: 4, fontSize: 12, fontWeight: 600, color: '#0F766E' }}>
            {badgeText}
          </div>
        )}
        {hint && <div className="stat-card__hint">{hint}</div>}
      </div>
      {Icon && (
        <div
          className="stat-card__icon"
          style={{
            backgroundColor: resolvedChipBg || undefined,
            color: resolvedChipColor || undefined,
          }}
          aria-hidden="true"
        >
          <Icon size={20} />
        </div>
      )}
    </div>
  );
}
