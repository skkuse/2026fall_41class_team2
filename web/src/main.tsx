import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { App } from './App';
import './styles/index.css';

async function bootstrap() {
  let adapter;
  // 빌드 시점에 정해지는 값으로 나눠 운영 빌드에 MSW가 들어가지 않게 한다.
  if (import.meta.env.VITE_MOCK === '1' || import.meta.env.VITE_MOCK === 'true') {
    // VITE_MOCK=1: 백엔드·Supabase 없이 MSW와 가짜 로그인 세션으로 돈다 (README 12.5).
    const [{ startMockWorker }, { createMockAdapter }] = await Promise.all([
      import('./mocks/browser'),
      import('./auth/mockAdapter'),
    ]);
    await startMockWorker();
    adapter = createMockAdapter();
  } else {
    const { createSupabaseAdapter } = await import('./auth/supabaseAdapter');
    adapter = createSupabaseAdapter();
  }
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <App adapter={adapter} />
    </StrictMode>,
  );
}

void bootstrap();
