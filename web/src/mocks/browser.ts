import { setupWorker } from 'msw/browser';
import { loadBrowserConfig, mockConfig } from './config';
import { resetMockDb } from './db';
import { handlers } from './handlers';

/** VITE_MOCK=1: 브라우저 워커로 모든 API를 흉내 낸다. ?scenario=normal|missing_target|… 로 채팅 시나리오를 고른다. */
export async function startMockWorker() {
  loadBrowserConfig();
  resetMockDb();
  if ('serviceWorker' in navigator) {
    try {
      await navigator.serviceWorker.register('/mockServiceWorker.js');
    } catch (e) {
      // Service Worker를 쓸 수 없는 환경(일부 내장 브라우저 등)에서는 fetch를 직접 가로채는 대체 모드로 돈다.
      console.warn('[SKKEY mock] Service Worker를 쓸 수 없어 대체 모드로 전환합니다', e);
      delete (Navigator.prototype as { serviceWorker?: unknown }).serviceWorker;
    }
  }
  await setupWorker(...handlers).start({ onUnhandledFrame: 'bypass', quiet: true });
  console.info(
    `[SKKEY mock] scenario=${mockConfig.scenario} role=${mockConfig.role} onboarded=${mockConfig.onboarded} (?scenario=, ?role=, ?onboarded=0|1)`,
  );
}
