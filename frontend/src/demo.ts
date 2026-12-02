import Decimal from 'decimal.js';
export type Currency = 'USD' | 'EUR' | 'RUB';
export type Direction = 'sell' | 'buy';
export type Scenario = 'normal' | 'tie' | 'limited' | 'none' | 'stale' | 'loading' | 'error';
export type Quote = { buy: string; sell: string };
export type Bank = { id: string; name: string; mark: string; quotes: Partial<Record<Currency, Quote>> };
export const currencies: Currency[] = ['USD', 'EUR', 'RUB'];
export const banks: Bank[] = [
  { id: 'kapital', name: 'Kapitalbank', mark: 'K', quotes: { USD: { buy: '12100', sell: '12170' }, EUR: { buy: '12780', sell: '12980' }, RUB: { buy: '120.5', sell: '127' } } },
  { id: 'ipak', name: 'Ipak Yo‘li Bank', mark: 'IY', quotes: { USD: { buy: '12085', sell: '12160' }, EUR: { buy: '12800', sell: '12950' }, RUB: { buy: '121', sell: '126.5' } } },
  { id: 'nbu', name: 'O‘zmilliybank', mark: 'N', quotes: { USD: { buy: '12070', sell: '12180' }, EUR: { buy: '12800', sell: '12950' }, RUB: { buy: '119', sell: '128' } } },
  { id: 'hamkor', name: 'Hamkorbank', mark: 'H', quotes: { USD: { buy: '12060', sell: '12190' }, EUR: { buy: '12760', sell: '13000' }, RUB: { buy: '120', sell: '127.5' } } },
  { id: 'infin', name: 'InfinBANK', mark: 'IN', quotes: { USD: { buy: '12050', sell: '12175' }, EUR: { buy: '12750', sell: '12990' }, RUB: { buy: '119.5', sell: '127' } } },
  { id: 'ofb', name: 'Orient Finans Bank', mark: 'OF', quotes: { USD: { buy: '12040', sell: '12200' }, EUR: { buy: '12700', sell: '13020' } } },
  { id: 'asaka', name: 'Asakabank', mark: 'A', quotes: { USD: { buy: '12030', sell: '12210' }, EUR: { buy: '12720', sell: '13010' }, RUB: { buy: '118', sell: '129' } } },
];
export const reference: Record<Currency, string> = { USD: '12135.76', EUR: '12906.42', RUB: '124.32' };
export function parseAmount(raw: string): Decimal | null {
  // No grouping separators, signs, exponent notation, or mixed separators.
  if (!/^\d{1,10}([.,]\d{1,6})?$/.test(raw.trim())) return null;
  const value = new Decimal(raw.trim().replace(',', '.'));
  return value.gt(0) && value.lte('1000000000') ? value : null;
}
export function number(value: Decimal.Value): string {
  const [whole, fraction] = new Decimal(value).toDecimalPlaces(2, Decimal.ROUND_HALF_UP).toFixed(2).split('.');
  return whole.replace(/\B(?=(\d{3})+(?!\d))/g, ' ') + (fraction === '00' ? '' : ',' + fraction.replace(/0$/, ''));
}
export function scenarioBanks(scenario: Scenario): Bank[] {
  if (['none', 'stale', 'loading', 'error'].includes(scenario)) return [];
  if (scenario === 'limited') return banks.slice(0, 1);
  if (scenario !== 'tie') return banks;
  return banks.map((bank, index) => index < 2 ? { ...bank, quotes: Object.fromEntries(currencies.map(currency => {
    const buy = Decimal.max(...banks.flatMap(b => b.quotes[currency] ? [b.quotes[currency]!.buy] : []));
    const sell = Decimal.min(...banks.flatMap(b => b.quotes[currency] ? [b.quotes[currency]!.sell] : []));
    return [currency, { buy: buy.toString(), sell: sell.toString() }];
  })) } : bank);
}
export function compare(raw: string, currency: Currency, direction: Direction, scenario: Scenario = 'normal') {
  const amount = parseAmount(raw);
  const available = scenarioBanks(scenario);
  const quotes = available.flatMap(bank => {
    const quote = bank.quotes[currency];
    return quote ? [{ bank, rate: new Decimal(direction === 'sell' ? quote.buy : quote.sell) }] : [];
  }).sort((a, b) => (direction === 'sell' ? b.rate.cmp(a.rate) : a.rate.cmp(b.rate)) || a.bank.id.localeCompare(b.bank.id));
  const bestRate = quotes[0]?.rate;
  return {
    amount, bestRate, coverage: quotes.length,
    rows: quotes.map(row => ({ ...row, total: amount ? row.rate.mul(amount) : null, best: row.rate.eq(bestRate), difference: amount ? row.rate.minus(bestRate).abs().mul(amount) : null })),
    missing: available.filter(bank => !bank.quotes[currency]),
  };
}
export function searchRows<T extends { bank: Bank }>(rows: T[], query: string): T[] {
  return rows.filter(row => row.bank.name.toLocaleLowerCase().includes(query.trim().toLocaleLowerCase()));
}
export type Branch = { id: string; bankId: string; name: string; city: string; address: string; x: number; y: number; hoursKnown: boolean };
export const branches: Branch[] = [
  { id: 'b1', bankId: 'kapital', name: 'Markaz filiali', city: 'Toshkent', address: 'Namuna ko‘chasi, 12-uy', x: 47, y: 40, hoursKnown: true },
  { id: 'b2', bankId: 'ipak', name: 'Bog‘ filiali', city: 'Toshkent', address: 'Bog‘ namuna ko‘chasi, 8-uy', x: 27, y: 58, hoursKnown: true },
  { id: 'b3', bankId: 'nbu', name: 'Sharq filiali', city: 'Toshkent', address: 'Sharq namuna ko‘chasi, 24-uy', x: 73, y: 30, hoursKnown: false },
  { id: 'b4', bankId: 'hamkor', name: 'Chinor filiali', city: 'Toshkent', address: 'Chinor namuna ko‘chasi, 6-uy', x: 67, y: 68, hoursKnown: true },
  { id: 'b5', bankId: 'infin', name: 'Yangi shahar filiali', city: 'Toshkent', address: 'Yangi namuna ko‘chasi, 18-uy', x: 30, y: 25, hoursKnown: false },
  { id: 'b6', bankId: 'ofb', name: 'Sohil filiali', city: 'Toshkent', address: 'Sohil namuna ko‘chasi, 3-uy', x: 46, y: 77, hoursKnown: true },
  { id: 'b7', bankId: 'asaka', name: 'Chorsu filiali', city: 'Samarqand', address: 'Namuna maydoni, 5-uy', x: 45, y: 45, hoursKnown: true },
  { id: 'b8', bankId: 'kapital', name: 'Zarafshon filiali', city: 'Samarqand', address: 'Namuna xiyoboni, 10-uy', x: 68, y: 65, hoursKnown: true },
];
