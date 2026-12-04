import { BankLogo, bankNameForId } from './BankLogo';
import { useEffect, useRef, useState } from 'react';
import { Bell, Clock3, Info, Pause, Pencil, Play, Plus, Trash2 } from 'lucide-react';
import { Dialog, DirectionControl, Toggle } from './ui';
import { t } from './copy';
import { AccountError, accountRequest, ruleInput, telegramEntry, botEntry, deliveryText, validTarget, type Options, type Preferences, type RuleInput, type SavedRule, type Session } from './data/account';
import type { useAccount } from './useAccount';
import { formatDecimal } from './data/decimal';

type Account = ReturnType<typeof useAccount>;
const empty: Preferences = { daily_enabled: false, conditional_enabled: false, digest_currencies: ['USD'], delivery_time: '09:00', timezone: 'Asia/Tashkent' };
const entry = telegramEntry(import.meta.env.VITE_TELEGRAM_ENTRY_URL);
const ruleBankName = (id: string, options: Options) => options.banks.find(bank => bank.id === id)?.name || bankNameForId(id) || 'Tanlangan bank';
const ruleText = (r: RuleInput, options: Options) => `${r.bank_id ? ruleBankName(r.bank_id, options) : 'Istalgan mos bank'} · ${r.currency} · ${r.direction} · ${r.operator === 'gte' ? 'kamida' : 'ko‘pi bilan'} ${validTarget(r.target) ? formatDecimal(r.target) : '…'} so‘m.`;

function RuleDescription({ rule, options }: { rule: RuleInput; options: Options }) {
  const name = rule.bank_id ? ruleBankName(rule.bank_id, options) : '';
  return <span className="rule-description">{rule.bank_id && <BankLogo bankId={rule.bank_id} name={name}/>}<span>{ruleText(rule, options)}</span></span>;
}

export default function ConnectedNotifications({ account }: { account: Account }) {
  const deliveryNotice = account.session ? deliveryText(account.session.delivery) : 'Sozlamalarni saqlash uchun Telegram orqali kiring.';
  return <><div className="page-heading"><p className="eyebrow">{t.alerts}</p><h1>{t.alertTitle}</h1><p>{t.alertSubtitle}</p></div>
    {deliveryNotice && <div className="simulation-note" aria-live="polite"><Info size={18}/><p>{deliveryNotice}</p></div>}
    {account.session && deliveryNotice && <div className="account-bar">{['setup_required', 'bot_unreachable'].includes(account.session.delivery.status) && botEntry(account.session.delivery.bot_entry_url) && <a className="text-button" href={botEntry(account.session.delivery.bot_entry_url)!}>Telegram botni ochish</a>}<button className="text-button" disabled={account.loading} onClick={account.refresh}>Ulanishni tekshirish</button></div>}
    <p className="section-description">Kurslar har kuni 09:00 da (Toshkent vaqti) tekshiriladi.</p>
    {account.error && <p className="delivery-note" role="alert">{account.error} <button className="text-button" onClick={account.refresh}>{t.retry}</button></p>}
    {account.session ? <SavedNotifications key={account.session.user.id} session={account.session} account={account}/> : <>
      {account.loading ? <p role="status">Ulanish tekshirilmoqda…</p> : entry ? <a className="primary-button telegram-entry" href={entry}>Telegram orqali ochish</a> : <p className="section-description">Telegram kirish havolasi hali sozlanmagan. Kurslar va filiallarni kirishsiz ko‘rishingiz mumkin.</p>}
      <div className="notifications-layout"><section className="panel notification-panel"><div className="notification-heading"><span className="feature-icon"><Clock3 size={23}/></span><div><h2>{t.daily}</h2><p>Ulanmagan · o‘chiq</p></div><Toggle label={t.daily} checked={false} disabled onChange={() => {}}/></div><p className="section-description">{t.dailyDescription}</p><div className="form-grid"><label>Valyutalar<select disabled><option>—</option></select></label><label>{t.time}<select disabled><option>09:00</option></select></label></div><p className="timezone"><Clock3 size={14}/>Asia/Tashkent · UTC+5</p><div className="daily-preview"><div className="preview-heading"><span>{t.preview}</span><span>—</span></div><div className="preview-brand"><span className="mini-brand">K.</span><strong>Kurs</strong></div><p>Telegram ulangandan keyin kunlik xabarni alohida yoqishingiz mumkin.</p></div></section><section className="panel notification-panel"><div className="notification-heading"><span className="feature-icon"><Bell size={23}/></span><div><h2>{t.conditional}</h2><p>Ulanmagan · o‘chiq</p></div><Toggle label={t.conditional} checked={false} disabled onChange={() => {}}/></div><p className="section-description">Kurs belgilangan qiymatga yetganda xabar oling.</p><div className="rules-empty"><span className="empty-bell"><Bell size={28}/></span><h3>{t.noRules}</h3><p>Telegram orqali kirib, shart qo‘shing.</p></div><button className="primary-button full-width" disabled><Plus size={19}/>{t.addRule}</button></section></div>
    </>}</>;
}

