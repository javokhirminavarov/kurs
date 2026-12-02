import { readFileSync, unlinkSync } from 'node:fs';
export default function teardown() {
  // These PIDs are written only by this run's two isolated test server entries.
  // Direct termination works where Windows process-tree inspection is restricted.
  for (const name of ['api', 'vite']) {
    const file = `../.local/auth-test-${name}.pid`;
    const pid = Number(readFileSync(file, 'utf8'));
    if (!Number.isSafeInteger(pid) || pid <= 0) throw new Error('Invalid test process PID');
    try { process.kill(pid); } catch (e) { if ((e as NodeJS.ErrnoException).code !== 'ESRCH') throw e; }
    unlinkSync(file);
  }
}
