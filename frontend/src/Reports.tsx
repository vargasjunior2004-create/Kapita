import { FormEvent, useState } from 'react';
import { Download, FileSearch } from 'lucide-react';
import {
  createExportReport,
  downloadExportReport,
  ExportReportFilters,
  ExportReportPage,
  ExportReportType,
  getExportReport,
} from './api';
import { Pagination } from './ui/Pagination';
import { EmptyState, ErrorState, LoadingState } from './ui/States';
import { ToastBoundary, useToast } from './ui/Toast';

const reportNames: Record<ExportReportType, string> = {
  portfolio: 'Cartera',
  loans: 'Préstamos',
  installments: 'Cuotas',
  cash: 'Recaudación',
  overdue: 'Morosidad',
  borrowers: 'Prestatarios',
  condonations: 'Condonaciones',
};
const loanStatuses = ['ACTIVO', 'ATRASADO', 'CERRADO', 'CANCELADO'];
const statuses: Partial<Record<ExportReportType, string[]>> = {
  portfolio: loanStatuses.slice(0, 2),
  overdue: loanStatuses.slice(0, 2),
  loans: loanStatuses,
  installments: ['PENDIENTE', 'PARCIAL', 'PAGADA', 'VENCIDA', 'LIQUIDADA_POR_CONDONACION'],
  borrowers: ['ACTIVE', 'INACTIVE'],
};
const totalLabels: Partial<Record<ExportReportType, string>> = {
  portfolio: 'Saldo pendiente',
  loans: 'Capital contratado',
  installments: 'Saldo pendiente',
  cash: 'Recaudación neta',
  overdue: 'Saldo vencido',
  condonations: 'Importe condonado',
};
const uuidPattern = '[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}';

function localDate() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/La_Paz', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date());
  const part = (type: Intl.DateTimeFormatPartTypes) => parts.find((item) => item.type === type)?.value;
  return `${part('year')}-${part('month')}-${part('day')}`;
}

export function ReportsWorkspace() {
  return <ToastBoundary><ReportsContent /></ToastBoundary>;
}

