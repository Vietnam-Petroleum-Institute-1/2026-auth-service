import { ComponentType as ReactComponentType } from 'react';

import { CHART_TYPES, ComponentType, QueryResult, WidgetSpec } from '@/types/api.types';

import { ChartWidget } from './ChartWidget/ChartWidget';
import { InsightWidget } from './InsightWidget/InsightWidget';
import { KpiWidget } from './KpiWidget/KpiWidget';
import { TableWidget } from './TableWidget/TableWidget';

export interface WidgetRendererProps {
  spec: WidgetSpec;
  result: QueryResult;
}

const chartEntries = Object.fromEntries(CHART_TYPES.map((t) => [t, ChartWidget]));

/** The only renderers the canvas will mount. Unknown component types render a notice. */
export const WIDGET_REGISTRY: Record<ComponentType, ReactComponentType<WidgetRendererProps>> = {
  ...(chartEntries as Record<(typeof CHART_TYPES)[number], ReactComponentType<WidgetRendererProps>>),
  kpi: KpiWidget,
  table: TableWidget,
  insight: InsightWidget,
};

export function needsResult(type: ComponentType): boolean {
  return type !== 'insight';
}
