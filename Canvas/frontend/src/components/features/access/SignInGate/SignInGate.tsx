'use client';

import { useSearchParams } from 'next/navigation';
import { useEffect, useState } from 'react';

import { ApiError } from '@/services/api.client';
import { authService } from '@/services/auth.service';
import { AuthConfig } from '@/types/access.types';
import { isServedUnderPath } from '@/utils/base-path';

import { SignInScreen } from '../SignInScreen/SignInScreen';

// Only a linked app's launch step may be resumed after sign-in; anything else is dropped.
const LAUNCH_PATTERN = /^\/api\/v1\/auth\/launch\/[a-z][a-z0-9_-]{0,39}\?/;

type Gate =
  | { state: 'checking' }
  | { state: 'signed-in' }
  | { state: 'signed-out'; config: AuthConfig | null; failed: boolean };

export function safeReturnTo(value: string | null): string {
  return value && LAUNCH_PATTERN.test(value) && !value.includes('\\') ? value : '';
}

// A signed-in visitor goes straight on: to the app that sent them, or to the portal.
export function SignInGate() {
  const params = useSearchParams();
  const returnTo = safeReturnTo(params.get('returnTo'));
  const [gate, setGate] = useState<Gate>({ state: 'checking' });

  useEffect(() => {
    let cancelled = false;
    Promise.all([authService.config(), authService.me()])
      .then(() => {
        if (cancelled) return;
        if (returnTo || isServedUnderPath) authService.continueTo(returnTo);
        else setGate({ state: 'signed-in' });
      })
      .catch(async (error: unknown) => {
        const signedOut = error instanceof ApiError && error.status === 401;
        const config = signedOut ? await authService.config().catch(() => null) : null;
        if (!cancelled) setGate({ state: 'signed-out', config, failed: !signedOut });
      });
    return () => {
      cancelled = true;
    };
  }, [returnTo]);

  if (gate.state !== 'signed-out') {
    return (
      <main
        role="status"
        className="grid min-h-dvh place-items-center bg-white text-sm text-slate-500"
      >
        {gate.state === 'checking' ? 'Đang kiểm tra phiên đăng nhập…' : 'Bạn đã đăng nhập.'}
      </main>
    );
  }

  const signIn = (): void => {
    if (gate.config?.mode === 'demo') {
      void authService.demoLogin('demo.admin').then(() => authService.continueTo(returnTo));
      return;
    }
    authService.login(returnTo);
  };

  return (
    <SignInScreen
      authError={gate.failed ? 'unavailable' : params.get('authError')}
      onSignIn={signIn}
    />
  );
}
