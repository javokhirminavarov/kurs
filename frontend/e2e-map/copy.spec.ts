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

for (const width of [320, 390, 1280]) test(`compact signed-in settings preserve preferences at ${width}px`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: 900 });
  await page.route('https://telegram.org/**', route => route.abort());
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
  await expect(page.getByText('Sizga kerakli paytda', { exact: true })).toHaveCount(0);
  await expect(page.locator('.daily-preview, .feature-icon, .empty-bell')).toHaveCount(0);
  await expect(page.getByText('Hozircha shartlar yo‘q.', { exact: true })).toBeVisible();
  await expect(page.locator('.notification-panel').first()).toHaveCSS('padding', '16px');
  await expect(page.getByLabel('Xabar vaqti', { exact: true })).toHaveValue('18:37');
  await expect(page.getByText('Xabar yetkazish mavjud', { exact: false })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Ulanishni tekshirish' })).toHaveCount(0);
  await expect(page.getByText('Kurslar har kuni 09:00', { exact: false })).toHaveCount(1);
  await page.getByLabel('USD', { exact: true }).uncheck();
  await expect(page.getByText('Kamida bitta valyuta tanlang.', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Saqlash', exact: true })).toBeDisabled();
  await page.getByLabel('USD', { exact: true }).check();
  await page.getByLabel('EUR', { exact: true }).check();
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByText('Saqlandi', { exact: true })).toBeVisible();
  await expect(page.getByText('Saqlandi', { exact: true })).toHaveCount(0, { timeout: 5000 });
  expect(writes).toEqual([{ ...preferences, digest_currencies: ['USD', 'EUR'] }]);
  await page.screenshot({ path: info.outputPath(`compact-settings-${width}.png`) });
  await page.getByRole('button', { name: 'Shart qo‘shish' }).click();
  await expect(page.getByRole('dialog').getByLabel('Shart', { exact: true })).toContainText('Kamida');
  await expect(page.getByRole('dialog').getByLabel('Shart', { exact: true })).toContainText('Ko‘pi bilan');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});

for (const width of [320, 390, 1280]) test(`compact signed-out settings retain login guidance at ${width}px`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: 900 });
  await page.route('https://telegram.org/**', route => route.abort());
  await page.route('**/api/**', route => {
    const path = new URL(route.request().url()).pathname;
    const body = path === '/api/currencies' ? { currencies: [] } : path === '/api/reference-rates' ? { rates: [] } : null;
    return route.fulfill({ status: body ? 200 : 401, json: body || {} });
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Bildirishnomalar', exact: true }).click();
  await expect(page.getByText('Sozlamalarni saqlash uchun Telegram orqali kiring.')).toBeVisible();
  await expect(page.getByRole('switch', { name: 'Kunlik xulosa', exact: true })).toBeDisabled();
  await expect(page.getByRole('switch', { name: 'Kurs bo‘yicha bildirishnomalar', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Shart qo‘shish', exact: true })).toBeDisabled();
  await expect(page.getByText('Hozircha shartlar yo‘q.', { exact: true })).toBeVisible();
  await expect(page.locator('.daily-preview, .feature-icon, .empty-bell')).toHaveCount(0);
  await expect(page.getByText('Kurslar har kuni 09:00', { exact: false })).toHaveCount(1);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath(`compact-signed-out-${width}.png`) });
});
