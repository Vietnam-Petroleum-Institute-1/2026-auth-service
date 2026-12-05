'use client';

import { ReactFlowProvider, useReactFlow } from '@xyflow/react';
import { useRouter, useSearchParams } from 'next/navigation';
import { useCallback, useMemo, useState } from 'react';

import { useAgent } from '@/hooks/useAgent';
import { useCanvasPersistence } from '@/hooks/useCanvasPersistence';
import { useCanvasSession } from '@/hooks/useCanvasSession';
import { useHostBridge } from '@/hooks/useHostBridge';
import { useWidgetData } from '@/hooks/useWidgetData';
import { useCanvasStore } from '@/store/canvas.store';
import { ChartType, CanvasResponse, ComponentType } from '@/types/api.types';

import { CanvasActions, CanvasActionsContext } from '../canvas-actions';
import { CanvasViewport, ContextMenuRequest } from '../CanvasViewport/CanvasViewport';
import { AskTarget, ConsolePanel } from '../ConsolePanel/ConsolePanel';
import { ContextMenu, MenuSection } from '../ContextMenu/ContextMenu';
import { OpenCanvasDialog } from '../OpenCanvasDialog/OpenCanvasDialog';
import { RunLog } from '../RunLog/RunLog';
import { TitleBlock } from '../TitleBlock/TitleBlock';

const TYPE_PHRASE: Partial<Record<ComponentType, string>> = {
  line: 'a line chart',
  area: 'an area chart',
  bar: 'a bar chart',
  stacked_bar: 'a stacked bar chart',
  horizontal_bar: 'a horizontal bar chart',
  combo: 'a combo chart',
  pie: 'a pie chart',
  donut: 'a donut chart',
  table: 'a table',
};
const CHANGEABLE: (ChartType | 'table')[] = [
  'line',
  'area',
  'bar',
  'stacked_bar',
  'horizontal_bar',
  'combo',
  'pie',
  'donut',
  'table',
];
const NO_TARGET: AskTarget = { widgetId: null, anchor: null };

export interface CanvasShellProps {
  appId: string;
  userId: string;
  canvasId: string | null;
  embedded: boolean;
}

