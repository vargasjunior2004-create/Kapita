import { FormEvent, useEffect, useRef, useState } from 'react';
import {
  Building2,
  CircleUserRound,
  ClipboardCheck,
  Eye,
  EyeOff,
  FileBarChart,
  HandCoins,
  LayoutDashboard,
  KeyRound,
  LogOut,
  ReceiptText,
  ScrollText,
  Users,
  WalletCards,
} from 'lucide-react';
import {
  clearSession,
  changePassword,
  currentUser,
  InstallmentSummary,
  login,
  logout,
  QueueItem,
  UserSummary,
} from './api';
import { OperationsDashboard } from './Dashboard';
import { CashSettlements } from './CashSettlements';
import { CollectorDashboard, CollectorsWorkspace } from './Collectors';
import { ReportsWorkspace } from './Reports';
import { BorrowerPortal } from './BorrowerPortal';
import { LenderViewer } from './LenderViewer';
import { PlatformWorkspace } from './Platform';
import {
  BorrowersWorkspace,
  CollectionQueue,
  LoanWorkspace,
  PaymentDialog,
  PortfolioWorkspace,
} from './Operations';

type Section = 'dashboard' | 'collections' | 'portfolio' | 'borrowers' | 'portal' | 'borrower_loans' | 'borrower_history' | 'borrower_account' | 'reports' | 'collectors' | 'cash' | 'history' | 'security' | 'platform_dashboard' | 'platform_organizations' | 'platform_accounts' | 'platform_audit';

const sectionLabels: Record<Section, string> = {
  dashboard: 'Resumen',
  collections: 'Cobranza',
  portfolio: 'Préstamos',
  borrowers: 'Prestatarios',
  portal: 'Inicio',
  borrower_loans: 'Mis préstamos',
  borrower_history: 'Historial',
  borrower_account: 'Mi cuenta',
  reports: 'Reportes',
  collectors: 'Cobradores',
  cash: 'Arqueos',
  history: 'Historial de cobros',
  security: 'Cambiar contraseña',
  platform_dashboard: 'Dashboard',
  platform_organizations: 'Organizaciones',
  platform_accounts: 'Cuentas de prestamistas',
  platform_audit: 'Auditoría',
};

const sectionIcons: Record<Section, typeof LayoutDashboard> = {
  dashboard: LayoutDashboard,
  collections: HandCoins,
  portfolio: WalletCards,
  borrowers: Users,
  portal: LayoutDashboard,
  borrower_loans: WalletCards,
  borrower_history: ReceiptText,
  borrower_account: CircleUserRound,
  reports: FileBarChart,
  collectors: Users,
  cash: ClipboardCheck,
  history: ReceiptText,
  security: CircleUserRound,
  platform_dashboard: LayoutDashboard,
  platform_organizations: Building2,
  platform_accounts: Users,
  platform_audit: ScrollText,
};

function PasswordSettings({ onChanged, required = false }: { onChanged: () => void; required?: boolean }) {
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [confirmation, setConfirmation] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    if (next !== confirmation) {
      setError('Las contraseñas nuevas no coinciden.');
      return;
    }
    setBusy(true);
    try {
      await changePassword(current, next);
      onChanged();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo cambiar la contraseña.');
    } finally {
      setBusy(false);
    }
  }

  return <section className="workspace-stack">
    <div className="page-heading"><p className="section-kicker">SEGURIDAD DE LA CUENTA</p><h2>Cambiar contraseña</h2><p className="section-copy">{required ? 'Debes cambiar tu contraseña temporal antes de continuar. ' : ''}Al guardar se cerrarán todas tus sesiones. Deberás ingresar nuevamente.</p></div>
    <form className="surface form-stack" onSubmit={submit}>
      <label className="field"><span>Contraseña actual</span><input type="password" autoComplete="current-password" required value={current} onChange={(event) => setCurrent(event.target.value)} /></label>
      <label className="field"><span>Nueva contraseña</span><input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={next} onChange={(event) => setNext(event.target.value)} /></label>
      <label className="field"><span>Confirmar nueva contraseña</span><input type="password" autoComplete="new-password" required minLength={12} maxLength={128} value={confirmation} onChange={(event) => setConfirmation(event.target.value)} /></label>
      {error && <p className="notice notice-error" role="alert">{error}</p>}
      <button className="button button-dark" disabled={busy} type="submit">Guardar contraseña</button>
    </form>
  </section>;
}

