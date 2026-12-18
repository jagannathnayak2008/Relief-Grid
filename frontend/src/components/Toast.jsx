import React from 'react';
import { CheckCircle2, Info, AlertTriangle, X } from 'lucide-react';

export default function Toast({ toasts = [], onDismiss }) {
  if (!toasts.length) return null;

  return (
    <div className="toast-container" role="region" aria-label="Notifications" aria-live="polite">
      {toasts.map((toast) => {
        const Icon =
          toast.type === 'success'
            ? CheckCircle2
            : toast.type === 'warning'
            ? AlertTriangle
            : Info;

        return (
          <div key={toast.id} className={`toast toast--${toast.type || 'info'}`}>
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
              <Icon size={18} style={{ flexShrink: 0, marginTop: 2 }} aria-hidden="true" />
              <div>
                {toast.title && (
                  <div style={{ fontWeight: 700, marginBottom: 2 }}>{toast.title}</div>
                )}
                <div style={{ fontSize: 13, color: '#E2E8F0' }}>{toast.message}</div>
              </div>
            </div>
            <button
              type="button"
              onClick={() => onDismiss(toast.id)}
              aria-label="Dismiss notification"
              style={{
                background: 'transparent',
                border: 'none',
                color: '#CBD5E1',
                cursor: 'pointer',
                padding: 2,
              }}
            >
              <X size={16} />
            </button>
          </div>
        );
      })}
    </div>
  );
}
