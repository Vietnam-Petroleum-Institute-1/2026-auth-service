'use client';

import {
  Boxes,
  FileText,
  History,
  KeyRound,
  LogOut,
  Settings2,
  ShieldCheck,
  Users,
  Monitor,
} from 'lucide-react';
import Link from 'next/link';
import { useRouter, useSearchParams } from 'next/navigation';
import { FormEvent, useCallback, useEffect, useState, useRef } from 'react';

import { accessService } from '@/services/access.service';
import { ApiError, apiUrl, setAccessToken, setTokenRefresher } from '@/services/api.client';
import { authService } from '@/services/auth.service';
import { canvasesService } from '@/services/canvases.service';
import {
  AccessIdentity,
  AccessPage,
  AuditEntry,
  AuthConfig,
  DocumentGrant,
  ManagedService,
  ServiceMember,
  ServiceRole,
} from '@/types/access.types';
import { CanvasResponse, CanvasSummary } from '@/types/api.types';

import { SetupGuide } from './SetupGuide';
import { SessionsPanel } from '../SessionsPanel/SessionsPanel';
import { SignInScreen } from '../SignInScreen/SignInScreen';
import './access.css';

const TABS = [
  { id: 'services', label: 'Service access', icon: Boxes },
  { id: 'documents', label: 'Document sharing', icon: FileText },
  { id: 'activity', label: 'Activity', icon: History },
  { id: 'sessions', label: 'Sessions', icon: Monitor },
  { id: 'setup', label: 'Microsoft setup', icon: Settings2 },
];
const ROLES: { value: ServiceRole; label: string }[] = [
  { value: 'viewer', label: 'Viewer' },
  { value: 'analyst', label: 'Analyst' },
  { value: 'service_admin', label: 'Service administrator' },
];
const roleLabel = (role: ServiceRole | null): string =>
  ROLES.find((item) => item.value === role)?.label ?? 'No app role';
const messageOf = (error: unknown): string =>
  error instanceof Error ? error.message : 'The request failed. Please try again.';

function Pager({
  page,
  onPage,
  busy,
}: {
  page: { offset: number; total: number; limit: number };
  onPage: (offset: number) => void;
  busy: boolean;
}) {
  if (page.total <= page.limit) return null;
  return (
    <div className="access-pager">
      <button
        disabled={busy || page.offset === 0}
        onClick={() => onPage(Math.max(0, page.offset - page.limit))}
      >
        Previous
      </button>
      <span>
        {page.offset + 1}–{Math.min(page.offset + page.limit, page.total)} of {page.total}
      </span>
      <button
        disabled={busy || page.offset + page.limit >= page.total}
        onClick={() => onPage(page.offset + page.limit)}
      >
        Next
      </button>
    </div>
  );
}

function ConfirmAccessChange({
  label,
  busy,
  onCancel,
  onConfirm,
}: {
  label: string;
  busy: boolean;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    dialog.current?.showModal();
  }, []);
  return (
    <dialog
      ref={dialog}
      className="access-confirm"
      aria-labelledby="access-confirm-title"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onCancel();
      }}
    >
      <h2 id="access-confirm-title">Confirm access change</h2>
      <p>{label}</p>
      <div>
        <button autoFocus disabled={busy} onClick={onCancel}>
          Cancel
        </button>
        <button className="access-primary" disabled={busy} onClick={onConfirm}>
          {busy ? 'Updating…' : 'Confirm change'}
        </button>
      </div>
    </dialog>
  );
}