function initialSection(user: UserSummary): Section {
  if (user.roles.includes('LENDER_VIEWER')) return 'dashboard';
  if (user.roles.includes('PLATFORM_ADMIN')) return 'platform_dashboard';
  if (user.roles.includes('BORROWER')) return 'portal';
  return 'dashboard';
}

function LoginView({
  onAuthenticated,
  notice,
}: {
  onAuthenticated: (user: UserSummary) => void;
  notice: string;
}) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    const form = new FormData(event.currentTarget);
    try {
      const user = await login(
        String(form.get('email') || ''),
        String(form.get('password') || ''),
        String(form.get('lender_slug') || ''),
      );
      onAuthenticated(user);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo iniciar sesión.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="login-layout">
      <section className="login-story" aria-label="Kapita">
        <div className="brand-lockup">
          <span className="brand-symbol" aria-hidden="true">
            K
          </span>
          <span className="rail-text">Kapita</span>
        </div>
        <div className="story-copy">
          <p className="section-kicker">CUENTAS CLARAS, RUTAS CONCRETAS</p>
          <h1>La cobranza también puede sentirse en orden.</h1>
          <p>
            Préstamos, cuotas y pagos en un mismo lugar. Cada movimiento conserva su
            historia.
          </p>
        </div>
        <div className="receipt-mark" aria-hidden="true">
          <span>BOB</span>
          <strong>15.00</strong>
          <i />
          <i />
          <i />
          <small>REGISTRO / 001</small>
        </div>
        <p className="story-footnote">Hecho para el trabajo diario de prestamistas en Bolivia.</p>
      </section>

      <section className="login-panel">
        <div className="login-panel-inner">
          <p className="section-kicker">ACCESO A TU ESPACIO</p>
          <h2>Bienvenido.</h2>
          <p className="section-copy">Ingresa tus credenciales para continuar.</p>
          {notice && (
            <div className="notice" role="status">
              {notice}
            </div>
          )}
          <form className="form-stack login-form" onSubmit={submit}>
            <label className="field">
              <span>Organización</span>
              <input
                autoComplete="organization"
                name="lender_slug"
                placeholder="nombre-de-tu-negocio"
              />
              <small>El administrador de plataforma puede dejar este campo vacío.</small>
            </label>
            <label className="field">
              <span>Correo electrónico</span>
              <input autoComplete="username" name="email" required type="email" />
            </label>
            <div className="field">
              <label htmlFor="login-password">Contraseña</label>
              <div className="login-password">
                <input
                  autoComplete="current-password"
                  id="login-password"
                  name="password"
                  required
                  type={showPassword ? 'text' : 'password'}
                />
                <button
                  aria-label={showPassword ? 'Ocultar contraseña' : 'Mostrar contraseña'}
                  className="login-password-toggle"
                  onClick={() => setShowPassword((visible) => !visible)}
                  type="button"
                >
                  {showPassword ? (
                    <EyeOff aria-hidden="true" size={20} />
                  ) : (
                    <Eye aria-hidden="true" size={20} />
                  )}
                </button>
              </div>
            </div>
            {error && (
              <div className="notice notice-error" role="alert">
                <span className="notice-mark" aria-hidden="true">
                  !
                </span>
                {error}
              </div>
            )}
            <button className="button button-primary login-submit" disabled={busy} type="submit">
              {busy ? 'Validando...' : 'Entrar a Kapita'}
            </button>
          </form>
          <p className="login-security">
            Tus credenciales se validan de forma segura en el servidor.
          </p>
        </div>
      </section>
    </main>
  );
}

