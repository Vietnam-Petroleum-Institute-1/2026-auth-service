import { create } from 'zustand';

import {
  AgentRunResponse,
  AppContext,
  CanvasDocument,
  CanvasResponse,
  ConversationContext,
  QueryExecution,
  QueryPlan,
  QueryResult,
  WidgetLayout,
  WidgetSpec,
} from '../types/api.types';
import { Theme } from '../utils/host-bridge-protocol';

export type WidgetState = 'ready' | 'loading' | 'error' | 'stale';
export type SaveState = 'clean' | 'dirty' | 'saving' | 'saved' | 'error';

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  tone?: 'ok' | 'clarify' | 'error';
  assumptions?: string[];
  notes?: string[];
  choices?: string[];
  targetTitle?: string;
  durationMs?: number;
}

interface CanvasStore {
  session: AppContext | null;
  appName: string;
  canvasId: string | null;
  canEditDocument: boolean;
  title: string;
  version: number | null;
  saveState: SaveState;
  widgets: Record<string, WidgetSpec>;
  order: string[];
  results: Record<string, QueryResult>;
  widgetState: Record<string, { state: WidgetState; error?: string }>;
  selectedId: string | null;
  lastQueryPlan: QueryPlan | null;
  messages: ChatMessage[];
  runs: AgentRunResponse[];
  theme: Theme;
  viewport: CanvasDocument['viewport'];

  setSession: (session: AppContext, appName: string) => void;
  applyRun: (run: AgentRunResponse) => void;
  applyExecution: (widgetId: string, execution: QueryExecution) => void;
  setWidgetState: (widgetId: string, state: WidgetState, error?: string) => void;
  updateLayout: (widgetId: string, layout: Partial<WidgetLayout>) => void;
  removeWidget: (widgetId: string) => void;
  duplicateWidget: (widgetId: string) => void;
  select: (widgetId: string | null) => void;
  addMessage: (message: Omit<ChatMessage, 'id'>) => void;
  setTitle: (title: string) => void;
  setTheme: (theme: Theme) => void;
  setViewport: (viewport: CanvasDocument['viewport']) => void;
  loadCanvas: (canvas: CanvasResponse) => void;
  markSaved: (canvas: CanvasResponse) => void;
  setSaveState: (state: SaveState) => void;
  resetCanvas: () => void;
  clearSession: () => void;
}

let messageSeq = 0;

export function newWidgetId(): string {
  const random = Math.random().toString(36).slice(2, 10).padEnd(8, '0');
  return `w_${Date.now().toString(36)}${random}`.slice(0, 26);
}

const EMPTY_CANVAS = {
  canvasId: null,
  canEditDocument: true,
  title: 'Untitled canvas',
  version: null,
  saveState: 'clean' as SaveState,
  widgets: {},
  order: [],
  results: {},
  widgetState: {},
  selectedId: null,
  lastQueryPlan: null,
  messages: [],
  runs: [],
  viewport: { x: 0, y: 0, zoom: 1 },
};

