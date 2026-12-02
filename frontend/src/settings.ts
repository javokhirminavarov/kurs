import { banks, currencies, parseAmount, number, type Currency, type Direction } from './demo';
export type Rule = { id: string; currency: Currency; direction: Direction; bankId: string; condition: 'gte' | 'lte'; target: string; recurring: boolean; paused: boolean };
export type Settings = { daily: boolean; conditional: boolean; dailyCurrency: Currency; time: string; rules: Rule[] };
export const STORAGE_KEY = 'kurs.frontend-demo.v1';
export const defaults = (): Settings => ({ daily: false, conditional: false, dailyCurrency: 'USD', time: '09:00', rules: [] });
export function readSettings(storage: Pick<Storage, 'getItem'>): Settings {
  try {
    const data = JSON.parse(storage.getItem(STORAGE_KEY) || 'null');
    if (!data || typeof data.daily !== 'boolean' || typeof data.conditional !== 'boolean' || !currencies.includes(data.dailyCurrency) || !/^([01]\d|2[0-3]):[0-5]\d$/.test(data.time) || !Array.isArray(data.rules)) return defaults();
    if (!data.rules.every((r: Rule) => typeof r.id === 'string' && currencies.includes(r.currency) && ['sell', 'buy'].includes(r.direction) && (r.bankId === 'any' || banks.some(b => b.id === r.bankId && b.quotes[r.currency])) && ['gte', 'lte'].includes(r.condition) && typeof r.target === 'string' && parseAmount(r.target) && typeof r.recurring === 'boolean' && typeof r.paused === 'boolean')) return defaults();
    return data;
  } catch { return defaults(); }
}
export function saveSettings(storage: Pick<Storage, 'setItem'>, settings: Settings): boolean {
  try { storage.setItem(STORAGE_KEY, JSON.stringify(settings)); return true; } catch { return false; }
}
export function upsertRule(settings: Settings, rule: Rule): Settings {
  return { ...settings, rules: settings.rules.some(r => r.id === rule.id) ? settings.rules.map(r => r.id === rule.id ? rule : r) : [...settings.rules, rule] };
}
export function ruleText(rule: Rule): string {
  const bank = banks.find(b => b.id === rule.bankId);
  return `${bank ? bank.name + 'da ' : 'Istalgan qamrab olingan bankda '}${rule.currency} ${rule.direction === 'sell' ? 'sotish' : 'sotib olish'} kursi ${parseAmount(rule.target) ? number(rule.target.replace(',', '.')) : '…'} so‘m yoki undan ${rule.condition === 'gte' ? 'yuqori' : 'past'} bo‘lsa.`;
}
