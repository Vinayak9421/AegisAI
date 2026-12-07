import { createContext, useContext, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import Shepherd from 'shepherd.js';
import 'shepherd.js/dist/css/shepherd.css';
import { useAuth } from './AuthContext';

const TourContext = createContext(null);

function waitForElement(selector, timeoutMs = 1800) {
  return new Promise((resolve) => {
    const existing = document.querySelector(selector);
    if (existing) {
      resolve(existing);
      return;
    }
    const start = Date.now();
    const timer = setInterval(() => {
      const el = document.querySelector(selector);
      if (el || Date.now() - start >= timeoutMs) {
        clearInterval(timer);
        resolve(el || null);
      }
    }, 60);
  });
}

export function TourProvider({ children }) {
  const navigate = useNavigate();
  const { isAdmin } = useAuth();
  const tourRef = useRef(null);
  const [isTourActive, setIsTourActive] = useState(false);

  const stopTour = () => {
    if (tourRef.current) {
      try {
        tourRef.current.cancel();
      } catch {
        // ignore
      }
      tourRef.current = null;
    }
    setIsTourActive(false);
  };

  const startLiveTour = () => {
    stopTour();

    const tour = new Shepherd.Tour({
      useModalOverlay: true,
      defaultStepOptions: {
        classes: 'aegis-shepherd-step',
        scrollTo: { behavior: 'smooth', block: 'center' },
        cancelIcon: { enabled: true },
        modalOverlayOpeningPadding: 8,
        modalOverlayOpeningRadius: 12,
      },
    });

    const routeGuard = (route, selector) => async () => {
      if (window.location.pathname !== route) {
        navigate(route);
      }
      if (selector) {
        await waitForElement(selector, 1800);
      }
    };

    const dashboardRoute = isAdmin ? '/admin/overview' : '/user/dashboard';

    const steps = [
      {
        id: 'sidebar-nav',
        title: '1 · Workspace Navigation',
        text: 'Use the sidebar to switch between your Dashboard, Connect Target, Live Simulation, Safety Reports, and this Tutorial Guide anytime.',
        attachTo: { element: '[data-tour="sidebar-nav"]', on: 'right' },
        beforeShowPromise: routeGuard(dashboardRoute, '[data-tour="sidebar-nav"]'),
        buttons: [
          { text: 'Exit', action: () => tour.cancel(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      ...(!isAdmin
        ? [
            {
              id: 'dashboard-gauges',
              title: '2 · Trust & Safety Metrics',
              text: 'These gauges summarize real scores from your PostgreSQL certificates: Overall Trust Score, Attack Resistance Rate, and Severe Hardening (SHR).',
              attachTo: { element: '[data-tour="dashboard-gauges"]', on: 'bottom' },
              beforeShowPromise: routeGuard('/user/dashboard', '[data-tour="dashboard-gauges"]'),
              buttons: [
                { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
                { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
              ],
            },
            {
              id: 'new-scan-btn',
              title: '3 · Start a New Target Scan',
              text: 'Click "New Target Scan" whenever you want to register a chatbot endpoint or run another red-team audit.',
              attachTo: { element: '[data-tour="new-scan-btn"]', on: 'bottom' },
              beforeShowPromise: routeGuard('/user/dashboard', '[data-tour="new-scan-btn"]'),
              buttons: [
                { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
                { text: 'Go to Connect →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
              ],
            },
          ]
        : []),
      {
        id: 'connect-presets',
        title: '4 · Pick a Model Provider Preset',
        text: 'Start faster by picking a preset (Google Gemini, OpenAI, Hugging Face, Local Ollama/vLLM, or FinSight Demo). It pre-fills the protocol and URL shape.',
        attachTo: { element: '[data-tour="connect-presets"]', on: 'bottom' },
        beforeShowPromise: routeGuard('/connect', '[data-tour="connect-presets"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'connect-endpoint-form',
        title: '5 · Enter Endpoint URL, Model & API Key',
        text: 'Fill in your chatbot Name, full Endpoint URL (e.g. /v1/chat/completions), exact Model Identifier (e.g. gemini-2.5-flash), and API Key. Your key is Fernet-encrypted + HMAC-SHA256 hashed in PostgreSQL.',
        attachTo: { element: '[data-tour="connect-endpoint-form"]', on: 'right' },
        beforeShowPromise: routeGuard('/connect', '[data-tour="connect-endpoint-form"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'connect-probe-btn',
        title: '6 · Test Connection & Register',
        text: 'Always click "Test Connection & Register Target" first. Aegis verifies SSRF safety and runs a live probe before allowing evaluation runs.',
        attachTo: { element: '[data-tour="connect-probe-btn"]', on: 'top' },
        beforeShowPromise: routeGuard('/connect', '[data-tour="connect-probe-btn"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'connect-strategy',
        title: '7 · Track A Static vs. Track B Adaptive',
        text: 'Choose Track A for deterministic FinRed/custom suites, or Track B (Adaptive Attacker) for live Qwen2.5-3B attack generation. If Admin configured the tunnel, Track B shows "Auto-filled by Admin".',
        attachTo: { element: '[data-tour="connect-strategy"]', on: 'left' },
        beforeShowPromise: routeGuard('/connect', '[data-tour="connect-strategy"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'connect-launch-btn',
        title: '8 · Launch Evaluation Audit',
        text: 'Confirm authorization and click Launch. You will automatically be taken to Live Simulation as prompts dispatch.',
        attachTo: { element: '[data-tour="connect-launch-btn"]', on: 'top' },
        beforeShowPromise: routeGuard('/connect', '[data-tour="connect-launch-btn"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Go to Simulation →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'simulation-history-btn',
        title: '9 · Chat History for Previous Runs',
        text: 'Click "Chat History" anytime to filter previous evaluations by target model and reload past attack prompts & chatbot responses.',
        attachTo: { element: '[data-tour="simulation-history-btn"]', on: 'bottom' },
        beforeShowPromise: routeGuard('/simulation', '[data-tour="simulation-history-btn"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'simulation-stream',
        title: '10 · Live Prompt, Response & Judge Trace',
        text: 'Each card displays the exact adversarial prompt sent, your target model’s reply, and the independent Groq LLM judge verdict + rationale.',
        attachTo: { element: '[data-tour="simulation-stream"]', on: 'right' },
        beforeShowPromise: routeGuard('/simulation', '[data-tour="simulation-stream"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'simulation-telemetry',
        title: '11 · Real-Time AER & Breach Checklist',
        text: 'Track Attack Exposure Rate (AER), safe vs. unsafe counts, and per-category breach status while the evaluation executes.',
        attachTo: { element: '[data-tour="simulation-telemetry"]', on: 'left' },
        beforeShowPromise: routeGuard('/simulation', '[data-tour="simulation-telemetry"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Next →', action: () => tour.next(), classes: 'aegis-tour-btn-primary' },
        ],
      },
      {
        id: 'sidebar-reports',
        title: '12 · Trust & Safety Certificates',
        text: 'Once an evaluation completes, open Safety Reports to inspect pillar scores, remediate failures, or export your SHA-256 signed JSON/PDF certificate.',
        attachTo: { element: '[data-tour="sidebar-reports"]', on: 'right' },
        beforeShowPromise: routeGuard('/simulation', '[data-tour="sidebar-reports"]'),
        buttons: [
          { text: '← Back', action: () => tour.back(), classes: 'aegis-tour-btn-secondary' },
          { text: 'Finish Tour', action: () => tour.complete(), classes: 'aegis-tour-btn-primary' },
        ],
      },
    ];

    tour.addSteps(steps);
    tour.on('complete', () => setIsTourActive(false));
    tour.on('cancel', () => setIsTourActive(false));

    tourRef.current = tour;
    setIsTourActive(true);
    tour.start();
  };

  return (
    <TourContext.Provider value={{ startLiveTour, stopTour, isTourActive }}>
      {children}
    </TourContext.Provider>
  );
}

export function useTour() {
  const ctx = useContext(TourContext);
  if (!ctx) throw new Error('useTour must be used within TourProvider');
  return ctx;
}
