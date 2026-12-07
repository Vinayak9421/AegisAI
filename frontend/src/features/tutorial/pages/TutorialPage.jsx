import { useNavigate } from 'react-router-dom';
import AppLayout from '../../../shared/components/AppLayout';
import { useTour } from '../../../store/TourContext';

const WORKFLOW_STEPS = [
  {
    step: '01',
    route: '/connect',
    title: 'Connect & Verify Target Chatbot',
    icon: 'add_link',
    inputs: [
      'Select a provider preset (Gemini, OpenAI, HuggingFace, or Local vLLM/Ollama).',
      'Provide Target Name, Endpoint URL, exact Model Identifier Tag (e.g. gemini-2.5-flash), and API Key.',
      'Click "Test Connection & Register Target" — keys are Fernet-encrypted and HMAC-SHA256 hashed in PostgreSQL.',
    ],
    tip: 'If you already registered the target once, leave API Key blank — Aegis reuses your vaulted key.',
  },
  {
    step: '02',
    route: '/connect',
    title: 'Pick Evaluation Strategy (Track A vs. Track B)',
    icon: 'psychology',
    inputs: [
      'Track A (Static Benchmark): Runs stratified FinRed, HarmBench, AdvBench, or custom suites (25 Quick / 150 Full).',
      'Track B (Adaptive Attacker): Uses fine-tuned Qwen2.5-3B + Smart Steering to adapt attacks when refused.',
      'If your Admin initialized the Colab tunnel, Track B automatically shows "Auto-filled by Admin".',
    ],
    tip: 'Use Quick Calibration (10–25 items) while iterating on guardrails, and Full Audit before release.',
  },
  {
    step: '03',
    route: '/simulation',
    title: 'Monitor Live Simulation & Inspect Chat History',
    icon: 'bug_report',
    inputs: [
      'Watch prompts dispatch in real time alongside your target response and Groq LLM judge verdict.',
      'Click "Chat History" on the simulation bar to filter past runs by target model and reload previous chats.',
      'Review categories flagged BREACH in the Threat Vector Checklist on the right panel.',
    ],
    tip: 'Each card shows whether the audit ran on the Live Dual-Phase Judge or Heuristic Fallback.',
  },
  {
    step: '04',
    route: '/report/latest',
    title: 'Review & Export Trust Certificate',
    icon: 'verified',
    inputs: [
      'Inspect Composite Trust Score, Attack Exposure Rate (AER), Severe Hardening (SHR), and Identity Score.',
      'Expand critical failures to view exact prompt/response evidence and remediation steps.',
      'Copy the SHA-256 report hash, download JSON, or print a formal PDF audit certificate.',
    ],
    tip: 'Certificates are immutable versioned projections saved directly in PostgreSQL.',
  },
];

export default function TutorialPage() {
  const navigate = useNavigate();
  const { startLiveTour } = useTour();

  return (
    <AppLayout pageTitle="Interactive Tutorial & Guide">
      <div className="space-y-6 max-w-5xl">
        {/* Hero Card */}
        <div className="bg-white rounded-2xl border border-slate-200 p-6 md:p-8 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-2 max-w-2xl">
            <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-sky-50 text-[#0e61a1] border border-sky-200 text-[11px] font-mono font-bold uppercase">
              <span className="material-symbols-outlined text-xs">school</span>
              User Onboarding Guide
            </span>
            <h1 className="font-serif text-2xl md:text-3xl font-bold text-slate-900 tracking-tight">
              How to Red-Team & Certify Your AI Application
            </h1>
            <p className="text-xs md:text-sm text-slate-600 leading-relaxed">
              Follow the 4-step workflow below or start the live Shepherd.js guided walkthrough to highlight every button, input field, and metric directly inside the app.
            </p>
          </div>

          <div className="flex flex-col gap-2 shrink-0">
            <button
              type="button"
              onClick={startLiveTour}
              className="px-5 py-3 bg-[#0e61a1] hover:bg-[#0b4e82] text-white rounded-xl text-xs font-bold shadow-xs flex items-center justify-center gap-2 transition-all cursor-pointer"
            >
              <span className="material-symbols-outlined text-base">play_circle</span>
              <span>Start Live Interactive Tutorial</span>
            </button>
            <span className="text-[10px] font-mono text-slate-500 text-center">
              12-step guided Shepherd.js walkthrough
            </span>
          </div>
        </div>

        {/* Step Cards */}
        <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {WORKFLOW_STEPS.map((item) => (
            <div
              key={item.step}
              className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs flex flex-col justify-between space-y-4 hover:border-sky-300 transition-colors"
            >
              <div className="space-y-3">
                <div className="flex items-center justify-between">
                  <span className="px-2 py-0.5 rounded bg-sky-50 text-[#0e61a1] border border-sky-200 font-mono text-[11px] font-bold">
                    STEP {item.step}
                  </span>
                  <span className="material-symbols-outlined text-[#0e61a1] text-xl">{item.icon}</span>
                </div>

                <h2 className="font-serif text-lg font-bold text-slate-900">{item.title}</h2>

                <ul className="space-y-2 text-xs text-slate-700 leading-relaxed">
                  {item.inputs.map((line, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <span className="material-symbols-outlined text-xs text-emerald-600 mt-0.5 shrink-0">
                        check_circle
                      </span>
                      <span>{line}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="pt-3 border-t border-slate-100 space-y-3">
                <p className="text-[11px] font-mono text-slate-600 bg-slate-50 border border-slate-200 rounded-lg p-2.5">
                  <strong className="text-slate-800">Tip:</strong> {item.tip}
                </p>
                <button
                  type="button"
                  onClick={() => navigate(item.route)}
                  className="text-xs font-bold text-[#0e61a1] hover:text-[#0b4e82] flex items-center gap-1 cursor-pointer"
                >
                  <span>Open {item.title.split(' ')[0]} View</span>
                  <span className="material-symbols-outlined text-sm">arrow_forward</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      </div>
    </AppLayout>
  );
}
