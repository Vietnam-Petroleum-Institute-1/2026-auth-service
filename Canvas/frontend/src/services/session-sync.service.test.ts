import { afterEach, expect, it, vi } from 'vitest';

import { monitorSession } from './session-sync.service';

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

it('checks the server on focus and treats a revoked root as signed out', async () => {
  const state = {
    sessionId: 'session',
    userId: 'user',
    expiresAt: '2026-11-23T18:00:00Z',
    idleExpiresAt: '2026-11-23T10:00:00Z',
  };
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce(new Response(JSON.stringify(state), { status: 200 }))
    .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'Signed out' }), { status: 401 }));
  vi.stubGlobal('fetch', fetcher);
  const onState = vi.fn();
  const dispose = monitorSession(onState, vi.fn());
  await vi.waitFor(() => expect(onState).toHaveBeenCalledWith(state));
  window.dispatchEvent(new Event('focus'));
  await vi.waitFor(() => expect(onState).toHaveBeenCalledWith(null));
  expect(fetcher).toHaveBeenLastCalledWith(
    expect.stringContaining('/auth/session-state'),
    expect.objectContaining({ credentials: 'include' }),
  );
  dispose();
});

it('keeps a network outage distinct from a confirmed logout', async () => {
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')));
  const onState = vi.fn(),
    unavailable = vi.fn();
  const dispose = monitorSession(onState, unavailable);
  await vi.waitFor(() => expect(unavailable).toHaveBeenCalled());
  expect(onState).not.toHaveBeenCalled();
  dispose();
});
