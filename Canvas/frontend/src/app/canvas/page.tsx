'use client';

import { useSearchParams } from 'next/navigation';
import { Suspense } from 'react';

import { CanvasShell } from '@/components/features/canvas/CanvasShell/CanvasShell';

const SAFE_ID = /^[a-z0-9._-]{1,60}$/;

function CanvasRoute() {
  const params = useSearchParams();
  // These only choose which development token to request; the server re-validates every claim.
  const app = params.get('app') ?? 'operations';
  const user = params.get('user') ?? 'an.analyst';
  const canvas = params.get('canvas');
  return (
    <CanvasShell
      appId={SAFE_ID.test(app) ? app : 'operations'}
      userId={SAFE_ID.test(user) ? user : 'an.analyst'}
      canvasId={canvas && /^[a-f0-9]{32}$/.test(canvas) ? canvas : null}
      embedded={params.get('embed') === '1'}
    />
  );
}

export default function CanvasPage() {
  return (
    <Suspense fallback={null}>
      <CanvasRoute />
    </Suspense>
  );
}
