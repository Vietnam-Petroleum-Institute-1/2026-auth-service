'use client';

import { FolderOpen, Plus, Save } from 'lucide-react';
import Link from 'next/link';

import { SaveState, useCanvasStore } from '@/store/canvas.store';
import { cn } from '@/utils/cn';

const SAVE_LABEL: Record<SaveState, string> = {
  clean: 'Not saved yet',
  dirty: 'Unsaved changes',
  saving: 'Saving…',
  saved: 'Saved',
  error: 'Save failed',
};

interface TitleBlockProps {
  canEdit: boolean;
  onSave: () => void;
  onOpen: () => void;
  onNew: () => void;
}

function Cell({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <div className={cn('flex min-w-0 flex-col justify-center border-r border-plate-edge px-3', className)}>
      <span className="font-mono text-[9px] tracking-[0.14em] text-ink-muted uppercase">{label}</span>
      <span className="truncate text-sm text-ink">{children}</span>
    </div>
  );
}

export function TitleBlock({ canEdit, onSave, onOpen, onNew }: TitleBlockProps) {
  const session = useCanvasStore((s) => s.session);
  const appName = useCanvasStore((s) => s.appName);
  const title = useCanvasStore((s) => s.title);
  const version = useCanvasStore((s) => s.version);
  const saveState = useCanvasStore((s) => s.saveState);
  const setTitle = useCanvasStore((s) => s.setTitle);
  const count = useCanvasStore((s) => s.order.length);

  return (
    <header className="flex h-12 shrink-0 items-stretch border-b border-plate-edge bg-plate">
      <div className="flex shrink-0 items-center gap-2 border-r border-plate-edge px-3">
        <span aria-hidden className="grid h-6 w-6 place-items-center border-2 border-teal font-display text-xs font-bold text-teal">
          AC
        </span>
        <span className="hidden font-display text-lg font-semibold tracking-wide whitespace-nowrap text-ink uppercase xl:inline">
          Analytics Canvas
        </span>
      </div>
      <Cell label="Application" className="hidden lg:flex">
        {appName || '—'}
      </Cell>
      <div className="flex min-w-0 flex-1 flex-col justify-center border-r border-plate-edge px-3">
        <label htmlFor="canvas-title" className="font-mono text-[9px] tracking-[0.14em] text-ink-muted uppercase">
          Sheet title
        </label>
        <input
          id="canvas-title"
          value={title}
          readOnly={!canEdit}
          maxLength={120}
          onChange={(e) => setTitle(e.target.value)}
          className="min-w-0 bg-transparent text-sm text-ink focus:outline-none"
        />
      </div>
      <Cell label="Rev" className="hidden shrink-0 lg:flex">
        {version ? `R${version}` : '—'}
      </Cell>
      <Cell label="Widgets" className="hidden shrink-0 xl:flex">
        {count}
      </Cell>
      <Cell label="Status" className="w-36 shrink-0">
        <span className={cn(saveState === 'error' && 'text-alarm', saveState === 'dirty' && 'text-amber')} data-testid="save-state">
          {SAVE_LABEL[saveState]}
        </span>
      </Cell>
      <Cell label="Signed in as" className="hidden w-44 shrink-0 xl:flex">
        {session ? `${session.displayName}` : '—'}
      </Cell>
      <div className="flex shrink-0 items-center gap-1 px-2 whitespace-nowrap">
        <Link href="/access?tab=documents" className="rounded-sm px-2 py-1 text-sm hover:bg-paper">Access</Link>
        <button type="button" onClick={onNew} disabled={!canEdit} className="flex items-center gap-1 rounded-sm px-2 py-1 text-sm text-ink hover:bg-paper disabled:opacity-40">
          <Plus size={15} /> New
        </button>
        <button type="button" onClick={onOpen} className="flex items-center gap-1 rounded-sm px-2 py-1 text-sm text-ink hover:bg-paper">
          <FolderOpen size={15} /> Open
        </button>
        <button
          type="button"
          onClick={onSave}
          disabled={!canEdit || saveState === 'saving'}
          className="flex items-center gap-1 rounded-sm bg-teal px-3 py-1 text-sm text-white disabled:opacity-40"
        >
          <Save size={15} /> Save canvas
        </button>
      </div>
    </header>
  );
}
