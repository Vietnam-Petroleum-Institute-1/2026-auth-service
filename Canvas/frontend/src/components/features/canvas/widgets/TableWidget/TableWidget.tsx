import { CellValue, QueryResult, ResultColumn } from '@/types/api.types';
import { cn } from '@/utils/cn';
import { formatNumber, formatPeriod } from '@/utils/format';

const NEGATIVE_IS_BAD = new Set(['variance', 'variance_pct']);

function cell(value: CellValue, column: ResultColumn): string {
  if (column.role === 'time') return formatPeriod(value);
  return column.dataType === 'number' ? formatNumber(value, column) : String(value ?? '—');
}

export function TableWidget({ result }: { result: QueryResult }) {
  return (
    <div className="nowheel nodrag h-full overflow-auto">
      <table className="w-full border-collapse text-sm">
        <thead className="sticky top-0 bg-plate">
          <tr>
            {result.columns.map((c) => (
              <th
                key={c.name}
                scope="col"
                className={cn(
                  'border-b border-plate-edge px-2 py-1.5 text-left text-xs font-medium whitespace-nowrap text-ink-muted',
                  c.dataType === 'number' && 'text-right',
                )}
              >
                {c.label}
                {c.unit && c.format !== 'percent' && c.format !== 'currency' ? ` (${c.unit})` : ''}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {result.rows.map((row, r) => (
            <tr key={r} className="even:bg-paper/50">
              {row.map((value, i) => {
                const column = result.columns[i];
                const isNumber = column.dataType === 'number';
                const isMiss = NEGATIVE_IS_BAD.has(column.name) && typeof value === 'number' && value < 0;
                return (
                  <td
                    key={column.name}
                    className={cn(
                      'border-b border-grid px-2 py-1 whitespace-nowrap',
                      isNumber && 'text-right font-mono tabular-nums',
                      value === null && 'text-ink-muted',
                      isMiss && 'text-alarm',
                    )}
                  >
                    {cell(value, column)}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
