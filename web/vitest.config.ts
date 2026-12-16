import { defineConfig, mergeConfig } from 'vitest/config';
import viteConfig from './vite.config.ts';

export default mergeConfig(
  viteConfig,
  defineConfig({
    test: {
      globals: true,
      environment: 'jsdom',
      setupFiles: ['./src/test/setup.ts'],
      include: ['src/**/*.test.{ts,tsx}'],
      css: false,
      testTimeout: 15000,
      env: {
        TZ: 'Asia/Seoul',
        VITE_API_URL: 'http://localhost:8000/api/v1',
        VITE_MOCK: '1',
      },
    },
  }),
);
