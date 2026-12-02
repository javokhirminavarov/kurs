import type { ApiMode, Branches, Comparison, ComparisonInput, CurrencyCoverage, RatesSource, References } from './types';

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
    if (result.data_kind !== expectedKind || result.currency !== input.currency || result.direction !== direction || result.amount !== input.amount) throw new Error('Comparison contract mismatch');
    return result;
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
