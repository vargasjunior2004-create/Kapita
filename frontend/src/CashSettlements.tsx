import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import {
  addCashDelivery,
  CashPaymentItem,
  CashPreview,
  CashSettlement,
  CashSettlementDetail,
  confirmCashSettlement,
  createCashSettlement,
  getCashPreview,
  getCashSettlement,
  getCashSettlements,
  observeCashSettlement,
  Page,
  resubmitCashSettlement,
  reviewCashPayment,
} from './api';
import { cashDateTime, cashMoney } from './cashFormatting';

function errorText(cause: unknown) {
  return cause instanceof Error ? cause.message : 'No se pudo completar la operación.';
}

function statusLabel(status: CashSettlement['status']) {
  return { SUBMITTED: 'Pendiente', OBSERVED: 'Observado', CONFIRMED: 'Confirmado' }[status];
}

function differenceLabel(value: string) {
  const amount = Number(value);
  if (amount < 0) return `Faltante: ${cashMoney(String(-amount))}`;
  if (amount > 0) return `Sobrante: ${cashMoney(value)}`;
  return 'Cuadrado';
}

function useRequestKey() {
  const previous = useRef<{ payload: string; id: string } | null>(null);
  return {
    get(payload: string) {
      if (!previous.current || previous.current.payload !== payload) {
        previous.current = { payload, id: crypto.randomUUID() };
      }
      return previous.current.id;
    },
    clear() { previous.current = null; },
  };
}

function ReviewForm({ payment, onReviewed }: {
  payment: CashPaymentItem; onReviewed: () => void;
}) {
  const [medium, setMedium] = useState<'CASH' | 'ELECTRONIC'>(payment.medium || 'CASH');
  const [verified, setVerified] = useState('');
  const [reason, setReason] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      await reviewCashPayment(payment.payment_id, {
        medium,
        verified_cash_received: verified ? verified : null,
        reason,
      });
      onReviewed();
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }
  return (
    <details className="cash-review">
      <summary>Revisar este pago</summary>
      <form className="form-stack" onSubmit={submit}>
        <p>Clasifica el método desconocido o registra el efectivo físico verificado y el destino del dinero ante una reversión.</p>
        <label className="field"><span>Método verificado</span><select value={medium} onChange={(event) => setMedium(event.target.value === 'ELECTRONIC' ? 'ELECTRONIC' : 'CASH')}><option value="CASH">Efectivo</option><option value="ELECTRONIC">Electrónico</option></select></label>
        {medium === 'CASH' && <label className="field"><span>Efectivo recibido verificado (solo si hay reversión aplicada)</span><input type="number" min="0" step="0.01" value={verified} onChange={(event) => setVerified(event.target.value)} /></label>}
        <label className="field"><span>Motivo y destino del dinero</span><textarea required minLength={2} maxLength={1000} value={reason} onChange={(event) => setReason(event.target.value)} /></label>
        {error && <p className="notice notice-error" role="alert">{error}</p>}
        <button className="button button-dark" disabled={busy} type="submit">Guardar revisión</button>
      </form>
    </details>
  );
}

function PaymentDetails({ payments, isOwner, onReviewed, allowReview = false }: {
  payments: CashPaymentItem[]; isOwner: boolean; onReviewed: () => void; allowReview?: boolean;
}) {
  return (
    <div className="cash-list">
      {payments.length === 0 && <p>No hay pagos para mostrar.</p>}
      {payments.map((payment) => (
        <div className="cash-payment" key={payment.payment_id}>
          <div className="cash-row">
            <div><strong>{payment.borrower_name}</strong><small>{cashDateTime(payment.received_at)}</small><small>{payment.payment_method} · Pago {payment.payment_id}</small></div>
            <div><strong>{cashMoney(payment.amount_received)}</strong><small>{payment.cash_amount === null ? 'Requiere revisión' : `Efectivo: ${cashMoney(payment.cash_amount)}`}</small></div>
          </div>
          {payment.issue && <p className="notice notice-error">{payment.issue}</p>}
          {payment.reviews.length > 0 && <details><summary>Historial de revisiones ({payment.reviews.length})</summary>{payment.reviews.map((review) => <p key={review.version}>{cashDateTime(review.created_at)} · {review.reviewer_name} · {review.medium === 'CASH' ? 'Efectivo' : 'Electrónico'}{review.verified_cash_received !== null ? ` · Efectivo verificado ${cashMoney(review.verified_cash_received)}` : ''} · {review.reason}</p>)}</details>}
          {isOwner && (allowReview || payment.issue || payment.medium === null) && <ReviewForm payment={payment} onReviewed={onReviewed} />}
        </div>
      ))}
    </div>
  );
}

