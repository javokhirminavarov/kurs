// Test runner entry only. Avoid Windows process-tree discovery for teardown.
import '../require-services.mjs';
import { createServer } from 'vite';
import { writeFileSync } from 'node:fs';
writeFileSync('../.local/auth-test-vite.pid', String(process.pid));
const server = await createServer({ mode: 'auth-test', server: { host: '127.0.0.1', port: 5177, strictPort: true } });
await server.listen();
