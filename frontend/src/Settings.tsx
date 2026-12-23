import { FormEvent, useEffect, useState } from 'react';
import {
  changePassword,
  getLenderProfile,
  LenderProfile,
  updateLenderName,
} from './api';
import { Button } from './ui/Button';
import { LoadingState } from './ui/States';
import { ToastBoundary, useToast } from './ui/Toast';

export function PasswordSettings({
  onChanged,
  required = false,
}: {
  onChanged: () => void;
  required?: boolean;
}) {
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

function statusLabel(status: string) {
  if (status === 'ACTIVE') return 'Activa';
  if (status === 'SUSPENDED') return 'Suspendida';
  if (status === 'INACTIVE') return 'Inactiva';
  return status;
}

export function LenderSettings({ onPasswordChanged }: { onPasswordChanged: () => void }) {
  return <ToastBoundary><LenderSettingsContent onPasswordChanged={onPasswordChanged} /></ToastBoundary>;
}

function LenderSettingsContent({ onPasswordChanged }: { onPasswordChanged: () => void }) {
  const toast = useToast();
  const [profile, setProfile] = useState<LenderProfile | null>(null);
  const [name, setName] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    getLenderProfile()
      .then((current) => {
        if (!active) return;
        setProfile(current);
        setName(current.name);
      })
      .catch((cause) => {
        if (active) {
          setError(cause instanceof Error ? cause.message : 'No se pudo cargar la organización.');
        }
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError('');
    setSaving(true);
    try {
      const updated = await updateLenderName(name);
      setProfile(updated);
      setName(updated.name);
      toast.success('Nombre de la organización actualizado.');
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'No se pudo guardar la organización.');
    } finally {
      setSaving(false);
    }
  }

  return <div className="workspace-stack">
    <section className="workspace-stack">
      <div className="page-heading">
        <p className="section-kicker">CONFIGURACIÓN DE LA ORGANIZACIÓN</p>
        <h2>Datos del negocio.</h2>
        <p className="section-copy">
          El nombre identifica a tu organización en la aplicación. El identificador se usa
          para iniciar sesión y no se puede cambiar.
        </p>
      </div>
      {loading ? (
        <div className="surface"><LoadingState label="Cargando organización..." rows={2} variant="inline" /></div>
      ) : profile ? (
        <form className="surface form-stack" onSubmit={save}>
          <label className="field">
            <span>Nombre de la organización</span>
            <input
              maxLength={255}
              minLength={2}
              onChange={(event) => setName(event.target.value)}
              required
              value={name}
            />
          </label>
          <div className="field-row">
            <label className="field">
              <span>Identificador</span>
              <input readOnly value={profile.slug} />
            </label>
            <label className="field">
              <span>Estado</span>
              <input readOnly value={statusLabel(profile.status)} />
            </label>
          </div>
          {error && <p className="notice notice-error" role="alert">{error}</p>}
          <Button loading={saving} variant="dark" type="submit">
            {saving ? 'Guardando...' : 'Guardar organización'}
          </Button>
        </form>
      ) : (
        <p className="notice notice-error" role="alert">
          {error || 'No se pudo cargar la organización.'}
        </p>
      )}
    </section>
    <PasswordSettings onChanged={onPasswordChanged} />
  </div>;
}
