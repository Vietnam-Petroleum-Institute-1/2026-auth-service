'use client';

import { useMemo } from 'react';

import { EChart } from '@/components/common/EChart';
import { useCanvasStore } from '@/store/canvas.store';
import { QueryResult, WidgetSpec } from '@/types/api.types';
import { buildChartOption } from '@/utils/chart-options';
import { CHART_PALETTES } from '@/utils/theme-palette';

export function ChartWidget({ spec, result }: { spec: WidgetSpec; result: QueryResult }) {
  const theme = useCanvasStore((s) => s.theme);
  const option = useMemo(
    () => buildChartOption(spec, result, CHART_PALETTES[theme]),
    [spec, result, theme],
  );
  return (
    <EChart
      option={option}
      ariaLabel={`${spec.componentType.replace('_', ' ')} chart: ${spec.title}`}
      className="h-full w-full"
    />
  );
}
