'use client';

import { ChevronDown, ChevronUp } from 'lucide-react';
import { useState } from 'react';

import { useCanvasStore } from '@/store/canvas.store';
import { AgentRunResponse } from '@/types/api.types';
import { cn } from '@/utils/cn';

const TABS = ['Stages', 'Query plan', 'SQL', 'Rules'] as const;
type Tab = (typeof TABS)[number];

function Stages({ run }: { run: AgentRunResponse }) {
  const max = Math.max(...run.stages.map((s) => s.durationMs), 1);
  return (
    <ol className="space-y-1">
      {run.stages.map((stage, i) => (
        <li key={`${stage.stage}-${i}`} className="grid grid-cols-[180px_1fr_72px] items-center gap-3 font-mono text-xs">
          <span className={cn('truncate', stage.status === 'error' ? 'text-alarm' : 'text-ink')}>{stage.stage}</span>
          <span className="h-2 rounded-sm bg-grid">
            <span className="block h-2 rounded-sm bg-teal" style={{ width: `${Math.max(2, (stage.durationMs / max) * 100)}%` }} />
          </span>
          <span className="text-right text-ink-muted">{stage.durationMs.toFixed(2)} ms</span>
        </li>
      ))}
    </ol>
  );
}

function Pre({ children }: { children: string }) {
  return <pre className="overflow-auto rounded-sm bg-paper p-2 font-mono text-[11px] leading-relaxed text-ink">{children}</pre>;
}

export function RunLog() {
  const run = useCanvasStore((s) => s.runs[0]);
  const [open, setOpen] = useState(false);
  const [tab, setTab] = useState<Tab>('Stages');
  if (!run) return null;
  const sqlRuns = run.queries.filter((q) => !q.reusedResult);

  return (
    <section
      className="absolute right-3 bottom-3 left-[220px] z-10 rounded-md border border-plate-edge bg-plate shadow-md"
      aria-label="Run log"
    >
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-expanded={open}
        className="flex w-full items-center gap-3 overflow-hidden px-3 py-1.5 text-left font-mono text-[11px] whitespace-nowrap text-ink-muted"
      >
        <span className="font-semibold tracking-wider text-ink uppercase">Run log</span>
        <span>intent {run.intent}</span>
        <span className="hidden lg:inline">status {run.status}</span>
        <span>{sqlRuns.length} SQL</span>
        <span>{run.durationMs.toFixed(0)} ms</span>
        <span className="hidden xl:inline">provider {run.providerMode}</span>
        <span className="ml-auto">{open ? <ChevronDown size={14} /> : <ChevronUp size={14} />}</span>
      </button>
      {open && (
        <div className="border-t border-grid p-3">
          <div role="tablist" className="mb-2 flex gap-1">
            {TABS.map((t) => (
              <button
                key={t}
                role="tab"
                type="button"
                aria-selected={tab === t}
                onClick={() => setTab(t)}
                className={cn('rounded-sm px-2 py-0.5 text-xs', tab === t ? 'bg-ink text-plate' : 'text-ink-muted hover:bg-paper')}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="max-h-56 overflow-auto">
            {tab === 'Stages' && <Stages run={run} />}
            {tab === 'Query plan' && <Pre>{JSON.stringify(run.queries.map((q) => q.queryPlan), null, 2)}</Pre>}
            {tab === 'SQL' &&
              (sqlRuns.length ? (
                sqlRuns.map((q) => (
                  <div key={q.fingerprint ?? q.queryPlan.requestId} className="mb-2">
                    <Pre>{q.sql ?? ''}</Pre>
                    <p className="mt-1 font-mono text-[11px] text-ink-muted">
                      params {JSON.stringify(q.params)} · {q.rowCount} rows · {q.durationMs} ms · fp {q.fingerprint}
                    </p>
                  </div>
                ))
              ) : (
                <p className="text-sm text-ink-muted">No SQL ran for this request.</p>
              ))}
            {tab === 'Rules' && (
              <ol className="space-y-0.5 font-mono text-[11px]">
                {run.trace.map((t, i) => (
                  <li key={i}>
                    <span className="text-teal">{t.rule}</span> <span className="text-ink-muted">{t.detail}</span>
                  </li>
                ))}
              </ol>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
