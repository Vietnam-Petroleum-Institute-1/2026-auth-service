'use client';

import { Fragment, useEffect, useRef, useState } from 'react';

import { resetAuthentication } from '@/services/api.client';
import { monitorSession } from '@/services/session-sync.service';
import { useCanvasStore } from '@/store/canvas.store';

export function SessionBoundary({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<{ key: string; available: boolean } | null>(null);
  const previous = useRef<string | null>(null);
  useEffect(
    () =>
      monitorSession(
        (session) => {
          const key = session?.sessionId ?? 'signed-out';
          if (previous.current !== key) {
            resetAuthentication();
            useCanvasStore.getState().clearSession();
            previous.current = key;
          }
          setState((old) => (old?.key === key && old.available ? old : { key, available: true }));
        },
        () =>
          setState((old) =>
            old ? { ...old, available: false } : { key: 'unavailable', available: false },
          ),
      ),
    [],
  );
  if (!state)
    return (
      <main className="p-8" role="status">
        Checking your session…
      </main>
    );
  if (!state.available)
    return (
      <main className="p-8" role="alert">
        The sign-in service is unavailable. Your workspace will reopen when the session can be
        verified.
      </main>
    );
  return <Fragment key={state.key}>{children}</Fragment>;
}
