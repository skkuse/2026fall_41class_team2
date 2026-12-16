import { fileURLToPath, URL } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import react from '@vitejs/plugin-react';
import { defineConfig, type ProxyOptions } from 'vite';

// docker compose·Codespaces: 웹 개발 서버가 /api와 /auth/v1을 백엔드·로그인 서버로 넘겨 주어,
// 브라우저는 주소 하나(5173)만 쓴다. 두 값이 없으면(평소 pnpm dev) 넘기지 않는다.
const proxy: Record<string, ProxyOptions> = {};
if (process.env.DEV_PROXY_API) proxy['/api'] = { target: process.env.DEV_PROXY_API, changeOrigin: true };
if (process.env.DEV_PROXY_AUTH) proxy['/auth/v1'] = { target: process.env.DEV_PROXY_AUTH, changeOrigin: true };
const inCodespaces = process.env.CODESPACES === 'true';

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    port: 5173,
    strictPort: true,
    proxy,
    // Codespaces는 https://<이름>-5173.app.github.dev 주소로 열고, 변경 알림(HMR)은 443 포트로 받는다
    allowedHosts: ['.app.github.dev'],
    hmr: inCodespaces ? { clientPort: 443 } : undefined,
  },
  preview: { port: 4173 },
});
