import { AccessIdentity, AuthConfig } from '../types/access.types';

import { apiFetch, apiUrl } from './api.client';

export const authService = {
  config: (): Promise<AuthConfig> => apiFetch('/api/v1/auth/config'),
  me: (): Promise<AccessIdentity> => apiFetch('/api/v1/auth/me'),
  login: (returnTo = ''): void => {
    window.location.assign(apiUrl(`/api/v1/auth/login?return_to=${encodeURIComponent(returnTo)}`));
  },
  // Development only: the backend refuses it unless AUTH_MODE=demo.
  demoLogin: (userId: string): Promise<void> =>
    apiFetch('/api/v1/auth/demo-session', { method: 'POST', body: JSON.stringify({ userId }) }),
  // Leaves the sign-in page for a linked app's launch step, or for the portal at the site root.
  continueTo: (returnTo: string): void => {
    window.location.replace(returnTo ? apiUrl(returnTo) : '/');
  },
};
