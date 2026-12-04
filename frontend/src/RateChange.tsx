import { ArrowDown, ArrowUp } from 'lucide-react';
import { formatDecimal } from './data/decimal';
import type { RateChange as Change } from './data/types';

const reasons: Record<string, string> = {
  today_side_unavailable: 'Bugungi kurs mavjud emas.',
  today_collection_failed: 'Bugungi kursni olish muvaffaqiyatsiz tugadi.',
  today_not_collected: 'Bugun hali yangi kurs olinmagan.',
  today_ineligible: 'Bugungi kurs eskirgan yoki taqqoslashga mos emas.',
  today_not_live: 'Bugungi kurs jonli manbadan muvaffaqiyatli olinmagan.',
  yesterday_missing: 'Kecha shu valyuta va kurs turi bo‘yicha kuzatuv mavjud emas.',
  yesterday_invalid: 'Kechagi kurs mavjud emas yoki taqqoslashga yaroqsiz.',
};
export function changePresentation(change?: Change) {
  if (change?.status !== 'available' || change.delta_uzs === null) return {
    movement: 'unavailable', value: '—', label: reasons[change?.reason ?? ''] || 'Taqqoslash ma’lumoti mavjud emas.',
  };
  const raw = change.delta_uzs;
  const zero = !/[1-9]/.test(raw);
  const negative = raw.startsWith('-');
  const value = formatDecimal(raw.replace(/^-/, ''));
  return { movement: zero ? 'zero' : negative ? 'down' : 'up',
    value: zero ? '0' : `${negative ? '−' : '+'}${value}`,
    label: zero ? 'Kechagiga nisbatan o‘zgarmagan: 0 UZS.' : `Kechagiga nisbatan ${value} UZS ${negative ? 'pasaygan' : 'oshgan'}.`,
  };
}
export function RateChange({ change }: { change?: Change }) {
  const p = changePresentation(change);
  return <span className={`rate-change movement-${p.movement}`} aria-label={p.label} title={p.label}>
    {p.movement === 'up' && <ArrowUp size={11} aria-hidden="true"/>}
    {p.movement === 'down' && <ArrowDown size={11} aria-hidden="true"/>}
    <span aria-hidden="true">{p.value}</span>
  </span>;
}
export function ChangeDetails({ change }: { change?: Change }) {
  const p = changePresentation(change);
  const date = change?.baseline_date.split('-').reverse().join('.');
  return <div className="change-details">
    <p>Kechagi kurs{date ? ` · ${date} (Toshkent)` : ''}: <b>{change?.baseline_rate ? `${formatDecimal(change.baseline_rate)} UZS` : '—'}</b></p>
    <p>{p.label}</p>
  </div>;
}
