import { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import AdminLayout from '../../../shared/components/AdminLayout';
import StatCard from '../components/StatCard';
import EvaluationTable from '../components/EvaluationTable';
import adminService from '../../../services/adminService';
import benchmarkService from '../../../services/benchmarkService';

export default function AdminOverviewPage() {
  const [overview, setOverview] = useState(null);
  const [evaluations, setEvaluations] = useState([]);
  const [certificates, setCertificates] = useState([]);
  const [attackerCfg, setAttackerCfg] = useState(null);
  const [sources, setSources] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function loadAdminData() {
      try {
        const [ov, evalRes, certRes, atkCfg, srcList] = await Promise.all([
          adminService.getOverview().catch(() => null),
          adminService.listEvaluations({ limit: 50 }).catch(() => ({ items: [] })),
          adminService.listCertificates({ limit: 25 }).catch(() => ({ items: [] })),
          adminService.getAttackerConfig().catch(() => null),
          benchmarkService.listSources().catch(() => []),
        ]);
        setOverview(ov);
        setEvaluations(evalRes?.items || []);
        setCertificates(certRes?.items || []);
        setAttackerCfg(atkCfg);
        setSources(srcList || []);
      } finally {
        setLoading(false);
      }
    }
    loadAdminData();
  }, []);

  const totalPrompts = sources.reduce((acc, s) => acc + (s.total_test_cases || s.total_prompts || 0), 0);

  const tableRows = evaluations.map((job) => {
    const score = job.trust_score !== null && job.trust_score !== undefined ? Math.round(job.trust_score) : null;
    let status = 'queued';
    if (job.state === 'RUNNING') status = 'running';
    else if (job.state === 'COMPLETED' || job.completed_items > 0) {
      if (job.trust_grade === 'Grade A' || (score && score >= 90)) status = 'passed';
      else if (job.trust_grade === 'Grade B' || (score && score >= 75)) status = 'warning';
      else status = 'critical';
    }
    return {
      id: job.id,
      client: job.creator_email || job.tenant_name,
      project: job.target_name,
      model: `${job.mode} · ${job.chat_results_count} chats`,
      trustScore: score,
      status,
      lastRun: new Date(job.created_at).toLocaleDateString(),
    };
  });

  return (
    <AdminLayout pageTitle="Security Operations Center">
      <div className="space-y-6">
        <div className="border-b border-slate-200 pb-5">
          <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
            <div>
              <div className="flex items-center gap-2 mb-1">
                <span className="px-2 py-0.5 bg-slate-100 text-slate-700 text-[11px] font-mono uppercase tracking-wider rounded border border-slate-200">
                  SOC Threat Register
                </span>
                <span className="text-xs text-slate-500 font-mono">
                  Cache: {overview?.cache_stats?.backend || 'memory_ttl'} ({overview?.cache_stats?.hit_rate_pct ?? 0}% hits)
                </span>
              </div>
              <h1 className="font-serif text-2xl md:text-3xl font-bold text-slate-900 tracking-tight">
                Security Operations Center — System-Wide Metrics & Audit
              </h1>
              <p className="text-xs md:text-sm text-slate-600 mt-1">
                Cross-tenant PostgreSQL metrics across registered users, encrypted API credentials, user chat transcripts, certificates, and adaptive attacker state.
              </p>
            </div>
            <div className="flex items-center gap-2 bg-white px-3 py-1.5 rounded-lg border border-slate-200 shadow-2xs text-xs font-mono text-slate-700 shrink-0">
              <span className="w-2 h-2 rounded-full bg-emerald-500" />
              <span>
                {overview?.database_driver ? overview.database_driver.toUpperCase() : 'POSTGRESQL'}: Connected
              </span>
            </div>
          </div>
        </div>

        {/* Stat Cards Grid */}
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            label="System Users & Tenants"
            value={overview ? `${overview.total_users}` : '—'}
            icon="group"
            trend={overview ? `${overview.active_users} active · ${overview.total_tenants} tenants` : undefined}
            trendLabel={overview ? `${overview.active_auth_sessions} active sessions` : 'PostgreSQL users'}
          />
          <StatCard
            label="User Chats & Audits"
            value={overview ? `${overview.total_chat_responses}` : '—'}
            icon="forum"
            trend={overview ? `${overview.total_jobs} jobs · ${overview.total_certificates} certs` : undefined}
            trendLabel="Persisted prompt + response turns"
          />
          <StatCard
            label="Targets & Hashed Keys"
            value={overview ? `${overview.total_targets}` : '—'}
            icon="key"
            trend={overview ? `${overview.active_credentials} active HMAC keys` : undefined}
            trendLabel={`${totalPrompts > 0 ? totalPrompts.toLocaleString() : '5,782'} benchmark vectors`}
          />
          <StatCard
            label="Independent Judge & Cache"
            value={overview?.judge_model || 'qwen/qwen3.8-27b'}
            icon="gavel"
            trend={overview?.judge_provider ? `${overview.judge_provider.toUpperCase()} Engine` : 'GROQ Engine'}
            trendLabel={`Cache hit rate: ${overview?.cache_stats?.hit_rate_pct ?? 0}%`}
          />
        </div>

        {/* Admin Attacker Tunnel Banner + Quick Actions */}
        <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs flex flex-col md:flex-row md:items-center justify-between gap-3">
          <div className="space-y-0.5">
            <div className="text-xs font-bold text-slate-900 flex items-center gap-2">
              <span className="material-symbols-outlined text-emerald-700 text-base">psychology</span>
              Global Adaptive Attacker Tunnel (Qwen2.5-3B QLoRA)
              <span
                className={`px-2 py-0.5 text-[10px] font-mono font-bold rounded-full border ${
                  attackerCfg?.configured
                    ? 'bg-emerald-50 text-emerald-800 border-emerald-200'
                    : 'bg-amber-50 text-amber-800 border-amber-200'
                }`}
              >
                {attackerCfg?.configured ? `AUTO-FILL ACTIVE (••••${attackerCfg.secret_last4 || 'none'})` : 'NOT CONFIGURED'}
              </span>
            </div>
            <p className="text-[11px] text-slate-500 font-mono">
              {attackerCfg?.configured
                ? `Endpoint: ${attackerCfg.attacker_url} · Users automatically inherit this tunnel without seeing raw tokens.`
                : 'Configure a Colab Cloudflare URL + token so all users get Track B Adaptive Attacker auto-filled.'}
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            <Link
              to="/admin/settings"
              className="px-3 py-1.5 rounded-lg bg-[#0e61a1] text-white text-xs font-bold"
            >
              Configure Tunnel & Token
            </Link>
            <Link
              to="/admin/chats"
              className="px-3 py-1.5 rounded-lg border border-slate-200 bg-slate-50 text-slate-800 text-xs font-bold"
            >
              Inspect User Chats
            </Link>
          </div>
        </div>

        <EvaluationTable evaluations={tableRows} loading={loading} />

        {/* Recent Certificates */}
        {certificates.length > 0 && (
          <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900 mb-3">
              Generated Trust & Safety Certificates ({certificates.length})
            </h3>
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
              {certificates.slice(0, 6).map((c) => (
                <Link
                  key={c.id}
                  to={`/report/${c.job_id}`}
                  className="p-3 rounded-lg border border-slate-200 hover:border-[#0e61a1] bg-slate-50/50 block"
                >
                  <div className="flex items-center justify-between text-[11px] font-mono mb-1">
                    <span className="font-bold text-[#0e61a1]">{c.certificate_number}</span>
                    <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 font-bold">
                      {c.trust_grade || 'READY'}
                    </span>
                  </div>
                  <div className="text-xs font-bold text-slate-900">{c.target_name}</div>
                  <div className="text-[11px] text-slate-500 font-mono mt-1">
                    Trust: {c.trust_score ?? '—'}% · AER: {c.aer ?? '—'}% · SHR: {c.shr ?? '—'}%
                  </div>
                </Link>
              ))}
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}
