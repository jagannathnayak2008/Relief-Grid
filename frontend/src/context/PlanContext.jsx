import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { cancelAgentRun, getHealth, getRun, getScenario, isMockMode, listRuns, runAgents, whatIf } from '../api';

const STORAGE_KEY = 'reliefgrid_last_agent_run_v1';
const ACTIVE_RUN_KEY = 'reliefgrid_active_run_v1';

const PlanContext = createContext(null);

function readSavedRunSafe() {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && parsed.run_id && parsed.plan ? parsed : null;
  } catch {
    return null;
  }
}

function writeSavedRunSafe(runObj) {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(runObj));
  } catch {
    // Ignore storage quota or blocked storage errors
  }
}

function readActiveRunSafe() {
  try {
    const raw = window.localStorage.getItem(ACTIVE_RUN_KEY);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    return parsed && parsed.run_id ? parsed : null;
  } catch {
    return null;
  }
}

function writeActiveRunSafe(info) {
  try {
    window.localStorage.setItem(ACTIVE_RUN_KEY, JSON.stringify(info));
  } catch {
    // Ignore blocked storage
  }
}

function clearActiveRunSafe() {
  try {
    window.localStorage.removeItem(ACTIVE_RUN_KEY);
  } catch {
    // Ignore blocked storage
  }
}

function computeElapsedFromStart(startedAt, startedPerfMs) {
  if (startedAt) {
    const ts = Date.parse(startedAt);
    if (!Number.isNaN(ts)) {
      return Math.max(0, Number(((Date.now() - ts) / 1000).toFixed(1)));
    }
  }
  if (startedPerfMs != null) {
    return Math.max(0, Number(((performance.now() - startedPerfMs) / 1000).toFixed(1)));
  }
  return 0;
}

