import { Button } from './Button';

const PAGE_SIZE_OPTIONS = [10, 20, 50] as const;

interface PaginationProps {
  page: number;
  total: number;
  pageSize: number;
  onPage: (page: number) => void;
  onPageSizeChange?: (size: number) => void;
  pageSizeOptions?: readonly number[];
  rangeLabel?: boolean;
  ariaLabel?: string;
}

function formatRange(from: number, to: number, total: number) {
  return `Mostrando ${from}-${to} de ${total}`;
}

export function Pagination({
  page,
  total,
  pageSize,
  onPage,
  onPageSizeChange,
  pageSizeOptions,
  rangeLabel = false,
  ariaLabel = 'Paginación',
}: PaginationProps) {
  if (total === 0) return null;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const sizes = pageSizeOptions ?? (onPageSizeChange ? PAGE_SIZE_OPTIONS : []);
  const showRange = rangeLabel || Boolean(onPageSizeChange);
  if (!showRange && total <= pageSize) return null;

  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);

  function selectSize(size: number) {
    onPageSizeChange?.(size);
    if (page !== 1) onPage(1);
  }

  return (
    <nav aria-label={ariaLabel} className="pager">
      <div className="pager-meta">
        {showRange && <span>{formatRange(from, to, total)}</span>}
        <span className="pager-page">
          Página {page} de {totalPages}
        </span>
      </div>
      <div className="pager-controls">
        {onPageSizeChange && sizes.length > 0 && (
          <label className="pager-size">
            <span>Por página</span>
            <select
              aria-label="Registros por página"
              value={pageSize}
              onChange={(event) => selectSize(Number(event.target.value))}
            >
              {sizes.map((size) => (
                <option key={size} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="pager-buttons">
          <Button
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            size="small"
            variant="quiet"
          >
            Anterior
          </Button>
          <Button
            disabled={page * pageSize >= total}
            onClick={() => onPage(page + 1)}
            size="small"
            variant="quiet"
          >
            Siguiente
          </Button>
        </div>
      </div>
    </nav>
  );
}
