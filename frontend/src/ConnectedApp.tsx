import { useRef, useState } from 'react';
import { ArrowDownUp, MapPin, Bell, Search, ChevronRight, X, Check, Clock3, Landmark, RotateCcw, Info, CircleAlert, Phone } from 'lucide-react';
import { t as prototypeCopy } from './copy';
import { Dialog, DirectionControl, Mark } from './ui';
import ConnectedNotifications from './ConnectedNotifications';
import { useAccount } from './useAccount';
import { BackendSource } from './data/backend';
import { formatDecimal as number, normalizeAmount } from './data/decimal';
import { useRemote } from './data/useRemote';
import { publishedHours } from './data/branchHours';
import type { ApiMode, BranchRecord, Direction, SourceFacts as SourceInfo } from './data/types';

const configuredMode = import.meta.env.VITE_API_MODE || 'public';
const t = { ...prototypeCopy, best: 'Qamrovda eng qulay', equal: 'Qamrovda teng eng qulay',
  reference: 'Rasmiy ma’lumot kursi. Bank taklifi emas; taqqoslashga kiritilmaydi.',
  branches: 'Filial nomzodlari', address: 'Manzil', hours: 'E’lon qilingan ish vaqti', phone: 'Telefon',
  bankRate: 'Filial kursi', loading: 'Ma’lumot yuklanmoqda…' };
