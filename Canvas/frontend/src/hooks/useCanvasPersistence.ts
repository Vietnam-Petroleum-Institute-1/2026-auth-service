import { useCallback } from 'react';

import { ApiError } from '../services/api.client';
import { canvasesService } from '../services/canvases.service';
import { selectDocument, useCanvasStore } from '../store/canvas.store';
import { CanvasResponse } from '../types/api.types';

import { useWidgetData } from './useWidgetData';

export function useCanvasPersistence(onSaved?: (canvas: CanvasResponse) => void) {
  const { refreshAll } = useWidgetData();

  const save = useCallback(async (): Promise<string | null> => {
    const store = useCanvasStore.getState();
    store.setSaveState('saving');
    try {
      const document = selectDocument(store);
      const canvas =
        store.canvasId && store.version
          ? await canvasesService.replace(store.canvasId, store.title, store.version, document)
          : await canvasesService.create(store.title, document);
      useCanvasStore.getState().markSaved(canvas);
      onSaved?.(canvas);
      return null;
    } catch (error) {
      useCanvasStore.getState().setSaveState('error');
      return error instanceof ApiError ? error.message : 'Saving failed. Try again.';
    }
  }, [onSaved]);

  const open = useCallback(
    async (canvasId: string): Promise<void> => {
      useCanvasStore.getState().loadCanvas(await canvasesService.get(canvasId));
      await refreshAll();
    },
    [refreshAll],
  );

  return { save, open, list: canvasesService.list };
}
