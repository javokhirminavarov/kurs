import { expect, test, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
const connected = 'http://127.0.0.1:5174';
const synthetic = 'http://127.0.0.1:5175';
const nav = (page: Page, name: string) => page.getByRole('navigation').getByRole('button', { name, exact: true });
const sleep = (ms: number) => new Promise(resolve => setTimeout(resolve, ms));
async function shot(page: Page, name: string, project: string) {
  if (!name.includes('detail')) await page.evaluate(() => window.scrollTo(0, 0));
  await page.mouse.move(0, 0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  mkdirSync('review/connected', { recursive: true });
  await page.screenshot({ path: `review/connected/${project}-${name}.png`, fullPage: !project.startsWith('mobile') && !name.includes('detail'), animations: 'disabled' });
  if (project.startsWith('mobile') && !name.includes('detail')) await page.screenshot({ path: `review/connected/${project}-${name}-full.png`, fullPage: true, animations: 'disabled', style: '.main-nav { visibility:hidden !important }' });
}

test('actual FastAPI/PostgreSQL: fractional totals, tied winners, direction, source sheet and search', async ({ page, request }, info) => {
  const errors: string[] = []; page.on('pageerror', e => errors.push(e.message));
  await page.goto(synthetic);
  await expect(page.locator('.best-row')).toHaveCount(2);
  await page.locator('#amount').fill('100,25');
  await expect(page.locator('.best-total')).toContainText('1 208 012,5');
  const api = await request.get('http://127.0.0.1:8000/compare?currency=USD&amount=100.25&direction=Sotaman&mode=synthetic');
  const data = await api.json();
  expect(data.best_bank_ids).toEqual(['synthetic-b', 'synthetic-c']);
  expect(data.offers[2].display_difference_uzs).toBe('5012.50');
  await page.getByRole('textbox', { name: 'Bankni qidirish' }).fill('bank a');
  await expect(page.locator('.bank-row')).toHaveCount(1);
  await expect(page.locator('.bank-row')).toContainText('5 012,5 so‘m kam');
  await expect(page.locator('.winner-names')).toContainText('bank b');
  await page.getByRole('button', { name: 'Qidiruvni tozalash' }).click();
  await shot(page, 'synthetic-kurslar', info.project.name);
  await page.getByRole('button', { name: 'Sotib olaman', exact: true }).click();
  await expect(page.locator('.best-row')).toHaveCount(1);
  await expect(page.locator('.best-total')).toContainText('1 211 020');
  await page.locator('.bank-row').first().click();
  await expect(page.getByRole('dialog')).toContainText('Bank e’lon qilgan vaqt: Noma’lum');
  await expect(page.getByRole('dialog')).toContainText('Olingan:');
  await shot(page, 'synthetic-bank-detail', info.project.name);
  await page.getByRole('button', { name: 'Filiallarni ko‘rish' }).click();
  await expect(page.locator('.branch-row')).toHaveCount(0);
  await expect(page.locator('.map-canvas')).toHaveCount(0);
  await nav(page, 'Kurslar').click();
  await expect(page.locator('#amount')).toHaveValue('100,25');
  await expect(page.getByRole('button', { name: 'Sotib olaman', exact: true })).toHaveAttribute('aria-pressed', 'true');
  expect(errors).toEqual([]);
});

test('actual real observations: empty public offers, branch API filters, unknowns, notifications and screenshots', async ({ page, request }, info) => {
  await page.goto(connected);
  await expect(page.getByRole('heading', { name: 'Taqqoslash uchun mos taklif yo‘q' })).toBeVisible();
  await expect(page.locator('.best-total')).toHaveCount(0);
  await expect(page.locator('.missing-row')).toHaveCount(3);
  await expect(page.locator('.reference-section')).toContainText('Olingan:');
  await expect(page.locator('.reference-section')).not.toContainText('Namuna qiymatlar');
  await shot(page, 'public-kurslar', info.project.name);
  await page.locator('#amount').fill('100.25');
  await page.locator('.missing-row').filter({ hasText: 'Kapitalbank' }).click();
  await page.getByRole('button', { name: 'Filiallarni ko‘rish' }).click();
  await expect(page.getByRole('combobox', { name: 'Bank', exact: true })).toHaveValue('cbu-69');
  await page.getByRole('combobox', { name: 'Shahar', exact: true }).selectOption('Toshkent');
  const response = await request.get('http://127.0.0.1:8000/branches?city=Toshkent&bank=cbu-69');
  const actual = await response.json();
  await expect(page.locator('.branch-row')).toHaveCount(actual.records.length);
  expect(actual.records.length).toBe(28);
  await expect(page.locator('.map-canvas, .map-marker')).toHaveCount(0);
  await shot(page, 'branches', info.project.name);
  await page.getByRole('combobox', { name: 'Shahar', exact: true }).selectOption('all');
  await page.getByRole('combobox', { name: 'Bank', exact: true }).selectOption('cbu-75');
  await expect(page.locator('.branch-row')).toHaveCount(34);
  await page.locator('.branch-row').first().click();
  await expect(page.getByRole('dialog')).toContainText('Koordinatalar noma’lum');
  await expect(page.getByRole('dialog')).toContainText('Filialga xos kurs noma’lum');
  await expect(page.getByRole('dialog')).toContainText('Hozir ochiqligi va bayram jadvali noma’lum');
  await shot(page, 'branch-detail', info.project.name);
  await page.keyboard.press('Escape');
  await nav(page, 'Kurslar').click();
  await expect(page.locator('#amount')).toHaveValue('100.25');
  await nav(page, 'Bildirishnomalar').click();
  await expect(page.getByRole('switch')).toHaveCount(2);
  for (const control of await page.getByRole('switch').all()) { await expect(control).toBeDisabled(); await expect(control).toHaveAttribute('aria-checked', 'false'); }
  await expect(page.locator('.simulation-note')).toContainText('Telegram ulanishi kerak');
  await expect(page.locator('.rule-card')).toHaveCount(0);
  await shot(page, 'notifications', info.project.name);
});

test('out-of-order responses and outages never show a previous total or fixtures', async ({ page }) => {
  await page.goto(synthetic);
  await expect(page.locator('.best-total')).toBeVisible();
  await page.route('**/api/compare?**', async route => {
    const amount = new URL(route.request().url()).searchParams.get('amount');
    const response = await route.fetch();
    if (amount === '100') await sleep(700);
    await route.fulfill({ response }).catch(() => {});
  });
  await page.locator('#amount').fill('100');
  await expect(page.locator('.best-total')).toHaveCount(0);
  await page.locator('#amount').fill('200.25');
  await page.getByRole('button', { name: 'Sotib olaman', exact: true }).click();
  await expect(page.locator('.best-total')).toContainText('2 419 020');
  await sleep(800);
  await expect(page.locator('.best-total')).toContainText('2 419 020');
  await page.unrouteAll({ behavior: 'wait' });
  await page.route('**/api/compare?**', route => route.fulfill({ status: 503, json: { detail: 'database unavailable' } }));
  await page.locator('#amount').fill('300');
  await expect(page.getByRole('heading', { name: 'Kurslarni ko‘rsatib bo‘lmadi' })).toBeVisible();
  await expect(page.locator('.best-total, .bank-row')).toHaveCount(0);
  await page.locator('#amount').fill('');
  await expect(page.locator('.best-total')).toHaveCount(0);
});

test('expiry while open, visibility revalidation and partial failure', async ({ page }) => {
  let calls = 0;
  let expired = false;
  await page.route('**/api/compare?**', async route => {
    const response = await route.fetch(); const data = await response.json(); calls++;
    data.source_health = { failed_sources: ['synthetic-a'] };
    data.freshness.next_expiry = new Date(Date.parse(data.calculated_at) + 1500).toISOString();
    if (expired) { data.offers = []; data.best_bank_ids = []; data.coverage.eligible_banks = 0; data.freshness.next_expiry = null; }
    await route.fulfill({ json: data });
  });
  await page.goto(synthetic);
  await expect(page.locator('.best-total')).toBeVisible();
  await expect(page.locator('.delivery-note')).toContainText('Ayrim manbalarni');
  expired = true;
  await expect(page.locator('.best-total')).toHaveCount(0, { timeout: 5000 });
  await expect(page.getByRole('heading', { name: 'Taqqoslash uchun mos taklif yo‘q' })).toBeVisible();
  const before = calls;
  await page.evaluate(() => document.dispatchEvent(new Event('visibilitychange')));
  await expect.poll(() => calls).toBeGreaterThan(before);
  await expect(page.locator('.best-total')).toHaveCount(0);
});

test('same-origin demo settings are neither read nor written by connected mode', async ({ page }) => {
  await page.goto(connected);
  const saved = JSON.stringify({ daily: true, conditional: true, dailyCurrency: 'USD', time: '12:00', rules: [{ id: 'demo-only' }] });
  await page.evaluate(value => { localStorage.setItem('kurs.frontend-demo.v1', value); }, saved);
  await page.reload();
  await nav(page, 'Bildirishnomalar').click();
  await expect(page.locator('.rule-card')).toHaveCount(0);
  await expect(page.getByRole('switch').first()).toHaveAttribute('aria-checked', 'false');
  expect(await page.evaluate(() => localStorage.getItem('kurs.frontend-demo.v1'))).toBe(saved);
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual(['kurs.frontend-demo.v1']);
  await expect(page.locator('.dev-panel')).toHaveCount(0);
});
