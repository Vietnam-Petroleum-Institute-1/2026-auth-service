import { useCallback } from 'react';

import { ApiError } from '../services/api.client';
import { queryService } from '../services/query.service';
import { useCanvasStore } from '../store/canvas.store';

const REFRESH_CONCURRENCY = 4;

/** Re-runs a widget's stored QueryPlan through the governed /query-runs pipeline. */
export function useWidgetData() {
  const refreshWidget = useCallback(async (widgetId: string): Promise<void> => {
    const { widgets, setWidgetState, applyExecution } = useCanvasStore.getState();
    const plan = widgets[widgetId]?.queryPlan;
    if (!plan) return;
    setWidgetState(widgetId, 'loading');
    try {
      applyExecution(widgetId, await queryService.run(plan));
    } catch (error) {
      const message = error instanceof ApiError ? error.message : 'Could not refresh this widget.';
      setWidgetState(widgetId, 'error', message);
    }
  }, []);

  const refreshAll = useCallback(async (): Promise<void> => {
    const { order, widgets } = useCanvasStore.getState();
    const queue = order.filter((id) => widgets[id]?.queryPlan && widgets[id].componentType !== 'insight');
    const workers = Array.from({ length: REFRESH_CONCURRENCY }, async () => {
      for (let id = queue.shift(); id; id = queue.shift()) {
        await refreshWidget(id);
      }
    });
    await Promise.all(workers);
  }, [refreshWidget]);

  return { refreshWidget, refreshAll };
}
