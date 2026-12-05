import { QueryResult, WidgetSpec } from '@/types/api.types';
import { formatNumber, unitSuffix } from '@/utils/format';

export function KpiWidget({ spec, result }: { spec: WidgetSpec; result: QueryResult }) {
  const row = result.rows[0] ?? [];
  const valueField = spec.kpi?.valueField ?? spec.yFields[0];
  const valueIndex = result.columns.findIndex((c) => c.name === valueField);
  const valueColumn = result.columns[valueIndex];
  const comparisonIndex = result.columns.findIndex((c) => c.name === spec.kpi?.comparisonField);
  const comparison = comparisonIndex >= 0 ? (row[comparisonIndex] as number | null) : null;
  const fill = comparison === null ? 0 : Math.min(comparison, 120) / 1.2;

  return (
    <div className="flex h-full flex-col justify-center gap-2">
      <p className="font-display text-5xl leading-none font-semibold tracking-tight text-ink" data-testid="kpi-value">
        {formatNumber(row[valueIndex] ?? null, valueColumn)}
        <span className="ml-1 font-mono text-base font-normal text-ink-muted">{unitSuffix(valueColumn)}</span>
      </p>
      {comparison !== null && (
        <div>
          <div className="relative h-1.5 rounded-full bg-grid" aria-hidden>
            <div
              className={`absolute inset-y-0 left-0 rounded-full ${comparison >= 100 ? 'bg-teal' : 'bg-alarm'}`}
              style={{ width: `${fill}%` }}
            />
            <div className="absolute -top-1 h-3.5 w-0.5 bg-amber" style={{ left: `${100 / 1.2}%` }} />
          </div>
          <p className="mt-1.5 font-mono text-xs text-ink-muted">
            {spec.kpi?.comparisonLabel ?? 'Comparison'}:{' '}
            <span className={comparison >= 100 ? 'text-teal' : 'text-alarm'}>
              {formatNumber(comparison, { format: 'percent', unit: '%' })}
            </span>
          </p>
        </div>
      )}
    </div>
  );
}
