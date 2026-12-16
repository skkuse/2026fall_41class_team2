// 생성 타입이 openapi.json과 같은지 확인한다 (CI: 명세를 다시 만들어 diff가 없어야 함).
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const dir = mkdtempSync(join(tmpdir(), 'skkey-api-'));
const out = join(dir, 'schema.d.ts');
try {
  execFileSync('pnpm', ['exec', 'openapi-typescript', 'openapi.json', '-o', out], { stdio: 'inherit' });
  const fresh = readFileSync(out, 'utf8');
  const current = readFileSync('src/api/schema.d.ts', 'utf8');
  if (fresh !== current) {
    console.error('src/api/schema.d.ts가 openapi.json과 다릅니다. `pnpm gen:api`를 실행하세요.');
    process.exit(1);
  }
  console.log('schema.d.ts is up to date');
} finally {
  rmSync(dir, { recursive: true, force: true });
}
