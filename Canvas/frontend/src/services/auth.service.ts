import { ContextTokenResponse } from '../types/api.types';
import { AccessIdentity, AccessSession, AccessPage, AuthConfig } from '../types/access.types';

import {
  apiFetch,
  apiUrl,
  setAccessToken,
  setTokenRefresher,
  resetAuthentication,
} from './api.client';
import { signalSessionChange } from './session-sync.service';

export const authService = {
  config: (): Promise<AuthConfig> => apiFetch('/api/v1/auth/config'),
  me: (): Promise<AccessIdentity> => apiFetch('/api/v1/auth/me'),
  login: (returnTo = ''): void => {
    window.location.assign(apiUrl(`/api/v1/auth/login?return_to=${encodeURIComponent(returnTo)}`));
  },
  demoLogin: async (userId: string): Promise<void> => {
    setTokenRefresher(null);
    setAccessToken(null);
    await apiFetch('/api/v1/auth/demo-session', {
      method: 'POST',
      body: JSON.stringify({ userId }),
    });
    signalSessionChange();
  },
  logout: async (): Promise<void> => {
    setTokenRefresher(null);
    setAccessToken(null);
    await apiFetch('/api/v1/auth/logout', { method: 'POST' });
    resetAuthentication();
    signalSessionChange();
  },
  sessions: (offset = 0): Promise<AccessPage<AccessSession>> =>
    apiFetch(`/api/v1/auth/sessions?limit=20&offset=${offset}`),
  revokeSession: async (sessionId: string): Promise<void> => {
    await apiFetch(`/api/v1/auth/sessions/${encodeURIComponent(sessionId)}`, { method: 'DELETE' });
    signalSessionChange();
  },
  logoutAll: async (): Promise<void> => {
    await apiFetch('/api/v1/auth/logout-all', { method: 'POST' });
    resetAuthentication();
    setTokenRefresher(null);
    setAccessToken(null);
    signalSessionChange();
  },
  context: (appId: string): Promise<ContextTokenResponse> =>
    apiFetch('/api/v1/auth/context-tokens', {
      method: 'POST',
      body: JSON.stringify({ appId }),
    }),
  selectService: async (appId: string): Promise<ContextTokenResponse> => {
    setTokenRefresher(null);
    const token = await authService.context(appId);
    setAccessToken(token.accessToken);
    setTokenRefresher(async () => (await authService.context(appId)).accessToken);
    return token;
  },
};