export function CashSettlements({ isOwner, collectorId, initialSettlementId }: {
  isOwner: boolean; collectorId?: string; initialSettlementId?: string;
}) {
  const [preview, setPreview] = useState<CashPreview | null>(null);
  const [list, setList] = useState<Page<CashSettlement> | null>(null);
  const [detail, setDetail] = useState<CashSettlementDetail | null>(null);
  const [page, setPage] = useState(1);
  const [previewPage, setPreviewPage] = useState(1);
  const [dates, setDates] = useState({ start: '', end: '' });
  const [appliedDates, setAppliedDates] = useState({ start: '', end: '' });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [delivered, setDelivered] = useState('0.00');
  const [justification, setJustification] = useState('');
  const [resubmitJustification, setResubmitJustification] = useState('');
  const [extra, setExtra] = useState('');
  const [observation, setObservation] = useState('');
  const [version, setVersion] = useState(0);
  const createKey = useRequestKey();
  const deliveryKey = useRequestKey();

  useEffect(() => { setPage(1); setPreviewPage(1); setDetail(null); }, [collectorId]);
  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      getCashSettlements(page, collectorId, appliedDates.start, appliedDates.end),
      !isOwner || collectorId ? getCashPreview(isOwner ? collectorId : undefined, previewPage) : Promise.resolve(null),
    ])
      .then(([settlements, pending]) => { if (active) { setList(settlements); setPreview(pending); } })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [isOwner, collectorId, page, previewPage, appliedDates, version]);

  const refreshDetail = useCallback(async (id: string, paymentPage = 1) => {
    try { setDetail(await getCashSettlement(id, paymentPage)); }
    catch (cause) { setError(errorText(cause)); }
  }, []);

  useEffect(() => {
    if (initialSettlementId) void refreshDetail(initialSettlementId);
  }, [initialSettlementId, refreshDetail]);

  async function open(id: string) {
    setBusy(true); setError('');
    await refreshDetail(id);
    setBusy(false);
  }

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setBusy(true); setError(''); setNotice('');
    try {
      const requestId = createKey.get(JSON.stringify([delivered, justification]));
      setDetail(await createCashSettlement({ request_id: requestId, delivered_amount: delivered, shortfall_justification: justification || undefined }));
      createKey.clear();
      setDelivered('0.00'); setJustification(''); setNotice('Rendición presentada.'); setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  async function deliver(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!detail) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const requestId = deliveryKey.get(`${detail.id}:${extra}`);
      setDetail(await addCashDelivery(detail.id, requestId, extra));
      deliveryKey.clear();
      setExtra(''); setNotice('Entrega registrada en el mismo arqueo.'); setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  async function action(kind: 'confirm' | 'observe' | 'resubmit') {
    if (!detail) return;
    setBusy(true); setError(''); setNotice('');
    try {
      const result = kind === 'confirm'
        ? await confirmCashSettlement(detail.id)
        : kind === 'observe'
          ? await observeCashSettlement(detail.id, observation)
          : await resubmitCashSettlement(detail.id, resubmitJustification);
      setDetail(result); setObservation(''); setResubmitJustification(''); setNotice('Arqueo actualizado.'); setVersion((value) => value + 1);
    } catch (cause) { setError(errorText(cause)); }
    finally { setBusy(false); }
  }

  function reviewed() {
    setVersion((value) => value + 1);
    if (detail) void refreshDetail(detail.id, detail.payments_page);
    setNotice('Revisión registrada.');
  }

  return (
    <section className="workspace-stack">
      <div className="page-heading"><p className="section-kicker">RENDICIÓN DE EFECTIVO</p><h2>{isOwner ? 'Arqueos' : 'Mi arqueo'}</h2><p className="section-copy">Las entregas se registran en la rendición, no como pagos de préstamos.</p></div>
      {notice && <p className="notice notice-success" role="status">{notice}</p>}
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      {loading && <p>Cargando arqueos...</p>}
      {preview && (
        <div className="surface">
          <div className="surface-heading"><span className="eyebrow-index">DESDE {preview.cutoff_date}</span><h3>Efectivo no rendido y medios electrónicos</h3></div>
          <div className="cash-metrics">
            <div><span className="data-caption">EFECTIVO ESPERADO</span><strong>{preview.expected_amount === null ? 'Requiere revisión' : cashMoney(preview.expected_amount)}</strong></div>
            <div><span className="data-caption">NETO CONTABLE EN EFECTIVO</span><strong>{preview.accounting_cash === null ? '—' : cashMoney(preview.accounting_cash)}</strong></div>
            <div><span className="data-caption">ELECTRÓNICO FUERA DE ARQUEOS</span><strong>{preview.accounting_electronic === null ? '—' : cashMoney(preview.accounting_electronic)}</strong></div>
          </div>
          {preview.expected_amount === null && <p className="notice notice-error">Hay pagos sin clasificar o reversiones sin verificar; revisa todas las páginas.</p>}
          <PaymentDetails payments={preview.payments} isOwner={isOwner} onReviewed={reviewed} />
          {preview.total > preview.page_size && <nav aria-label="Páginas de pagos pendientes" className="borrower-pagination"><button className="button button-quiet" disabled={previewPage === 1} onClick={() => setPreviewPage(previewPage - 1)} type="button">Anterior</button><span>Página {previewPage}</span><button className="button button-quiet" disabled={previewPage * preview.page_size >= preview.total} onClick={() => setPreviewPage(previewPage + 1)} type="button">Siguiente</button></nav>}
          {!isOwner && <form className="reports-filters" onSubmit={create}><label className="field"><span>Importe que entregas ahora</span><input required min="0" step="0.01" type="number" value={delivered} onChange={(event) => setDelivered(event.target.value)} /></label>{preview.expected_amount !== null && Number(delivered) < Number(preview.expected_amount) && <label className="field"><span>Justificación del faltante</span><textarea required maxLength={1000} value={justification} onChange={(event) => setJustification(event.target.value)} /></label>}<button className="button button-primary" disabled={busy || preview.expected_amount === null || preview.cash_payment_count === 0} type="submit">Presentar rendición</button></form>}
        </div>
      )}
      <form className="reports-filters" onSubmit={(event) => { event.preventDefault(); setAppliedDates(dates); setPage(1); }}>
        <label className="field"><span>Arqueos desde</span><input type="date" value={dates.start} onChange={(event) => setDates({ ...dates, start: event.target.value })} /></label>
        <label className="field"><span>Arqueos hasta</span><input type="date" value={dates.end} onChange={(event) => setDates({ ...dates, end: event.target.value })} /></label>
        <button className="button button-dark" type="submit">Filtrar fechas</button>
      </form>
      {list && <div className="surface">
        <div className="surface-heading"><span className="eyebrow-index">HISTORIAL</span><h3>Rendiciones</h3></div>
        {list.items.length === 0 && <p>No hay arqueos registrados.</p>}
        <div className="cash-list">{list.items.map((item) => <div className="cash-row" key={item.id}><div><strong>{item.collector_name}</strong><small>{item.settlement_date} · {statusLabel(item.status)} · {item.payment_count} pagos</small><small>{differenceLabel(item.difference)}{item.reversal_incidents ? ` · ${item.reversal_incidents} incidencia(s) por revisar` : ''}</small></div><div><strong>{cashMoney(item.delivered_amount)} / {cashMoney(item.expected_amount)}</strong><button className="button button-quiet" disabled={busy} onClick={() => void open(item.id)} type="button">Ver detalle</button></div></div>)}</div>
        {list.total > list.page_size && <nav aria-label="Páginas de arqueos" className="borrower-pagination"><button className="button button-quiet" disabled={page === 1} onClick={() => setPage(page - 1)} type="button">Anterior</button><span>Página {page}</span><button className="button button-quiet" disabled={page * list.page_size >= list.total} onClick={() => setPage(page + 1)} type="button">Siguiente</button></nav>}
      </div>}
      {detail && <div className="surface">
        <div className="surface-heading"><span className="eyebrow-index">{statusLabel(detail.status)}</span><h3>Detalle de rendición</h3></div>
        <div className="cash-metrics"><div><span className="data-caption">ESPERADO</span><strong>{cashMoney(detail.expected_amount)}</strong></div><div><span className="data-caption">ENTREGADO</span><strong>{cashMoney(detail.delivered_amount)}</strong></div><div><span className="data-caption">RESULTADO</span><strong>{differenceLabel(detail.difference)}</strong></div></div>
        <p>{detail.payment_count} pagos incluidos{detail.confirmed_at ? ` · Confirmado ${cashDateTime(detail.confirmed_at)} por ${detail.confirmed_by_name}` : ''}</p>
        {detail.observation && <p>Observación: {detail.observation}</p>}
        {detail.shortfall_justification && <p>Justificación del faltante: {detail.shortfall_justification}</p>}
        {detail.reversal_incidents > 0 && <p className="notice notice-error">Hay incidencias de revisión que requieren atención.</p>}
        <h4>Pagos incluidos</h4><PaymentDetails payments={detail.payments} isOwner={isOwner} allowReview={detail.status !== 'SUBMITTED'} onReviewed={reviewed} />
        {detail.payment_count > detail.payments_page_size && <nav aria-label="Páginas de pagos incluidos" className="borrower-pagination"><button className="button button-quiet" disabled={detail.payments_page === 1} onClick={() => void refreshDetail(detail.id, detail.payments_page - 1)} type="button">Anterior</button><span>Página {detail.payments_page}</span><button className="button button-quiet" disabled={detail.payments_page * detail.payments_page_size >= detail.payment_count} onClick={() => void refreshDetail(detail.id, detail.payments_page + 1)} type="button">Siguiente</button></nav>}
        <h4>Entregas registradas</h4>
        {detail.deliveries.length === 0 ? <p>Aún no hay entregas.</p> : detail.deliveries.map((item) => <p key={item.id}>{cashDateTime(item.created_at)} · {cashMoney(item.amount)} · Registrado por {item.registered_by_name}</p>)}
        {!isOwner && detail.status === 'SUBMITTED' && <form className="reports-filters" onSubmit={deliver}><label className="field"><span>Entrega adicional</span><input required min="0.01" step="0.01" type="number" value={extra} onChange={(event) => setExtra(event.target.value)} /></label><button className="button button-primary" disabled={busy} type="submit">Registrar entrega</button></form>}
        {!isOwner && detail.status === 'OBSERVED' && <div className="form-stack"><label className="field"><span>Justificación si existe faltante tras la corrección</span><textarea maxLength={1000} value={resubmitJustification} onChange={(event) => setResubmitJustification(event.target.value)} /></label><button className="button button-dark" disabled={busy} onClick={() => void action('resubmit')} type="button">Volver a presentar</button></div>}
        {isOwner && detail.status === 'SUBMITTED' && <div className="form-stack">
          <button className="button button-primary" disabled={busy || Number(detail.difference) < 0 || detail.reversal_incidents > 0} onClick={() => void action('confirm')} type="button">Confirmar recepción</button>
          <label className="field"><span>Observación para solicitar corrección</span><textarea minLength={2} maxLength={1000} value={observation} onChange={(event) => setObservation(event.target.value)} /></label>
          <button className="button button-quiet" disabled={busy || observation.trim().length < 2} onClick={() => void action('observe')} type="button">Observar arqueo</button>
        </div>}
      </div>}
    </section>
  );
}
