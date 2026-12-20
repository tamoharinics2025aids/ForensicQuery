import React, { useEffect, useMemo, useRef, useState } from 'react';
import ForceGraph2D from 'react-force-graph-2d';
import { Loader2, Network, Info } from 'lucide-react';
import { apiRequest } from '../api/client';

const TYPE_COLORS = {
  person: '#38bdf8',    // sky
  location: '#f59e0b',  // amber
  evidence: '#10b981',  // emerald
  event: '#a78bfa',     // violet
};

export default function RelationshipGraph({ caseId, onSelectCitation }) {
  const [graph, setGraph] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [hoveredInfo, setHoveredInfo] = useState(null);
  const containerRef = useRef(null);
  const [dims, setDims] = useState({ width: 780, height: 480 });

  useEffect(() => {
    const updateSize = () => {
      if (containerRef.current) {
        setDims({
          width: Math.max(300, containerRef.current.clientWidth),
          height: 480,
        });
      }
    };
    updateSize();
    window.addEventListener('resize', updateSize);
    return () => window.removeEventListener('resize', updateSize);
  }, []);

  useEffect(() => {
    if (!caseId) return;
    let active = true;
    setLoading(true);
    setError('');
    apiRequest(`/api/cases/${caseId}/graph`)
      .then((data) => {
        if (active) setGraph(data);
      })
      .catch((err) => {
        if (active) setError(err.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [caseId]);

  const forceData = useMemo(() => {
    if (!graph) return { nodes: [], links: [] };
    return {
      nodes: graph.nodes.map((n) => ({ ...n })),
      links: graph.links.map((l) => ({ ...l })),
    };
  }, [graph]);

  if (loading) {
    return (
      <div className="glass-panel rounded-xl p-16 flex items-center justify-center gap-2 text-slate-400 text-sm">
        <Loader2 className="w-5 h-5 animate-spin" /> Building evidence relationship graph...
      </div>
    );
  }

  if (error) {
    return (
      <div className="p-4 rounded-xl border border-rose-500/40 bg-rose-950/50 text-sm text-rose-300">
        {error}
      </div>
    );
  }

  if (!graph || forceData.nodes.length === 0) {
    return (
      <div className="glass-panel rounded-xl p-12 text-center text-slate-400 text-sm">
        <Network className="w-9 h-9 mx-auto mb-2 text-slate-600" />
        No entities could be extracted from this case yet. Upload documents first.
      </div>
    );
  }

  return (
    <div className="space-y-3">
      {/* Legend & extraction mode note */}
      <div className="glass-panel rounded-xl p-3 flex flex-wrap items-center justify-between gap-3 text-xs">
        <div className="flex flex-wrap items-center gap-4">
          {Object.entries(TYPE_COLORS).map(([type, color]) => (
            <span key={type} className="inline-flex items-center gap-1.5 capitalize text-slate-300">
              <span className="w-2.5 h-2.5 rounded-full" style={{ backgroundColor: color }} />
              {type}
            </span>
          ))}
          <span className="inline-flex items-center gap-1.5 text-slate-300">
            <span className="w-6 h-0.5 bg-emerald-400 inline-block" />
            Extracted (cited)
          </span>
          <span className="inline-flex items-center gap-1.5 text-amber-300">
            <span className="w-6 border-t-2 border-dashed border-amber-400 inline-block" />
            Inference
          </span>
        </div>
        <span className="inline-flex items-center gap-1 text-[11px] text-slate-400">
          <Info className="w-3.5 h-3.5 text-sky-400 shrink-0" />
          Mode: <strong className="text-slate-200">{graph.mode}</strong> · Click any node or edge to view source excerpt
        </span>
      </div>

      {graph.note && (
        <div className="text-[11px] text-slate-400 px-1">{graph.note}</div>
      )}

      {/* Canvas */}
      <div
        ref={containerRef}
        className="relative rounded-xl border border-slate-700/80 bg-obsidian-950 overflow-hidden"
      >
        <ForceGraph2D
          width={dims.width}
          height={dims.height}
          graphData={forceData}
          backgroundColor="#070b12"
          nodeLabel={(node) => `${node.label} (${node.type}) — ${node.document_name} ${node.page_label}`}
          linkLabel={(link) => `${link.label} [${link.kind}] — ${link.document_name} ${link.page_label}`}
          linkLineDash={(link) => (link.kind === 'inferred' ? [6, 4] : null)}
          linkColor={(link) => (link.kind === 'inferred' ? '#f59e0b' : '#34d399')}
          linkWidth={(link) => (link.kind === 'inferred' ? 1.8 : 1.5)}
          linkDirectionalArrowLength={4}
          linkDirectionalArrowRelPos={1}
          nodeCanvasObject={(node, ctx, globalScale) => {
            const label = node.label;
            const fontSize = Math.max(10, 12 / globalScale);
            ctx.font = `${fontSize}px Inter, sans-serif`;
            const color = TYPE_COLORS[node.type] || '#94a3b8';

            // Node circle
            ctx.beginPath();
            ctx.arc(node.x, node.y, 6.5, 0, 2 * Math.PI, false);
            ctx.fillStyle = color;
            ctx.fill();
            ctx.lineWidth = 1.5;
            ctx.strokeStyle = '#0f172a';
            ctx.stroke();

            // Label text
            ctx.textAlign = 'center';
            ctx.textBaseline = 'top';
            ctx.fillStyle = '#e2e8f0';
            ctx.fillText(label, node.x, node.y + 8);
          }}
          onNodeHover={(node) =>
            setHoveredInfo(node ? `Node: ${node.label} (${node.type}) · ${node.document_name} ${node.page_label}` : null)
          }
          onLinkHover={(link) =>
            setHoveredInfo(link ? `Relation: ${link.label} (${link.kind}) · ${link.document_name} ${link.page_label}` : null)
          }
          onNodeClick={(node) => {
            if (onSelectCitation && node.document_id) {
              onSelectCitation(node);
            }
          }}
          onLinkClick={(link) => {
            if (onSelectCitation && link.document_id) {
              onSelectCitation(link);
            }
          }}
        />
        {hoveredInfo && (
          <div className="absolute bottom-3 left-3 px-3 py-1.5 rounded-lg bg-slate-900/90 border border-slate-700 text-xs text-slate-200 pointer-events-none">
            {hoveredInfo}
          </div>
        )}
      </div>
    </div>
  );
}
