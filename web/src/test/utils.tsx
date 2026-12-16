import { delay, http, HttpResponse } from 'msw';
import { API, apiError } from '@/mocks/handlers';
import { server } from '@/mocks/node';
import { QueryClientProvider } from '@tanstack/react-query';
import { render } from '@testing-library/react';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { AppToaster, createQueryClient } from '@/App';
import { createMockAdapter } from '@/auth/mockAdapter';
import { createRoutes } from '@/router';

/** 실제 라우트·인증 흐름 그대로, 가짜 세션과 MSW 위에서 화면을 그린다. */
export function renderApp(path = '/', opts: { signedIn?: boolean } = {}) {
  const queryClient = createQueryClient();
  queryClient.setDefaultOptions({
    queries: { ...queryClient.getDefaultOptions().queries, retry: false },
    mutations: { retry: false },
  });
  const adapter = createMockAdapter({ signedIn: opts.signedIn ?? true, persist: false });
  const router = createMemoryRouter(createRoutes(adapter), { initialEntries: [path] });
  const utils = render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
      <AppToaster />
    </QueryClientProvider>,
  );
  return { ...utils, router, queryClient, adapter };
}

type Method = 'get' | 'post' | 'put' | 'patch' | 'delete';

/** 그 엔드포인트가 끝나지 않게 해서 로딩(스켈레톤) 상태를 본다. */
export function hang(method: Method, path: string) {
  server.use(
    http[method](`${API}${path}`, async () => {
      await delay('infinite');
      return HttpResponse.json({});
    }),
  );
}

/** 그 엔드포인트가 500(또는 지정한 오류)을 돌려주게 한다. */
export function fail(
  method: Method,
  path: string,
  status = 500,
  code = 'internal',
  message = '잠시 후 다시 시도해 주세요',
) {
  server.use(http[method](`${API}${path}`, () => apiError(status, code, message)));
}

/** 그 엔드포인트가 주어진 JSON을 돌려주게 한다. */
export function respond(method: Method, path: string, body: unknown, status = 200) {
  server.use(http[method](`${API}${path}`, () => HttpResponse.json(body as never, { status })));
}
