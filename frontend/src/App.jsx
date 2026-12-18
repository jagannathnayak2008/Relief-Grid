import React, { useState, useCallback } from 'react';
import { Routes, Route, Navigate, Outlet } from 'react-router-dom';
import Sidebar from './components/Sidebar';
import Header from './components/Header';
import Toast from './components/Toast';
import { PlanProvider, usePlan } from './context/PlanContext';
import Landing from './pages/Landing';
import Dashboard from './pages/Dashboard';
import AgentControl from './pages/AgentControl';
import DemandPriority from './pages/DemandPriority';
import ResourcesLogistics from './pages/ResourcesLogistics';
import WhatIf from './pages/WhatIf';
import Reports from './pages/Reports';

function AppShell({ mobileOpen, onOpenMobile, onCloseMobile, onToast }) {
  const {
    scenario,
    setScenarioId,
    fetchScenario,
    latestRun,
    backendHealth,
    isSavedRun,
    hasSavedRun,
    loadSavedRun,
  } = usePlan();
  const activePlan = latestRun?.plan || null;

  const handleLoadSaved = () => {
    const ok = loadSavedRun();
    if (ok) {
      onToast({
        type: 'info',
        title: 'Saved run loaded',
        message: 'Restored last saved run from browser storage (labelled Saved run).',
      });
    }
  };

  const handleSelectScenario = (nextId) => {
    if (!nextId) return;
    setScenarioId(nextId);
    fetchScenario(nextId);
  };

  return (
    <div className="app-shell">
      <Sidebar mobileOpen={mobileOpen} onCloseMobile={onCloseMobile} />
      <div className="main-area">
        <Header
          onOpenMobileMenu={onOpenMobile}
          activePlanName={activePlan?.name}
          planStatus={latestRun?.status || activePlan?.status}
          backendHealth={backendHealth}
          isSavedRun={isSavedRun}
          hasSavedRun={hasSavedRun}
          onLoadSavedRun={handleLoadSaved}
          scenario={scenario}
          onSelectScenario={handleSelectScenario}
          latestRun={latestRun}
          onToast={onToast}
        />
        <main className="page-container">
          <Outlet />
        </main>
        <footer className="app-footer">
          Simulated scenario for demonstration. Not real disaster data. Decision support only.
        </footer>
      </div>
    </div>
  );
}

function AppRoutes() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [toasts, setToasts] = useState([]);

  const addToast = useCallback((toast) => {
    const id = `${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    setToasts((prev) => [...prev, { id, ...toast }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
  }, []);

  const dismissToast = useCallback((id) => {
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  return (
    <>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route
          element={
            <AppShell
              mobileOpen={mobileOpen}
              onOpenMobile={() => setMobileOpen(true)}
              onCloseMobile={() => setMobileOpen(false)}
              onToast={addToast}
            />
          }
        >
          <Route path="/dashboard" element={<Dashboard onToast={addToast} />} />
          <Route path="/agents" element={<AgentControl onToast={addToast} />} />
          <Route path="/demand" element={<DemandPriority onToast={addToast} />} />
          <Route path="/resources" element={<ResourcesLogistics onToast={addToast} />} />
          <Route path="/what-if" element={<WhatIf onToast={addToast} />} />
          <Route path="/reports" element={<Reports onToast={addToast} />} />
        </Route>
        <Route path="*" element={<Navigate to="/dashboard" replace />} />
      </Routes>

      <Toast toasts={toasts} onDismiss={dismissToast} />
    </>
  );
}

export default function App() {
  return (
    <PlanProvider>
      <AppRoutes />
    </PlanProvider>
  );
}
