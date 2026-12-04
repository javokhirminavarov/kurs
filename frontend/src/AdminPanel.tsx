import { useRef, useState } from 'react';
import { accountRequest, AccountError, type Session } from './data/account';
import { useRemote } from './data/useRemote';
import { Conversation, localTime } from './Support';
import { Dialog } from './ui';

type Counts = { actions: number; users: number };
type Stats = { tracking_started_at: string; new_users: number; active_users: number; returning_users: number; meaningful_users: number;
  current_optins: { daily: number; conditional: number }; features: (Counts & { kind: string })[];
  chart: { day: string; new_users: number; active_users: number }[]; bot: (Counts & { interaction: string })[];
  deliveries: { outcome: string; attempts: number; users: number }[] };
type Campaign = { code: string; name: string; spend: string | null; currency: string | null; acquired: number; activated: number; activation_rate: number | null;
  arrivals: { bot?: number; app?: number }; lifetime_acquired: number; cost_per_acquired: string | null; bot_link: string | null; app_link: string | null };
const features = { bank_open: 'Bank tafsilotlari', calculation: 'Muvaffaqiyatli hisoblash', map_open: 'Xarita ochilishi', directions: 'Yo‘l tugmasi', notification_enabled: 'Bildirishnoma yoqilishi', support_sent: 'Yuborilgan yordam xabarlari' };

function CopyLink({ value, label }: { value: string | null; label: string }) {
  const [copied, setCopied] = useState(false);
  const [failed, setFailed] = useState(false);
  return value ? <div className="campaign-link"><button className="text-button" onClick={() => { void navigator.clipboard.writeText(value).then(() => { setCopied(true); setFailed(false); }).catch(() => setFailed(true)); }}>{copied ? 'Nusxalandi' : label}</button>{failed && <input aria-label={label} value={value} readOnly onFocus={e => e.target.select()}/>}</div> : <small>Bot nomi sozlanmagan</small>;
}

function CampaignForm({ session, existing, saved }: { session: Session; existing?: Campaign; saved: () => void }) {
  const [name, setName] = useState(existing?.name || ''); const [code, setCode] = useState(existing?.code || '');
  const [spend, setSpend] = useState(existing?.spend ?? ''); const [currency, setCurrency] = useState(existing?.currency || 'UZS');
  const [pending, setPending] = useState(false); const [error, setError] = useState('');
  return <form className="campaign-form" onSubmit={e => { e.preventDefault(); if (pending) return; setPending(true); setError('');
    void accountRequest(`/admin/campaigns${existing ? `/${existing.code}` : ''}`, session, existing ? 'PUT' : 'POST', { name, code, spend: spend || null, currency: spend ? currency : null })
      .then(saved).catch(e => setError(e instanceof AccountError && e.status === 409 ? 'Bu kod band. Boshqa kod tanlang.' : 'Saqlanmadi. Maydonlarni tekshirib, qayta urinib ko‘ring.')).finally(() => setPending(false)); }}>
    <label>Nomi<input required maxLength={100} value={name} onChange={e => setName(e.target.value)}/></label>
    <label>Noyob kod<input required pattern="[A-Za-z0-9_-]{1,48}" maxLength={48} value={code} disabled={!!existing} onChange={e => setCode(e.target.value)}/></label>
    <label>Jami xarajat (ixtiyoriy)<input inputMode="decimal" type="number" min="0" step="0.01" value={spend} onChange={e => setSpend(e.target.value)}/></label>
    <label>Valyuta<input required={!!spend} maxLength={3} pattern="[A-Z]{3}" value={currency} onChange={e => setCurrency(e.target.value.toUpperCase())}/></label>
    <button className="primary-button" disabled={pending}>{pending ? 'Saqlanmoqda…' : 'Saqlash'}</button>{error && <p role="alert">{error}</p>}
  </form>;
}

