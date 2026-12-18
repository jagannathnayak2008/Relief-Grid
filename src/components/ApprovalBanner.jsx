import React from 'react';
import { Link } from 'react-router-dom';
import { ShieldCheck, CheckCircle2, AlertTriangle } from 'lucide-react';

export default function ApprovalBanner({
  planName,
  status = 'Draft',
  approvalState = null,
}) {
  const decision = approvalState?.latest_decision;
  const approval = approvalState?.latest_approval;
  const isApproved = decision === 'approve' || status === 'Approved';
  const isRejectedOrChanges = decision === 'reject' || decision === 'request_changes';

  return (
    <section
      className={`approval-banner no-print ${
        isApproved ? 'approval-banner--approved' : isRejectedOrChanges ? 'approval-banner--changes' : ''
      }`}
      aria-label="Human-in-the-loop approval gate"
    >
      <div className="approval-banner__content">
        {isApproved ? (
          <CheckCircle2 size={20} color="#2E7D32" style={{ flexShrink: 0, marginTop: 2 }} />
        ) : isRejectedOrChanges ? (
          <AlertTriangle size={20} color="#E65100" style={{ flexShrink: 0, marginTop: 2 }} />
        ) : (
          <ShieldCheck size={20} color="#1D5FA8" style={{ flexShrink: 0, marginTop: 2 }} />
        )}
        <div>
          <p className="approval-banner__title">
            AI recommendation. Requires authorised human review before any action.
          </p>
          <p className="approval-banner__sub">
            {planName ? `${planName} — ` : ''}
            {isApproved && approval?.approver_name ? (
              <span style={{ color: '#166534', fontWeight: 600 }}>
                Approved by {approval.approver_name} at {approval.decided_at}
              </span>
            ) : (
              <>
                Approval status: <strong>{decision || status}</strong>
              </>
            )}
            . Illustrative simulation values, not real disaster data.
          </p>
        </div>
      </div>

      <div className="approval-banner__actions">
        <Link to="/resources" className="btn btn-secondary btn-sm">
          Review &amp; Approve
        </Link>
      </div>
    </section>
  );
}
