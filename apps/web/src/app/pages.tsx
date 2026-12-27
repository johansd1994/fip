import { useRouteError } from 'react-router';
import { PendingPage } from '../features/pending/PendingPage';
import { useTitle } from './useTitle';

const LATER = 'Llega en una entrega posterior de este sprint';

const pending = (path: string, title: string, message = LATER) => ({
  path,
  element: <PendingPage key={path} title={title} message={message} />,
});

export const pendingRoutes = [
  pending('fixtures/:id', 'Partido'),
  pending('teams', 'Equipos'),
  pending('players', 'Jugadores'),
  pending('models', 'Modelos'),
  pending('data', 'Datos'),
  pending('live', 'En vivo', 'Disponible en el Sprint 09'),
  pending('graphs', 'Grafos', 'Disponible en el Sprint 10'),
];

export function NotFound() {
  return <PendingPage title="Página no encontrada" message="La dirección no existe." />;
}

export function RouteError() {
  const error = useRouteError();
  useTitle('Error');
  // Only for whoever is developing: the page itself shows no internals.
  console.error(error);
  return (
    <div className="state error" role="alert">
      <h1>No se pudo mostrar la página</h1>
      <p>Ocurrió un error inesperado.</p>
      <button type="button" onClick={() => window.location.reload()}>
        Recargar
      </button>
    </div>
  );
}
