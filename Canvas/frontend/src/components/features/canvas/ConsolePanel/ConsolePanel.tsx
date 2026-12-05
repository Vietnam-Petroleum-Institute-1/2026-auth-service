'use client';

import { ArrowUp, Crosshair, X } from 'lucide-react';
import { FormEvent, KeyboardEvent, useEffect, useRef, useState } from 'react';

import { ChatMessage, useCanvasStore } from '@/store/canvas.store';
import { cn } from '@/utils/cn';

const STARTERS: Record<string, string[]> = {
  operations: [
    'Show actual and plan production by month for Site A in 2026',
    'Compare production by site in 2025',
    'Average inventory by product for the last 6 months',
    'Sản lượng thực tế theo quý của Site C năm 2025',
  ],
  sales: [
    'Show revenue by month for 2026',
    'Compare revenue by region',
    'Revenue share by category in 2025',
    'Doanh thu miền Bắc theo tháng năm 2025',
  ],
};

export interface AskTarget {
  widgetId: string | null;
  anchor: { x: number; y: number } | null;
}

interface ConsolePanelProps {
  canAsk: boolean;
  isRunning: boolean;
  target: AskTarget;
  focusSignal: number;
  draft: string;
  onDraftChange: (value: string) => void;
  onClearTarget: () => void;
  onSend: (prompt: string) => void;
}

function isSentence(choice: string): boolean {
  return choice.split(' ').length > 3;
}

function Message({ message, onChoice }: { message: ChatMessage; onChoice: (choice: string) => void }) {
  const isUser = message.role === 'user';
  return (
    <li className={cn('border-l-2 pl-3', isUser ? 'border-ink' : 'border-teal', message.tone === 'clarify' && 'border-amber', message.tone === 'error' && 'border-alarm')}>
      <p className="font-mono text-[10px] tracking-wider text-ink-muted uppercase">
        {isUser ? 'You' : 'Planner · mock rules'}
        {message.targetTitle && <> · about “{message.targetTitle}”</>}
        {message.durationMs !== undefined && <> · {Math.round(message.durationMs)} ms</>}
      </p>
      <p className={cn('mt-0.5 text-sm text-ink', message.tone === 'error' && 'text-alarm')} data-testid={isUser ? undefined : 'assistant-message'}>
        {message.text}
      </p>
      {message.assumptions?.length ? (
        <ul className="mt-1 space-y-0.5 text-xs text-ink-muted">
          {message.assumptions.map((a) => (
            <li key={a}>Assumed: {a}</li>
          ))}
        </ul>
      ) : null}
      {message.notes?.map((n) => (
        <p key={n} className="mt-1 text-xs text-amber">
          {n}
        </p>
      ))}
      {message.choices?.length ? (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {message.choices.map((choice) => (
            <button
              key={choice}
              type="button"
              onClick={() => onChoice(choice)}
              className="rounded-sm border border-plate-edge bg-plate px-2 py-0.5 text-left text-xs text-ink hover:border-teal"
            >
              {choice}
            </button>
          ))}
        </div>
      ) : null}
    </li>
  );
}

