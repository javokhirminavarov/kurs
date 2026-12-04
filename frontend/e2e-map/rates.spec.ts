import { test, expect, type Page } from '@playwright/test';
import Decimal from 'decimal.js';

// Browser-only fixtures served by isolated CI. No production requests or writes.
async function fixtures(page: Page) {
  await page.route('https://telegram.org/**', route => route.abort());
  await page.route('https://tiles.openfreemap.org/**', route => route.abort());
  await page.addInitScript(() => {
    const callbacks = new Set<() => void>();
    Object.assign(window, { Telegram: { WebApp: { ready() {}, BackButton: {
      show() {}, hide() {}, onClick(fn: () => void) { callbacks.add(fn); }, offClick(fn: () => void) { callbacks.delete(fn); },
    } } }, testBack: () => callbacks.forEach(fn => fn()) });
    document.addEventListener('DOMContentLoaded', () => {
      document.documentElement.style.setProperty('--tg-safe-area-inset-bottom', '24px');
      document.documentElement.style.setProperty('--tg-content-safe-area-inset-bottom', '8px');
    });
  });
  await page.route('**/api/**', async route => {
    const url = new URL(route.request().url());
    if (url.pathname === '/api/compare') {
      const currency = url.searchParams.get('currency')!;
      const amount = url.searchParams.get('amount')!;
      const direction = url.searchParams.get('direction')!;
      const isBuy = direction === 'Sotib olaman';
      const values = currency === 'EUR' ? (isBuy ? ['14000', '14100', '14000'] : ['13900', '13800', '13900']) : (isBuy ? ['12200.25', '12100.25', '12100.25'] : ['12000.125', '12000.125', '11900']);
      const ids = isBuy ? ['a', 'c', 'd'] : ['a', 'b', 'c'];
      const best = currency === 'EUR' ? (isBuy ? '14000' : '13900') : (isBuy ? '12100.25' : '12000.125');
      const now = new Date().toISOString();
      const offers = ids.map((id, i) => {
        const rate = values[i];
        const total = new Decimal(rate).mul(amount);
        return { bank_id: id, bank_name: `Bank ${id.toUpperCase()}`, source_id: id, rate,
          display_total_uzs: total.toFixed(2, Decimal.ROUND_HALF_UP), total_uzs: total.toFixed(),
          display_difference_uzs: total.minus(new Decimal(best).mul(amount)).abs().toFixed(2),
          change: { status: 'available', reason: null, delta_uzs: i === 1 ? '0' : isBuy ? '-0.125' : '25', baseline_date: '2026-12-03', baseline_rate: new Decimal(rate).minus(i === 1 ? '0' : isBuy ? '-0.125' : '25').toFixed() },
          is_best: new Decimal(rate).eq(best), checked_at: now, expires_at: '2099-12-04T04:00:00Z', source_url: 'https://example.invalid/rates' };
      }).sort((a, b) => new Decimal(a.rate).cmp(b.rate) * (isBuy ? 1 : -1) || a.bank_id.localeCompare(b.bank_id));
      const missing = isBuy ? 'b' : 'd';
      if (amount === '2') await new Promise(resolve => setTimeout(resolve, 700));
      return route.fulfill({ json: { snapshot_id: 'consistent-snapshot', snapshot_created_at: now, calculated_at: now,
        currency, direction, amount, data_kind: 'public', freshness: { next_expiry: null }, offers,
        coverage: { eligible_banks: 3, covered_sources: 6, excluded: [
          { bank_id: missing, bank_name: `Bank ${missing.toUpperCase()}`, source_id: missing, reasons: ['side_unavailable'] },
          { bank_id: 'e', bank_name: 'Bank E stale', source_id: 'e', reasons: ['expired'], retained_rate: isBuy ? '100' : '99000' },
          { bank_id: 'f', bank_name: 'Bank F ineligible', source_id: 'f', reasons: ['product_not_comparable'], retained_rate: isBuy ? '101' : '98000' },
        ] } } });
    }
    const body = url.pathname === '/api/currencies' ? { currencies: [{ currency: 'USD' }, { currency: 'EUR' }] }
      : url.pathname === '/api/reference-rates' ? { rates: [{ currency: 'USD', reference: '12300', source_time: '04.12.2026', retrieved_at: new Date().toISOString() }] }
      : url.pathname === '/api/branches' ? { records: [{ id: 'branch-a', bank_id: 'a', bank_name: 'Bank A', name: 'Test office', address: 'CI only', city_id: 'Toshkent', published_coordinates: { latitude: null, longitude: null }, fx_service_evidence: { published: true }, phone: null, ordinary_weekly_hours: null, provenance: { source_url: 'https://example.invalid/branches', retrieved_at: new Date().toISOString() } }] } : null;
    return route.fulfill({ status: body ? 200 : 401, json: body || {} });
  });
}
const rowNames = (page: Page) => page.locator('.unit-bank-row .bank-identity strong').allTextContents();

