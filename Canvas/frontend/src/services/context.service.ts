import { AppSummary, ContextTokenResponse, MockUser, SemanticCatalog } from '../types/api.types';

import { apiFetch } from './api.client';

export const contextService = {
  createToken: (appId: string, userId: string): Promise<ContextTokenResponse> =>
    apiFetch<ContextTokenResponse>('/api/v1/context-tokens', {
      method: 'POST',
      body: JSON.stringify({ appId, userId }),
    }),
  listMockUsers: (): Promise<MockUser[]> => apiFetch<MockUser[]>('/api/v1/mock-users'),
  listApps: (): Promise<AppSummary[]> => apiFetch<AppSummary[]>('/api/v1/apps'),
  getSemanticProfile: (): Promise<SemanticCatalog> =>
    apiFetch<SemanticCatalog>('/api/v1/semantic-profile'),
};