export function PlanProvider({ children }) {
  const [scenarioId, setScenarioId] = useState('scn-kestrel-flood-01');
  const [scenario, setScenario] = useState(null);
  const [scenarioLoading, setScenarioLoading] = useState(true);
  const [scenarioError, setScenarioError] = useState(null);

  const [goalText, setGoalText] = useState('Prepare a relief plan for the flood');
  const [latestRun, setLatestRun] = useState(null);
  const [isSavedRun, setIsSavedRun] = useState(false);
  const [hasSavedRun, setHasSavedRun] = useState(() => Boolean(readSavedRunSafe()));
  const [runLoading, setRunLoading] = useState(false);
  const [activeRun, setActiveRun] = useState(null);
  const [runError, setRunError] = useState(null);
  const [runStopped, setRunStopped] = useState(false);
  const [runDurationSec, setRunDurationSec] = useState(null);
  const [elapsedSec, setElapsedSec] = useState(0);

  const [whatIfResult, setWhatIfResult] = useState(null);
  const [whatIfLoading, setWhatIfLoading] = useState(false);
  const [whatIfError, setWhatIfError] = useState(null);

  const [backendHealth, setBackendHealth] = useState({ checking: true });
  const abortRef = useRef(null);
  const pollTimerRef = useRef(null);
  const runStartPerfRef = useRef(null);
  const isRunActive = Boolean(runLoading || activeRun);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const syncFinishedRun = useCallback((runObj, elapsed = null) => {
    setLatestRun(runObj);
    setIsSavedRun(false);
    setRunError(null);
    setRunStopped(false);
    if (elapsed != null) {
      setRunDurationSec(elapsed);
    }
    if (runObj?.plan) {
      writeSavedRunSafe(runObj);
      setHasSavedRun(true);
    }
  }, []);

  const startPollingRun = useCallback(
    (runId, startedAt = null, initialElapsed = null) => {
      if (!runId) return;
      stopPolling();

      const info = {
        run_id: runId,
        started_at: startedAt || new Date().toISOString(),
        elapsed_seconds: initialElapsed ?? 0,
      };
      setActiveRun(info);
      writeActiveRunSafe(info);
      setRunStopped(false);
      setRunError(null);

      const pollOnce = async () => {
        try {
          const res = await getRun(runId);
          if (res?.status === 'running') {
            const nextInfo = {
              run_id: runId,
              started_at: res.started_at || info.started_at,
              elapsed_seconds: res.elapsed_seconds ?? info.elapsed_seconds,
            };
            setActiveRun(nextInfo);
            writeActiveRunSafe(nextInfo);
            return;
          }
          stopPolling();
          clearActiveRunSafe();
          setActiveRun(null);
          setRunLoading(false);
          if (res?.status === 'stopped') {
            setRunStopped(true);
          } else if (res?.plan) {
            const dur = computeElapsedFromStart(res.started_at || info.started_at, runStartPerfRef.current);
            syncFinishedRun(res, dur > 0 ? dur : res.elapsed_seconds ?? null);
          }
        } catch (err) {
          if (err.status === 404) {
            stopPolling();
            clearActiveRunSafe();
            setActiveRun(null);
            setRunLoading(false);
          }
        }
      };

      pollOnce();
      pollTimerRef.current = setInterval(pollOnce, 2000);
    },
    [stopPolling, syncFinishedRun]
  );

  // Elapsed timer while either local runLoading or activeRun polling is active
  useEffect(() => {
    if (!isRunActive) {
      runStartPerfRef.current = null;
      return;
    }
    if (!runStartPerfRef.current) {
      runStartPerfRef.current = performance.now();
    }
    const updateElapsed = () => {
      setElapsedSec(computeElapsedFromStart(activeRun?.started_at, runStartPerfRef.current));
    };
    updateElapsed();
    const timer = setInterval(updateElapsed, 200);
    return () => clearInterval(timer);
  }, [isRunActive, activeRun?.started_at]);

  const refreshHealth = useCallback(async () => {
    try {
      const res = await getHealth();
      setBackendHealth({ ...res, checking: false });
    } catch (err) {
      setBackendHealth({ status: 'offline', checking: false, error: err.message });
    }
  }, []);

  const fetchScenario = useCallback(
    async (targetId = scenarioId) => {
      setScenarioLoading(true);
      setScenarioError(null);
      try {
        const data = await getScenario({ scenarioId: targetId });
        setScenario(data);
        if (data?.id) {
          setScenarioId(data.id);
        }
        return data;
      } catch (err) {
        setScenarioError(err.message || 'Unable to load scenario from backend.');
        setScenario(null);
        return null;
      } finally {
        setScenarioLoading(false);
      }
    },
    [scenarioId]
  );

  useEffect(() => {
    refreshHealth();
    fetchScenario('scn-kestrel-flood-01');

    if (!isMockMode()) {
      const resumeIfRunning = async () => {
        try {
          const runs = await listRuns();
          const running = (runs || []).find((r) => r.status === 'running');
          if (running?.id) {
            startPollingRun(running.id, running.created_at || new Date().toISOString());
            return;
          }
          const savedActive = readActiveRunSafe();
          if (savedActive?.run_id) {
            try {
              const res = await getRun(savedActive.run_id);
              if (res?.status === 'running') {
                startPollingRun(res.run_id, res.started_at || savedActive.started_at, res.elapsed_seconds);
              } else if (res?.status === 'stopped') {
                clearActiveRunSafe();
                setRunStopped(true);
              } else if (res?.plan) {
                clearActiveRunSafe();
                syncFinishedRun(res);
              } else {
                clearActiveRunSafe();
              }
            } catch {
              clearActiveRunSafe();
            }
          }
        } catch {
          // Ignore resume check failures when backend is offline
        }
      };
      resumeIfRunning();
    }

    return () => {
      stopPolling();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startAgentRun = useCallback(
    async ({ targetScenarioId, goal, changes = [], baselineRunId = null } = {}) => {
      if (runLoading || activeRun) {
        const startedSeconds = activeRun?.started_at
          ? Math.max(0, Math.round((Date.now() - Date.parse(activeRun.started_at)) / 1000))
          : Math.round(elapsedSec);
        return {
          ok: false,
          busy: true,
          error: `A run is already in progress (started ${startedSeconds} s ago). Wait for it, or cancel it.`,
        };
      }

      const controller = new AbortController();
      abortRef.current = controller;

      const effectiveScenarioId = targetScenarioId || scenario?.id || scenarioId;
      const effectiveGoal =
        (goal !== undefined ? goal : goalText).trim() || 'Prepare a relief plan for the flood';

      runStartPerfRef.current = performance.now();
      setRunLoading(true);
      setRunError(null);
      setRunStopped(false);
      setGoalText(effectiveGoal);
      const startedAtPerf = performance.now();
      const startedIso = new Date().toISOString();

      // Fetch active run_id in background so reload or Cancel has the server run_id right away
      let discoveryCancelled = false;
      const discoveryTimer = !isMockMode()
        ? setTimeout(async () => {
            if (discoveryCancelled) return;
            try {
              const runs = await listRuns();
              const running = (runs || []).find((r) => r.status === 'running');
              if (!discoveryCancelled && running?.id) {
                const info = {
                  run_id: running.id,
                  started_at: running.created_at || startedIso,
                  elapsed_seconds: 0,
                };
                setActiveRun(info);
                writeActiveRunSafe(info);
              }
            } catch {
              // ignore discovery failure
            }
          }, 350)
        : null;

      try {
        const res = await runAgents(
          {
            scenario_id: effectiveScenarioId,
            goal: effectiveGoal,
            changes,
            ...(baselineRunId ? { baseline_run_id: baselineRunId } : {}),
          },
          { signal: controller.signal }
        );
        discoveryCancelled = true;
        if (discoveryTimer) clearTimeout(discoveryTimer);
        stopPolling();
        clearActiveRunSafe();
        setActiveRun(null);

        const elapsed = Number(((performance.now() - startedAtPerf) / 1000).toFixed(2));
        syncFinishedRun(res, elapsed);
        return { ok: true, result: res, elapsed };
      } catch (err) {
        discoveryCancelled = true;
        if (discoveryTimer) clearTimeout(discoveryTimer);

        if (err.isCancelled) {
          setRunStopped(true);
          return { ok: false, cancelled: true, error: err.message };
        }
        if (err.status === 409) {
          let conflictId = err.activeRunId;
          let conflictStartedAt = err.startedAt || startedIso;
          let conflictElapsed = err.elapsedSeconds ?? 0;

          if (!conflictId && !isMockMode()) {
            try {
              const runs = await listRuns();
              const running = (runs || []).find((r) => r.status === 'running');
              if (running?.id) {
                conflictId = running.id;
                conflictStartedAt = running.created_at || conflictStartedAt;
              }
            } catch {
              // ignore fallback lookup error
            }
          }

          if (conflictId) {
            startPollingRun(conflictId, conflictStartedAt, conflictElapsed);
          } else {
            const fallbackInfo = {
              run_id: null,
              started_at: conflictStartedAt,
              elapsed_seconds: conflictElapsed,
            };
            setActiveRun(fallbackInfo);
          }
          setRunError(null);
          return {
            ok: false,
            busy: true,
            activeRunId: conflictId,
            startedAt: conflictStartedAt,
            elapsedSeconds: conflictElapsed,
            error: `A run is already in progress (started ${conflictElapsed} s ago). Wait for it, or cancel it.`,
          };
        }
        clearActiveRunSafe();
        setActiveRun(null);
        setRunError(err.message || 'Agent run failed.');
        return { ok: false, error: err.message || 'Agent run failed.' };
      } finally {
        setRunLoading(false);
        abortRef.current = null;
      }
    },
    [activeRun, elapsedSec, goalText, runLoading, scenario?.id, scenarioId, startPollingRun, stopPolling, syncFinishedRun]
  );

  const stopAgentRun = useCallback(async () => {
    stopPolling();
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }

    let targetId = activeRun?.run_id || readActiveRunSafe()?.run_id;
    if (!targetId && !isMockMode()) {
      try {
        const runs = await listRuns();
        const running = (runs || []).find((r) => r.status === 'running');
        if (running?.id) targetId = running.id;
      } catch {
        // ignore lookup failure
      }
    }

    if (targetId && !isMockMode()) {
      try {
        await cancelAgentRun(targetId);
      } catch {
        // Non-fatal if already finished or offline
      }
    }

    clearActiveRunSafe();
    setActiveRun(null);
    setRunLoading(false);
    setRunError(null);
    setRunStopped(true);
    return { stopped: true, runId: targetId || null };
  }, [activeRun?.run_id, stopPolling]);

  const loadSavedRun = useCallback(() => {
    const saved = readSavedRunSafe();
    if (!saved) return false;
    setLatestRun(saved);
    setIsSavedRun(true);
    setRunError(null);
    setRunStopped(false);
    setRunDurationSec(null);
    return true;
  }, []);

  const recordCompletedRun = useCallback((runObj, elapsed = null) => {
    if (!runObj) return;
    syncFinishedRun(runObj, elapsed);
  }, [syncFinishedRun]);

  const runWhatIfSimulation = useCallback(
    async ({ targetScenarioId, changes = [] } = {}) => {
      setWhatIfLoading(true);
      setWhatIfError(null);
      try {
        const res = await whatIf({
          scenario_id: targetScenarioId || scenario?.id || scenarioId,
          changes,
          basePlan: latestRun?.plan || undefined,
        });
        setWhatIfResult(res);
        return { ok: true, result: res };
      } catch (err) {
        setWhatIfError(err.message || 'What-If simulation failed.');
        return { ok: false, error: err.message || 'What-If simulation failed.' };
      } finally {
        setWhatIfLoading(false);
      }
    },
    [latestRun?.plan, scenario?.id, scenarioId]
  );

  const value = {
    scenarioId,
    setScenarioId,
    scenario,
    scenarioLoading,
    scenarioError,
    fetchScenario,
    goalText,
    setGoalText,
    latestRun,
    setLatestRun,
    isSavedRun,
    setIsSavedRun,
    hasSavedRun,
    runLoading,
    activeRun,
    isRunActive,
    elapsedSec,
    runError,
    runStopped,
    runDurationSec,
    startAgentRun,
    stopAgentRun,
    loadSavedRun,
    recordCompletedRun,
    whatIfResult,
    setWhatIfResult,
    whatIfLoading,
    whatIfError,
    runWhatIfSimulation,
    backendHealth,
    refreshHealth,
  };

  return <PlanContext.Provider value={value}>{children}</PlanContext.Provider>;
}

export function usePlan() {
  const ctx = useContext(PlanContext);
  if (!ctx) {
    throw new Error('usePlan must be used within PlanProvider');
  }
  return ctx;
}