function Statistics({ session }: { session: Session }) {
  const [days, setDays] = useState(7); const [offset, setOffset] = useState(0);
  const data = useRemote(`admin-stats:${days}`, () => accountRequest<Stats>(`/admin/statistics?days=${days}`, session));
  const campaigns = useRemote(`admin-campaigns:${days}:${offset}`, () => accountRequest<{ items: Campaign[]; next_offset: number | null }>(`/admin/campaigns?days=${days}&offset=${offset}`, session));
  const [editing, setEditing] = useState<Campaign | 'new' | null>(null); const trigger = useRef<HTMLElement | null>(null);
  const stats = data.data; const max = Math.max(1, ...stats?.chart.flatMap(d => [d.active_users, d.new_users]) || []);
  return <><div className="admin-toolbar"><div className="segmented" aria-label="Davr">{[[1, 'Bugun'], [7, '7 kun'], [30, '30 kun']].map(([n, label]) => <button key={n} className={days === n ? 'active' : ''} aria-pressed={days === n} onClick={() => { setDays(Number(n)); setOffset(0); }}>{label}</button>)}</div><small>Asia/Tashkent</small></div>
    {data.loading && <p role="status">Statistika yuklanmoqda…</p>}{data.error && <p role="alert">Statistika olinmadi. <button className="text-button" onClick={data.refresh}>Qayta urinish</button></p>}
    {stats && <>
      <p className="basis-note">Kuzatuv boshlangan: {localTime(stats.tracking_started_at)} (Toshkent). Oldingi harakatlar va kampaniyalar tiklanmaydi. Admin va sozlangan test hisoblari chiqarilgan.</p>
      <div className="metric-grid">{[['Yangi foydalanuvchilar', stats.new_users], ['Faol Mini App foydalanuvchilari', stats.active_users], ['Qaytgan foydalanuvchilar', stats.returning_users], ['Muhim harakat qilganlar', stats.meaningful_users]].map(([label, value]) => <article className="panel metric" key={label}><span>{label}</span><strong>{value}</strong></article>)}</div>
      <section className="panel admin-section"><h3>Hozirgi obunalar</h3><p>Kunlik xulosa: <strong>{stats.current_optins.daily}</strong> · Shartli xabarlar: <strong>{stats.current_optins.conditional}</strong></p><p className="basis-note">Joriy yoqilgan sozlamalar soni; tanlangan davrdagi harakatlar yoki yetkazilgan xabarlar emas.</p></section>
      <section className="panel admin-section"><h3>Kunlik yangi va faol foydalanuvchilar</h3><p className="chart-legend"><span>● Yangi</span><span>● Faol</span></p><div className="daily-chart" role="img" aria-label="Kunlik yangi va faol foydalanuvchilar. Aniq sonlar quyidagi jadvalda.">{stats.chart.map(d => <div className="chart-day" key={d.day} title={`${d.day}: ${d.new_users} yangi, ${d.active_users} faol`}><div className="chart-bars"><i style={{ height: `${d.new_users / max * 100}%` }}/><i style={{ height: `${d.active_users / max * 100}%` }}/></div><small>{d.day.slice(8)}</small></div>)}</div><details><summary>Kunlik sonlar</summary><div className="admin-table-wrap"><table><thead><tr><th>Sana</th><th>Yangi</th><th>Faol</th></tr></thead><tbody>{stats.chart.map(d => <tr key={d.day}><td>{d.day}</td><td>{d.new_users}</td><td>{d.active_users}</td></tr>)}</tbody></table></div></details></section>
      <section className="panel admin-section"><h3>Funksiyalardan foydalanish</h3><div className="admin-table-wrap"><table><thead><tr><th>Harakat</th><th>Jami</th><th>Noyob foydalanuvchilar</th></tr></thead><tbody>{Object.entries(features).map(([kind, label]) => { const count = stats.features.find(f => f.kind === kind); return <tr key={kind}><td>{label}</td><td>{count?.actions || 0}</td><td>{count?.users || 0}</td></tr>; })}</tbody></table></div></section>
      <section className="panel admin-section"><h3>Bot va yetkazish</h3><div className="admin-table-wrap"><table><thead><tr><th>Kuzatilgan hodisa</th><th>Jami</th><th>Noyob foydalanuvchilar</th></tr></thead><tbody>{[['start', '/start'], ['block', 'Bloklash'], ['unblock', 'Blokdan chiqarish']].map(([kind, label]) => { const count = stats.bot.find(b => b.interaction === kind); return <tr key={kind}><td>{label}</td><td>{count?.actions || 0}</td><td>{count?.users || 0}</td></tr>; })}{[['delivered', 'Muvaffaqiyatli yetkazish'], ['failed', 'Yetkazish xatosi'], ['retry', 'Qayta urinishga qolgan'], ['uncertain', 'Natijasi noaniq']].map(([kind, label]) => { const count = stats.deliveries.find(d => d.outcome === kind); return <tr key={kind}><td>{label}</td><td>{count?.attempts || 0}</td><td>{count?.users || 0}</td></tr>; })}</tbody></table></div><p className="basis-note">Yetkazish sonlari — qayd etilgan urinishlar. Xabar o‘qilgani yoki ochilgani o‘lchanmaydi. Bloklash faqat Telegram yuborgan hodisalar bo‘yicha.</p></section>
      <details className="panel admin-section"><summary>Ko‘rsatkichlar qanday hisoblanadi?</summary><p>Yangi — davrda birinchi marta Telegram orqali ro‘yxatdan o‘tganlar. Faol — tasdiqlangan yangi Mini App ochilishi yoki foydalanuvchi bajargan harakat. Qaytgan — davrdan oldin ro‘yxatdan o‘tib, davrda faol bo‘lganlar. Muhim harakat — bank tafsiloti, muvaffaqiyatli hisoblash, xarita yoki bildirishnomani muvaffaqiyatli yoqish.</p><p>Sessiya yangilanishi, sahifa qayta chizilishi va fon so‘rovlari faollik emas. Avtorizatsiyasiz tashriflar hisoblanmaydi. Eski ro‘yxatdan o‘tish va yetkazish yozuvlari mavjud bo‘lsa ishlatiladi; tarixiy harakatlar taxmin qilinmaydi.</p></details>
    </>}
    <section className="panel admin-section"><div className="admin-toolbar"><h3>Kampaniyalar</h3><button className="secondary-button" onClick={e => { trigger.current = e.currentTarget; setEditing('new'); }}>Kampaniya yaratish</button></div>
      <p className="basis-note">Havolaga bog‘langan kelishlar; pullik reklama bosilganining isboti emas. Ko‘rishlar, reklama bosishlari va xarajat avtomatik olinmaydi.</p>
      {campaigns.loading && <p role="status">Yuklanmoqda…</p>}{campaigns.error && <p role="alert">Kampaniyalar olinmadi. <button className="text-button" onClick={campaigns.refresh}>Qayta urinish</button></p>}
      <div className="admin-table-wrap"><table className="campaign-table"><thead><tr><th>Kampaniya</th><th>Bot / App kelishlari</th><th>Yangi / faollashgan</th><th>Faollashuv</th><th>Jami xarajat / CPA</th><th>Havolalar</th></tr></thead><tbody>{campaigns.data?.items.map(c => <tr key={c.code}><td><button className="text-button" onClick={e => { trigger.current = e.currentTarget; setEditing(c); }}>{c.name}</button><small>{c.code}</small></td><td>{c.arrivals.bot || 0} / {c.arrivals.app || 0}</td><td>{c.acquired} / {c.activated}</td><td>{c.activation_rate === null ? '—' : `${(c.activation_rate * 100).toFixed(1)}%`}<small>{c.activated} / {c.acquired}</small></td><td>{c.spend === null ? '—' : `${c.spend} ${c.currency}`}<small>CPA: {c.cost_per_acquired === null ? '—' : `${c.cost_per_acquired} ${c.currency}`}</small><small>Jami olingan: {c.lifetime_acquired}</small></td><td><CopyLink value={c.bot_link} label="Bot havolasi"/><CopyLink value={c.app_link} label="Mini App havolasi"/></td></tr>)}</tbody></table></div>
      {campaigns.data && !campaigns.data.items.length && <p>Hali kampaniya yo‘q.</p>}
      <div className="admin-toolbar"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 20))}>Oldingi</button><button className="text-button" disabled={campaigns.data?.next_offset == null} onClick={() => setOffset(campaigns.data!.next_offset!)}>Keyingi</button></div>
      <p className="basis-note">Bot va App ustunlari alohida noyob Telegram foydalanuvchilari. Yangi — birinchi manbasi shu kampaniya bo‘lgan va tanlangan davrda ro‘yxatdan o‘tganlar. Faollashuv = ulardan ro‘yxatdan o‘tgach muhim harakat qilganlar / shu yangi foydalanuvchilar. Keyingi kampaniya tashrifi birinchi manbani o‘zgartirmaydi. Botdan Appga bog‘lanish oynasi: 30 kun. CPA = qo‘lda kiritilgan jami kampaniya xarajati / barcha davrlarda shu kampaniyadan olingan foydalanuvchilar. Valyutalar qo‘shilmaydi.</p>
    </section>
    {editing && <Dialog title={editing === 'new' ? 'Kampaniya yaratish' : 'Kampaniya xarajati'} returnFocus={trigger} onClose={() => setEditing(null)}><CampaignForm session={session} existing={editing === 'new' ? undefined : editing} saved={() => { setEditing(null); campaigns.refresh(); }}/></Dialog>}
  </>;
}

