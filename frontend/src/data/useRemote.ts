import { useEffect, useState } from 'react';

/** Key gating hides previous input's values during render, before effects run.
 * Abort plus a disposed guard also protects against transports ignoring abort.
 * Refresh removes the old value; errors never resurrect it. */
export function useRemote<T>(key: string, request: (signal: AbortSignal) => Promise<T>, options: {
  enabled?: boolean; expiry?: (data: T) => string | null; serverTime?: (data: T) => string;
} = {}) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ key: string; revision: number; data?: T; error?: Error }>({ key: '', revision: -1 });
  const enabled = options.enabled !== false;
  useEffect(() => {
    if (!enabled) return;
    const abort = new AbortController();
    let disposed = false;
    const started = Date.now();
    let timer: ReturnType<typeof setTimeout> | undefined;
    const timeout = setTimeout(() => { abort.abort(); if (!disposed) setState({ key, revision, error: new Error('Request timed out') }); }, 15000);
    request(abort.signal).then(data => {
      if (disposed || abort.signal.aborted) return;
      clearTimeout(timeout);
      const expires = options.expiry?.(data);
      const serverNow = options.serverTime?.(data);
      // Subtract the whole request duration: conservative even with clock skew.
      const remaining = expires ? Date.parse(expires) - (serverNow ? Date.parse(serverNow) : Date.now()) - (Date.now() - started) : null;
      if (remaining !== null && remaining <= 0) {
        setState({ key, revision, error: new Error('Quote expired') });
        return;
      }
      setState({ key, revision, data });
      timer = setTimeout(() => setRevision(v => v + 1), Math.min(remaining ?? 60000, 60000));
    }).catch(error => { if (!disposed && !abort.signal.aborted) { clearTimeout(timeout); setState({ key, revision, error }); } });
    return () => { disposed = true; abort.abort(); clearTimeout(timeout); clearTimeout(timer); };
    // The caller's key fully describes the request; function identity is irrelevant.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, revision, enabled]);
  useEffect(() => {
    const refresh = () => setRevision(v => v + 1);
    const visibility = () => { if (document.visibilityState === 'visible') refresh(); };
    window.addEventListener('focus', refresh);
    window.addEventListener('pageshow', refresh);
    document.addEventListener('visibilitychange', visibility);
    return () => { window.removeEventListener('focus', refresh); window.removeEventListener('pageshow', refresh); document.removeEventListener('visibilitychange', visibility); };
  }, []);
  const current = enabled && state.key === key && state.revision === revision;
  return { data: current ? state.data : undefined, error: current ? state.error : undefined, loading: enabled && (!current || (!state.data && !state.error)), refresh: () => setRevision(v => v + 1) };
}
