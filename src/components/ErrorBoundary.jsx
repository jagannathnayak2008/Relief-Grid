import React from 'react';
import { AlertCircle, RefreshCw } from 'lucide-react';

export default class ErrorBoundary extends React.Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, errorMessage: '' };
  }

  static getDerivedStateFromError(error) {
    return {
      hasError: true,
      errorMessage: error?.message || 'An unexpected UI error occurred.',
    };
  }

  handleReset = () => {
    this.setState({ hasError: false, errorMessage: '' });
    window.location.reload();
  };

  render() {
    if (this.state.hasError) {
      return (
        <div style={{ padding: 32, maxWidth: 640, margin: '48px auto' }}>
          <div className="error-state" role="alert">
            <div style={{ display: 'flex', alignItems: 'flex-start', gap: 12 }}>
              <AlertCircle size={24} color="#C62828" style={{ flexShrink: 0, marginTop: 2 }} />
              <div>
                <h1 style={{ margin: '0 0 6px 0', fontSize: 18, color: '#991B1B' }}>
                  ReliefGrid UI Recovery
                </h1>
                <p style={{ margin: 0, fontSize: 14, color: '#7F1D1D' }}>
                  {this.state.errorMessage}
                </p>
              </div>
            </div>
            <button type="button" className="btn btn-secondary" onClick={this.handleReset}>
              <RefreshCw size={15} />
              <span>Reload application</span>
            </button>
          </div>
        </div>
      );
    }
    return this.props.children;
  }
}