function SavedNotifications({ session, account }: { session: Session; account: Account }) {
  const [saved, setSaved] = useState<Preferences | null>(null);
  const [draft, setDraft] = useState<Preferences>(empty);
  const [rules, setRules] = useState<SavedRule[]>([]);
  const [options, setOptions] = useState<Options>({ currencies: [], banks: [] });
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState('');
  useEffect(() => {
    if (!notice) return;
    const timer = window.setTimeout(() => setNotice(''), 3000);
    return () => window.clearTimeout(timer);
  }, [notice]);
  const [error, setError] = useState('');
  const [editor, setEditor] = useState<{ rule: RuleInput; id?: string } | null>(null);
  const [deleting, setDeleting] = useState<SavedRule | null>(null);
  const [retry, setRetry] = useState(0);
  const active = useRef(true);
  const lastTrigger = useRef<HTMLElement | null>(null);
  const failed = (e: unknown) => {
    if (!active.current) return;
    if (e instanceof AccountError && (e.status === 401 || e.status === 409 && e.message === 'Account changed')) { account.invalidate(); return; }
    setError(e instanceof AccountError && e.status === 422 ? 'Qiymatlarni tekshiring. O‘zgarish saqlanmadi.' : 'Saqlanmadi. Qayta urinib ko‘ring.');
  };
  useEffect(() => {
    active.current = true; let disposed = false;
    setLoading(true); setError('');
    Promise.all([accountRequest<Preferences>('/notifications/preferences', session), accountRequest<SavedRule[]>('/notifications/rules', session), accountRequest<Options>('/notifications/options', session)])
      .then(([p, r, o]) => { if (!disposed) { const clean = { daily_enabled: p.daily_enabled, conditional_enabled: p.conditional_enabled, digest_currencies: p.digest_currencies, delivery_time: p.delivery_time, timezone: p.timezone }; setSaved(clean); setDraft(clean); setRules(r); setOptions(o); } })
      .catch(e => { if (!disposed) failed(e); }).finally(() => { if (!disposed) setLoading(false); });
    return () => { disposed = true; active.current = false; };
  }, [session.user.id, retry]);
  async function action(work: () => Promise<void>) {
    if (busy) return;
    setBusy(true); setError(''); setNotice('');
    try { await work(); } catch (e) { failed(e); } finally { if (active.current) setBusy(false); }
  }
  const dirty = saved && JSON.stringify(draft) !== JSON.stringify(saved);
  const update = (patch: Partial<Preferences>) => { setDraft(p => ({ ...p, ...patch })); setNotice(''); };
  const savePreferences = () => action(async () => { const p = await accountRequest<Preferences>('/notifications/preferences', session, 'PUT', draft); if (active.current) { const clean = { ...draft, ...p }; delete (clean as Preferences & { updated_at?: string }).updated_at; setSaved(clean); setDraft(clean); setNotice('Saqlandi'); } });
  if (loading) return <div className="panel state-panel" role="status"><span className="spinner"/><h3>Sozlamalar yuklanmoqda…</h3></div>;
  if (!saved) return <div className="panel state-panel" role="alert"><p>Sozlamalar olinmadi.</p><button className="primary-button" onClick={() => setRetry(x => x + 1)}>{t.retry}</button></div>;
  return <div onClickCapture={e => { lastTrigger.current = (e.target as HTMLElement).closest('button'); }}>
    <div className="account-bar"><span>Telegram · {session.user.first_name}</span><button className="text-button" disabled={busy || account.loading} onClick={account.logout}>Chiqish</button></div>
    {error && <p className="delivery-note error-text" role="alert">{error}</p>}
    <div className="notifications-layout"><section className="panel notification-panel"><div className="notification-heading"><span className="feature-icon"><Clock3 size={23}/></span><div><h2>{t.daily}</h2><p>{draft.daily_enabled ? t.on : t.off}</p></div><Toggle label={t.daily} checked={draft.daily_enabled} disabled={busy} onChange={() => update({ daily_enabled: !draft.daily_enabled })}/></div><p className="section-description">Tanlangan valyutalar bo‘yicha qisqa xulosa.</p>
      <fieldset className="digest-currencies" disabled={busy}><legend>Valyutalar</legend>{options.currencies.map(c => <label key={c}><input type="checkbox" checked={draft.digest_currencies.includes(c)} onChange={e => update({ digest_currencies: e.target.checked ? [...draft.digest_currencies, c] : draft.digest_currencies.filter(v => v !== c) })}/>{c}</label>)}</fieldset>
      <div className="form-grid"><label>{t.time}<input type="time" disabled={busy} value={draft.delivery_time} onChange={e => update({ delivery_time: e.target.value })}/></label><label>Vaqt mintaqasi<input disabled={busy} value={draft.timezone} onChange={e => update({ timezone: e.target.value })}/></label></div>
      <div className="daily-preview"><div className="preview-heading"><span>Saqlanadigan tanlov</span><span>{draft.delivery_time}</span></div><div className="preview-brand"><span className="mini-brand">K.</span><strong>Kurs</strong></div><p>{draft.digest_currencies.join(' · ') || 'Kamida bitta valyuta tanlang.'}</p></div>
    </section><section className="panel notification-panel"><div className="notification-heading"><span className="feature-icon"><Bell size={23}/></span><div><h2>{t.conditional}</h2><p>{draft.conditional_enabled ? t.on : t.off}</p></div><Toggle label={t.conditional} checked={draft.conditional_enabled} disabled={busy} onChange={() => update({ conditional_enabled: !draft.conditional_enabled })}/></div><p className="section-description">Kurs belgilangan qiymatga yetganda xabar oling.</p>{!draft.conditional_enabled && <p className="delivery-note">Bildirishnomalar o‘chiq. Shartlar saqlanib qoladi.</p>}
      {rules.length ? <div className="rule-list">{rules.map(rule => <article className={`rule-card ${rule.paused ? 'paused' : ''}`} key={rule.id}><div className="rule-heading"><span className="currency-chip">{rule.currency}</span><span>{rule.recurring ? t.recurring : t.once}</span><span className="rule-status">{rule.completed_at ? 'Yetkazilgan' : rule.paused ? t.paused : 'Saqlangan'}</span></div><p><RuleDescription rule={rule} options={options}/></p><div className="rule-actions"><button disabled={busy} onClick={() => { setError(''); setEditor({ id: rule.id, rule: ruleInput(rule) }); }}><Pencil size={15}/>{t.edit}</button><button disabled={busy} onClick={() => action(async () => { const updated = await accountRequest<SavedRule>(`/notifications/rules/${rule.id}`, session, 'PUT', { ...ruleInput(rule), paused: !rule.paused }); if (active.current) { setRules(rs => rs.map(r => r.id === updated.id ? updated : r)); setNotice('Saqlandi'); } })}>{rule.paused ? <Play size={15}/> : <Pause size={15}/>} {rule.paused ? t.resume : t.pause}</button><button disabled={busy} className="delete-button" aria-label={`${t.delete}: ${rule.currency}`} onClick={() => { setError(''); setDeleting(rule); }}><Trash2 size={16}/></button></div></article>)}</div> : <div className="rules-empty"><span className="empty-bell"><Bell size={28}/></span><h3>{t.noRules}</h3><p>{t.noRulesHelp}</p></div>}
      <button className="primary-button full-width" disabled={busy} onClick={() => { setError(''); setEditor({ rule: { currency: 'USD', direction: 'Sotaman', bank_id: null, operator: 'gte', target: '', recurring: false, paused: false } }); }}><Plus size={19}/>{t.addRule}</button>
    </section></div>
    <div className="settings-save"><p role="status">{busy ? 'Saqlanmoqda…' : dirty ? 'Saqlanmagan o‘zgarishlar bor.' : notice}</p><button className="primary-button" disabled={busy || !dirty || !draft.digest_currencies.length || !draft.delivery_time || !draft.timezone} onClick={savePreferences}>{t.save}</button></div>
    {editor && <Dialog returnFocus={lastTrigger} title={editor.id ? t.editRule : t.addRule} onClose={() => { if (!busy) setEditor(null); }} wide><Editor rule={editor.rule} options={options} busy={busy} error={error} onCancel={() => setEditor(null)} onSave={(body, key) => action(async () => { const result = await accountRequest<SavedRule>(editor.id ? `/notifications/rules/${editor.id}` : '/notifications/rules', session, editor.id ? 'PUT' : 'POST', body, key); if (active.current) { setRules(rs => rs.some(r => r.id === result.id) ? rs.map(r => r.id === result.id ? result : r) : [...rs, result]); setEditor(null); setNotice(t.ruleSaved); } })}/></Dialog>}
    {deleting && <Dialog returnFocus={lastTrigger} title={t.deleteTitle} onClose={() => { if (!busy) setDeleting(null); }}><p>{t.deleteHelp}</p><div className="rule-preview"><RuleDescription rule={deleting} options={options}/></div>{error && <p role="alert" className="error-text">{error}</p>}<div className="dialog-actions"><button className="secondary-button" disabled={busy} onClick={() => setDeleting(null)}>{t.cancel}</button><button className="danger-button" disabled={busy} onClick={() => action(async () => { try { await accountRequest(`/notifications/rules/${deleting.id}`, session, 'DELETE'); } catch (e) { if (!(e instanceof AccountError && e.status === 404)) throw e; } if (active.current) { setRules(rs => rs.filter(r => r.id !== deleting.id)); setDeleting(null); setNotice(t.ruleDeleted); } })}>{t.delete}</button></div></Dialog>}
  </div>;
}

