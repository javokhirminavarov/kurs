import { ArrowDown, ArrowUp, Check } from 'lucide-react';
import { BankLogo } from './BankLogo';
import { RateChange } from './RateChange';
import { formatDecimal } from './data/decimal';
import { bankRates, type BankRate, type RateSide } from './data/rates';
import type { Comparison, Direction } from './data/types';

function status(side: RateSide) {
  const reasons = side.excluded?.reasons ?? [];
  if (reasons.some(r => ['expired', 'collection_failed', 'source_date_stale'].includes(r))) return 'Eskirgan · reytingga kiritilmaydi';
  if (reasons.includes('product_not_comparable')) return 'Ilovadagi kurs · naqd kurs bilan taqqoslanmaydi';
  if (reasons.some(r => !['side_unavailable', 'currency_unavailable'].includes(r))) return 'Taqqoslashga tasdiqlanmagan';
  return '';
}
function RateCell({ side }: { side: RateSide }) {
  return <span className={`unit-rate ${side.offer?.is_best ? 'best-rate' : ''} ${side.excluded ? 'excluded-rate' : ''}`}>
    <strong>{side.rate === null ? '—' : formatDecimal(side.rate)}</strong>
    <RateChange change={side.offer?.change ?? side.excluded?.change}/>
    {side.offer?.is_best && <small><Check size={11}/>Eng qulay</small>}
  </span>;
}
export function RatesTable({ buying, selling, sort, setSort, query, onSelect }: {
  buying?: Comparison; selling?: Comparison; sort: Direction; setSort: (value: Direction) => void;
  query: string; onSelect: (bank: BankRate) => void;
}) {
  const rows = buying && selling ? bankRates(buying, selling, sort).filter(b => b.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase())) : [];
  return <div className="unit-rates">
    <p className="change-explanation">O‘zgarishlar kechagi kursga nisbatan</p>
    <div className="rates-columns rates-headers" role="group" aria-label="Kurs bo‘yicha saralash">
      <span>Bank</span>
      <button aria-pressed={sort === 'sell'} onClick={() => setSort('sell')}><span>Bank oladi</span>{sort === 'sell' && <ArrowDown size={14}/>}</button>
      <button aria-pressed={sort === 'buy'} onClick={() => setSort('buy')}><span>Bank sotadi</span>{sort === 'buy' && <ArrowUp size={14}/>}</button>
    </div>
    <div className="bank-list">{rows.map(row => <button className="bank-row rates-columns unit-bank-row" key={row.id} onClick={() => onSelect(row)}>
      <span className="rate-bank"><span className="bank-identity"><BankLogo bankId={row.id} name={row.name}/><strong>{row.name}</strong></span>
        {(status(row.sell) || status(row.buy)) && <small>{status(row.sell) || status(row.buy)}</small>}</span>
      <RateCell side={row.sell}/><RateCell side={row.buy}/>
    </button>)}</div>
  </div>;
}
