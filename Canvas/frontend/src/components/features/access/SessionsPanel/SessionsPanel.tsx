'use client';

import { useEffect, useState } from 'react';

import { authService } from '@/services/auth.service';
import { AccessPage, AccessSession } from '@/types/access.types';

const date = (value: string): string =>
  new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(
    new Date(value),
  );

export function SessionsPanel() {
  const [page, setPage] = useState<AccessPage<AccessSession> | null>(null);
  const [offset, setOffset] = useState(0);
  const [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let cancelled = false;
    authService
      .sessions(offset)
      .then((result) => {
        if (!cancelled) setPage(result);
      })
      .catch((err: unknown) => {
        if (!cancelled)
          setError(err instanceof Error ? err.message : 'Sessions could not be loaded.');
      });
    return () => {
      cancelled = true;
    };
  }, [offset, revision]);
  async function revoke(action: () => Promise<void>, message: string): Promise<void> {
    if (!window.confirm(message)) return;
    setBusy(true);
    setError(null);
    try {
      await action();
      setRevision((old) => old + 1);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'The session could not be ended.');
    } finally {
      setBusy(false);
    }
  }
  return (
    <section className="access-panel">
      <div className="access-section-heading">
        <div>
          <h2>Your sign-in sessions</h2>
          <p>
            Ending one session signs it out of every linked app. Ending all sessions also signs out
            your other browsers and devices.
          </p>
        </div>
        <button
          disabled={busy}
          onClick={() =>
            void revoke(authService.logoutAll, 'Sign out all devices and every linked app?')
          }
        >
          Sign out all devices
        </button>
      </div>
      {error && <p role="alert">{error}</p>}
      <p>
        Session checks run every 15 seconds in visible tabs and when you return to an app. API
        access stops as soon as the root session is revoked. Checks do not extend idle time.
      </p>
      {!page ? (
        <p>Loading sessions…</p>
      ) : (
        <>
          <div className="access-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Browser</th>
                  <th>Linked apps</th>
                  <th>Activity</th>
                  <th>Session</th>
                </tr>
              </thead>
              <tbody>
                {page.items.map((item) => (
                  <tr key={item.sessionId}>
                    <td>
                      <strong>{item.clientLabel}</strong>
                      <small>{item.isCurrent ? 'This browser' : 'Another session'}</small>
                      <code>{item.sessionId.slice(0, 8)}</code>
                    </td>
                    <td>{item.serviceIds.join(', ') || 'No app opened yet'}</td>
                    <td>
                      <small>Started {date(item.createdAt)}</small>
                      <small>Last activity {date(item.lastSeenAt)}</small>
                      <small>Ends by {date(item.idleExpiresAt)}</small>
                    </td>
                    <td>
                      {item.active ? (
                        <button
                          disabled={busy}
                          onClick={() =>
                            void revoke(
                              () => authService.revokeSession(item.sessionId),
                              `End this session in every linked app${item.isCurrent ? ', including this window' : ''}?`,
                            )
                          }
                        >
                          End session
                        </button>
                      ) : (
                        <span>{item.revokedAt ? 'Signed out' : 'Expired'}</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="access-pager">
            <button disabled={busy || !offset} onClick={() => setOffset(Math.max(0, offset - 20))}>
              Previous
            </button>
            <span>
              {Math.min(offset + 1, page.total)}–{Math.min(offset + 20, page.total)} of {page.total}
            </span>
            <button
              disabled={busy || offset + 20 >= page.total}
              onClick={() => setOffset(offset + 20)}
            >
              Next
            </button>
          </div>
        </>
      )}
    </section>
  );
}
