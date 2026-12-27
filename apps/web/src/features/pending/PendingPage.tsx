import { Link } from 'react-router';
import { useTitle } from '../../app/useTitle';

/** An honest placeholder: no simulated content and no requests. */
export function PendingPage({ title, message }: { title: string; message: string }) {
  useTitle(title);
  return (
    <>
      <h1>{title}</h1>
      <p className="state">{message}</p>
      <p>
        <Link to="/dashboard">Volver al inicio</Link>
      </p>
    </>
  );
}
