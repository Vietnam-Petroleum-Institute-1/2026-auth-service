'use client';

import {
  Background,
  BackgroundVariant,
  Controls,
  MiniMap,
  Node,
  NodeChange,
  ReactFlow,
  useReactFlow,
  Viewport,
} from '@xyflow/react';
import { MouseEvent as ReactMouseEvent, useCallback, useMemo } from 'react';

import { useCanvasStore } from '@/store/canvas.store';

import { WidgetNode, WidgetNodeData } from '../WidgetNode/WidgetNode';

const NODE_TYPES = { widget: WidgetNode };

export interface ContextMenuRequest {
  kind: 'pane' | 'widget';
  screen: { x: number; y: number };
  flow: { x: number; y: number };
  widgetId?: string;
}

interface CanvasViewportProps {
  canEdit: boolean;
  onContextMenu: (request: ContextMenuRequest) => void;
  onPaneClick: () => void;
}

function tagFor(datasetId: string, index: number): string {
  return `${datasetId.slice(0, 3).toUpperCase()}-${String(index + 1).padStart(2, '0')}`;
}

export function CanvasViewport({ canEdit, onContextMenu, onPaneClick }: CanvasViewportProps) {
  const order = useCanvasStore((s) => s.order);
  const widgets = useCanvasStore((s) => s.widgets);
  const selectedId = useCanvasStore((s) => s.selectedId);
  const viewport = useCanvasStore((s) => s.viewport);
  const { screenToFlowPosition } = useReactFlow();

  const nodes: Node<WidgetNodeData>[] = useMemo(
    () =>
      order
        .filter((id) => widgets[id])
        .map((id, index) => {
          const w = widgets[id];
          return {
            id,
            type: 'widget',
            dragHandle: '.widget-drag',
            position: { x: w.layout.x, y: w.layout.y },
            width: w.layout.w,
            height: w.layout.h,
            selected: id === selectedId,
            draggable: canEdit,
            data: { widgetId: id, tag: tagFor(w.sourceInfo.datasetId, index) },
          };
        }),
    [order, widgets, selectedId, canEdit],
  );

  const onNodesChange = useCallback((changes: NodeChange[]) => {
    const store = useCanvasStore.getState();
    for (const change of changes) {
      if (change.type === 'position' && change.position) {
        store.updateLayout(change.id, { x: change.position.x, y: change.position.y });
      } else if (change.type === 'dimensions' && change.resizing && change.dimensions) {
        store.updateLayout(change.id, { w: change.dimensions.width, h: change.dimensions.height });
      } else if (change.type === 'select') {
        if (change.selected) store.select(change.id);
        else if (useCanvasStore.getState().selectedId === change.id) store.select(null);
      } else if (change.type === 'remove') {
        store.removeWidget(change.id);
      }
    }
  }, []);

  const openMenu = useCallback(
    (event: ReactMouseEvent | MouseEvent, kind: 'pane' | 'widget', widgetId?: string) => {
      event.preventDefault();
      const screen = { x: event.clientX, y: event.clientY };
      onContextMenu({ kind, widgetId, screen, flow: screenToFlowPosition(screen) });
    },
    [onContextMenu, screenToFlowPosition],
  );

  return (
    <ReactFlow
      nodes={nodes}
      edges={[]}
      nodeTypes={NODE_TYPES}
      onNodesChange={onNodesChange}
      onPaneContextMenu={(event) => openMenu(event, 'pane')}
      onNodeContextMenu={(event, node) => {
        useCanvasStore.getState().select(node.id);
        openMenu(event, 'widget', node.id);
      }}
      onPaneClick={onPaneClick}
      defaultViewport={viewport}
      onMoveEnd={(_, next: Viewport) => useCanvasStore.getState().setViewport(next)}
      minZoom={0.15}
      maxZoom={2.5}
      deleteKeyCode={canEdit ? ['Delete', 'Backspace'] : null}
      nodesConnectable={false}
      proOptions={{ hideAttribution: false }}
      aria-label="Analysis canvas"
    >
      <Background id="fine" variant={BackgroundVariant.Lines} gap={16} color="var(--grid)" lineWidth={0.5} />
      <Background id="major" variant={BackgroundVariant.Lines} gap={160} color="var(--plate-edge)" lineWidth={1} />
      <MiniMap
        pannable
        zoomable
        position="bottom-left"
        style={{ marginBottom: 56 }}
        nodeColor="var(--plate-edge)"
        maskColor="color-mix(in srgb, var(--paper) 70%, transparent)"
        ariaLabel="Canvas overview"
      />
      <Controls position="top-left" showInteractive={false} />
    </ReactFlow>
  );
}
