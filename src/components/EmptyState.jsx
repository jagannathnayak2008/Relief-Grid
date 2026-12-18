import React from 'react';
import { Inbox, AlertCircle, RefreshCw } from 'lucide-react';

export default function EmptyState({
  title = 'No data available',
  description = 'Run a simulation step to populate this view.',
  actionLabel,
  onAction,
  isError = false,
}) {
  if (isError) {
    return (
      <div className="error-state" role="alert">
        <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
          <AlertCircle size={22} color="#C62828" style={{ flexShrink: 0, marginTop: 2 }} />
          <div>
            <div style={{ fontWeight: 700, color: '#991B1B', fontSize: 15 }}>{title}</div>
            <div style={{ fontSize: 13, color: '#7F1D1D', marginTop: 2 }}>{description}</div>
          </div>
        </div>
        {onAction && (
          <button type="button" className="btn btn-secondary btn-sm" onClick={onAction}>
            <RefreshCw size={14} />
            <span>{actionLabel || 'Retry'}</span>
          </button>
        )}
      </div>
    );
  }

  return (
    <div className="empty-state">
      <div
        style={{
          width: 44,
          height: 44,
          borderRadius: 10,
          background: '#EBF3FC',
          color: '#1D5FA8',
          display: 'inline-flex',
          alignItems: 'center',
          justifyContent: 'center',
          marginBottom: 12,
        }}
      >
        <Inbox size={22} />
      </div>
      <h3 style={{ margin: '0 0 6px 0', fontSize: 16, color: '#0B1F3A' }}>{title}</h3>
      <p style={{ margin: '0 auto 16px auto', maxWidth: 420, fontSize: 14, color: '#475569' }}>
        {description}
      </p>
      {onAction && (
        <button type="button" className="btn btn-primary" onClick={onAction}>
          {actionLabel || 'Continue'}
        </button>
      )}
    </div>
  );
}
