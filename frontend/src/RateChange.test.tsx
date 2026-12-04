import { expect, it } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import { ChangeDetails, RateChange, changePresentation } from './RateChange';
import type { RateChange as Change } from './data/types';

const change = (delta_uzs: string): Change => ({ status: 'available', delta_uzs, reason: null,
  current_date: '2026-12-04', baseline_date: '2026-12-03', timezone: 'Asia/Tashkent', normalized_unit: '1', quote_currency: 'UZS',
  current_observation_id: 2, baseline_observation_id: 1, baseline_rate: '135.125', baseline_checked_at: '2026-12-03T04:00:00Z',
  valid_until: '2026-12-04T19:00:00Z', current_reasons: [], baseline_reasons: [] });
it('formats positive, negative, zero and fractional movements without rounding', () => {
  for (const [raw, movement, value] of [['25', 'up', '+25'], ['-10', 'down', '−10'], ['0.000', 'zero', '0'],
    ['-0.005', 'down', '−0,005'], ['0.000000000000000001', 'up', '+0,000000000000000001']]) {
    expect(changePresentation(change(raw))).toMatchObject({ movement, value });
    const html = renderToStaticMarkup(<RateChange change={change(raw)}/>);
    expect(html.includes('<svg')).toBe(movement !== 'zero');
    expect(html).toContain('aria-label=');
  }
});
it('renders unavailable history as a dash with a reason and baseline date in details', () => {
  const missing: Change = { ...change('0'), status: 'unavailable', reason: 'yesterday_missing', baseline_rate: null, delta_uzs: null };
  expect(changePresentation(missing)).toMatchObject({ value: '—', movement: 'unavailable' });
  const html = renderToStaticMarkup(<ChangeDetails change={missing}/>);
  expect(html).toContain('03.12.2026');
  expect(html).toContain('kuzatuv mavjud emas');
  expect(renderToStaticMarkup(<ChangeDetails change={change('0')}/>)).toContain('135,125 UZS');
});
