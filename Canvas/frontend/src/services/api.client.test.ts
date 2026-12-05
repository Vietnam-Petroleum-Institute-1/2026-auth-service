import { afterEach, describe, expect, it, vi } from 'vitest';

import { apiFetch, setAccessToken, setTokenRefresher, resetAuthentication } from './api.client';

afterEach(() => {
  setAccessToken(null);
  setTokenRefresher(null);
  vi.unstubAllGlobals();
});

describe('authenticated API requests', () => {
  it('discards an old response after logout or switching identity', async () => {
    let finish: (response: Response) => void = () => undefined;
    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(
        () =>
          new Promise<Response>((resolve) => {
            finish = resolve;
          }),
      ),
    );
    const pending = apiFetch('/api/v1/canvases');
    resetAuthentication();
    finish(new Response(JSON.stringify({ private: 'old session' }), { status: 200 }));
    await expect(pending).rejects.toMatchObject({ code: 'SESSION_CHANGED' });
  });
  it('returns actionable field errors for an invalid service address', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            detail: 'Request body does not match the expected schema.',
            code: 'SCHEMA_VALIDATION',
            errors: [{ loc: 'body.launchUrl', msg: 'Value error, Use an HTTPS address.' }],
          }),
          { status: 422 },
        ),
      ),
    );
    await expect(apiFetch('/api/v1/access/services/hrm')).rejects.toMatchObject({
      status: 422,
      message: 'Use an HTTPS address.',
      fieldErrors: { launchUrl: 'Use an HTTPS address.' },
    });
  });
  it('does not restore a token from a refresh that finishes after the session changes', async () => {
    let finish: (token: string) => void = () => undefined;
    const refresh = vi.fn(() => new Promise<string>((resolve) => { finish = resolve; }));
    const fetcher = vi.fn()
      .mockResolvedValueOnce(new Response('{}', { status: 401 }))
      .mockResolvedValueOnce(new Response('{}', { status: 200 }));
    vi.stubGlobal('fetch', fetcher);
    setTokenRefresher(refresh);
    const pending = apiFetch('/api/v1/canvases');
    await vi.waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    resetAuthentication();
    finish('old-context');
    await expect(pending).rejects.toMatchObject({ code: 'SESSION_CHANGED' });
    await apiFetch('/api/v1/auth/session-state');
    expect(fetcher.mock.calls.at(-1)?.[1].headers).not.toHaveProperty('Authorization');
  });
  it('sends protected session cookies and keeps the context token in the header', async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ ok: true }), { status: 200 }));
    vi.stubGlobal('fetch', fetcher);
    setAccessToken('context-token');
    await apiFetch('/api/v1/canvases');
    expect(fetcher).toHaveBeenCalledWith(
      expect.any(String),
      expect.objectContaining({
        credentials: 'include',
        headers: expect.objectContaining({ Authorization: 'Bearer context-token' }),
      }),
    );
  });

  it('does not recursively refresh when the identity session has expired', async () => {
    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ detail: 'Sign in again.' }), { status: 401 }),
        ),
    );
    const refresh = vi.fn();
    setTokenRefresher(refresh);
    await expect(apiFetch('/api/v1/auth/context-tokens')).rejects.toMatchObject({ status: 401 });
    expect(refresh).not.toHaveBeenCalled();
  });

  it('refreshes a context token once and retries using the new token', async () => {
    const fetcher = vi
      .fn()
      .mockResolvedValueOnce(new Response('{}', { status: 401 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ items: [] }), { status: 200 }));
    vi.stubGlobal('fetch', fetcher);
    const refresh = vi.fn().mockResolvedValue('new-context');
    setTokenRefresher(refresh);
    await expect(apiFetch('/api/v1/canvases')).resolves.toEqual({ items: [] });
    expect(refresh).toHaveBeenCalledTimes(1);
    expect(fetcher).toHaveBeenLastCalledWith(
      expect.any(String),
      expect.objectContaining({
        headers: expect.objectContaining({ Authorization: 'Bearer new-context' }),
      }),
    );
  });
});
