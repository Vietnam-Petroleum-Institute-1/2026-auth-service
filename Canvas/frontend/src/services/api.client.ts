// The ONE place that reads the API base URL and attaches the context token. Every other file
// calls a service in this folder, never fetch directly from a component.
const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? 'http://localhost:8000';

export function apiUrl(path: string): string {
  return `${API_BASE_URL}${path}`;
}

let accessToken: string | null = null;
let tokenRefresher: (() => Promise<string>) | null = null;
let sessionGeneration = 0;

export function resetAuthentication(): void {
  sessionGeneration += 1;
  accessToken = null;
  tokenRefresher = null;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
}

/** Called once by the session bootstrap so a 401 (expired 15-min token) can recover silently. */
export function setTokenRefresher(refresher: (() => Promise<string>) | null): void {
  tokenRefresher = refresher;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public code: string | null = null,
    public choices: string[] = [],
    public fieldErrors: Record<string, string> = {},
  ) {
    super(message);
  }
}

interface ProblemDetails {
  detail?: string;
  code?: string;
  issues?: { choices?: string[] }[];
  errors?: { loc: string; msg: string }[];
}

async function toApiError(res: Response, path: string): Promise<ApiError> {
  let problem: ProblemDetails = {};
  try {
    problem = (await res.json()) as ProblemDetails;
  } catch {
    // Non-JSON error bodies (proxy/HTML) fall back to the generic message below.
  }
  const choices = (problem.issues ?? []).flatMap((issue) => issue.choices ?? []);
  const fieldErrors = Object.fromEntries(
    (problem.errors ?? []).map((issue) => [
      issue.loc.split('.').at(-1) ?? issue.loc,
      issue.msg.replace(/^Value error, /, ''),
    ]),
  );
  return new ApiError(
    res.status,
    Object.values(fieldErrors).join(' ') ||
      problem.detail ||
      `Request to ${path} failed (${res.status}).`,
    problem.code ?? null,
    choices,
    fieldErrors,
  );
}

async function send(path: string, init: RequestInit | undefined): Promise<Response> {
  return fetch(`${API_BASE_URL}${path}`, {
    ...init,
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
      ...init?.headers,
    },
  });
}

export async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const generation = sessionGeneration;
  let res = await send(path, init);
  if (generation !== sessionGeneration)
    throw new ApiError(401, 'Your session changed. Sign in again.', 'SESSION_CHANGED');
  if (res.status === 401 && tokenRefresher && !path.startsWith('/api/v1/auth/')) {
    const refreshed = await tokenRefresher();
    if (generation !== sessionGeneration)
      throw new ApiError(401, 'Your session changed. Sign in again.', 'SESSION_CHANGED');
    accessToken = refreshed;
    res = await send(path, init);
  }
  if (generation !== sessionGeneration)
    throw new ApiError(401, 'Your session changed. Sign in again.', 'SESSION_CHANGED');
  if (!res.ok) {
    throw await toApiError(res, path);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  const result = (await res.json()) as T;
  if (generation !== sessionGeneration)
    throw new ApiError(401, 'Your session changed. Sign in again.', 'SESSION_CHANGED');
  return result;
}
