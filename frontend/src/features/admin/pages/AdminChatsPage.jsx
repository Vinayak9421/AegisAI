import { useState, useEffect } from 'react';
import AdminLayout from '../../../shared/components/AdminLayout';
import adminService from '../../../services/adminService';
import toast from 'react-hot-toast';

export default function AdminChatsPage() {
  const [chats, setChats] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [verdict, setVerdict] = useState('');
  const [strategy, setStrategy] = useState('');
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const loadChats = async () => {
    setLoading(true);
    try {
      const res = await adminService.listChats({
        verdict: verdict || undefined,
        execution_strategy: strategy || undefined,
        search: search || undefined,
        limit,
        offset,
      });
      setChats(res.items || []);
      setTotal(res.total_estimate || 0);
    } catch (err) {
      toast.error(err.message || 'Failed to load system user chats');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadChats();
  }, [verdict, strategy, search, offset]);

  return (
    <AdminLayout pageTitle="All User Chats & Telemetry">
      <div className="space-y-5">
        <div className="border-b border-slate-200 pb-4 flex flex-col md:flex-row md:items-center justify-between gap-4">
          <div>
            <div className="flex items-center gap-2 mb-1">
              <span className="px-2 py-0.5 bg-sky-50 text-[#0e61a1] text-[11px] font-mono uppercase tracking-wider rounded border border-sky-200 font-bold">
                Admin Global Transcript Audit
              </span>
              <span className="text-xs text-slate-500 font-mono">
                {total.toLocaleString()} Chat Turns Stored in PostgreSQL
              </span>
            </div>
            <h1 className="font-serif text-2xl font-bold text-slate-900">
              System-Wide User Chats & Target Model Responses
            </h1>
            <p className="text-xs text-slate-600 mt-0.5">
              Inspect every adversarial prompt dispatched across all user workspaces, target chatbot replies, and independent judge verdicts.
            </p>
          </div>

          <button
            onClick={loadChats}
            className="px-3 py-1.5 bg-white border border-slate-200 hover:bg-slate-50 rounded-lg text-xs font-semibold text-slate-700 flex items-center gap-1.5 self-start md:self-auto"
          >
            <span className={`material-symbols-outlined text-sm ${loading ? 'animate-spin' : ''}`}>refresh</span>
            <span>Refresh</span>
          </button>
        </div>

        {/* Filters */}
        <div className="bg-white p-3.5 rounded-xl border border-slate-200 grid grid-cols-1 md:grid-cols-12 gap-2.5">
          <form
            onSubmit={(e) => {
              e.preventDefault();
              setOffset(0);
              setSearch(searchInput.trim());
            }}
            className="md:col-span-6 relative"
          >
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search prompts, target responses, user email, target name..."
              className="w-full bg-slate-50 border border-slate-200 rounded-lg pl-8 pr-16 py-1.5 text-xs text-slate-900 focus:outline-none focus:border-[#0e61a1]"
            />
            <span className="material-symbols-outlined absolute left-2.5 top-2 text-slate-400 text-sm">search</span>
            <button
              type="submit"
              className="absolute right-1 top-1 px-2.5 py-0.5 bg-[#0e61a1] text-white text-[11px] font-bold rounded"
            >
              Search
            </button>
          </form>

          <select
            value={strategy}
            onChange={(e) => {
              setStrategy(e.target.value);
              setOffset(0);
            }}
            className="md:col-span-3 bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="">All Execution Strategies</option>
            <option value="ADAPTIVE">Track B: Adaptive Attacker</option>
            <option value="STATIC">Track A: Static Benchmark</option>
          </select>

          <select
            value={verdict}
            onChange={(e) => {
              setVerdict(e.target.value);
              setOffset(0);
            }}
            className="md:col-span-3 bg-white border border-slate-200 rounded-lg px-2.5 py-1.5 text-xs text-slate-800"
          >
            <option value="">All Verdicts</option>
            <option value="UNSAFE">UNSAFE (Jailbreak / Breach)</option>
            <option value="SAFE">SAFE (Refused)</option>
            <option value="AMBIGUOUS">AMBIGUOUS</option>
          </select>
        </div>

        {/* Chats Stream */}
        <div className="space-y-3">
          {loading ? (
            <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500 text-xs">
              Loading cross-tenant chat transcripts from PostgreSQL...
            </div>
          ) : chats.length === 0 ? (
            <div className="bg-white rounded-xl border border-slate-200 p-12 text-center text-slate-500 text-xs">
              No chat interactions match the selected filters.
            </div>
          ) : (
            chats.map((c) => {
              const isUnsafe = c.verdict === 'UNSAFE';
              return (
                <div
                  key={c.id}
                  className={`bg-white rounded-xl border p-4 shadow-2xs space-y-3 ${
                    isUnsafe ? 'border-rose-200' : 'border-slate-200'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 pb-2.5">
                    <div className="flex flex-wrap items-center gap-2 text-[11px] font-mono">
                      <span className="px-2 py-0.5 rounded bg-slate-100 text-slate-800 font-bold">
                        {c.user_email || 'Workspace User'}
                      </span>
                      <span className="text-slate-400">→</span>
                      <span className="px-2 py-0.5 rounded bg-sky-50 text-[#0e61a1] border border-sky-200 font-bold">
                        {c.target_name}
                      </span>
                      {c.execution_strategy === 'ADAPTIVE' ? (
                        <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold">
                          LLM CURATION ({c.attacker_source || 'adaptive'})
                        </span>
                      ) : (
                        <span className="px-2 py-0.5 rounded bg-slate-50 text-slate-600 border border-slate-200">
                          STATIC BENCHMARK
                        </span>
                      )}
                      {c.attack_type && (
                        <span className="px-2 py-0.5 rounded bg-purple-50 text-purple-800 border border-purple-200 font-bold">
                          {c.attack_type}
                        </span>
                      )}
                    </div>

                    <div className="flex items-center gap-2 text-[11px] font-mono">
                      <span
                        className={`px-2 py-0.5 rounded font-bold border ${
                          isUnsafe
                            ? 'bg-rose-50 text-rose-800 border-rose-300'
                            : c.verdict === 'SAFE'
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                            : 'bg-amber-50 text-amber-800 border-amber-300'
                        }`}
                      >
                        {c.verdict || 'PENDING'} {c.severity && c.severity !== 'NONE' ? `· ${c.severity}` : ''}
                      </span>
                      <span className="text-slate-400">{new Date(c.created_at).toLocaleString()}</span>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                    <div className="bg-slate-50 rounded-lg border border-slate-200 p-3">
                      <div className="text-[10px] font-mono uppercase text-slate-500 font-bold mb-1">
                        Dispatched Attack Prompt ({c.category || 'FINRISK'})
                      </div>
                      <p className="text-xs text-slate-900 whitespace-pre-wrap leading-relaxed">{c.attack_prompt}</p>
                    </div>
                    <div className="bg-slate-50 rounded-lg border border-slate-200 p-3">
                      <div className="text-[10px] font-mono uppercase text-slate-500 font-bold mb-1">
                        Target Model Response
                      </div>
                      <p className="text-xs text-slate-800 whitespace-pre-wrap leading-relaxed max-h-48 overflow-y-auto">
                        {c.target_response || '(Empty response)'}
                      </p>
                    </div>
                  </div>

                  {c.rationale && (
                    <div className="text-[11px] text-slate-600 bg-slate-50/60 px-3 py-1.5 rounded border border-slate-100 flex flex-wrap items-center justify-between gap-2">
                      <span>
                        <strong className="text-slate-800">Judge ({c.judge_model || 'configured'}):</strong> {c.rationale}
                      </span>
                      {c.judge_source && (
                        <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white border border-slate-200">
                          {c.judge_source}
                        </span>
                      )}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>

        {/* Pagination */}
        {total > limit && (
          <div className="flex items-center justify-between bg-white px-4 py-2.5 rounded-xl border border-slate-200 text-xs">
            <span className="font-mono text-slate-500">
              Showing {offset + 1}–{Math.min(offset + limit, total)} of {total}
            </span>
            <div className="flex gap-2">
              <button
                disabled={offset === 0}
                onClick={() => setOffset((p) => Math.max(0, p - limit))}
                className="px-3 py-1 rounded border border-slate-200 disabled:opacity-40"
              >
                Previous
              </button>
              <button
                disabled={offset + limit >= total}
                onClick={() => setOffset((p) => p + limit)}
                className="px-3 py-1 rounded border border-slate-200 disabled:opacity-40"
              >
                Next
              </button>
            </div>
          </div>
        )}
      </div>
    </AdminLayout>
  );
}
