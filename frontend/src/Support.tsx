import { useEffect, useRef, useState } from 'react';
import { MessageCircle } from 'lucide-react';
import { accountRequest, AccountError, botEntry, deliveryText, telegramEntry, type Session } from './data/account';
import { replyNotificationText, supportLaunch, type ReplyNotification } from './data/support';
import { Dialog } from './ui';
import { useRemote } from './data/useRemote';

export const localTime = (value: string) => new Intl.DateTimeFormat('uz-UZ', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tashkent' }).format(new Date(value));
type Message = { id: number; body: string; from_admin: boolean; created_at: string; unread?: boolean; notification?: ReplyNotification };
type Thread = { messages: Message[]; next_before: number | null; conversation: { resolved: boolean } | null };

export function Conversation({ session, userId, onRead, onRefresh }: { session: Session; userId?: string; onRead?: () => void; onRefresh?: () => void }) {
  const path = userId ? `/admin/conversations/${userId}` : '/support';
  const [before, setBefore] = useState<number | null>(null);
  const data = useRemote(`${path}:${before}`, () => accountRequest<Thread>(`${path}${userId ? '' : '/conversation'}${before ? `?before=${before}` : ''}`, session));
  const [body, setBody] = useState('');
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState('');
  const receipt = useRef<{ body: string; key: string } | null>(null);
  const busy = useRef(false);
  const history = useRef<HTMLDivElement>(null);
  const acknowledged = useRef(new Set<number>());
  const [readIds, setReadIds] = useState(new Set<number>());
  useEffect(() => {
    if (!data.data || !history.current) return;
    let disposed = false;
    let sending = false;
    const visible = new Set<number>();
    const acknowledge = () => {
      const ids = [...visible].filter(id => !acknowledged.current.has(id));
      if (disposed || sending || document.visibilityState !== 'visible' || !ids.length) return;
      sending = true;
      void Promise.all(ids.map(id => accountRequest(`${path}/read`, session, 'POST', { through_id: id }).then(() => {
        if (!disposed) acknowledged.current.add(id);
        return true;
      }).catch(() => false))).then(results => {
        sending = false;
        if (disposed) return;
        setReadIds(new Set(acknowledged.current));
        if (results.some(Boolean)) onRead?.();
        if (results.every(Boolean)) acknowledge();
      });
    };
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) {
        const id = Number((entry.target as HTMLElement).dataset.messageId);
        if (entry.isIntersecting) visible.add(id); else visible.delete(id);
      }
      acknowledge();
    });
    history.current.querySelectorAll('[data-message-id]').forEach(element => observer.observe(element));
    document.addEventListener('visibilitychange', acknowledge);
    return () => { disposed = true; observer.disconnect(); document.removeEventListener('visibilitychange', acknowledge); };
  }, [data.data, path, session.user.id]);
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
    <p className="basis-note">{userId ? 'Javob ilovada saqlanadi. Bot orqali faqat javob haqida xabar beriladi.' : 'Admin javob berganda bot orqali xabar beramiz.'}</p>
    {!userId && session.delivery.status !== 'available' && <div className="basis-note"><p>{deliveryText(session.delivery)}</p>{botEntry(session.delivery.bot_entry_url) && session.delivery.messaging_permission !== 'available' && <a className="text-button" href={botEntry(session.delivery.bot_entry_url)!}>Telegram botni ochish</a>}{onRefresh && <button type="button" className="text-button" onClick={onRefresh}>Ulanishni tekshirish</button>}</div>}
    {data.error && <p role="alert">Xabarlar olinmadi. <button className="text-button" onClick={data.refresh}>Qayta urinish</button></p>}
    {data.loading && <p role="status">Yuklanmoqda…</p>}
    <div className="support-history" ref={history}>
      {before && <button className="text-button" onClick={() => setBefore(null)}>So‘nggi xabarlar</button>}
      {data.data?.next_before && <button className="text-button" onClick={() => setBefore(data.data!.next_before)}>Oldingi xabarlar</button>}
      {data.data?.messages.map(m => <article key={m.id} data-message-id={m.id} className={`support-message ${m.from_admin ? 'admin-reply' : ''}`}><div><strong>{m.from_admin ? 'Admin' : userId ? 'Foydalanuvchi' : 'Siz'}</strong><time dateTime={m.created_at}>{localTime(m.created_at)}</time></div>{!userId && m.unread && !readIds.has(m.id) && <small>Yangi javob</small>}<p>{m.body}</p>{userId && m.from_admin && <small className="reply-delivery-status">{replyNotificationText(m.notification)}</small>}</article>)}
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

export function SupportEntry({ session, onRefresh }: { session: Session | null; onRefresh?: () => void }) {
  const [open, setOpen] = useState(() => supportLaunch(window.Telegram?.WebApp?.initData || '', window.location.search));
  useEffect(() => {
    const navigate = () => { if (supportLaunch(window.Telegram?.WebApp?.initData || '', window.location.search)) setOpen(true); };
    window.addEventListener('kurs:telegram-ready', navigate);
    return () => window.removeEventListener('kurs:telegram-ready', navigate);
  }, []);
  const trigger = useRef<HTMLButtonElement>(null);
  const unread = useRemote(`support-badge:${session?.user.id}`, () => accountRequest<{ unread: number }>('/support/unread', session), { enabled: !!session });
  return <><button ref={trigger} className="text-button support-entry" aria-label={(unread.data?.unread || 0) > 0 ? 'Adminga yozish — o‘qilmagan javob bor' : 'Adminga yozish'} title="Adminga yozish" onClick={() => setOpen(true)}><MessageCircle size={20}/><span className="support-entry-label">Adminga yozish</span>{(unread.data?.unread || 0) > 0 && <span className="unread-dot"/>}</button>
    {open && <Dialog returnFocus={trigger} title="Adminga yozish" onClose={() => setOpen(false)}>{session ? <Conversation key={session.user.id} session={session} onRead={unread.refresh} onRefresh={onRefresh}/> : <><p>Xabar yuborish uchun ilovani Telegram orqali oching va hisobingizga kiring.</p>{telegramEntry(import.meta.env.VITE_TELEGRAM_ENTRY_URL) && <a className="text-button" href={`${telegramEntry(import.meta.env.VITE_TELEGRAM_ENTRY_URL)!.split('?')[0]}?startapp=support`}>Telegram orqali ochish</a>}</>}</Dialog>}
  </>;
}
