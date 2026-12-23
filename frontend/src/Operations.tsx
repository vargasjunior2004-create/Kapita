import { FormEvent, useEffect, useId, useMemo, useRef, useState } from 'react';
import { cashDateTime } from './cashFormatting';
import { IdentifierConfirmation, RecordIdentifier } from './RecordIdentifier';
import { Button } from './ui/Button';
import { Pagination } from './ui/Pagination';
import { EmptyState as SharedEmptyState, ErrorState, LoadingState } from './ui/States';
import { ToastBoundary, useToast } from './ui/Toast';
import {
  ApiError,
  applyCredit,
  assignCollector,
  AssignmentSummary,
  BorrowerSearchField,
  BorrowerSummary,
  createBorrower,
  createBorrowerPortalAccount,
  createCondonation,
  createLoan,
  createPayment,
  createReversal,
  CondonationSummary,
  CreditBalanceSummary,
  decideCondonation,
  decideReversal,
  FrequencyType,
  getAssignments,
  getBorrowers,
  getCollectionQueue,
  getLoan,
  getLoanCondonations,
  getLoanPayments,
  getLoansPage,
  getCreditBalance,
  getUsers,
  InstallmentSummary,
  LoanDetail,
  LoanSummary,
  PaymentSummary,
  QueueBucket,
  QueueItem,
  searchBorrowers,
  unassignCollector,
  updateBorrower,
  UserSummary,
} from './api';

const moneyFormatter = new Intl.NumberFormat('es-BO', {
  style: 'currency',
  currency: 'BOB',
});

function formatMoney(value: string | number) {
  return moneyFormatter.format(Number(value));
}

function formatDate(value: string) {
  const date = new Date(`${value.slice(0, 10)}T12:00:00`);
  return new Intl.DateTimeFormat('es-BO', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
  }).format(date);
}

function errorText(error: unknown) {
  return error instanceof ApiError || error instanceof Error
    ? error.message
    : 'No se pudo completar la operación. Inténtalo de nuevo.';
}

function ErrorNotice({ children }: { children: string }) {
  return <ErrorState message={children} />;
}

function LoadingLine({ label = 'Cargando información...', rows = 2 }: { label?: string; rows?: number }) {
  return <LoadingState label={label} rows={rows} variant="list" />;
}

function EmptyState({ children }: { children: string }) {
  return <SharedEmptyState title={children} />;
}

