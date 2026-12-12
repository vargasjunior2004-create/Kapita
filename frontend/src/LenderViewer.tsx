import { useEffect, useState } from 'react';
import {
  ApiError,
  BorrowerSummary,
  FrequencyType,
  getBorrowers,
  getLoans,
  getOperationsDashboard,
  LoanSummary,
  OperationsDashboardSummary,
} from './api';

type ViewerSection = 'dashboard' | 'portfolio' | 'borrowers';

const moneyFormatter = new Intl.NumberFormat('es-BO', {
  style: 'currency',
  currency: 'BOB',
});

const frequencyLabels: Record<FrequencyType, string> = {
  DAILY: 'Diaria',
  WEEKLY: 'Semanal',
  BIWEEKLY: 'Quincenal',
  MONTHLY: 'Mensual',
  CUSTOM: 'Personalizada',
};

const loanStatusLabels: Record<string, string> = {
  ACTIVO: 'Activo',
  ATRASADO: 'Atrasado',
  CERRADO: 'Cerrado',
  CANCELADO: 'Cancelado',
};

function formatMoney(value: string) {
  return moneyFormatter.format(Number(value));
}

function formatDate(value: string) {
  return new Intl.DateTimeFormat('es-BO', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(new Date(`${value.slice(0, 10)}T12:00:00`));
}

function errorText(cause: unknown) {
  return cause instanceof ApiError || cause instanceof Error
    ? cause.message
    : 'No se pudo cargar la información de la demo.';
}

function ViewerHeading({ section }: { section: ViewerSection }) {
  const copy: Record<ViewerSection, { title: string; description: string }> = {
    dashboard: {
      title: 'La cartera, a simple vista.',
      description: 'Un resumen de la operación para recorrer Kapita sin modificar datos.',
    },
    portfolio: {
      title: 'Préstamos de la organización.',
      description: 'Consulta el estado y las condiciones principales de cada préstamo.',
    },
    borrowers: {
      title: 'Personas de la cartera.',
      description: 'Consulta los prestatarios asociados a esta operación de demostración.',
    },
  };

  return (
    <header className="lender-viewer-heading">
      <div>
        <p className="section-kicker">LIBRO DE CARTERA / SOLO CONSULTA</p>
        <h2 id="lender-viewer-title">{copy[section].title}</h2>
        <p className="section-copy">{copy[section].description}</p>
      </div>
      <aside aria-label="Demo de solo consulta" className="lender-viewer-stamp">
        <strong>ENTORNO DEMO</strong>
        <span>Datos sintéticos requeridos</span>
      </aside>
    </header>
  );
}

function DashboardReadout({ report }: { report: OperationsDashboardSummary }) {
  const metrics = [
    {
      label: 'Saldo activo',
      value: formatMoney(report.active_portfolio_balance),
      note: `${report.active_loan_count} préstamos activos`,
      tone: 'portfolio',
    },
    {
      label: 'Saldo vencido',
      value: formatMoney(report.overdue_balance),
      note: `${report.overdue_installment_count} cuotas`,
      tone: 'overdue',
    },
    {
      label: 'Vence hoy',
      value: formatMoney(report.due_today_balance),
      note: `${report.due_today_installment_count} cuotas`,
      tone: 'today',
    },
    {
      label: 'Recaudado en el período',
      value: formatMoney(report.cash_received_period),
      note: `${formatDate(report.period_start)} — ${formatDate(report.period_end)}`,
      tone: 'collected',
    },
    {
      label: 'Condonado en el período',
      value: formatMoney(report.condoned_amount_period),
      note: `${formatDate(report.period_start)} — ${formatDate(report.period_end)}`,
      tone: 'condoned',
    },
  ] as const;

  return (
    <>
      <div className="lender-viewer-metrics">
        {metrics.map((metric) => (
          <article className={`lender-viewer-metric ${metric.tone}`} key={metric.label}>
            <span>{metric.label}</span>
            <strong>{metric.value}</strong>
            <small>{metric.note}</small>
          </article>
        ))}
      </div>
      <p className="lender-viewer-as-of">Corte de información: {formatDate(report.as_of)}</p>
    </>
  );
}

function LoansReadout({ loans }: { loans: LoanSummary[] }) {
  if (loans.length === 0) {
    return <p className="empty-state">Todavía no hay préstamos en esta demo.</p>;
  }

  return (
    <div className="lender-viewer-table-wrap">
      <table className="lender-viewer-table">
        <thead>
          <tr>
            <th scope="col">Prestatario</th>
            <th scope="col">Capital</th>
            <th scope="col">Total acordado</th>
            <th scope="col">Plazo</th>
            <th scope="col">Frecuencia</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {loans.map((loan) => (
            <tr key={loan.id}>
              <th scope="row">{loan.borrower_name}</th>
              <td>{formatMoney(loan.principal_amount)}</td>
              <td>{formatMoney(loan.total_payable)}</td>
              <td>{loan.term_count} cuotas</td>
              <td>{frequencyLabels[loan.frequency_type]}</td>
              <td>{loanStatusLabels[loan.status] || loan.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BorrowersReadout({ borrowers }: { borrowers: BorrowerSummary[] }) {
  if (borrowers.length === 0) {
    return <p className="empty-state">Todavía no hay prestatarios en esta demo.</p>;
  }

  return (
    <div className="lender-viewer-table-wrap">
      <table className="lender-viewer-table">
        <thead>
          <tr>
            <th scope="col">Prestatario</th>
            <th scope="col">Estado</th>
          </tr>
        </thead>
        <tbody>
          {borrowers.map((borrower) => (
            <tr key={borrower.id}>
              <th scope="row">{borrower.full_name}</th>
              <td>{borrower.status === 'ACTIVE' ? 'Activo' : 'Inactivo'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function LenderViewer({
  refreshKey,
  section,
}: {
  refreshKey: number;
  section: ViewerSection;
}) {
  const [report, setReport] = useState<OperationsDashboardSummary | null>(null);
  const [loans, setLoans] = useState<LoanSummary[]>([]);
  const [borrowers, setBorrowers] = useState<BorrowerSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');

    const load = async () => {
      try {
        if (section === 'dashboard') {
          const result = await getOperationsDashboard();
          if (active) setReport(result);
        } else if (section === 'portfolio') {
          const result = await getLoans();
          if (active) setLoans(result);
        } else {
          const result = await getBorrowers();
          if (active) setBorrowers(result);
        }
      } catch (cause) {
        if (active) setError(errorText(cause));
      } finally {
        if (active) setLoading(false);
      }
    };

    void load();
    return () => {
      active = false;
    };
  }, [refreshKey, retry, section]);

  return (
    <section
      aria-busy={loading}
      aria-labelledby="lender-viewer-title"
      className="workspace-stack lender-viewer"
    >
      <ViewerHeading section={section} />
      <p className="lender-viewer-notice" role="note">
        Cuenta de demostración, solo consulta. Esta instancia debe usar únicamente datos sintéticos; no ingreses información real.
      </p>
      {error && (
        <div className="notice notice-error" role="alert">
          {error}
          <button className="button button-quiet" onClick={() => setRetry((value) => value + 1)} type="button">
            Reintentar carga
          </button>
        </div>
      )}
      {loading ? (
        <p className="loading-line" role="status">Cargando información de la demo...</p>
      ) : error ? null : section === 'dashboard' && report ? (
        <DashboardReadout report={report} />
      ) : section === 'portfolio' ? (
        <LoansReadout loans={loans} />
      ) : section === 'borrowers' ? (
        <BorrowersReadout borrowers={borrowers} />
      ) : (
        <p className="empty-state">No hay información disponible para esta vista.</p>
      )}
    </section>
  );
}
