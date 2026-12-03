import { describe, expect, it } from 'vitest';
import { checkedLabel, quoteCondition, exclusionText } from './presentation';

describe('quote presentation', () => {
  const now = new Date('2026-12-03T05:00:00Z');
  it('uses quote times and the Tashkent date rather than the browser timezone', () => {
    expect(checkedLabel(['2026-12-03T04:04:00Z'], now)).toBe('Tekshirildi: bugun, 09:04');
    expect(checkedLabel(['2026-12-02T23:10:00Z'], now)).toBe('Tekshirildi: bugun, 04:10');
    expect(checkedLabel(['2026-12-02T04:04:00Z'], now)).not.toContain('bugun');
    expect(checkedLabel([], now)).toBeNull();
  });
  it('distinguishes separate retrievals, including within one minute', () => {
    expect(checkedLabel(['2026-12-03T04:01:00Z', '2026-12-03T04:04:00Z'], now)).toBe('Tekshirildi: bugun, 09:01–09:04');
    expect(checkedLabel(['2026-12-03T04:04:00Z', '2026-12-03T04:04:30Z'], now)).toBe('Tekshirildi: bugun, 09:04:00–09:04:30');
  });
  it('removes only the generic caveat and retains specific conditions and failures', () => {
    expect(quoteCondition('Bank e’lon qilgan ayirboshlash shoxobchasi kursi; filialda aniqlashtiring.')).toBeNull();
    expect(quoteCondition('Faqat Toshkent filiallarida.')).toBe('Faqat Toshkent filiallarida.');
    expect(exclusionText(['collection_failed', 'expired'])).toContain('Manbadan yangi kurs olinmadi.');
  });
});
