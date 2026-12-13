import { Check, Copy } from 'lucide-react';
import { useState } from 'react';

function useCopy(value: string) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      if (!navigator.clipboard) return;
      await navigator.clipboard.writeText(value);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  }

  return { copied, copy };
}

export function IdentifierValue({ value }: { value: string }) {
  const { copied, copy } = useCopy(value);
  return (
    <div className="identifier-value">
      <code>{value}</code>
      <button className="button button-quiet button-small" onClick={() => void copy()} type="button">
        {copied ? <Check aria-hidden="true" size={14} /> : <Copy aria-hidden="true" size={14} />}
        {copied ? 'Copiado' : 'Copiar'}
      </button>
    </div>
  );
}

export function IdentifierConfirmation({ title, name, fields, onDismiss }: {
  title: string;
  name: string;
  fields: { label: string; value: string }[];
  onDismiss?: () => void;
}) {
  return (
    <section className="surface identifier-confirmation" aria-live="polite">
      <div className="surface-heading">
        <span className="eyebrow-index">REGISTRO GUARDADO</span>
        <h3>{title}</h3>
        <p className="section-copy">{name}</p>
      </div>
      <dl className="identifier-fields">
        {fields.map((field) => (
          <div className="identifier-field" key={field.label}>
            <dt>{field.label}</dt>
            <dd><IdentifierValue value={field.value} /></dd>
          </div>
        ))}
      </dl>
      <p className="section-copy">
        El identificador se generó automáticamente al guardar. Puedes consultarlo después, pero no editarlo.
      </p>
      {onDismiss && (
        <button className="button button-outline button-small" onClick={onDismiss} type="button">Entendido</button>
      )}
    </section>
  );
}

export function RecordIdentifier({ label, value }: { label: string; value: string }) {
  return (
    <div className="identifier-readonly">
      <span className="data-caption">{label}</span>
      <IdentifierValue value={value} />
    </div>
  );
}
