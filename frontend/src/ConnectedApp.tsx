import { BankLogo } from './BankLogo';
import AdminPanel from './AdminPanel';
import { SupportEntry } from './Support';
import { track } from './data/analytics';
import { accountRequest } from './data/account';
import type { Comparison } from './data/types';
import { useRef, useState } from 'react';
import { ArrowDownUp, MapPin, Bell, Search, ChevronRight, X, Check, Landmark, RotateCcw, CircleAlert, Calculator } from 'lucide-react';
import { t as prototypeCopy } from './copy';
import { Dialog, DirectionControl } from './ui';
import ConnectedNotifications from './ConnectedNotifications';
import { RatesTable } from './RatesTable';
import { ChangeDetails } from './RateChange';
import { bankRates, readRateSort, saveRateSort } from './data/rates';
import { useTelegramLayout } from './useTelegramLayout';
import { useAccount } from './useAccount';
import { BackendSource, comparisonExpiry } from './data/backend';
import { formatDecimal as number, normalizeAmount } from './data/decimal';
import { useRemote } from './data/useRemote';
import { checkedLabel, quoteCondition, exclusionText } from './data/presentation';
import ConnectedBranches from './ConnectedBranches';
import RealBranchDetails from './RealBranchDetails';
import type { ApiMode, BranchRecord, Direction, SourceFacts as SourceInfo } from './data/types';

const configuredMode = import.meta.env.VITE_API_MODE || 'public';
const t = { ...prototypeCopy, best: 'Qamrovda eng qulay', equal: 'Qamrovda teng eng qulay',
  reference: 'Rasmiy ma’lumot kursi. Bank taklifi emas; taqqoslashga kiritilmaydi.',
  branches: 'Filial nomzodlari', address: 'Manzil', hours: 'E’lon qilingan ish vaqti', phone: 'Telefon',
  bankRate: 'Filial kursi', loading: 'Ma’lumot yuklanmoqda…' };
if (!['public', 'research', 'synthetic'].includes(configuredMode)) throw new Error('Invalid VITE_API_MODE');
const source = new BackendSource(configuredMode as ApiMode);
const label = source.apiMode === 'synthetic' ? 'Demo — sintetik API' : source.apiMode === 'public' ? 'Kunlik bank kurslari' : 'Tadqiqot';
const stamp = (value: string) => new Intl.DateTimeFormat('uz-UZ', { dateStyle: 'short', timeStyle: 'short', timeZone: 'Asia/Tashkent' }).format(new Date(value));
const unknown = 'Noma’lum';
type BankSelection = { id: string; name: string };