function Shell({ appId, userId, canvasId, embedded }: CanvasShellProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const { fitView } = useReactFlow();
  const { status, error } = useCanvasSession({ appId, userId, canvasId });
  const { ask, isRunning } = useAgent();
  const { refreshWidget } = useWidgetData();
  const session = useCanvasStore((s) => s.session);
  const theme = useCanvasStore((s) => s.theme);
  const loadedCanvasId = useCanvasStore((s) => s.canvasId);
  const canEditDocument = useCanvasStore((s) => s.canEditDocument);
  const canEdit =
    session?.role === 'analyst' && (!canvasId || (canvasId === loadedCanvasId && canEditDocument));

  const [menu, setMenu] = useState<ContextMenuRequest | null>(null);
  const [target, setTarget] = useState<AskTarget>(NO_TARGET);
  const [draft, setDraft] = useState('');
  const [focusSignal, setFocusSignal] = useState(0);
  const [openDialog, setOpenDialog] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const { post } = useHostBridge(embedded, status === 'ready');

  const syncUrl = useCallback(
    (id: string | null) => {
      const params = new URLSearchParams(searchParams.toString());
      if (id) params.set('canvas', id);
      else params.delete('canvas');
      router.replace(`/canvas?${params.toString()}`);
    },
    [router, searchParams],
  );

  const onSaved = useCallback(
    (canvas: CanvasResponse) => {
      post({
        type: 'canvas:saved',
        payload: { canvasId: canvas.canvasId, version: canvas.version },
      });
      if (canvas.canvasId !== canvasId) syncUrl(canvas.canvasId);
    },
    [post, syncUrl, canvasId],
  );
  const { save } = useCanvasPersistence(onSaved);

  const focusConsole = useCallback((next: AskTarget, prefill?: string) => {
    setTarget(next);
    if (prefill !== undefined) setDraft(prefill);
    setFocusSignal((n) => n + 1);
  }, []);

  const send = useCallback(
    (prompt: string, override?: AskTarget) => {
      const aim = override ?? target;
      setTarget(NO_TARGET);
      void ask(prompt, { targetWidgetId: aim.widgetId, anchor: aim.anchor }).then((run) => {
        if (!run?.widgetsCreated.length) return;
        // Bring new widgets into view without zooming in past 100%.
        window.setTimeout(() => void fitView({ padding: 0.12, duration: 400, maxZoom: 1 }), 50);
      });
    },
    [ask, target, fitView],
  );

  const actions: CanvasActions = useMemo(
    () => ({
      canEdit,
      refresh: (id) => void refreshWidget(id),
      askAbout: (id) => focusConsole({ widgetId: id, anchor: null }),
      changeType: (id, type) =>
        send(`Change it to ${TYPE_PHRASE[type] ?? type}`, { widgetId: id, anchor: null }),
      explain: (id) => send('Explain this widget', { widgetId: id, anchor: null }),
      duplicate: (id) => useCanvasStore.getState().duplicateWidget(id),
      remove: (id) => useCanvasStore.getState().removeWidget(id),
    }),
    [canEdit, refreshWidget, focusConsole, send],
  );

  const onSave = async () => {
    const message = await save();
    setNotice(message);
    if (message) post({ type: 'canvas:error', payload: { code: 'SAVE_FAILED', message } });
  };

  const menuSections = (request: ContextMenuRequest): MenuSection[] => {
    if (request.kind === 'pane') {
      return [
        {
          items: [
            {
              key: 'ask',
              label: 'Ask AI here…',
              hint: 'places result here',
              disabled: !canEdit,
              onSelect: () => focusConsole({ widgetId: null, anchor: request.flow }),
            },
          ],
        },
        {
          heading: 'Add component',
          items: [
            {
              key: 'kpi',
              label: 'KPI card',
              disabled: !canEdit,
              onSelect: () =>
                focusConsole({ widgetId: null, anchor: request.flow }, 'Add a KPI showing '),
            },
            {
              key: 'chart',
              label: 'Chart',
              disabled: !canEdit,
              onSelect: () => focusConsole({ widgetId: null, anchor: request.flow }, 'Show '),
            },
            {
              key: 'table',
              label: 'Table',
              disabled: !canEdit,
              onSelect: () =>
                focusConsole({ widgetId: null, anchor: request.flow }, 'Add a table showing '),
            },
          ],
        },
        {
          heading: 'Sheet',
          items: [
            {
              key: 'fit',
              label: 'Fit all widgets',
              onSelect: () => void fitView({ padding: 0.15, duration: 300 }),
            },
            {
              key: 'theme',
              label: theme === 'paper' ? 'Switch to blueprint sheet' : 'Switch to paper sheet',
              onSelect: () =>
                useCanvasStore.getState().setTheme(theme === 'paper' ? 'blueprint' : 'paper'),
            },
          ],
        },
      ];
    }
    const id = request.widgetId!;
    const widget = useCanvasStore.getState().widgets[id];
    const isData = widget?.componentType !== 'insight';
    return [
      {
        items: [
          {
            key: 'ask',
            label: 'Ask about this widget…',
            disabled: !canEdit,
            onSelect: () => actions.askAbout(id),
          },
          {
            key: 'explain',
            label: 'Explain',
            disabled: !canEdit || !isData,
            onSelect: () => actions.explain(id),
          },
          {
            key: 'refresh',
            label: 'Refresh data',
            hint: 're-runs SQL',
            disabled: !isData,
            onSelect: () => actions.refresh(id),
          },
        ],
      },
      {
        heading: 'Change type',
        items: CHANGEABLE.filter((t) => t !== widget?.componentType).map((t) => ({
          key: t,
          label: t.replace('_', ' '),
          hint: 'no SQL re-run',
          disabled: !canEdit || !isData || widget?.componentType === 'kpi',
          onSelect: () => actions.changeType(id, t),
        })),
      },
      {
        items: [
          {
            key: 'dup',
            label: 'Duplicate',
            disabled: !canEdit,
            onSelect: () => actions.duplicate(id),
          },
          {
            key: 'del',
            label: 'Delete',
            danger: true,
            disabled: !canEdit,
            onSelect: () => actions.remove(id),
          },
        ],
      },
    ];
  };

  if (status === 'error') {
    return (
      <main className="grid h-screen place-items-center bg-paper p-6 text-center">
        <div>
          <p className="font-display text-2xl font-semibold text-alarm">Canvas could not start</p>
          <p className="mt-2 text-sm text-ink">{error}</p>
          <p className="mt-1 text-xs text-ink-muted">
            Check that the API is running on the configured URL, then reload.
          </p>
        </div>
      </main>
    );
  }

  return (
    <CanvasActionsContext.Provider value={actions}>
      <div
        data-theme={theme}
        className="flex h-screen flex-col bg-paper text-ink"
        data-ready={status === 'ready'}
      >
        <TitleBlock
          canEdit={canEdit}
          onSave={onSave}
          onOpen={() => setOpenDialog(true)}
          onNew={() => {
            useCanvasStore.getState().resetCanvas();
            syncUrl(null);
          }}
        />
        {notice && (
          <p role="alert" className="bg-alarm px-4 py-1 text-sm text-white">
            {notice}
          </p>
        )}
        <div className="flex min-h-0 flex-1">
          <main className="relative min-w-0 flex-1">
            {status === 'loading' && (
              <p className="absolute top-3 left-3 z-10 font-mono text-xs text-ink-muted">
                Connecting to the analytics service…
              </p>
            )}
            <CanvasViewport
              canEdit={canEdit}
              onContextMenu={setMenu}
              onPaneClick={() => {
                setMenu(null);
                useCanvasStore.getState().select(null);
              }}
            />
            <RunLog />
          </main>
          <ConsolePanel
            canAsk={canEdit && status === 'ready'}
            isRunning={isRunning}
            target={target}
            focusSignal={focusSignal}
            draft={draft}
            onDraftChange={setDraft}
            onClearTarget={() => setTarget(NO_TARGET)}
            onSend={(prompt) => send(prompt)}
          />
        </div>
        {menu && (
          <ContextMenu
            label={menu.kind === 'pane' ? 'Canvas menu' : 'Widget menu'}
            position={menu.screen}
            sections={menuSections(menu)}
            onClose={() => setMenu(null)}
          />
        )}
        {openDialog && (
          <OpenCanvasDialog
            open
            onClose={() => setOpenDialog(false)}
            onPick={(id) => {
              setOpenDialog(false);
              syncUrl(id);
            }}
          />
        )}
      </div>
    </CanvasActionsContext.Provider>
  );
}

export function CanvasShell(props: CanvasShellProps) {
  return (
    <ReactFlowProvider>
      <Shell {...props} />
    </ReactFlowProvider>
  );
}
