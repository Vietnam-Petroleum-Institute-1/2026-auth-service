'use client';

import { useCallback, useEffect, useRef, useState } from 'react';

import { cn } from '@/utils/cn';
import {
  CanvasToHostMessage,
  HostToCanvasMessage,
  Theme,
  envelope,
  parseCanvasMessage,
} from '@/utils/host-bridge-protocol';

export interface HostProfile {
  appId: string;
  hostName: string;
  tagline: string;
  accent: string;
  nav: string[];
}

interface LogEntry {
  at: string;
  direction: 'in' | 'out';
  type: string;
  detail: string;
}

const USERS = [
  { id: 'an.analyst', label: 'Analyst' },
  { id: 'vy.viewer', label: 'Viewer (read-only)' },
];

export function HostFrame({ profile }: { profile: HostProfile }) {
  const frameRef = useRef<HTMLIFrameElement>(null);
  const [userId, setUserId] = useState(USERS[0].id);
  const [theme, setTheme] = useState<Theme>('paper');
  const [log, setLog] = useState<LogEntry[]>([]);

  const record = useCallback((entry: Omit<LogEntry, 'at'>) => {
    setLog((items) => [{ ...entry, at: new Date().toLocaleTimeString() }, ...items].slice(0, 30));
  }, []);

  const send = useCallback(
    (message: HostToCanvasMessage) => {
      const target = frameRef.current?.contentWindow;
      if (!target) return;
      // The canvas is served by this same Next.js app, so its origin is ours.
      target.postMessage(envelope(message), window.location.origin);
      record({ direction: 'out', type: message.type, detail: JSON.stringify(message.payload) });
    },
    [record],
  );

  useEffect(() => {
    const onMessage = (event: MessageEvent) => {
      // Only the embedded canvas, from its own origin, may talk to this host.
      if (event.source !== frameRef.current?.contentWindow || event.origin !== window.location.origin) {
        return;
      }
      const message: CanvasToHostMessage | null = parseCanvasMessage(event.data);
      if (!message) return;
      record({ direction: 'in', type: message.type, detail: JSON.stringify(message.payload) });
      if (message.type === 'canvas:ready') send({ type: 'host:ready', payload: { hostName: profile.hostName, theme } });
    };
    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [record, send, profile.hostName, theme]);

  // A raw iframe src does not get Next's basePath the way Link does.
  const src = `${process.env.NEXT_PUBLIC_BASE_PATH ?? ''}/canvas?app=${profile.appId}&user=${userId}&embed=1`;

  return (
    <div className="flex h-screen bg-[#f4f5f7] text-[#1f2933]">
      <nav className="flex w-56 shrink-0 flex-col gap-1 p-4 text-white" style={{ background: profile.accent }} aria-label="Host navigation">
        <p className="mb-4 text-lg font-semibold">{profile.hostName}</p>
        {profile.nav.map((item) => (
          <span
            key={item}
            className={cn('rounded px-2 py-1.5 text-sm', item === 'Analytics canvas' ? 'bg-white/20 font-medium' : 'opacity-75')}
          >
            {item}
          </span>
        ))}
        <p className="mt-auto text-[11px] opacity-70">Demo host application · synthetic data · mock sign-in</p>
      </nav>
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex flex-wrap items-center gap-3 border-b border-[#dde1e6] bg-white px-4 py-2">
          <div>
            <h1 className="text-base font-semibold">Analytics canvas</h1>
            <p className="text-xs text-[#52606d]">{profile.tagline}</p>
          </div>
          <label className="ml-auto flex items-center gap-2 text-sm">
            Signed in as
            <select value={userId} onChange={(e) => setUserId(e.target.value)} className="rounded border border-[#cbd2d9] px-2 py-1 text-sm">
              {USERS.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.label}
                </option>
              ))}
            </select>
          </label>
          <div className="flex rounded border border-[#cbd2d9] text-sm" role="group" aria-label="Canvas theme">
            {(['paper', 'blueprint'] as Theme[]).map((t) => (
              <button
                key={t}
                type="button"
                aria-pressed={theme === t}
                onClick={() => {
                  setTheme(t);
                  send({ type: 'host:theme', payload: { theme: t } });
                }}
                className={cn('px-3 py-1 capitalize', theme === t && 'bg-[#1f2933] text-white')}
              >
                {t}
              </button>
            ))}
          </div>
          <button type="button" onClick={() => send({ type: 'host:resize-request', payload: {} })} className="rounded border border-[#cbd2d9] px-3 py-1 text-sm">
            Ask canvas for its size
          </button>
        </header>
        <div className="flex min-h-0 flex-1">
          <iframe
            key={src}
            ref={frameRef}
            src={src}
            title={`${profile.hostName} analytics canvas`}
            className="min-w-0 flex-1 border-0 bg-white"
            data-testid="canvas-iframe"
          />
          <aside className="w-72 shrink-0 overflow-y-auto border-l border-[#dde1e6] bg-white p-3" aria-label="Bridge messages">
            <h2 className="text-sm font-semibold">postMessage log</h2>
            <p className="mb-2 text-xs text-[#52606d]">Allow-listed events only; origin and source are checked on both sides.</p>
            <ol className="space-y-1.5 font-mono text-[11px]" data-testid="bridge-log">
              {log.map((entry, i) => (
                <li key={`${entry.at}-${i}`} className="break-all">
                  <span className={entry.direction === 'in' ? 'text-[#0f6e6e]' : 'text-[#9a6700]'}>
                    {entry.direction === 'in' ? '← ' : '→ '}
                    {entry.type}
                  </span>{' '}
                  <span className="text-[#52606d]">{entry.detail}</span>
                </li>
              ))}
            </ol>
          </aside>
        </div>
      </div>
    </div>
  );
}
