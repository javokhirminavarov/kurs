import { useEffect, useRef, useState } from 'react';
import { AccountError, accountRequest, type Session } from './data/account';

declare global { interface Window { Telegram?: { WebApp?: {
  initData?: string; ready?: () => void; viewportHeight?: number;
  BackButton?: { show: () => void; hide: () => void; onClick: (fn: () => void) => void; offClick: (fn: () => void) => void };
  onEvent?: (event: string, fn: () => void) => void; offEvent?: (event: string, fn: () => void) => void;
} } } }
let boot: Promise<Session> | undefined;
const rawData = () => window.Telegram?.WebApp?.initData || '';
function initialize() {
  if (!boot) {
    const data = rawData();
    boot = (async () => {
      let existing: Session | undefined;
      try { existing = await accountRequest<Session>('/auth/me'); } catch (e) { if (!(e instanceof AccountError && e.status === 401)) throw e; }
      if (!data) { if (existing) return existing; throw new AccountError(401, 'Session required'); }
      const digest = Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', new TextEncoder().encode(data))), b => b.toString(16).padStart(2, '0')).join('');
      // This digest is only a reload hint. The live HttpOnly cookie authorizes /me.
      if (existing?.launch_digest === digest) return existing;
      return accountRequest<Session>('/auth/telegram', null, 'POST', { init_data: data });
    })();
    void boot.finally(() => { boot = undefined; }).catch(() => {});
  }
  return boot;
}
export function useAccount() {
  const [session, setSession] = useState<Session | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const generation = useRef(0);
  const current = useRef<Session | null>(null);
  const lastData = useRef('');
  const loggedOut = useRef(false);
  const channel = useRef<BroadcastChannel | null>(null);
  const clear = (message = '') => { generation.current++; current.current = null; setSession(null); setLoading(false); setError(message); };
  async function refresh(initial = false) {
    const version = ++generation.current;
    const data = rawData();
    const changed = data !== lastData.current;
    if (changed) { current.current = null; setSession(null); setLoading(true); loggedOut.current = false; }
    lastData.current = data;
    try {
      const result = initial || changed && !!data && !loggedOut.current ? await initialize() : await accountRequest<Session>('/auth/me');
      if (version !== generation.current) return;
      if ((initial || changed) && current.current?.user.id !== result.user.id) channel.current?.postMessage('changed');
      current.current = result; setSession(result); setError('');
      window.Telegram?.WebApp?.ready?.();
    } catch (e) {
      if (version !== generation.current) return;
      current.current = null; setSession(null);
      setError(e instanceof AccountError && e.status === 401 ? (data ? 'Sessiya tugadi. Ilovani Telegram orqali qayta oching.' : '') : 'Ulanib bo‘lmadi. Qayta urinib ko‘ring.');
    } finally { if (version === generation.current) setLoading(false); }
  }
  useEffect(() => {
    window.Telegram?.WebApp?.ready?.();
    void refresh(true);
    const recheck = () => { if (document.visibilityState === 'visible') void refresh(); };
    const sdkReady = () => { window.Telegram?.WebApp?.ready?.(); if (!loggedOut.current) void refresh(); };
    window.addEventListener('kurs:telegram-ready', sdkReady);
    window.addEventListener('focus', recheck); window.addEventListener('pageshow', recheck); document.addEventListener('visibilitychange', recheck);
    if (typeof BroadcastChannel !== 'undefined') {
      channel.current = new BroadcastChannel('kurs-account');
      channel.current.onmessage = () => { clear(); void refresh(); };
    }
    return () => { generation.current++; window.removeEventListener('kurs:telegram-ready', sdkReady); window.removeEventListener('focus', recheck); window.removeEventListener('pageshow', recheck); document.removeEventListener('visibilitychange', recheck); channel.current?.close(); };
  }, []);
  useEffect(() => {
    if (!session) return;
    const timer = window.setTimeout(() => clear('Sessiya tugadi. Ilovani Telegram orqali qayta oching.'), Math.max(0, Date.parse(session.expires_at) - Date.now()));
    return () => clearTimeout(timer);
  }, [session]);
  const invalidate = () => { clear('Sessiya yoki hisob o‘zgardi. Telegram orqali qayta kiring.'); };
  async function logout() {
    const previous = current.current;
    if (!previous) return;
    setLoading(true); setError('');
    try { await accountRequest('/auth/logout', previous, 'POST'); loggedOut.current = true; clear(); channel.current?.postMessage('changed'); }
    catch (e) { if (e instanceof AccountError && [401, 409].includes(e.status)) invalidate(); else { setLoading(false); setError('Chiqib bo‘lmadi. Qayta urinib ko‘ring.'); } }
  }
  return { session, loading, error, refresh: () => refresh(true), logout, invalidate };
}