export function AccessPortal() {
  const router = useRouter();
  const params = useSearchParams();
  const tab = TABS.some((item) => item.id === params.get('tab')) ? params.get('tab')! : 'services';
  const selectedId = params.get('service') ?? '';
  const documentId = params.get('document') ?? '';
  const continuation = params.get('returnTo') ?? '';
  const returnTo =
    /^\/api\/v1\/auth\/launch\/[a-z][a-z0-9_-]{0,39}\?/.test(continuation) &&
    !continuation.includes('\\')
      ? continuation
      : '';
  const [config, setConfig] = useState<AuthConfig | null>(null);
  const [identity, setIdentity] = useState<AccessIdentity | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [validationErrors, setValidationErrors] = useState<Record<string, string>>({});
  const registerForm = useRef<HTMLFormElement>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [services, setServices] = useState<AccessPage<ManagedService> | null>(null);
  const [members, setMembers] = useState<AccessPage<ServiceMember> | null>(null);
  const [documents, setDocuments] = useState<AccessPage<CanvasSummary> | null>(null);
  const [document, setDocument] = useState<CanvasResponse | null>(null);
  const [grants, setGrants] = useState<AccessPage<DocumentGrant> | null>(null);
  const [audit, setAudit] = useState<AccessPage<AuditEntry> | null>(null);
  const [revision, setRevision] = useState(0);
  const [targetUser, setTargetUser] = useState('');
  const [targetRole, setTargetRole] = useState<ServiceRole>('viewer');
  const [permission, setPermission] = useState<DocumentGrant['permission']>('viewer');
  const [confirm, setConfirm] = useState<{ label: string; run: () => Promise<unknown> } | null>(
    null,
  );
  const service = services?.items.find((item) => item.serviceId === selectedId);

  useEffect(() => {
    registerForm.current?.querySelector<HTMLInputElement>('[aria-invalid="true"]')?.focus();
  }, [validationErrors]);

  const navigate = useCallback(
    (next: Record<string, string>): void => {
      const query = new URLSearchParams(params.toString());
      Object.entries(next).forEach(([key, value]) =>
        value ? query.set(key, value) : query.delete(key),
      );
      router.replace(`/access?${query.toString()}`);
    },
    [params, router],
  );

  const bootstrap = useCallback((): Promise<void> => {
    setTokenRefresher(null);
    setAccessToken(null);
    return authService
      .config()
      .then(async (authConfig) => {
        setConfig(authConfig);
        const user = await authService.me();
        setIdentity(user);
        setServices(await accessService.services());
      })
      .catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 401) setIdentity(null);
        else setError(messageOf(err));
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    void bootstrap();
  }, [bootstrap]);
  useEffect(() => {
    if (!identity || !services) return;
    let cancelled = false;
    async function load(): Promise<void> {
      await authService.me();
      if (cancelled) return;
      setError(null);
      setMembers(null);
      setDocuments(null);
      setDocument(null);
      setGrants(null);
      if (!service) return;
      if (tab === 'services' && service.canManage) {
        const page = await accessService.members(service.serviceId);
        if (!cancelled) setMembers(page);
      }
      if (tab === 'documents' && service.role && service.supportsDocuments) {
        await authService.selectService(service.serviceId);
        const page = await canvasesService.list();
        if (cancelled) return;
        setDocuments(page);
        if (documentId) {
          const canvas = await canvasesService.get(documentId);
          if (cancelled) return;
          setDocument(canvas);
          if (canvas.canShare) {
            const grantPage = await accessService.grants(documentId);
            if (!cancelled) setGrants(grantPage);
          }
        }
      }
    }
    load().catch((err: unknown) => {
      if (!cancelled) setError(messageOf(err));
    });
    return () => {
      cancelled = true;
    };
  }, [identity, services, service, tab, documentId, revision]);

  useEffect(() => {
    if (tab !== 'activity' || !identity?.platformAdmin) return;
    let cancelled = false;
    accessService
      .audit()
      .then((page) => {
        if (!cancelled) setAudit(page);
      })
      .catch((err: unknown) => {
        if (!cancelled) setError(messageOf(err));
      });
    return () => {
      cancelled = true;
    };
  }, [tab, identity, revision]);

  async function mutate(
    action: () => Promise<unknown>,
    success: string,
    reload = false,
  ): Promise<void> {
    setBusy(true);
    setError(null);
    setNotice(null);
    setValidationErrors({});
    try {
      await action();
      setNotice(success);
      setConfirm(null);
      if (reload) {
        setLoading(true);
        await bootstrap();
      } else {
        setServices(await accessService.services(services?.offset ?? 0));
        setRevision((value) => value + 1);
      }
    } catch (err) {
      setError(messageOf(err));
      if (err instanceof ApiError) setValidationErrors(err.fieldErrors);
    } finally {
      setBusy(false);
    }
  }

  async function putMember(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    await mutate(
      () => accessService.putMember(selectedId, targetUser.trim(), targetRole),
      'Service access saved.',
    );
  }

  async function putGrant(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    await mutate(
      () => accessService.putGrant(documentId, targetUser.trim(), permission),
      'Document access saved.',
    );
  }

  async function registerService(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const values = new FormData(event.currentTarget);
    await mutate(
      () =>
        accessService.putService(String(values.get('serviceId')).trim(), {
          name: String(values.get('name')).trim(),
          launchUrl: String(values.get('launchUrl')).trim(),
          enabled: true,
        }),
      'Service registered. Connect its backend before using it as a protected app.',
    );
  }

  if (!loading && !identity && config?.mode === 'entra') {
    return (
      <SignInScreen
        authError={params.get('authError')}
        onSignIn={() => authService.login(returnTo)}
      />
    );
  }

  return (
    <div className="access-workspace">
      <aside className="access-sidebar">
        <Link href="/" className="access-brand">
          <span>VP</span>
          <div>
            VPInsights<small>Access workspace</small>
          </div>
        </Link>
        <div className="access-sidebar-caption">WORKSPACE CONTROL</div>
        <nav aria-label="Access workspace">
          {TABS.map(({ id, label, icon: Icon }) => (
            <Link
              key={id}
              href={`/access?tab=${id}${selectedId ? `&service=${encodeURIComponent(selectedId)}` : ''}`}
              aria-current={tab === id ? 'page' : undefined}
            >
              <Icon size={19} />
              {label}
            </Link>
          ))}
        </nav>
        <div className="access-sidebar-note">
          <ShieldCheck size={24} />
          <strong>
            One identity.
            <br />
            Each app stays in control.
          </strong>
          <p>Service access opens the door. Document access decides what you can work on.</p>
        </div>
        <Link href="/" className="access-back">
          Back to Canvas home
        </Link>
      </aside>
      <div className="access-main">
        <header className="access-topbar">
          <span>
            <ShieldCheck size={17} /> Identity & permissions
          </span>
          <div>
            {identity && (
              <>
                <span className="access-avatar">{identity.displayName.slice(0, 1)}</span>
                <span>{identity.displayName}</span>
                <button
                  disabled={busy}
                  aria-label="Sign out"
                  onClick={() => void mutate(() => authService.logout(), 'Signed out.', true)}
                >
                  <LogOut size={17} />
                </button>
              </>
            )}
          </div>
        </header>
        <main className="access-content">
          <div className="access-heading">
            <div>
              <p className="access-eyebrow">VPINSIGHTS / ACCESS</p>
              <h1>{TABS.find((item) => item.id === tab)?.label}</h1>
              <p>
                {tab === 'services'
                  ? 'Manage who can enter each app, then let the app manage its own work.'
                  : tab === 'documents'
                    ? 'Keep documents private. Share only what each person needs.'
                    : tab === 'activity'
                      ? 'Review changes to service and document permissions.'
                      : tab === 'sessions'
                        ? 'Manage one sign-in across your linked apps and devices.'
                        : 'Set up shared sign-in, then delegate access one app at a time.'}
              </p>
            </div>
            <span className="access-mode">
              <KeyRound size={16} />
              {config?.mode === 'entra' ? 'Microsoft Entra ID' : 'Local demo'}
            </span>
          </div>
          {config?.mode === 'demo' && (
            <p className="access-demo">
              <strong>Local learning mode.</strong> Demo identities are simulated. Microsoft SSO
              becomes active after you complete Microsoft setup.
            </p>
          )}
          {(error || params.get('authError')) && (
            <div className="access-alert" role="alert">
              {error ??
                'Microsoft sign-in did not complete. Check the configuration and try again.'}
            </div>
          )}
          {notice && (
            <p className="access-notice" role="status">
              {notice}
            </p>
          )}
          {loading ? (
            <section className="access-panel">Connecting to the access service…</section>
          ) : !identity ? (
            <>
              <section className="access-login access-panel">
                <div className="access-login-icon">
                  <ShieldCheck size={36} />
                </div>
                <h2>Your workspace starts with one sign-in</h2>
                <p>
                  Use your organization’s Microsoft account. An administrator then grants access to
                  the services you need.
                </p>
                {config?.mode === 'entra' ? (
                  <button className="access-primary" onClick={() => authService.login(returnTo)}>
                    <span className="access-microsoft" aria-hidden>
                      ▦
                    </span>{' '}
                    Sign in with Microsoft
                  </button>
                ) : (
                  <div className="access-demo-buttons">
                    {[
                      ['demo.admin', 'Try as administrator'],
                      ['an.analyst', 'Try as analyst'],
                      ['vy.viewer', 'Try as viewer'],
                    ].map(([id, label]) => (
                      <button
                        key={id}
                        disabled={busy}
                        className={id === 'demo.admin' ? 'access-primary' : ''}
                        onClick={() =>
                          void mutate(
                            () => authService.demoLogin(id),
                            'Demo identity selected.',
                            true,
                          )
                        }
                      >
                        {label}
                      </button>
                    ))}
                  </div>
                )}
              </section>
              {tab === 'setup' && <SetupGuide />}
            </>
          ) : (
            <>
              <section className="access-flow" aria-label="Permission layers">
                <div>
                  <KeyRound size={21} />
                  <strong>Microsoft identity</strong>
                  <span>Who is signing in?</span>
                </div>
                <b aria-hidden>›</b>
                <div>
                  <Boxes size={21} />
                  <strong>Service access</strong>
                  <span>Which app can they enter?</span>
                </div>
                <b aria-hidden>›</b>
                <div>
                  <FileText size={21} />
                  <strong>Document permissions</strong>
                  <span>What can they view or edit?</span>
                </div>
              </section>
              {(tab === 'services' || tab === 'documents') && (
                <>
                  <div className="access-section-heading">
                    <h2>Your services</h2>
                    <span>
                      {identity.platformAdmin ? 'Platform administrator' : 'Assigned services'}
                    </span>
                  </div>
                  {!services?.items.length ? (
                    <section className="access-panel">
                      <h3>No services assigned yet</h3>
                      <p>
                        You are signed in. Share your user ID with an administrator to request
                        service access.
                      </p>
                      <code>{identity.userId}</code>
                    </section>
                  ) : (
                    <div className="access-service-grid">
                      {services.items.map((item) => (
                        <section
                          key={item.serviceId}
                          className={`access-service-card ${item.serviceId === selectedId ? 'is-selected' : ''}`}
                        >
                          <div className="access-service-card-top">
                            <span className="access-service-icon">
                              <Boxes size={23} />
                            </span>
                            <span className={`access-badge ${!item.enabled ? 'is-disabled' : ''}`}>
                              {item.enabled ? 'Enabled' : 'Disabled'}
                            </span>
                          </div>
                          <h3>{item.name}</h3>
                          <p>{roleLabel(item.role)}</p>
                          <div className="access-card-actions">
                            <button
                              aria-pressed={item.serviceId === selectedId}
                              onClick={() => navigate({ service: item.serviceId, document: '' })}
                            >
                              {tab === 'documents'
                                ? 'View documents'
                                : item.canManage
                                  ? 'Manage access'
                                  : 'View access'}
                            </button>
                            {item.role && item.enabled && <a href={item.launchUrl}>Open app</a>}
                          </div>
                        </section>
                      ))}
                    </div>
                  )}
                  {services && (
                    <Pager
                      page={services}
                      busy={busy}
                      onPage={(offset) => {
                        setBusy(true);
                        accessService
                          .services(offset)
                          .then(setServices)
                          .catch((err: unknown) => setError(messageOf(err)))
                          .finally(() => setBusy(false));
                      }}
                    />
                  )}
                </>
              )}
              {tab === 'services' && service && (
                <section className="access-panel">
                  <div className="access-section-heading">
                    <div>
                      <h2>{service.name} · members</h2>
                      <p>
                        Viewer reads shared work. Analyst creates and edits permitted work. Service
                        administrator manages this app.
                      </p>
                    </div>
                    {identity.platformAdmin && (
                      <button
                        disabled={busy}
                        onClick={() =>
                          setConfirm({
                            label: `${service.enabled ? 'Disable' : 'Enable'} ${service.name}?`,
                            run: () =>
                              accessService.putService(service.serviceId, {
                                name: service.name,
                                launchUrl: service.launchUrl,
                                enabled: !service.enabled,
                              }),
                          })
                        }
                      >
                        {service.enabled ? 'Disable service' : 'Enable service'}
                      </button>
                    )}
                  </div>
                  {!service.canManage ? (
                    <p>
                      Your role is <strong>{roleLabel(service.role)}</strong>. Ask this service’s
                      administrator to change access.
                    </p>
                  ) : (
                    <>
                      <form className="access-form" onSubmit={(event) => void putMember(event)}>
                        <label>
                          User Object ID / demo user ID
                          <input
                            required
                            name="memberUserId"
                            autoComplete="off"
                            spellCheck={false}
                            value={targetUser}
                            onChange={(event) => setTargetUser(event.target.value)}
                            placeholder="User signs in once, then paste their ID"
                            maxLength={60}
                          />
                        </label>
                        <label>
                          Service role
                          <select
                            name="serviceRole"
                            value={targetRole}
                            onChange={(event) => setTargetRole(event.target.value as ServiceRole)}
                          >
                            {ROLES.map((item) => (
                              <option key={item.value} value={item.value}>
                                {item.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <button className="access-primary" disabled={busy}>
                          {busy ? 'Saving…' : 'Save service access'}
                        </button>
                      </form>
                      {identity.platformAdmin && !service.role && (
                        <p>
                          You manage the registry. To use this app, grant your own ID a service
                          role: <code>{identity.userId}</code>
                        </p>
                      )}
                      <div className="access-table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>Person</th>
                              <th>Role</th>
                              <th>Action</th>
                            </tr>
                          </thead>
                          <tbody>
                            {members?.items.map((member) => (
                              <tr key={member.userId}>
                                <td>
                                  <strong>{member.displayName}</strong>
                                  <code>{member.userId}</code>
                                </td>
                                <td>{roleLabel(member.role)}</td>
                                <td>
                                  <button
                                    onClick={() => {
                                      setTargetUser(member.userId);
                                      setTargetRole(member.role);
                                    }}
                                  >
                                    Edit role
                                  </button>
                                  <button
                                    onClick={() =>
                                      setConfirm({
                                        label: `Remove ${member.displayName} from ${service.name}? Their document shares in this service will also be removed.`,
                                        run: () =>
                                          accessService.removeMember(selectedId, member.userId),
                                      })
                                    }
                                  >
                                    Remove
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      {members?.items.length === 0 && (
                        <p>No members yet. Add the first service administrator above.</p>
                      )}
                      {members && (
                        <Pager
                          page={members}
                          busy={busy}
                          onPage={(offset) => {
                            setBusy(true);
                            accessService
                              .members(selectedId, offset)
                              .then(setMembers)
                              .catch((err: unknown) => setError(messageOf(err)))
                              .finally(() => setBusy(false));
                          }}
                        />
                      )}
                    </>
                  )}
                </section>
              )}
              {tab === 'services' && identity.platformAdmin && (
                <section className="access-panel">
                  <h2>Register another service</h2>
                  <p>
                    Registering a link adds it to this directory. Its app backend must integrate
                    permission checks before access is enforced there.
                  </p>
                  <form
                    ref={registerForm}
                    className="access-form access-register"
                    onSubmit={(event) => void registerService(event)}
                  >
                    <label>
                      Service ID
                      <input
                        name="serviceId"
                        autoComplete="off"
                        required
                        pattern="[a-z]([a-z0-9_]|-){0,39}"
                        maxLength={40}
                        placeholder="hrm"
                        aria-invalid={Boolean(validationErrors.service_id)}
                        aria-describedby={
                          validationErrors.service_id ? 'service-id-error' : undefined
                        }
                      />
                      {validationErrors.service_id && (
                        <span id="service-id-error" role="alert">
                          {validationErrors.service_id}
                        </span>
                      )}
                    </label>
                    <label>
                      Service name
                      <input
                        name="name"
                        autoComplete="off"
                        required
                        maxLength={120}
                        placeholder="Human Resources"
                        aria-invalid={Boolean(validationErrors.name)}
                        aria-describedby={validationErrors.name ? 'service-name-error' : undefined}
                      />
                      {validationErrors.name && (
                        <span id="service-name-error" role="alert">
                          {validationErrors.name}
                        </span>
                      )}
                    </label>
                    <label>
                      App address
                      <input
                        name="launchUrl"
                        autoComplete="url"
                        required
                        maxLength={500}
                        placeholder="http://localhost:3410"
                        aria-invalid={Boolean(validationErrors.launchUrl)}
                        aria-describedby={
                          validationErrors.launchUrl
                            ? 'service-address-error'
                            : 'service-address-help'
                        }
                      />
                      {validationErrors.launchUrl && (
                        <span id="service-address-error" role="alert">
                          {validationErrors.launchUrl}
                        </span>
                      )}
                    </label>
                    <button disabled={busy} className="access-primary">
                      {busy ? 'Saving…' : 'Register service'}
                    </button>
                  </form>
                  <p id="service-address-help">
                    Use /path or an HTTPS address. Localhost addresses also work in development; the
                    linked app must be running separately.
                  </p>
                </section>
              )}
              {tab === 'documents' && service && (
                <section className="access-panel">
                  <h2>{service.name} · documents</h2>
                  {!service.supportsDocuments ? (
                    <p>
                      This app manages its own documents.{' '}
                      <a href={service.launchUrl}>Open the app</a> to manage its document
                      permissions.
                    </p>
                  ) : !service.role ? (
                    <p>Ask an administrator for a service role before opening documents.</p>
                  ) : (
                    <>
                      <p>
                        Only documents you own, manage, or have been given access to appear here.
                      </p>
                      {documents?.items.length === 0 && (
                        <p>
                          No documents yet.{' '}
                          <Link href={service.launchUrl}>Create a canvas in this app</Link>, save
                          it, then return here to share it.
                        </p>
                      )}
                      <div className="access-document-list">
                        {documents?.items.map((canvas) => (
                          <button
                            key={canvas.canvasId}
                            aria-pressed={documentId === canvas.canvasId}
                            onClick={() => navigate({ document: canvas.canvasId })}
                          >
                            <FileText size={19} />
                            <span>
                              <strong>{canvas.title}</strong>
                              <small>
                                {canvas.widgetCount} widgets · Updated{' '}
                                {new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(
                                  new Date(canvas.updatedAt),
                                )}
                              </small>
                            </span>
                            <span>Open permissions</span>
                          </button>
                        ))}
                      </div>
                      {documents && (
                        <Pager
                          page={documents}
                          busy={busy}
                          onPage={(offset) => {
                            setBusy(true);
                            canvasesService
                              .list(20, offset)
                              .then(setDocuments)
                              .catch((err: unknown) => setError(messageOf(err)))
                              .finally(() => setBusy(false));
                          }}
                        />
                      )}
                      {document && (
                        <div className="access-sharing">
                          <div className="access-section-heading">
                            <div>
                              <h3>{document.title}</h3>
                              <p>
                                {document.canShare
                                  ? 'You can manage sharing for this document.'
                                  : document.canEdit
                                    ? 'You have editing access.'
                                    : 'You have viewing access.'}
                              </p>
                            </div>
                            <Link
                              href={`/canvas?app=${encodeURIComponent(selectedId)}&canvas=${encodeURIComponent(documentId)}`}
                            >
                              Open canvas
                            </Link>
                          </div>
                          {document.canShare && (
                            <>
                              <form
                                className="access-form"
                                onSubmit={(event) => void putGrant(event)}
                              >
                                <label>
                                  User ID
                                  <input
                                    name="documentUserId"
                                    required
                                    autoComplete="off"
                                    spellCheck={false}
                                    maxLength={60}
                                    value={targetUser}
                                    onChange={(event) => setTargetUser(event.target.value)}
                                    placeholder="Must already have service access"
                                  />
                                </label>
                                <label>
                                  Document permission
                                  <select
                                    name="permission"
                                    value={permission}
                                    onChange={(event) =>
                                      setPermission(
                                        event.target.value as DocumentGrant['permission'],
                                      )
                                    }
                                  >
                                    <option value="viewer">Can view</option>
                                    <option value="editor">Can edit</option>
                                  </select>
                                </label>
                                <button disabled={busy} className="access-primary">
                                  {busy ? 'Saving…' : 'Share document'}
                                </button>
                              </form>
                              <p>
                                Owners and this app’s service administrators always manage the
                                document. Sharing cannot give a service viewer editing rights.
                              </p>
                              {!grants?.items.length && (
                                <p className="access-empty">
                                  Private document · no additional shares
                                </p>
                              )}
                              {grants?.items.map((grant) => (
                                <div className="access-grant" key={grant.userId}>
                                  <code>{grant.userId}</code>
                                  <span>
                                    {grant.permission === 'viewer' ? 'Can view' : 'Can edit'}
                                  </span>
                                  <button
                                    onClick={() => {
                                      setTargetUser(grant.userId);
                                      setPermission(grant.permission);
                                    }}
                                  >
                                    Edit permission
                                  </button>
                                  <button
                                    onClick={() =>
                                      setConfirm({
                                        label: `Remove document access for ${grant.userId}?`,
                                        run: () =>
                                          accessService.removeGrant(documentId, grant.userId),
                                      })
                                    }
                                  >
                                    Remove
                                  </button>
                                </div>
                              ))}
                              {grants && (
                                <Pager
                                  page={grants}
                                  busy={busy}
                                  onPage={(offset) => {
                                    setBusy(true);
                                    accessService
                                      .grants(documentId, offset)
                                      .then(setGrants)
                                      .catch((err: unknown) => setError(messageOf(err)))
                                      .finally(() => setBusy(false));
                                  }}
                                />
                              )}
                            </>
                          )}
                        </div>
                      )}
                    </>
                  )}
                </section>
              )}
              {tab === 'activity' && (
                <section className="access-panel">
                  <h2>Permission history</h2>
                  {!identity.platformAdmin ? (
                    <p>Platform administrator access is required to review the shared audit log.</p>
                  ) : (
                    <>
                      <div className="access-table-wrap">
                        <table>
                          <thead>
                            <tr>
                              <th>When</th>
                              <th>Change</th>
                              <th>Resource / actor</th>
                            </tr>
                          </thead>
                          <tbody>
                            {audit?.items.map((item) => (
                              <tr key={item.id}>
                                <td>
                                  {new Intl.DateTimeFormat(undefined, {
                                    dateStyle: 'short',
                                    timeStyle: 'short',
                                  }).format(new Date(item.createdAt))}
                                </td>
                                <td>
                                  {item.action}
                                  <small>{item.value}</small>
                                </td>
                                <td>
                                  <code>{item.resource}</code>
                                  <small>{item.actorId}</small>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                      {audit && (
                        <Pager
                          page={audit}
                          busy={busy}
                          onPage={(offset) => {
                            setBusy(true);
                            accessService
                              .audit(offset)
                              .then(setAudit)
                              .catch((err: unknown) => setError(messageOf(err)))
                              .finally(() => setBusy(false));
                          }}
                        />
                      )}
                    </>
                  )}
                </section>
              )}
              {returnTo && (
                <section className="access-panel">
                  <h2>Continue to your app</h2>
                  <a href={apiUrl(returnTo)}>Continue to linked app</a>
                </section>
              )}
              {tab === 'sessions' && <SessionsPanel />}
              {tab === 'setup' && <SetupGuide />}
              <footer className="access-footer">
                <Users size={16} />
                <span>
                  Your user ID: <code>{identity.userId}</code>
                </span>
                {config?.mode === 'demo' && (
                  <button
                    disabled={busy}
                    onClick={() =>
                      void mutate(() => authService.logout(), 'Choose another demo identity.', true)
                    }
                  >
                    Switch demo identity
                  </button>
                )}
              </footer>
            </>
          )}
        </main>
      </div>
      {confirm && (
        <ConfirmAccessChange
          label={confirm.label}
          busy={busy}
          onCancel={() => setConfirm(null)}
          onConfirm={() => void mutate(confirm.run, 'Access updated.')}
        />
      )}
    </div>
  );
}
