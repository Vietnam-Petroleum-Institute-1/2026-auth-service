// Allow-listed postMessage contract between a host application and the embedded Canvas.
// Anything that does not match this shape, version and type list is ignored.

export const BRIDGE_SOURCE = 'ai-analytics-canvas';
export const BRIDGE_VERSION = 1;

export type Theme = 'paper' | 'blueprint';

export type HostToCanvasMessage =
  | { type: 'host:ready'; payload: { hostName: string; theme?: Theme } }
  | { type: 'host:theme'; payload: { theme: Theme } }
  | { type: 'host:resize-request'; payload: Record<string, never> };

export type CanvasToHostMessage =
  | { type: 'canvas:ready'; payload: { appId: string; canvasId: string | null } }
  | { type: 'canvas:resize'; payload: { width: number; height: number } }
  | { type: 'canvas:saved'; payload: { canvasId: string; version: number } }
  | { type: 'canvas:error'; payload: { code: string; message: string } }
  | { type: 'canvas:navigate'; payload: { to: 'close' } };

type Envelope<M> = M & { source: typeof BRIDGE_SOURCE; version: typeof BRIDGE_VERSION };

const HOST_TYPES = new Set(['host:ready', 'host:theme', 'host:resize-request']);
const CANVAS_TYPES = new Set([
  'canvas:ready',
  'canvas:resize',
  'canvas:saved',
  'canvas:error',
  'canvas:navigate',
]);
const THEMES = new Set<Theme>(['paper', 'blueprint']);

export function envelope<M extends { type: string }>(message: M): Envelope<M> {
  return { ...message, source: BRIDGE_SOURCE, version: BRIDGE_VERSION };
}

function isEnvelope(data: unknown): data is { source: string; version: number; type: string; payload: unknown } {
  if (typeof data !== 'object' || data === null) return false;
  const candidate = data as Record<string, unknown>;
  return (
    candidate.source === BRIDGE_SOURCE &&
    candidate.version === BRIDGE_VERSION &&
    typeof candidate.type === 'string' &&
    typeof candidate.payload === 'object' &&
    candidate.payload !== null
  );
}

export function parseHostMessage(data: unknown): HostToCanvasMessage | null {
  if (!isEnvelope(data) || !HOST_TYPES.has(data.type)) return null;
  const payload = data.payload as Record<string, unknown>;
  if ('theme' in payload && payload.theme !== undefined && !THEMES.has(payload.theme as Theme)) {
    return null;
  }
  if (data.type === 'host:theme' && !THEMES.has(payload.theme as Theme)) return null;
  return { type: data.type, payload } as HostToCanvasMessage;
}

export function parseCanvasMessage(data: unknown): CanvasToHostMessage | null {
  if (!isEnvelope(data) || !CANVAS_TYPES.has(data.type)) return null;
  return { type: data.type, payload: data.payload } as CanvasToHostMessage;
}

export function allowedOrigins(): string[] {
  const configured = process.env.NEXT_PUBLIC_ALLOWED_HOST_ORIGINS ?? 'http://localhost:3000';
  return configured
    .split(',')
    .map((o) => o.trim())
    .filter(Boolean);
}
