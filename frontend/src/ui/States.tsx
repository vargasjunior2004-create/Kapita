import { ReactNode } from 'react';
import { Inbox, TriangleAlert } from 'lucide-react';
import { Button } from './Button';

export function SkeletonBlock({
  className = '',
  lines = 1,
}: {
  className?: string;
  lines?: number;
}) {
  if (lines <= 1) return <span aria-hidden="true" className={`skeleton ${className}`.trim()} />;
  return (
    <span aria-hidden="true" className={`skeleton-stack ${className}`.trim()}>
      {Array.from({ length: lines }).map((_, index) => (
        <span className="skeleton skeleton-line" key={index} />
      ))}
    </span>
  );
}

export function LoadingState({
  label = 'Cargando información...',
  rows = 3,
  variant = 'list',
}: {
  label?: string;
  rows?: number;
  variant?: 'list' | 'cards' | 'inline';
}) {
  return (
    <div aria-busy="true" className={`loading-state loading-${variant}`} role="status">
      <span className="loading-label">{label}</span>
      <div className="skeleton-list">
        {Array.from({ length: rows }).map((_, index) => (
          <div className="skeleton-row" key={index}>
            <span className="skeleton skeleton-avatar" />
            <span className="skeleton-stack">
              <span className="skeleton skeleton-line skeleton-line-lg" />
              <span className="skeleton skeleton-line skeleton-line-sm" />
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: ReactNode;
  description?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <div className="empty-state-card">
      <span className="empty-state-icon" aria-hidden="true">
        {icon ?? <Inbox size={22} />}
      </span>
      <strong>{title}</strong>
      {description && <p>{description}</p>}
      {action}
    </div>
  );
}

export function ErrorState({
  message,
  onRetry,
  retryLabel = 'Reintentar',
}: {
  message: ReactNode;
  onRetry?: () => void;
  retryLabel?: string;
}) {
  return (
    <div className="notice notice-error error-state" role="alert">
      <TriangleAlert aria-hidden="true" className="notice-icon" size={18} />
      <span>{message}</span>
      {onRetry && (
        <Button onClick={onRetry} size="small" variant="quiet">
          {retryLabel}
        </Button>
      )}
    </div>
  );
}

export function InlineSuccess({ children }: { children: ReactNode }) {
  return (
    <p className="success-message" role="status">
      {children}
    </p>
  );
}
