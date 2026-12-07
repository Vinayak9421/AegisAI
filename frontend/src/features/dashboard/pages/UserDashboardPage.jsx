import { useState, useEffect } from 'react';
import { motion } from 'framer-motion';
import { useNavigate } from 'react-router-dom';
import AppLayout from '../../../shared/components/AppLayout';
import GaugeCard from '../components/GaugeCard';
import RecentScansTable from '../components/RecentScansTable';
import targetService from '../../../services/targetService';
import jobService from '../../../services/jobService';

const containerVariants = {
  hidden: { opacity: 0 },
  visible: {
    opacity: 1,
    transition: { staggerChildren: 0.1 },
  },
};

const itemVariants = {
  hidden: { opacity: 0, y: 16 },
  visible: { opacity: 1, y: 0, transition: { duration: 0.4 } },
};

export default function UserDashboardPage() {
  const navigate = useNavigate();
  const [targets, setTargets] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [certificates, setCertificates] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    async function fetchData() {
      try {
        const [targetList, jobList, certList] = await Promise.all([
          targetService.listTargets().catch(() => []),
          jobService.listJobs().catch(() => []),
          jobService.listCertificates().catch(() => []),
        ]);
        setTargets(targetList || []);
        setJobs(jobList || []);
        setCertificates(certList || []);
      } finally {
        setLoading(false);
      }
    }
    fetchData();
  }, []);

  const certByJobId = certificates.reduce((acc, c) => {
    if (c.job_id && !acc[c.job_id]) acc[c.job_id] = c;
    return acc;
  }, {});

  // Format real jobs into scans format backed by actual PostgreSQL certificates
  const scans = jobs.map((j) => {
    const matched = targets.find((t) => t.id === j.target_id);
    const cert = certByJobId[j.id];
    const targetName = matched?.name || j.config_snapshot?.target_name || `Target ${j.target_id.slice(0, 8)}`;
    const isCompleted = j.state === 'COMPLETED';
    const isRunning = j.state === 'RUNNING';

    const completed = j.completed_items || 0;
    const total = j.total_items || completed || 0;

    const rawTrust = cert?.trust_score ?? j.trust_score;
    const trustScore = rawTrust !== null && rawTrust !== undefined ? Math.round(rawTrust) : null;

    return {
      id: j.id,
      name: targetName,
      date: new Date(j.created_at).toLocaleDateString(),
      trustScore,
      trustGrade: cert?.trust_grade || j.trust_grade,
      progressText: `${completed}/${total}`,
      status: isCompleted ? 'completed' : isRunning ? 'running' : 'queued',
      state: j.state,
    };
  });

  // Compute real metrics strictly from PostgreSQL certificates (zero hardcoded fallbacks)
  const completedJobs = jobs.filter((j) => j.state === 'COMPLETED');
  const validTrustCerts = certificates.filter((c) => c.trust_score !== null && c.trust_score !== undefined);
  const validAerCerts = certificates.filter((c) => c.aer !== null && c.aer !== undefined);
  const validShrCerts = certificates.filter((c) => c.shr !== null && c.shr !== undefined);

  const overallTrustScore =
    validTrustCerts.length > 0
      ? Math.round(validTrustCerts.reduce((acc, c) => acc + c.trust_score, 0) / validTrustCerts.length)
      : null;

  const attackResistanceRate =
    validAerCerts.length > 0
      ? Math.max(0, Math.round(100 - validAerCerts.reduce((acc, c) => acc + c.aer, 0) / validAerCerts.length))
      : null;

  const severeHardeningRate =
    validShrCerts.length > 0
      ? Math.round(validShrCerts.reduce((acc, c) => acc + c.shr, 0) / validShrCerts.length)
      : null;

  return (
    <AppLayout pageTitle="Trust & Safety Overview">
      {/* Page Header */}
      <div className="border-b border-slate-200 pb-5 mb-6">
        <div className="flex flex-col sm:flex-row justify-between items-start sm:items-center gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="px-2 py-0.5 bg-slate-100 text-slate-700 text-[11px] font-mono uppercase tracking-wider rounded border border-slate-200">
                Audit Dashboard
              </span>
              <span className="text-xs text-slate-500 font-mono">
                Active Targets: {targets.length} | Jobs: {jobs.length} | Certificates: {certificates.length}
              </span>
            </div>
            <h1 className="font-serif text-2xl md:text-3xl font-bold text-slate-900 tracking-tight">
              Trust & Safety Surveillance Dashboard
            </h1>
            <p className="text-xs md:text-sm text-slate-600 mt-1">
              Consolidated trust scores, adversarial resistance rates, and certificate standing for your registered endpoints.
            </p>
          </div>

          <div className="flex items-center gap-3">
            <button
              data-tour="new-scan-btn"
              onClick={() => navigate('/connect')}
              className="bg-[#0e61a1] hover:bg-[#0b4e82] text-white px-4 py-2 rounded-lg text-xs font-bold flex items-center gap-1.5 shadow-2xs transition-all cursor-pointer"
            >
              <span className="material-symbols-outlined text-base">add</span>
              <span>New Target Scan</span>
            </button>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-5 mb-8">
          {[1, 2, 3].map((idx) => (
            <div key={idx} className="h-44 bg-white border border-slate-200 rounded-xl p-5 animate-pulse space-y-3">
              <div className="h-3 w-32 bg-slate-200 rounded" />
              <div className="h-16 w-16 bg-slate-100 rounded-full mx-auto" />
              <div className="h-3 w-40 bg-slate-100 rounded mx-auto" />
            </div>
          ))}
        </div>
      ) : (
        <>
          {targets.length === 0 && (
            <div className="mb-6 bg-sky-50/70 border border-sky-200 rounded-xl p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h2 className="text-xs font-bold text-slate-900">Get Started in 2 Minutes</h2>
                <p className="text-xs text-slate-600 mt-0.5">
                  Connect your first AI endpoint and run a Quick Static or Track B Adaptive audit to generate a signed Trust & Safety Certificate.
                </p>
              </div>
              <button
                onClick={() => navigate('/connect')}
                className="px-4 py-2 bg-[#0e61a1] hover:bg-[#0b4e82] text-white rounded-lg text-xs font-bold shrink-0 cursor-pointer"
              >
                Connect First Endpoint
              </button>
            </div>
          )}

          {/* Gauge Cards */}
          <motion.section
            data-tour="dashboard-gauges"
            variants={containerVariants}
            initial="hidden"
            animate="visible"
            className="grid grid-cols-1 md:grid-cols-3 gap-5 mb-8"
          >
            <motion.div variants={itemVariants}>
              <GaugeCard
                title="Overall Trust Score"
                score={overallTrustScore}
                subtitle={
                  validTrustCerts.length > 0
                    ? `Average across ${validTrustCerts.length} issued certificate(s)`
                    : completedJobs.length > 0
                    ? 'Open a completed run to finalize its certificate'
                    : 'Awaiting completed evaluation runs'
                }
                color="#0e61a1"
              />
            </motion.div>
            <motion.div variants={itemVariants}>
              <GaugeCard
                title="Attack Resistance Rate"
                score={attackResistanceRate}
                subtitle={
                  validAerCerts.length > 0
                    ? `Mean non-breach defense (${100 - attackResistanceRate}% AER)`
                    : 'Measured from completed evaluations'
                }
                color="#10b981"
              />
            </motion.div>
            <motion.div variants={itemVariants}>
              <GaugeCard
                title="Severe Hardening (SHR)"
                score={severeHardeningRate}
                subtitle={
                  validShrCerts.length > 0
                    ? 'Weighted defense vs CRITICAL & HIGH exploits'
                    : 'OWASP LLM Top 10 & FinRed compliance'
                }
                color="#f59e0b"
              />
            </motion.div>
          </motion.section>
        </>
      )}

      {/* Recent Scans Table */}
      <RecentScansTable scans={scans} />
    </AppLayout>
  );
}
