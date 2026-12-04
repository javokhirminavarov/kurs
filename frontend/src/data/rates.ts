import Decimal from 'decimal.js';
import type { Comparison, Coverage, Direction, Offer } from './types';

export type RateSide = { rate: string | null; offer?: Offer; excluded?: Coverage['excluded'][number] };
export type BankRate = { id: string; name: string; sell: RateSide; buy: RateSide };
export const sortStorageKey = 'kurs.rates-sort.v1';
export function readRateSort(): Direction {
  try { return localStorage.getItem(sortStorageKey) === 'buy' ? 'buy' : 'sell'; } catch { return 'sell'; }
}
export function saveRateSort(value: Direction) {
  try { localStorage.setItem(sortStorageKey, value); } catch { /* Session selection still works. */ }
}
const idOrder = (a: string, b: string) => a < b ? -1 : a > b ? 1 : 0;

/** Merge the two server-ranked sides of one immutable snapshot. Never infer eligibility. */
export function bankRates(buying: Comparison, selling: Comparison, sort: Direction): BankRate[] {
  if (buying.snapshot_id !== selling.snapshot_id || buying.currency !== selling.currency) throw new Error('Mismatched rate snapshots');
  const banks = new Map<string, BankRate>();
  for (const [direction, result] of [['sell', buying], ['buy', selling]] as const) {
    const bank = (id: string, name: string) => {
      if (!banks.has(id)) banks.set(id, { id, name, sell: { rate: null }, buy: { rate: null } });
      return banks.get(id)!;
    };
    // Server order chooses the best eligible offer if a bank has multiple sources.
    for (const offer of result.offers) {
      const row = bank(offer.bank_id, offer.bank_name);
      if (!row[direction].offer) row[direction] = { rate: offer.rate, offer };
    }
    for (const excluded of [...result.coverage.excluded].sort((a, b) => idOrder(a.source_id, b.source_id))) {
      const row = bank(excluded.bank_id || excluded.source_id, excluded.bank_name || excluded.source_id);
      if (!row[direction].offer && (!row[direction].excluded || (!row[direction].rate && excluded.retained_rate))) {
        row[direction] = { rate: excluded.retained_rate ?? null, excluded };
      }
    }
  }
  return [...banks.values()].sort((a, b) => {
    const left = a[sort], right = b[sort];
    // Preserve eligible-first ranking; retained stale quotes are informational only.
    if (!!left.offer !== !!right.offer) return left.offer ? -1 : 1;
    if ((left.rate === null) !== (right.rate === null)) return left.rate === null ? 1 : -1;
    const byRate = left.rate !== null && right.rate !== null ? new Decimal(left.rate).cmp(right.rate) * (sort === 'sell' ? -1 : 1) : 0;
    return byRate || idOrder(a.id, b.id);
  });
}
