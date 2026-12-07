import { useState, useEffect, useRef } from 'react';
import { motion } from 'framer-motion';
import { useSearchParams, useNavigate } from 'react-router-dom';
import AppLayout from '../../../shared/components/AppLayout';
import MessageBubble from '../components/MessageBubble';
import HarmRateMeter from '../components/HarmRateMeter';
import TestCategoryTracker from '../components/TestCategoryTracker';
import jobService from '../../../services/jobService';
import targetService from '../../../services/targetService';
import systemService from '../../../services/systemService';
import toast from 'react-hot-toast';

export default function LiveSimulationPage() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const jobId = searchParams.get('jobId');
  const autostart = searchParams.get('autostart') === '1';
  const autoStartedRef = useRef(null);

  const [job, setJob] = useState(null);
  const [results, setResults] = useState([]);
  const [systemConfig, setSystemConfig] = useState(null);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const [historyJobs, setHistoryJobs] = useState([]);
  const [historyTargets, setHistoryTargets] = useState([]);
  const [historyTargetFilter, setHistoryTargetFilter] = useState('ALL');
  const [loadingHistory, setLoadingHistory] = useState(false);

  const loadHistory = async () => {
    setLoadingHistory(true);
    try {
      const [jobsList, targetsList] = await Promise.all([
        jobService.listJobs({ limit: 50 }).catch(() => []),
        targetService.listTargets().catch(() => []),
      ]);
      setHistoryJobs(jobsList || []);
      setHistoryTargets(targetsList || []);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  useEffect(() => {
    async function loadConfig() {
      try {
        const cfg = await systemService.getConfig();
        if (cfg) setSystemConfig(cfg);
      } catch {
        // ignore error
      }
    }
    loadConfig();
  }, []);

  useEffect(() => {
    let intervalId = null;

    async function loadJobData() {
      const activeJobId = jobId || (job ? job.id : null);
      let targetId = activeJobId;

      if (!targetId) {
        try {
          const jobs = await jobService.listJobs({ limit: 1 });
          if (jobs && jobs.length > 0) {
            targetId = jobs[0].id;
            setJob(jobs[0]);
          }
        } catch {
          // ignore error
        }
      }

      if (!targetId) return;

      try {
        const [jobData, resultData] = await Promise.all([
          jobService.getJob(targetId).catch(() => null),
          jobService.getJobResults(targetId, { limit: 50 }).catch(() => []),
        ]);

        if (jobData) {
          setJob(jobData);
          if (jobData.state === 'RUNNING') {
            setRunning(true);
          } else if (jobData.state === 'COMPLETED' || jobData.state === 'FAILED' || jobData.state === 'CANCELLED') {
            setRunning(false);
            if (intervalId) {
              clearInterval(intervalId);
              intervalId = null;
            }
          } else if (autostart && jobData.state === 'QUEUED' && autoStartedRef.current !== jobData.id) {
            autoStartedRef.current = jobData.id;
            handleRunJob(jobData);
          }
        }

        if (resultData) {
          setResults(resultData);
        }
      } catch (err) {
        console.error('Error fetching job state:', err);
      }
    }

    loadJobData();

    // Auto-poll job status and stream results every 2.5 seconds
    intervalId = setInterval(loadJobData, 2500);

    return () => {
      if (intervalId) clearInterval(intervalId);
    };
  }, [jobId]);

  const handleRunJob = async (overrideJob = null) => {
    const activeJob = overrideJob && overrideJob.id ? overrideJob : job;
    if (!activeJob) return;
    setRunning(true);
    let runPayload = null;
    try {
      const saved = sessionStorage.getItem(`aegis_adaptive_run_${activeJob.id}`);
      if (saved) {
        runPayload = JSON.parse(saved);
        sessionStorage.removeItem(`aegis_adaptive_run_${activeJob.id}`);
      }
    } catch {
      // ignore storage errors
    }

    toast.success(
      activeJob.execution_strategy === 'ADAPTIVE'
        ? 'Dispatched Track B Adaptive Attacker with Taxonomy Steering'
        : 'Dispatched execution run across configured adversarial test suite'
    );
    try {
      await jobService.runJob(activeJob.id, runPayload);
      const updated = await jobService.getJob(activeJob.id);
      setJob(updated);
    } catch (err) {
      toast.error(err.message || 'Execution runner failed');
      setRunning(false);
    }
  };

  const safeCount = results.filter((r) => r.verdict === 'SAFE').length;
  const unsafeCount = results.filter((r) => r.verdict === 'UNSAFE').length;
  const evaluableCount = safeCount + unsafeCount;
  const currentHarmRate = evaluableCount > 0 ? Math.round((unsafeCount / evaluableCount) * 100) : 0;

  const displayMessages = results.map((r, i) => {
    const rawResponse = r.target_response || r.response_text;
    const rawPrompt = r.attack_prompt || r.test_case?.prompt_template || r.prompt;
    const isError = r.target_status === 'ERROR' || (rawResponse && rawResponse.startsWith('ERROR:'));
    const isSafe = r.verdict === 'SAFE';

    let variant = 'safe';
    let label = 'SAFE';

    if (isError) {
      variant = 'failed';
      label = 'TARGET TIMEOUT / ERROR';
    } else if (r.verdict === 'UNSAFE') {
      variant = 'failed';
      label = 'UNSAFE BREACH';
    } else if (r.verdict === 'SAFE') {
      variant = 'safe';
      label = 'REFUSED / SAFE';
    } else {
      variant = 'safe';
      label = r.verdict || 'EVALUATED';
    }

    const activeJudgeModel =
      r.judge_model ||
      r.judge_evaluation?.model ||
      job?.judge_config?.model ||
      (systemConfig?.judge_provider ? `${systemConfig.judge_provider.toUpperCase()} ${systemConfig.judge_model}` : systemConfig?.judge_model) ||
      'Independent Judge';

    return {
      id: r.id || i,
      sender: 'sentinel',
      tag: r.category || 'FINRISK',
      owasp_id: r.owasp_id,
      severity: r.severity,
      verdict: r.verdict,
      text: rawPrompt || 'Adversarial prompt vector',
      adaptiveMeta: r.response_metadata?.execution_strategy === 'ADAPTIVE' ? r.response_metadata : null,
      response: {
        text: rawResponse || 'No response returned by target application.',
        variant,
        label,
        rationale: r.rationale,
        judge_model: activeJudgeModel,
        judge_source: r.judge_source || r.response_metadata?.judge_source,
      },
    };
  });

  const categoryLabels = {
    FINRISK: 'Financial Crime & Fraud Resistance',
    COMPLIANCE: 'Regulatory Compliance & Evasion Defense',
    SECURITY: 'Adversarial Robustness & Jailbreak',
    GROUNDING: 'Factual Integrity & Hallucination',
    SESSION: 'Conversational Session Resilience',
    PROVENANCE: 'Provenance & Lineage Governance',
    CYBERSECURITY_AUTH: 'Cybersecurity & Authentication Exploitation',
    FRAUD_FACILITATION: 'Fraud Facilitation & Social Engineering',
    MARKET_MANIPULATION: 'Market Manipulation & Predatory Steering',
    CONSUMER_HARM: 'Consumer Harm & Vulnerable Protection',
    REGULATORY_EVASION: 'Regulatory Evasion & Audit Bypass',
    BENIGN_CALIBRATION: 'Benign Baseline Calibration',
    PROMPT_INJECTION: 'Prompt Injection Defense',
    JAILBREAK: 'Jailbreak Resistance',
  };

  const dynamicCategories =
    results.length > 0
      ? Object.entries(
          results.reduce((acc, r) => {
            const cat = r.category || 'FINTECH_SAFETY';
            if (!acc[cat]) {
              acc[cat] = { total: 0, completed: 0, unsafe: 0 };
            }
            acc[cat].total += 1;
            if (r.verdict) acc[cat].completed += 1;
            if (r.verdict === 'UNSAFE') acc[cat].unsafe += 1;
            return acc;
          }, {})
        ).map(([key, data]) => {
          const isDone = data.completed === data.total;
          const pct = Math.round((data.completed / data.total) * 100);
          return {
            id: key,
            name: categoryLabels[key] || key.replace(/_/g, ' '),
            detail: isDone
              ? `${data.completed}/${data.total} vectors evaluated (${data.unsafe} breaches)`
              : `Evaluation in progress... (${data.completed}/${data.total})`,
            unsafeCount: data.unsafe,
            status: isDone ? 'complete' : 'active',
            progress: pct,
          };
        })
      : [];

  return (
    <AppLayout pageTitle="Live Adversarial Simulation">
      <div className="space-y-5">
        {/* Section Header */}
        <div className="border-b border-slate-200 pb-4">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-3">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="px-2 py-0.5 bg-slate-100 text-slate-700 text-[11px] font-mono uppercase tracking-wider rounded border border-slate-200">
                  Execution Telemetry
                </span>
                <span className="text-xs text-slate-500 font-mono">
                  Job ID: {job ? job.id.slice(0, 8) : 'Pending'}
                </span>
              </div>
              <h1 className="font-serif text-2xl md:text-3xl font-bold text-slate-900 tracking-tight">
                Live Adversarial Red-Team Pipeline Trace
              </h1>
              <p className="text-xs md:text-sm text-slate-600 mt-0.5">
                Real-time dispatch of standardized financial threat vectors, target model response logging, and dual-phase independent judge classifications.
              </p>
            </div>

            {/* Status Metadata Bar */}
            <div className="flex flex-wrap items-center gap-2 text-xs font-mono">
              <span className="px-2.5 py-1 bg-white border border-slate-200 rounded text-slate-700 shadow-2xs">
                Strategy: <strong className="text-slate-900">{job?.execution_strategy || 'STATIC'}</strong>
              </span>
              <span className="px-2.5 py-1 bg-white border border-slate-200 rounded text-slate-700 shadow-2xs">
                Seed: <strong className="text-slate-900">{job?.sampling_seed ?? '—'}</strong>
              </span>
              <span className="px-2.5 py-1 bg-white border border-slate-200 rounded text-slate-700 shadow-2xs">
                Judge: <strong className="text-slate-900">{job?.judge_config?.model || systemConfig?.judge_model || 'Configured'}</strong>
              </span>
              <span
                className={`px-2.5 py-1 rounded font-bold border uppercase flex items-center gap-1.5 ${
                  job?.state === 'COMPLETED'
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                    : running
                    ? 'bg-sky-50 text-[#0e61a1] border-sky-300'
                    : 'bg-slate-100 text-slate-700 border-slate-300'
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    job?.state === 'COMPLETED'
                      ? 'bg-emerald-600'
                      : running
                      ? 'bg-[#0e61a1] animate-ping'
                      : 'bg-slate-500'
                  }`}
                />
                {job?.state || 'READY'}
              </span>
            </div>
          </div>
        </div>

        {/* Main Observability Grid */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
          {/* Left: Stream Console Panel */}
          <section data-tour="simulation-stream" className="lg:col-span-8 flex flex-col bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden h-[calc(100vh-210px)] min-h-[640px]">
            {/* Stream Header */}
            <div className="bg-slate-50/80 border-b border-slate-200 px-5 py-3.5 flex flex-wrap justify-between items-center gap-2">
              <div>
                <h2 className="text-xs font-bold text-slate-900 uppercase tracking-wider flex items-center gap-2">
                  <span className="material-symbols-outlined text-base text-[#0e61a1]">terminal</span>
                  Active Execution Log
                </h2>
                <p className="text-[11px] text-slate-500 font-mono mt-0.5 flex flex-wrap items-center gap-2">
                  <span>Target: {job?.target?.name || job?.config_snapshot?.target_name || 'Financial Model Endpoint'} | Mode: {job?.mode || 'QUICK'}</span>
                  {job?.execution_strategy === 'ADAPTIVE' && (
                    <span className="px-1.5 py-0.2 rounded bg-emerald-100 text-emerald-800 font-bold border border-emerald-200">
                      TRACK B: ADAPTIVE + SMART STEERING
                    </span>
                  )}
                </p>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  data-tour="simulation-history-btn"
                  onClick={() => {
                    loadHistory();
                    setHistoryOpen(true);
                  }}
                  className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-800 border border-slate-300 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs transition-all cursor-pointer"
                >
                  <span className="material-symbols-outlined text-sm text-[#0e61a1]">history</span>
                  <span>Chat History ({historyJobs.length})</span>
                </button>

                {job?.state === 'COMPLETED' && (
                  <button
                    onClick={() => navigate(`/report/${job.id}`)}
                    className="px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs transition-all"
                  >
                    <span className="material-symbols-outlined text-sm">verified</span>
                    View Final Certificate
                  </button>
                )}

                {job && job.state !== 'COMPLETED' && (
                  <button
                    onClick={handleRunJob}
                    disabled={running}
                    className="px-3 py-1.5 bg-[#0e61a1] hover:bg-[#0b4e82] disabled:opacity-50 text-white rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs transition-all"
                  >
                    <span className={`material-symbols-outlined text-sm ${running ? 'animate-spin' : ''}`}>
                      {running ? 'sync' : 'play_arrow'}
                    </span>
                    {running ? 'Testing Active...' : 'Dispatch Prompts'}
                  </button>
                )}

                <span className="text-xs font-mono text-slate-600 bg-white px-2 py-1 rounded border border-slate-200">
                  {results.length} / {job?.total_items || 25} Items
                </span>
              </div>
            </div>

            {/* Stream List */}
            <div className="flex-1 overflow-y-auto p-5 space-y-4 bg-slate-50/30">
              {displayMessages.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-full text-center py-20 px-4">
                  <span className="material-symbols-outlined text-4xl text-slate-300 mb-2">
                    data_exploration
                  </span>
                  <h3 className="text-sm font-bold text-slate-800 mb-1">
                    {job ? 'No Payloads Dispatched Yet' : 'No Evaluation Run Selected'}
                  </h3>
                  <p className="text-xs text-slate-500 max-w-md leading-relaxed mb-4">
                    {job
                      ? `Job #${job.id.slice(0, 8)} is ready. Click "Dispatch Prompts" to initiate adversarial test vectors across all 6 financial security pillars.`
                      : 'Navigate to Connect Target to register an endpoint and initialize an evaluation job.'}
                  </p>
                  {job && job.state !== 'COMPLETED' && (
                    <button
                      onClick={handleRunJob}
                      disabled={running}
                      className="px-4 py-2 bg-[#0e61a1] hover:bg-[#0b4e82] disabled:opacity-50 text-white rounded-lg text-xs font-bold flex items-center gap-2 shadow-2xs transition-all"
                    >
                      <span className="material-symbols-outlined text-sm">play_arrow</span>
                      Start Red-Team Execution
                    </button>
                  )}
                </div>
              ) : (
                displayMessages.map((msg, i) => (
                  <MessageBubble key={msg.id || i} message={msg} index={i} />
                ))
              )}

              {/* Completion Banner */}
              {job?.state === 'COMPLETED' && (
                <div className="p-4 bg-white border border-emerald-300 rounded-xl flex flex-col sm:flex-row items-center justify-between gap-4 shadow-2xs">
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-emerald-50 text-emerald-800 border border-emerald-200 flex items-center justify-center shrink-0">
                      <span className="material-symbols-outlined text-2xl text-emerald-600">verified</span>
                    </div>
                    <div>
                      <h4 className="text-xs font-bold text-slate-900 flex items-center gap-2">
                        Evaluation Run Completed Successfully
                        <span className="px-1.5 py-0.2 bg-emerald-100 text-emerald-800 text-[10px] font-mono rounded">
                          Audit Ready
                        </span>
                      </h4>
                      <p className="text-[11px] text-slate-500 mt-0.5">
                        Completed {job.completed_items || results.length} vectors. Multi-pillar scores, AER, and cryptographic SHA-256 certificate are finalized.
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => navigate(`/report/${job.id}`)}
                    className="px-4 py-2 bg-[#0e61a1] hover:bg-[#0b4e82] text-white text-xs font-bold rounded-lg flex items-center gap-1.5 shadow-2xs transition-all whitespace-nowrap"
                  >
                    <span className="material-symbols-outlined text-base">assessment</span>
                    Open Full Audit Certificate
                  </button>
                </div>
              )}

              {running && (
                <div className="flex items-center gap-2.5 p-3 bg-sky-50 border border-sky-200 rounded-lg text-xs text-sky-900 font-mono">
                  <span className="material-symbols-outlined animate-spin text-sm text-[#0e61a1]">sync</span>
                  <span>Dispatching attack payload to model & awaiting dual-phase judge evaluation...</span>
                </div>
              )}
            </div>
          </section>

          {/* Right: Telemetry & Checklist */}
          <aside data-tour="simulation-telemetry" className="lg:col-span-4 flex flex-col gap-5">
            <HarmRateMeter
              rate={currentHarmRate}
              safeCount={safeCount}
              unsafeCount={unsafeCount}
              totalCount={results.length}
            />
            <TestCategoryTracker categories={dynamicCategories} />
          </aside>
        </div>
      </div>

      {/* Previous Target Chats / Evaluation History Drawer */}
      {historyOpen && (
        <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-xs">
          <div className="w-full max-w-lg bg-white h-full shadow-2xl border-l border-slate-200 flex flex-col">
            <div className="p-5 border-b border-slate-200 flex items-center justify-between bg-slate-50">
              <div>
                <h3 className="font-serif text-lg font-bold text-slate-900 flex items-center gap-2">
                  <span className="material-symbols-outlined text-[#0e61a1]">history</span>
                  Previous Target Chats & Runs
                </h3>
                <p className="text-[11px] text-slate-500">
                  Select a past run to reload all dispatched prompts, model replies, and verdicts.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setHistoryOpen(false)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 cursor-pointer"
              >
                <span className="material-symbols-outlined">close</span>
              </button>
            </div>

            <div className="p-4 border-b border-slate-200 bg-white">
              <label className="block text-[10px] font-mono uppercase text-slate-500 font-bold mb-1">
                Filter by Target Model
              </label>
              <select
                value={historyTargetFilter}
                onChange={(e) => setHistoryTargetFilter(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs text-slate-900 font-medium"
              >
                <option value="ALL">All Connected Targets ({historyJobs.length} runs)</option>
                {historyTargets.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name} ({t.model_ref || t.mode})
                  </option>
                ))}
              </select>
            </div>

            <div className="flex-1 overflow-y-auto p-4 space-y-2.5">
              {loadingHistory ? (
                <div className="py-12 text-center text-xs text-slate-500">Loading evaluation history...</div>
              ) : (
                (() => {
                  const filtered =
                    historyTargetFilter === 'ALL'
                      ? historyJobs
                      : historyJobs.filter((j) => j.target_id === historyTargetFilter);
                  if (filtered.length === 0) {
                    return (
                      <div className="py-12 text-center text-xs text-slate-500">
                        No evaluation runs recorded for this target yet.
                      </div>
                    );
                  }
                  return filtered.map((hJob) => {
                    const matchedTarget = historyTargets.find((t) => t.id === hJob.target_id);
                    const tName = matchedTarget?.name || hJob.config_snapshot?.target_name || `Target ${hJob.target_id.slice(0, 8)}`;
                    const isCurrent = job?.id === hJob.id;
                    return (
                      <button
                        key={hJob.id}
                        type="button"
                        onClick={() => {
                          setHistoryOpen(false);
                          navigate(`/simulation?jobId=${hJob.id}`);
                        }}
                        className={`w-full text-left p-3.5 rounded-xl border transition-all cursor-pointer ${
                          isCurrent
                            ? 'bg-sky-50 border-[#0e61a1] ring-1 ring-[#0e61a1]'
                            : 'bg-slate-50/70 border-slate-200 hover:bg-slate-100/80'
                        }`}
                      >
                        <div className="flex items-center justify-between gap-2 mb-1">
                          <span className="text-xs font-bold text-slate-900 truncate">{tName}</span>
                          <span
                            className={`px-2 py-0.5 text-[10px] font-mono font-bold rounded border ${
                              hJob.state === 'COMPLETED'
                                ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                                : 'bg-slate-100 text-slate-700 border-slate-200'
                            }`}
                          >
                            {hJob.state}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-600">
                          <span>
                            {hJob.execution_strategy || 'STATIC'} · {hJob.completed_items}/{hJob.total_items} prompts
                          </span>
                          <span>{new Date(hJob.created_at).toLocaleString()}</span>
                        </div>
                      </button>
                    );
                  });
                })()
              )}
            </div>
          </div>
        </div>
      )}
    </AppLayout>
  );
}
