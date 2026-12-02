import { describe, expect, it } from 'vitest';
import { compare, number, parseAmount, searchRows } from './demo';
import { defaults, readSettings, saveSettings, STORAGE_KEY, upsertRule, type Rule } from './settings';

describe('demo calculator', () => {
  it('uses highest bank buy when selling and lowest bank sell when buying', () => {
    const sell = compare('1000', 'USD', 'sell');
    expect(sell.rows[0].bank.id).toBe('kapital');
    expect(sell.rows[0].total?.toString()).toBe('12100000');
    expect(sell.rows[1].difference?.toString()).toBe('15000');
    const buy = compare('1000', 'USD', 'buy');
    expect(buy.rows[0].bank.id).toBe('ipak');
    expect(buy.rows[0].total?.toString()).toBe('12160000');
    expect(buy.rows[1].difference?.toString()).toBe('10000');
  });
  it('multiplies fractional inputs without floating point error and rounds half up', () => {
    expect(compare('100,25', 'USD', 'sell').rows[0].total?.toString()).toBe('1213025');
    expect(compare('0.1', 'RUB', 'sell').rows.find(r => r.bank.id === 'kapital')?.total?.toString()).toBe('12.05');
    expect(number('1234567.125')).toBe('1 234 567,13');
    expect(number('0.005')).toBe('0,01');
  });
  it.each(['', ' ', '0', '-1', 'NaN', 'Infinity', '1e3', '1 000', '1,000.25', '1.2.3', '1000000001', '1.1234567', '.25'])('rejects empty or invalid input %j', raw => {
    expect(parseAmount(raw)).toBeNull();
    expect(compare(raw, 'USD', 'sell').rows.every(r => r.total === null && r.difference === null)).toBe(true);
  });
  it('accepts both explicit decimal separators and the upper bound', () => {
    expect(parseAmount('100.25')?.toString()).toBe('100.25');
    expect(parseAmount('100,25')?.toString()).toBe('100.25');
    expect(parseAmount('1000000000')?.toString()).toBe('1000000000');
  });
  it('retains every tied winner and excludes missing currency quotes', () => {
    expect(compare('1000', 'EUR', 'sell').rows.filter(r => r.best)).toHaveLength(2);
    expect(compare('1000', 'EUR', 'buy').rows.filter(r => r.best)).toHaveLength(2);
    expect(compare('1000', 'USD', 'buy', 'tie').rows.filter(r => r.best)).toHaveLength(2);
    const rub = compare('1000', 'RUB', 'sell');
    expect(rub.coverage).toBe(6);
    expect(rub.missing[0].id).toBe('ofb');
    expect(rub.rows.some(r => r.bank.id === 'ofb')).toBe(false);
  });
  it('filters without redefining the best or differences', () => {
    const result = compare('1000', 'USD', 'sell');
    const visible = searchRows(result.rows, 'Ipak');
    expect(visible[0].best).toBe(false);
    expect(visible[0].difference?.toString()).toBe('15000');
    expect(result.bestRate?.toString()).toBe('12100');
  });
  it('does not leak rankings across unavailable prototype scenarios', () => {
    for (const scenario of ['stale', 'none', 'loading', 'error'] as const) {
      expect(compare('1000', 'USD', 'sell', scenario).rows).toEqual([]);
      expect(compare('1000', 'USD', 'sell', scenario).bestRate).toBeUndefined();
    }
    expect(compare('1000', 'USD', 'sell', 'limited').coverage).toBe(1);
  });
});
describe('local notification settings', () => {
  const rule: Rule = { id: 'one', currency: 'USD', direction: 'sell', bankId: 'any', target: '12100', condition: 'gte', recurring: false, paused: false };
  it('starts with independent switches off and saves a rule without enabling either', () => {
    const settings = upsertRule(defaults(), rule);
    expect(settings.daily).toBe(false); expect(settings.conditional).toBe(false);
    for (const daily of [true, false]) for (const conditional of [true, false]) {
      const value = { ...settings, daily, conditional };
      const memory = new Map(); const storage = { getItem: (key: string) => memory.get(key), setItem: (key: string, val: string) => memory.set(key, val) };
      expect(saveSettings(storage, value)).toBe(true);
      expect(readSettings(storage)).toEqual(value);
      expect(memory.has(STORAGE_KEY)).toBe(true);
    }
  });
  it('edits and pauses a saved rule without duplicates', () => {
    let settings = upsertRule(defaults(), rule);
    settings = upsertRule(settings, { ...rule, target: '12200', paused: true });
    expect(settings.rules).toHaveLength(1);
    expect(settings.rules[0].target).toBe('12200');
    expect(settings.rules[0].paused).toBe(true);
    settings = { ...settings, conditional: false };
    expect(settings.rules).toHaveLength(1);
    settings = { ...settings, rules: settings.rules.filter(r => r.id !== rule.id) };
    expect(settings.rules).toEqual([]);
  });
  it('recovers from corrupt or obsolete storage and reports write failure', () => {
    expect(readSettings({ getItem: () => '{broken' })).toEqual(defaults());
    expect(readSettings({ getItem: () => JSON.stringify({ ...defaults(), rules: [{ ...rule, target: '-1' }] }) })).toEqual(defaults());
    expect(saveSettings({ setItem: () => { throw Error('blocked'); } }, defaults())).toBe(false);
  });
});
