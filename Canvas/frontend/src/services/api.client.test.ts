import { afterEach, describe, expect, it, vi } from 'vitest';

import { ApiError, apiFetch } from './api.client';

afterEach(() => {
  vi.unstubAllGlobals();
});

describe('apiFetch', () => {
  it('sends the session cookie and returns the JSON body', async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValue(new Response(JSON.stringify({ userId: 'u1' }), { status: 200 }));
    vi.stubGlobal('fetch', fetchMock);
    await expect(apiFetch('/api/v1/auth/me')).resolves.toEqual({ userId: 'u1' });
    expect(fetchMock).toHaveBeenCalledWith(
      'http://localhost:8000/api/v1/auth/me',
      expect.objectContaining({ credentials: 'include' }),
    );
  });

  it('turns a problem response into an ApiError with its status and code', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Sign in.', code: 'SESSION_REQUIRED' }), {
          status: 401,
        }),
      ),
    );
    const failure = apiFetch('/api/v1/auth/me');
    await expect(failure).rejects.toBeInstanceOf(ApiError);
    await expect(failure).rejects.toMatchObject({ status: 401, code: 'SESSION_REQUIRED' });
  });

  it('keeps the status when a proxy answers with a non-JSON error page', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>', { status: 502 })));
    await expect(apiFetch('/api/v1/auth/me')).rejects.toMatchObject({ status: 502 });
  });

  it('returns nothing for 204 responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(null, { status: 204 })));
    await expect(
      apiFetch('/api/v1/auth/demo-session', { method: 'POST' }),
    ).resolves.toBeUndefined();
  });
});
