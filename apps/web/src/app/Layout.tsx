import { useEffect, useRef, useState } from 'react';
import { NavLink, Outlet, useLocation, useNavigation } from 'react-router';
import { applyTheme, initialTheme, store, stored } from '../lib/theme';

const LINKS = [
  ['/dashboard', '◫', 'Inicio'],
  ['/predictions', '◷', 'Predicciones'],
  ['/teams', '▥', 'Equipos'],
  ['/players', '♙', 'Jugadores'],
  ['/models', '◈', 'Modelos'],
  ['/data', '▤', 'Datos'],
  ['/live', '◉', 'En vivo'],
  ['/graphs', '⌘', 'Grafos'],
] as const;

export function Layout() {
  const { pathname } = useLocation();
  const loading = useNavigation().state === 'loading';
  const [theme, setTheme] = useState(initialTheme);
  const [collapsed, setCollapsed] = useState(() => stored('fip-sidebar') === 'collapsed');
  const [menu, setMenu] = useState(false);
  const main = useRef<HTMLElement>(null);
  const shown = useRef(pathname);

  useEffect(() => applyTheme(theme), [theme]);

  // A new page, not a new filter: move the reader to its content.
  useEffect(() => {
    setMenu(false);
    if (shown.current === pathname) return;
    shown.current = pathname;
    window.scrollTo(0, 0);
    main.current?.focus({ preventScroll: true });
  }, [pathname]);

  useEffect(() => {
    if (!menu) return;
    const close = (event: KeyboardEvent) => event.key === 'Escape' && setMenu(false);
    document.addEventListener('keydown', close);
    return () => document.removeEventListener('keydown', close);
  }, [menu]);

  const other = theme === 'dark' ? 'light' : 'dark';

  return (
    <div className="layout" data-collapsed={collapsed}>
      <a className="skip" href="#contenido">
        Saltar al contenido
      </a>
      <div className="sidebar">
        <p className="brand">
          <b>FIP</b>
          <span>Football Intelligence</span>
        </p>
        <button
          type="button"
          className="menu"
          aria-expanded={menu}
          aria-controls="navegacion"
          onClick={() => setMenu(!menu)}
        >
          Menú
        </button>
        <nav id="navegacion" aria-label="Principal" data-open={menu}>
          {LINKS.map(([to, icon, label]) => (
            <NavLink key={to} to={to} title={label} onClick={() => setMenu(false)}>
              <span aria-hidden="true">{icon}</span>
              <span className="label">{label}</span>
            </NavLink>
          ))}
        </nav>
      </div>
      <div className="body">
        <header className="topbar">
          <button
            type="button"
            className="collapse"
            aria-pressed={collapsed}
            aria-label="Contraer menú lateral"
            onClick={() => {
              setCollapsed(!collapsed);
              store('fip-sidebar', collapsed ? 'open' : 'collapsed');
            }}
          >
            {collapsed ? '»' : '«'}
          </button>
          <span className="meta">Datos locales</span>
          <button
            type="button"
            onClick={() => {
              applyTheme(other, true);
              setTheme(other);
            }}
          >
            {other === 'light' ? 'Usar tema claro' : 'Usar tema oscuro'}
          </button>
        </header>
        <main id="contenido" ref={main} tabIndex={-1} aria-busy={loading}>
          {loading && <p className="meta">Cargando…</p>}
          <Outlet />
        </main>
      </div>
    </div>
  );
}
