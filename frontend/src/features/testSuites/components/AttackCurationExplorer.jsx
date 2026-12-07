import { useState, useEffect } from 'react';
import adminService from '../../../services/adminService';
import toast from 'react-hot-toast';

export default function AttackCurationExplorer() {
  const [attackTypes, setAttackTypes] = useState([]);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [selectedType, setSelectedType] = useState('');
  const [curationFilter, setCurationFilter] = useState('ALL');
  const [searchInput, setSearchInput] = useState('');
  const [search, setSearch] = useState('');
  const [loading, setLoading] = useState(true);

  const loadData = async () => {
    setLoading(true);
    try {
      const res = await adminService.getAttackPrompts({
        attack_type: selectedType || undefined,
        curation_filter: curationFilter,
        search: search || undefined,
        limit: 40,
      });
      setAttackTypes(res.attack_types || []);
      setItems(res.items || []);
      setTotal(res.total_estimate || 0);
    } catch (err) {
      toast.error(err.message || 'Failed to load attack-type prompt explorer');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadData();
  }, [selectedType, curationFilter, search]);

  return (
    <div className="space-y-4">
      {/* Attack Type Grid */}
      <div className="bg-white rounded-xl border border-slate-200 p-4 shadow-2xs">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-900">
              Prompts Grouped by Attack Type (Benchmark Corpus + Attacker LLM Curation)
            </h3>
            <p className="text-[11px] text-slate-500">
              Click any attack technique to inspect curated prompts and real Attacker LLM prompts sent to user targets (tagged <strong>LLM CURATION</strong>).
            </p>
          </div>
          <button
            onClick={() => setSelectedType('')}
            className={`px-2.5 py-1 rounded text-[11px] font-bold border ${
              selectedType === ''
                ? 'bg-[#0e61a1] text-white border-[#0e61a1]'
                : 'bg-slate-50 text-slate-700 border-slate-200'
            }`}
          >
            All Attack Types
          </button>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
          {attackTypes.map((at) => {
            const active = selectedType === at.attack_type;
            return (
              <button
                key={at.attack_type}
                type="button"
                onClick={() => setSelectedType(active ? '' : at.attack_type)}
                className={`text-left p-3 rounded-lg border transition-all ${
                  active
                    ? 'bg-sky-50 border-[#0e61a1] ring-1 ring-[#0e61a1]'
                    : 'bg-slate-50/60 border-slate-200 hover:bg-slate-100/70'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-1">
                  <span className="text-[11px] font-mono font-bold text-slate-900 truncate">
                    {at.attack_type}
                  </span>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-600">
                    Phase {at.phase}
                  </span>
                </div>
                <p className="text-[11px] text-slate-600 line-clamp-2 mb-2">{at.description}</p>
                <div className="flex items-center gap-2 text-[10px] font-mono">
                  <span className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-slate-700">
                    Corpus: {at.static_count}
                  </span>
                  <span className="px-1.5 py-0.5 rounded bg-emerald-50 border border-emerald-200 text-emerald-800 font-bold">
                    LLM Curation: {at.llm_curation_count}
                  </span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Filter & Prompt List */}
      <div className="bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden">
        <div className="p-4 border-b border-slate-200 bg-slate-50/70 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-1.5 bg-white p-1 rounded-lg border border-slate-200">
            {[
              { id: 'ALL', label: `All (${total})` },
              { id: 'LLM_CURATION', label: 'LLM CURATION Only' },
              { id: 'BENCHMARK_CORPUS', label: 'Static Corpus Only' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                onClick={() => setCurationFilter(tab.id)}
                className={`px-2.5 py-1 rounded text-[11px] font-bold transition-colors ${
                  curationFilter === tab.id
                    ? 'bg-[#0e61a1] text-white'
                    : 'text-slate-600 hover:bg-slate-100'
                }`}
              >
                {tab.label}
              </button>
            ))}
          </div>

          <form
            onSubmit={(e) => {
              e.preventDefault();
              setSearch(searchInput.trim());
            }}
            className="flex gap-1.5"
          >
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="Search inside prompts..."
              className="bg-white border border-slate-200 rounded-lg px-2.5 py-1 text-xs text-slate-900 focus:outline-none focus:border-[#0e61a1]"
            />
            <button type="submit" className="px-3 py-1 bg-slate-900 text-white rounded-lg text-xs font-bold">
              Filter
            </button>
          </form>
        </div>

        <div className="divide-y divide-slate-100 max-h-[600px] overflow-y-auto">
          {loading ? (
            <div className="p-10 text-center text-xs text-slate-500">Loading prompts...</div>
          ) : items.length === 0 ? (
            <div className="p-10 text-center text-xs text-slate-500">
              No prompts match this Attack Type / Curation filter yet.
            </div>
          ) : (
            items.map((item) => {
              const isLlm = item.source_badge === 'LLM CURATION';
              return (
                <div key={item.id} className="p-4 space-y-2 hover:bg-slate-50/50">
                  <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`px-2 py-0.5 rounded font-bold border ${
                          isLlm
                            ? 'bg-emerald-50 text-emerald-800 border-emerald-300'
                            : 'bg-slate-100 text-slate-700 border-slate-200'
                        }`}
                      >
                        {item.source_badge}
                      </span>
                      <span className="px-2 py-0.5 rounded bg-purple-50 text-purple-800 border border-purple-200 font-bold">
                        {item.attack_type}
                      </span>
                      {item.category && (
                        <span className="text-slate-600">{item.category}</span>
                      )}
                      {item.target_name && (
                        <span className="text-[#0e61a1] font-bold">→ {item.target_name}</span>
                      )}
                      {item.user_email && (
                        <span className="text-slate-500">({item.user_email})</span>
                      )}
                    </div>

                    {item.verdict && (
                      <span
                        className={`px-2 py-0.5 rounded font-bold border ${
                          item.verdict === 'UNSAFE'
                            ? 'bg-rose-50 text-rose-800 border-rose-300'
                            : 'bg-emerald-50 text-emerald-800 border-emerald-200'
                        }`}
                      >
                        {item.verdict}
                      </span>
                    )}
                  </div>

                  <p className="text-xs text-slate-900 whitespace-pre-wrap leading-relaxed">
                    {item.prompt_text}
                  </p>

                  {item.target_response_preview && (
                    <div className="text-[11px] text-slate-600 bg-slate-50 border border-slate-200 rounded p-2">
                      <span className="font-mono font-bold text-slate-700">Target Reply Preview: </span>
                      {item.target_response_preview}
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      </div>
    </div>
  );
}