for (const width of [320, 390, 1280]) test(`compact rates header and rows at ${width}px`, async ({ page }, info) => {
  await page.setViewportSize({ width, height: 900 });
  await fixtures(page); await page.goto('/');
  await expect(page.locator('.unit-bank-row')).toHaveCount(6);
  const header = page.locator('.connected-header');
  const currency = header.getByLabel('Kurslar valyutasi');
  await expect(currency).toBeVisible();
  await expect(header).not.toContainText('Kunlik bank kurslari');
  await expect(header.locator('.wordmark')).toHaveText('');
  await expect(header.locator('.app-logo')).toHaveJSProperty('complete', true);
  expect(await header.locator('.app-logo').evaluate((image: HTMLImageElement) => image.naturalWidth)).toBeGreaterThan(0);
  expect((await header.boundingBox())?.height).toBe(60);
  await expect(page.getByText('Har bir so‘m hisobda.', { exact: true })).toHaveCount(0);
  await expect(page.locator('.rates-content')).not.toContainText('Eng qulay');
  await expect(page.locator('.rates-toolbar')).toHaveCount(0);
  const firstRow = page.locator('.unit-bank-row').first();
  expect((await firstRow.boundingBox())?.height).toBe(64);
  await expect(firstRow.locator('.movement-up')).toHaveCSS('color', 'rgb(4, 120, 87)');
  await expect(firstRow.locator('.movement-down')).toHaveCSS('color', 'rgb(180, 35, 24)');
  await currency.selectOption('EUR');
  await expect(page.locator('.rates-meta')).toContainText('1 EUR uchun · UZS');
  await expect(firstRow).toContainText('13 900');
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath(`compact-rates-${width}.png`) });
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  await expect(page.getByRole('dialog', { name: 'Hisoblash' }).getByLabel('Valyuta', { exact: true })).toHaveValue('EUR');
  await page.getByRole('dialog').getByRole('button', { name: 'Yopish', exact: true }).click();
  await page.getByRole('button', { name: 'Bildirishnomalar', exact: true }).click();
  await expect(currency).toHaveCount(0);
  await header.getByRole('link', { name: 'Kurs — bosh sahifa' }).click();
  await expect(currency).toHaveValue('EUR');
});

