import type { ReactNode } from 'react';
import { ApiError, type Schemas } from '../lib/api';
import { formatDateTime, sourceLabel } from '../lib/format';

export function Loading({ label }: { label: string }) {
  return (
    <p className="state" role="status">
      {label}
    </p>
  );
}

export function ErrorState({ error, onRetry }: { error: unknown; onRetry: () => void }) {
  const found = error instanceof ApiError ? error : null;
  return (
    <div className="state error" role="alert">
      <p>{found?.message ?? 'No se pudo completar la consulta.'}</p>
      {found && (
        <p className="meta">
          Código: {found.code}
          {found.requestId && <> · Id de solicitud: {found.requestId}</>}
        </p>
      )}
      <button type="button" onClick={onRetry}>
        Reintentar
      </button>
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="state">{children}</p>;
}

export function NotCollected() {
  return <span className="missing">No recopilado</span>;
}

/** Source, observation date and, when the stored data is behind, a warning. */
export function Provenance(props: {
  source: string[];
  asOf: string | null;
  freshness: Schemas['Freshness'];
}) {
  return (
    <>
      {props.freshness.status === 'stale' && (
        <p className="notice" role="status" aria-label="Datos desactualizados">
          Datos desactualizados: lo guardado puede no reflejar los últimos resultados.
        </p>
      )}
      <p className="meta">
        Fuente: {sourceLabel(props.source)} ·{' '}
        {props.asOf
          ? `Datos al ${formatDateTime(props.asOf)} (hora de Bogotá)`
          : 'Sin observaciones'}
      </p>
    </>
  );
}
