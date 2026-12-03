import { lazy, Suspense, useMemo, useState } from 'react';
import { MapPin, LocateFixed, RotateCcw, ChevronRight } from 'lucide-react';
import { Mark } from './ui';
import { branchPosition, distanceKm, filterBranches, type Position } from './data/branchMap';
import type { BranchRecord } from './data/types';
const BranchMap = lazy(() => import('./BranchMap'));

export default function ConnectedBranches({ records, loading, error, refresh, city, setCity, bank, setBank, selectedId, onSelect }: {
  records: BranchRecord[]; loading: boolean; error?: Error; refresh: () => void;
  city: string; setCity: (v: string) => void; bank: string; setBank: (v: string) => void;
  selectedId: string | null; onSelect: (b: BranchRecord) => void;
}) {
  const [view, setView] = useState<'map' | 'list'>('map');
  const [position, setPosition] = useState<Position | null>(null);
  const [locationState, setLocationState] = useState('');
  const [fxOnly, setFxOnly] = useState(false);
  const cities = [...new Set(records.map(r => r.city_id).filter((c): c is string => !!c))].sort();
  const banks = [...new Map(records.map(r => [r.bank_id, r.bank_name])).entries()];
  const filtered = useMemo(() => filterBranches(records, city, bank, position, fxOnly), [records, city, bank, position, fxOnly]);
  const mapped = filtered.filter(r => branchPosition(r)).length;
  const reset = () => { setCity('Toshkent'); setBank('all'); setPosition(null); setLocationState(''); setFxOnly(false); };
  function nearby() {
    if (!navigator.geolocation) { setLocationState('Joylashuv mavjud emas. Shaharni tanlang.'); return; }
    setLocationState('Joylashuv aniqlanmoqda…');
    navigator.geolocation.getCurrentPosition(p => {
      setPosition({ latitude: p.coords.latitude, longitude: p.coords.longitude });
      setCity('all'); setLocationState('To‘g‘ri chiziq bo‘yicha masofa · yo‘l masofasi emas.');
    }, () => { setLocationState('Joylashuv olinmadi. Shaharni qo‘lda tanlashingiz mumkin.'); }, { enableHighAccuracy: false, timeout: 10000, maximumAge: 0 });
  }
  return <>
    <div className="page-heading"><p className="eyebrow">Xarita</p><h1>Qulay filialni toping</h1><p>Banklarning rasmiy manzillari. Ayirboshlash xizmati ko‘rsatilgan filiallar birinchi.</p></div>
    <div className="map-filters"><label>Shahar<select aria-label="Shahar" value={city} onChange={e => { setCity(e.target.value); setPosition(null); setLocationState(''); }}><option value="all">Barcha shaharlar</option>{!cities.includes('Toshkent') && <option>Toshkent</option>}{cities.map(c => <option key={c}>{c}</option>)}</select></label><label>Bank<select aria-label="Bank" value={bank} onChange={e => setBank(e.target.value)}><option value="all">Barcha banklar</option>{bank !== 'all' && !banks.some(([id]) => id === bank) && <option value={bank}>{bank} · filial mavjud emas</option>}{banks.map(([id, name]) => <option value={id} key={id}>{name}</option>)}</select></label><button className="text-button nearby-button" onClick={nearby} disabled={locationState === 'Joylashuv aniqlanmoqda…'}><LocateFixed size={17}/>Yaqinimda</button><button className="text-button clear-filters" onClick={reset}><RotateCcw size={16}/>Tozalash</button></div>
    <label className="fx-only"><input type="checkbox" checked={fxOnly} onChange={e => setFxOnly(e.target.checked)}/>Faqat ayirboshlash xizmati ko‘rsatilgan filiallar</label>
    <p className="coverage" role="status">{locationState || 'Joylashuv faqat “Yaqinimda” bosilganda so‘raladi va saqlanmaydi.'}</p>
    <div className="mobile-map-tabs"><button className={view === 'map' ? 'active' : ''} onClick={() => setView('map')}>Xarita · {mapped}</button><button className={view === 'list' ? 'active' : ''} onClick={() => setView('list')}>Ro‘yxat · {filtered.length}</button></div>
    <div className={`real-branches-layout view-${view}`}>
      <section className="branch-list panel" aria-label="Filiallar"><div className="branch-list-heading"><h2>Filiallar</h2><span className="count">{loading ? '…' : filtered.length}</span></div>
        {loading ? <p className="empty-state" role="status">Filiallar yuklanmoqda…</p> : error ? <div className="empty-state" role="alert"><p>Filiallar olinmadi.</p><button className="text-button" onClick={refresh}>Qayta urinish</button></div> : !filtered.length ? <div className="empty-state"><MapPin/><h3>Bu filtrda filial topilmadi</h3><p>Boshqa shahar yoki bankni tanlang.</p><button className="text-button" onClick={reset}>Filtrlarni tozalash</button></div> : filtered.map(r => {
          const p = branchPosition(r);
          return <button className={`branch-row ${selectedId === r.id ? 'selected' : ''}`} key={r.id} onClick={() => onSelect(r)}><Mark bank={{ id: r.bank_id, mark: r.bank_name.slice(0, 2).toUpperCase() }}/><span><strong>{r.bank_name}</strong><span>{r.name}</span><small>{r.address}</small><small className="hours-line">{r.fx_service_evidence.published === true ? 'Ayirboshlash xizmati ko‘rsatilgan' : 'Ayirboshlash xizmati tasdiqlanmagan'}</small>{!p && <small>Xaritadagi joylashuv mavjud emas</small>}{p && position && <small>{distanceKm(position, p).toLocaleString('uz-UZ', { maximumFractionDigits: 1 })} km · to‘g‘ri chiziq</small>}</span><ChevronRight size={17}/></button>;
        })}
      </section>
      <div className="real-map-panel"><Suspense fallback={<div className="map-status">Xarita yuklanmoqda…</div>}><BranchMap records={loading || error ? [] : filtered} selectedId={selectedId} onSelect={onSelect}/></Suspense><p className="map-list-hint">{mapped} ta xaritada · {filtered.length - mapped} ta faqat ro‘yxatda. Valyuta turi va mavjudligini filialda aniqlashtiring.</p></div>
    </div>
  </>;
}