function Workspace({
  user,
  onLogout,
  onPasswordChanged,
}: {
  user: UserSummary;
  onLogout: () => void;
  onPasswordChanged: () => void;
}) {
  const isOwner = user.roles.includes('LENDER_OWNER');
  const isViewer = user.roles.includes('LENDER_VIEWER');
  const isPlatformAdmin = user.roles.includes('PLATFORM_ADMIN');
  const isCollector = user.roles.includes('COLLECTOR');
  const isBorrower = user.roles.includes('BORROWER');
  const canOperate = !isViewer && (isOwner || isCollector);
  const [section, setSection] = useState<Section>(initialSection(user));
  const [selectedLoanId, setSelectedLoanId] = useState<string | null>(null);
  const [loanHistory, setLoanHistory] = useState(false);
  const [cashCollectorId, setCashCollectorId] = useState<string | undefined>();
  const [cashSettlementId, setCashSettlementId] = useState<string | undefined>();
  const [paymentTarget, setPaymentTarget] = useState<{
    loanId: string;
    installment: InstallmentSummary;
  } | null>(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [notice, setNotice] = useState('');
  const [menuOpen, setMenuOpen] = useState(false);
  const menuToggleRef = useRef<HTMLButtonElement>(null);
  const menuCloseRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    if (!menuOpen) return;
    menuCloseRef.current?.focus();
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === 'Escape') {
        setMenuOpen(false);
        menuToggleRef.current?.focus();
      }
    }
    document.addEventListener('keydown', handleKeyDown);
    return () => document.removeEventListener('keydown', handleKeyDown);
  }, [menuOpen]);

  const navigation: Section[] = isViewer
    ? ['dashboard', 'portfolio', 'borrowers']
    : isPlatformAdmin
    ? ['platform_dashboard', 'platform_organizations', 'platform_accounts', 'platform_audit', 'security']
    : isOwner
    ? ['dashboard', 'borrowers', 'portfolio', 'collectors', 'collections', 'cash', 'reports']
    : isCollector
      ? ['dashboard', 'portfolio', 'collections', 'history', 'cash']
      : isBorrower
        ? ['portal', 'borrower_loans', 'borrower_history', 'borrower_account']
        : [];
  const displayName = user.full_name?.trim().split(/\s+/)[0] || user.email;

  function navigate(nextSection: Section) {
    setSelectedLoanId(null);
    setLoanHistory(false);
    setPaymentTarget(null);
    setCashCollectorId(undefined);
    setCashSettlementId(undefined);
    setNotice('');
    setSection(nextSection);
    if (menuOpen) {
      setMenuOpen(false);
      menuToggleRef.current?.focus();
    }
  }

  function closeMenu() {
    setMenuOpen(false);
    menuToggleRef.current?.focus();
  }

  function openLoan(loanId: string, history = false) {
    setSelectedLoanId(loanId);
    setLoanHistory(history);
    setNotice('');
  }

  function recordPayment(loanId: string, installment: QueueItem | InstallmentSummary) {
    setPaymentTarget({
      loanId,
      installment:
        'id' in installment
          ? installment
          : {
              id: installment.installment_id,
              installment_number: installment.installment_number,
              scheduled_due_date: installment.scheduled_due_date,
              adjusted_due_date: installment.adjusted_due_date,
              total_scheduled: installment.total_balance,
              total_balance: installment.total_balance,
              principal_balance: installment.principal_balance,
              interest_balance: installment.interest_balance,
              status: installment.status,
            },
    });
  }

  async function handleLogout() {
    await onLogout();
  }

  return (
    <div className="app-shell">
      {menuOpen && (
        <button
          aria-label="Cerrar menú"
          className="menu-backdrop"
          onClick={closeMenu}
          tabIndex={-1}
          type="button"
        />
      )}
      <aside className={menuOpen ? 'side-rail menu-open' : 'side-rail'} id="main-menu">
        <a
          className="brand-lockup"
          href="#inicio"
          onClick={(event) => {
            event.preventDefault();
            navigate(initialSection(user));
          }}
        >
          <span className="brand-symbol" aria-hidden="true">
            K
          </span>
          <span>Kapita</span>
        </a>
        <button
          aria-label="Cerrar menú de navegación"
          className="menu-close"
          onClick={closeMenu}
          ref={menuCloseRef}
          type="button"
        >
          <span aria-hidden="true">×</span>
        </button>
        <div className="rail-divider" />
        <p className="rail-label">ESPACIO DE TRABAJO</p>
        <nav aria-label="Navegación principal" className="side-nav">
          {navigation.map((item) => {
            const Icon = sectionIcons[item];
            return (
              <button
                aria-current={section === item && !selectedLoanId ? 'page' : undefined}
                className={section === item && !selectedLoanId ? 'nav-item active' : 'nav-item'}
                key={item}
                onClick={() => navigate(item)}
                type="button"
              >
                <span className="nav-index"><Icon aria-hidden="true" size={18} /></span>
                <span className="rail-text">{isPlatformAdmin && item === 'security' ? 'Configuración' : isCollector && !isOwner && item === 'portfolio' ? 'Mi cartera' : sectionLabels[item]}</span>
              </button>
            );
          })}
        </nav>
        <div className="rail-bottom">
          <span className="tenant-marker" aria-hidden="true">
            {isViewer ? 'V' : isPlatformAdmin ? 'A' : isBorrower ? 'P' : isCollector ? 'C' : 'L'}
          </span>
          <div className="account-copy">
            <strong>{displayName}</strong>
            <small>
              {isViewer
                ? 'Solo consulta'
                : isOwner
                ? 'Prestamista'
                : isCollector
                  ? 'Cobrador'
                  : isBorrower
                    ? 'Prestatario'
                    : 'Administrador'}
            </small>
          </div>
          {!isViewer && (
            <button className="account-security" onClick={() => navigate('security')} type="button">
              <KeyRound aria-hidden="true" size={16} />
              <span className="rail-text">Cambiar contraseña</span>
            </button>
          )}
          <button
            className="logout-button"
            onClick={handleLogout}
            type="button"
          >
            <LogOut aria-hidden="true" size={16} />
            <span className="rail-text">Cerrar sesión</span>
          </button>
        </div>
      </aside>

      <main className="work-area">
        <header className="topline">
          <div>
            <button
              aria-controls="main-menu"
              aria-expanded={menuOpen}
              className="menu-toggle"
              onClick={() => setMenuOpen(true)}
              ref={menuToggleRef}
              type="button"
            >
              <span aria-hidden="true">☰</span>
              Menú
            </button>
            <span className="topline-label">{isViewer ? 'KAPITA / DEMO' : isPlatformAdmin ? 'KAPITA / PLATAFORMA' : 'KAPITA / OPERACIONES'}</span>
            <span className="topline-separator">/</span>
            <span>{selectedLoanId ? 'Detalle del préstamo' : sectionLabels[section]}</span>
          </div>
          <span className="today-stamp">
            {new Intl.DateTimeFormat('es-BO', {
              weekday: 'short',
              day: 'numeric',
              month: 'long',
            }).format(new Date())}
          </span>
        </header>

        <div className="content-wrap">
          {notice && (
            <div className="notice notice-success" role="status">
              <span className="notice-mark" aria-hidden="true">
                ✓
              </span>
              {notice}
              <button onClick={() => setNotice('')} type="button">
                Cerrar
              </button>
            </div>
          )}

          {selectedLoanId ? (
            <div className="detail-screen">
              <button
                className="back-link"
                onClick={() => setSelectedLoanId(null)}
                type="button"
              >
                ← Volver a {sectionLabels[section].toLowerCase()}
              </button>
              <LoanWorkspace
                loanId={selectedLoanId}
                onRecordPayment={recordPayment}
                onRefresh={() => setRefreshKey((value) => value + 1)}
                refreshKey={refreshKey}
                showHistory={loanHistory}
                user={user}
              />
            </div>
          ) : isPlatformAdmin && section === 'platform_dashboard' ? (
            <PlatformWorkspace key={section} view="summary" />
          ) : isPlatformAdmin && section === 'platform_organizations' ? (
            <PlatformWorkspace key={section} view="organizations" />
          ) : isPlatformAdmin && section === 'platform_accounts' ? (
            <PlatformWorkspace key={section} view="accounts" />
          ) : isPlatformAdmin && section === 'platform_audit' ? (
            <PlatformWorkspace key={section} view="audit" />
          ) : section === 'security' ? (
            <PasswordSettings onChanged={onPasswordChanged} />
          ) : section === 'dashboard' && isViewer ? (
            <LenderViewer refreshKey={refreshKey} section="dashboard" />
          ) : section === 'dashboard' && isOwner ? (
            <OperationsDashboard refreshKey={refreshKey} />
          ) : section === 'dashboard' && isCollector ? (
            <CollectorDashboard refreshKey={refreshKey} onCash={(id) => { navigate('cash'); setCashSettlementId(id); }} />
          ) : section === 'collections' && canOperate ? (
            <CollectionQueue
              onOpenLoan={openLoan}
              onRecordPayment={recordPayment}
              refreshKey={refreshKey}
            />
          ) : section === 'portfolio' && canOperate ? (
            <PortfolioWorkspace
              isOwner={isOwner}
              onOpenLoan={openLoan}
              refreshKey={refreshKey}
            />
          ) : section === 'portfolio' && isViewer ? (
            <LenderViewer refreshKey={refreshKey} section="portfolio" />
          ) : section === 'borrowers' && isOwner ? (
            <BorrowersWorkspace refreshKey={refreshKey} />
          ) : section === 'borrowers' && isViewer ? (
            <LenderViewer refreshKey={refreshKey} section="borrowers" />
          ) : section === 'collectors' && isOwner ? (
            <CollectorsWorkspace onCash={(collectorId) => { navigate('cash'); setCashCollectorId(collectorId); }} />
          ) : section === 'cash' && canOperate ? (
            <CashSettlements isOwner={isOwner} collectorId={cashCollectorId} initialSettlementId={cashSettlementId} />
          ) : section === 'history' && isCollector && !isOwner ? (
            <CollectorDashboard historyOnly refreshKey={refreshKey} />
          ) : section === 'reports' && isOwner ? (
            <ReportsWorkspace />
          ) : isBorrower && ['portal', 'borrower_loans', 'borrower_history', 'borrower_account'].includes(section) ? (
            <BorrowerPortal onOpenLoan={openLoan} onAccount={() => navigate('borrower_account')} onSecurity={() => navigate('security')} refreshKey={refreshKey} view={section === 'borrower_loans' ? 'loans' : section === 'borrower_history' ? 'history' : section === 'borrower_account' ? 'account' : 'home'} />
          ) : (
            <section className="workspace-stack">
              <div className="page-heading">
                <p className="section-kicker">ACCESO</p>
                <h2>Este espacio no tiene operaciones disponibles.</h2>
              </div>
            </section>
          )}
        </div>
      </main>

      {paymentTarget && (
        <PaymentDialog
          installment={paymentTarget.installment}
          key={paymentTarget.installment.id}
          loanId={paymentTarget.loanId}
          onClose={() => setPaymentTarget(null)}
          onSaved={(payment) => {
            setPaymentTarget(null);
            setNotice(`Pago de ${formatAmount(payment.amount_received)} registrado.`);
            setRefreshKey((value) => value + 1);
          }}
        />
      )}
    </div>
  );
}

