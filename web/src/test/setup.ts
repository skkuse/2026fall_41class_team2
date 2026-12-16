import '@testing-library/jest-dom/vitest';
import { cleanup, configure } from '@testing-library/react';
import { afterAll, afterEach, beforeAll, beforeEach } from 'vitest';
import { mockConfig } from '@/mocks/config';
import { resetMockDb } from '@/mocks/db';
import { server } from '@/mocks/node';

// 병렬 실행으로 느려져도 흔들리지 않게 비동기 찾기를 넉넉히 기다린다.
configure({ asyncUtilTimeout: 5000 });

// jsdom에 없는 브라우저 API
if (!window.matchMedia) {
  window.matchMedia = (query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList;
}
if (!('ResizeObserver' in window)) {
  (window as unknown as { ResizeObserver: unknown }).ResizeObserver = class {
    observe() {}
    unobserve() {}
    disconnect() {}
  };
}
Element.prototype.scrollIntoView ??= function () {};

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
beforeEach(() => {
  Object.assign(mockConfig, {
    scenario: 'normal',
    role: 'admin',
    onboarded: true,
    latency: 0,
    streamDelay: 0,
    timeoutMs: 0,
  });
  resetMockDb();
  localStorage.clear();
});
afterEach(() => {
  cleanup();
  server.resetHandlers();
});
afterAll(() => server.close());
