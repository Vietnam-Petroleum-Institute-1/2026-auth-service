import { AgentRunResponse, ConversationContext } from '../types/api.types';

import { apiFetch } from './api.client';

export const agentService = {
  run: (
    prompt: string,
    context: ConversationContext,
    canvasId: string | null,
  ): Promise<AgentRunResponse> =>
    apiFetch<AgentRunResponse>('/api/v1/agent-runs', {
      method: 'POST',
      body: JSON.stringify({ prompt, context, canvasId }),
    }),
};
