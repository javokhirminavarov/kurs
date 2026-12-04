import { test, expect, type Page } from '@playwright/test';

const time = '2026-12-04T07:00:00Z';
async function fixtures(page: Page, admin = true) {
  const requests: { kind?: string; key?: string; body?: string }[] = [];
  let replies = [{ id: 1, body: '<img src=x onerror=alert(1)> Savol', from_admin: false, created_at: time }, { id: 2, body: 'Javob shu yerda', from_admin: true, created_at: time }];
  let firstSend = true;
  await page.route('https://telegram.org/**', r => r.abort());
  await page.route('https://tiles.openfreemap.org/**', r => r.abort());
  await page.route('**/api/**', async route => {
    const request = route.request(); const url = new URL(request.url()); const path = url.pathname.replace('/api', '');
    let value: unknown;
    if (path === '/auth/me') value = { user: { id: 'user1', first_name: 'Tester' }, is_admin: admin, csrf_token: 'ci', expires_at: new Date(Date.now() + 3600000).toISOString(), launch_digest: 'ci', delivery: { status: 'not_activated', messaging_permission: 'available', mode: 'disabled' } };
    else if (path === '/currencies') value = { currencies: [{ currency: 'USD' }] };
    else if (path === '/reference-rates') value = { rates: [] };
    else if (path === '/branches') value = { records: [] };
    else if (path === '/compare') value = { currency: 'USD', direction: url.searchParams.get('direction'), amount: url.searchParams.get('amount'), snapshot_id: 'ci', data_kind: 'public', calculated_at: time, offers: [], coverage: { excluded: [], eligible_banks: 0 }, freshness: { next_expiry: null } };
    else if (path === '/analytics/events') { requests.push(request.postDataJSON()); return route.fulfill({ status: 204 }); }
    else if (path === '/support/unread') value = { unread: 1 };
    else if (path.endsWith('/read') || path.endsWith('/resolve')) value = { ok: true };
    else if (path === '/support/messages' || path === '/admin/conversations/person/messages') {
      requests.push({ key: request.headers()['idempotency-key'], body: request.postDataJSON().body });
      if (firstSend) { firstSend = false; return route.fulfill({ status: 503, json: {} }); }
      replies = [...replies, { id: 3, body: request.postDataJSON().body, from_admin: admin, created_at: time }];
      value = { id: 3 };
    }
    else if (path === '/support/conversation' || path === '/admin/conversations/person') value = { messages: replies, next_before: null, conversation: { resolved: false } };
    else if (path === '/admin/conversations') value = { items: [{ user_id: 'person', first_name: 'Ali', preview: 'Savol', updated_at: time, unread: true, resolved: false }], next_offset: null };
    else if (path === '/admin/statistics') value = { tracking_started_at: time, new_users: 12, active_users: 20, returning_users: 8, meaningful_users: 9, current_optins: { daily: 13, conditional: 3 }, features: [{ kind: 'bank_open', actions: 12, users: 9 }], chart: Array.from({ length: Number(url.searchParams.get('days')) }, (_, i) => ({ day: `2026-11-${String(i+1).padStart(2, '0')}`, new_users: i%5, active_users: i%8 })), bot: [], deliveries: [] };
    else if (path === '/admin/campaigns') value = request.method() === 'GET' ? { items: [{ code: 'spring', name: 'Bahor', spend: '100', currency: 'USD', acquired: 10, activated: 5, activation_rate: .5, arrivals: { bot: 20, app: 12 }, lifetime_acquired: 20, cost_per_acquired: '5.00', bot_link: 'https://t.me/kursxabar_bot?start=c_spring', app_link: 'https://t.me/kursxabar_bot?startapp=c_spring' }], next_offset: null } : { code: 'new' };
    else return route.fulfill({ status: 404, json: {} });
    return route.fulfill({ json: value });
  });
  return requests;
}

for (const width of [320, 390, 1440]) test(`admin statistics and inbox layout ${width}`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: 900 });
  await fixtures(page); await page.goto('/');
  await expect(page.getByRole('button', { name: 'Admin', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.getByRole('button', { name: 'Admin', exact: true }).click();
  await expect(page.getByRole('tab')).toHaveCount(2);
  await expect(page.getByText('Faol Mini App foydalanuvchilari', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '30 kun', exact: true }).click();
  await expect(page.locator('.chart-day')).toHaveCount(30);
  await expect(page.locator('.campaign-table')).toContainText('50.0%');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath(`statistics-${width}.png`), fullPage: true });
  await page.getByRole('button', { name: 'Kampaniya yaratish', exact: true }).click();
  await page.getByLabel('Nomi', { exact: true }).fill('New campaign');
  await page.getByLabel('Noyob kod').fill('new');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByRole('tab', { name: 'Xabarlar' }).click();
  await page.getByRole('button', { name: /Ali/ }).click();
  await expect(page.locator('.support-message')).toHaveCount(2);
  await expect(page.locator('.support-message img')).toHaveCount(0);
  await page.getByLabel('Javob', { exact: true }).fill('Admin reply');
  await page.getByRole('button', { name: 'Yuborish', exact: true }).click();
  await expect(page.getByText('Yuborilmadi. Qayta urinib ko‘ring.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Yuborish', exact: true }).click();
  await expect(page.getByText('Xabar yuborildi.', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath(`inbox-${width}.png`), fullPage: true });
});

test('user support safely renders text, retries same key, and polling never records activity', async ({ page }, info) => {
  const requests = await fixtures(page, false); await page.goto('/');
  await expect(page.getByRole('button', { name: 'Admin', exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: /Adminga yozish.*o?qilmagan/ })).toBeVisible();
  await page.getByRole('button', { name: /Adminga yozish/ }).click();
  await expect(page.locator('.support-message')).toHaveCount(2);
  await expect(page.locator('.support-message img')).toHaveCount(0);
  await page.getByLabel('Xabaringiz').fill('Help please');
  await page.getByRole('button', { name: 'Yuborish', exact: true }).click();
  await expect(page.getByText('Yuborilmadi. Qayta urinib ko‘ring.', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Yuborish', exact: true }).click();
  await expect(page.getByText('Xabar yuborildi.', { exact: true })).toBeVisible();
  const submissions = requests.filter(r => r.body);
  expect(submissions).toHaveLength(2); expect(submissions[0].key).toBe(submissions[1].key);
  await page.screenshot({ path: info.outputPath('support.png'), fullPage: true });
  await page.getByRole('button', { name: 'Yopish', exact: true }).click();
  await page.evaluate(() => { window.dispatchEvent(new Event('focus')); window.dispatchEvent(new Event('pageshow')); });
  await expect(page.getByRole('button', { name: 'Adminga yozish' })).toBeVisible();
  expect(requests.filter(r => r.kind)).toHaveLength(0);
  await page.getByRole('button', { name: 'Xarita', exact: true }).click();
  await expect.poll(() => requests.filter(r => r.kind === 'map_open').length).toBe(1);
  await page.evaluate(() => window.dispatchEvent(new Event('focus')));
  expect(requests.filter(r => r.kind === 'map_open')).toHaveLength(1);
});
