import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { useState } from 'react';
import { createBrowserRouter, RouterProvider } from 'react-router';
import { Toaster } from 'sonner';
import { isApiError } from '@/api/errors';
import type { AuthAdapter } from '@/auth/adapter';
import { createRoutes } from './router';

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        retry: (count, e) => {
          if (isApiError(e) && e.status >= 400 && e.status < 500) return false;
          return count < 1;
        },
        refetchOnWindowFocus: false,
      },
      mutations: { retry: false },
    },
  });
}

export function AppToaster() {
  return (
    <Toaster
      position="bottom-center"
      toastOptions={{
        style: {
          background: 'var(--color-paper)',
          color: 'var(--color-green-dk)',
          border: '1px solid var(--color-line)',
          fontFamily: 'var(--font-sans)',
        },
      }}
    />
  );
}

export function App({ adapter }: { adapter: AuthAdapter }) {
  const [queryClient] = useState(createQueryClient);
  const [router] = useState(() => createBrowserRouter(createRoutes(adapter)));
  return (
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <AppToaster />
    </QueryClientProvider>
  );
}
