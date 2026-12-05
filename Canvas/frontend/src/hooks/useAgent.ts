import { useCallback, useState } from 'react';

import { agentService } from '../services/agent.service';
import { ApiError } from '../services/api.client';
import { selectConversation, useCanvasStore } from '../store/canvas.store';
import { AgentRunResponse } from '../types/api.types';

interface AskOptions {
  targetWidgetId?: string | null;
  anchor?: { x: number; y: number } | null;
}

export function useAgent() {
  const [isRunning, setIsRunning] = useState(false);

  const ask = useCallback(async (prompt: string, options: AskOptions = {}): Promise<AgentRunResponse | null> => {
    const text = prompt.trim();
    if (!text) return null;
    const store = useCanvasStore.getState();
    const target = options.targetWidgetId ? store.widgets[options.targetWidgetId] : undefined;
    store.addMessage({ role: 'user', text, targetTitle: target?.title });
    setIsRunning(true);
    try {
      const context = selectConversation(store, options.targetWidgetId ?? null, options.anchor ?? null);
      const run = await agentService.run(text, context, store.canvasId);
      useCanvasStore.getState().applyRun(run);
      useCanvasStore.getState().addMessage({
        role: 'assistant',
        text: run.message,
        tone: run.status === 'completed' ? 'ok' : run.status === 'failed' ? 'error' : 'clarify',
        assumptions: run.assumptions,
        notes: run.notes,
        choices: run.clarification?.choices,
        durationMs: run.durationMs,
      });
      return run;
    } catch (error) {
      const message =
        error instanceof ApiError ? error.message : 'The request did not reach the analytics service.';
      useCanvasStore.getState().addMessage({ role: 'assistant', text: message, tone: 'error' });
      return null;
    } finally {
      setIsRunning(false);
    }
  }, []);

  return { ask, isRunning };
}
