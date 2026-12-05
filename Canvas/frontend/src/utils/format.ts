import { CellValue, ResultColumn } from '../types/api.types';

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/** '2026-05' → 'May 2026'; quarter/year/day keys pass through. */
export function formatPeriod(value: CellValue): string {
  if (typeof value !== 'string') return value === null ? '—' : String(value);
  const month = /^(\d{4})-(\d{2})$/.exec(value);
  if (month) return `${MONTHS[Number(month[2]) - 1]} ${month[1]}`;
  return value;
}

export function shortPeriod(value: CellValue): string {
  const full = formatPeriod(value);
  return /^[A-Z][a-z]{2} \d{4}$/.test(full) ? `${full.slice(0, 3)} ’${full.slice(-2)}` : full;
}

export function formatNumber(value: CellValue, column?: Pick<ResultColumn, 'format' | 'unit'>): string {
  if (value === null || value === undefined) return '—';
  if (typeof value === 'string') return value;
  const format = column?.format ?? 'number';
  if (format === 'percent') return `${value.toFixed(1)}%`;
  if (format === 'integer') return Math.round(value).toLocaleString('en-US');
  // Cents matter for unit prices (e.g. average order value) but not for large totals.
  const digits = Math.abs(value) >= (format === 'currency' ? 10_000 : 100) ? 0 : 2;
  const text = value.toLocaleString('en-US', {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  });
  return format === 'currency' ? `$${text}` : text;
}

/** Compact axis labels: 1 234 567 → 1.23M. */
export function formatCompact(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1e9) return `${(value / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `${(value / 1e6).toFixed(2)}M`;
  if (abs >= 1e3) return `${(value / 1e3).toFixed(1)}k`;
  return value.toFixed(abs < 10 ? 1 : 0);
}

export function unitSuffix(column?: Pick<ResultColumn, 'format' | 'unit'>): string {
  if (!column?.unit || column.format === 'percent' || column.format === 'currency') return '';
  return ` ${column.unit}`;
}
