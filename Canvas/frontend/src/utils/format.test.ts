import { describe, expect, it } from 'vitest';

import { formatCompact, formatNumber, formatPeriod, shortPeriod } from './format';

describe('format helpers', () => {
  it('formats month keys and passes other periods through', () => {
    expect(formatPeriod('2026-05')).toBe('May 2026');
    expect(formatPeriod('2026-Q2')).toBe('2026-Q2');
    expect(formatPeriod(null)).toBe('—');
    expect(shortPeriod('2026-05')).toBe('May ’26');
  });

  it('formats numbers by column format', () => {
    expect(formatNumber(3594950.3, { format: 'number', unit: 't' })).toBe('3,594,950');
    expect(formatNumber(-20.84, { format: 'percent', unit: '%' })).toBe('-20.8%');
    expect(formatNumber(248.75, { format: 'currency', unit: 'USD' })).toBe('$248.75');
    expect(formatNumber(25416612.77, { format: 'currency', unit: 'USD' })).toBe('$25,416,613');
    expect(formatNumber(null)).toBe('—');
  });

  it('compacts axis labels', () => {
    expect(formatCompact(1_234_567)).toBe('1.23M');
    expect(formatCompact(45_000)).toBe('45.0k');
  });
});
