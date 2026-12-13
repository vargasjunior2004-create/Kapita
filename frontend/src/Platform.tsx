import { FormEvent, useEffect, useState } from 'react';
import { Building2, CirclePause, Landmark, ShieldCheck } from 'lucide-react';
import {
  getPlatformAudit,
  getPlatformOrganizations,
  getPlatformSummary,
  getUsers,
  createOrganization,
  Page,
  PlatformAuditEntry,
  PlatformOrganization,
  PlatformSummary,
  setOrganizationStatus,
  setUserStatus,
  UserSummary,
} from './api';
import { IdentifierConfirmation } from './RecordIdentifier';

export type PlatformView = 'summary' | 'organizations' | 'accounts' | 'audit';

function statusLabel(status: string) {
  if (status === 'ACTIVE') return 'Activa';
  if (status === 'SUSPENDED') return 'Suspendida';
  if (status === 'INACTIVE') return 'Inactiva';
  return status;
}

function dateTime(value: string) {
  return new Intl.DateTimeFormat('es-BO', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/La_Paz',
  }).format(new Date(value));
}

function Pager({ result, onPage }: { result: Page<unknown>; onPage: (page: number) => void }) {
  if (result.total <= result.page_size) return null;
  return <nav aria-label="Paginación" className="borrower-pagination">
    <button className="button button-quiet" disabled={result.page <= 1} onClick={() => onPage(result.page - 1)} type="button">Anterior</button>
    <span>Página {result.page} de {Math.ceil(result.total / result.page_size)}</span>
    <button className="button button-quiet" disabled={result.page * result.page_size >= result.total} onClick={() => onPage(result.page + 1)} type="button">Siguiente</button>
  </nav>;
}

function OrganizationForm({ onCancel, onCreated }: {
  onCancel: () => void;
  onCreated: (created: { id: string; name: string; slug: string }) => void;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const dateParts = new Intl.DateTimeFormat('en-CA', {
    timeZone: 'America/La_Paz', year: 'numeric', month: '2-digit', day: '2-digit',
  }).formatToParts(new Date());
  const datePart = (type: string) => dateParts.find((part) => part.type === type)?.value;
  const today = `${datePart('year')}-${datePart('month')}-${datePart('day')}`;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const created = await createOrganization({
        owner_full_name: String(form.get('owner_full_name') ?? '').trim(),
        owner_document_number: String(form.get('owner_document_number') ?? '').trim(),
        owner_birth_date: String(form.get('owner_birth_date') ?? ''),
        owner_address: String(form.get('owner_address') ?? '').trim(),
        owner_phone: String(form.get('owner_phone') ?? '').trim(),
        name: String(form.get('name') ?? '').trim(),
        owner_email: String(form.get('owner_email') ?? '').trim(),
        owner_password: String(form.get('owner_password') ?? ''),
      });
      onCreated(created.lender);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo registrar la organización.');
    } finally {
      setBusy(false);
    }
  }

  return <form className="surface form-stack" onSubmit={(event) => void submit(event)}>
    <div className="surface-heading">
      <h3>Registrar nueva organización</h3>
      <p className="section-copy">Primero registra los datos del prestamista y después los de su organización.</p>
    </div>
    <div className="platform-form-grid">
      <label className="field"><span>Nombre completo del prestamista</span><input autoComplete="name" name="owner_full_name" minLength={2} maxLength={255} required /></label>
      <label className="field"><span>Número de CI</span><input name="owner_document_number" maxLength={50} required /></label>
      <label className="field"><span>Fecha de nacimiento</span><input autoComplete="bday" name="owner_birth_date" type="date" max={today} required /></label>
      <label className="field"><span>Dirección</span><input autoComplete="street-address" name="owner_address" maxLength={500} required /></label>
      <label className="field"><span>Número de celular</span><input autoComplete="tel" inputMode="tel" maxLength={20} name="owner_phone" pattern="(?:\+591[\s.-]?)?[0-9](?:[\s.-]?[0-9]){7}" required title="8 dígitos, con o sin el prefijo +591" /></label>
      <label className="field"><span>Nombre de la organización</span><input autoComplete="organization" name="name" minLength={2} maxLength={255} required /></label>
    </div>
    <div className="surface-heading">
      <h3>Datos de acceso</h3>
      <p className="section-copy">El prestamista usará el identificador de la organización, su correo y su contraseña para ingresar. El identificador se genera automáticamente al guardar.</p>
    </div>
    <div className="platform-form-grid">
      <label className="field"><span>Correo electrónico del prestamista</span><input autoComplete="email" name="owner_email" type="email" required /></label>
      <div className="field"><label htmlFor="owner-password">Contraseña temporal</label><input id="owner-password" aria-describedby="owner-password-help" autoComplete="new-password" name="owner_password" type="password" minLength={12} maxLength={128} required /><small id="owner-password-help">Mínimo 12 caracteres. Compártela por un medio seguro.</small></div>
    </div>
    <p className="section-copy">El cambio obligatorio de contraseña en el primer acceso aún está pendiente.</p>
    {error && <p className="notice notice-error" role="alert">{error}</p>}
    <div className="platform-form-actions">
      <button className="button button-dark" disabled={busy} type="submit">{busy ? 'Registrando...' : 'Guardar organización'}</button>
      <button className="button button-quiet" disabled={busy} onClick={onCancel} type="button">Cancelar</button>
    </div>
  </form>;
}

