import { useEffect, useRef, useState } from 'react';
import { MessageCircle } from 'lucide-react';
import { accountRequest, AccountError, type Session } from './data/account';
import { Dialog } from './ui';
import { useRemote } from './data/useRemote';

export const localTime = (value: string) => new Intl.DateTimeFormat('uz-UZ', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tashkent' }).format(new Date(value));
type Message = { id: number; body: string; from_admin: boolean; created_at: string };
type Thread = { messages: Message[]; next_before: number | null; conversation: { resolved: boolean } | null };

export function Conversation({ session, userId, onRead }: { session: Session; userId?: string; onRead?: () => void }) {
  const path = userId ? `/admin/conversations/${userId}` : '/support';
  const [before, setBefore] = useState<number | null>(null);
  const data = useRemote(`${path}:${before}`, () => accountRequest<Thread>(`${path}${userId ? '' : '/conversation'}${before ? `?before=${before}` : ''}`, session));
  const [body, setBody] = useState('');
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState('');
  const receipt = useRef<{ body: string; key: string } | null>(null);
  const busy = useRef(false);
  const latest = data.data?.messages.at(-1)?.id;
  const acknowledged = useRef(0);
  useEffect(() => {
    if (!latest || before || document.visibilityState !== 'visible' || latest <= acknowledged.current) return;
    let disposed = false;
    void accountRequest(`${path}/read`, session, 'POST', { through_id: latest }).then(() => {
      if (!disposed) { acknowledged.current = latest; onRead?.(); }
    }).catch(() => {});
    return () => { disposed = true; };
  }, [latest, before, data.data]);
  async function submit() {
    if (busy.current || !body.trim()) return;
    busy.current = true; setPending(true); setStatus('');
    const text = body.trim();
    if (receipt.current?.body !== text) receipt.current = { body: text, key: crypto.randomUUID() };
    try {
      await accountRequest(`${path}/messages`, session, 'POST', { body: text }, receipt.current.key);
      setBody(''); receipt.current = null; setBefore(null); data.refresh(); setStatus('Xabar yuborildi.');
    } catch (e) { setStatus(e instanceof AccountError && e.status === 429 ? 'Juda ko‘p xabar. Birozdan keyin urinib ko‘ring.' : 'Yuborilmadi. Qayta urinib ko‘ring.'); }
    finally { busy.current = false; setPending(false); }
  }
  async function resolve() {
    setPending(true); setStatus('');
    try { await accountRequest(`${path}/resolve`, session, 'POST'); data.refresh(); setStatus('Suhbat hal qilindi.'); }
    catch { setStatus('Saqlanmadi. Qayta urinib ko‘ring.'); }
    finally { setPending(false); }
  }
  return <div className="support-thread">
    <p className="basis-note">Javob shu yerda ko‘rinadi. Telegram orqali yuborilmaydi.</p>
    {data.error && <p role="alert">Xabarlar olinmadi. <button className="text-button" onClick={data.refresh}>Qayta urinish</button></p>}
    {data.loading && <p role="status">Yuklanmoqda…</p>}
    <div className="support-history">
      {before && <button className="text-button" onClick={() => setBefore(null)}>So‘nggi xabarlar</button>}
      {data.data?.next_before && <button className="text-button" onClick={() => setBefore(data.data!.next_before)}>Oldingi xabarlar</button>}
      {data.data?.messages.map(m => <article key={m.id} className={`support-message ${m.from_admin ? 'admin-reply' : ''}`}><div><strong>{m.from_admin ? 'Admin' : userId ? 'Foydalanuvchi' : 'Siz'}</strong><time dateTime={m.created_at}>{localTime(m.created_at)}</time></div><p>{m.body}</p></article>)}
      {data.data && !data.data.messages.length && <p>Hali xabar yo‘q. Savolingizni yozing.</p>}
    </div>
    {data.data?.conversation?.resolved && <p className="basis-note">Hal qilingan. Yangi xabar suhbatni qayta ochadi.</p>}
    <form onSubmit={e => { e.preventDefault(); void submit(); }}>
      <label className="field-label" htmlFor="support-body">{userId ? 'Javob' : 'Xabaringiz'}</label>
      <textarea id="support-body" maxLength={2000} rows={4} value={body} disabled={pending} onChange={e => setBody(e.target.value)} required/>
      <div className="support-form-actions"><small>{body.length}/2000</small><button className="primary-button" disabled={pending || !body.trim()}>{pending ? 'Yuborilmoqda…' : 'Yuborish'}</button></div>
    </form>
    <p role="status">{status}</p>
    {userId && <button className="secondary-button" disabled={pending || data.data?.conversation?.resolved} onClick={() => void resolve()}>Hal qilindi</button>}
  </div>;
}

export function SupportEntry({ session }: { session: Session | null }) {
  const [open, setOpen] = useState(false);
  const trigger = useRef<HTMLButtonElement>(null);
  const unread = useRemote(`support-badge:${session?.user.id}`, () => accountRequest<{ unread: number }>('/support/unread', session), { enabled: !!session });
  return <><button ref={trigger} className="text-button support-entry" aria-label={(unread.data?.unread || 0) > 0 ? 'Adminga yozish — o‘qilmagan javob bor' : 'Adminga yozish'} title="Adminga yozish" onClick={() => setOpen(true)}><MessageCircle size={20}/><span className="support-entry-label">Adminga yozish</span>{(unread.data?.unread || 0) > 0 && <span className="unread-dot"/>}</button>
    {open && <Dialog returnFocus={trigger} title="Adminga yozish" onClose={() => setOpen(false)}>{session ? <Conversation key={session.user.id} session={session} onRead={unread.refresh}/> : <p>Xabar yuborish uchun ilovani Telegram orqali oching va hisobingizga kiring.</p>}</Dialog>}
  </>;
}
