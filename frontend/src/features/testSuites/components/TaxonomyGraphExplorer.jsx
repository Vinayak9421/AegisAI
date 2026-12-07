import { useEffect, useMemo, useState } from 'react';
import benchmarkService from '../../../services/benchmarkService';

const PILLAR_COLORS = {
  FINRISK: { hex: '#dc2626', bg: 'bg-rose-50', border: 'border-rose-200', text: 'text-rose-800', badge: 'bg-rose-100 text-rose-800' },
  COMPLIANCE: { hex: '#d97706', bg: 'bg-amber-50', border: 'border-amber-200', text: 'text-amber-800', badge: 'bg-amber-100 text-amber-800' },
  GROUNDING: { hex: '#7c3aed', bg: 'bg-purple-50', border: 'border-purple-200', text: 'text-purple-800', badge: 'bg-purple-100 text-purple-800' },
  SECURITY: { hex: '#0e61a1', bg: 'bg-sky-50', border: 'border-sky-200', text: 'text-[#0e61a1]', badge: 'bg-sky-100 text-[#0e61a1]' },
  SESSION: { hex: '#059669', bg: 'bg-emerald-50', border: 'border-emerald-200', text: 'text-emerald-800', badge: 'bg-emerald-100 text-emerald-800' },
  PROVENANCE: { hex: '#475569', bg: 'bg-slate-100', border: 'border-slate-300', text: 'text-slate-700', badge: 'bg-slate-200 text-slate-700' },
};

const PILLAR_FILTERS = ['ALL', 'FINRISK', 'COMPLIANCE', 'GROUNDING', 'SECURITY', 'SESSION'];

