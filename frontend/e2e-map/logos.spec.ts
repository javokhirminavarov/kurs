import { test, expect, type Page } from '@playwright/test';
import logos from '../src/data/bankLogos.json' with { type: 'json' };

// Isolated browser fixtures only. No production host, credentials or writes.
const banks = Object.entries(logos).map(([id, logo]) => ({ id, ...logo }));
const branch = { id: 'logo-test-office', bank_id: 'cbu-22', bank_name: logos['cbu-22'].name, name: 'Uzun nomli sinov ayirboshlash shoxobchasi', address: 'Faqat CI uchun sintetik manzil', city_id: 'Toshkent', published_coordinates: { latitude: null, longitude: null }, fx_service_evidence: { published: true }, phone: null, ordinary_weekly_hours: null, provenance: { source_url: 'https://example.invalid/branches', retrieved_at: '2026-12-04T04:00:00Z' } };
const rule = { id: 'logo-test-rule', currency: 'USD', direction: 'Sotaman', bank_id: 'cbu-22', operator: 'gte', target: '12100', recurring: false, paused: false };

async function fixtures(page: Page) {
  await page.route('https://tiles.openfreemap.org/**', route => route.abort());
  await page.route('**/api/**', route => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/analytics/events') {
      expect(route.request().method()).toBe('POST');
      expect(['bank_open', 'map_open', 'interaction']).toContain(route.request().postDataJSON().kind);
      return route.fulfill({ status: 204 });
    }
    if (url.pathname === '/api/analytics/calculation') return route.fulfill({ status: 503, json: {} });
    expect(route.request().method()).toBe('GET');
    const offer = (bank: typeof banks[number]) => ({ bank_id: bank.id, bank_name: bank.name, source_id: bank.id, rate: '12100', display_total_uzs: '12100000', display_difference_uzs: '0', is_best: true, checked_at: '2026-12-04T04:00:00Z', expires_at: '2099-12-04T04:00:00Z', source_time: '04.12.2026', source_url: 'https://example.invalid/rates', conditions: null });
    const body = url.pathname === '/api/compare' ? { snapshot_id: 'logo-snapshot', snapshot_created_at: new Date().toISOString(), data_kind: 'public', currency: url.searchParams.get('currency'), direction: url.searchParams.get('direction'), amount: url.searchParams.get('amount'), offers: banks.slice(0, 2).map(offer), calculated_at: new Date().toISOString(), freshness: { next_expiry: null }, coverage: { eligible_banks: 2, covered_sources: 29, excluded: banks.slice(2).map(bank => ({ bank_id: bank.id, bank_name: bank.name, source_id: bank.id, reasons: ['collection_failed'] })) } }
      : url.pathname === '/api/currencies' ? { currencies: [{ currency: 'USD' }, { currency: 'EUR' }] }
      : url.pathname === '/api/reference-rates' ? { rates: [] }
      : url.pathname === '/api/branches' ? { records: [branch] }
      : url.pathname === '/api/auth/me' ? { user: { id: 'isolated-logo-test', first_name: 'Test' }, expires_at: new Date(Date.now() + 3600000).toISOString(), delivery: { status: 'not_activated', mode: 'disabled', messaging_permission: 'unverified' } }
      : url.pathname === '/api/notifications/preferences' ? { daily_enabled: false, conditional_enabled: false, digest_currencies: ['USD'], delivery_time: '09:00', timezone: 'Asia/Tashkent' }
      : url.pathname === '/api/notifications/rules' ? [rule]
      : url.pathname === '/api/notifications/options' ? { currencies: ['USD', 'EUR'], banks: banks.map(bank => ({ id: bank.id, name: bank.name, currencies: ['USD'] })) } : null;
    return route.fulfill({ status: body ? 200 : 404, json: body || {} });
  });
}

async function fits(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  for (const box of await page.locator('.bank-logo:visible').all()) {
    const bounds = await box.boundingBox();
    expect([32, 40]).toContain(bounds!.width);
    expect(bounds!.height).toBe(bounds!.width);
  }
}

for (const width of [320, 360, 390, 1440]) {
  test(`official logos, long names and complete amounts at ${width}px`, async ({ page }, info) => {
    test.skip(info.project.name === 'desktop', 'Widths are explicitly covered once.');
    await page.setViewportSize({ width, height: width === 1440 ? 1000 : 844 });
    await fixtures(page);
    await page.goto('/');
    await expect(page.locator('.bank-row')).toHaveCount(29);
    await expect(page.locator('.bank-row .bank-logo img')).toHaveCount(28);
    await expect.poll(() => page.locator('.bank-row .bank-logo img').evaluateAll(images => images.every(image => (image as HTMLImageElement).complete && (image as HTMLImageElement).naturalWidth > 0))).toBe(true);
    await expect(page.locator('.best-rate')).toHaveCount(4);
    await expect(page.locator('.unit-rate').first()).toContainText('12 100');
    await expect(page.getByRole('img', { name: /bank/i })).toHaveCount(0);
    await fits(page);
    if (width === 390 || width === 1440) await page.screenshot({ path: info.outputPath(`rates-${width}.png`) });
    await page.getByRole('button', { name: /O‘zbekiston Milliy banki/ }).click();
    await expect(page.locator('dialog .bank-logo img')).toHaveAttribute('width', '40');
    await fits(page);
    if (width === 390) await page.screenshot({ path: info.outputPath('bank-sheet-390.png') });
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Xarita', exact: true }).click();
    if (width < 701) await page.getByRole('button', { name: /Ro‘yxat ·/ }).click();
    await expect(page.locator('.branch-row .bank-logo img')).toHaveCount(1);
    await expect(page.getByLabel('Bank', { exact: true })).toHaveJSProperty('tagName', 'SELECT');
    await fits(page);
    if (width === 390) await page.screenshot({ path: info.outputPath('branches-390.png') });
    await page.locator('.branch-row').click();
    await expect(page.locator('dialog .bank-logo img')).toHaveAttribute('width', '40');
    await fits(page);
    if (width === 390) await page.screenshot({ path: info.outputPath('branch-sheet-390.png') });
    await page.keyboard.press('Escape');
    await page.getByRole('button', { name: 'Bildirishnomalar', exact: true }).click();
    await expect(page.locator('.rule-card .bank-logo img')).toHaveCount(1);
    await page.getByRole('button', { name: 'Tahrirlash', exact: true }).click();
    await expect(page.locator('dialog .rule-preview .bank-logo img')).toHaveCount(1);
    await fits(page);
    if (width === 390) await page.screenshot({ path: info.outputPath('rule-preview-390.png') });
  });
}

test('failed logo retains initials, bank name and row navigation', async ({ page }) => {
  await fixtures(page);
  await page.route('**/bank-logos/cbu-22.png', route => route.abort());
  await page.goto('/');
  const row = page.getByRole('button', { name: /O‘zbekiston Milliy banki/ });
  await expect(row.locator('.bank-logo-initials')).toHaveText(logos['cbu-22'].initials);
  await expect(row.locator('.bank-logo img')).toHaveCount(0);
  await row.click();
  await expect(page.getByRole('dialog')).toContainText(logos['cbu-22'].name);
  await expect(page.locator('dialog .bank-logo-initials')).toBeVisible();
});
