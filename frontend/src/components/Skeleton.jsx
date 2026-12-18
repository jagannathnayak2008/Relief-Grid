import React from 'react';

export function SkeletonBlock({ height = 20, width = '100%', style = {} }) {
  return (
    <div
      className="skeleton"
      aria-hidden="true"
      style={{ height, width, ...style }}
    />
  );
}

export default function Skeleton({ rows = 3 }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }} aria-busy="true" aria-label="Loading content">
      <div className="stats-grid">
        {[1, 2, 3, 4].map((i) => (
          <div key={i} className="card">
            <SkeletonBlock height={14} width="55%" style={{ marginBottom: 10 }} />
            <SkeletonBlock height={28} width="40%" style={{ marginBottom: 8 }} />
            <SkeletonBlock height={12} width="70%" />
          </div>
        ))}
      </div>
      <div className="card" style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
        {Array.from({ length: rows }).map((_, idx) => (
          <SkeletonBlock key={idx} height={42} />
        ))}
      </div>
    </div>
  );
}
