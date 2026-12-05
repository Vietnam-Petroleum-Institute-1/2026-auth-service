'use client';

import { NodeProps, NodeResizer, NodeToolbar, Position } from '@xyflow/react';
import { Copy, MessageSquareText, RefreshCw, Sparkles, Trash2 } from 'lucide-react';
import { memo, ReactNode } from 'react';

import { useCanvasStore } from '@/store/canvas.store';
import { cn } from '@/utils/cn';

import { useCanvasActions } from '../canvas-actions';
import { needsResult, WIDGET_REGISTRY } from '../widgets/widget-registry';

export interface WidgetNodeData extends Record<string, unknown> {
  widgetId: string;
  tag: string;
}

function ToolButton({
  label,
  onClick,
  children,
}: {
  label: string;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      title={label}
      aria-label={label}
      onClick={onClick}
      className="grid h-7 w-7 place-items-center rounded text-ink-muted hover:bg-paper hover:text-ink"
    >
      {children}
    </button>
  );
}

function StateOverlay({ children, tone = 'muted' }: { children: ReactNode; tone?: 'muted' | 'alarm' }) {
  return (
    <div
      className={cn(
        'flex h-full flex-col items-center justify-center gap-2 px-4 text-center text-sm',
        tone === 'alarm' ? 'text-alarm' : 'text-ink-muted',
      )}
    >
      {children}
    </div>
  );
}

function WidgetNodeComponent({ data, selected }: NodeProps) {
  const { widgetId, tag } = data as WidgetNodeData;
  const spec = useCanvasStore((s) => s.widgets[widgetId]);
  const result = useCanvasStore((s) => (spec?.datasetRef ? s.results[spec.datasetRef] : undefined));
  const status = useCanvasStore((s) => s.widgetState[widgetId]);
  const actions = useCanvasActions();
  if (!spec) return null;

  const Renderer = WIDGET_REGISTRY[spec.componentType];
  const state = status?.state ?? 'ready';
  const hasData = !needsResult(spec.componentType) || Boolean(result);
  const isStale = state === 'stale' || (state === 'ready' && !hasData);
  const fingerprint = spec.sourceInfo.sqlFingerprint?.slice(0, 6) ?? '——';
  const canRefresh = spec.interactions.includes('refresh') && spec.componentType !== 'insight';

  let body: ReactNode;
  if (!Renderer) {
    body = <StateOverlay tone="alarm">Unsupported widget type “{spec.componentType}”.</StateOverlay>;
  } else if (state === 'loading' && !result) {
    body = <StateOverlay>Running governed query…</StateOverlay>;
  } else if (state === 'error' && !result) {
    body = (
      <StateOverlay tone="alarm">
        <span>{status?.error}</span>
        <button type="button" className="underline" onClick={() => actions.refresh(widgetId)}>
          Retry
        </button>
      </StateOverlay>
    );
  } else if (!hasData) {
    body = <StateOverlay>Waiting for data — refresh to re-run this widget’s query.</StateOverlay>;
  } else if (result && result.rowCount === 0) {
    body = (
      <StateOverlay>
        <span>No rows for these filters and period.</span>
        <span className="text-xs">Ask for a wider period or remove a filter.</span>
      </StateOverlay>
    );
  } else {
    body = <Renderer spec={spec} result={result!} />;
  }

  return (
    <>
      <NodeResizer
        isVisible={selected && actions.canEdit}
        minWidth={220}
        minHeight={140}
        lineClassName="!border-teal"
      />
      {actions.canEdit && (
        <NodeToolbar isVisible={selected} position={Position.Top} align="end">
          <div className="flex items-center gap-0.5 rounded-md border border-plate-edge bg-plate p-0.5 shadow-sm">
            <ToolButton label="Ask about this widget" onClick={() => actions.askAbout(widgetId)}>
              <MessageSquareText size={15} />
            </ToolButton>
            {spec.componentType !== 'insight' && (
              <ToolButton label="Explain" onClick={() => actions.explain(widgetId)}>
                <Sparkles size={15} />
              </ToolButton>
            )}
            {canRefresh && (
              <ToolButton label="Refresh data" onClick={() => actions.refresh(widgetId)}>
                <RefreshCw size={15} />
              </ToolButton>
            )}
            <ToolButton label="Duplicate" onClick={() => actions.duplicate(widgetId)}>
              <Copy size={15} />
            </ToolButton>
            <ToolButton label="Delete" onClick={() => actions.remove(widgetId)}>
              <Trash2 size={15} />
            </ToolButton>
          </div>
        </NodeToolbar>
      )}
      <article
        className="widget-plate flex h-full flex-col overflow-hidden rounded-[3px] border border-plate-edge bg-plate shadow-[0_1px_0_var(--plate-edge),0_6px_18px_-12px_rgba(27,42,47,0.45)]"
        aria-label={spec.title}
        data-testid="widget"
        data-widget-type={spec.componentType}
      >
        <header className="widget-drag flex cursor-grab items-center gap-2 border-b border-plate-edge bg-paper/60 px-2.5 py-1 font-mono text-[10px] tracking-wider text-ink-muted uppercase active:cursor-grabbing">
          <span className="font-medium text-teal">{tag}</span>
          <span>{spec.componentType.replace('_', ' ')}</span>
          {result && <span>{result.rowCount} rows</span>}
          <span title="SQL fingerprint">sql {fingerprint}</span>
          {state === 'loading' && result && <span className="text-amber">refreshing</span>}
          {isStale && <span className="text-amber">stale</span>}
          {state === 'error' && result && <span className="text-alarm">refresh failed</span>}
        </header>
        <div className="widget-drag cursor-grab px-3 pt-2 active:cursor-grabbing">
          <h3 className="font-display text-lg leading-tight font-semibold text-ink">{spec.title}</h3>
          {spec.subtitle && <p className="truncate font-mono text-[11px] text-ink-muted">{spec.subtitle}</p>}
        </div>
        <div className={cn('min-h-0 flex-1 px-3 pt-1 pb-2', state === 'loading' && 'opacity-60')}>{body}</div>
        {result?.warnings.length ? (
          <footer className="truncate border-t border-grid px-3 py-1 text-[11px] text-ink-muted" title={result.warnings.join('\n')}>
            {result.warnings[0]}
          </footer>
        ) : null}
      </article>
    </>
  );
}

export const WidgetNode = memo(WidgetNodeComponent);