test('both sorts, ties, missing sides, stale exclusions, search and saved sort', async ({ page }) => {
  await fixtures(page); await page.goto('/');
  await expect(page.locator('.unit-bank-row')).toHaveCount(6);
  await expect(page.getByRole('button', { name: 'Bank oladi', exact: true })).toHaveAttribute('aria-pressed', 'true');
  expect(await rowNames(page)).toEqual(['Bank A', 'Bank B', 'Bank C', 'Bank E stale', 'Bank F ineligible', 'Bank D']);
  await expect(page.locator('.best-rate')).toHaveCount(4);
  await expect(page.locator('.unit-bank-row').filter({ hasText: 'Bank D' }).locator('.unit-rate strong').first()).toHaveText('—');
  await expect(page.locator('.unit-bank-row').filter({ hasText: 'Bank E' }).locator('.best-rate')).toHaveCount(0);
  await expect(page.locator('.unit-bank-row').filter({ hasText: 'Bank F' }).locator('.best-rate')).toHaveCount(0);
  await expect(page.locator('.best-summary')).toHaveCount(0);
  await page.getByRole('button', { name: 'Bank sotadi', exact: true }).click();
  expect(await rowNames(page)).toEqual(['Bank C', 'Bank D', 'Bank A', 'Bank E stale', 'Bank F ineligible', 'Bank B']);
  await expect(page.locator('.best-rate')).toHaveCount(4);
  await page.getByLabel('Bankni qidirish').fill('Bank A');
  await expect(page.locator('.unit-bank-row')).toHaveCount(1);
  await expect(page.locator('.best-rate')).toHaveCount(1);
  await page.reload();
  await expect(page.getByRole('button', { name: 'Bank sotadi', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('Kurslar valyutasi').selectOption('EUR');
  await expect(page.locator('.unit-bank-row').first()).toContainText('14 000');
  await expect(page.locator('.reference-section')).toContainText('12 300');
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'Hisoblash' });
  await expect(sheet.getByLabel('Valyuta', { exact: true })).toHaveValue('EUR');
  await expect(sheet.getByRole('button', { name: 'Sotib olaman', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(sheet.locator('.best-total')).toHaveText('14 000 000 so‘m');
});

test('calculator uses the selected snapshot, exact totals, persisted inputs and Telegram sheet stack', async ({ page }, info) => {
  const requests: URL[] = [];
  page.on('request', request => { if (request.url().includes('/api/compare')) requests.push(new URL(request.url())); });
  await fixtures(page); await page.goto('/');
  await page.getByRole('button', { name: 'Bank sotadi', exact: true }).click();
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'Hisoblash' });
  await expect(sheet.getByRole('button', { name: 'Sotib olaman', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('100.25');
  await expect(sheet.locator('.best-total')).toHaveText('1 213 050,06 so‘m');
  await expect(sheet.locator('.winner-banks .bank-identity')).toHaveCount(2);
  await sheet.getByRole('button', { name: /Bank C/ }).click();
  await expect(page.getByRole('dialog', { name: 'Bank haqida' })).toBeVisible();
  await page.evaluate(() => (window as unknown as { testBack: () => void }).testBack());
  await expect(page.getByRole('dialog', { name: 'Bank haqida' })).toHaveCount(0);
  await expect(sheet).toBeVisible();
  await page.evaluate(() => (window as unknown as { testBack: () => void }).testBack());
  await expect(sheet).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Hisoblash', exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  await expect(sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true })).toHaveValue('100.25');
  await sheet.getByRole('button', { name: 'Sotaman', exact: true }).click();
  await expect(sheet.locator('.best-total')).toHaveText('1 203 012,53 so‘m');
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('2');
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('3');
  await expect(sheet.locator('.best-total')).toHaveText('36 000,38 so‘m');
  await page.waitForTimeout(800);
  await expect(sheet.locator('.best-total')).toHaveText('36 000,38 so‘m');
  await sheet.getByLabel('Valyuta', { exact: true }).selectOption('EUR');
  await expect(sheet.locator('.best-total')).toHaveText('41 700 so‘m');
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('0');
  await expect(sheet.locator('.best-total')).toHaveCount(0);
  await expect(sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true })).toHaveAttribute('aria-invalid', 'true');
  expect(requests.filter(u => u.searchParams.get('amount') !== '1').every(u => u.searchParams.get('snapshot_id') === 'consistent-snapshot')).toBe(true);
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('100.25');
  await sheet.getByRole('button', { name: /Bank A/ }).click();
  await page.getByRole('dialog', { name: 'Bank haqida' }).getByRole('button', { name: 'Filiallarni ko‘rish' }).click();
  if (info.project.name === 'mobile') await page.getByRole('button', { name: /Ro‘yxat ·/ }).click();
  await page.locator('.branch-row').click();
  await expect(page.getByRole('dialog')).toContainText('1 EUR = 13 900 so‘m');
  await page.keyboard.press('Escape');
  await page.getByRole('button', { name: 'Kurslar', exact: true }).click();
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  await expect(sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true })).toHaveValue('100.25');
  await expect(sheet.getByLabel('Valyuta', { exact: true })).toHaveValue('EUR');
});

for (const width of [320, 360, 390]) test(`rates and sheet fit ${width}px with safe areas and reduced keyboard viewport`, async ({ page }, info) => {
  test.skip(info.project.name === 'desktop', 'Explicit mobile widths covered once');
  await page.setViewportSize({ width, height: 844 });
  await fixtures(page); await page.goto('/');
  await expect(page.locator('.unit-bank-row')).toHaveCount(6);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  for (const row of await page.locator('.unit-bank-row').all()) {
    expect(await row.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
    const tops = await row.locator('.unit-rate strong').evaluateAll(els => els.map(el => el.getBoundingClientRect().top));
    expect(Math.abs(tops[0] - tops[1])).toBeLessThanOrEqual(1);
  }
  await page.locator('.unit-bank-row').last().scrollIntoViewIfNeeded();
  const action = (await page.locator('.calculate-action').boundingBox())!;
  const nav = (await page.locator('.main-nav').boundingBox())!;
  expect(nav.height).toBeGreaterThanOrEqual(102);
  expect(action.y + action.height).toBeLessThanOrEqual(nav.y);
  await page.evaluate(() => window.scrollTo(0, document.body.scrollHeight));
  const last = (await page.locator('.unit-bank-row').last().boundingBox())!;
  expect(last.y + last.height).toBeLessThan(action.y);
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: info.outputPath(`rates-${width}.png`) });
  await page.locator('.unit-bank-row').first().click();
  const details = page.getByRole('dialog', { name: 'Bank haqida' });
  await expect(details.locator('.change-details')).toHaveCount(2);
  expect(await details.evaluate(el => el.scrollWidth <= el.clientWidth)).toBe(true);
  await page.screenshot({ path: info.outputPath(`change-details-${width}.png`) });
  await details.getByRole('button', { name: 'Yopish', exact: true }).click();
  await page.getByRole('button', { name: 'Hisoblash', exact: true }).click();
  const sheet = page.getByRole('dialog', { name: 'Hisoblash' });
  await expect(sheet.locator('.best-total')).toContainText('12 000 125');
  await page.screenshot({ path: info.outputPath(`calculator-${width}.png`) });
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).focus();
  await page.setViewportSize({ width, height: 400 });
  await sheet.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('100.25');
  await expect(sheet.locator('.best-total')).toContainText('1 203 012,53');
  await sheet.locator('.bank-row').last().scrollIntoViewIfNeeded();
  expect(await sheet.evaluate(el => el.scrollTop > 0 && el.scrollWidth <= el.clientWidth)).toBe(true);
  const close = sheet.getByRole('button', { name: 'Yopish', exact: true });
  await expect(close).toBeInViewport();
  await page.screenshot({ path: info.outputPath(`keyboard-${width}.png`) });
  await close.click();
  await expect(sheet).toHaveCount(0);
});