function ReportsContent() {
  const toast = useToast();
  const today = localDate();
  const [filters, setFilters] = useState<ExportReportFilters>({
    report_type: 'portfolio', start_date: `${today.slice(0, 7)}-01`, end_date: today,
    as_of: today, loan_id: null, status: null,
  });
  const [report, setReport] = useState<ExportReportPage | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const usesPeriod = ['loans', 'installments', 'cash', 'condonations'].includes(filters.report_type);
  const usesCutoff = ['portfolio', 'overdue'].includes(filters.report_type);

  function update(patch: Partial<ExportReportFilters>) {
    setFilters((current) => ({ ...current, ...patch }));
    setReport(null);
    setError('');
  }

  async function generate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (usesPeriod && filters.start_date > filters.end_date) {
      setError('La fecha inicial no puede ser posterior a la fecha final.');
      return;
    }
    setBusy(true);
    setError('');
    setReport(null);
    try {
      setReport(await createExportReport(
        usesPeriod ? filters : { ...filters, start_date: filters.as_of, end_date: filters.as_of },
      ));
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : 'No se pudo generar el informe.');
    } finally {
      setBusy(false);
    }
  }

  async function changePage(page: number) {
    if (!report) return;
    setBusy(true);
    setError('');
    try {
      setReport(await getExportReport(report.snapshot_id, page));
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : 'No se pudo cargar la página.');
    } finally {
      setBusy(false);
    }
  }

  async function download(format: 'xlsx' | 'pdf') {
    if (!report) return;
    setBusy(true);
    setError('');
    try {
      const blob = await downloadExportReport(report.snapshot_id, format);
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `kapita-${report.report_type}.${format}`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (cause) {
      toast.error(cause instanceof Error ? cause.message : 'No se pudo descargar el informe.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="workspace-stack reports-workspace" aria-labelledby="reports-title">
      <div className="page-heading">
        <p className="section-kicker">CONSULTA / EXPORTACIÓN</p>
        <h2 id="reports-title">Reportes</h2>
        <p className="section-copy">Consulta tus registros antes de descargar el informe.</p>
      </div>
      <form className="reports-filters" onSubmit={generate}>
        <label className="field">
          <span>Informe</span>
          <select disabled={busy} value={filters.report_type} onChange={(event) => update({
            report_type: event.target.value as ExportReportType, status: null, loan_id: null,
          })}>
            {Object.entries(reportNames).map(([key, name]) => <option key={key} value={key}>{name}</option>)}
          </select>
        </label>
        {usesPeriod && <>
          <label className="field"><span>Desde</span>
            <input disabled={busy} type="date" required value={filters.start_date}
              onChange={(event) => update({ start_date: event.target.value })} />
          </label>
          <label className="field"><span>Hasta</span>
            <input disabled={busy} type="date" required value={filters.end_date}
              onChange={(event) => update({ end_date: event.target.value })} />
          </label>
        </>}
        {usesCutoff && <label className="field"><span>Fecha de corte</span>
          <input disabled={busy} type="date" required value={filters.as_of}
            onChange={(event) => update({ as_of: event.target.value })} />
        </label>}
        {statuses[filters.report_type] && <label className="field"><span>Estado</span>
          <select disabled={busy} value={filters.status || ''}
            onChange={(event) => update({ status: event.target.value || null })}>
            <option value="">Todos</option>
            {statuses[filters.report_type]?.map((value) => <option value={value} key={value}>{value}</option>)}
          </select>
        </label>}
        {filters.report_type !== 'borrowers' && <label className="field"><span>ID del préstamo (opcional)</span>
          <input disabled={busy} value={filters.loan_id || ''} pattern={uuidPattern}
            title="Introduce un identificador de préstamo válido"
            onChange={(event) => update({ loan_id: event.target.value || null })} />
        </label>}
        <button className="button button-dark" disabled={busy} type="submit">
          <FileSearch aria-hidden="true" size={16} /> Generar vista previa
        </button>
      </form>
      {usesPeriod && <p className="section-copy">
        {filters.report_type === 'loans' ? 'El período corresponde a la formalización.' :
          filters.report_type === 'installments' ? 'El período corresponde al vencimiento ajustado.' :
          'El período corresponde a la fecha del movimiento en America/La_Paz.'}
      </p>}
      {(usesCutoff || filters.report_type === 'installments') && <p className="section-copy">
        Los saldos son actuales; el corte no reconstruye saldos históricos. Los filtros pueden diferir del dashboard.
      </p>}
      {busy && !report && <LoadingState label="Procesando informe..." rows={3} />}
      {error && <ErrorState message={error} />}
      {report && <div className="reports-result" aria-busy={busy}>
        <div className="reports-result-heading">
          <div>
            <p className="section-kicker">VISTA PREVIA / {report.total_count} REGISTROS</p>
            <h3>{report.title}</h3>
            {report.total_amount !== null && <p>{totalLabels[report.report_type]}: <strong>BOB {report.total_amount}</strong></p>}
            <small>La captura caduca en 10 minutos. Los archivos contienen todos los resultados.</small>
          </div>
          <div className="reports-actions">
            <button className="button button-dark" type="button" disabled={busy} onClick={() => void download('xlsx')}>
              <Download aria-hidden="true" size={16} /> Excel
            </button>
            <button className="button button-outline" type="button" disabled={busy} onClick={() => void download('pdf')}>
              <Download aria-hidden="true" size={16} /> PDF
            </button>
          </div>
        </div>
        {report.total_count === 0 ? <EmptyState title="No hay registros para los filtros seleccionados." /> : <>
          <div aria-label="Tabla del informe" className="reports-table-scroll" role="region" tabIndex={0}>
            <table className="reports-table">
              <thead><tr>{report.columns.map((column) => <th key={column} scope="col">{column}</th>)}</tr></thead>
              <tbody>{report.items.map((row, index) => <tr key={`${report.page}-${index}`}>
                {row.map((value, cell) => <td key={cell}>{value || '—'}</td>)}
              </tr>)}</tbody>
            </table>
          </div>
          <Pagination
            ariaLabel="Páginas del informe"
            onPage={(next) => { if (!busy) void changePage(next); }}
            page={report.page}
            pageSize={report.page_size}
            total={report.total_count}
          />
        </>}
      </div>}
    </section>
  );
}