function formatAmount(value: string) {
  return new Intl.NumberFormat('es-BO', { style: 'currency', currency: 'BOB' }).format(
    Number(value),
  );
}

function LoadingScreen() {
  return (
    <main className="boot-screen">
      <span className="brand-symbol" aria-hidden="true">
        K
      </span>
      <p>Preparando tu espacio de trabajo...</p>
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [ready, setReady] = useState(false);
  const [authNotice, setAuthNotice] = useState('');

  useEffect(() => {
    let active = true;
    currentUser()
      .then((current) => {
        if (active) setUser(current);
      })
      .catch(() => {
        clearSession();
      })
      .finally(() => {
        if (active) setReady(true);
      });
    return () => {
      active = false;
    };
  }, []);

  async function signOut() {
    try {
      await logout();
      setAuthNotice('');
    } catch {
      setAuthNotice(
        'La sesión se cerró en este dispositivo, pero el servidor no confirmó su revocación.',
      );
    } finally {
      setUser(null);
    }
  }

  function passwordChanged() {
    setUser(null);
    setAuthNotice('Contraseña actualizada. Ingresa nuevamente con tu nueva contraseña.');
  }

  if (!ready) return <LoadingScreen />;
  if (!user) {
    return (
      <LoginView
        notice={authNotice}
        onAuthenticated={(authenticated) => {
          setAuthNotice('');
          setUser(authenticated);
        }}
      />
    );
  }
  if (user.must_change_password) {
    return <main className="login-panel password-setup">
      <div className="login-panel-inner">
        <PasswordSettings onChanged={passwordChanged} required />
        <button className="logout-button" onClick={signOut} type="button">Cerrar sesión</button>
      </div>
    </main>;
  }
  return <Workspace onLogout={signOut} user={user} onPasswordChanged={passwordChanged} />;
}
