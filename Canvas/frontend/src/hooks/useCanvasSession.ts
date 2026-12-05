import { useEffect, useState } from 'react';
import { useRouter } from 'next/navigation';

import { ApiError, setAccessToken, setTokenRefresher } from '../services/api.client';
import { canvasesService } from '../services/canvases.service';
import { contextService } from '../services/context.service';
import { authService } from '../services/auth.service';
import { useCanvasStore } from '../store/canvas.store';

import { useWidgetData } from './useWidgetData';

export type SessionStatus = 'loading' | 'ready' | 'error';

interface SessionParams {
  appId: string;
  userId: string;
  canvasId: string | null;
}

function describe(err: unknown, fallback: string): string {
  return err instanceof ApiError ? err.message : fallback;
}

/**
 * Resolves the signed-in identity and app access before loading a saved canvas.
 * Demo and Microsoft users both need the shared browser session.
 */
export function useCanvasSession({ appId, canvasId }: SessionParams) {
  const [status, setStatus] = useState<SessionStatus>('loading');
  const [error, setError] = useState<string | null>(null);
  const router = useRouter();
  const { refreshAll } = useWidgetData();

  useEffect(() => {
    let cancelled = false;
    const issueToken = async (): Promise<string> => (await authService.context(appId)).accessToken;

    async function bootstrap(): Promise<void> {
      setStatus('loading');
      setError(null);
      try {
        await authService.me();
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          router.replace('/access');
          return;
        }
        throw err;
      }
      const token = await authService.context(appId);
      if (cancelled) return;
      setAccessToken(token.accessToken);
      setTokenRefresher(issueToken);
      const profile = await contextService.getSemanticProfile();
      if (cancelled) return;
      const store = useCanvasStore.getState();
      store.resetCanvas();
      store.setSession(token.context, profile.appName);
      setStatus('ready');
    }

    bootstrap().catch((err: unknown) => {
      if (cancelled) return;
      setError(describe(err, 'The analytics service is not reachable.'));
      setStatus('error');
    });
    return () => {
      cancelled = true;
      setTokenRefresher(null);
    };
  }, [appId, router]);

  useEffect(() => {
    if (status !== 'ready' || !canvasId || useCanvasStore.getState().canvasId === canvasId) return;
    let cancelled = false;
    canvasesService
      .get(canvasId)
      .then((canvas) => {
        if (cancelled) return;
        useCanvasStore.getState().loadCanvas(canvas);
        void refreshAll();
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        useCanvasStore.getState().addMessage({
          role: 'assistant',
          tone: 'error',
          text: describe(err, 'That canvas could not be opened.'),
        });
      });
    return () => {
      cancelled = true;
    };
  }, [status, canvasId, refreshAll]);

  return { status, error };
}
