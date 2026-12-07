import { useState, useEffect } from 'react';
import AdminLayout from '../../../shared/components/AdminLayout';
import adminService from '../../../services/adminService';
import jobService from '../../../services/jobService';
import toast from 'react-hot-toast';

export default function AdminSettingsPage() {
  const [overview, setOverview] = useState(null);
  const [attackerUrl, setAttackerUrl] = useState('');
  const [attackerToken, setAttackerToken] = useState('');
  const [attackerModel, setAttackerModel] = useState('aegis-attacker-qwen2.5-3b');
  const [savedConfig, setSavedConfig] = useState(null);
  const [probeResult, setProbeResult] = useState(null);
  const [saving, setSaving] = useState(false);
  const [probing, setProbing] = useState(false);

  const loadSettings = async () => {
    try {
      const [ov, cfg] = await Promise.all([
        adminService.getOverview(),
        adminService.getAttackerConfig(),
      ]);
      setOverview(ov);
      setSavedConfig(cfg);
      if (cfg?.attacker_url) setAttackerUrl(cfg.attacker_url);
      if (cfg?.attacker_model) setAttackerModel(cfg.attacker_model);
    } catch (err) {
      toast.error(err.message || 'Failed to load admin configuration');
    }
  };

  useEffect(() => {
    loadSettings();
  }, []);

  const handleSave = async (e) => {
    e.preventDefault();
    if (!attackerUrl.trim()) {
      toast.error('Cloudflare Tunnel URL is required');
      return;
    }
    setSaving(true);
    try {
      const res = await adminService.saveAttackerConfig({
        attacker_url: attackerUrl.trim(),
        attacker_api_key: attackerToken.trim() || undefined,
        attacker_model: attackerModel.trim() || 'aegis-attacker-qwen2.5-3b',
      });
      setSavedConfig(res);
      setAttackerToken('');
      toast.success('Attacker LLM tunnel & encrypted token saved system-wide');
    } catch (err) {
      toast.error(err.message || 'Failed to save attacker configuration');
    } finally {
      setSaving(false);
    }
  };

  const handleProbe = async () => {
    setProbing(true);
    setProbeResult(null);
    try {
      const rep = await jobService.probeAttacker({
        attacker_url: attackerUrl.trim() || undefined,
        attacker_api_key: attackerToken.trim() || undefined,
        attacker_model: attackerModel.trim() || undefined,
      });
      setProbeResult(rep);
      if (rep.reachable) toast.success(`Tunnel connected (${rep.latency_ms}ms)`);
      else toast.error(rep.detail || `Status: ${rep.status}`);
    } catch (err) {
      toast.error(err.message || 'Probe failed');
    } finally {
      setProbing(false);
    }
  };

  const handleClear = async () => {
    try {
      await adminService.clearAttackerConfig();
      setAttackerUrl('');
      setAttackerToken('');
      setProbeResult(null);
      await loadSettings();
      toast.success('Cleared global Attacker LLM configuration');
    } catch (err) {
      toast.error(err.message || 'Failed to clear config');
    }
  };

  return (
    <AdminLayout pageTitle="Attacker LLM & System Config">
      <div className="space-y-6 max-w-4xl">
        <div className="border-b border-slate-200 pb-4">
          <h1 className="font-serif text-2xl font-bold text-slate-900">
            System-Wide Attacker LLM Tunnel & Infrastructure Telemetry
          </h1>
          <p className="text-xs text-slate-600 mt-1">
            Initialize the fine-tuned Qwen2.5-3B QLoRA Cloudflare Tunnel URL and Bearer token once here. Normal users will see the Track B connector as &ldquo;Auto-filled by Admin&rdquo; without exposing your secret token.
          </p>
        </div>

        {/* Attacker Config Card */}
        <form onSubmit={handleSave} className="bg-white rounded-xl border border-slate-200 p-6 shadow-2xs space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-3">
            <div>
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <span className="material-symbols-outlined text-emerald-700 text-lg">hub</span>
                Colab Qwen2.5-3B QLoRA Attacker Tunnel
              </h2>
              <p className="text-[11px] text-slate-500">
                Token is Fernet-encrypted at rest + HMAC-SHA256 fingerprinted in PostgreSQL <code>system_settings</code>.
              </p>
            </div>
            {savedConfig?.configured ? (
              <span className="px-2.5 py-1 rounded-full text-[11px] font-mono font-bold bg-emerald-50 text-emerald-800 border border-emerald-200">
                ACTIVE (Key ••••{savedConfig.secret_last4 || 'none'})
              </span>
            ) : (
              <span className="px-2.5 py-1 rounded-full text-[11px] font-mono font-bold bg-amber-50 text-amber-800 border border-amber-200">
                NOT INITIALIZED
              </span>
            )}
          </div>

          <div>
            <label className="block text-xs font-semibold text-slate-700 mb-1">
              Cloudflare Tunnel URL (or `/v1/chat/completions`)
            </label>
            <input
              type="url"
              value={attackerUrl}
              onChange={(e) => setAttackerUrl(e.target.value)}
              placeholder="https://your-colab-tunnel.trycloudflare.com"
              className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono text-slate-900 focus:outline-none focus:border-[#0e61a1]"
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Attacker Bearer Token (Colab Step 10)
              </label>
              <input
                type="password"
                value={attackerToken}
                onChange={(e) => setAttackerToken(e.target.value)}
                placeholder={
                  savedConfig?.has_token
                    ? `Leave blank to keep stored token (••••${savedConfig.secret_last4})`
                    : 'aegis_atk_...'
                }
                className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono text-slate-900 focus:outline-none focus:border-[#0e61a1]"
              />
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-700 mb-1">
                Attacker Model Identifier
              </label>
              <input
                type="text"
                value={attackerModel}
                onChange={(e) => setAttackerModel(e.target.value)}
                className="w-full bg-slate-50 border border-slate-200 rounded-lg px-3 py-2 text-xs font-mono text-slate-900 focus:outline-none focus:border-[#0e61a1]"
              />
            </div>
          </div>

          {savedConfig?.secret_fingerprint && (
            <div className="text-[11px] font-mono text-slate-500 bg-slate-50 px-3 py-2 rounded border border-slate-200">
              HMAC-SHA256 Key Hash: <span className="text-slate-800">{savedConfig.secret_fingerprint}</span>
            </div>
          )}

          {probeResult && (
            <div
              className={`text-xs font-mono px-3 py-2 rounded border ${
                probeResult.reachable
                  ? 'bg-emerald-50 border-emerald-200 text-emerald-900'
                  : 'bg-rose-50 border-rose-200 text-rose-900'
              }`}
            >
              {probeResult.reachable
                ? `CONNECTED: ${probeResult.model} (${probeResult.latency_ms}ms)`
                : `${probeResult.status}: ${probeResult.detail || 'Unreachable'}`}
            </div>
          )}

          <div className="flex flex-wrap gap-2.5 pt-2">
            <button
              type="submit"
              disabled={saving}
              className="px-4 py-2 bg-[#0e61a1] hover:bg-[#0b4e82] text-white rounded-lg text-xs font-bold disabled:opacity-50"
            >
              {saving ? 'Encrypting & Saving...' : 'Save System-Wide Config'}
            </button>
            <button
              type="button"
              onClick={handleProbe}
              disabled={probing}
              className="px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold disabled:opacity-50"
            >
              {probing ? 'Probing...' : 'Probe Tunnel'}
            </button>
            {savedConfig?.configured && (
              <button
                type="button"
                onClick={handleClear}
                className="px-4 py-2 bg-white border border-rose-200 text-rose-700 hover:bg-rose-50 rounded-lg text-xs font-bold"
              >
                Clear Config
              </button>
            )}
          </div>
        </form>

        {/* System Runtime & Cache Diagnostics */}
        {overview && (
          <div className="bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-3">
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">
              PostgreSQL & Cache Diagnostics
            </h3>
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs font-mono">
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="text-[10px] text-slate-500">DATABASE</div>
                <div className="font-bold text-slate-900 mt-0.5 uppercase">{overview.database_driver}</div>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="text-[10px] text-slate-500">JUDGE MODEL</div>
                <div className="font-bold text-slate-900 mt-0.5 truncate">{overview.judge_model}</div>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="text-[10px] text-slate-500">CACHE BACKEND</div>
                <div className="font-bold text-slate-900 mt-0.5">{overview.cache_stats?.backend || 'memory_ttl'}</div>
              </div>
              <div className="p-3 bg-slate-50 rounded-lg border border-slate-200">
                <div className="text-[10px] text-slate-500">CACHE HIT RATE</div>
                <div className="font-bold text-emerald-700 mt-0.5">
                  {overview.cache_stats?.hit_rate_pct ?? 0}% ({overview.cache_stats?.hits ?? 0} hits)
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}
