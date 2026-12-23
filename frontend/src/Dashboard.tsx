import { FormEvent, useEffect, useRef, useState } from 'react';
import { CalendarDays, CircleAlert, HandCoins, HeartHandshake, WalletCards } from 'lucide-react';
import { getOperationsDashboard, OperationsDashboardSummary, ReportDetailPage, ReportMetric } from './api';
import { DashboardDetail } from './DashboardDetail';
import { ErrorState, LoadingState } from './ui/States';

const moneyFormatter = new Intl.NumberFormat('es-BO', {
  style: 'currency',
  currency: 'BOB',
});

function formatMoney(value: string) {
  return moneyFormatter.format(Number(value));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('es-BO', {
    day: 'numeric',
    month: 'long',
    year: 'numeric',
    timeZone: 'UTC',
  }).format(new Date(`${value}T12:00:00Z`));
}

export function OperationsDashboard({ refreshKey }: { refreshKey: number }) {
  const [report, setReport] = useState<OperationsDashboardSummary | null>(null);
  const [startDate, setStartDate] = useState('');
  const [endDate, setEndDate] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [selectedMetric, setSelectedMetric] = useState<ReportMetric | null>(null);
  const selectedButton = useRef<HTMLButtonElement | null>(null);

  function openDetail(metric: ReportMetric, button: HTMLButtonElement) {
    selectedButton.current = button;
    setSelectedMetric(metric);
  }

  useEffect(() => {
    let active = true;
    setSelectedMetric(null);
    setLoading(true);
    setError('');
    getOperationsDashboard()
      .then((result) => {
        if (!active) return;
        setReport(result);
        setStartDate(result.period_start);
        setEndDate(result.period_end);
      })
      .catch((cause: unknown) => {
        if (active) {
          setError(
            cause instanceof Error
              ? cause.message
              : 'No se pudo cargar el resumen financiero.',
          );
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey]);

  async function loadReport(from: string, to: string) {
    setSelectedMetric(null);
    setLoading(true);
    setError('');
    try {
      const result = await getOperationsDashboard(from, to);
      setReport(result);
      setStartDate(result.period_start);
      setEndDate(result.period_end);
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : 'No se pudo cargar el resumen financiero.',
      );
    } finally {
      setLoading(false);
    }
  }

  function applyPeriod(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void loadReport(startDate, endDate);
  }

  function applyCapture(detail: ReportDetailPage) {
    setReport((current) => {
      if (!current) return current;
      switch (detail.metric) {
        case 'active':
          return { ...current, active_portfolio_balance: detail.total_amount, active_loan_count: detail.total_count };
        case 'overdue':
          return { ...current, overdue_balance: detail.total_amount, overdue_installment_count: detail.total_count };
        case 'today':
          return { ...current, due_today_balance: detail.total_amount, due_today_installment_count: detail.total_count };
        case 'cash':
          return { ...current, cash_received_period: detail.total_amount };
        case 'condoned':
          return { ...current, condoned_amount_period: detail.total_amount };
      }
    });
  }

  return (
    <section aria-labelledby="dashboard-title" className="workspace-stack dashboard">
      <div className="dashboard-intro">
        <div>
          <p className="section-kicker">LIBRO DE OPERACIONES / {report?.timezone || 'BOLIVIA'}</p>
          <h2 id="dashboard-title">La cartera, sin puntos ciegos.</h2>
          <p className="section-copy">
            Saldo pendiente, vencimientos y movimientos financieros en una misma lectura.
          </p>
        </div>
        {report && (
          <div className="dashboard-cutoff">
            <span>CORTE DE CARTERA</span>
            <strong>{formatDate(report.as_of)}</strong>
          </div>
        )}
      </div>

      <form className="dashboard-period" onSubmit={applyPeriod}>
        <div>
          <span className="eyebrow-index">MOVIMIENTOS DEL PERÍODO</span>
          <p>Cobros por fecha de recepción; reversiones y condonaciones por fecha aplicada.</p>
        </div>
        <label className="field">
          <span>Desde</span>
          <input
            aria-label="Fecha inicial del período"
            onChange={(event) => setStartDate(event.target.value)}
            required
            type="date"
            value={startDate}
          />
        </label>
        <label className="field">
          <span>Hasta</span>
          <input
            aria-label="Fecha final del período"
            onChange={(event) => setEndDate(event.target.value)}
            required
            type="date"
            value={endDate}
          />
        </label>
        <button className="button button-dark" disabled={loading} type="submit">
          Aplicar período
        </button>
      </form>

      {error && <ErrorState message={error} onRetry={() => void loadReport(report?.period_start ?? startDate, report?.period_end ?? endDate)} />}
      {loading && !report ? (
        <div className="surface"><LoadingState label="Calculando el resumen de cartera..." rows={4} variant="cards" /></div>
      ) : (
        report && (
          <>
            <div className="dashboard-grid" aria-busy={loading}>
              <button className="dashboard-card dashboard-card-lead" type="button" onClick={(event) => openDetail('active', event.currentTarget)} aria-label="Ver detalle: saldo activo por cobrar">
                <span className="dashboard-card-label">SALDO ACTIVO POR COBRAR</span>
                <WalletCards className="dashboard-card-icon" aria-hidden="true" size={21} />
                <strong className="dashboard-card-total">
                  {formatMoney(report.active_portfolio_balance)}
                </strong>
                <span className="dashboard-card-foot">
                  {report.active_loan_count} préstamos activos o atrasados · cuotas efectivas
                </span>
                <span className="ledger-stamp" aria-hidden="true">
                  K / BOB
                </span>
              </button>

              <button className="dashboard-card dashboard-card-overdue" type="button" onClick={(event) => openDetail('overdue', event.currentTarget)} aria-label="Ver detalle: vencido a la fecha de corte">
                <span className="dashboard-card-label">VENCIDO A LA FECHA DE CORTE</span>
                <CircleAlert className="dashboard-card-icon" aria-hidden="true" size={21} />
                <strong className="dashboard-card-total">{formatMoney(report.overdue_balance)}</strong>
                <span className="dashboard-card-foot">
                  {report.overdue_installment_count}{' '}
                  {report.overdue_installment_count === 1 ? 'cuota pendiente' : 'cuotas pendientes'}
                </span>
              </button>

              <button className="dashboard-card dashboard-card-today" type="button" onClick={(event) => openDetail('today', event.currentTarget)} aria-label="Ver detalle: vence hoy">
                <span className="dashboard-card-label">VENCE HOY</span>
                <CalendarDays className="dashboard-card-icon" aria-hidden="true" size={21} />
                <strong className="dashboard-card-total">{formatMoney(report.due_today_balance)}</strong>
                <span className="dashboard-card-foot">
                  {report.due_today_installment_count}{' '}
                  {report.due_today_installment_count === 1 ? 'cuota' : 'cuotas'} con saldo
                </span>
              </button>

              <button className="dashboard-card dashboard-card-cash" type="button" onClick={(event) => openDetail('cash', event.currentTarget)} aria-label="Ver detalle: recaudado neto del período">
                <span className="dashboard-card-label">RECAUDADO NETO · PERÍODO</span>
                <HandCoins className="dashboard-card-icon" aria-hidden="true" size={21} />
                <strong className="dashboard-card-total">
                  {formatMoney(report.cash_received_period)}
                </strong>
                <span className="dashboard-card-foot">
                  Pagos recibidos menos reversiones aplicadas en el período
                </span>
              </button>

              <button className="dashboard-card dashboard-card-condoned" type="button" onClick={(event) => openDetail('condoned', event.currentTarget)} aria-label="Ver detalle: condonado del período">
                <span className="dashboard-card-label">CONDONADO · PERÍODO</span>
                <HeartHandshake className="dashboard-card-icon" aria-hidden="true" size={21} />
                <strong className="dashboard-card-total">
                  {formatMoney(report.condoned_amount_period)}
                </strong>
                <span className="dashboard-card-foot">
                  Registrado aparte; no se suma a la recaudación
                </span>
              </button>
            </div>
            {selectedMetric && (
              <DashboardDetail
                key={selectedMetric}
                metric={selectedMetric}
                report={report}
                onClose={() => {
                  setSelectedMetric(null);
                  selectedButton.current?.focus();
                }}
                onCaptured={applyCapture}
              />
            )}
            <p className="dashboard-footnote">
              Período {formatDate(report.period_start)} — {formatDate(report.period_end)} ·
              importes en bolivianos (BOB) · hora de Bolivia
            </p>
          </>
        )
      )}
    </section>
  );
}
