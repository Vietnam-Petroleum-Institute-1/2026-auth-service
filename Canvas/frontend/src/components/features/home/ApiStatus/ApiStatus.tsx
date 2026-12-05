'use client';

import { useEffect, useState } from 'react';

import { healthService } from '@/services/health.service';

export function ApiStatus() {
  const [state, setState] = useState<'checking' | 'up' | 'down'>('checking');

  useEffect(() => {
    healthService
      .check()
      .then(() => setState('up'))
      .catch(() => setState('down'));
  }, []);

  const label = {
    checking: 'Checking analytics API…',
    up: 'Analytics API is running',
    down: 'Analytics API is not reachable — start the backend (see README)',
  }[state];
  return (
    <p className="mt-6 flex items-center gap-2 font-mono text-xs text-ink-muted" role="status">
      <span
        aria-hidden
        className={`h-2 w-2 rounded-full ${state === 'up' ? 'bg-teal' : state === 'down' ? 'bg-alarm' : 'bg-amber'}`}
      />
      {label}
    </p>
  );
}
