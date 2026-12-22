import { StrictMode, useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { parseHealth } from './lib/health';
import './styles.css';

function App() {
  const [status, setStatus] = useState('Comprobando…');
  const [theme, setTheme] = useState<'dark' | 'light'>('dark');
  useEffect(() => {
    const abort = new AbortController();
    fetch('/api/v1/health', { signal: abort.signal })
      .then(async (res) => res.ok && parseHealth(await res.json()) === 'ok')
      .then((ok) => setStatus(ok ? 'Disponible' : 'No disponible'))
      .catch(() => { if (!abort.signal.aborted) setStatus('No disponible'); });
    return () => abort.abort();
  }, []);
  return (
    <main data-theme={theme}>
      <header><strong>FIP / Football Intelligence</strong>
        <button onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}>Cambiar tema</button>
      </header>
      <section>
        <p className="eyebrow">ENTORNO LOCAL · SPRINT 00</p>
        <h1>Base de la plataforma</h1>
        <p>El entorno está preparado para integrar datos, modelos y análisis por sprint.</p>
        <div className="panel"><span>API FastAPI</span><strong role="status">{status}</strong></div>
        <p>Los módulos de negocio se habilitarán después de validar la base técnica. No hay datos ni predicciones reales aún.</p>
      </section>
    </main>
  );
}

const root = document.getElementById('root');
if (!root) throw new Error('Missing root node');
createRoot(root).render(<StrictMode><App /></StrictMode>);
