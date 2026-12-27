import { QueryClientProvider } from '@tanstack/react-query';
import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { createBrowserRouter } from 'react-router';
import { RouterProvider } from 'react-router/dom';
import { routes } from './app/routes';
import { createQueryClient } from './lib/query';
import { applyTheme, initialTheme } from './lib/theme';
import './styles.css';

// Before the first paint, so the page does not flash the other theme.
applyTheme(initialTheme());

const root = document.getElementById('root');
if (!root) throw new Error('Missing root node');
createRoot(root).render(
  <StrictMode>
    <QueryClientProvider client={createQueryClient()}>
      <RouterProvider router={createBrowserRouter(routes)} />
    </QueryClientProvider>
  </StrictMode>,
);
