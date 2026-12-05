import { describe, expect, it } from 'vitest';

import { QueryResult, WidgetSpec } from '../types/api.types';

import { buildChartOption } from './chart-options';
import { CHART_PALETTES } from './theme-palette';

const palette = CHART_PALETTES.paper;

const monthly: QueryResult = {
  queryRunId: 'qr_1',
  columns: [
    { name: 'period', label: 'Month', role: 'time', dataType: 'string', unit: null, format: 'text' },
    { name: 'actual_qty', label: 'Actual production', role: 'metric', dataType: 'number', unit: 't', format: 'number' },
    { name: 'plan_qty', label: 'Plan production', role: 'metric', dataType: 'number', unit: 't', format: 'number' },
  ],
  rows: [
    ['2026-01', 100, 90],
    ['2026-02', null, 95],
  ],
  rowCount: 2,
  truncated: false,
  nullCounts: { actual_qty: 1, plan_qty: 0 },
  unit: 't',
  warnings: [],
};

function spec(overrides: Partial<WidgetSpec>): WidgetSpec {
  return {
    widgetId: 'w_test01',
    componentType: 'bar',
    title: 'Test',
    subtitle: null,
    datasetRef: 'qr_1',
    xField: 'period',
    yFields: ['actual_qty', 'plan_qty'],
    seriesField: null,
    secondaryYFields: [],
    unit: 't',
    filters: [],
    filterLabels: [],
    layout: { x: 0, y: 0, w: 400, h: 300 },
    interactions: [],
    sourceInfo: {
      appId: 'operations',
      datasetId: 'production',
      queryRunId: 'qr_1',
      sqlFingerprint: 'abc',
      plannerMode: 'mock',
      generatedAt: '2026-11-13T00:00:00Z',
    },
    queryPlan: null,
    kpi: null,
    insight: null,
    ...overrides,
  };
}

type SeriesLike = { name: string; type: string; data: unknown[]; color: string; yAxisIndex?: number; stack?: string };

describe('buildChartOption', () => {
  it('maps every metric to a series from the SQL rows and keeps nulls as gaps', () => {
    const option = buildChartOption(spec({}), monthly, palette);
    const series = option.series as SeriesLike[];
    expect(series.map((s) => s.name)).toEqual(['Actual production', 'Plan production']);
    expect(series[0].data).toEqual([100, null]);
    expect((option.xAxis as { data: string[] }).data).toEqual(['Jan ’26', 'Feb ’26']);
  });

  it('always colours actual teal and plan amber', () => {
    const series = buildChartOption(spec({}), monthly, palette).series as SeriesLike[];
    expect(series[0].color).toBe(palette.actual);
    expect(series[1].color).toBe(palette.plan);
  });

  it('switches series type for a line chart without touching the data', () => {
    const series = buildChartOption(spec({ componentType: 'line' }), monthly, palette).series as SeriesLike[];
    expect(series.every((s) => s.type === 'line')).toBe(true);
    expect(series[1].data).toEqual([90, 95]);
  });

  it('puts percentage series on a secondary axis for combo charts', () => {
    const result: QueryResult = {
      ...monthly,
      columns: [
        monthly.columns[0],
        monthly.columns[1],
        { name: 'completion_rate', label: 'Completion %', role: 'metric', dataType: 'number', unit: '%', format: 'percent' },
      ],
    };
    const option = buildChartOption(
      spec({ componentType: 'combo', yFields: ['actual_qty'], secondaryYFields: ['completion_rate'] }),
      result,
      palette,
    );
    const series = option.series as SeriesLike[];
    expect(series[0].type).toBe('bar');
    expect(series[1]).toMatchObject({ type: 'line', yAxisIndex: 1 });
    expect(option.yAxis).toHaveLength(2);
  });

  it('pivots long results into one series per member for multi-series charts', () => {
    const result: QueryResult = {
      ...monthly,
      columns: [
        monthly.columns[0],
        { name: 'site', label: 'Site', role: 'dimension', dataType: 'string', unit: null, format: 'text' },
        monthly.columns[1],
      ],
      rows: [
        ['2026-01', 'Site A', 1],
        ['2026-01', 'Site B', 2],
        ['2026-02', 'Site A', 3],
      ],
    };
    const option = buildChartOption(
      spec({ componentType: 'stacked_bar', yFields: ['actual_qty'], seriesField: 'site' }),
      result,
      palette,
    );
    const series = option.series as SeriesLike[];
    expect(series.map((s) => s.name)).toEqual(['Site A', 'Site B']);
    expect(series[1].data).toEqual([2, null]);
    expect(series[0].stack).toBe('total');
  });

  it('builds a donut from one category and one measure', () => {
    const result: QueryResult = {
      ...monthly,
      columns: [
        { name: 'category', label: 'Category', role: 'dimension', dataType: 'string', unit: null, format: 'text' },
        { name: 'revenue', label: 'Revenue', role: 'metric', dataType: 'number', unit: 'USD', format: 'currency' },
      ],
      rows: [
        ['Fertilizers', 10],
        ['Lubricants', 30],
      ],
    };
    const option = buildChartOption(
      spec({ componentType: 'donut', xField: 'category', yFields: ['revenue'] }),
      result,
      palette,
    );
    const [pie] = option.series as { type: string; radius: string[]; data: { name: string; value: number }[] }[];
    expect(pie.type).toBe('pie');
    expect(pie.radius).toEqual(['46%', '72%']);
    expect(pie.data).toEqual([
      { name: 'Fertilizers', value: 10 },
      { name: 'Lubricants', value: 30 },
    ]);
  });
});
