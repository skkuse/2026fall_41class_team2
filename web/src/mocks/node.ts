import { setupServer } from 'msw/node';
import { handlers } from './handlers';

/** vitest용 MSW 서버. */
export const server = setupServer(...handlers);
