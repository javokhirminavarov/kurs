import { afterEach, describe, expect, it, vi } from 'vitest';
import { BackendSource, comparisonExpiry } from './backend';
import type { Comparison } from './types';
import { formatDecimal, normalizeAmount } from './decimal';
import { demoSource } from './demo';

afterEach(() => vi.unstubAllGlobals());
describe('decimal strings', () => {
  it('formats full precision and validates fractional input without binary arithmetic', () => {
    expect(formatDecimal('12345678901234567890.123456789012345678')).toBe('12 345 678 901 234 567 890,123456789012345678');
    expect(formatDecimal('1208012.50')).toBe('1 208 012,5');
    expect(normalizeAmount('00100,250000')).toBe('100.250000');
    expect(normalizeAmount('0.000001')).toBe('0.000001');
    for (const raw of ['NaN', '1e3', '1,000.25', '0', '-1', '1000000000.000001', '0.0000001']) expect(normalizeAmount(raw)).toBeNull();
  });
});
describe('isolated providers', () => {
  it('orders expiry instants across different UTC offsets', () => {
    const result = { freshness: { next_expiry: '2026-12-04T20:00:00Z' },
      change_dates: { valid_until: '2026-12-05T00:00:00+05:00' } } as Comparison;
    expect(comparisonExpiry(result)).toBe('2026-12-05T00:00:00+05:00');
  });
  it('expires day comparisons at Tashkent midnight and rejects mixed calendar dates', async () => {
    let rollover = false;
    vi.stubGlobal('fetch', vi.fn().mockImplementation(async (url: string) => {
      const p = new URL(url, 'https://example.invalid').searchParams;
      return { ok: true, json: async () => ({ snapshot_id: 'one', data_kind: 'public', currency: p.get('currency'),
        amount: p.get('amount'), direction: p.get('direction'), calculated_at: '2026-12-04T18:59:59Z',
        change_dates: { today: rollover && p.has('snapshot_id') ? '2026-12-05' : '2026-12-04', valid_until: '2026-12-04T19:00:00Z' },
        freshness: { next_expiry: '2026-12-05T04:30:00Z' } }) };
    }));
    expect((await new BackendSource().rates('USD')).next_expiry).toBe('2026-12-04T19:00:00Z');
    rollover = true;
    await expect(new BackendSource().rates('USD')).rejects.toThrow('Comparison date changed');
  });
  it('pins both sides to the first snapshot and keeps the earliest expiry', async () => {
    const fetch = vi.fn().mockImplementation(async (url: string) => {
      const params = new URL(url, 'https://example.invalid').searchParams;
      return { ok: true, json: async () => ({ snapshot_id: 'one', data_kind: 'public', currency: params.get('currency'), amount: params.get('amount'), direction: params.get('direction'), calculated_at: '2026-12-04T04:00:00Z', freshness: { next_expiry: params.has('snapshot_id') ? '2026-12-04T05:00:00Z' : '2026-12-04T06:00:00Z' } }) };
    });
    vi.stubGlobal('fetch', fetch);
    const result = await new BackendSource().rates('EUR');
    expect(fetch.mock.calls[1][0]).toContain('snapshot_id=one');
    expect(result.buying.currency).toBe('EUR');
    expect(result.selling.currency).toBe('EUR');
    expect(result.next_expiry).toBe('2026-12-04T05:00:00Z');
  });
  it('rejects a response from another snapshot', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ amount: '1', currency: 'USD', direction: 'Sotaman', data_kind: 'public', snapshot_id: 'other' }) }));
    await expect(new BackendSource().compare({ currency: 'USD', direction: 'sell', amount: '1', snapshot_id: 'one' })).rejects.toThrow('mismatch');
  });
  it('passes the actual comparison contract, abort signal and no-store policy', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ amount: '100.25', currency: 'USD', direction: 'Sotib olaman', data_kind: 'synthetic' }) });
    vi.stubGlobal('fetch', fetch);
    const signal = new AbortController().signal;
    await new BackendSource('synthetic').compare({ amount: '100.25', currency: 'USD', direction: 'buy' }, signal);
    expect(fetch).toHaveBeenCalledWith('/api/compare?amount=100.25&currency=USD&direction=Sotib+olaman&mode=synthetic', { signal, cache: 'no-store', credentials: 'omit' });
  });
  it('propagates outages without fixture fallback', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503 }));
    await expect(new BackendSource().compare({ amount: '1', currency: 'USD', direction: 'sell' })).rejects.toThrow('503');
    expect((await demoSource.compare({ amount: '1', currency: 'USD', direction: 'sell' })).rows).toHaveLength(7);
  });
  it('rejects cross-mode or mismatched responses', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => ({ amount: '1', currency: 'USD', direction: 'Sotaman', data_kind: 'synthetic' }) }));
    await expect(new BackendSource('public').compare({ amount: '1', currency: 'USD', direction: 'sell' })).rejects.toThrow('mismatch');
  });
  it('never mixes real branches or CBU into a synthetic session', async () => {
    const fetch = vi.fn(); vi.stubGlobal('fetch', fetch);
    const synthetic = new BackendSource('synthetic');
    expect((await synthetic.branches()).records).toEqual([]);
    expect((await synthetic.references()).rates).toEqual([]);
    expect(fetch).not.toHaveBeenCalled();
  });
  it('sends real branch filters and retains unknowns and review fields', async () => {
    const record = { id: 'real', city_id: null, phone: null, published_coordinates: { latitude: null, longitude: null }, review_flags: ['source_stable_id_missing'] };
    const fetch = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ data_kind: 'real_research', records: [record] }) });
    vi.stubGlobal('fetch', fetch);
    expect((await new BackendSource().branches('Toshkent', 'cbu-75')).records[0]).toEqual(record);
    expect(fetch.mock.calls[0][0]).toBe('/api/branches?city=Toshkent&bank=cbu-75');
  });
});