export const useCanvasStore = create<CanvasStore>((set) => ({
  session: null,
  appName: '',
  theme: 'paper',
  ...EMPTY_CANVAS,

  setSession: (session, appName) => set({ session, appName }),

  applyRun: (run) =>
    set((s) => {
      const widgets = { ...s.widgets };
      const widgetState = { ...s.widgetState };
      for (const w of [...run.widgetsUpdated, ...run.widgetsCreated]) {
        widgets[w.widgetId] = w;
        widgetState[w.widgetId] = { state: 'ready' };
      }
      const created = run.widgetsCreated.map((w) => w.widgetId);
      const executed = run.queries.filter((q) => !q.reusedResult);
      const changed = created.length + run.widgetsUpdated.length > 0;
      return {
        widgets,
        widgetState,
        order: [...s.order, ...created.filter((id) => !s.order.includes(id))],
        results: { ...s.results, ...run.results },
        lastQueryPlan: executed.length ? executed[executed.length - 1].queryPlan : s.lastQueryPlan,
        runs: [run, ...s.runs].slice(0, 20),
        selectedId: created[0] ?? s.selectedId,
        saveState: changed ? 'dirty' : s.saveState,
      };
    }),

  applyExecution: (widgetId, execution) =>
    set((s) => {
      const widget = s.widgets[widgetId];
      if (!widget) return {};
      return {
        widgets: {
          ...s.widgets,
          [widgetId]: {
            ...widget,
            datasetRef: execution.result.queryRunId,
            sourceInfo: {
              ...widget.sourceInfo,
              queryRunId: execution.result.queryRunId,
              sqlFingerprint: execution.compiled.fingerprint,
              generatedAt: new Date().toISOString(),
            },
          },
        },
        results: { ...s.results, [execution.result.queryRunId]: execution.result },
        widgetState: { ...s.widgetState, [widgetId]: { state: 'ready' } },
      };
    }),

  setWidgetState: (widgetId, state, error) =>
    set((s) => ({ widgetState: { ...s.widgetState, [widgetId]: { state, error } } })),

  updateLayout: (widgetId, layout) =>
    set((s) => {
      const widget = s.widgets[widgetId];
      if (!widget) return {};
      return {
        widgets: {
          ...s.widgets,
          [widgetId]: { ...widget, layout: { ...widget.layout, ...layout } },
        },
        saveState: 'dirty',
      };
    }),

  removeWidget: (widgetId) =>
    set((s) => {
      const widgets = { ...s.widgets };
      delete widgets[widgetId];
      return {
        widgets,
        order: s.order.filter((id) => id !== widgetId),
        selectedId: s.selectedId === widgetId ? null : s.selectedId,
        saveState: 'dirty',
      };
    }),

  duplicateWidget: (widgetId) =>
    set((s) => {
      const source = s.widgets[widgetId];
      if (!source) return {};
      const id = newWidgetId();
      const copy: WidgetSpec = {
        ...source,
        widgetId: id,
        title: `${source.title} (copy)`,
        layout: { ...source.layout, x: source.layout.x + 40, y: source.layout.y + 40 },
      };
      return {
        widgets: { ...s.widgets, [id]: copy },
        order: [...s.order, id],
        widgetState: { ...s.widgetState, [id]: s.widgetState[widgetId] ?? { state: 'ready' } },
        selectedId: id,
        saveState: 'dirty',
      };
    }),

  select: (widgetId) => set({ selectedId: widgetId }),

  addMessage: (message) =>
    set((s) => ({ messages: [...s.messages, { ...message, id: `m${++messageSeq}` }] })),

  setTitle: (title) => set({ title, saveState: 'dirty' }),
  setTheme: (theme) => set({ theme }),
  setViewport: (viewport) => set({ viewport }),

  loadCanvas: (canvas) =>
    set(() => {
      const widgets: Record<string, WidgetSpec> = {};
      const widgetState: CanvasStore['widgetState'] = {};
      for (const w of canvas.document.widgets) {
        widgets[w.widgetId] = w;
        // Results are never persisted: every data widget starts stale until its plan re-runs.
        widgetState[w.widgetId] = {
          state: w.queryPlan && w.componentType !== 'insight' ? 'stale' : 'ready',
        };
      }
      return {
        ...EMPTY_CANVAS,
        canvasId: canvas.canvasId,
        canEditDocument: canvas.canEdit ?? false,
        title: canvas.title,
        version: canvas.version,
        saveState: 'saved',
        widgets,
        widgetState,
        order: canvas.document.widgets.map((w) => w.widgetId),
        viewport: canvas.document.viewport,
      };
    }),

  markSaved: (canvas) =>
    set({
      canvasId: canvas.canvasId,
      version: canvas.version,
      title: canvas.title,
      saveState: 'saved',
      canEditDocument: canvas.canEdit ?? false,
    }),

  setSaveState: (saveState) => set({ saveState }),

  resetCanvas: () => set({ ...EMPTY_CANVAS }),
  clearSession: () => set({ ...EMPTY_CANVAS, session: null, appName: '' }),
}));

export function selectDocument(
  s: Pick<CanvasStore, 'order' | 'widgets' | 'viewport'>,
): CanvasDocument {
  return { schemaVersion: 1, viewport: s.viewport, widgets: s.order.map((id) => s.widgets[id]) };
}

export function selectConversation(
  s: Pick<CanvasStore, 'order' | 'widgets' | 'results' | 'lastQueryPlan'>,
  selectedId: string | null,
  anchor: { x: number; y: number } | null,
): ConversationContext {
  const widgets = s.order.map((id) => s.widgets[id]);
  const rowCounts: Record<string, number> = {};
  for (const w of widgets) {
    const result = w.datasetRef ? s.results[w.datasetRef] : undefined;
    if (result) rowCounts[w.widgetId] = result.rowCount;
  }
  return {
    selectedWidgetId: selectedId,
    widgets,
    rowCounts,
    lastQueryPlan: s.lastQueryPlan,
    anchor,
  };
}