export function PlatformWorkspace({ view }: { view: PlatformView }) {
  const [summary, setSummary] = useState<PlatformSummary | null>(null);
  const [organizations, setOrganizations] = useState<Page<PlatformOrganization> | null>(null);
  const [audit, setAudit] = useState<Page<PlatformAuditEntry> | null>(null);
  const [accounts, setAccounts] = useState<UserSummary[]>([]);
  const [page, setPage] = useState(1);
  const [revision, setRevision] = useState(0);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [creating, setCreating] = useState(false);
  const [created, setCreated] = useState<{ id: string; name: string; slug: string } | null>(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError('');
    async function load() {
      try {
        if (view === 'summary') {
          const result = await getPlatformSummary();
          if (active) setSummary(result);
        } else if (view === 'organizations') {
          const [result, users] = await Promise.all([getPlatformOrganizations(page), getUsers('LENDER_OWNER')]);
          if (active) {
            setOrganizations(result);
            setAccounts(users.filter((user) => user.roles.includes('LENDER_OWNER')));
          }
        } else if (view === 'accounts') {
          const users = await getUsers('LENDER_OWNER');
          if (active) setAccounts(users.filter((user) => user.roles.includes('LENDER_OWNER')));
        } else {
          const result = await getPlatformAudit(page);
          if (active) setAudit(result);
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : 'No se pudo cargar la información.');
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, [view, page, revision]);

  async function changeOrganization(organization: PlatformOrganization) {
    const active = organization.status !== 'ACTIVE';
    const action = active ? 'reactivar' : 'suspender';
    if (!window.confirm(`¿Deseas ${action} ${organization.name}? ${active ? 'Sus usuarios podrán iniciar sesión nuevamente.' : 'Se cerrarán las sesiones de sus usuarios.'}`)) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await setOrganizationStatus(organization.id, active ? 'ACTIVE' : 'SUSPENDED');
      setNotice(`Organización ${active ? 'reactivada' : 'suspendida'}.`);
      setRevision((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cambiar el estado.');
    } finally {
      setBusy(false);
    }
  }

  async function changeAccount(account: UserSummary) {
    const active = account.status !== 'ACTIVE';
    const action = active ? 'reactivar' : 'suspender';
    if (!window.confirm(`¿Deseas ${action} la cuenta de ${account.full_name || account.email}?`)) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await setUserStatus(account.id, active ? 'ACTIVE' : 'SUSPENDED');
      setNotice(`Cuenta ${active ? 'reactivada' : 'suspendida'}.`);
      setRevision((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cambiar el estado.');
    } finally {
      setBusy(false);
    }
  }

  const title = view === 'summary' ? 'Resumen de la plataforma'
    : view === 'organizations' ? 'Organizaciones'
      : view === 'accounts' ? 'Cuentas de prestamistas' : 'Auditoría';
  const metrics = summary && [
    { label: 'Organizaciones', value: summary.organizations, icon: Building2 },
    { label: 'Organizaciones activas', value: summary.active_organizations, icon: ShieldCheck },
    { label: 'Organizaciones suspendidas', value: summary.suspended_organizations, icon: CirclePause },
    { label: 'Cuentas de prestamistas', value: summary.lender_accounts, icon: Landmark },
  ];

  return <section className="workspace-stack platform-workspace" aria-labelledby="platform-title">
    <div className="page-heading">
      <p className="section-kicker">ADMINISTRACIÓN / PLATAFORMA</p>
      <h2 id="platform-title">{title}</h2>
      <p className="section-copy">Información y gestión global de Kapita.</p>
      {view === 'organizations' && !creating && <button className="button button-dark" onClick={() => { setCreated(null); setNotice(''); setCreating(true); }} type="button"> + Agregar organización</button>}
    </div>
    {view === 'organizations' && creating && <OrganizationForm onCancel={() => setCreating(false)} onCreated={(organization) => {
      setCreating(false);
      setNotice('');
      setCreated(organization);
      setPage(1);
      setRevision((value) => value + 1);
    }} />}
    {view === 'organizations' && created && <IdentifierConfirmation
      title="Organización registrada"
      name={created.name}
      fields={[
        { label: 'Identificador de acceso', value: created.slug },
        { label: 'ID interno', value: created.id },
      ]}
      onDismiss={() => setCreated(null)}
    />}
    {notice && <p className="notice notice-success" role="status">{notice}</p>}
    {error && <div className="notice notice-error" role="alert">{error} <button className="button button-quiet" onClick={() => setRevision((value) => value + 1)} type="button">Reintentar</button></div>}
    {loading && <div className="surface" role="status">Cargando información...</div>}
    {!loading && !error && view === 'summary' && metrics && <div className="platform-metrics">
      {metrics.map(({ label, value, icon: Icon }) => <article className="platform-metric" key={label}>
        <Icon aria-hidden="true" size={21} />
        <p>{label}</p>
        <strong>{new Intl.NumberFormat('es-BO').format(value)}</strong>
      </article>)}
    </div>}
    {!loading && !error && view === 'organizations' && organizations && <div className="surface">
      {organizations.items.length === 0 ? <p>No hay organizaciones registradas.</p> : <table className="platform-table">
        <thead><tr><th>Organización</th><th>Prestamista propietario</th><th>Registro</th><th>Estado</th><th>Acción</th></tr></thead>
        <tbody>{organizations.items.map((organization) => {
          const owners = accounts.filter((account) => account.lender_id === organization.id);
          return <tr key={organization.id}>
            <td data-label="Organización"><div><strong>{organization.name}</strong><small>Acceso: {organization.slug}</small><small>UUID: {organization.id}</small></div></td>
            <td data-label="Prestamista propietario">{owners.length ? owners.map((owner) => owner.full_name || owner.email).join(', ') : 'Sin propietario'}</td>
            <td data-label="Registro">{dateTime(organization.created_at)}</td>
            <td data-label="Estado"><span className={`status-tag ${organization.status.toLowerCase()}`}>{statusLabel(organization.status)}</span></td>
            <td data-label="Acción"><button className="button button-outline button-small" disabled={busy} onClick={() => void changeOrganization(organization)} type="button">{organization.status === 'ACTIVE' ? 'Suspender' : 'Reactivar'}</button></td>
          </tr>;
        })}</tbody>
      </table>}
      <Pager result={organizations} onPage={setPage} />
    </div>}
    {!loading && !error && view === 'accounts' && <div className="surface">
      <p className="section-copy">Una organización suspendida bloquea el acceso aunque la cuenta esté activa.</p>
      {accounts.length === 0 ? <p>No hay cuentas de prestamistas registradas.</p> : <table className="platform-table">
        <thead><tr><th>Prestamista</th><th>Correo</th><th>Organización</th><th>Estado</th><th>Acción</th></tr></thead>
        <tbody>{accounts.map((account) => <tr key={account.id}>
          <td data-label="Prestamista">{account.full_name || 'Sin nombre'}</td>
          <td data-label="Correo">{account.email}</td>
          <td data-label="Organización">{account.lender_name || 'Sin organización'}</td>
          <td data-label="Estado"><span className={`status-tag ${account.status.toLowerCase()}`}>{statusLabel(account.status)}</span></td>
          <td data-label="Acción">{account.platform_manageable === false
            ? <span>Requiere revisión de permisos</span>
            : <button className="button button-outline button-small" disabled={busy} onClick={() => void changeAccount(account)} type="button">{account.status === 'ACTIVE' ? 'Suspender' : 'Reactivar'}</button>}</td>
        </tr>)}</tbody>
      </table>}
    </div>}
    {!loading && !error && view === 'audit' && audit && <div className="surface">
      {audit.items.length === 0 ? <p>No hay acciones registradas.</p> : <table className="platform-table">
        <thead><tr><th>Fecha y hora</th><th>Usuario</th><th>Acción</th><th>Registro afectado</th><th>Motivo</th></tr></thead>
        <tbody>{audit.items.map((event) => <tr key={event.id}>
          <td data-label="Fecha y hora">{dateTime(event.created_at)}</td>
          <td data-label="Usuario">{event.actor_name || event.actor_user_id || 'Sistema'}</td>
          <td data-label="Acción">{event.action}</td>
          <td data-label="Registro afectado"><div>{event.entity_type}{event.entity_id && <small>{event.entity_id}</small>}</div></td>
          <td data-label="Motivo">{event.reason || '—'}</td>
        </tr>)}</tbody>
      </table>}
      <Pager result={audit} onPage={setPage} />
    </div>}
  </section>;
}