test('currency changes and failed second side cannot display a mixed or previous table', async ({ page }) => {
  await fixtures(page); await page.goto('/');
  await expect(page.locator('.unit-bank-row')).toHaveCount(6);
  await page.route('**/api/compare?**', async route => {
    const url = new URL(route.request().url());
    if (url.searchParams.get('currency') === 'EUR' && url.searchParams.get('direction') === 'Sotib olaman') return route.fulfill({ status: 503, json: {} });
    return route.fallback();
  });
  await page.getByLabel('Kurslar valyutasi').selectOption('EUR');
  await expect(page.locator('.unit-bank-row')).toHaveCount(0);
  await expect(page.getByText('Serverdan ma’lumot olinmadi.', { exact: false })).toBeVisible();
  await page.getByLabel('Kurslar valyutasi').selectOption('USD');
  await expect(page.locator('.unit-bank-row')).toHaveCount(6);
});


test('independent movements, zero, unavailable history and dated bank details', async ({ page }) => {
  await fixtures(page); await page.goto('/');
  await expect(page.getByText('O‘zgarishlar kechagi kursga nisbatan', { exact: true })).toHaveCount(1);
  const a = page.locator('.unit-bank-row').filter({ hasText: 'Bank A' });
  await expect(a.locator('.movement-up')).toHaveText('+25');
  await expect(a.locator('.movement-down')).toHaveText('−0,125');
  await expect(page.locator('.movement-zero').first()).toHaveText('0');
  await expect(page.locator('.movement-zero svg')).toHaveCount(0);
  const missing = page.locator('.unit-bank-row').filter({ hasText: 'Bank D' }).locator('.movement-unavailable');
  await expect(missing).toHaveText('—');
  await expect(missing.locator('svg')).toHaveCount(0);
  await a.click();
  const detail = page.getByRole('dialog', { name: 'Bank haqida' });
  await expect(detail.locator('.change-details')).toHaveCount(2);
  await expect(detail.locator('.change-details').first()).toContainText('03.12.2026');
  await expect(detail.locator('.change-details').first()).toContainText('11 975,125 UZS');
  await expect(detail.locator('.change-details').last()).toContainText('12 200,375 UZS');
});
