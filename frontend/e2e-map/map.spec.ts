import { test, expect } from '@playwright/test';

const one = { id: 'synthetic-branch-a', bank_id: 'synthetic-a', bank_name: 'Synthetic bank A', name: 'Synthetic office', address: 'Synthetic address', city_id: 'Toshkent', published_coordinates: { latitude: 41.31, longitude: 69.28 }, fx_service_evidence: { published: true }, phone: '+998711234567', ordinary_weekly_hours: null, provenance: { source_url: 'https://example.invalid/branches', retrieved_at: '2026-12-03T12:00:00Z' } };
test.beforeEach(async ({ page }) => {
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url());
    const body = url.pathname === '/api/branches' ? { records: [one, { ...one, id: 'synthetic-b', bank_id: 'synthetic-b', bank_name: 'Synthetic bank B', city_id: 'Buxoro', published_coordinates: { latitude: null, longitude: null } }] } : url.pathname === '/api/currencies' ? { currencies: [] } : url.pathname === '/api/reference-rates' ? { rates: [] } : null;
    return route.fulfill({ status: body ? 200 : 401, json: body || { detail: 'Unauthenticated or unavailable' } });
  });
});
test('tile failure and location denial retain manual filters, details and list access', async ({ page }, info) => {
  await page.route('https://tiles.openfreemap.org/**', route => route.abort());
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'geolocation', { value: { getCurrentPosition: (_ok: unknown, denied: (e: unknown) => void) => denied({ code: 1 }) } });
  });
  await page.goto('/');
  await page.getByRole('button', { name: 'Xarita', exact: true }).click();
  await page.getByRole('button', { name: 'Yaqinimda', exact: true }).click();
  await expect(page.getByText('Joylashuv olinmadi.', { exact: false })).toBeVisible();
  await expect(page.getByLabel('Shahar', { exact: true })).toHaveValue('Toshkent');
  await expect(page.getByText('Xarita yuklanmadi.', { exact: false })).toBeVisible();
  if (info.project.name === 'mobile') await page.getByRole('button', { name: /Ro‘yxat ·/ }).click();
  await page.getByRole('button', { name: /Synthetic bank A Synthetic office/ }).click();
  const link = page.getByRole('link', { name: 'Yo‘lni ko‘rish' });
  await expect(link).toHaveAttribute('href', /destination=41.31%2C69.28/);
  await expect(page.getByRole('link', { name: 'Qo‘ng‘iroq qilish' })).toHaveAttribute('href','tel:+998711234567');
  await page.keyboard.press('Escape');
  await page.getByLabel('Shahar', { exact: true }).selectOption('Buxoro');
  await expect(page.getByText('Xaritadagi joylashuv mavjud emas')).toBeVisible();
  await page.getByLabel('Bank', { exact: true }).selectOption('synthetic-a');
  await expect(page.getByText('Bu filtrda filial topilmadi')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
test('a real MapLibre marker opens the same branch sheet as its row', async ({ page }, info) => {
  await page.route('https://tiles.openfreemap.org/**', route => route.fulfill({ json: { version: 8, sources: {}, layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#edf3f1' } }] } }));
  await page.goto('/');
  await page.getByRole('button', { name: 'Xarita', exact: true }).click();
  await expect(page.getByText('Xarita yuklanmoqda…').first()).not.toBeVisible();
  const canvas = page.locator('.maplibregl-canvas');
  const bounds = await canvas.boundingBox();
  await canvas.click({ position: { x: bounds!.width / 2, y: bounds!.height / 2 } });
  await expect(page.getByRole('dialog')).toContainText('Synthetic office');
  await page.keyboard.press('Escape');
  if (info.project.name === 'mobile') await page.getByRole('button', { name: /Ro‘yxat ·/ }).click();
  await page.getByRole('button', { name: /Synthetic bank A Synthetic office/ }).click();
  await expect(page.getByRole('dialog')).toContainText('Synthetic office');
});
