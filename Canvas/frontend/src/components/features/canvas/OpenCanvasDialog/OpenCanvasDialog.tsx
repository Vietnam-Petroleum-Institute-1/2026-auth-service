'use client';

import { useEffect, useState } from 'react';

import { Modal } from '@/components/common/Modal';
import { canvasesService } from '@/services/canvases.service';
import { CanvasSummary } from '@/types/api.types';

interface OpenCanvasDialogProps {
  open: boolean;
  onClose: () => void;
  onPick: (canvasId: string) => void;
}

export function OpenCanvasDialog({ open, onClose, onPick }: OpenCanvasDialogProps) {
  const [items, setItems] = useState<CanvasSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  // The shell mounts this dialog only while open, so each opening starts from a fresh state.
  useEffect(() => {
    if (!open) return;
    canvasesService
      .list(50, 0)
      .then((page) => setItems(page.items))
      .catch(() => setError('Saved canvases could not be loaded.'));
  }, [open]);

  return (
    <Modal open={open} onOpenChange={(v) => !v && onClose()} title="Open a saved canvas" footer={null} width={520}>
      {error && <p className="text-sm text-alarm">{error}</p>}
      {!items && !error && <p className="text-sm text-ink-muted">Loading…</p>}
      {items?.length === 0 && (
        <p className="text-sm text-ink-muted">No saved canvases for this application yet. Build one and press “Save canvas”.</p>
      )}
      <ul className="divide-y divide-grid">
        {items?.map((c) => (
          <li key={c.canvasId}>
            <button
              type="button"
              onClick={() => onPick(c.canvasId)}
              className="flex w-full items-center justify-between px-1 py-2 text-left hover:bg-paper"
            >
              <span className="text-sm text-ink">{c.title}</span>
              <span className="font-mono text-[11px] text-ink-muted">
                R{c.version} · {c.widgetCount} widgets · {new Date(c.updatedAt).toLocaleString()}
              </span>
            </button>
          </li>
        ))}
      </ul>
    </Modal>
  );
}
