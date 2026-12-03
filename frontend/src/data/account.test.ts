import { describe, expect, it, vi, afterEach } from 'vitest';
import { accountRequest, ruleInput, telegramEntry, botEntry, deliveryText, validTarget, type Session } from './account';
afterEach(() => vi.unstubAllGlobals());
describe('account boundary', () => {
  it('keeps operational status separate from preferences and validates bot entry', () => {
    expect(deliveryText({ status: 'available', messaging_permission: 'available', mode: 'disabled' })).toContain('yuborilmaydi');
    expect(deliveryText({ status: 'available', messaging_permission: 'available', mode: 'dry_run' })).toContain('yuborilmaydi');
    expect(deliveryText({ status: 'available', messaging_permission: 'available', mode: 'live' })).toBe('');
    expect(deliveryText({ status: 'setup_required', messaging_permission: 'unverified', mode: 'live' })).toContain('Start');
    expect(botEntry('https://t.me/kurs_test_bot?start=notifications')).toBeTruthy();
    for (const value of ['javascript:alert(1)', 'https://t.me@evil.test/bot?start=notifications','https://t.me/kurs_test_bot?startapp']) expect(botEntry(value)).toBeNull();
  });
  it('uses same-origin cookies and explicit session/account protection without storage', async () => {
    const fetch = vi.fn().mockResolvedValue({ ok: true, status: 204 }); vi.stubGlobal('fetch', fetch);
    await accountRequest('/auth/logout', { user: { id: 'verified' }, csrf_token: 'csrf' } as Session, 'POST');
    expect(fetch.mock.calls[0][1]).toMatchObject({ credentials: 'same-origin', cache: 'no-store', headers: { 'X-Kurs-User': 'verified', 'X-CSRF-Token': 'csrf' } });
  });
  it('retains status and never reports failed saves as success', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({ detail: 'expired' }) }));
    await expect(accountRequest('/notifications/preferences')).rejects.toMatchObject({ status: 401 });
  });
  it('validates exact decimal syntax and excludes read-only fields', () => {
    for (const v of ['1e3', '0', '-1', '1.0000000000000000001', 'NaN']) expect(validTarget(v)).toBe(false);
    expect(validTarget('99999999999999999999.123456789012345678')).toBe(true);
    expect(ruleInput({ currency: 'USD', direction: 'Sotaman', bank_id: null, operator: 'gte', target: '1', recurring: false, paused: true, id: 'bad', user_id: 'bad' } as never)).not.toHaveProperty('user_id');
  });
  it('offers only valid configured Mini App entry URLs', () => {
    for (const v of [undefined, '', 'https://t.me/botname', 'javascript:alert(1)', 'https://evil.test/botname?startapp', 'https://t.me@evil.test/botname?startapp']) expect(telegramEntry(v)).toBeNull();
    expect(telegramEntry('https://t.me/examplebot?startapp')).toBeTruthy();
    expect(telegramEntry('https://t.me/examplebot/kurs')).toBeTruthy();
  });
});
