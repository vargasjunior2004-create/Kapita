import { useEffect, useState } from 'react';
import { ArrowRight, CalendarDays, CheckCircle2, CircleUserRound, Clock3, WalletCards } from 'lucide-react';
import { BorrowerSummary, getLoan, getLoans, getMyBorrower, LoanDetail } from './api';

type View = 'home' | 'loans' | 'history' | 'account';

type LoanView = {
  loan: LoanDetail;
  balance: bigint | null;
  paid: bigint | null;
  condoned: bigint | null;
  paidCount: number;
};

const money = new Intl.NumberFormat('es-BO', { style: 'currency', currency: 'BOB' });
const dateFormatter = new Intl.DateTimeFormat('es-BO', { day: 'numeric', month: 'long', year: 'numeric' });

function cents(value: string): bigint {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(value);
  if (!match) throw new Error('No se pudo interpretar un importe del préstamo.');
  return BigInt(match[1]) * 100n + BigInt((match[2] || '').padEnd(2, '0'));
}

function formatMoney(value: bigint) {
  return money.format(Number(value) / 100);
}

function formatDate(value: string) {
  return dateFormatter.format(new Date(`${value.slice(0, 10)}T12:00:00`));
}

function summarize(loan: LoanDetail): LoanView {
  const installments = loan.schedule?.installments;
  if (!installments) return { loan, balance: null, paid: null, condoned: null, paidCount: 0 };
  return {
    loan,
    balance: installments.reduce((sum, item) => sum + cents(item.total_balance), 0n),
    paid: installments.reduce((sum, item) => sum + cents(item.principal_paid) + cents(item.interest_paid), 0n),
    condoned: installments.reduce((sum, item) => sum + cents(item.principal_condoned) + cents(item.interest_condoned), 0n),
    paidCount: installments.filter((item) => item.status === 'PAGADA').length,
  };
}

const loanStatuses: Record<string, string> = {
  ACTIVO: 'Activo', ATRASADO: 'En mora', CERRADO: 'Completado', CANCELADO: 'Cancelado',
};
const installmentStatuses: Record<string, string> = {
  PENDIENTE: 'Pendiente', PARCIAL: 'Parcial', VENCIDA: 'Vencida',
  PAGADA: 'Pagada', LIQUIDADA_POR_CONDONACION: 'Liquidada por condonación',
};

function LoanCards({ loans, onOpenLoan, history = false }: {
  loans: LoanView[]; onOpenLoan: (id: string, history?: boolean) => void; history?: boolean;
}) {
  return <div className="borrower-loan-list">
    {loans.map(({ loan, balance }) => <article className="borrower-loan-card" key={loan.id}>
      <div className="borrower-loan-heading">
        <div><span className="borrower-overline">PRÉSTAMO · INICIO {formatDate(loan.start_date)}</span><h4>{formatMoney(cents(loan.principal_amount))} de capital</h4></div>
        <span className={`borrower-status ${loan.status === 'ATRASADO' ? 'is-late' : ''}`}>{loanStatuses[loan.status] || loan.status}</span>
      </div>
      <div className="borrower-loan-facts">
        <span>Total acordado <strong>{formatMoney(cents(loan.total_payable))}</strong></span>
        <span>Saldo pendiente <strong>{balance === null ? 'No disponible' : formatMoney(balance)}</strong></span>
        <span>Cuotas <strong>{loan.schedule ? loan.schedule.installments.length : 'No disponible'}</strong></span>
      </div>
      <button className="borrower-text-link" onClick={() => onOpenLoan(loan.id, history)} type="button">
        {history ? 'Ver movimientos' : 'Ver detalle'} <ArrowRight aria-hidden="true" size={16} />
      </button>
    </article>)}
  </div>;
}

