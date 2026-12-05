import type { EChartsOption, SeriesOption } from 'echarts';

import { CellValue, QueryResult, ResultColumn, WidgetSpec } from '../types/api.types';

import { formatCompact, formatNumber, formatPeriod, shortPeriod } from './format';

export interface ChartPalette {
  ink: string;
  muted: string;
  grid: string;
  actual: string;
  plan: string;
  negative: string;
  series: string[];
}

// Actual is always teal and plan always amber, across every chart on the canvas.
const SEMANTIC_COLOR: Record<string, keyof ChartPalette> = {
  actual_qty: 'actual',
  plan_qty: 'plan',
  variance: 'negative',
  variance_pct: 'negative',
};

interface Axis {
  categories: string[];
  rawCategories: CellValue[];
}

function column(result: QueryResult, name: string | null): ResultColumn | undefined {
  return result.columns.find((c) => c.name === name);
}

function indexOf(result: QueryResult, name: string | null): number {
  return result.columns.findIndex((c) => c.name === name);
}

function categoryAxis(result: QueryResult, xField: string): Axis {
  const x = indexOf(result, xField);
  const raw = Array.from(new Set(result.rows.map((r) => r[x])));
  const isTime = column(result, xField)?.role === 'time';
  return { rawCategories: raw, categories: raw.map((v) => (isTime ? shortPeriod(v) : String(v ?? '—'))) };
}

function colorFor(field: string, index: number, palette: ChartPalette): string {
  const key = SEMANTIC_COLOR[field];
  return key ? (palette[key] as string) : palette.series[index % palette.series.length];
}

/** One series per metric (wide result) or one per series-field member (long result). */
function seriesData(spec: WidgetSpec, result: QueryResult, axis: Axis, palette: ChartPalette) {
  const x = indexOf(result, spec.xField);
  if (spec.seriesField) {
    const s = indexOf(result, spec.seriesField);
    const y = indexOf(result, spec.yFields[0]);
    const members = Array.from(new Set(result.rows.map((r) => String(r[s]))));
    return members.map((member, i) => ({
      name: member,
      field: spec.yFields[0],
      color: palette.series[i % palette.series.length],
      data: axis.rawCategories.map(
        (cat) => result.rows.find((r) => r[x] === cat && String(r[s]) === member)?.[y] ?? null,
      ),
    }));
  }
  return [...spec.yFields, ...spec.secondaryYFields].map((field, i) => {
    const y = indexOf(result, field);
    return {
      name: column(result, field)?.label ?? field,
      field,
      color: colorFor(field, i, palette),
      data: axis.rawCategories.map((cat) => result.rows.find((r) => r[x] === cat)?.[y] ?? null),
    };
  });
}

function pieOption(spec: WidgetSpec, result: QueryResult, palette: ChartPalette): EChartsOption {
  const x = indexOf(result, spec.xField);
  const y = indexOf(result, spec.yFields[0]);
  const metric = column(result, spec.yFields[0]);
  return {
    color: palette.series,
    tooltip: {
      trigger: 'item',
      valueFormatter: (v) => formatNumber(v as number, metric),
    },
    legend: { bottom: 0, textStyle: { color: palette.muted }, type: 'scroll' },
    series: [
      {
        type: 'pie',
        radius: spec.componentType === 'donut' ? ['46%', '72%'] : '72%',
        center: ['50%', '45%'],
        itemStyle: { borderColor: '#fff', borderWidth: 1 },
        label: { color: palette.ink, formatter: '{d}%' },
        data: result.rows.map((r) => ({ name: formatPeriod(r[x]), value: r[y] as number })),
      },
    ],
  };
}

export function buildChartOption(
  spec: WidgetSpec,
  result: QueryResult,
  palette: ChartPalette,
): EChartsOption {
  if (spec.componentType === 'pie' || spec.componentType === 'donut') {
    return pieOption(spec, result, palette);
  }
  const axis = categoryAxis(result, spec.xField ?? '');
  const horizontal = spec.componentType === 'horizontal_bar';
  const stacked = spec.componentType === 'stacked_bar';
  const secondary = new Set(spec.secondaryYFields);
  const series: SeriesOption[] = seriesData(spec, result, axis, palette).map((s) => {
    const onSecondary = secondary.has(s.field);
    const asLine =
      spec.componentType === 'line' ||
      spec.componentType === 'area' ||
      (spec.componentType === 'combo' && (onSecondary || s.field !== spec.yFields[0]));
    return {
      name: s.name,
      type: asLine ? 'line' : 'bar',
      data: s.data as (number | null)[],
      color: s.color,
      yAxisIndex: onSecondary ? 1 : 0,
      stack: stacked ? 'total' : undefined,
      smooth: false,
      showSymbol: axis.categories.length <= 24,
      connectNulls: false,
      areaStyle: spec.componentType === 'area' ? { opacity: 0.18 } : undefined,
      barMaxWidth: 28,
      emphasis: { focus: 'series' },
    } as SeriesOption;
  });
  const primaryColumn = column(result, spec.yFields[0]);
  const valueAxis = (col?: ResultColumn) => ({
    type: 'value' as const,
    axisLabel: { color: palette.muted, formatter: (v: number) => formatCompact(v) },
    splitLine: { lineStyle: { color: palette.grid } },
    name: col?.unit && col.format !== 'currency' ? col.unit : undefined,
    nameTextStyle: { color: palette.muted },
  });
  const categoryAxisOption = {
    type: 'category' as const,
    data: axis.categories,
    axisLabel: { color: palette.muted, hideOverlap: true },
    axisLine: { lineStyle: { color: palette.grid } },
  };
  const yAxes = [valueAxis(primaryColumn)];
  if (spec.secondaryYFields.length) {
    yAxes.push({
      ...valueAxis(column(result, spec.secondaryYFields[0])),
      splitLine: { lineStyle: { color: 'transparent' } },
    });
  }
  return {
    grid: { left: 8, right: 16, top: 34, bottom: 8, containLabel: true },
    legend: { top: 0, left: 0, textStyle: { color: palette.muted }, type: 'scroll' },
    tooltip: {
      trigger: 'axis',
      valueFormatter: (v) => formatNumber(v as number | null, primaryColumn),
    },
    xAxis: horizontal ? yAxes[0] : categoryAxisOption,
    yAxis: horizontal ? { ...categoryAxisOption, inverse: true } : yAxes,
    series,
  };
}
