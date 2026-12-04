import { describe, expect, it } from 'vitest';
import { bankRates } from './rates';
import type { Comparison, Offer } from './types';

const offer = (id: string, rate: string, best = false) => ({ bank_id: id, bank_name: id, rate, is_best: best } as Offer);
const comparison = (offers: Offer[], excluded: Comparison['coverage']['excluded'] = []): Comparison => ({
  snapshot_id: 'one', currency: 'USD', offers, coverage: { eligible_banks: offers.length, covered_sources: 8, excluded },
} as Comparison);
describe('two-sided bank rates', () => {
  const buying = comparison([offer('b', '12345.000000000000000001', true), offer('a', '12345.000000000000000001', true), offer('c', '12345')], [
    { source_id: 'd', bank_id: 'd', reasons: ['side_unavailable'] },
    { source_id: 'e', bank_id: 'e', reasons: ['expired'], retained_rate: '99000' },
    { source_id: 'f', bank_id: 'f', reasons: ['product_not_comparable'], retained_rate: '98000' },
  ]);
  const selling = comparison([offer('d', '12400', true), offer('c', '12400', true), offer('b', '12500')], [
    { source_id: 'a', bank_id: 'a', reasons: ['side_unavailable'] },
    { source_id: 'e', bank_id: 'e', reasons: ['expired'], retained_rate: '10' },
  ]);
  it('sorts each side exactly with deterministic ties, retained quotes after eligible offers and missing last', () => {
    expect(bankRates(buying, selling, 'sell').map(b => b.id)).toEqual(['a', 'b', 'c', 'e', 'f', 'd']);
    expect(bankRates(buying, selling, 'buy').map(b => b.id)).toEqual(['c', 'd', 'b', 'e', 'a', 'f']);
  });
  it('preserves both independent sets of tied winners and opposite-side-only banks', () => {
    for (const sort of ['sell', 'buy'] as const) {
      const rows = bankRates(buying, selling, sort);
      expect(rows.filter(b => b.sell.offer?.is_best).map(b => b.id).sort()).toEqual(['a', 'b']);
      expect(rows.filter(b => b.buy.offer?.is_best).map(b => b.id).sort()).toEqual(['c', 'd']);
      expect(rows.find(b => b.id === 'd')?.sell.rate).toBeNull();
      expect(rows.find(b => b.id === 'd')?.buy.rate).toBe('12400');
      expect(rows.find(b => b.id === 'e')?.sell.offer).toBeUndefined();
      expect(rows.find(b => b.id === 'f')?.sell.offer).toBeUndefined();
    }
  });
  it('rejects mixed snapshots/currencies and handles empty coverage', () => {
    expect(() => bankRates(buying, { ...selling, snapshot_id: 'two' }, 'sell')).toThrow();
    expect(() => bankRates(buying, { ...selling, currency: 'EUR' }, 'sell')).toThrow();
    expect(bankRates(comparison([]), comparison([]), 'sell')).toEqual([]);
  });
});
