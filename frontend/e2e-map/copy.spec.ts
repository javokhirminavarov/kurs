import { test, expect } from '@playwright/test';

test('rates keep source details in the sheet and retain stale labels', async ({ page }) => {
  const checked = '2026-12-02T04:04:00Z';
  const now = new Date().toISOString();
  const offer = { bank_id: 'a', bank_name: 'Synthetic bank A', source_id: 'a', rate: '12100', display_total_uzs: '12100000', display_difference_uzs: '0', is_best: true, checked_at: checked, expires_at: '2099-12-03T04:00:00Z', source_time: '02.12.2026', source_url: 'https://example.invalid/rates', conditions: 'Faqat Toshkent filiallarida.' };
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url());
    const path = url.pathname;
    const body = path === '/api/compare' ? { snapshot_id: 'copy-snapshot', snapshot_created_at: checked, data_kind: 'public', currency: 'USD', direction: url.searchParams.get('direction'), amount: url.searchParams.get('amount'), offers: [offer], calculated_at: now, freshness: { next_expiry: null }, coverage: { eligible_banks: 1, covered_sources: 2, excluded: [{ bank_id: 'b', source_id: 'b', bank_name: 'Synthetic bank B', reasons: ['collection_failed', 'expired'], source: offer }] }, source_health: { failed_sources: ['b'] } } : path === '/api/currencies' ? { currencies: [{ currency: 'USD' }] } : path === '/api/reference-rates' ? { rates: [] } : null;
    return route.fulfill({ status: body ? 200 : 401, json: body || {} });
  });
  await page.goto('/');
  await expect(page.getByText('Tekshirildi:', { exact: false })).toBeVisible();
  await expect(page.getByText('Tekshirildi:', { exact: false })).not.toContainText('bugun');
  await expect(page.getByText('Ayrim manbalarni', { exact: false })).toHaveCount(0);
  await expect(page.getByText('Faqat Toshkent filiallarida.')).toHaveCount(0);
  await page.getByRole('button', { name: /Synthetic bank A/ }).click();
  await expect(page.getByRole('dialog')).toContainText('Faqat Toshkent filiallarida.');
  await expect(page.getByRole('dialog')).toContainText('1 bank taqqoslandi · 2 manba.');
  await page.keyboard.press('Escape');
  await expect(page.getByText('Eskirgan · reytingga kiritilmaydi')).toBeVisible();
  await page.getByRole('button', { name: /Synthetic bank B/ }).click();
  await expect(page.getByRole('dialog')).toContainText('Manbadan yangi kurs olinmadi.');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

test('healthy settings are quiet, keep saved time, and confirm a save briefly', async ({ page }) => {
  const preferences = { daily_enabled: true, conditional_enabled: false, digest_currencies: ['USD'], delivery_time: '18:37', timezone: 'Asia/Tashkent' };
  const writes: unknown[] = [];
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname;
    if (route.request().method() === 'PUT') {
      const body = route.request().postDataJSON(); writes.push(body);
      return route.fulfill({ json: body });
    }
    const body = path === '/api/auth/me' ? { user: { id: 'isolated-copy-test', first_name: 'Test' }, expires_at: new Date(Date.now() + 3600000).toISOString(), delivery: { status: 'available', mode: 'live', messaging_permission: 'available' } }
      : path === '/api/notifications/preferences' ? preferences : path === '/api/notifications/rules' ? [] : path === '/api/notifications/options' ? { currencies: ['USD', 'EUR'], banks: [] }
      : path === '/api/currencies' ? { currencies: [] } : path === '/api/reference-rates' ? { rates: [] } : null;
    return route.fulfill({ status: body ? 200 : 404, json: body || {} });
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Bildirishnomalar', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Kunlik xulosa' })).toBeVisible();
  await expect(page.getByLabel('Xabar vaqti', { exact: true })).toHaveValue('18:37');
  await expect(page.getByText('Xabar yetkazish mavjud', { exact: false })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Ulanishni tekshirish' })).toHaveCount(0);
  await expect(page.getByText('Kurslar har kuni 09:00', { exact: false })).toHaveCount(1);
  await page.getByLabel('EUR', { exact: true }).check();
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByText('Saqlandi', { exact: true })).toBeVisible();
  await expect(page.getByText('Saqlandi', { exact: true })).toHaveCount(0, { timeout: 5000 });
  expect(writes).toEqual([{ ...preferences, digest_currencies: ['USD', 'EUR'] }]);
  await page.getByRole('button', { name: 'Shart qo‘shish' }).click();
  await expect(page.getByRole('dialog').getByLabel('Shart', { exact: true })).toContainText('Kamida');
  await expect(page.getByRole('dialog').getByLabel('Shart', { exact: true })).toContainText('Ko‘pi bilan');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
