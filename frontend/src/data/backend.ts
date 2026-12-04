import type { ApiMode, Branches, Comparison, ComparisonInput, CurrencyCoverage, RatesSource, References } from './types';

export function comparisonExpiry(result: Comparison): string | null {
  return [result.freshness.next_expiry, result.change_dates?.valid_until]
    .filter((v): v is string => !!v).sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? null;
}

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}
export class BackendSource implements RatesSource<Comparison, CurrencyCoverage, Branches, References> {
  readonly mode = 'connected';
  constructor(readonly apiMode: ApiMode = 'public', private base = '/api') {}
  private async get<T>(path: string, params: Record<string, string> = {}, signal?: AbortSignal): Promise<T> {
    const response = await fetch(`${this.base}${path}?${new URLSearchParams(params)}`, { signal, cache: 'no-store', credentials: 'omit' });
    if (!response.ok) throw new ApiError(response.status, `API ${response.status}`);
    return response.json() as Promise<T>;
  }
  async compare(input: ComparisonInput, signal?: AbortSignal): Promise<Comparison> {
    const direction = input.direction === 'sell' ? 'Sotaman' : 'Sotib olaman';
    const result = await this.get<Comparison>('/compare', { ...input, direction, mode: this.apiMode }, signal);
    const expectedKind = this.apiMode === 'research' ? 'real_research' : this.apiMode;
    if (result.data_kind !== expectedKind || result.currency !== input.currency || result.direction !== direction || result.amount !== input.amount || (input.snapshot_id && result.snapshot_id !== input.snapshot_id)) throw new Error('Comparison contract mismatch');
    return result;
  }
  async rates(currency: string, signal?: AbortSignal) {
    const buying = await this.compare({ currency, direction: 'sell', amount: '1' }, signal);
    if (!buying.snapshot_id) throw new Error('Missing quote snapshot');
    const selling = await this.compare({ currency, direction: 'buy', amount: '1', snapshot_id: buying.snapshot_id }, signal);
    if (buying.change_dates?.today !== selling.change_dates?.today) throw new Error('Comparison date changed; refresh required');
    const expiries = [comparisonExpiry(buying), comparisonExpiry(selling)].filter((v): v is string => !!v);
    return { buying, selling, snapshot_id: buying.snapshot_id, calculated_at: buying.calculated_at,
      next_expiry: expiries.sort((a, b) => Date.parse(a) - Date.parse(b))[0] ?? null };
  }
  currencies(signal?: AbortSignal) { return this.get<CurrencyCoverage>('/currencies', { mode: this.apiMode }, signal); }
  branches(city?: string, bank?: string, signal?: AbortSignal) {
    // A synthetic comparison session never fetches real branch records.
    if (this.apiMode === 'synthetic') return Promise.resolve<Branches>({ data_kind: 'synthetic', records: [] });
    return this.get<Branches>('/branches', { ...(city ? { city } : {}), ...(bank ? { bank } : {}) }, signal);
  }
  references(signal?: AbortSignal) {
    if (this.apiMode === 'synthetic') return Promise.resolve<References>({ kind: 'reference', collection_stale: true, calculated_at: '', rates: [] });
    return this.get<References>('/reference-rates', {}, signal);
  }
}
