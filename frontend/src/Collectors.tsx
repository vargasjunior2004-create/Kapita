import { FormEvent, useEffect, useRef, useState } from 'react';
import { CalendarClock, ClipboardCheck, HandCoins, ReceiptText, UsersRound, WalletCards } from 'lucide-react';
import {
  assignCollector,
  AssignmentSummary,
  CollectorDashboardSummary,
  CollectorAttendedBorrower,
  CollectorLoan,
  CollectorPayment,
  CollectorSummary,
  createCollector,
  getAssignments,
  getCollectorDashboard,
  getCollectorAttendedBorrowers,
  getCollectorLoans,
  getCollectorPayments,
  getCollectors,
  getUsers,
  Page,
  setUserStatus,
  unassignCollector,
  reassignCollector,
  UserSummary,
} from './api';
import { AssignmentsPanel } from './Operations';
import { cashDateTime, cashMoney } from './cashFormatting';
import { IdentifierConfirmation, RecordIdentifier } from './RecordIdentifier';
import { Button } from './ui/Button';
import { Pagination } from './ui/Pagination';
import { LoadingState } from './ui/States';
import { ToastBoundary, useToast } from './ui/Toast';

function localToday() {
  const parts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/La_Paz', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date());
  const part = (name: string) => parts.find((item) => item.type === name)?.value || '';
  return `${part('year')}-${part('month')}-${part('day')}`;
}

function periodPreset(preset: string) {
  const end = localToday();
  const from = new Date(`${end}T12:00:00Z`);
  if (preset === 'week') from.setUTCDate(from.getUTCDate() - 6);
  if (preset === 'month') from.setUTCDate(1);
  return { start: from.toISOString().slice(0, 10), end };
}

function errorText(cause: unknown) {
  return cause instanceof Error ? cause.message : 'No se pudo completar la operación.';
}

export function PeriodFilter({ onApply }: {
  onApply: (start: string, end: string) => void;
}) {
  const [period, setPeriod] = useState(periodPreset('today'));

  function preset(value: string) {
    const next = periodPreset(value);
    setPeriod(next);
    onApply(next.start, next.end);
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    onApply(period.start, period.end);
  }

  return (
    <form className="reports-filters" onSubmit={submit}>
      <button className="button button-quiet" onClick={() => preset('today')} type="button">Hoy</button>
      <button className="button button-quiet" onClick={() => preset('week')} type="button">Últimos 7 días</button>
      <button className="button button-quiet" onClick={() => preset('month')} type="button">Este mes</button>
      <label className="field">
        <span>Desde</span>
        <input required type="date" value={period.start} onChange={(event) => setPeriod({ ...period, start: event.target.value })} />
      </label>
      <label className="field">
        <span>Hasta</span>
        <input required type="date" value={period.end} onChange={(event) => setPeriod({ ...period, end: event.target.value })} />
      </label>
      <button className="button button-dark" type="submit">Aplicar</button>
    </form>
  );
}

