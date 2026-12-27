import { redirect, type RouteObject } from 'react-router';
import { Loading } from '../components/states';
import { Layout } from './Layout';
import { NotFound, pendingRoutes, RouteError } from './pages';

export const routes: RouteObject[] = [
  {
    path: '/',
    Component: Layout,
    ErrorBoundary: RouteError,
    HydrateFallback: () => <Loading label="Cargando…" />,
    children: [
      {
        // Pathless, so that a failing page keeps the navigation around it.
        ErrorBoundary: RouteError,
        children: [
          { index: true, loader: () => redirect('/dashboard') },
          {
            path: 'dashboard',
            lazy: async () => ({
              Component: (await import('../features/dashboard/DashboardPage')).DashboardPage,
            }),
          },
          {
            path: 'fixtures/:id',
            lazy: async () => ({
              Component: (await import('../features/match/MatchPage')).MatchPage,
            }),
          },
          {
            path: 'teams',
            lazy: async () => ({
              Component: (await import('../features/teams/TeamsPage')).TeamsPage,
            }),
          },
          {
            path: 'players',
            lazy: async () => ({
              Component: (await import('../features/players/PlayersPage')).PlayersPage,
            }),
          },
          ...pendingRoutes,
          { path: '*', Component: NotFound },
        ],
      },
    ],
  },
];