export function ConsolePanel({
  canAsk,
  isRunning,
  target,
  focusSignal,
  draft,
  onDraftChange,
  onClearTarget,
  onSend,
}: ConsolePanelProps) {
  const messages = useCanvasStore((s) => s.messages);
  const session = useCanvasStore((s) => s.session);
  const targetTitle = useCanvasStore((s) => (target.widgetId ? s.widgets[target.widgetId]?.title : undefined));
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const listRef = useRef<HTMLOListElement>(null);
  const [hint, setHint] = useState<string | null>(null);

  useEffect(() => {
    if (focusSignal > 0) inputRef.current?.focus();
  }, [focusSignal]);

  useEffect(() => {
    listRef.current?.lastElementChild?.scrollIntoView({ block: 'end' });
  }, [messages.length]);

  const submit = (event?: FormEvent) => {
    event?.preventDefault();
    if (!draft.trim() || isRunning) return;
    onSend(draft);
    onDraftChange('');
    setHint(null);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) submit();
  };

  const onChoice = (choice: string) => {
    if (isSentence(choice)) {
      onSend(choice);
      return;
    }
    onDraftChange(`${draft.trim()} ${choice.replace(/\s*\(.*\)$/, '')}`.trim());
    setHint('Choice added to your request — edit it and press Enter.');
    inputRef.current?.focus();
  };

  const starters = STARTERS[session?.appId ?? ''] ?? [];

  return (
    <aside className="flex h-full w-[300px] shrink-0 flex-col border-l border-plate-edge bg-plate xl:w-[360px]" aria-label="Analysis console">
      <div className="border-b border-grid px-4 py-2">
        <h2 className="font-display text-base font-semibold tracking-wide text-ink uppercase">Console</h2>
        <p className="text-xs text-ink-muted">
          Ask in plain English or Vietnamese. Right-click the canvas or a widget to aim your question.
        </p>
      </div>

      <ol ref={listRef} className="flex-1 space-y-4 overflow-y-auto px-4 py-3" aria-live="polite">
        {messages.length === 0 && (
          <li>
            <p className="text-sm text-ink">Start with one of these, or type your own:</p>
            <div className="mt-2 flex flex-col gap-1.5">
              {starters.map((s) => (
                <button
                  key={s}
                  type="button"
                  disabled={!canAsk}
                  onClick={() => onSend(s)}
                  className="rounded-sm border border-dashed border-plate-edge px-2.5 py-1.5 text-left text-sm text-ink hover:border-teal hover:bg-paper disabled:opacity-50"
                >
                  {s}
                </button>
              ))}
            </div>
          </li>
        )}
        {messages.map((m) => (
          <Message key={m.id} message={m} onChoice={onChoice} />
        ))}
        {isRunning && (
          <li className="border-l-2 border-teal pl-3 font-mono text-xs text-ink-muted">
            Planning → validating → running SQL…
          </li>
        )}
      </ol>

      <form onSubmit={submit} className="border-t border-grid p-3">
        {(targetTitle || target.anchor) && (
          <div className="mb-2 flex items-center gap-1.5 rounded-sm bg-paper px-2 py-1 font-mono text-[11px] text-ink-muted">
            <Crosshair size={12} className="text-teal" />
            <span className="truncate">
              {targetTitle ? `About: ${targetTitle}` : `Place at (${Math.round(target.anchor!.x)}, ${Math.round(target.anchor!.y)})`}
            </span>
            <button type="button" aria-label="Clear target" onClick={onClearTarget} className="ml-auto hover:text-ink">
              <X size={12} />
            </button>
          </div>
        )}
        {hint && <p className="mb-1 text-xs text-ink-muted">{hint}</p>}
        <div className="flex items-end gap-2">
          <label htmlFor="console-input" className="sr-only">
            Your question
          </label>
          <textarea
            id="console-input"
            ref={inputRef}
            value={draft}
            onChange={(e) => onDraftChange(e.target.value)}
            onKeyDown={onKeyDown}
            disabled={!canAsk}
            rows={2}
            maxLength={1000}
            placeholder={canAsk ? 'e.g. Filter to product DO only' : 'Viewers can explore but not ask new questions.'}
            className="min-h-[52px] flex-1 resize-none rounded-sm border border-plate-edge bg-paper px-2.5 py-2 text-sm text-ink placeholder:text-ink-muted focus:border-teal focus:outline-none"
          />
          <button
            type="submit"
            aria-label="Send question"
            disabled={!canAsk || isRunning || !draft.trim()}
            className="grid h-9 w-9 place-items-center rounded-sm bg-teal text-white disabled:opacity-40"
          >
            <ArrowUp size={18} />
          </button>
        </div>
      </form>
    </aside>
  );
}
