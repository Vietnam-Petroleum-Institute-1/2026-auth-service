import { beforeEach, describe, expect, it } from 'vitest';

import { AgentRunResponse, CanvasResponse, WidgetSpec } from '../types/api.types';

import { newWidgetId, selectConversation, selectDocument, useCanvasStore } from './canvas.store';

const widget = (id: string, overrides: Partial<WidgetSpec> = {}): WidgetSpec =>
  ({
    widgetId: id,
    componentType: 'bar',
    title: 'Chart',
    datasetRef: 'qr_1',
    layout: { x: 10, y: 20, w: 400, h: 300 },
    queryPlan: { requestId: 'r', appId: 'operations' },
    sourceInfo: { appId: 'operations', datasetId: 'production' },
    ...overrides,
  }) as WidgetSpec;

const run = (overrides: Partial<AgentRunResponse>): AgentRunResponse =>
  ({
    widgetsCreated: [],
    widgetsUpdated: [],
    results: {},
    queries: [],
    ...overrides,
  }) as AgentRunResponse;

describe('canvas store', () => {
  beforeEach(() => useCanvasStore.getState().resetCanvas());

  it('generates widget ids accepted by the backend schema', () => {
    for (let i = 0; i < 50; i += 1) expect(newWidgetId()).toMatch(/^w_[a-z0-9]{6,32}$/);
  });

  it('adds created widgets, replaces updated ones and stores results by query run', () => {
    const store = useCanvasStore.getState();
    store.applyRun(
      run({
        widgetsCreated: [widget('w_aaaaaa')],
        results: { qr_1: { rowCount: 12 } as never },
        queries: [{ reusedResult: false, queryPlan: { requestId: 'first' } } as never],
      }),
    );
    store.applyRun(run({ widgetsUpdated: [widget('w_aaaaaa', { componentType: 'line' })] }));
    const state = useCanvasStore.getState();
    expect(state.order).toEqual(['w_aaaaaa']);
    expect(state.widgets.w_aaaaaa.componentType).toBe('line');
    expect(state.results.qr_1.rowCount).toBe(12);
    expect(state.lastQueryPlan?.requestId).toBe('first');
    expect(state.saveState).toBe('dirty');
  });

  it('builds the planner context with row counts and the selected widget', () => {
    const store = useCanvasStore.getState();
    store.applyRun(run({ widgetsCreated: [widget('w_aaaaaa')], results: { qr_1: { rowCount: 7 } as never } }));
    const context = selectConversation(useCanvasStore.getState(), 'w_aaaaaa', { x: 5, y: 6 });
    expect(context.rowCounts).toEqual({ w_aaaaaa: 7 });
    expect(context.selectedWidgetId).toBe('w_aaaaaa');
    expect(context.anchor).toEqual({ x: 5, y: 6 });
  });

  it('duplicates with a new id and offset, and removes widgets', () => {
    const store = useCanvasStore.getState();
    store.applyRun(run({ widgetsCreated: [widget('w_aaaaaa')] }));
    store.duplicateWidget('w_aaaaaa');
    const copyId = useCanvasStore.getState().order[1];
    expect(useCanvasStore.getState().widgets[copyId].layout).toMatchObject({ x: 50, y: 60 });
    store.removeWidget('w_aaaaaa');
    expect(useCanvasStore.getState().order).toEqual([copyId]);
  });

  it('loads a saved canvas with data widgets marked stale until their plans re-run', () => {
    const canvas = {
      canvasId: 'c1',
      title: 'Saved',
      version: 3,
      document: {
        schemaVersion: 1,
        viewport: { x: 1, y: 2, zoom: 0.5 },
        widgets: [widget('w_aaaaaa'), widget('w_bbbbbb', { componentType: 'insight' })],
      },
    } as CanvasResponse;
    useCanvasStore.getState().loadCanvas(canvas);
    const state = useCanvasStore.getState();
    expect(state.widgetState.w_aaaaaa.state).toBe('stale');
    expect(state.widgetState.w_bbbbbb.state).toBe('ready');
    expect(selectDocument(state).viewport.zoom).toBe(0.5);
    expect(state.saveState).toBe('saved');
  });
});
