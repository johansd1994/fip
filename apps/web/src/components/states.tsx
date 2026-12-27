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

export function ErrorState({ error, onRetry, stale }: ErrorProps) {
  const found = error instanceof ApiError ? error : null;
  return (
    <div className="state error" role="alert">
      {stale && <p>{stale}</p>}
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

type ErrorProps = {
  error: unknown;
  onRetry: () => void;
  /** Says that what is on screen is the previous answer. */
  stale?: string;
};

type Query<Data> = {
  data: Data | undefined;
  error: unknown;
  refetch: () => unknown;
};

/** The states of one query. A failed refetch never takes cached data off the screen. */
export function Loaded<Data>(props: {
  query: Query<Data>;
  /** What is being read, in the plural or as a mass noun: «los indicadores». */
  name: string;
  children: (data: Data) => ReactNode;
}) {
  const { data, error } = props.query;
  const retry = () => void props.query.refetch();
  if (data === undefined) {
    if (!error) return <Loading label={`Cargando ${props.name}…`} />;
    return <ErrorState error={error} onRetry={retry} />;
  }
  return (
    <>
      {Boolean(error) && (
        <ErrorState
          error={error}
          onRetry={retry}
          stale={`No se pudo actualizar la consulta de ${props.name}; se muestra la respuesta anterior.`}
        />
      )}
      {props.children(data)}
    </>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="state">{children}</p>;
}

export function NotCollected({ label = 'No recopilado' }: { label?: string }) {
  return <span className="missing">{label}</span>;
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
