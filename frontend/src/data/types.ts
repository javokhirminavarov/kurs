export type Direction = 'sell' | 'buy';
export type ApiMode = 'public' | 'research' | 'synthetic';
export type ComparisonInput = { amount: string; currency: string; direction: Direction; snapshot_id?: string };
/** Providers never share a cache or substitute for one another. */
export interface RatesSource<TComparison, TCurrencies, TBranches, TReferences> {
  readonly mode: 'demo' | 'connected';
  compare(input: ComparisonInput, signal?: AbortSignal): TComparison | Promise<TComparison>;
  currencies(signal?: AbortSignal): TCurrencies | Promise<TCurrencies>;
  branches(city?: string, bank?: string, signal?: AbortSignal): TBranches | Promise<TBranches>;
  references(signal?: AbortSignal): TReferences | Promise<TReferences>;
}
export type SourceFacts = Pick<Offer, 'checked_at' | 'expires_at' | 'source_time' | 'source_time_precision' | 'source_timezone' | 'source_url' | 'conditions'>;
export type RateChange = {
  status: 'available' | 'unavailable'; reason: string | null; delta_uzs: string | null;
  current_date: string; baseline_date: string; timezone: 'Asia/Tashkent'; normalized_unit: '1'; quote_currency: 'UZS';
  current_observation_id: number | null; baseline_observation_id: number | null;
  baseline_rate: string | null; baseline_checked_at: string | null; valid_until: string;
  current_reasons: string[]; baseline_reasons: string[];
};
export type Coverage = { eligible_banks: number; covered_sources: number; excluded: { source_id: string; bank_id?: string; bank_name?: string; reasons: string[]; source?: SourceFacts; retained_rate?: string | null; change?: RateChange }[] };
export type Offer = {
  bank_id: string; bank_name: string; source_id: string; observation_id: number;
  rate: string; total_uzs: string; display_total_uzs: string; difference_uzs: string; display_difference_uzs: string;
  checked_at: string; expires_at: string; source_time: string | null; source_time_precision: string | null;
  source_timezone: string | null; source_url: string; is_best: boolean; review_flags: string[];
  conditions?: string | null;
  change?: RateChange;
};
export type Comparison = {
  snapshot_id: string; snapshot_created_at: string; calculated_at: string; data_kind: string;
  amount: string; currency: string; direction: 'Sotaman' | 'Sotib olaman';
  offers: Offer[]; best_bank_ids: string[]; coverage: Coverage; freshness: { next_expiry: string | null };
  source_health?: { failed_sources: string[] };
  change_dates?: { today: string; yesterday: string; timezone: 'Asia/Tashkent'; valid_until: string };
  daily_schedule?: { time: string; timezone: string; checked_at: string; next_check: string };
};
export type CurrencyCoverage = { snapshot_id: string; calculated_at: string; currencies: { currency: string; Sotaman: Coverage; 'Sotib olaman': Coverage }[] };
export type BranchRecord = {
  id: string; bank_id: string; bank_name: string; name: string; city_id: string | null; address: string;
  location_review_status: string; ordinary_weekly_hours: unknown; holiday_exceptions: unknown;
  phone: string | null; opening_status: null; stock: null; verified_branch_quote: null;
  published_coordinates: { latitude: number | null; longitude: number | null };
  fx_service_evidence: { published: boolean | null; basis: string }; review_flags: string[];
  provenance: { source_url: string; retrieved_at: string }; [key: string]: unknown;
};
export type Branches = { data_kind: string; records: BranchRecord[] };
export type References = { kind: 'reference'; collection_stale: boolean; calculated_at: string; rates: {
  currency: string; reference: string | null; source_time: string | null; retrieved_at: string; source_url: string;
}[] };