export function CollectionQueue({
  onOpenLoan,
  onRecordPayment,
  refreshKey,
}: {
  onOpenLoan: (loanId: string) => void;
  onRecordPayment: (loanId: string, item: QueueItem) => void;
  refreshKey: number;
}) {
  const [bucket, setBucket] = useState<QueueBucket>('today');
  const [items, setItems] = useState<QueueItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    getCollectionQueue(bucket)
      .then((response) => {
        if (active) setItems(response.items);
      })
      .catch((cause: unknown) => {
        if (active) setError(errorText(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [bucket, refreshKey]);

  const total = items.reduce((sum, item) => sum + Number(item.total_balance), 0);

  return (
    <section className="workspace-stack" aria-labelledby="queue-title">
      <div className="queue-intro">
        <div>
          <p className="section-kicker">Ruta de cobranza</p>
          <h2 id="queue-title">Cada cuota, a tiempo.</h2>
          <p className="section-copy">
            Revisa los vencimientos y registra el dinero recibido en cada visita.
          </p>
        </div>
        <div className="route-total">
          <span>Saldo en esta lista</span>
          <strong>{formatMoney(total)}</strong>
          <small>{items.length} cuotas</small>
        </div>
      </div>

      <div className="queue-toolbar">
        <div className="segmented-control" aria-label="Filtrar vencimientos">
          {(
            [
              ['today', 'Para hoy'],
              ['overdue', 'Vencidas'],
              ['all', 'Todas'],
            ] as const
          ).map(([value, label]) => (
            <button
              aria-pressed={bucket === value}
              className={bucket === value ? 'segment active' : 'segment'}
              key={value}
              onClick={() => setBucket(value)}
              type="button"
            >
              {label}
            </button>
          ))}
        </div>
        <span className="data-caption">Vencimiento ajustado al calendario</span>
      </div>

      {error && <ErrorNotice>{error}</ErrorNotice>}
      {loading ? (
        <LoadingLine />
      ) : items.length === 0 ? (
        <EmptyState>
          {bucket === 'today'
            ? 'No tienes cuotas pendientes para hoy. La ruta está al día.'
            : 'No hay cuotas pendientes en esta lista.'}
        </EmptyState>
      ) : (
        <div className="route-list">
          {items.map((item) => (
            <article className={`route-item ${item.bucket}`} key={item.installment_id}>
              <div className="route-date">
                <span>{formatDate(item.effective_due_date)}</span>
                <small>{item.bucket === 'overdue' ? 'Vencida' : 'Hoy'}</small>
              </div>
              <div className="route-person">
                <button
                  className="text-link borrower-link"
                  onClick={() => onOpenLoan(item.loan_id)}
                  type="button"
                >
                  {item.borrower_name}
                </button>
                <span>
                  Cuota {item.installment_number} · {item.status.toLowerCase()}
                </span>
              </div>
              <div className="route-balance">
                <strong>{formatMoney(item.total_balance)}</strong>
                <small>Capital e interés pendientes</small>
              </div>
              <button
                className="button button-primary button-small"
                onClick={() => onRecordPayment(item.loan_id, item)}
                type="button"
              >
                Registrar pago
              </button>
            </article>
          ))}
        </div>
      )}
    </section>
  );
}

export function BorrowersWorkspace({ refreshKey }: { refreshKey: number }) {
  return <ToastBoundary><BorrowersWorkspaceContent refreshKey={refreshKey} /></ToastBoundary>;
}

function BorrowersWorkspaceContent({ refreshKey }: { refreshKey: number }) {
  const toast = useToast();
  const [borrowers, setBorrowers] = useState<BorrowerSummary[]>([]);
  const [view, setView] = useState<'search' | 'create' | 'detail'>('search');
  const [searchField, setSearchField] = useState<BorrowerSearchField>('name');
  const [searchText, setSearchText] = useState('');
  const [search, setSearch] = useState<{
    field: BorrowerSearchField; query: string; page: number;
  } | null>(null);
  const [total, setTotal] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [searchError, setSearchError] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState<{ id: string; name: string } | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [manageError, setManageError] = useState('');
  const [manageBusy, setManageBusy] = useState(false);
  const [editVersion, setEditVersion] = useState(0);
  const selectedBorrower = borrowers.find((borrower) => borrower.id === selectedId);

  useEffect(() => {
    if (!search) {
      setLoading(false);
      return;
    }
    let active = true;
    setLoading(true);
    setSearchError('');
    searchBorrowers(search.field, search.query, search.page)
      .then((result) => {
        if (active) {
          setBorrowers(result.items);
          setTotal(result.total);
          setPageSize(result.page_size);
        }
      })
      .catch((cause: unknown) => {
        if (active) setSearchError(errorText(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [refreshKey, search]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setSaved(null);
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const payload = {
      full_name: String(form.get('full_name') ?? ''),
      document_number: String(form.get('document_number') ?? ''),
      phone: String(form.get('phone') ?? ''),
      email: String(form.get('email') ?? '').trim() || null,
    };
    try {
      const borrower = await createBorrower(payload);
      setSaved({ id: borrower.id, name: borrower.full_name });
      formElement.reset();
      setSearchText('');
      setSearchField('name');
      setSearch(null);
      setBorrowers([]);
      setTotal(0);
      setSearchError('');
      setView('search');
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setSaving(false);
    }
  }

  async function saveBorrower(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBorrower) return;
    const form = new FormData(event.currentTarget);
    const status = form.get('status');
    if (status !== 'ACTIVE' && status !== 'INACTIVE') {
      setManageError('Selecciona un estado válido para el prestatario.');
      return;
    }
    if (
      status === 'INACTIVE' &&
      selectedBorrower.status === 'ACTIVE' &&
      !window.confirm(
        'Al desactivar al prestatario también se desactiva su cuenta de portal y se cierran sus sesiones. ¿Continuar?',
      )
    ) return;
    setManageBusy(true);
    setManageError('');
    try {
      const borrower = await updateBorrower(selectedBorrower.id, {
        full_name: String(form.get('full_name') ?? ''),
        document_number: String(form.get('document_number') ?? '').trim() || null,
        phone: String(form.get('phone') ?? '').trim() || null,
        email: String(form.get('email') ?? '').trim() || null,
        address: String(form.get('address') ?? '').trim() || null,
        status,
      });
      setBorrowers((current) =>
        current.map((item) => (item.id === borrower.id ? borrower : item)),
      );
      setEditVersion((version) => version + 1);
      toast.success('Datos del prestatario actualizados.');
    } catch (cause) {
      setManageError(errorText(cause));
    } finally {
      setManageBusy(false);
    }
  }

  async function createPortal(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedBorrower) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setManageBusy(true);
    setManageError('');
    try {
      const portal = await createBorrowerPortalAccount(selectedBorrower.id, {
        email: String(form.get('email') ?? ''),
        password: String(form.get('password') ?? ''),
      });
      setBorrowers((current) =>
        current.map((item) =>
          item.id === portal.borrower_id
            ? {
                ...item,
                portal_account: {
                  user_account_id: portal.user_account_id,
                  email: portal.email,
                  status: portal.status,
                  created_at: portal.created_at,
                },
              }
            : item,
        ),
      );
      formElement.reset();
      toast.success('Cuenta de portal creada. Entrega la contraseña por un medio seguro.');
    } catch (cause) {
      setManageError(errorText(cause));
    } finally {
      setManageBusy(false);
    }
  }

  return (
    <section className="workspace-stack">
      <div className="page-heading">
        <p className="section-kicker">Personas</p>
        <h2>Prestatarios</h2>
        <p className="section-copy">Mantén a mano los datos de contacto de tu cartera.</p>
      </div>
      {view === 'search' && (
        <div className="surface">
          <div className="surface-heading surface-heading-row borrower-search-heading">
            <div>
              <span className="eyebrow-index">CARTERA</span>
              <h3>Buscar prestatario</h3>
            </div>
            <button className="button button-primary" onClick={() => {
              setError('');
              setSaved(null);
              setView('create');
            }} type="button">+ Agregar prestatario</button>
          </div>
          <form className="borrower-search-form" onSubmit={(event) => {
            event.preventDefault();
            setSelectedId(null);
            setSaved(null);
            setSearch({ field: searchField, query: searchText.trim(), page: 1 });
          }}>
            <label className="field">
              <span>Buscar por</span>
              <select value={searchField} onChange={(event) => {
                const value = event.target.value;
                if (value === 'name' || value === 'document' || value === 'phone') setSearchField(value);
              }}>
                <option value="name">Nombre y apellido</option>
                <option value="document">Documento</option>
                <option value="phone">Teléfono</option>
              </select>
            </label>
            <label className="field">
              <span>Dato a buscar</span>
              <input maxLength={255} value={searchText} onChange={(event) => setSearchText(event.target.value)} />
            </label>
            <button className="button button-dark" disabled={loading} type="submit">Buscar</button>
          </form>
          {saved && <IdentifierConfirmation
            title="Prestatario registrado"
            name={saved.name}
            fields={[{ label: 'ID del prestatario', value: saved.id }]}
            onDismiss={() => setSaved(null)}
          />}
          {searchError && <ErrorNotice>{searchError}</ErrorNotice>}
          {!search ? (
            <p className="section-copy">Pulsa Buscar para consultar los prestatarios.</p>
          ) : loading ? (
            <LoadingLine label="Cargando prestatarios..." rows={3} />
          ) : !searchError && borrowers.length === 0 ? (
            <EmptyState>No se encontraron prestatarios para esta búsqueda.</EmptyState>
          ) : !searchError && (
            <>
              <p className="section-copy">{total} {total === 1 ? 'resultado' : 'resultados'}</p>
              <div className="borrower-list">
                {borrowers.map((borrower) => (
                  <div className="borrower-row" key={borrower.id}>
                    <span className="avatar-mark">{borrower.full_name.slice(0, 1)}</span>
                    <div>
                      <strong>{borrower.full_name}</strong>
                      <small>Documento: {borrower.document_number || 'No registrado'} · Teléfono: {borrower.phone || 'No registrado'}</small>
                    </div>
                    <span className={`status-tag ${borrower.status.toLowerCase()}`}>
                      {borrower.status === 'ACTIVE' ? 'Activo' : 'Inactivo'}
                    </span>
                    <button className="button button-outline button-small borrower-manage"
                      onClick={() => {
                        setSelectedId(borrower.id);
                        setManageError('');
                        setView('detail');
                      }} type="button">
                      Gestionar<span className="sr-only"> {borrower.full_name}</span>
                    </button>
                  </div>
                ))}
              </div>
            </>
          )}
          {search && !loading && !searchError && (
            <Pagination
              ariaLabel="Páginas de prestatarios"
              onPage={(next) => setSearch((current) => current && ({ ...current, page: next }))}
              page={search.page}
              pageSize={pageSize}
              total={total}
            />
          )}
        </div>
      )}
      {view === 'create' && (
        <form className="surface form-stack" onSubmit={submit}>
          <div className="surface-heading">
            <span className="eyebrow-index">NUEVO REGISTRO</span>
            <h3>Agregar prestatario</h3>
          </div>
          <button className="back-link" disabled={saving} onClick={() => setView('search')} type="button">← Volver a búsqueda</button>
          <label className="field">
            <span>Nombre completo</span>
            <input autoComplete="name" minLength={2} name="full_name" required />
          </label>
          <div className="field-row">
            <label className="field">
              <span>Documento (opcional)</span>
              <input name="document_number" />
            </label>
            <label className="field">
              <span>Teléfono</span>
              <input autoComplete="tel" name="phone" />
            </label>
          </div>
          <label className="field">
            <span>Correo (opcional)</span>
            <input autoComplete="email" name="email" type="email" />
          </label>
          {error && <ErrorNotice>{error}</ErrorNotice>}
          <button className="button button-primary" disabled={saving} type="submit">
            {saving ? 'Guardando...' : 'Guardar prestatario'}
          </button>
        </form>
      )}
      {view === 'detail' && selectedBorrower && (
        <>
        <button className="back-link" disabled={manageBusy} onClick={() => {
          setSelectedId(null);
          setView('search');
          setSearch((current) => current && ({ ...current }));
        }} type="button">← Volver a búsqueda</button>
        <div className="split-layout borrower-management">
          <form
            className="surface form-stack"
            key={`${selectedBorrower.id}-${editVersion}`}
            onSubmit={saveBorrower}
          >
            <div className="surface-heading">
              <span className="eyebrow-index">DATOS DEL PRESTATARIO</span>
              <h3>Editar {selectedBorrower.full_name}</h3>
              <RecordIdentifier label="ID del prestatario" value={selectedBorrower.id} />
            </div>
            <label className="field">
              <span>Nombre completo</span>
              <input defaultValue={selectedBorrower.full_name} maxLength={255} minLength={2} name="full_name" required />
            </label>
            <div className="field-row">
              <label className="field">
                <span>Documento</span>
                <input defaultValue={selectedBorrower.document_number ?? ''} maxLength={50} name="document_number" />
              </label>
              <label className="field">
                <span>Teléfono</span>
                <input defaultValue={selectedBorrower.phone ?? ''} maxLength={30} name="phone" />
              </label>
            </div>
            <label className="field">
              <span>Correo</span>
              <input defaultValue={selectedBorrower.email ?? ''} name="email" type="email" />
            </label>
            <label className="field">
              <span>Dirección</span>
              <input defaultValue={selectedBorrower.address ?? ''} maxLength={500} name="address" />
            </label>
            <label className="field">
              <span>Estado del prestatario</span>
              <select defaultValue={selectedBorrower.status} name="status">
                <option value="ACTIVE">Activo</option>
                <option value="INACTIVE">Inactivo</option>
              </select>
              <small>Desactivar cierra el acceso al portal. Reactivar no habilita automáticamente la cuenta del portal.</small>
            </label>
            <button className="button button-primary" disabled={manageBusy} type="submit">
              {manageBusy ? 'Guardando...' : 'Guardar cambios'}
            </button>
          </form>

          <div className="surface">
            <div className="surface-heading">
              <span className="eyebrow-index">ACCESO PERSONAL</span>
              <h3>Portal del prestatario</h3>
            </div>
            {selectedBorrower.portal_account ? (
              <p className="section-copy">
                Cuenta: {selectedBorrower.portal_account.email} ·{' '}
                {selectedBorrower.portal_account.status === 'ACTIVE' ? 'Activa' : 'Sin acceso'}
              </p>
            ) : selectedBorrower.status === 'INACTIVE' ? (
              <p className="section-copy">Activa al prestatario antes de crear su cuenta de portal.</p>
            ) : (
              <form className="form-stack" onSubmit={createPortal}>
                <p className="section-copy">Crea el acceso y comparte los datos de forma segura.</p>
                <label className="field">
                  <span>Correo de acceso</span>
                  <input autoComplete="email" name="email" required type="email" />
                </label>
                <label className="field">
                  <span>Contraseña temporal</span>
                  <input autoComplete="new-password" maxLength={128} minLength={12} name="password" required type="password" />
                </label>
                <button className="button button-outline" disabled={manageBusy} type="submit">
                  {manageBusy ? 'Guardando...' : 'Crear acceso al portal'}
                </button>
              </form>
            )}
            {manageError && <ErrorNotice>{manageError}</ErrorNotice>}
          </div>
        </div>
        </>
      )}
    </section>
  );
}

export function PortfolioWorkspace({
  isOwner,
  onOpenLoan,
  refreshKey,
}: {
  isOwner: boolean;
  onOpenLoan: (loanId: string) => void;
  refreshKey: number;
}) {
  return (
    <ToastBoundary>
      <PortfolioContent isOwner={isOwner} onOpenLoan={onOpenLoan} refreshKey={refreshKey} />
    </ToastBoundary>
  );
}

function PortfolioContent({
  isOwner,
  onOpenLoan,
  refreshKey,
}: {
  isOwner: boolean;
  onOpenLoan: (loanId: string) => void;
  refreshKey: number;
}) {
  const toast = useToast();
  const [result, setResult] = useState<{ items: LoanSummary[]; total: number; page: number; page_size: number } | null>(null);
  const [borrowers, setBorrowers] = useState<BorrowerSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [showForm, setShowForm] = useState(false);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);
  const [searchInput, setSearchInput] = useState('');
  const [statusInput, setStatusInput] = useState('');
  const [filters, setFilters] = useState({ search: '', status: '' });
  const [reloadVersion, setReloadVersion] = useState(0);

  useEffect(() => {
    if (!isOwner) return;
    let active = true;
    getBorrowers()
      .then((rows) => { if (active) setBorrowers(rows); })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); });
    return () => { active = false; };
  }, [isOwner, refreshKey]);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    getLoansPage({
      page,
      pageSize,
      search: filters.search || undefined,
      status: filters.status || undefined,
    })
      .then((data) => {
        if (!active) return;
        setResult(data);
        if (data.items.length === 0 && data.total > 0 && page > 1) {
          setPage(Math.ceil(data.total / pageSize));
        }
      })
      .catch((cause: unknown) => { if (active) setError(errorText(cause)); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [filters, page, pageSize, refreshKey, reloadVersion]);

  async function submitLoan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const frequencyType = String(form.get('frequency_type')) as FrequencyType;
    const intervalDays = Number(form.get('interval_days'));
    try {
      const loan = await createLoan({
        borrower_id: String(form.get('borrower_id')),
        principal_amount: String(form.get('principal_amount')),
        total_rate_percent: String(form.get('total_rate_percent')),
        term_count: Number(form.get('term_count')),
        frequency_type: frequencyType,
        frequency_config: frequencyType === 'CUSTOM' ? { interval_days: intervalDays } : {},
        start_date: String(form.get('start_date')),
      });
      toast.success(`Préstamo formalizado para ${loan.borrower_name}.`);
      formElement.reset();
      setShowForm(false);
      setPage(1);
      setReloadVersion((value) => value + 1);
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setSaving(false);
    }
  }

  const total = result?.total ?? 0;
  const loans = result?.items ?? [];

  return (
    <section className="workspace-stack">
      <div className="page-heading page-heading-row">
        <div>
          <p className="section-kicker">Préstamos</p>
          <h2>{isOwner ? 'Cartera activa' : 'Préstamos asignados'}</h2>
          <p className="section-copy">Consulta contratos, cuotas y movimientos de cada préstamo.</p>
        </div>
        {isOwner && (
          <Button
            onClick={() => setShowForm((visible) => !visible)}
            variant="dark"
          >
            {showForm ? 'Cerrar formulario' : 'Formalizar préstamo'}
          </Button>
        )}
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}

      {isOwner && showForm && (
        <form className="surface loan-form" onSubmit={submitLoan}>
          <div className="surface-heading">
            <span className="eyebrow-index">FORMALIZACIÓN</span>
            <h3>Nuevo préstamo</h3>
          </div>
          <div className="field-row field-row-three">
            <label className="field">
              <span>Prestatario</span>
              <select name="borrower_id" required>
                <option value="">Selecciona una persona</option>
                {borrowers
                  .filter((borrower) => borrower.status === 'ACTIVE')
                  .map((borrower) => (
                    <option key={borrower.id} value={borrower.id}>
                      {borrower.full_name}
                    </option>
                  ))}
              </select>
            </label>
            <label className="field">
              <span>Capital (BOB)</span>
              <input min="0.01" name="principal_amount" required step="0.01" type="number" />
            </label>
            <label className="field">
              <span>Interés total (%)</span>
              <input min="0" name="total_rate_percent" required step="0.0001" type="number" />
            </label>
          </div>
          <div className="field-row field-row-three">
            <label className="field">
              <span>Número de cuotas</span>
              <input max="1000" min="1" name="term_count" required type="number" />
            </label>
            <label className="field">
              <span>Frecuencia</span>
              <select defaultValue="DAILY" name="frequency_type">
                <option value="DAILY">Diaria</option>
                <option value="WEEKLY">Semanal</option>
                <option value="BIWEEKLY">Quincenal</option>
                <option value="MONTHLY">Mensual</option>
                <option value="CUSTOM">Personalizada</option>
              </select>
            </label>
            <label className="field">
              <span>Fecha inicial</span>
              <input defaultValue={new Date().toISOString().slice(0, 10)} name="start_date" required type="date" />
            </label>
          </div>
          <label className="field custom-interval">
            <span>Intervalo personalizado (días)</span>
            <input max="365" min="1" name="interval_days" type="number" />
          </label>
          {borrowers.length === 0 && (
            <p className="inline-hint">Primero registra un prestatario activo.</p>
          )}
          <Button disabled={saving || borrowers.length === 0} loading={saving} type="submit">
            {saving ? 'Calculando cronograma...' : 'Formalizar y generar cuotas'}
          </Button>
        </form>
      )}

      <div className="surface">
        <div className="surface-heading surface-heading-row">
          <div>
            <span className="eyebrow-index">CONTRATOS</span>
            <h3>Préstamos</h3>
          </div>
          <span className="count-chip">{total}</span>
        </div>
        <form
          className="borrower-search-form loan-filter-form"
          onSubmit={(event) => {
            event.preventDefault();
            setPage(1);
            setFilters({ search: searchInput.trim(), status: statusInput });
          }}
        >
          <label className="field">
            <span>Buscar prestatario</span>
            <input
              maxLength={255}
              placeholder="Nombre del prestatario"
              value={searchInput}
              onChange={(event) => setSearchInput(event.target.value)}
            />
          </label>
          <label className="field">
            <span>Estado</span>
            <select value={statusInput} onChange={(event) => setStatusInput(event.target.value)}>
              <option value="">Todos</option>
              <option value="ACTIVO">Activo</option>
              <option value="ATRASADO">Atrasado</option>
              <option value="CERRADO">Cerrado</option>
              <option value="CANCELADO">Cancelado</option>
            </select>
          </label>
          <button className="button button-dark" type="submit">Buscar</button>
        </form>
        {loading ? (
          <LoadingState label="Cargando préstamos..." rows={5} />
        ) : loans.length === 0 ? (
          <EmptyState>{filters.search || filters.status ? 'No hay préstamos que coincidan con los filtros.' : 'No hay préstamos para mostrar todavía.'}</EmptyState>
        ) : (
          <div className="loan-list">
            {loans.map((loan) => (
              <button
                className="loan-row"
                key={loan.id}
                onClick={() => onOpenLoan(loan.id)}
                type="button"
              >
                <span className="loan-row-main">
                  <strong>{loan.borrower_name}</strong>
                  <small>
                    {loan.term_count} cuotas · {loan.frequency_type.toLowerCase()} ·{' '}
                    {formatDate(loan.start_date)}
                  </small>
                </span>
                <span className="loan-row-amount">
                  <strong>{formatMoney(loan.total_payable)}</strong>
                  <span className={`status-tag ${loan.status.toLowerCase()}`}>
                    {loan.status.toLowerCase()}
                  </span>
                </span>
                <span className="row-arrow" aria-hidden="true">
                  →
                </span>
              </button>
            ))}
          </div>
        )}
        {!loading && result && (
          <Pagination
            ariaLabel="Páginas de préstamos"
            onPage={setPage}
            onPageSizeChange={(size) => { setPageSize(size); setPage(1); }}
            page={page}
            pageSize={pageSize}
            rangeLabel
            total={result.total}
          />
        )}
      </div>
    </section>
  );
}

export function LoanWorkspace(props: {
  loanId: string;
  user: UserSummary;
  refreshKey: number;
  onRecordPayment: (loanId: string, item: InstallmentSummary) => void;
  onRefresh: () => void;
  showHistory?: boolean;
}) {
  return <ToastBoundary><LoanWorkspaceContent {...props} /></ToastBoundary>;
}

function LoanWorkspaceContent({
  loanId,
  user,
  refreshKey,
  onRecordPayment,
  onRefresh,
  showHistory = false,
}: {
  loanId: string;
  user: UserSummary;
  refreshKey: number;
  onRecordPayment: (loanId: string, item: InstallmentSummary) => void;
  onRefresh: () => void;
  showHistory?: boolean;
}) {
  const toast = useToast();
  const isOwner = user.roles.includes('LENDER_OWNER');
  const isCollector = user.roles.includes('COLLECTOR');
  const canOperate = isOwner || isCollector;
  const [loan, setLoan] = useState<LoanDetail | null>(null);
  const [payments, setPayments] = useState<PaymentSummary[]>([]);
  const [condonations, setCondonations] = useState<CondonationSummary[]>([]);
  const [credit, setCredit] = useState<CreditBalanceSummary | null>(null);
  const [assignments, setAssignments] = useState<AssignmentSummary[]>([]);
  const [collectors, setCollectors] = useState<UserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [scheduleOpen, setScheduleOpen] = useState(false);
  const scheduleId = useId();
  const historyRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!loading && loan && showHistory) historyRef.current?.focus();
  }, [loading, loan, showHistory]);

  useEffect(() => {
    setScheduleOpen(false);
  }, [loanId]);

  async function reload() {
    const [loanData, paymentRows, condonationRows] = await Promise.all([
      getLoan(loanId),
      getLoanPayments(loanId),
      getLoanCondonations(loanId),
    ]);
    const balance = await getCreditBalance(loanData.borrower_id);
    setLoan(loanData);
    setPayments(paymentRows);
    setCondonations(condonationRows);
    setCredit(balance);
  }

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    Promise.all([
      getLoan(loanId),
      getLoanPayments(loanId),
      getLoanCondonations(loanId),
    ])
      .then(async ([loanData, paymentRows, condonationRows]) => {
        const balance = await getCreditBalance(loanData.borrower_id);
        if (!active) return;
        setLoan(loanData);
        setPayments(paymentRows);
        setCondonations(condonationRows);
        setCredit(balance);
      })
      .catch((cause: unknown) => {
        if (active) setError(errorText(cause));
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [loanId, refreshKey]);

  useEffect(() => {
    if (!isOwner) return;
    let active = true;
    Promise.all([getAssignments(loanId), getUsers()])
      .then(([assignmentRows, userRows]) => {
        if (!active) return;
        setAssignments(assignmentRows);
        setCollectors(
          userRows.filter(
            (account) => account.roles.includes('COLLECTOR') && account.status === 'ACTIVE',
          ),
        );
      })
      .catch((cause: unknown) => {
        if (active) setError(errorText(cause));
      });
    return () => {
      active = false;
    };
  }, [isOwner, loanId, refreshKey]);

  async function handleCondonation(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!loan) return;
    setBusy(true);
    setError('');
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    try {
      await createCondonation(loan.id, {
        installment_id: String(form.get('installment_id')),
        principal_amount: String(form.get('principal_amount') || '0'),
        interest_amount: String(form.get('interest_amount') || '0'),
        reason: String(form.get('reason') || ''),
      });
      toast.success(isOwner ? 'Condonación aplicada y registrada.' : 'Solicitud de condonación enviada.');
      formElement.reset();
      await reload();
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleCondonationDecision(condonationId: string, approved: boolean) {
    setBusy(true);
    setError('');
    try {
      await decideCondonation(condonationId, approved);
      toast.success(approved ? 'Condonación autorizada.' : 'Solicitud rechazada.');
      await reload();
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleReversal(
    event: FormEvent<HTMLFormElement>,
    paymentId: string,
  ) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true);
    setError('');
    try {
      await createReversal(paymentId, {
        amount_reversed: String(form.get('amount_reversed') || ''),
        reason: String(form.get('reason') || ''),
        reviewed_dependents: form.get('reviewed_dependents') === 'on',
      });
      toast.success(isOwner ? 'Reversión aplicada.' : 'Solicitud de reversión enviada.');
      formElement.reset();
      await reload();
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleReversalDecision(
    reversalId: string,
    approved: boolean,
    reviewedDependents: boolean,
  ) {
    setBusy(true);
    setError('');
    try {
      await decideReversal(reversalId, approved, reviewedDependents);
      toast.success(approved ? 'Reversión autorizada.' : 'Solicitud rechazada.');
      await reload();
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleCreditApplication(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!loan || !credit) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true);
    setError('');
    try {
      await applyCredit(loan.borrower_id, {
        loan_id: loan.id,
        installment_id: String(form.get('installment_id')),
        amount: String(form.get('amount') || ''),
        confirmation_source: isOwner ? 'LENDER_DECISION' : 'BORROWER_INSTRUCTION',
      });
      toast.success('Saldo a favor aplicado a la cuota seleccionada.');
      formElement.reset();
      await reload();
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleAssign(collectorUserId: string) {
    if (!loan) return;
    setBusy(true);
    setError('');
    try {
      await assignCollector(loan.id, collectorUserId);
      setAssignments(await getAssignments(loan.id));
      toast.success('Cobrador asignado al préstamo.');
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  async function handleUnassign(assignmentId: string) {
    if (!loan) return;
    setBusy(true);
    setError('');
    try {
      await unassignCollector(loan.id, assignmentId);
      setAssignments(await getAssignments(loan.id));
      toast.success('Cobrador desasignado. El historial se conservó.');
      onRefresh();
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setBusy(false);
    }
  }

  if (loading) return <LoadingState label="Cargando préstamo..." rows={4} />;
  if (error && !loan) return <ErrorNotice>{error}</ErrorNotice>;
  if (!loan) return <EmptyState>No se encontró el préstamo solicitado.</EmptyState>;

  const installments = loan.schedule?.installments ?? [];
  const pendingInstallments = installments.filter((item) => Number(item.total_balance) > 0);

  return (
    <section className="workspace-stack">
      <div className="page-heading page-heading-row">
        <div>
          <p className="section-kicker">Detalle del préstamo</p>
          <h2>{loan.borrower_name}</h2>
          <p className="section-copy">
            {formatMoney(loan.principal_amount)} de capital · {loan.term_count} cuotas ·{' '}
            {loan.status.toLowerCase()}
          </p>
        </div>
        <span className="contract-total">
          <small>Total acordado</small>
          <strong>{formatMoney(loan.total_payable)}</strong>
        </span>
      </div>
      {error && <ErrorNotice>{error}</ErrorNotice>}

      <div className="surface">
        <button aria-controls={scheduleId} aria-expanded={scheduleOpen}
          className="surface-heading surface-heading-row schedule-toggle"
          onClick={() => setScheduleOpen((open) => !open)} type="button">
          <span>
            <span className="eyebrow-index">CRONOGRAMA VIGENTE</span>
            <span className="schedule-toggle-title">Cuotas</span>
          </span>
          <span className="schedule-toggle-indicators">
            <span className="count-chip">{installments.length}</span>
            <span aria-hidden="true" className={`schedule-chevron${scheduleOpen ? ' is-open' : ''}`}>⌄</span>
          </span>
        </button>
        <div id={scheduleId} hidden={!scheduleOpen}>
        {installments.length === 0 ? (
          <EmptyState>Este préstamo todavía no tiene cronograma.</EmptyState>
        ) : (
          <div className="installment-list">
            {installments.map((installment) => (
              <div className="installment-row" key={installment.id}>
                <span className="installment-number">
                  {String(installment.installment_number).padStart(2, '0')}
                </span>
                <span className="installment-date">
                  <strong>
                    {formatDate(
                      installment.adjusted_due_date || installment.scheduled_due_date,
                    )}
                  </strong>
                  <small>Cuota {installment.installment_number}</small>
                </span>
                <span className="installment-amounts">
                  <strong>{formatMoney(installment.total_balance)}</strong>
                  <small>
                    Capital {formatMoney(installment.principal_balance)} · Interés{' '}
                    {formatMoney(installment.interest_balance)}
                  </small>
                </span>
                <span className={`status-tag ${installment.status.toLowerCase()}`}>
                  {installment.status.toLowerCase().replace(/_/g, ' ')}
                </span>
                {canOperate && Number(installment.total_balance) > 0 && (
                  <button
                    className="button button-outline button-small"
                    onClick={() => onRecordPayment(loan.id, installment)}
                    type="button"
                  >
                    Cobrar
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
        </div>
      </div>

      <div className="workspace-columns">
        <div className="surface" ref={historyRef} tabIndex={showHistory ? -1 : undefined}>
          <div className="surface-heading">
            <span className="eyebrow-index">MOVIMIENTOS</span>
            <h3>Pagos recibidos</h3>
          </div>
          {payments.length === 0 ? (
            <EmptyState>Aún no hay pagos registrados.</EmptyState>
          ) : (
            <div className="movement-list">
              {payments.map((payment) => (
                <div className="movement-card" key={payment.id}>
                  <div className="movement-heading">
                    <div>
                      <strong>{formatMoney(payment.amount_received)}</strong>
                      <small>
                        {formatDate(payment.received_at)} · {payment.payment_method.toLowerCase()}
                      </small>
                    </div>
                    <span className="status-tag">{payment.status.toLowerCase()}</span>
                  </div>
                  {payment.notes && <p className="movement-note">{payment.notes}</p>}
                  {payment.reversals?.map((reversal) => (
                    <div className="request-row" key={reversal.id}>
                      <span>
                        Reversión de {formatMoney(reversal.amount_reversed)} ·{' '}
                        {reversal.status.toLowerCase()}
                      </span>
                      {isOwner && reversal.status === 'SOLICITADA' && (
                        <div className="request-actions">
                          <ReversalDecisionControls
                            busy={busy}
                            reversal={reversal}
                            onDecide={handleReversalDecision}
                          />
                        </div>
                      )}
                    </div>
                  ))}
                  {canOperate && payment.status !== 'REVERTIDO_TOTAL' && (
                    <ReversalForm
                      busy={busy}
                      onSubmit={(event) => handleReversal(event, payment.id)}
                    />
                  )}
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="surface adjustment-stack">
          <div className="surface-heading">
            <span className="eyebrow-index">AJUSTES</span>
            <h3>Condonaciones y saldo a favor</h3>
          </div>
          {credit && (
            <div className="credit-balance">
              <span>Saldo a favor disponible</span>
              <strong>{formatMoney(credit.available_balance)}</strong>
            </div>
          )}
          {canOperate && credit && Number(credit.available_balance) > 0 && pendingInstallments.length > 0 && (
            <CreditApplicationForm
              balance={credit.available_balance}
              busy={busy}
              installments={pendingInstallments}
              isOwner={isOwner}
              onSubmit={handleCreditApplication}
            />
          )}
          {canOperate && pendingInstallments.length > 0 && (
            <CondonationForm
              busy={busy}
              installments={pendingInstallments}
              isOwner={isOwner}
              onSubmit={handleCondonation}
            />
          )}
          <div className="request-list">
            {condonations.map((condonation) => (
              <div className="request-row" key={condonation.id}>
                <span>
                  Condonación · {formatMoney(condonation.total_amount)} ·{' '}
                  {condonation.reason}
                </span>
                {isOwner && condonation.status === 'SOLICITADA' ? (
                  <div className="request-actions">
                    <button
                      className="button button-primary button-small"
                      disabled={busy}
                      onClick={() => handleCondonationDecision(condonation.id, true)}
                      type="button"
                    >
                      Aprobar
                    </button>
                    <button
                      className="button button-quiet button-small"
                      disabled={busy}
                      onClick={() => handleCondonationDecision(condonation.id, false)}
                      type="button"
                    >
                      Rechazar
                    </button>
                  </div>
                ) : (
                  <span className="status-tag">{condonation.status.toLowerCase()}</span>
                )}
              </div>
            ))}
          </div>
        </div>
      </div>

      {isOwner && (
        <AssignmentsPanel
          assignments={assignments}
          busy={busy}
          collectors={collectors}
          onAssign={handleAssign}
          onUnassign={handleUnassign}
        />
      )}
      <p className="financial-note">
        Los importes contractuales se conservan. Cada pago, solicitud y ajuste queda registrado
        por el sistema.
      </p>
    </section>
  );
}

function ReversalForm({
  busy,
  onSubmit,
}: {
  busy: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <details className="compact-disclosure">
      <summary>Solicitar reversión</summary>
      <form className="form-stack compact-form" onSubmit={onSubmit}>
        <label className="field">
          <span>Importe a revertir (BOB)</span>
          <input min="0.01" name="amount_reversed" required step="0.01" type="number" />
        </label>
        <label className="field">
          <span>Motivo</span>
          <textarea maxLength={1000} minLength={2} name="reason" required rows={2} />
        </label>
        <label className="confirm-line">
          <input name="reviewed_dependents" type="checkbox" />
          Revisé posibles operaciones dependientes
        </label>
        <button className="button button-outline button-small" disabled={busy} type="submit">
          Enviar solicitud
        </button>
      </form>
    </details>
  );
}

function ReversalDecisionControls({
  busy,
  reversal,
  onDecide,
}: {
  busy: boolean;
  reversal: PaymentSummary['reversals'][number];
  onDecide: (reversalId: string, approved: boolean, reviewedDependents: boolean) => void;
}) {
  const [reviewed, setReviewed] = useState(false);
  return (
    <div className="request-actions">
      {reversal.dependent_operations && (
        <label className="confirm-line">
          <input
            checked={reviewed}
            onChange={(event) => setReviewed(event.target.checked)}
            type="checkbox"
          />
          Revisé operaciones posteriores
        </label>
      )}
      <button
        className="button button-primary button-small"
        disabled={busy || (reversal.dependent_operations && !reviewed)}
        onClick={() => onDecide(reversal.id, true, reviewed || !reversal.dependent_operations)}
        type="button"
      >
        Aprobar
      </button>
      <button
        className="button button-quiet button-small"
        disabled={busy}
        onClick={() => onDecide(reversal.id, false, false)}
        type="button"
      >
        Rechazar
      </button>
    </div>
  );
}

function CondonationForm({
  busy,
  installments,
  isOwner,
  onSubmit,
}: {
  busy: boolean;
  installments: InstallmentSummary[];
  isOwner: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <details className="compact-disclosure">
      <summary>{isOwner ? 'Aplicar condonación' : 'Solicitar condonación'}</summary>
      <form className="form-stack compact-form" onSubmit={onSubmit}>
        <label className="field">
          <span>Cuota afectada</span>
          <select name="installment_id" required>
            {installments.map((item) => (
              <option key={item.id} value={item.id}>
                Cuota {item.installment_number} · {formatMoney(item.total_balance)} pendiente
              </option>
            ))}
          </select>
        </label>
        <div className="field-row">
          <label className="field">
            <span>Capital a condonar</span>
            <input defaultValue="0.00" min="0" name="principal_amount" required step="0.01" type="number" />
          </label>
          <label className="field">
            <span>Interés a condonar</span>
            <input defaultValue="0.00" min="0" name="interest_amount" required step="0.01" type="number" />
          </label>
        </div>
        <label className="field">
          <span>Motivo</span>
          <textarea maxLength={1000} minLength={2} name="reason" required rows={2} />
        </label>
        <button className="button button-outline button-small" disabled={busy} type="submit">
          {isOwner ? 'Aplicar y auditar' : 'Enviar al prestamista'}
        </button>
      </form>
    </details>
  );
}

function CreditApplicationForm({
  balance,
  busy,
  installments,
  isOwner,
  onSubmit,
}: {
  balance: string;
  busy: boolean;
  installments: InstallmentSummary[];
  isOwner: boolean;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <details className="compact-disclosure">
      <summary>Aplicar saldo a favor</summary>
      <form
        className="form-stack compact-form"
        onSubmit={(event) => {
          const form = new FormData(event.currentTarget);
          if (form.get('confirmed') !== 'on') {
            event.preventDefault();
            return;
          }
          onSubmit(event);
        }}
      >
        <label className="field">
          <span>Cuota</span>
          <select name="installment_id" required>
            {installments.map((item) => (
              <option key={item.id} value={item.id}>
                Cuota {item.installment_number} · {formatMoney(item.total_balance)} pendiente
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          <span>Importe (máximo {formatMoney(balance)})</span>
          <input
            max={balance}
            min="0.01"
            name="amount"
            required
            step="0.01"
            type="number"
          />
        </label>
        <label className="confirm-line">
          <input name="confirmed" required type="checkbox" />
          {isOwner
            ? 'Confirmo la aplicación de este saldo a favor.'
            : 'El prestatario confirmó esta aplicación.'}
        </label>
        <button className="button button-outline button-small" disabled={busy} type="submit">
          Aplicar saldo
        </button>
      </form>
    </details>
  );
}

export function AssignmentsPanel({
  assignments,
  busy,
  collectors,
  onAssign,
  onUnassign,
  onReassign,
}: {
  assignments: AssignmentSummary[];
  busy: boolean;
  collectors: UserSummary[];
  onAssign: (collectorUserId: string) => void;
  onUnassign: (assignmentId: string) => void;
  onReassign?: (assignmentId: string, collectorUserId: string) => void;
}) {
  const activeIds = useMemo(
    () =>
      new Set(
        assignments
          .filter((assignment) => assignment.status === 'ACTIVE')
          .map((assignment) => assignment.collector_user_id),
      ),
    [assignments],
  );

  return (
    <div className="surface">
      <div className="surface-heading">
        <span className="eyebrow-index">EQUIPO DE COBRO</span>
        <h3>Cobradores asignados</h3>
      </div>
      <div className="assignment-list">
        {assignments
          .filter((assignment) => assignment.status === 'ACTIVE')
          .map((assignment) => (
            <div className="assignment-row" key={assignment.id}>
              <span className="avatar-mark">{assignment.collector_name?.slice(0, 1) || 'C'}</span>
              <div>
                <strong>{assignment.collector_name || assignment.collector_email}</strong>
                <small>{assignment.collector_email}</small>
              </div>
              {onReassign && <label className="field"><span>Reasignar a</span><select
                disabled={busy || collectors.every((collector) => collector.id === assignment.collector_user_id)}
                value=""
                onChange={(event) => {
                  if (event.currentTarget.value) onReassign(assignment.id, event.currentTarget.value);
                }}
              ><option value="">Selecciona un cobrador</option>{collectors.filter((collector) => collector.id !== assignment.collector_user_id).map((collector) => <option key={collector.id} value={collector.id}>{collector.full_name || collector.email}</option>)}</select></label>}
              <button
                className="button button-quiet button-small"
                disabled={busy}
                onClick={() => onUnassign(assignment.id)}
                type="button"
              >
                Desasignar
              </button>
            </div>
          ))}
        {assignments.filter((assignment) => assignment.status === 'ACTIVE').length === 0 && (
          <EmptyState>No hay cobradores asignados.</EmptyState>
        )}
      </div>
      <label className="field assign-control">
        <span>Agregar otro cobrador</span>
        <select
          disabled={busy || collectors.filter((collector) => !activeIds.has(collector.id)).length === 0}
          onChange={(event) => {
            if (event.currentTarget.value) onAssign(event.currentTarget.value);
            event.currentTarget.value = '';
          }}
          value=""
        >
          <option value="">Selecciona un cobrador activo</option>
          {collectors
            .filter((collector) => !activeIds.has(collector.id))
            .map((collector) => (
              <option key={collector.id} value={collector.id}>
                {collector.full_name || collector.email}
              </option>
            ))}
        </select>
      </label>
      {assignments.some((assignment) => assignment.status === 'INACTIVE') && (
        <details>
          <summary className="data-caption">Ver historial de asignaciones</summary>
          {assignments.filter((assignment) => assignment.status === 'INACTIVE').map((assignment) => (
            <p key={assignment.id}>
              {assignment.collector_name || assignment.collector_email} · Asignado:{' '}
              {cashDateTime(assignment.assigned_at)} · Retirado:{' '}
              {assignment.unassigned_at ? cashDateTime(assignment.unassigned_at) : 'Sin fecha'}
            </p>
          ))}
        </details>
      )}
    </div>
  );
}

export function PaymentDialog({
  loanId,
  installment,
  onClose,
  onSaved,
}: {
  loanId: string;
  installment: InstallmentSummary;
  onClose: () => void;
  onSaved: (payment: PaymentSummary) => void;
}) {
  const [amount, setAmount] = useState(installment.total_balance);
  const [method, setMethod] = useState('EFECTIVO');
  const [notes, setNotes] = useState('');
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);
  const [idempotencyKey] = useState(() => window.crypto.randomUUID());

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError('');
    try {
      const payment = await createPayment(loanId, {
        installment_id: installment.id,
        amount_received: amount,
        payment_method: method,
        notes: notes || undefined,
        idempotency_key: idempotencyKey,
      });
      onSaved(payment);
    } catch (cause) {
      setError(errorText(cause));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="dialog-scrim" role="presentation">
      <section
        aria-labelledby="payment-dialog-title"
        aria-modal="true"
        className="payment-dialog"
        role="dialog"
      >
        <div className="surface-heading">
          <span className="eyebrow-index">REGISTRO DE COBRO</span>
          <h2 id="payment-dialog-title">Cuota {installment.installment_number}</h2>
          <p className="section-copy">
            Saldo pendiente: <strong>{formatMoney(installment.total_balance)}</strong>
          </p>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <label className="field">
            <span>Importe recibido (BOB)</span>
            <input
              autoFocus
              min="0.01"
              onChange={(event) => setAmount(event.target.value)}
              required
              step="0.01"
              type="number"
              value={amount}
            />
          </label>
          <label className="field">
            <span>Medio de pago</span>
            <select onChange={(event) => setMethod(event.target.value)} value={method}>
              <option value="EFECTIVO">Efectivo</option>
              <option value="TRANSFERENCIA">Transferencia</option>
              <option value="QR">QR</option>
              <option value="OTRO">Otro</option>
            </select>
          </label>
          <label className="field">
            <span>Nota (opcional)</span>
            <textarea
              maxLength={1000}
              onChange={(event) => setNotes(event.target.value)}
              rows={2}
              value={notes}
            />
          </label>
          <p className="inline-hint">
            Cualquier excedente no confirmado se conservará como saldo a favor.
          </p>
          {error && <ErrorNotice>{error}</ErrorNotice>}
          <div className="dialog-actions">
            <button className="button button-quiet" onClick={onClose} type="button">
              Cancelar
            </button>
            <button className="button button-primary" disabled={saving} type="submit">
              {saving ? 'Registrando...' : 'Confirmar pago'}
            </button>
          </div>
        </form>
      </section>
    </div>
  );
}