export function BorrowerPortal({ onOpenLoan, onAccount, onSecurity, refreshKey, view }: {
  onOpenLoan: (loanId: string, history?: boolean) => void;
  onAccount: () => void;
  onSecurity: () => void;
  refreshKey: number;
  view: View;
}) {
  const [borrower, setBorrower] = useState<BorrowerSummary | null>(null);
  const [loans, setLoans] = useState<LoanView[]>([]);
  const [selectedId, setSelectedId] = useState('');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([getMyBorrower(), getLoans()])
      .then(async ([profile, rows]) => {
        const details = await Promise.all(rows.map((loan) => getLoan(loan.id)));
        return { profile, details: details.map(summarize) };
      })
      .then(({ profile, details }) => {
        if (!active) return;
        setBorrower(profile);
        setLoans(details);
        setSelectedId((previous) => details.some((item) => item.loan.id === previous) ? previous : '');
      })
      .catch((cause: unknown) => {
        if (active) setError(
          cause instanceof TypeError && cause.message === 'Failed to fetch'
            ? 'No se pudo conectar con KAPITA. Revisa tu conexión y vuelve a intentar.'
            : cause instanceof Error ? cause.message : 'No se pudo cargar tu información.',
        );
      })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [refreshKey, attempt]);

  if (loading) return <section className="borrower-portal" aria-busy="true">
    <p role="status">Cargando tus préstamos...</p>
    <div className="borrower-skeleton borrower-skeleton-hero" />
    <div className="borrower-skeleton-row"><div className="borrower-skeleton" /><div className="borrower-skeleton" /></div>
  </section>;
  if (error) return <section className="borrower-portal">
    <div className="notice notice-error" role="alert">{error}</div>
    <button className="button button-dark" onClick={() => setAttempt((value) => value + 1)} type="button">Volver a intentar</button>
  </section>;
  if (!borrower) return <div className="notice notice-error" role="alert">No se pudo cargar tu cuenta.</div>;

  const activeLoans = loans.filter(({ loan }) => loan.status === 'ACTIVO' || loan.status === 'ATRASADO');
  const missingSchedule = activeLoans.some(({ loan }) => !loan.schedule);
  const next = missingSchedule ? undefined : activeLoans.flatMap(({ loan }) => (loan.schedule?.installments || [])
    .filter((item) => cents(item.total_balance) > 0n)
    .map((item) => ({ loan, item, due: item.adjusted_due_date || item.scheduled_due_date })))
    .sort((a, b) => a.due.localeCompare(b.due) || a.loan.id.localeCompare(b.loan.id) || a.item.installment_number - b.item.installment_number)[0];
  const selected = loans.find(({ loan }) => loan.id === selectedId)
    || loans.find(({ loan }) => loan.id === next?.loan.id)
    || activeLoans[0] || loans[0];
  const today = new Intl.DateTimeFormat('en-CA', { timeZone: 'America/La_Paz', year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
  const agreed = selected ? cents(selected.loan.total_payable) : 0n;
  const progress = selected?.paid !== null && selected?.paid !== undefined && agreed > 0n
    ? Number((selected.paid * 10000n) / agreed) / 100 : null;

  if (view === 'account') return <section className="borrower-portal">
    <div className="borrower-welcome"><div><p className="borrower-overline">TU ESPACIO PERSONAL</p><h2>Mi cuenta</h2><p>Datos de tu cuenta de prestatario.</p></div><CircleUserRound aria-hidden="true" size={32} /></div>
    <div className="borrower-panel borrower-account"><span>Nombre</span><strong>{borrower.full_name}</strong><button className="button button-dark" onClick={onSecurity} type="button">Cambiar contraseña</button></div>
  </section>;

  if (view === 'loans' || view === 'history') return <section className="borrower-portal">
    <div className="borrower-welcome"><div><p className="borrower-overline">TU ESPACIO PERSONAL</p><h2>{view === 'loans' ? 'Mis préstamos' : 'Historial'}</h2><p>{view === 'loans' ? 'Consulta el detalle de cada préstamo.' : 'Elige un préstamo para consultar sus movimientos.'}</p></div></div>
    {loans.length ? <LoanCards loans={loans} onOpenLoan={onOpenLoan} history={view === 'history'} /> : <div className="borrower-panel borrower-empty"><WalletCards aria-hidden="true" /><h3>Aún no tienes préstamos registrados</h3><p>Cuando tengas un préstamo aparecerá aquí.</p></div>}
  </section>;

  return <section className="borrower-portal">
    <div className="borrower-welcome">
      <div><p className="borrower-overline">TU ESPACIO PERSONAL</p><h2>Hola, {borrower.full_name.trim().split(/\s+/)[0]}.</h2><p>Este es el resumen de tus préstamos.</p></div>
      <button aria-label="Ir a mi cuenta" className="borrower-avatar" onClick={onAccount} type="button"><CircleUserRound aria-hidden="true" size={22} /></button>
    </div>
    {!loans.length ? <div className="borrower-panel borrower-empty"><WalletCards aria-hidden="true" /><h3>Aún no tienes préstamos registrados</h3><p>Cuando tengas un préstamo podrás consultar aquí tus cuotas y movimientos.</p></div> : <>
      <div className="borrower-overview">
        <div className="borrower-next">
          <div className="borrower-next-top"><span className="borrower-overline">PRÓXIMA CUOTA</span><CalendarDays aria-hidden="true" size={20} /></div>
          {next ? <>
            <strong className="borrower-next-amount">{formatMoney(cents(next.item.total_balance))}</strong>
            <p>Saldo de la cuota {next.item.installment_number}</p>
            <div className="borrower-next-footer"><div><span>Vencimiento</span><strong>{formatDate(next.due)}</strong></div><span className={`borrower-next-status ${next.due < today ? 'is-late' : ''}`}>{installmentStatuses[next.item.status] || next.item.status}{next.due < today && next.item.status !== 'VENCIDA' ? ' · vencida' : ''}</span></div>
            <button className="borrower-next-link" onClick={() => onOpenLoan(next.loan.id)} type="button">Ver préstamo <ArrowRight aria-hidden="true" size={16} /></button>
          </> : <div className="borrower-next-empty">{missingSchedule ? <Clock3 aria-hidden="true" size={27} /> : <CheckCircle2 aria-hidden="true" size={27} />}<strong>{missingSchedule ? 'Próxima cuota no disponible' : 'Sin cuotas pendientes'}</strong><p>{missingSchedule ? 'Hay préstamos sin cronograma disponible. Consulta su detalle.' : 'No tienes cuotas pendientes en tus préstamos activos.'}</p></div>}
        </div>
        <div className="borrower-metrics">
          <div className="borrower-panel borrower-metric"><span className="borrower-overline">SALDO PENDIENTE</span><WalletCards aria-hidden="true" size={19} /><strong>{selected.balance === null ? 'No disponible' : formatMoney(selected.balance)}</strong><small>Del préstamo seleccionado</small></div>
          <div className="borrower-panel borrower-metric"><span className="borrower-overline">CUOTAS PAGADAS</span><CheckCircle2 aria-hidden="true" size={19} /><strong>{selected.loan.schedule ? `${selected.paidCount} / ${selected.loan.schedule.installments.length}` : 'No disponible'}</strong><small>Las condonadas se muestran por separado</small></div>
        </div>
      </div>
      <section className="borrower-panel borrower-progress">
        <div className="borrower-section-heading"><div><p className="borrower-overline">TU PRÉSTAMO</p><h3>Progreso de tu préstamo</h3></div>{loans.length > 1 && <label className="borrower-select"><span>Préstamo seleccionado</span><select value={selected.loan.id} onChange={(event) => setSelectedId(event.target.value)}>{loans.map(({ loan }, index) => <option value={loan.id} key={loan.id}>Préstamo {index + 1} · {formatDate(loan.start_date)} · {formatMoney(cents(loan.principal_amount))}</option>)}</select></label>}</div>
        {progress === null || selected.paid === null ? <p>No hay cronograma disponible para calcular el progreso.</p> : <>
          <div className="borrower-progress-top"><strong>{progress.toLocaleString('es-BO', { maximumFractionDigits: 2 })}%</strong><span>pagado y aplicado a cuotas</span></div>
          <div className="borrower-progress-track" role="progressbar" aria-label="Progreso del préstamo" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.min(progress, 100)}><span style={{ width: `${Math.min(progress, 100)}%` }} /></div>
          <div className="borrower-progress-totals"><span>Pagado y aplicado a cuotas <strong>{formatMoney(selected.paid)}</strong></span><span>Total acordado <strong>{formatMoney(agreed)}</strong></span></div>
          {selected.condoned !== null && selected.condoned > 0n && <p className="borrower-progress-note">Condonado: {formatMoney(selected.condoned)}. No se cuenta como pago.</p>}
          <p className="borrower-progress-note">Incluye abonos parciales y saldo a favor aplicado; no incluye condonaciones.</p>
        </>}
      </section>
      <section><div className="borrower-section-heading"><div><p className="borrower-overline">TU CARTERA</p><h3>Mis préstamos</h3></div><span className="borrower-count"><Clock3 aria-hidden="true" size={15} /> {loans.length} {loans.length === 1 ? 'préstamo' : 'préstamos'}</span></div><LoanCards loans={loans} onOpenLoan={onOpenLoan} /></section>
    </>}
  </section>;
}
