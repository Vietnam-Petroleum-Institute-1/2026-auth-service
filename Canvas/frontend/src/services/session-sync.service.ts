import { AccessSessionState } from '@/types/access.types';

import { ApiError, apiFetch } from './api.client';

const EVENT = 'vpinsights:session-changed';
const CHANNEL = 'vpinsights-session';
const STORAGE = 'vpinsights-session-change';

/** Only a notification is shared; cookies, tokens and user data never enter the channel. */
export function signalSessionChange(): void {
  if (typeof window === 'undefined') return;
  window.dispatchEvent(new Event(EVENT));
  try {
    const channel = new BroadcastChannel(CHANNEL);
    channel.postMessage({ kind: 'changed' });
    channel.close();
  } catch {
    /* Storage events cover browsers without BroadcastChannel. */
  }
  try {
    localStorage.setItem(STORAGE, `${Date.now()}-${Math.random()}`);
  } catch {
    /* Polling remains authoritative. */
  }
}

export function monitorSession(
  onState: (state: AccessSessionState | null) => void,
  onUnavailable: () => void,
): () => void {
  let cancelled = false;
  let checking = false;
  async function check(): Promise<void> {
    if (cancelled || checking) return;
    checking = true;
    try {
      const state = await apiFetch<AccessSessionState>('/api/v1/auth/session-state');
      if (!cancelled) onState(state);
    } catch (error) {
      if (cancelled) return;
      if (error instanceof ApiError && error.status === 401) onState(null);
      else onUnavailable();
    } finally {
      checking = false;
    }
  }
  const visible = (): void => {
    if (document.visibilityState === 'visible') void check();
  };
  const changed = (): void => {
    void check();
  };
  const stored = (event: StorageEvent): void => {
    if (event.key === STORAGE) void check();
  };
  let channel: BroadcastChannel | null = null;
  try {
    channel = new BroadcastChannel(CHANNEL);
    channel.onmessage = changed;
  } catch {
    /* Use polling. */
  }
  window.addEventListener(EVENT, changed);
  window.addEventListener('storage', stored);
  window.addEventListener('focus', changed);
  window.addEventListener('pageshow', changed);
  document.addEventListener('visibilitychange', visible);
  const timer = window.setInterval(visible, 15_000);
  void check();
  return () => {
    cancelled = true;
    clearInterval(timer);
    channel?.close();
    window.removeEventListener(EVENT, changed);
    window.removeEventListener('storage', stored);
    window.removeEventListener('focus', changed);
    window.removeEventListener('pageshow', changed);
    document.removeEventListener('visibilitychange', visible);
  };
}
