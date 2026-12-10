import { useEffect, useRef, useState } from 'react';
import {
  createDashboardSnapshot,
  getDashboardSnapshot,
  OperationsDashboardSummary,
  ReportDetailItem,
  ReportDetailPage,
  ReportMetric,
} from './api';

const metricTitles: Record<ReportMetric, string> = {
  active: 'Saldo activo por cobrar',
  overdue: 'Vencido a la fecha de corte',
  today: 'Vence hoy',
  cash: 'Recaudado neto · período',
  condoned: 'Condonado · período',
};

const money = new Intl.NumberFormat('es-BO', { style: 'currency', currency: 'BOB' });
const dateTime = new Intl.DateTimeFormat('es-BO', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'America/La_Paz',
});

function DetailItem({ item }: { item: ReportDetailItem }) {
  return (
    <li className="dashboard-detail-item">
      <strong>{item.borrower_name}</strong>
      {item.kind === 'loan' && (
        <>
          <span>Desembolso: {item.disbursement_date ?? 'No registrado'}</span>
          <span>Capital pendiente: {money.format(Number(item.principal_balance))}</span>
          <span>Intereses pendientes: {money.format(Number(item.interest_balance))}</span>
          <span>Saldo total: {money.format(Number(item.total_balance))}</span>
          <span>Estado: {item.loan_status}</span>
        </>
      )}
      {item.kind === 'installment' && (
        <>
          <span>Cuota {item.installment_number} · Vencimiento: {item.due_date}</span>
          <span>Importe programado: {money.format(Number(item.scheduled_amount))}</span>
          <span>Abonado: {money.format(Number(item.paid_amount))}</span>
          <span>Saldo pendiente: {money.format(Number(item.balance))}</span>
          <span>Estado: {item.status} · Días de atraso: {item.days_overdue}</span>
          {item.borrower_overdue_total !== null && (
            <span>Total vencido del prestatario: {money.format(Number(item.borrower_overdue_total))}</span>
          )}
        </>
      )}
      {(item.kind === 'payment' || item.kind === 'reversal') && (
        <>
          <span>{item.kind === 'payment' ? 'Pago' : 'Reversión'}: {item.payment_id}</span>
          <span>Fecha del pago: {dateTime.format(new Date(item.payment_received_at))}</span>
          <span>Fecha del movimiento: {dateTime.format(new Date(item.event_at))}</span>
          <span>Importe recibido: {money.format(Number(item.amount_received))}</span>
          <span>Contribución neta: {money.format(Number(item.contribution))}</span>
          <span>Registrado por: {item.registered_by}</span>
          <span>
            Cuotas: {item.allocations.length
              ? item.allocations.map((a) => `${a.installment_number} (${money.format(Number(a.amount))})`).join(', ')
              : 'Sin aplicación a cuotas'}
          </span>
          {Number(item.unapplied_amount) !== 0 && (
            <span>{item.kind === 'payment' ? 'Excedente inicial' : 'Reversión sin aplicación a cuotas'}: {money.format(Number(item.unapplied_amount))}</span>
          )}
          {item.reversal_reason && <span>Motivo de reversión: {item.reversal_reason}</span>}
        </>
      )}
      {item.kind === 'condonation' && (
        <>
          <span>Cuota {item.installment_number}</span>
          <span>Importe condonado: {money.format(Number(item.amount))}</span>
          <span>Fecha: {dateTime.format(new Date(item.applied_at))}</span>
          <span>Aplicado por: {item.applied_by ?? 'No registrado'}</span>
          <span>Motivo: {item.reason || 'No registrado'}</span>
        </>
      )}
    </li>
  );
}

export function DashboardDetail({
  metric, report, onClose, onCaptured,
}: {
  metric: ReportMetric;
  report: OperationsDashboardSummary;
  onClose: () => void;
  onCaptured: (page: ReportDetailPage) => void;
}) {
  const [detail, setDetail] = useState<ReportDetailPage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const heading = useRef<HTMLHeadingElement>(null);
  const onCapturedRef = useRef(onCaptured);
  onCapturedRef.current = onCaptured;
  const { period_start, period_end, as_of } = report;

  useEffect(() => {
    let active = true;
    heading.current?.focus();
    createDashboardSnapshot(metric, { ...report, period_start, period_end, as_of })
      .then((page) => {
        if (!active) return;
        setDetail(page);
        onCapturedRef.current(page);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : 'No se pudo cargar el detalle.');
      })
      .finally(() => { if (active) setLoading(false); });
    return () => {
      active = false;
    };
    // The applied dates, not the editable form values, define the capture.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [metric, period_start, period_end, as_of]);

  async function changePage(page: number) {
    if (!detail) return;
    setLoading(true);
    setError('');
    try {
      setDetail(await getDashboardSnapshot(detail.snapshot_id, page));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cargar la página.');
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-labelledby="dashboard-detail-title" className="dashboard-detail">
      <div className="dashboard-detail-header">
        <div>
          <p className="section-kicker">DESGLOSE DEL INDICADOR</p>
          <h3 id="dashboard-detail-title" ref={heading} tabIndex={-1}>{metricTitles[metric]}</h3>
          {detail && <p>{money.format(Number(detail.total_amount))} · {detail.total_count} registros</p>}
        </div>
        <button className="button button-dark" onClick={onClose} type="button">Cerrar detalle</button>
      </div>
      <p className="dashboard-detail-note">Corte {as_of} · período {period_start} — {period_end} · hora de Bolivia</p>
      {loading && <p role="status">Cargando detalle...</p>}
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {!loading && !error && detail && (
        detail.items.length ? (
          <ul className="dashboard-detail-list">
            {detail.items.map((item, index) => <DetailItem key={`${detail.page}-${index}`} item={item} />)}
          </ul>
        ) : <p>No hay registros para este indicador.</p>
      )}
      {detail && detail.total_count > detail.page_size && (
        <nav aria-label="Páginas del detalle" className="dashboard-detail-pagination">
          <button className="button" disabled={loading || detail.page <= 1} onClick={() => void changePage(detail.page - 1)} type="button">Anterior</button>
          <span>Página {detail.page} de {Math.ceil(detail.total_count / detail.page_size)}</span>
          <button className="button" disabled={loading || detail.page * detail.page_size >= detail.total_count} onClick={() => void changePage(detail.page + 1)} type="button">Siguiente</button>
        </nav>
      )}
    </section>
  );
}
