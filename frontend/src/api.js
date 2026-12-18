import { mockScenario } from './mock/scenario';
import { mockPlanA } from './mock/plan';
import { buildWhatIfResult, mockWhatIfDefault } from './mock/whatif';
import { mockAgentTrace } from './mock/trace';

const API_URL = (import.meta.env.VITE_API_URL || 'http://localhost:8000').trim().replace(/\/+$/, '');
const USE_MOCK = import.meta.env.VITE_USE_MOCK === 'true';

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function requestJson(path, options = {}) {
  const controller = new AbortController();
  const timeoutMs = options.timeoutMs || 45000;
  const externalSignal = options.signal;

  const onExternalAbort = () =>
    controller.abort(externalSignal?.reason || new Error('Cancelled by user'));
  if (externalSignal) {
    if (externalSignal.aborted) {
      const abortErr = new Error('Run stopped by operator.');
      abortErr.name = 'AbortError';
      throw abortErr;
    }
    externalSignal.addEventListener('abort', onExternalAbort, { once: true });
  }

  let timedOut = false;
  const timer = setTimeout(() => {
    timedOut = true;
    controller.abort(new Error('Request timeout'));
  }, timeoutMs);

  try {
    if (
      typeof window !== 'undefined' &&
      !['localhost', '127.0.0.1'].includes(window.location.hostname) &&
      /^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(API_URL)
    ) {
      throw new Error(
        `Backend URL (VITE_API_URL) is not configured for production (still pointing to ${API_URL}). Add VITE_API_URL=https://<your-render-service>.onrender.com in Vercel Environment Variables and redeploy.`
      );
    }
    const { signal: _s, timeoutMs: _t, ...fetchOptions } = options;
    const response = await fetch(`${API_URL}${path}`, {
      headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
      ...fetchOptions,
      signal: controller.signal,
    });
    if (!response.ok) {
      let detail = response.statusText;
      let body = null;
      try {
        body = await response.json();
        detail = body.detail || body.error || body.message || detail;
      } catch {
        // ignore non-JSON error body
      }
      const apiErr = new Error(`API error (${response.status}): ${detail}`);
      apiErr.status = response.status;
      apiErr.detail = detail;
      apiErr.data = body;
      apiErr.activeRunId = body?.active_run_id || body?.run_id || null;
      apiErr.startedAt = body?.started_at || null;
      apiErr.elapsedSeconds = typeof body?.elapsed_seconds === 'number' ? body.elapsed_seconds : null;
      throw apiErr;
    }
    return response.json();
  } catch (err) {
    if (err.name === 'AbortError' || externalSignal?.aborted) {
      if (timedOut && !externalSignal?.aborted) {
        throw new Error('Request timed out while waiting for the backend.');
      }
      const cancelled = new Error('Run stopped by operator.');
      cancelled.isCancelled = true;
      throw cancelled;
    }
    throw err;
  } finally {
    clearTimeout(timer);
    if (externalSignal) {
      externalSignal.removeEventListener('abort', onExternalAbort);
    }
  }
}

export function isMockMode() {
  return USE_MOCK;
}

export function getApiBaseUrl() {
  return API_URL;
}

/**
 * GET /api/health
 */
export async function getHealth() {
  if (USE_MOCK) {
    return {
      status: 'ok',
      service: 'ReliefGrid Sample Data',
      version: '0.1.0',
      timestamp: new Date().toISOString(),
      simulationMode: true,
      supabaseConfigured: false,
      supabaseStatus: 'sample_data',
      geminiConfigured: false,
    };
  }
  return requestJson('/api/health', { timeoutMs: 45000 });
}

/**
 * GET /api/scenario
 */
export async function getScenario({ scenarioId = '' } = {}) {
  if (USE_MOCK) {
    await wait(200);
    return structuredClone(mockScenario);
  }
  const query = scenarioId ? `?scenario_id=${encodeURIComponent(scenarioId)}` : '';
  return requestJson(`/api/scenario${query}`);
}

/**
 * POST /api/plan (deterministic baseline)
 */