function PaymentList({ collectorId, start, end, validOnly = false }: {
  collectorId?: string; start: string; end: string; validOnly?: boolean;
}) {
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<CollectorPayment> | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  useEffect(() => { setPage(1); }, [collectorId, start, end]);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    const params = new URLSearchParams({ start_date: start, end_date: end, page: String(page) });
    if (validOnly) params.set('valid_only', 'true');
    getCollectorPayments(params, collectorId)
      .then((data) => { if (active) setResult(data); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [collectorId, start, end, page, validOnly]);

  return (
    <div className="surface">
      <div className="surface-heading"><span className="eyebrow-index">MOVIMIENTOS</span><h3>{validOnly ? 'Cobros vigentes del período' : 'Historial de cobros'}</h3></div>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {loading ? <LoadingState label="Cargando cobros..." rows={3} /> : result && (
        <>
          {result.items.length === 0 && <p>No hay cobros en este período.</p>}
          <div className="cash-list">
            {result.items.map((payment) => (
              <div className="cash-row" key={payment.id}>
                <div><strong>{payment.borrower_name}</strong><small>Préstamo {payment.loan_id} · {cashDateTime(payment.received_at)}</small></div>
                <div><strong>{cashMoney(payment.net_amount)}</strong><small>{payment.payment_method} · {payment.status}</small></div>
              </div>
            ))}
          </div>
          <Pagination ariaLabel="Páginas de cobros" page={page} total={result.total} pageSize={result.page_size} onPage={setPage} />
        </>
      )}
    </div>
  );
}

function AttendedBorrowers({ start, end }: { start: string; end: string }) {
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<CollectorAttendedBorrower> | null>(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    let active = true;
    setLoading(true); setError('');
    getCollectorAttendedBorrowers(new URLSearchParams({ start_date: start, end_date: end, page: String(page) }))
      .then((data) => { if (active) setResult(data); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [start, end, page]);
  return <div className="surface"><h4>Prestatarios atendidos</h4>
    {loading && <LoadingState label="Cargando prestatarios..." rows={2} />}
    {error && <p className="notice notice-error" role="alert">{error}</p>}
    {!loading && !error && result && <>
      {result.items.length === 0 && <p>No hay prestatarios atendidos en este período.</p>}
      {result.items.map((item) => <div className="cash-row" key={item.borrower_id}><strong>{item.borrower_name}</strong><span>{item.payment_count} cobros · {cashMoney(item.collected_amount)}</span></div>)}
      <Pagination ariaLabel="Páginas de prestatarios atendidos" page={page} total={result.total} pageSize={result.page_size} onPage={setPage} />
    </>}
  </div>;
}

export function CollectorDashboard({ refreshKey, historyOnly = false, onCash }: {
  refreshKey: number; historyOnly?: boolean; onCash?: (settlementId?: string) => void;
}) {
  const [period, setPeriod] = useState(periodPreset('today'));
  const [report, setReport] = useState<CollectorDashboardSummary | null>(null);
  const [loading, setLoading] = useState(!historyOnly);
  const [error, setError] = useState('');
  const [detail, setDetail] = useState<'payments' | 'borrowers' | null>(null);
  const detailHeading = useRef<HTMLHeadingElement>(null);
  const selectedButton = useRef<HTMLButtonElement | null>(null);
  useEffect(() => { setDetail(null); }, [period, refreshKey]);
  useEffect(() => { if (detail) detailHeading.current?.focus(); }, [detail]);
  function showDetail(next: 'payments' | 'borrowers', button: HTMLButtonElement) {
    selectedButton.current = button;
    setDetail(next);
  }
  useEffect(() => {
    if (historyOnly) return;
    let active = true;
    setLoading(true);
    setError('');
    getCollectorDashboard(new URLSearchParams({ start_date: period.start, end_date: period.end }))
      .then((result) => { if (active) setReport(result); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [period, refreshKey, historyOnly]);

  return (
    <section className="workspace-stack">
      <div className="page-heading"><p className="section-kicker">MI TRABAJO</p><h2>{historyOnly ? 'Historial de cobros' : 'Mi resumen de cobranza'}</h2><p className="section-copy">Solo tus cobros registrados, según el período seleccionado.</p></div>
      <PeriodFilter onApply={(start, end) => setPeriod({ start, end })} />
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {loading && <LoadingState label="Cargando tu resumen..." rows={3} variant="cards" />}
      {!historyOnly && report && !loading && (
        <div className="cash-metrics">
          <button className="surface collector-metric" type="button" onClick={(event) => showDetail('payments', event.currentTarget)}><span className="collector-metric-heading"><span className="data-caption">COBROS VIGENTES</span><ReceiptText aria-hidden="true" size={20} /></span><strong>{report.payment_count}</strong><small>Ver detalle</small></button>
          <button className="surface collector-metric collector-metric-primary" type="button" onClick={(event) => showDetail('payments', event.currentTarget)}><span className="collector-metric-heading"><span className="data-caption">RECAUDACIÓN NETA</span><HandCoins aria-hidden="true" size={20} /></span><strong>{cashMoney(report.collected_amount)}</strong><small>Ver detalle</small></button>
          <button className="surface collector-metric" type="button" onClick={(event) => showDetail('borrowers', event.currentTarget)}><span className="collector-metric-heading"><span className="data-caption">PRESTATARIOS ATENDIDOS</span><UsersRound aria-hidden="true" size={20} /></span><strong>{report.borrowers_attended}</strong><small>Ver detalle</small></button>
          <button className="surface collector-metric collector-metric-mint" type="button" onClick={() => onCash?.()}><span className="collector-metric-heading"><span className="data-caption">EFECTIVO POR ENTREGAR</span><WalletCards aria-hidden="true" size={20} /></span><strong>{report.cash_pending === null ? 'Requiere revisión' : cashMoney(report.cash_pending)}</strong><small>Ver arqueos</small></button>
          <button className="surface collector-metric" type="button" onClick={() => onCash?.(report.last_settlement?.id)}><span className="collector-metric-heading"><span className="data-caption">ÚLTIMO ARQUEO</span><CalendarClock aria-hidden="true" size={20} /></span><strong>{report.last_settlement?.settlement_date || 'Sin arqueos'}</strong><small>Ver arqueos</small></button>
          <button className="surface collector-metric collector-metric-sand" type="button" onClick={() => onCash?.()}><span className="collector-metric-heading"><span className="data-caption">ARQUEO ACTUAL</span><ClipboardCheck aria-hidden="true" size={20} /></span><strong>{report.current_settlement_status || 'Sin rendición pendiente'}</strong><small>Ver arqueos</small></button>
          {report.cash_issue && <p className="notice notice-error">{report.cash_issue}</p>}
        </div>
      )}
      {detail && <section className="dashboard-detail" aria-labelledby="collector-detail-title"><div className="dashboard-detail-header"><h3 id="collector-detail-title" tabIndex={-1} ref={detailHeading}>Detalle del indicador</h3><button className="button button-dark" type="button" onClick={() => { setDetail(null); selectedButton.current?.focus(); }}>Cerrar detalle</button></div><p>Período {period.start} — {period.end} · hora de Bolivia</p>{detail === 'payments' ? <PaymentList start={period.start} end={period.end} validOnly /> : <AttendedBorrowers key={`${period.start}:${period.end}`} start={period.start} end={period.end} />}</section>}
      <PaymentList start={period.start} end={period.end} />
    </section>
  );
}

export function CollectorsWorkspace({ onCash }: { onCash: (collectorId: string) => void }) {
  return <ToastBoundary><CollectorsContent onCash={onCash} /></ToastBoundary>;
}

function CollectorsContent({ onCash }: { onCash: (collectorId: string) => void }) {
  const toast = useToast();
  const [period, setPeriod] = useState(periodPreset('today'));
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [status, setStatus] = useState('');
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<Page<CollectorSummary> | null>(null);
  const [selected, setSelected] = useState<CollectorSummary | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [created, setCreated] = useState<{ id: string; name: string } | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    const params = new URLSearchParams({ start_date: period.start, end_date: period.end, page: String(page) });
    if (search) params.set('search', search);
    if (status) params.set('status', status);
    getCollectors(params)
      .then((data) => { if (active) setResult(data); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [period, search, status, page, version]);

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const collector = await createCollector({
        full_name: String(form.get('full_name') || ''),
        email: String(form.get('email') || ''),
        password: String(form.get('password') || ''),
      });
      setShowCreate(false);
      setCreated({ id: collector.id, name: collector.full_name || collector.email });
      setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  async function toggleStatus(item: CollectorSummary) {
    setBusy(true); setError('');
    try {
      await setUserStatus(item.id, item.status === 'ACTIVE' ? 'INACTIVE' : 'ACTIVE');
      toast.success('Estado actualizado. Las sesiones anteriores permanecerán cerradas.');
      setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  if (selected) {
    return <CollectorDetail collector={selected} onBack={() => { setSelected(null); setVersion((value) => value + 1); }} onCash={onCash} />;
  }
  return (
    <section className="workspace-stack">
      <div className="page-heading page-heading-row"><div><p className="section-kicker">EQUIPO</p><h2>Cobradores</h2><p className="section-copy">Administra cuentas, cartera y rendiciones.</p></div><Button variant="dark" onClick={() => { setCreated(null); setShowCreate(!showCreate); }}>{showCreate ? 'Cerrar' : '+ Agregar cobrador'}</Button></div>
      {created && <IdentifierConfirmation
        title="Cobrador registrado"
        name={created.name}
        fields={[{ label: 'ID del cobrador', value: created.id }]}
        onDismiss={() => setCreated(null)}
      />}
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {showCreate && (
        <form className="surface form-stack" onSubmit={create}>
          <h3>Nuevo cobrador</h3>
          <label className="field"><span>Nombre completo</span><input name="full_name" required minLength={2} maxLength={255} /></label>
          <label className="field"><span>Correo electrónico</span><input name="email" required type="email" /></label>
          <label className="field"><span>Contraseña inicial</span><input name="password" required type="password" minLength={12} autoComplete="new-password" /></label>
          <button className="button button-primary" disabled={busy} type="submit">Crear cobrador</button>
        </form>
      )}
      <PeriodFilter onApply={(start, end) => { setPeriod({ start, end }); setPage(1); }} />
      <form className="reports-filters" onSubmit={(event) => { event.preventDefault(); setSearch(query); setPage(1); }}>
        <label className="field"><span>Buscar por nombre o correo</span><input value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <label className="field"><span>Estado</span><select value={status} onChange={(event) => { setStatus(event.target.value); setPage(1); }}><option value="">Todos</option><option value="ACTIVE">Activo</option><option value="INACTIVE">Inactivo</option><option value="SUSPENDED">Suspendido</option></select></label>
        <button className="button button-dark" type="submit">Buscar</button>
      </form>
      {loading ? <LoadingState label="Cargando cobradores..." rows={3} /> : result && (
        <div className="surface">
          {result.items.length === 0 && <p>No se encontraron cobradores.</p>}
          <div className="cash-list">{result.items.map((item) => (
            <div className="cash-row" key={item.id}>
              <div><strong>{item.full_name || item.email}</strong><small>{item.email} · {item.status}</small><small>{item.assigned_loans} préstamos asignados · {item.borrowers_attended} prestatarios atendidos</small><small>Último arqueo: {item.last_settlement_date || 'Sin arqueos'} · {item.last_settlement_status || '—'}</small></div>
              <div><strong>{cashMoney(item.collected_amount)}</strong><small>Recaudado en el período</small><div className="cash-actions"><button className="button button-quiet" onClick={() => setSelected(item)} type="button">Gestionar</button><button className="button button-quiet" disabled={busy} onClick={() => void toggleStatus(item)} type="button">{item.status === 'ACTIVE' ? 'Desactivar' : 'Activar'}</button></div></div>
            </div>
          ))}</div>
          <Pagination ariaLabel="Páginas de cobradores" page={page} total={result.total} pageSize={result.page_size} onPage={setPage} />
        </div>
      )}
    </section>
  );
}

function CollectorDetail({ collector, onBack, onCash }: {
  collector: CollectorSummary; onBack: () => void; onCash: (collectorId: string) => void;
}) {
  return <ToastBoundary><CollectorDetailContent collector={collector} onBack={onBack} onCash={onCash} /></ToastBoundary>;
}

function CollectorDetailContent({ collector, onBack, onCash }: {
  collector: CollectorSummary; onBack: () => void; onCash: (collectorId: string) => void;
}) {
  const toast = useToast();
  const [period, setPeriod] = useState(periodPreset('today'));
  const [query, setQuery] = useState('');
  const [search, setSearch] = useState('');
  const [page, setPage] = useState(1);
  const [loans, setLoans] = useState<Page<CollectorLoan> | null>(null);
  const [selectedLoan, setSelectedLoan] = useState<CollectorLoan | null>(null);
  const [assignments, setAssignments] = useState<AssignmentSummary[]>([]);
  const [users, setUsers] = useState<UserSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0);

  useEffect(() => {
    let active = true;
    setError('');
    const params = new URLSearchParams({ page: String(page), assigned_only: search ? 'false' : 'true', search });
    getCollectorLoans(collector.id, params)
      .then((data) => { if (active) setLoans(data); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); });
    return () => { active = false; };
  }, [collector.id, search, page, version]);

  useEffect(() => {
    if (!selectedLoan) return;
    let active = true;
    Promise.all([getAssignments(selectedLoan.id), getUsers()])
      .then(([rows, accounts]) => { if (active) { setAssignments(rows); setUsers(accounts.filter((item) => item.roles.includes('COLLECTOR') && item.status === 'ACTIVE')); } })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); });
    return () => { active = false; };
  }, [selectedLoan, version]);

  async function updateAssignment(collectorId?: string, assignmentId?: string) {
    if (!selectedLoan) return;
    setBusy(true); setError('');
    try {
      if (collectorId) await assignCollector(selectedLoan.id, collectorId);
      if (assignmentId) await unassignCollector(selectedLoan.id, assignmentId);
      toast.success(collectorId ? 'Cobrador asignado.' : 'Cobrador desasignado.');
      setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  async function reassign(assignmentId: string, collectorId: string) {
    if (!selectedLoan) return;
    setBusy(true); setError('');
    try {
      await reassignCollector(selectedLoan.id, assignmentId, collectorId);
      toast.success('Cobrador reasignado.');
      setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  return (
    <section className="workspace-stack">
      <button className="back-link" onClick={onBack} type="button">← Volver a cobradores</button>
      <div className="page-heading page-heading-row"><div><p className="section-kicker">COBRADOR</p><h2>{collector.full_name || collector.email}</h2><p className="section-copy">{collector.email} · {collector.status}</p><RecordIdentifier label="ID del cobrador" value={collector.id} /></div><button className="button button-dark" onClick={() => onCash(collector.id)} type="button">Ver arqueos</button></div>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      <form className="reports-filters" onSubmit={(event) => { event.preventDefault(); setSearch(query.trim()); setPage(1); setSelectedLoan(null); }}>
        <label className="field"><span>Buscar prestatario por nombre, documento o teléfono</span><input value={query} onChange={(event) => setQuery(event.target.value)} /></label>
        <button className="button button-dark" type="submit">Buscar préstamos</button>
        <button className="button button-quiet" onClick={() => { setQuery(''); setSearch(''); setPage(1); setSelectedLoan(null); }} type="button">Ver asignados</button>
      </form>
      {!loans ? <LoadingState label="Cargando cartera..." rows={3} /> : (
        <div className="surface"><h3>{search ? 'Préstamos encontrados' : 'Préstamos asignados'}</h3>
          {loans.items.length === 0 && <p>No hay préstamos para mostrar.</p>}
          <div className="cash-list">{loans.items.map((loan) => <div className="cash-row" key={loan.id}><div><strong>{loan.borrower_name}</strong><small>{loan.id} · {loan.loan_status} · {loan.assignment_id ? 'Asignado' : 'No asignado'}</small></div><button className="button button-quiet" onClick={() => setSelectedLoan(loan)} type="button">Gestionar asignaciones</button></div>)}</div>
          <Pagination ariaLabel="Páginas de préstamos del cobrador" page={page} total={loans.total} pageSize={loans.page_size} onPage={setPage} />
        </div>
      )}
      {selectedLoan && <AssignmentsPanel assignments={assignments} collectors={users} busy={busy} onAssign={(id) => void updateAssignment(id)} onUnassign={(id) => void updateAssignment(undefined, id)} onReassign={(assignmentId, id) => void reassign(assignmentId, id)} />}
      <PeriodFilter onApply={(start, end) => setPeriod({ start, end })} />
      <PaymentList collectorId={collector.id} start={period.start} end={period.end} />
    </section>
  );
}