function Inbox({ session }: { session: Session }) {
  const [offset, setOffset] = useState(0); const [selected, setSelected] = useState<{ id: string; name: string } | null>(null);
  const data = useRemote(`admin-inbox:${offset}`, () => accountRequest<{ items: { user_id: string; first_name: string; preview: string; updated_at: string; unread: boolean; resolved: boolean }[]; next_offset: number | null }>(`/admin/conversations?offset=${offset}`, session));
  return <div className={`inbox-layout ${selected ? 'has-conversation' : ''}`}><section className="panel inbox-list" aria-label="Suhbatlar">{data.loading && <p role="status">Yuklanmoqda…</p>}{data.error && <p role="alert">Xabarlar olinmadi. <button className="text-button" onClick={data.refresh}>Qayta urinish</button></p>}{data.data?.items.map(c => <button key={c.user_id} className={`conversation-row ${selected?.id === c.user_id ? 'selected' : ''}`} onClick={() => setSelected({ id: c.user_id, name: c.first_name })}><strong>{c.first_name} {c.unread && <span className="unread-dot" aria-label="O‘qilmagan"/>}</strong><span>{c.preview}</span><small>{localTime(c.updated_at)} · {c.resolved ? 'Hal qilingan' : 'Ochiq'}</small></button>)}{data.data && !data.data.items.length && <p>Hozircha xabar yo‘q.</p>}<div className="admin-toolbar"><button className="text-button" disabled={!offset} onClick={() => setOffset(Math.max(0, offset - 30))}>Oldingi</button><button className="text-button" disabled={data.data?.next_offset == null} onClick={() => setOffset(data.data!.next_offset!)}>Keyingi</button></div></section>
    <section className="panel admin-section inbox-detail">{selected ? <><button className="text-button" onClick={() => { setSelected(null); data.refresh(); }}>← Suhbatlar</button><h3>{selected.name}</h3><Conversation key={selected.id} session={session} userId={selected.id} onRead={data.refresh}/></> : <p>Suhbatni tanlang.</p>}</section></div>;
}

export default function AdminPanel({ session, close }: { session: Session; close: () => void }) {
  const [tab, setTab] = useState<'stats' | 'messages'>('stats');
  return <main className="app-main admin-panel"><div className="admin-toolbar"><h1>Admin</h1><button className="text-button" onClick={close}>← Ilovaga qaytish</button></div><div className="segmented admin-tabs" role="tablist" aria-label="Admin"><button role="tab" aria-selected={tab === 'stats'} className={tab === 'stats' ? 'active' : ''} onClick={() => setTab('stats')}>Statistika</button><button role="tab" aria-selected={tab === 'messages'} className={tab === 'messages' ? 'active' : ''} onClick={() => setTab('messages')}>Xabarlar</button></div>{tab === 'stats' ? <Statistics session={session}/> : <Inbox session={session}/>}</main>;
}
