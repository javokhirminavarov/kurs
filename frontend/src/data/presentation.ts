const zone = 'Asia/Tashkent';
const date = (value: Date) => new Intl.DateTimeFormat('en-CA', { timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit' }).format(value);
const time = (value: Date, seconds = false) => new Intl.DateTimeFormat('en-GB', { timeZone: zone, hour: '2-digit', minute: '2-digit', ...(seconds ? { second: '2-digit' } : {}) }).format(value);
const day = (value: Date, now: Date) => date(value) === date(now) ? 'bugun' : new Intl.DateTimeFormat('uz-UZ', { timeZone: zone, dateStyle: 'short' }).format(value);

/** Only actual included quote retrievals; snapshot publication is not a bank check. */
export function checkedLabel(values: string[], now = new Date()): string | null {
  const times = [...new Set(values.map(v => new Date(v).getTime()).filter(Number.isFinite))].sort((a, b) => a - b);
  if (!times.length) return null;
  const first = new Date(times[0]), last = new Date(times[times.length - 1]);
  const seconds = times.length > 1 && date(first) === date(last) && time(first) === time(last);
  let value = `${day(first, now)}, ${time(first, seconds)}`;
  if (times.length > 1) value += `–${date(first) === date(last) ? '' : `${day(last, now)}, `}${time(last, seconds)}`;
  return `Tekshirildi: ${value}`;
}

export function quoteCondition(value?: string | null): string | null {
  if (!value) return null;
  // This repeated bank-wide caveat belongs once in branch details. Preserve specific conditions.
  return /^Bank e[’']lon qilgan ayirboshlash shoxobchasi kursi[;,] filialda aniqlashtiring\.?$/u.test(value.trim()) ? null : value;
}

export function exclusionText(reasons: string[]): string {
  const labels: Record<string, string> = {
    collection_failed: 'Manbadan yangi kurs olinmadi.', expired: 'Kurs ma’lumoti eskirgan.',
    source_date_stale: 'Bank e’lon qilgan sana eskirgan.', side_unavailable: 'Bu yo‘nalishda kurs yo‘q.',
    currency_unavailable: 'Bu valyutada kurs yo‘q.', product_not_comparable: 'Ilovadagi kurs naqd kurs bilan taqqoslanmaydi.',
  };
  return [...new Set(reasons.map(r => labels[r] || 'Kurs taqqoslashga tasdiqlanmagan.'))].join(' ');
}
