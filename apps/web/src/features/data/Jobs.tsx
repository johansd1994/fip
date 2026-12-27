import { useMutation } from '@tanstack/react-query';
import { useRef, useState } from 'react';
import { ErrorState } from '../../components/states';
import { ApiError, createJob, type Schemas } from '../../lib/api';
import { formatDateTime } from '../../lib/format';
import { useJob } from './queries';

type JobType = Schemas['JobType'];

const TYPES: Record<JobType, { name: string; does: string }> = {
  refresh_metrics: {
    name: 'Recalcular métricas',
    does: 'Recalcula las métricas por equipo y partido a partir de lo ya guardado: inserta, corrige y quita filas derivadas.',
  },
  build_features: {
    name: 'Reconstruir features',
    does: 'Reconstruye las variables previas a cada partido que usan los modelos, sólo de las temporadas abiertas: no lee la temporada sellada.',
  },
};

const STATES: Record<Schemas['JobState'], string> = {
  queued: 'En cola',
  running: 'En curso',
  succeeded: 'Terminado',
  failed: 'Fallido',
};

const ORIGINS = 'http://localhost:5173 o http://127.0.0.1:5173';
const EXPLAINED: Record<string, string> = {
  jobs_disabled:
    'Los trabajos están desactivados. Para activarlos, añade JOBS_ENABLED=true a .env, reinicia la API y arranca el worker en otra terminal: uv run python -m src.pipelines.jobs.cli work',
  origin_not_allowed: `La API no acepta pedidos desde esta dirección. Abre la aplicación en ${ORIGINS}, o añade la dirección a CORS_ORIGINS en .env y reinicia la API.`,
  idempotency_conflict:
    'La clave de este pedido ya se usó para otro tipo de trabajo. Cancela y vuelve a pedirlo.',
  payload_too_large: 'El pedido es demasiado grande para la API.',
};

function Confirm(props: {
  type: JobType;
  intent: string;
  onSent: (id: string) => void;
  onCancel: () => void;
}) {
  const { name, does } = TYPES[props.type];
  // Set before React can render the disabled button: a double click sends one.
  const sending = useRef(false);
  const send = useMutation({
    mutationFn: () => createJob({ type: props.type, idempotency_key: props.intent }),
    onSuccess: (job) => props.onSent(job.job_id),
    onSettled: () => {
      sending.current = false;
    },
  });
  const code = send.error instanceof ApiError ? send.error.code : '';
  return (
    <div className="notice" role="group" aria-label={`Confirmar: ${name}`}>
      <p>
        <strong>{name}.</strong> {does} Sólo lo encola: lo ejecuta el worker local y no consulta al
        proveedor.
      </p>
      <p className="actions">
        <button
          type="button"
          disabled={send.isPending}
          onClick={() => {
            if (sending.current) return;
            sending.current = true;
            send.mutate();
          }}
        >
          Confirmar y encolar
        </button>
        <button type="button" disabled={send.isPending} onClick={props.onCancel}>
          Cancelar
        </button>
      </p>
      {send.error && (
        <div role="alert">
          <p>{EXPLAINED[code] ?? send.error.message}</p>
          {send.error instanceof ApiError && (
            <p className="meta">
              Código: {send.error.code}
              {send.error.requestId && <> · Id de solicitud: {send.error.requestId}</>}
            </p>
          )}
        </div>
      )}
    </div>
  );
}

function Row({ id }: { id: string }) {
  const job = useJob(id);
  const found = job.data;
  return (
    <li>
      <p>
        {found ? (
          <>
            <strong>{TYPES[found.type].name}</strong>: {STATES[found.state]}
            <span className="meta">
              {' '}
              · intento {found.attempts} de {found.max_attempts} · pedido{' '}
              {formatDateTime(found.created_at)}
              {found.error_code && <> · último fallo: {found.error_code}</>}
            </span>
          </>
        ) : (
          <>Trabajo {id}: consultando estado…</>
        )}
      </p>
      {found?.state === 'queued' && (
        <p className="meta">Si sigue en cola, comprueba que el worker esté en marcha.</p>
      )}
      {Boolean(job.error) && <ErrorState error={job.error} onRetry={() => void job.refetch()} />}
    </li>
  );
}

export function Jobs() {
  // One intent from opening the confirmation until it is accepted or cancelled.
  const [intent, setIntent] = useState<{ type: JobType; key: string } | null>(null);
  const [sent, setSent] = useState<string[]>([]);
  return (
    <section aria-labelledby="trabajos">
      <h2 id="trabajos">Trabajos locales</h2>
      <p>
        Dos tareas que trabajan sólo con lo ya guardado. Se siguen mientras esta página esté
        abierta.
      </p>
      <p className="actions">
        {(Object.keys(TYPES) as JobType[]).map((type) => (
          <button
            key={type}
            type="button"
            onClick={() => setIntent({ type, key: crypto.randomUUID() })}
          >
            {TYPES[type].name}
          </button>
        ))}
      </p>
      {intent && (
        <Confirm
          key={intent.key}
          type={intent.type}
          intent={intent.key}
          onCancel={() => setIntent(null)}
          onSent={(id) => {
            setSent((ids) => (ids.includes(id) ? ids : [id, ...ids]));
            setIntent(null);
          }}
        />
      )}
      {sent.length > 0 && (
        <ul className="results" aria-label="Trabajos pedidos en esta página">
          {sent.map((id) => (
            <Row key={id} id={id} />
          ))}
        </ul>
      )}
    </section>
  );
}
