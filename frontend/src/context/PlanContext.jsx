import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from 'react';
import { getHealth, getScenario, runAgents, whatIf } from '../api';

const STORAGE_KEY = 'reliefgrid_last_agent_run_v1';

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
  const [runError, setRunError] = useState(null);
  const [runStopped, setRunStopped] = useState(false);
  const [runDurationSec, setRunDurationSec] = useState(null);

  const [whatIfResult, setWhatIfResult] = useState(null);
  const [whatIfLoading, setWhatIfLoading] = useState(false);
  const [whatIfError, setWhatIfError] = useState(null);

  const [backendHealth, setBackendHealth] = useState({ checking: true });
  const abortRef = useRef(null);

  const refreshHealth = useCallback(async () => {
    try {
      const res = await getHealth();
      setBackendHealth({ ...res, checking: false });
    } catch (err) {
      setBackendHealth({ status: 'offline', checking: false, error: err.message });
    }
  }, []);

  const fetchScenario = useCallback(async (targetId = scenarioId) => {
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
  }, [scenarioId]);

  useEffect(() => {
    refreshHealth();
    fetchScenario('scn-kestrel-flood-01');
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const startAgentRun = useCallback(
    async ({ targetScenarioId, goal, changes = [], baselineRunId = null } = {}) => {
      if (abortRef.current) {
        abortRef.current.abort();
      }
      const controller = new AbortController();
      abortRef.current = controller;

      const effectiveScenarioId = targetScenarioId || scenario?.id || scenarioId;
      const effectiveGoal =
        (goal !== undefined ? goal : goalText).trim() || 'Prepare a relief plan for the flood';

      setRunLoading(true);
      setRunError(null);
      setRunStopped(false);
      setGoalText(effectiveGoal);
      const startedAt = performance.now();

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
        const elapsed = Number(((performance.now() - startedAt) / 1000).toFixed(2));
        setLatestRun(res);
        setIsSavedRun(false);
        setRunDurationSec(elapsed);
        writeSavedRunSafe(res);
        setHasSavedRun(true);
        return { ok: true, result: res, elapsed };
      } catch (err) {
        if (err.isCancelled) {
          setRunStopped(true);
          return { ok: false, cancelled: true, error: err.message };
        }
        setRunError(err.message || 'Agent run failed.');
        return { ok: false, error: err.message || 'Agent run failed.' };
      } finally {
        setRunLoading(false);
        abortRef.current = null;
      }
    },
    [goalText, scenario?.id, scenarioId]
  );

  const stopAgentRun = useCallback(() => {
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    setRunLoading(false);
    setRunStopped(true);
  }, []);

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

  const recordCompletedRun = useCallback((runObj, elapsedSec = null) => {
    if (!runObj) return;
    setLatestRun(runObj);
    setIsSavedRun(false);
    setRunError(null);
    setRunStopped(false);
    setRunDurationSec(elapsedSec);
    writeSavedRunSafe(runObj);
    setHasSavedRun(true);
  }, []);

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
