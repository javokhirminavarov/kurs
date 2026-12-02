/** String-only formatting: retain all supplied precision, never recompute money. */
export function formatDecimal(value: string): string {
  if (!/^-?\d+(\.\d+)?$/.test(value)) return '—';
  const [whole, fraction = ''] = value.split('.');
  const trimmed = fraction.replace(/0+$/, '');
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + (trimmed ? ',' + trimmed : '');
}
export function normalizeAmount(raw: string): string | null {
  const clean = raw.trim().replace(',', '.');
  if (!/^\d{1,10}(\.\d{1,6})?$/.test(clean)) return null;
  const [integer, fraction = ''] = clean.split('.');
  const whole = BigInt(integer);
  if (whole > 1000000000n || (whole === 1000000000n && /[1-9]/.test(fraction)) || !/[1-9]/.test(clean)) return null;
  return whole.toString() + (fraction ? '.' + fraction : '');
}