if (!['public', 'research', 'synthetic'].includes(configuredMode)) throw new Error('Invalid VITE_API_MODE');
const source = new BackendSource(configuredMode as ApiMode);
const label = source.apiMode === 'synthetic' ? 'Demo — sintetik API' : source.apiMode === 'public' ? 'Kunlik bank kurslari' : 'Tadqiqot';
const bankMark = (id: string, name: string) => ({ id, mark: name.replace(/^SYNTHETIC demonstration bank /, '').slice(0, 2).toUpperCase() });
const stamp = (value: string) => new Intl.DateTimeFormat('uz-UZ', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tashkent' }).format(new Date(value));
const unknown = 'Noma’lum';
type BankSelection = { id: string; name: string };

function State({ loading, error, empty = false, retry }: { loading?: boolean; error?: Error; empty?: boolean; retry: () => void }) {
  return <div className="panel state-panel" role="status">{loading ? <><span className="spinner"/><h3>{t.loading}</h3><div className="skeleton"/><div className="skeleton"/></> : <><CircleAlert size={30}/><h3>{error ? t.error : 'Taqqoslash uchun mos taklif yo‘q'}</h3><p>{error ? 'Serverdan ma’lumot olinmadi. Qayta urinib ko‘ring.' : empty ? 'Manbalar hali tasdiqlanmagan, kurs muddati tugagan yoki bu yo‘nalishda kotirovka yo‘q. Eng yaxshi bank belgilanmaydi.' : t.emptyAmount}</p><button className="primary-button" onClick={retry}><RotateCcw size={17}/>{t.retry}</button></>}</div>;
}
function SourceFacts({ offer }: { offer: SourceInfo }) {
  return <div className="source-info"><h3>{t.source}</h3><p>Olingan: {stamp(offer.checked_at)} (Toshkent)</p><p>Bank kursining sanasi / amal qilish vaqti: {offer.source_time || unknown}{offer.source_time_precision === 'datetime_without_offset' ? ' · vaqt mintaqasi tasdiqlanmagan' : ''}</p><p>{offer.conditions}</p><p>Keyingi tekshiruvgacha: {stamp(offer.expires_at)} (Toshkent)</p><a href={offer.source_url} target="_blank" rel="noreferrer">Manba sahifasi</a></div>;
}
export default function ConnectedApp() {
  const account = useAccount();
  const lastTrigger = useRef<HTMLElement | null>(null);
  const [screen, setScreen] = useState<'rates' | 'map' | 'alerts'>('rates');
  const [amount, setAmount] = useState('1000');
  const [currency, setCurrency] = useState('USD');
  const [direction, setDirection] = useState<Direction>('sell');
  const [query, setQuery] = useState('');
  const [bankDetail, setBankDetail] = useState<BankSelection | null>(null);
  const [city, setCity] = useState('Toshkent');
  const [bankFilter, setBankFilter] = useState('all');
  const [branchDetail, setBranchDetail] = useState<BranchRecord | null>(null);
  const normalized = normalizeAmount(amount);
  const currencyData = useRemote('currencies', signal => source.currencies(signal));
  const available = currencyData.data?.currencies.map(c => c.currency) ?? [];
  const comparison = useRemote(`${currency}:${direction}:${normalized}`, signal => source.compare({ currency, direction, amount: normalized! }, signal), {
    enabled: !!normalized, expiry: data => data.freshness.next_expiry, serverTime: data => data.calculated_at,
  });
  const reference = useRemote('references', signal => source.references(signal));
  const branchCatalog = useRemote('branch-catalog', signal => source.branches(undefined, undefined, signal), { enabled: screen === 'map' });
  const branchData = useRemote(`branches:${city}:${bankFilter}`, signal => source.branches(city === 'all' ? undefined : city, bankFilter === 'all' ? undefined : bankFilter, signal), { enabled: screen === 'map' });
  const result = comparison.data;
  const winners = result?.offers.filter(o => o.is_best) ?? [];
  const matches = (name: string) => name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase());
  const rows = result?.offers.filter(o => matches(o.bank_name)) ?? [];
  const excluded = result?.coverage.excluded.filter(o => matches(o.bank_name || o.source_id)) ?? [];
  const selectedOffer = result?.offers.find(o => o.bank_id === bankDetail?.id);
  const selectedExcluded = result?.coverage.excluded.find(o => o.bank_id === bankDetail?.id);
  const branchRecords = branchData.data?.records ?? [];
  const catalog = branchCatalog.data?.records ?? [];
  const cities = [...new Set(catalog.map(b => b.city_id).filter((c): c is string => !!c))].sort();
  const branchBanks = [...new Map(catalog.map(b => [b.bank_id, b.bank_name])).entries()];
  const navigate = (next: typeof screen) => { setScreen(next); window.scrollTo({ top: 0, behavior: 'instant' }); };
  const clearFilters = () => { setCity('Toshkent'); setBankFilter('all'); };
  const refresh = () => { comparison.refresh(); currencyData.refresh(); reference.refresh(); };
  const navItems = [{ id: 'rates', title: t.rates, icon: ArrowDownUp }, { id: 'map', title: t.map, icon: MapPin }, { id: 'alerts', title: t.alerts, icon: Bell }] as const;
  return <>
    <header className="app-header"><div className="header-inner"><a href="#" className="wordmark" aria-label="Kurs — bosh sahifa" onClick={e => { e.preventDefault(); navigate('rates'); }}><span className="brand-icon"><ArrowDownUp size={22}/></span>Kurs<span className="brand-dot">.</span></a><span className="demo-label">{label}</span><span className="header-meta">{source.apiMode === 'synthetic' ? 'Sinov ma’lumotlari' : 'Har kuni 09:00 ? Toshkent'}</span></div></header>
    <nav className="main-nav" aria-label="Asosiy navigatsiya"><div>{navItems.map(item => <button key={item.id} aria-current={screen === item.id ? 'page' : undefined} className={screen === item.id ? 'active' : ''} onClick={() => navigate(item.id)}><item.icon size={20}/><span>{item.title}</span></button>)}</div></nav>
    <main className={`app-main connected screen-${screen}`} onClickCapture={e => { const button = (e.target as HTMLElement).closest('button'); if (button) lastTrigger.current = button; }}>
      {screen === 'rates' && <>
        <div className="page-heading"><p className="eyebrow">{t.rates}</p><h1>{t.title}</h1><p>{t.subtitle}</p></div>
        <div className="rates-layout"><section className="calculator-column" aria-label={t.amount}>
          <div className="panel calculator"><DirectionControl value={direction} onChange={setDirection}/><label htmlFor="amount" className="field-label amount-label">{t.amount}</label><div className={`amount-field ${amount && !normalized ? 'invalid' : ''}`}><input id="amount" aria-describedby="amount-help" aria-invalid={!!amount && !normalized} inputMode="decimal" autoComplete="off" value={amount} onChange={e => setAmount(e.target.value)} placeholder="0"/><select id="currency" aria-label={t.currency} value={currency} onChange={e => setCurrency(e.target.value)} disabled={!available.length}>{!available.includes(currency) && <option value={currency}>{currency}</option>}{available.map(c => <option key={c}>{c}</option>)}</select></div><div className="presets">{['100', '1000', '10000'].map(v => <button key={v} className={amount === v ? 'selected' : ''} onClick={() => setAmount(v)}>{number(v)}</button>)}</div><p className={`input-help ${amount && !normalized ? 'error-text' : ''}`} id="amount-help">{amount && !normalized ? t.invalidAmount : t.decimalHelp}</p>
          {currencyData.error && <p className="input-help error-text">Valyutalar ro‘yxati olinmadi. <button className="text-button" onClick={currencyData.refresh}>{t.retry}</button></p>}
          {normalized && winners.length > 0 ? <div className="best-summary" aria-live="polite"><div className="summary-label"><span className="check-circle"><Check size={15}/></span>{winners.length > 1 ? t.equal : t.best}</div><p className="supporting-label">{direction === 'sell' ? t.receive : t.pay}</p><div className="best-total">{number(winners[0].display_total_uzs)} <span>so‘m</span></div><p className="winner-names">{winners.map(w => w.bank_name).join(' · ')}</p><div className="summary-bottom"><span>1 {currency} = {number(winners[0].rate)} so‘m</span><span>{source.apiMode === 'synthetic' ? 'Sinov' : 'Qamrov doirasida'}</span></div></div> : !normalized ? <div className="amount-empty"><ArrowDownUp size={22}/><p>{amount ? t.invalidAmount : t.emptyAmount}</p></div> : null}
          </div><div className="calculator-note"><Info size={17}/><span>Natija faqat mos va qamrab olingan banklar orasida. Filial kursi yoki valyuta zaxirasi kafolatlanmaydi.</span></div>
        </section><section className="comparison-column" aria-label={t.banks}><div className="section-heading"><h2>{t.banks}</h2><span className="count">{result ? `${result.coverage.eligible_banks}/${result.coverage.covered_sources}` : '—'}</span></div><p className="coverage">{result ? `${result.coverage.eligible_banks} ${t.coverage}` : 'Qamrov tekshirilmoqda'} · {source.apiMode === 'synthetic' ? 'Sintetik sinov' : 'Rasmiy bank manbalari'}</p><p className="coverage">Har kuni 09:00 (Asia/Tashkent). {result?.daily_schedule && <>Oxirgi kunlik tekshiruv: {stamp(result.daily_schedule.checked_at)}.</>} Kurslar kun davomida o‘zgarishi mumkin.</p><div className="search-field"><Search size={19}/><input aria-label={t.search} value={query} onChange={e => setQuery(e.target.value)} placeholder={t.search}/>{query && <button className="icon-button" aria-label={t.clearSearch} onClick={() => setQuery('')}><X size={18}/></button>}</div>
          {comparison.loading || comparison.error ? <State loading={comparison.loading} error={comparison.error} retry={refresh}/> : result ? <>
            {!result.offers.length && <State empty retry={refresh}/>}
            {!!result.source_health?.failed_sources.length && <p className="delivery-note" role="status">Ayrim manbalarni olishda xatolik bor. Saqlangan kurslar eskirgan deb belgilanadi va eng qulay kurs tanloviga kiritilmaydi.</p>}
            <div className="bank-list">{rows.map(row => <button className={`bank-row ${row.is_best ? 'best-row' : ''}`} key={row.bank_id} onClick={() => setBankDetail({ id: row.bank_id, name: row.bank_name })}><Mark bank={bankMark(row.bank_id, row.bank_name)}/><span className="bank-name"><strong>{row.bank_name}</strong><span>{row.conditions}</span><span>{row.is_best ? <span className="best-tag"><Check size={12}/>{t.best}</span> : <>1 {currency} = {number(row.rate)} so‘m</>}</span></span><span className="bank-result"><strong>{number(row.display_total_uzs)}<small> so‘m</small></strong><span>{row.is_best ? `1 ${currency} = ${number(row.rate)}` : `${number(row.display_difference_uzs)} ${direction === 'sell' ? t.less : t.more}`}</span></span><ChevronRight className="row-chevron" size={17}/></button>)}
            {excluded.map(row => <button className="bank-row missing-row" key={row.source_id} onClick={() => setBankDetail({ id: row.bank_id || row.source_id, name: row.bank_name || row.source_id })}><Mark bank={bankMark(row.bank_id || row.source_id, row.bank_name || row.source_id)}/><span className="bank-name"><strong>{row.bank_name || row.source_id}</strong><span>{row.reasons.some(r => ['expired', 'collection_failed', 'source_date_stale'].includes(r)) ? 'Eskirgan · reytingga kiritilmaydi' : row.reasons.includes('product_not_comparable') ? 'Ilovadagi kurs · naqd kurs bilan taqqoslanmaydi' : row.reasons.includes('side_unavailable') || row.reasons.includes('currency_unavailable') ? t.noQuote : 'Taqqoslashga tasdiqlanmagan'}</span></span><span className="bank-result">{row.retained_rate ? <>{number(row.retained_rate)}<small> so‘m / 1 {currency}</small></> : '—'}</span><ChevronRight size={17}/></button>)}
            {!rows.length && !excluded.length && query && <div className="empty-state"><Search/><h3>{t.noSearch}</h3><button className="text-button" onClick={() => setQuery('')}>{t.clearSearch}</button></div>}</div><p className="basis-note">{t.overallBasis} Banklarning tasdig‘i yoki hamkorligi da’vo qilinmaydi. Hududiy shartlarni bank tafsilotida ko‘ring.</p>
          </> : <p className="basis-note">{t.emptyAmount}</p>}
        </section></div>
        <section className="reference-section"><div><Landmark size={21}/><h2>{t.cbu}</h2></div><div className="reference-values">{reference.data?.rates.filter(r => ['USD', 'EUR', 'RUB', currency].includes(r.currency)).map(r => <p key={r.currency}><span>{r.currency}</span><strong>{r.reference ? number(r.reference) : '—'}</strong><small>so‘m</small></p>)}</div><p>{t.reference} {source.apiMode === 'synthetic' ? 'Sintetik rejimda haqiqiy CBU ma’lumoti qo‘shilmaydi.' : reference.error ? 'CBU ma’lumoti olinmadi.' : reference.loading ? t.loading : !reference.data?.rates.length ? 'CBU ma’lumoti mavjud emas.' : `${reference.data.collection_stale ? 'Olingan ma’lumot eskirgan. ' : ''}Amal qilish sanasi: ${reference.data.rates[0].source_time || unknown}. Olingan: ${stamp(reference.data.rates[0].retrieved_at)} (Toshkent).`}</p></section>
      </>}
      {screen === 'map' && <>
        <div className="page-heading"><p className="eyebrow">{t.map}</p><h1>{t.mapTitle}</h1><p>Manbalardagi filial nomzodlari. Joylashuv va valyuta ayirboshlash xizmati tasdiqlanmagan.</p></div>
        <div className="map-filters"><label>{t.city}<select value={city} onChange={e => setCity(e.target.value)}><option value="all">Barcha shaharlar · noma’lum ham</option><option>Toshkent</option>{cities.filter(c => c !== 'tashkent').map(c => <option key={c}>{c}</option>)}</select></label><label>{t.bank}<select value={bankFilter} onChange={e => setBankFilter(e.target.value)}><option value="all">{t.allBanks}</option>{bankFilter !== 'all' && !branchBanks.some(([id]) => id === bankFilter) && <option value={bankFilter}>{bankFilter}</option>}{branchBanks.map(([id, name]) => <option key={id} value={id}>{name}</option>)}</select></label><button className="text-button clear-filters" onClick={clearFilters}><RotateCcw size={16}/>{t.clearFilters}</button></div>
        <div className="simulation-note"><Info size={18}/><p>Xarita hozircha mavjud emas. {source.apiMode === 'synthetic' ? 'Sintetik banklar uchun haqiqiy filiallar qo‘shilmaydi.' : 'Quyida mahalliy tadqiqot ro‘yxati keltirilgan.'}</p></div>
        {branchCatalog.error && <p className="delivery-note">Filtrlar ro‘yxati olinmadi. <button className="text-button" onClick={branchCatalog.refresh}>{t.retry}</button></p>}
        <div className="connected-branches"><section className="branch-list panel" aria-label={t.branches}><div className="branch-list-heading"><h2>{t.branches}</h2><span className="count">{branchData.loading ? '…' : branchRecords.length}</span></div>{branchData.loading || branchData.error ? <State loading={branchData.loading} error={branchData.error} retry={branchData.refresh}/> : branchRecords.map(branch => <button key={branch.id} className="branch-row" onClick={() => setBranchDetail(branch)}><Mark bank={bankMark(branch.bank_id, branch.bank_name)}/><span><strong>{branch.bank_name}</strong><span>{branch.name}</span><small>{branch.address}</small><small className="hours-line"><Clock3 size={13}/>Tekshiruv kutilmoqda · {branch.city_id || 'Shahar noma’lum'}</small></span><ChevronRight size={17}/></button>)}{!branchData.loading && !branchData.error && !branchRecords.length && <div className="empty-state"><MapPin/><h3>{t.noBranches}</h3><p>{t.noBranchesHelp}</p><button className="text-button" onClick={clearFilters}>{t.clearFilters}</button></div>}</section></div>
      </>}
      {screen === 'alerts' && <ConnectedNotifications account={account}/>}
      <footer className="app-footer">{account.session?.delivery.status === 'available' && account.session.delivery.mode === 'live' ? 'Xabar yetkazish mavjud · Saqlangan tanlovlar bo‘yicha' : 'Kunlik tekshiruv · Xabar yetkazish faol emas'}<span>{label}</span></footer>
    </main>
    {bankDetail && <Dialog returnFocus={lastTrigger} title={t.details} onClose={() => setBankDetail(null)}><div className="detail-bank"><Mark bank={bankMark(bankDetail.id, bankDetail.name)}/><div><h3>{bankDetail.name}</h3><p>{currency} · {t[direction]}</p></div></div><div className="detail-total"><span>{direction === 'sell' ? t.receive : t.pay}</span><strong>{selectedOffer ? number(selectedOffer.display_total_uzs) + ' so‘m' : '—'}</strong></div>{selectedOffer ? <><div className="quote-pair"><div><span>{direction === 'sell' ? t.bankBuys : t.bankSells}</span><strong>{number(selectedOffer.rate)} <small>so‘m</small></strong></div></div><SourceFacts offer={selectedOffer}/></> : <><p className="section-description">Bu kurs hozirgi eng qulay kurslar reytingiga kiritilmaydi.</p>{selectedExcluded?.source && <SourceFacts offer={selectedExcluded.source}/>}</>}<button className="primary-button full-width" onClick={() => { setBankFilter(bankDetail.id); setCity('all'); setBankDetail(null); navigate('map'); }}><MapPin size={18}/>{t.branchesAction}</button></Dialog>}
    {branchDetail && <Dialog returnFocus={lastTrigger} title={t.branchDetail} onClose={() => setBranchDetail(null)}><RealBranchDetails branch={branchDetail}/></Dialog>}
  </>;
}
function RealBranchDetails({ branch }: { branch: BranchRecord }) {
  return <><div className="detail-bank"><Mark bank={bankMark(branch.bank_id, branch.bank_name)}/><div><h3>{branch.bank_name}</h3><p>{branch.name}</p></div></div><p className="delivery-note">Tekshiruv kutilmoqda. {branch.location_review_status === 'coordinates_missing' ? 'Koordinatalar noma’lum.' : 'Joylashuv tasdiqlanmagan.'} Valyuta xizmati, mavjud valyutalar va zaxira tasdiqlanmagan.</p><div className="branch-rate"><span>{t.bankRate}</span><strong>Filialga xos kurs noma’lum</strong><p>{t.branchRateNote}</p></div><dl className="branch-facts"><div><dt><MapPin size={18}/>{t.address}</dt><dd>{branch.address || unknown}<br/>{branch.city_id || 'Shahar noma’lum'}</dd></div><div><dt><Clock3 size={18}/>{t.hours}</dt><dd>{publishedHours(branch.ordinary_weekly_hours) ? <>{publishedHours(branch.ordinary_weekly_hours)}<br/>Manbada e’lon qilingan; tekshirilmagan.</> : t.unknownHours}<br/>Hozir ochiqligi va bayram jadvali noma’lum.</dd></div><div><dt><Phone size={18}/>{t.phone}</dt><dd>{branch.phone || unknown}</dd></div></dl><div className="source-info"><p>Olingan: {stamp(branch.provenance.retrieved_at)} (Toshkent)</p><a href={branch.provenance.source_url} target="_blank" rel="noreferrer">Manba sahifasi</a></div></>;
}