function Editor({ rule, options, busy, error, onSave, onCancel }: { rule: RuleInput; options: Options; busy: boolean; error: string; onSave: (rule: RuleInput, key: string) => void; onCancel: () => void }) {
  const [draft, setDraft] = useState(rule);
  const [attempted, setAttempted] = useState(false);
  const key = useRef(crypto.randomUUID());
  const update = (patch: Partial<RuleInput>) => { setDraft(d => ({ ...d, ...patch })); key.current = crypto.randomUUID(); };
  const target = draft.target.replace(',', '.');
  const valid = validTarget(target);
  return <form onSubmit={e => { e.preventDefault(); setAttempted(true); if (valid && !busy) onSave({ ...draft, target }, key.current); }} noValidate><fieldset className="rule-fields" disabled={busy}><div className="form-grid"><label>{t.currency}<select value={draft.currency} onChange={e => update({ currency: e.target.value, bank_id: null })}>{options.currencies.map(c => <option key={c}>{c}</option>)}</select></label><label>{t.scope}<select value={draft.bank_id || 'any'} onChange={e => update({ bank_id: e.target.value === 'any' ? null : e.target.value })}><option value="any">Istalgan mos bank</option>{options.banks.filter(b => b.currencies.includes(draft.currency)).map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label></div><p className="input-help">Faqat tasdiqlangan, yangi va shartga mos bank kurslari baholanadi.</p><div className="form-section"><span className="field-label">{t.direction}</span><DirectionControl value={draft.direction === 'Sotaman' ? 'sell' : 'buy'} onChange={v => update({ direction: v === 'sell' ? 'Sotaman' : 'Sotib olaman' })}/></div><div className="form-grid"><label>{t.condition}<select aria-label={t.condition} value={draft.operator} onChange={e => update({ operator: e.target.value as 'gte' | 'lte' })}><option value="gte">{t.atLeast}</option><option value="lte">{t.atMost}</option></select></label><label>{t.target}<input inputMode="decimal" value={draft.target} aria-invalid={attempted && !valid} aria-describedby="target-help" placeholder="12100" onChange={e => update({ target: e.target.value })}/></label></div><p className={`input-help ${attempted && !valid ? 'error-text' : ''}`} id="target-help">{attempted && !valid ? '0 dan katta son kiriting: 20 butun, 18 kasr xonasigacha.' : 'Nuqta yoki vergul ishlating. Masalan: 12 100 o‘rniga 12100 kiriting.'}</p><label className="form-section">{t.behavior}<select value={draft.recurring ? 'recurring' : 'once'} onChange={e => update({ recurring: e.target.value === 'recurring' })}><option value="once">{t.once}</option><option value="recurring">{t.recurring}</option></select></label><div className="rule-preview"><span>{t.rulePreview}</span><p><RuleDescription rule={{ ...draft, target }} options={options}/></p></div><p className="delivery-note">Xabar olish uchun kurs bo‘yicha bildirishnomalarni ham yoqing va saqlang.</p></fieldset>{error && <p className="error-text" role="alert">{error} Saqlashni qayta bosing.</p>}<div className="dialog-actions sticky-actions"><button type="button" className="secondary-button" disabled={busy} onClick={onCancel}>{t.cancel}</button><button className="primary-button" disabled={busy} type="submit">{busy ? 'Saqlanmoqda…' : t.save}</button></div></form>;
}
