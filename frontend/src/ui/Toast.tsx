import {
  createContext,
  ReactNode,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from 'react';
import { CheckCircle2, CircleAlert, Info, TriangleAlert, X } from 'lucide-react';

export type ToastTone = 'success' | 'error' | 'warning' | 'info';

export interface ToastOptions {
  /** Milliseconds before auto-dismiss. Use 0 to keep it until closed. */
  duration?: number;
  /** Optional identifier used to suppress duplicate notifications. */
  key?: string;
}

interface ToastItem {
  id: string;
  message: string;
  tone: ToastTone;
  duration: number;
  dedupeKey?: string;
}

interface ToastApi {
  notify: (message: string, tone?: ToastTone, options?: ToastOptions) => string;
  success: (message: string, options?: ToastOptions) => string;
  error: (message: string, options?: ToastOptions) => string;
  warning: (message: string, options?: ToastOptions) => string;
  info: (message: string, options?: ToastOptions) => string;
  dismiss: (id: string) => void;
}

const DEFAULT_DURATIONS: Record<ToastTone, number> = {
  success: 4500,
  info: 5000,
  warning: 6500,
  error: 7500,
};

const MAX_VISIBLE = 4;

const ToastContext = createContext<ToastApi | null>(null);

const toneIcons = {
  success: CheckCircle2,
  error: CircleAlert,
  warning: TriangleAlert,
  info: Info,
} as const;

function ToastCard({
  item,
  onDismiss,
}: {
  item: ToastItem;
  onDismiss: (id: string) => void;
}) {
  const Icon = toneIcons[item.tone];
  const [paused, setPaused] = useState(false);
  const timer = useRef<number | undefined>(undefined);
  const startedAt = useRef(Date.now());
  const remaining = useRef(item.duration);

  useEffect(() => {
    if (item.duration <= 0 || paused) return;
    startedAt.current = Date.now();
    timer.current = window.setTimeout(() => onDismiss(item.id), remaining.current);
    return () => {
      window.clearTimeout(timer.current);
      remaining.current = Math.max(0, remaining.current - (Date.now() - startedAt.current));
    };
  }, [item.duration, item.id, onDismiss, paused]);

  return (
    <div
      className={`toast toast-${item.tone}`}
      onBlur={() => setPaused(false)}
      onFocus={() => setPaused(true)}
      onMouseEnter={() => setPaused(true)}
      onMouseLeave={() => setPaused(false)}
      role={item.tone === 'error' ? 'alert' : 'status'}
    >
      <Icon aria-hidden="true" className="toast-icon" size={19} />
      <p className="toast-message">{item.message}</p>
      <button
        aria-label="Cerrar notificación"
        className="toast-close"
        onClick={() => onDismiss(item.id)}
        type="button"
      >
        <X aria-hidden="true" size={16} />
      </button>
    </div>
  );
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const toastsRef = useRef<ToastItem[]>([]);
  const sequence = useRef(0);

  const dismiss = useCallback((id: string) => {
    toastsRef.current = toastsRef.current.filter((item) => item.id !== id);
    setToasts(toastsRef.current);
  }, []);

  const notify = useCallback(
    (message: string, tone: ToastTone = 'info', options: ToastOptions = {}) => {
      const dedupeKey = options.key ?? `${tone}:${message}`;
      const duplicate = toastsRef.current.find(
        (item) => (item.dedupeKey ?? `${item.tone}:${item.message}`) === dedupeKey,
      );
      if (duplicate) return duplicate.id;
      sequence.current += 1;
      const next: ToastItem = {
        id: `toast-${sequence.current}`,
        message,
        tone,
        duration: options.duration ?? DEFAULT_DURATIONS[tone],
        dedupeKey,
      };
      toastsRef.current = [...toastsRef.current.slice(-(MAX_VISIBLE - 1)), next];
      setToasts(toastsRef.current);
      return next.id;
    },
    [],
  );

  const api = useMemo<ToastApi>(
    () => ({
      notify,
      success: (message, options) => notify(message, 'success', options),
      error: (message, options) => notify(message, 'error', options),
      warning: (message, options) => notify(message, 'warning', options),
      info: (message, options) => notify(message, 'info', options),
      dismiss,
    }),
    [dismiss, notify],
  );

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div aria-label="Notificaciones" className="toast-region">
        {toasts.map((item) => (
          <ToastCard item={item} key={item.id} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

/**
 * Provides a toast context for components rendered standalone (for example in
 * tests or isolated sections) while reusing an existing context when present.
 */
export function ToastBoundary({ children }: { children: ReactNode }) {
  const existing = useContext(ToastContext);
  if (existing) return <>{children}</>;
  return <ToastProvider>{children}</ToastProvider>;
}

// Context hook lives beside its provider; this module intentionally exports both.
// eslint-disable-next-line react-refresh/only-export-components
export function useToast(): ToastApi {
  const context = useContext(ToastContext);
  if (!context) {
    throw new Error('useToast debe usarse dentro de ToastProvider o ToastBoundary.');
  }
  return context;
}