export async function plan(payload = {}) {
  if (USE_MOCK) {
    await wait(300);
    return {
      plan: structuredClone(mockPlanA),
      fairness: { coverageByZone: {}, minCoverage: 0.5, maxCoverage: 1, averageCoverage: 0.8, gap: 0.5, underServedZones: [] },
      verification: { passed: true, checks: [], issues: [], inaccessibleZones: [] },
    };
  }
  return requestJson('/api/plan', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * POST /api/agent/run (120-second timeout + AbortController support)
 */
export async function runAgents(payload = {}, { signal } = {}) {
  if (USE_MOCK) {
    await wait(500);
    return {
      run_id: 'run-sample-001',
      status: 'completed',
      step_plan: '1. Load scenario -> 2. Demand -> 3. Priority -> 4. Logistics -> 5. Allocate -> 6. Verify',
      trace: mockAgentTrace.map((t, idx) => ({
        step: idx + 1,
        agent: t.name,
        tool: t.toolCalled,
        arguments: { input: t.input },
        observation: t.summary,
        note: t.role,
        status: 'done',
        duration_ms: t.durationMs,
        timestamp: new Date().toISOString(),
        review_round: null,
      })),
      review_rounds: [{ round: 1, strategy: 'balanced', passed: true, issues: [], checks: [] }],
      plan: structuredClone(mockPlanA),
      fairness: { coverageByZone: {}, minCoverage: 0.69, maxCoverage: 0.92, averageCoverage: 0.82, gap: 0.23, underServedZones: [] },
      verification: { passed: true, checks: [], issues: [], inaccessibleZones: [] },
      report: mockPlanA.report,
      weather: { available: false, error: 'Sample data mode' },
      degraded: true,
      message: 'Sample data active (VITE_USE_MOCK=true)',
    };
  }
  return requestJson('/api/agent/run', {
    method: 'POST',
    body: JSON.stringify(payload),
    signal,
    timeoutMs: 155000,
  });
}

/**
 * GET /api/agent/runs/{run_id}
 */
export async function getRun(runId) {
  if (USE_MOCK) {
    await wait(150);
    return runAgents({});
  }
  return requestJson(`/api/agent/runs/${encodeURIComponent(runId)}`);
}

/**
 * POST /api/agent/runs/{run_id}/cancel
 */
export async function cancelAgentRun(runId) {
  if (USE_MOCK) {
    return { run_id: runId, status: 'stopped', released: true, message: 'Stopped (Sample data).' };
  }
  return requestJson(`/api/agent/runs/${encodeURIComponent(runId)}/cancel`, {
    method: 'POST',
  });
}

/**
 * GET /api/agent/runs
 */
export async function listRuns() {
  if (USE_MOCK) {
    await wait(150);
    return [
      {
        id: 'run-sample-001',
        goal: 'Sample relief plan',
        scenario: 'scn-kestrel-flood-01',
        status: 'completed',
        created_at: new Date().toISOString(),
        degraded: true,
        verification_passed: true,
      },
    ];
  }
  return requestJson('/api/agent/runs');
}

/**
 * POST /api/whatif
 */
export async function whatIf(payload = {}) {
  if (USE_MOCK) {
    await wait(350);
    if (!payload || !payload.changes?.length) {
      return structuredClone(mockWhatIfDefault);
    }
    return structuredClone(buildWhatIfResult(payload));
  }
  return requestJson('/api/whatif', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * POST /api/runs/{run_id}/approval
 */
export async function approveRun(runId, payload) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/approval`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * POST /api/runs/{run_id}/revoke-approval
 */
export async function revokeApproval(runId, payload = {}) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/revoke-approval`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

/**
 * POST /api/runs/{run_id}/dispatch
 */
export async function dispatchRun(runId) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/dispatch`, {
    method: 'POST',
  });
}

/**
 * GET /api/audit
 */
export async function listAudit({ risk_level = '', run_id = '' } = {}) {
  const params = new URLSearchParams();
  if (risk_level && risk_level !== 'all') params.set('risk_level', risk_level);
  if (run_id) params.set('run_id', run_id);
  const qs = params.toString();
  return requestJson(`/api/audit${qs ? `?${qs}` : ''}`);
}

/**
 * GET /api/runs/{run_id}/audit
 */
export async function getRunAudit(runId) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/audit`);
}

/**
 * GET /api/approvals
 */
export async function listApprovals() {
  return requestJson('/api/approvals');
}

/**
 * POST /api/runs/{run_id}/audit-export
 */
export async function logReportExport(runId, payload = { actor: 'Ops Commander', format: 'markdown' }) {
  return requestJson(`/api/runs/${encodeURIComponent(runId)}/audit-export`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