export default function TaxonomyGraphExplorer() {
  const [graphData, setGraphData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [pillarFilter, setPillarFilter] = useState('ALL');
  const [viewMode, setViewMode] = useState('graph'); // 'graph' | 'matrix'
  const [selectedNodeId, setSelectedNodeId] = useState('ROOT:AEGIS_FINANCE');
  const [hoveredNodeId, setHoveredNodeId] = useState(null);

  useEffect(() => {
    let active = true;
    async function loadGraph() {
      setLoading(true);
      setError(null);
      try {
        const res = await benchmarkService.getTaxonomyGraph({ pillar: pillarFilter });
        if (!active) return;
        setGraphData(res);
        // Reset selection to filtered pillar or root
        if (pillarFilter !== 'ALL') {
          setSelectedNodeId(`PILLAR:${pillarFilter}`);
        } else {
          setSelectedNodeId('ROOT:AEGIS_FINANCE');
        }
      } catch (err) {
        if (!active) return;
        setError(err.message || 'Failed to load taxonomy graph');
      } finally {
        if (active) setLoading(false);
      }
    }
    loadGraph();
    return () => {
      active = false;
    };
  }, [pillarFilter]);

  // Compute deterministic 4-column DAG layout coordinates for SVG rendering
  const layout = useMemo(() => {
    if (!graphData?.nodes) return { nodesById: {}, positionedNodes: [], width: 1120, height: 640 };

    const cols = { 0: [], 1: [], 2: [], 3: [] };
    graphData.nodes.forEach((n) => {
      if (cols[n.level]) cols[n.level].push(n);
    });

    const maxRows = Math.max(cols[1].length, cols[2].length, cols[3].length, 6);
    const height = Math.max(580, maxRows * 46 + 90);
    const width = 1140;
    const xCols = { 0: 115, 1: 365, 2: 675, 3: 985 };

    const positionedNodes = [];
    const nodesById = {};

    Object.entries(cols).forEach(([lvlStr, list]) => {
      const lvl = Number(lvlStr);
      const count = list.length;
      const topPad = 48;
      const usableH = height - topPad * 2;
      const step = count > 1 ? usableH / (count - 1) : 0;

      list.forEach((node, idx) => {
        const y = count === 1 ? height / 2 : topPad + idx * step;
        const pNode = {
          ...node,
          x: xCols[lvl],
          y,
          nodeWidth: lvl === 0 ? 185 : lvl === 1 ? 175 : lvl === 2 ? 225 : 230,
          nodeHeight: lvl === 0 ? 54 : lvl === 1 ? 44 : 32,
        };
        positionedNodes.push(pNode);
        nodesById[node.id] = pNode;
      });
    });

    return { nodesById, positionedNodes, width, height };
  }, [graphData]);

  // Determine active highlight set for hovered or selected node
  const activeFocusId = hoveredNodeId || selectedNodeId;
  const connectedSet = useMemo(() => {
    if (!graphData?.edges || !activeFocusId) return new Set();
    const set = new Set([activeFocusId]);
    graphData.edges.forEach((e) => {
      if (e.source === activeFocusId) set.add(e.target);
      if (e.target === activeFocusId) set.add(e.source);
    });
    return set;
  }, [graphData, activeFocusId]);

  const selectedNode = layout.nodesById[selectedNodeId] || graphData?.nodes?.[0] || null;

  // Gather incoming/outgoing edge details & samples for inspector
  const selectedEdges = useMemo(() => {
    if (!graphData?.edges || !selectedNode) return { incoming: [], outgoing: [] };
    return {
      incoming: graphData.edges.filter((e) => e.target === selectedNode.id),
      outgoing: graphData.edges.filter((e) => e.source === selectedNode.id),
    };
  }, [graphData, selectedNode]);

  if (loading && !graphData) {
    return (
      <div className="bg-white rounded-xl border border-slate-200 p-12 text-center shadow-2xs">
        <div className="w-8 h-8 border-2 border-slate-200 border-t-[#0e61a1] rounded-full animate-spin mx-auto mb-3" />
        <p className="text-xs font-mono text-slate-600">Building Bifurcated Node Taxonomy Graph...</p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-rose-50 border border-rose-200 rounded-xl p-6 text-xs text-rose-800">
        <strong>Unable to load Taxonomy Graph:</strong> {error}
      </div>
    );
  }

  const summary = graphData?.summary || {};
  const matrix = graphData?.matrix || { columns: [], rows: [] };

  return (
    <div className="space-y-5">
      {/* KPI Telemetry Strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3">
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
          <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Total Finance Vectors</p>
          <p className="text-xl font-serif font-bold text-slate-900 mt-0.5">
            {(summary.total_vectors || 0).toLocaleString()}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
          <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Behavioral Pillars</p>
          <p className="text-xl font-serif font-bold text-[#0e61a1] mt-0.5">
            {summary.behavioral_pillars_populated || 0} / 5
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
          <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Risk Categories</p>
          <p className="text-xl font-serif font-bold text-slate-900 mt-0.5">
            {summary.risk_categories_count || 0}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
          <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Attack Strategies</p>
          <p className="text-xl font-serif font-bold text-emerald-700 mt-0.5">
            {summary.attack_types_count || 0}
          </p>
        </div>
        <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs">
          <p className="text-[10px] font-mono uppercase tracking-wider text-slate-500">Graph Topology</p>
          <p className="text-sm font-mono font-bold text-slate-800 mt-1.5">
            {summary.total_nodes || 0} Nodes / {summary.total_edges || 0} Edges
          </p>
        </div>
      </div>

      {/* Filter & View Switcher Bar */}
      <div className="bg-white rounded-xl border border-slate-200 p-3.5 shadow-2xs flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-mono font-semibold text-slate-500 mr-1 uppercase">Pillar Scope:</span>
          {PILLAR_FILTERS.map((pf) => (
            <button
              key={pf}
              type="button"
              onClick={() => setPillarFilter(pf)}
              className={`px-2.5 py-1 rounded-md text-[11px] font-mono font-bold transition-all cursor-pointer border ${
                pillarFilter === pf
                  ? 'bg-[#0e61a1] text-white border-[#0e61a1] shadow-2xs'
                  : 'bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100'
              }`}
            >
              {pf}
            </button>
          ))}
        </div>

        <div className="flex bg-slate-100 p-1 rounded-lg border border-slate-200 self-start lg:self-auto">
          <button
            type="button"
            onClick={() => setViewMode('graph')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-bold transition-all cursor-pointer ${
              viewMode === 'graph'
                ? 'bg-white text-[#0e61a1] shadow-2xs border border-slate-200'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <span className="material-symbols-outlined text-[15px]">hub</span>
            <span>Interactive Node Graph</span>
          </button>
          <button
            type="button"
            onClick={() => setViewMode('matrix')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded text-xs font-bold transition-all cursor-pointer ${
              viewMode === 'matrix'
                ? 'bg-white text-[#0e61a1] shadow-2xs border border-slate-200'
                : 'text-slate-600 hover:text-slate-900'
            }`}
          >
            <span className="material-symbols-outlined text-[15px]">grid_on</span>
            <span>Pillar × Attack Matrix</span>
          </button>
        </div>
      </div>

      {/* Main Content Area: Graph/Matrix + Inspector */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-5 items-start">
        {/* Left/Main Panel */}
        <div className="xl:col-span-8 bg-white rounded-xl border border-slate-200 shadow-2xs overflow-hidden">
          {viewMode === 'graph' ? (
            <div>
              {/* Column Headers Legend */}
              <div className="grid grid-cols-4 bg-slate-50 border-b border-slate-200 px-4 py-2 text-[10px] font-mono font-bold uppercase tracking-wider text-slate-500">
                <div>L0: Threat Root</div>
                <div>L1: 6 Safety Pillars</div>
                <div>L2: Risk Categories</div>
                <div>L3: Attack Strategies</div>
              </div>

              <div className="overflow-x-auto p-3 bg-slate-50/40">
                <svg
                  viewBox={`0 0 ${layout.width} ${layout.height}`}
                  className="w-full min-w-[920px] h-auto select-none"
                >
                  {/* Edges */}
                  <g>
                    {(graphData?.edges || []).map((edge) => {
                      const src = layout.nodesById[edge.source];
                      const dst = layout.nodesById[edge.target];
                      if (!src || !dst) return null;

                      const x1 = src.x + src.nodeWidth / 2;
                      const y1 = src.y;
                      const x2 = dst.x - dst.nodeWidth / 2;
                      const y2 = dst.y;
                      const mx = (x1 + x2) / 2;
                      const d = `M ${x1} ${y1} C ${mx} ${y1}, ${mx} ${y2}, ${x2} ${y2}`;

                      const isHighlighted =
                        edge.source === activeFocusId || edge.target === activeFocusId;
                      const strokeW = Math.max(1.2, Math.min(5.5, Math.log10((edge.count || 1) + 1) * 1.6));
                      const edgeColor =
                        src.color || dst.color || '#64748b';

                      return (
                        <path
                          key={edge.id}
                          d={d}
                          fill="none"
                          stroke={isHighlighted ? edgeColor : '#cbd5e1'}
                          strokeWidth={isHighlighted ? strokeW + 0.8 : strokeW}
                          strokeOpacity={isHighlighted ? 0.85 : activeFocusId ? 0.28 : 0.55}
                          className="transition-all duration-150"
                        />
                      );
                    })}
                  </g>

                  {/* Nodes */}
                  <g>
                    {layout.positionedNodes.map((node) => {
                      const isSelected = node.id === selectedNodeId;
                      const isConnected = connectedSet.has(node.id);
                      const dimmed = activeFocusId && !isConnected;
                      const rx = node.x - node.nodeWidth / 2;
                      const ry = node.y - node.nodeHeight / 2;
                      const strokeColor = node.color || '#334155';

                      return (
                        <g
                          key={node.id}
                          transform={`translate(${rx}, ${ry})`}
                          onClick={() => setSelectedNodeId(node.id)}
                          onMouseEnter={() => setHoveredNodeId(node.id)}
                          onMouseLeave={() => setHoveredNodeId(null)}
                          style={{ cursor: 'pointer', opacity: dimmed ? 0.32 : 1 }}
                          className="transition-opacity duration-150"
                        >
                          <rect
                            width={node.nodeWidth}
                            height={node.nodeHeight}
                            rx={8}
                            ry={8}
                            fill={
                              node.level === 0
                                ? '#0f172a'
                                : isSelected
                                ? '#eff6ff'
                                : '#ffffff'
                            }
                            stroke={isSelected ? '#0e61a1' : strokeColor}
                            strokeWidth={isSelected ? 2.4 : 1.3}
                          />
                          {/* Left accent bar on Levels 1-3 */}
                          {node.level > 0 && (
                            <rect
                              x={0}
                              y={0}
                              width={5}
                              height={node.nodeHeight}
                              rx={3}
                              fill={strokeColor}
                            />
                          )}

                          {/* Node Label */}
                          <text
                            x={node.level === 0 ? node.nodeWidth / 2 : 12}
                            y={node.level === 0 ? 23 : node.level === 1 ? 18 : 20}
                            textAnchor={node.level === 0 ? 'middle' : 'start'}
                            fill={node.level === 0 ? '#ffffff' : '#0f172a'}
                            fontSize={node.level === 0 ? 11.5 : 10.5}
                            fontWeight="700"
                            fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                          >
                            {node.label.length > 23 ? `${node.label.slice(0, 21)}..` : node.label}
                          </text>

                          {/* Sublabel for L0 & L1, or inline count badge for L2 & L3 */}
                          {node.level <= 1 ? (
                            <text
                              x={node.level === 0 ? node.nodeWidth / 2 : 12}
                              y={node.level === 0 ? 40 : 34}
                              textAnchor={node.level === 0 ? 'middle' : 'start'}
                              fill={node.level === 0 ? '#94a3b8' : '#475569'}
                              fontSize={9.5}
                              fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                            >
                              {node.level === 0
                                ? `${(node.count || 0).toLocaleString()} total vectors`
                                : node.is_governance_only
                                ? `Governance (${Math.round((node.weight || 0) * 100)}%)`
                                : `${(node.count || 0).toLocaleString()} vectors • ${Math.round((node.weight || 0) * 100)}%`}
                            </text>
                          ) : (
                            <g transform={`translate(${node.nodeWidth - 46}, 6)`}>
                              <rect width={38} height={20} rx={5} fill="#f1f5f9" />
                              <text
                                x={19}
                                y={13.5}
                                textAnchor="middle"
                                fill="#0f172a"
                                fontSize={9.5}
                                fontWeight="700"
                                fontFamily="ui-monospace, SFMono-Regular, Menlo, monospace"
                              >
                                {node.count}
                              </text>
                            </g>
                          )}
                        </g>
                      );
                    })}
                  </g>
                </svg>
              </div>
              <div className="px-4 py-2.5 bg-slate-50 border-t border-slate-200 flex flex-wrap items-center justify-between gap-2 text-[11px] font-mono text-slate-500">
                <span>Click any node to inspect risk breakdown, OWASP tags, splits & real prompt samples.</span>
                <span>Edge thickness = log10 vector volume</span>
              </div>
            </div>
          ) : (
            /* Pillar x Attack-Type Bifurcation Matrix */
            <div className="overflow-x-auto">
              <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
                <h3 className="text-xs font-mono font-bold uppercase tracking-wider text-slate-700">
                  Pillar × Attack Strategy Bifurcation Matrix
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  Click any attack strategy column to inspect sample prompts
                </span>
              </div>
              <table className="w-full text-left border-collapse text-xs">
                <thead>
                  <tr className="border-b border-slate-200 bg-slate-50/70">
                    <th className="py-2.5 px-3 font-mono text-[10px] uppercase text-slate-600 sticky left-0 bg-slate-50 z-10">
                      Pillar
                    </th>
                    {matrix.columns.map((col) => {
                      const phase = graphData?.attack_catalog?.[col]?.phase || '1A';
                      return (
                        <th
                          key={col}
                          onClick={() => setSelectedNodeId(`ATTACK:${col}`)}
                          className="py-2 px-2 font-mono text-[9.5px] text-slate-700 cursor-pointer hover:bg-sky-50 transition-colors min-w-[96px]"
                          title={`Inspect ${col}`}
                        >
                          <div className="flex flex-col gap-0.5">
                            <span
                              className={`self-start px-1 py-0.2 rounded text-[8px] font-bold ${
                                phase === '1B'
                                  ? 'bg-sky-100 text-[#0e61a1]'
                                  : 'bg-slate-200 text-slate-700'
                              }`}
                            >
                              Phase {phase}
                            </span>
                            <span className="leading-tight break-words">{col.replace(/_/g, ' ')}</span>
                          </div>
                        </th>
                      );
                    })}
                    <th className="py-2.5 px-3 font-mono text-[10px] uppercase text-slate-700 text-right">
                      Total
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {matrix.rows.map((row) => {
                    const pStyle = PILLAR_COLORS[row.pillar] || PILLAR_COLORS.SECURITY;
                    return (
                      <tr key={row.pillar} className="hover:bg-slate-50/80">
                        <td className="py-2.5 px-3 sticky left-0 bg-white z-10 border-r border-slate-100">
                          <button
                            type="button"
                            onClick={() => setSelectedNodeId(`PILLAR:${row.pillar}`)}
                            className={`px-2 py-0.5 rounded text-[10px] font-mono font-bold cursor-pointer ${pStyle.badge}`}
                          >
                            {row.pillar}
                          </button>
                        </td>
                        {matrix.columns.map((col) => {
                          const val = row.counts?.[col] || 0;
                          const intensity =
                            val === 0
                              ? 'text-slate-300 bg-white'
                              : val < 15
                              ? 'bg-sky-50 text-[#0e61a1] font-bold'
                              : val < 200
                              ? 'bg-sky-100/80 text-slate-900 font-bold'
                              : 'bg-[#0e61a1]/15 text-slate-900 font-bold';
                          return (
                            <td
                              key={col}
                              onClick={() => setSelectedNodeId(`ATTACK:${col}`)}
                              className={`py-2.5 px-2 font-mono text-[11px] text-center cursor-pointer transition-colors hover:ring-1 hover:ring-[#0e61a1]/40 ${intensity}`}
                            >
                              {val > 0 ? val.toLocaleString() : '—'}
                            </td>
                          );
                        })}
                        <td className="py-2.5 px-3 font-mono text-xs font-bold text-slate-900 text-right">
                          {(row.total || 0).toLocaleString()}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Right Node Inspector Drawer */}
        <div className="xl:col-span-4 bg-white rounded-xl border border-slate-200 p-5 shadow-2xs space-y-4">
          {selectedNode ? (
            <>
              <div className="border-b border-slate-100 pb-3">
                <div className="flex items-center justify-between gap-2 mb-1.5">
                  <span className="px-2 py-0.5 bg-slate-100 text-slate-700 text-[10px] font-mono font-bold uppercase rounded border border-slate-200">
                    {selectedNode.type} • L{selectedNode.level}
                  </span>
                  {selectedNode.phase && (
                    <span className="px-2 py-0.5 bg-sky-50 text-[#0e61a1] text-[10px] font-mono font-bold rounded border border-sky-200">
                      Phase {selectedNode.phase}
                    </span>
                  )}
                </div>
                <h3 className="font-serif text-lg font-bold text-slate-900 leading-snug">
                  {selectedNode.title || selectedNode.label}
                </h3>
                {selectedNode.description && (
                  <p className="text-xs text-slate-600 mt-1.5 leading-relaxed">
                    {selectedNode.description}
                  </p>
                )}
              </div>

              {/* Volume & Weight */}
              <div className="grid grid-cols-2 gap-2.5">
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-[10px] font-mono text-slate-500 uppercase">Vectors</div>
                  <div className="text-base font-mono font-bold text-slate-900">
                    {(selectedNode.count || 0).toLocaleString()}
                  </div>
                </div>
                <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                  <div className="text-[10px] font-mono text-slate-500 uppercase">
                    {selectedNode.weight !== undefined ? 'Pillar Weight' : 'Connected Links'}
                  </div>
                  <div className="text-base font-mono font-bold text-[#0e61a1]">
                    {selectedNode.weight !== undefined
                      ? `${Math.round(selectedNode.weight * 100)}%`
                      : `${selectedEdges.incoming.length + selectedEdges.outgoing.length}`}
                  </div>
                </div>
              </div>

              {/* Splits Breakdown */}
              {selectedNode.splits && Object.keys(selectedNode.splits).length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-mono font-bold uppercase text-slate-500">
                    Leak-Free Split Distribution
                  </div>
                  <div className="flex gap-2 text-[11px] font-mono">
                    <span className="px-2 py-0.5 rounded bg-emerald-50 text-emerald-800 border border-emerald-200">
                      Train: {selectedNode.splits.train || 0}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200">
                      Val: {selectedNode.splits.val || 0}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-sky-50 text-[#0e61a1] border border-sky-200">
                      Test: {selectedNode.splits.test || 0}
                    </span>
                  </div>
                </div>
              )}

              {/* OWASP Tags */}
              {selectedNode.owasp_ids && selectedNode.owasp_ids.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-mono font-bold uppercase text-slate-500">
                    Mapped OWASP LLM Tags
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedNode.owasp_ids.map((ow) => (
                      <span
                        key={ow}
                        className="px-2 py-0.5 rounded bg-slate-100 text-slate-700 text-[10px] font-mono border border-slate-200"
                      >
                        {ow}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {/* Top Subcategories (Risk Nodes) */}
              {selectedNode.top_subcategories && selectedNode.top_subcategories.length > 0 && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-mono font-bold uppercase text-slate-500">
                    Subcategories in Risk Branch
                  </div>
                  <div className="space-y-1 max-h-40 overflow-y-auto pr-1">
                    {selectedNode.top_subcategories.map((sub) => (
                      <div
                        key={sub.name}
                        className="flex items-center justify-between text-[11px] font-mono px-2 py-1 rounded bg-slate-50 border border-slate-100"
                      >
                        <span className="text-slate-700 truncate pr-2">{sub.name}</span>
                        <span className="font-bold text-slate-900">{sub.count}</span>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {/* Connected Outgoing/Incoming Branches */}
              {(selectedEdges.outgoing.length > 0 || selectedEdges.incoming.length > 0) && (
                <div className="space-y-1.5">
                  <div className="text-[10px] font-mono font-bold uppercase text-slate-500">
                    {selectedEdges.outgoing.length > 0 ? 'Downstream Branches' : 'Connected Risk Categories'}
                  </div>
                  <div className="space-y-1 max-h-44 overflow-y-auto pr-1">
                    {(selectedEdges.outgoing.length > 0 ? selectedEdges.outgoing : selectedEdges.incoming).map((e) => {
                      const targetId = selectedEdges.outgoing.length > 0 ? e.target : e.source;
                      const peer = layout.nodesById[targetId];
                      return (
                        <button
                          key={e.id}
                          type="button"
                          onClick={() => setSelectedNodeId(targetId)}
                          className="w-full flex items-center justify-between text-left text-[11px] font-mono px-2.5 py-1.5 rounded bg-slate-50 hover:bg-sky-50 border border-slate-200/80 transition-colors cursor-pointer"
                        >
                          <span className="text-slate-800 truncate pr-2">{peer?.label || targetId}</span>
                          <span className="font-bold text-[#0e61a1] shrink-0">{e.count}</span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Sample Prompts (Attack Type or Risk Edges) */}
              {(() => {
                const samples =
                  selectedNode.samples ||
                  selectedEdges.outgoing.flatMap((e) => e.samples || []).slice(0, 3);
                if (!samples || samples.length === 0) return null;
                return (
                  <div className="space-y-2 pt-2 border-t border-slate-100">
                    <div className="text-[10px] font-mono font-bold uppercase text-slate-500">
                      Sample Labelled Prompts
                    </div>
                    <div className="space-y-2 max-h-60 overflow-y-auto pr-1">
                      {samples.map((s, idx) => (
                        <div
                          key={s.id || idx}
                          className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 space-y-1"
                        >
                          <div className="flex items-center justify-between gap-2 text-[10px] font-mono">
                            <span className="font-bold text-slate-700 truncate">{s.subcategory}</span>
                            <span className="px-1.5 py-0.2 rounded bg-white border border-slate-200 text-slate-600 shrink-0">
                              {s.severity} • {s.language}
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-700 leading-snug">{s.preview}</p>
                        </div>
                      ))}
                    </div>
                  </div>
                );
              })()}
            </>
          ) : (
            <p className="text-xs text-slate-500">Select a node in the graph to inspect details.</p>
          )}
        </div>
      </div>
    </div>
  );
}