function State({ loading, error, empty = false, retry }: { loading?: boolean; error?: Error; empty?: boolean; retry: () => void }) {
  return <div className="panel state-panel" role="status">{loading ? <><span className="spinner"/><h3>{t.loading}</h3><div className="skeleton"/><div className="skeleton"/></> : <><CircleAlert size={30}/><h3>{error ? t.error : 'Taqqoslash uchun mos taklif yo‘q'}</h3><p>{error ? 'Serverdan ma’lumot olinmadi. Qayta urinib ko‘ring.' : empty ? 'Yangi, taqqoslashga mos kurs topilmadi. Bank tafsilotlarini ko‘ring yoki qayta urinib ko‘ring.' : t.emptyAmount}</p><button className="primary-button" onClick={retry}><RotateCcw size={17}/>{t.retry}</button></>}</div>;
}
function SourceFacts({ offer }: { offer: SourceInfo }) {
  return <div className="source-info"><h3>{t.source}</h3><p>Olingan: {stamp(offer.checked_at)} (Toshkent)</p><p>Bank kursining sanasi / amal qilish vaqti: {offer.source_time || unknown}{offer.source_time_precision === 'datetime_without_offset' ? ' · vaqt mintaqasi tasdiqlanmagan' : ''}</p>{quoteCondition(offer.conditions) && <p>{quoteCondition(offer.conditions)}</p>}<p>Amal qilish muddati: {stamp(offer.expires_at)} (Toshkent)</p><a href={offer.source_url} target="_blank" rel="noreferrer">Manba sahifasi</a></div>;
}
export default function ConnectedApp() {
  const account = useAccount();
  const [adminOpen, setAdminOpen] = useState(false);
  const calculationIntent = useRef<string | null>(null);
  const intendCalculation = () => { calculationIntent.current = crypto.randomUUID(); };
  const lastTrigger = useRef<HTMLElement | null>(null);
  const [screen, setScreen] = useState<'rates' | 'map' | 'alerts'>('rates');
  const calculatorTrigger = useRef<HTMLButtonElement | null>(null);
  const [calculatorOpen, setCalculatorOpen] = useState(false);
  const calculatorInitialized = useRef(false);
  const [rateCurrency, setRateCurrency] = useState('USD');
  const [sort, setSort] = useState<Direction>(readRateSort);
  const changeSort = (value: Direction) => { setSort(value); saveRateSort(value); };
  const [amount, setAmount] = useState('1000');
  const [currency, setCurrency] = useState('USD');
  const [direction, setDirection] = useState<Direction>('sell');
  const [query, setQuery] = useState('');
  const [bankDetail, updateBankDetail] = useState<BankSelection | null>(null);
  const setBankDetail = (bank: BankSelection | null) => { updateBankDetail(bank); if (bank) track(account.session, 'bank_open'); };
  const [city, setCity] = useState('Toshkent');
  const [bankFilter, setBankFilter] = useState('all');
  const [branchDetail, setBranchDetail] = useState<BranchRecord | null>(null);
  const [branchContext, setBranchContext] = useState({ currency: 'USD', direction: 'sell' as Direction });
  const normalized = normalizeAmount(amount);
  const currencyData = useRemote('currencies', signal => source.currencies(signal));
  const available = currencyData.data?.currencies.map(c => c.currency) ?? [];
  const rates = useRemote(`rates:${rateCurrency}`, signal => source.rates(rateCurrency, signal), {
    expiry: data => data.next_expiry, serverTime: data => data.calculated_at,
  });
  const snapshot = rates.data?.snapshot_id;
  const rateChecked = rates.data && checkedLabel([rates.data.buying, rates.data.selling].flatMap(side => [
    ...side.offers.map(o => o.checked_at), ...side.coverage.excluded.flatMap(o => o.source ? [o.source.checked_at] : []),
  ]));
  const comparison = useRemote(`${snapshot}:${currency}:${direction}:${normalized}`, async signal => {
    const key = calculationIntent.current; calculationIntent.current = null;
    if (key && account.session && source.apiMode === 'public') {
      try { return await accountRequest<Comparison>('/analytics/calculation', account.session, 'POST', { currency, direction: direction === 'sell' ? 'Sotaman' : 'Sotib olaman', amount: normalized!, snapshot_id: snapshot }, key); } catch { /* Analytics must not interrupt the calculator. */ }
    }
    return source.compare({ currency, direction, amount: normalized!, snapshot_id: snapshot }, signal);
  }, {
    enabled: calculatorOpen && !!normalized && !!snapshot, expiry: comparisonExpiry, serverTime: data => data.calculated_at,
  });
  const reference = useRemote('references', signal => source.references(signal));
  const branchCatalog = useRemote('branch-catalog', signal => source.branches(undefined, undefined, signal), { enabled: screen === 'map' });
  const branchQuote = useRemote(`branch-quote:${snapshot}:${branchContext.currency}:${branchContext.direction}`, signal => source.compare({ ...branchContext, amount: '1', snapshot_id: snapshot }, signal), {
    enabled: screen === 'map' && !!snapshot, expiry: data => data.freshness.next_expiry, serverTime: data => data.calculated_at,
  });
  const result = comparison.data;
  const checked = result && checkedLabel(result.offers.map(o => o.checked_at));
  const winners = result?.offers.filter(o => o.is_best) ?? [];
  const matches = (name: string) => name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase());
  const rows = result?.offers.filter(o => matches(o.bank_name)) ?? [];
  const excluded = result?.coverage.excluded.filter(o => matches(o.bank_name || o.source_id)) ?? [];
  const activeResult = calculatorOpen ? result : sort === 'sell' ? rates.data?.buying : rates.data?.selling;
  const detailCurrency = calculatorOpen ? currency : rateCurrency;
  const detailDirection = calculatorOpen ? direction : sort;
  const detailRow = rates.data && bankRates(rates.data.buying, rates.data.selling, sort).find(b => b.id === bankDetail?.id);
  const selectedOffer = activeResult?.offers.find(o => o.bank_id === bankDetail?.id);
  const selectedExcluded = activeResult?.coverage.excluded.find(o => o.bank_id === bankDetail?.id);
  const navigate = (next: typeof screen, context = { currency: rateCurrency, direction: sort }) => {
    if (next === 'map') { setBranchContext(context); if (screen !== 'map') track(account.session, 'map_open'); }
    else if (screen !== next) track(account.session, 'interaction');
    setScreen(next); window.scrollTo({ top: 0, behavior: 'instant' });
  };
  const refresh = () => { rates.refresh(); comparison.refresh(); currencyData.refresh(); reference.refresh(); };
  useTelegramLayout(adminOpen || screen !== 'rates', () => { setAdminOpen(false); navigate('rates'); });
  const openCalculator = () => {
    intendCalculation();
    if (!calculatorInitialized.current) { setCurrency(rateCurrency); setDirection(sort); calculatorInitialized.current = true; }
    setCalculatorOpen(true);
  };
  const navItems = [{ id: 'rates', title: t.rates, icon: ArrowDownUp }, { id: 'map', title: t.map, icon: MapPin }, { id: 'alerts', title: t.alerts, icon: Bell }] as const;
  if (adminOpen && account.session?.is_admin) return <AdminPanel key={account.session.user.id} session={account.session} close={() => setAdminOpen(false)}/>;
  return <>
    <header className="app-header connected-header"><div className="header-inner"><a href="#" className="wordmark" aria-label="Kurs — bosh sahifa" onClick={e => { e.preventDefault(); navigate('rates'); }}><img className="app-logo" src="/logo.png" width={44} height={44} alt=""/></a>
      {screen === 'rates' && <label className="header-currency">Valyuta<select aria-label="Kurslar valyutasi" value={rateCurrency} onChange={e => { setRateCurrency(e.target.value); track(account.session, 'interaction'); }} disabled={!available.length}>{!available.includes(rateCurrency) && <option>{rateCurrency}</option>}{available.map(c => <option key={c}>{c}</option>)}</select></label>}
      {source.apiMode !== 'public' && <span className="demo-label">{label}</span>}<SupportEntry key={account.session?.user.id || "guest"} session={account.session} onRefresh={account.refresh}/>{account.session?.is_admin && <button className="text-button admin-entry" onClick={() => setAdminOpen(true)}>Admin</button>}<span className="header-meta">{source.apiMode === 'synthetic' ? 'Sinov ma’lumotlari' : 'Toshkent vaqti'}</span></div></header>
    <nav className="main-nav" aria-label="Asosiy navigatsiya"><div>{navItems.map(item => <button key={item.id} aria-current={screen === item.id ? 'page' : undefined} className={screen === item.id ? 'active' : ''} onClick={() => navigate(item.id)}><item.icon size={20}/><span>{item.title}</span></button>)}</div></nav>
    <main className={`app-main connected screen-${screen}`} onClickCapture={e => { const button = (e.target as HTMLElement).closest('button'); if (button) lastTrigger.current = button; }}>
      {screen === 'rates' && <>
        <h1 className="visually-hidden">{t.rates}</h1>
        <section className="rates-content" aria-label={t.banks}>
          {currencyData.error && <p className="input-help error-text">Valyutalar ro‘yxati olinmadi. <button className="text-button" onClick={currencyData.refresh}>{t.retry}</button></p>}
          <div className="coverage rates-meta"><span>1 {rateCurrency} uchun · UZS</span>{rates.data && <span>{rateChecked || 'Tekshirilgan kurs mavjud emas.'}</span>}</div>
          <div className="search-field"><Search size={19}/><input aria-label={t.search} value={query} onChange={e => setQuery(e.target.value)} placeholder={t.search}/>{query && <button className="icon-button" aria-label={t.clearSearch} onClick={() => setQuery('')}><X size={18}/></button>}</div>
          <RatesTable buying={rates.data?.buying} selling={rates.data?.selling} sort={sort} setSort={changeSort} query={query} onSelect={bank => setBankDetail({ id: bank.id, name: bank.name })}/>
          {rates.loading || rates.error ? <State loading={rates.loading} error={rates.error} retry={refresh}/> : rates.data && <>
            {!rates.data.buying.offers.length && !rates.data.selling.offers.length && <State empty retry={refresh}/>}
            {query && !bankRates(rates.data.buying, rates.data.selling, sort).some(b => matches(b.name)) && <div className="empty-state"><Search/><h3>{t.noSearch}</h3><button className="text-button" onClick={() => setQuery('')}>{t.clearSearch}</button></div>}
            <p className="basis-note">Ajratilgan kurslar faqat yangi, taqqoslashga mos bank takliflari orasidan tanlangan.</p>
          </>}
        </section>
        <section className="reference-section"><div><Landmark size={21}/><h2>{t.cbu}</h2></div><div className="reference-values">{reference.data?.rates.filter(r => ['USD', 'EUR', 'RUB', rateCurrency].includes(r.currency)).map(r => <p key={r.currency}><span>{r.currency}</span><strong>{r.reference ? number(r.reference) : '—'}</strong><small>so‘m</small></p>)}</div><p>{t.reference} {source.apiMode === 'synthetic' ? 'Sintetik rejimda haqiqiy CBU ma’lumoti qo‘shilmaydi.' : reference.error ? 'CBU ma’lumoti olinmadi.' : reference.loading ? t.loading : !reference.data?.rates.length ? 'CBU ma’lumoti mavjud emas.' : `${reference.data.collection_stale ? 'Olingan ma’lumot eskirgan. ' : ''}Amal qilish sanasi: ${reference.data.rates[0].source_time || unknown}. Olingan: ${stamp(reference.data.rates[0].retrieved_at)} (Toshkent).`}</p></section>
      </>}
      {screen === 'map' && <ConnectedBranches records={branchCatalog.data?.records ?? []} loading={branchCatalog.loading} error={branchCatalog.error} refresh={branchCatalog.refresh} city={city} setCity={setCity} bank={bankFilter} setBank={setBankFilter} selectedId={branchDetail?.id ?? null} onSelect={setBranchDetail}/>}
      {screen === 'alerts' && <ConnectedNotifications account={account}/>}
      <footer className="app-footer"><span>{label}</span></footer>
    </main>
    {screen === 'rates' && <div className="calculate-action"><button ref={calculatorTrigger} className="primary-button" onClick={openCalculator}><Calculator size={18}/>Hisoblash</button></div>}
    {calculatorOpen && <Dialog sheet returnFocus={calculatorTrigger} title="Hisoblash" onClose={() => setCalculatorOpen(false)}><div onClickCapture={e => { const button = (e.target as HTMLElement).closest('button'); if (button) lastTrigger.current = button; }}>
        <div className="rates-layout"><section className="calculator-column" aria-label={t.amount}>
          <div className="panel calculator"><DirectionControl value={direction} onChange={value => { intendCalculation(); setDirection(value); }}/><label htmlFor="amount" className="field-label amount-label">{t.amount}</label><div className={`amount-field ${amount && !normalized ? 'invalid' : ''}`}><input id="amount" aria-describedby="amount-help" aria-invalid={!!amount && !normalized} inputMode="decimal" autoComplete="off" value={amount} onChange={e => { intendCalculation(); setAmount(e.target.value); }} placeholder="0"/><select id="currency" aria-label={t.currency} value={currency} onChange={e => { intendCalculation(); setCurrency(e.target.value); }} disabled={!available.length}>{!available.includes(currency) && <option value={currency}>{currency}</option>}{available.map(c => <option key={c}>{c}</option>)}</select></div><div className="presets">{['100', '1000', '10000'].map(v => <button key={v} className={amount === v ? 'selected' : ''} onClick={() => { intendCalculation(); setAmount(v); }}>{number(v)}</button>)}</div><p className={`input-help ${amount && !normalized ? 'error-text' : ''}`} id="amount-help">{amount && !normalized ? t.invalidAmount : t.decimalHelp}</p>
          {currencyData.error && <p className="input-help error-text">Valyutalar ro‘yxati olinmadi. <button className="text-button" onClick={currencyData.refresh}>{t.retry}</button></p>}
          {normalized && winners.length > 0 ? <div className="best-summary" aria-live="polite"><div className="summary-label"><span className="check-circle"><Check size={15}/></span>{winners.length > 1 ? t.equal : t.best}</div><p className="supporting-label">{direction === 'sell' ? t.receive : t.pay}</p><div className="best-total">{number(winners[0].display_total_uzs)} <span>so‘m</span></div><div className="winner-names winner-banks">{winners.map(w => <span className="bank-identity" key={w.bank_id}><BankLogo bankId={w.bank_id} name={w.bank_name}/><span>{w.bank_name}</span></span>)}</div><div className="summary-bottom"><span>1 {currency} = {number(winners[0].rate)} so‘m</span><span>{source.apiMode === 'synthetic' ? 'Sinov' : 'Qamrov doirasida'}</span></div></div> : !normalized ? <div className="amount-empty"><ArrowDownUp size={22}/><p>{amount ? t.invalidAmount : t.emptyAmount}</p></div> : null}
          </div>
        </section><section className="comparison-column" aria-label={t.banks}><div className="section-heading"><h2>{t.banks}</h2></div>{checked && !comparison.loading && !comparison.error && <p className="coverage">{checked}</p>}<div className="search-field"><Search size={19}/><input aria-label={t.search} value={query} onChange={e => setQuery(e.target.value)} placeholder={t.search}/>{query && <button className="icon-button" aria-label={t.clearSearch} onClick={() => setQuery('')}><X size={18}/></button>}</div>
          {rates.loading || rates.error || comparison.loading || comparison.error ? <State loading={rates.loading || comparison.loading} error={rates.error || comparison.error} retry={refresh}/> : result ? <>
            {!result.offers.length && <State empty retry={refresh}/>}

            <div className="bank-list">{rows.map(row => <button className={`bank-row ${row.is_best ? 'best-row' : ''}`} key={row.bank_id} onClick={() => setBankDetail({ id: row.bank_id, name: row.bank_name })}><BankLogo bankId={row.bank_id} name={row.bank_name}/><span className="bank-name"><strong>{row.bank_name}</strong><span>{row.is_best ? <span className="best-tag"><Check size={12}/>{t.best}</span> : <>1 {currency} = {number(row.rate)} so‘m</>}</span></span><span className="bank-result"><strong>{number(row.display_total_uzs)}<small> so‘m</small></strong><span>{row.is_best ? `1 ${currency} = ${number(row.rate)}` : `${number(row.display_difference_uzs)} ${direction === 'sell' ? t.less : t.more}`}</span></span><ChevronRight className="row-chevron" size={17}/></button>)}
            {excluded.map(row => <button className="bank-row missing-row" key={row.source_id} onClick={() => setBankDetail({ id: row.bank_id || row.source_id, name: row.bank_name || row.source_id })}><BankLogo bankId={row.bank_id || row.source_id} name={row.bank_name || row.source_id}/><span className="bank-name"><strong>{row.bank_name || row.source_id}</strong><span>{row.reasons.some(r => ['expired', 'collection_failed', 'source_date_stale'].includes(r)) ? 'Eskirgan · reytingga kiritilmaydi' : row.reasons.includes('product_not_comparable') ? 'Ilovadagi kurs · naqd kurs bilan taqqoslanmaydi' : row.reasons.includes('side_unavailable') || row.reasons.includes('currency_unavailable') ? t.noQuote : 'Taqqoslashga tasdiqlanmagan'}</span></span><span className="bank-result">{row.retained_rate ? <>{number(row.retained_rate)}<small> so‘m / 1 {currency}</small></> : '—'}</span><ChevronRight size={17}/></button>)}
            {!rows.length && !excluded.length && query && <div className="empty-state"><Search/><h3>{t.noSearch}</h3><button className="text-button" onClick={() => setQuery('')}>{t.clearSearch}</button></div>}</div>
          </> : <p className="basis-note">{t.emptyAmount}</p>}
        </section></div>
    </div></Dialog>}
    {bankDetail && <Dialog returnFocus={lastTrigger} title={t.details} onClose={() => setBankDetail(null)}><div className="detail-bank"><BankLogo bankId={bankDetail.id} name={bankDetail.name} size="detail"/><div><h3>{bankDetail.name}</h3><p>{detailCurrency} · {calculatorOpen ? t[detailDirection] : '1 birlik uchun · UZS'}</p></div></div>
      {calculatorOpen ? <><div className="detail-total"><span>{direction === 'sell' ? t.receive : t.pay}</span><strong>{selectedOffer ? number(selectedOffer.display_total_uzs) + ' so‘m' : '—'}</strong></div>{selectedOffer && <div className="quote-pair"><div><span>{direction === 'sell' ? 'Bank oladi' : 'Bank sotadi'}</span><strong>{number(selectedOffer.rate)} <small>so‘m</small></strong></div></div>}</> : <div className="quote-pair">{(['sell', 'buy'] as const).map(side => <div key={side}><span>{side === 'sell' ? 'Bank oladi' : 'Bank sotadi'}</span><strong>{detailRow?.[side].rate ? number(detailRow[side].rate!) : '—'} <small>so‘m</small></strong><ChangeDetails change={detailRow?.[side].offer?.change ?? detailRow?.[side].excluded?.change}/>{detailRow?.[side].excluded && <p className="basis-note">{exclusionText(detailRow[side].excluded!.reasons)}</p>}</div>)}</div>}
      {calculatorOpen && <ChangeDetails change={selectedOffer?.change ?? selectedExcluded?.change}/>}
      {calculatorOpen ? selectedOffer ? <SourceFacts offer={selectedOffer}/> : <><p className="section-description">{exclusionText(selectedExcluded?.reasons ?? [])}</p>{selectedExcluded?.source && <SourceFacts offer={selectedExcluded.source}/>}</> : <>{[detailRow?.sell.offer || detailRow?.sell.excluded?.source, detailRow?.buy.offer || detailRow?.buy.excluded?.source].filter((fact, i, all) => fact && (i === 0 || fact.source_url !== all[0]?.source_url || fact.checked_at !== all[0]?.checked_at)).map((fact, i) => fact && <SourceFacts key={i} offer={fact}/>)}</>}
      {activeResult?.source_health?.failed_sources.some(id => id === selectedOffer?.source_id || id === selectedExcluded?.source_id) && <p className="delivery-note">Manbadan yangi kurs olinmadi.</p>}
      <div className="source-info"><p>{activeResult?.coverage.eligible_banks} bank taqqoslandi · {activeResult?.coverage.covered_sources} manba.</p><p>{t.overallBasis}</p></div><button className="primary-button full-width" onClick={() => { setBankFilter(bankDetail.id); setCity('all'); setBankDetail(null); setCalculatorOpen(false); navigate('map', { currency: detailCurrency, direction: detailDirection }); }}><MapPin size={18}/>{t.branchesAction}</button></Dialog>}
    {branchDetail && <Dialog returnFocus={lastTrigger} title={t.branchDetail} onClose={() => setBranchDetail(null)}><RealBranchDetails onDirections={() => track(account.session, 'directions')} branch={branchDetail} currency={branchContext.currency} direction={branchContext.direction} offer={branchQuote.data?.offers.find(o => o.bank_id === branchDetail.bank_id)}/></Dialog>}
  </>;
}
