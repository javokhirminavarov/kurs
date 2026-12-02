import { test, expect, type Page } from '@playwright/test';
import { createHmac, randomInt } from 'node:crypto';
import { mkdirSync } from 'node:fs';

function signed(id: number) {
  const fields: Record<string, string> = { auth_date: String(Math.floor(Date.now() / 1000)), user: JSON.stringify({ id, first_name: 'Sinov foydalanuvchi' }), query_id: `test-${id}` };
  const key = createHmac('sha256', 'WebAppData').update(process.env.KURS_BROWSER_TEST_SECRET!).digest();
  fields.hash = createHmac('sha256', key).update(Object.keys(fields).sort().map(k => `${k}=${fields[k]}`).join('\n')).digest('hex');
  return new URLSearchParams(fields).toString();
}
async function launch(page: Page) {
  const payload = signed(randomInt(100000, 999999999));
  await page.route('https://telegram.org/**', r => r.fulfill({ contentType: 'text/javascript', body: '' }));
  await page.addInitScript(raw => { window.Telegram = { WebApp: { initData: raw } }; }, payload);
  await page.goto('/');
  await page.getByRole('navigation').getByRole('button', { name: 'Bildirishnomalar' }).click();
  await expect(page.getByRole('button', { name: 'Chiqish', exact: true })).toBeVisible();
  return payload;
}
async function shot(page: Page, name: string, project: string) {
  mkdirSync('review/auth', { recursive: true });
  if (!name.includes('editor')) await page.evaluate(() => window.scrollTo(0, 0));
  await page.mouse.move(0, 0);
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: `review/auth/${project}-${name}.png`, fullPage: false, animations: 'disabled' });
  if (!name.includes('editor')) await page.screenshot({ path: `review/auth/${project}-${name}-full.png`, fullPage: true, animations: 'disabled', style: '.main-nav { visibility:hidden !important }' });
}
async function newRule(page: Page, value = '12000.123456789012345678') {
  await page.getByRole('button', { name: 'Ogohlantirish qo‘shish', exact: true }).click();
  await page.getByRole('textbox', { name: 'Maqsadli kurs (so‘m)' }).fill(value);
}

test('messaging onboarding, disabled transport and blocked status preserve preferences', async ({ page }, info) => {
  const raw = await launch(page);
  const id = JSON.parse(new URLSearchParams(raw).get('user')!).id;
  const note = page.locator('.simulation-note');
  await expect(note).toContainText('Bot orqali xabar olishni sozlash kerak');
  await expect(page.getByRole('link', { name: 'Telegram botni ochish' })).toHaveAttribute('href', 'https://t.me/kurs_test_bot?start=notifications');
  const now = Math.floor(Date.now() / 1000);
  const update = { update_id: id * 10, message: { chat: { id, type: 'private' }, from: { id, is_bot: false }, date: now, text: '/start notifications' } };
  const response = await page.request.post('/api/telegram/webhook', { headers: { 'X-Telegram-Bot-Api-Secret-Token': process.env.KURS_BROWSER_TEST_SECRET! }, data: update });
  expect(response.ok()).toBe(true);
  await page.getByRole('button', { name: 'Ulanishni tekshirish' }).click();
  await expect(note).toContainText('xabar yetkazish hali ishga tushirilmagan');
  await expect(page.getByRole('switch').first()).toHaveAttribute('aria-checked', 'false');
  await expect(page.getByRole('switch').last()).toHaveAttribute('aria-checked', 'false');
  mkdirSync('review/messaging', { recursive: true });
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  await page.screenshot({ path: `review/messaging/${info.project.name}-disabled.png`, fullPage: true, animations: 'disabled' });
  const blocked = { update_id: id * 10 + 1, my_chat_member: { ...update.message, date: now + 1, new_chat_member: { status: 'kicked' } } };
  expect((await page.request.post('/api/telegram/webhook', { headers: { 'X-Telegram-Bot-Api-Secret-Token': process.env.KURS_BROWSER_TEST_SECRET! }, data: blocked })).ok()).toBe(true);
  await page.getByRole('button', { name: 'Ulanishni tekshirish' }).click();
  await expect(note).toContainText('Bot bloklangan');
  await page.screenshot({ path: `review/messaging/${info.project.name}-blocked.png`, fullPage: true, animations: 'disabled' });
  // UI-only fixture for the future live operational state; backend remains disabled.
  await page.route('**/api/auth/me', async route => { const response = await route.fetch(); const body = await response.json(); body.delivery = { ...body.delivery, status: 'available', mode: 'live', messaging_permission: 'available' }; await route.fulfill({ response, json: body }); });
  await page.getByRole('button', { name: 'Ulanishni tekshirish' }).click();
  await expect(note).toContainText('Xabar yetkazish mavjud');
});

test('saved preferences, four combinations, rule lifecycle, reload, screenshots and demo isolation', async ({ page }, info) => {
  await page.addInitScript(() => localStorage.setItem('kurs.frontend-demo.v1', JSON.stringify({ daily: true, conditional: true, rules: [{ id: 'demo-only' }] })));
  await launch(page);
  const daily = page.getByRole('switch', { name: 'Kunlik kurslar', exact: true });
  const conditional = page.getByRole('switch', { name: 'Kurs bo‘yicha ogohlantirishlar', exact: true });
  await expect(daily).toHaveAttribute('aria-checked', 'false'); await expect(conditional).toHaveAttribute('aria-checked', 'false');
  await expect(page.locator('.rule-card')).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'EUR', exact: true }).check();
  await page.getByRole('checkbox', { name: 'RUB', exact: true }).check();
  await page.getByLabel('Yetkazish vaqti').fill('17:35');
  for (const [d, c] of [[true, false], [false, true], [true, true], [false, false]]) {
    if ((await daily.getAttribute('aria-checked') === 'true') !== d) await daily.click();
    if ((await conditional.getAttribute('aria-checked') === 'true') !== c) await conditional.click();
    await page.getByRole('button', { name: 'Sozlamalarni saqlash' }).click();
    await expect(page.getByRole('status')).toContainText('Sozlamalar saqlandi');
    const p = await page.request.get('/api/notifications/preferences');
    expect((await p.json()).daily_enabled).toBe(d); expect((await p.json()).conditional_enabled).toBe(c);
  }
  await newRule(page);
  await page.getByLabel('Takrorlanishi').selectOption('recurring');
  await shot(page, 'rule-editor', info.project.name);
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  await expect(conditional).toHaveAttribute('aria-checked', 'false');
  await page.getByRole('button', { name: 'Tahrirlash', exact: true }).click();
  await page.getByRole('button', { name: 'Sotib olaman', exact: true }).click();
  await page.getByRole('combobox', { name: /^Shart/ }).selectOption('lte');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toContainText('Sotib olaman');
  await page.getByRole('button', { name: 'To‘xtatish', exact: true }).click();
  await expect(page.locator('.rule-card')).toContainText('To‘xtatilgan');
  await page.reload();
  await page.getByRole('navigation').getByRole('button', { name: 'Bildirishnomalar' }).click();
  await expect(page.getByRole('checkbox', { name: 'EUR', exact: true })).toBeChecked();
  await expect(page.getByLabel('Yetkazish vaqti')).toHaveValue('17:35');
  await expect(page.locator('.rule-card')).toContainText('12 000,123456789012345678');
  await expect(page.locator('.rule-card')).toContainText('To‘xtatilgan');
  await daily.click(); await conditional.click(); await page.getByRole('button', { name: 'Sozlamalarni saqlash' }).click();
  await expect(page.getByRole('status')).toContainText('Sozlamalar saqlandi');
  await shot(page, 'saved-settings', info.project.name);
  await page.getByRole('button', { name: 'Davom ettirish', exact: true }).click();
  await expect(page.locator('.rule-card')).not.toContainText('To‘xtatilgan');
  await conditional.click(); await page.getByRole('button', { name: 'Sozlamalarni saqlash' }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  await shot(page, 'rule-management', info.project.name);
  await page.getByRole('button', { name: 'O‘chirish: USD' }).click();
  await page.getByRole('button', { name: 'O‘chirish', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(0);
  expect(await page.evaluate(() => Object.keys(localStorage))).toEqual(['kurs.frontend-demo.v1']);
  expect(await page.evaluate(() => JSON.parse(localStorage.getItem('kurs.frontend-demo.v1')!).rules[0].id)).toBe('demo-only');
  await page.getByRole('button', { name: 'Chiqish', exact: true }).click();
  await expect(daily).toBeDisabled();
  expect((await page.request.get('/api/auth/me')).status()).toBe(401);
});

test('lost create response retries once; failed preferences and editing preserve drafts', async ({ page }) => {
  await launch(page);
  await page.route('**/api/notifications/preferences', async r => { if (r.request().method() === 'PUT') await r.fulfill({ status: 503, json: { detail: 'unavailable' } }); else await r.continue(); });
  await page.getByRole('switch', { name: 'Kunlik kurslar', exact: true }).click();
  await page.getByRole('button', { name: 'Sozlamalarni saqlash' }).click();
  await expect(page.getByRole('alert')).toContainText('Saqlanmadi');
  await expect(page.getByRole('switch', { name: 'Kunlik kurslar', exact: true })).toHaveAttribute('aria-checked', 'true');
  expect((await (await page.request.get('/api/notifications/preferences')).json()).daily_enabled).toBe(false);
  await page.unroute('**/api/notifications/preferences');
  await page.getByRole('button', { name: 'Qayta saqlash' }).click();
  await expect(page.getByRole('status')).toContainText('Sozlamalar saqlandi');
  await newRule(page, '0');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('#target-help')).toContainText('0 dan katta');
  await page.getByRole('textbox', { name: 'Maqsadli kurs (so‘m)' }).fill('12345.67');
  let lost = false;
  await page.route('**/api/notifications/rules', async route => {
    if (route.request().method() === 'POST' && !lost) { lost = true; await route.fetch(); await route.abort('failed'); } else await route.continue();
  });
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('Saqlanmadi');
  await expect(page.getByRole('textbox', { name: 'Maqsadli kurs (so‘m)' })).toHaveValue('12345.67');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  expect((await (await page.request.get('/api/notifications/rules')).json()).length).toBe(1);
  await page.getByRole('button', { name: 'Tahrirlash', exact: true }).click();
  await page.getByRole('textbox', { name: 'Maqsadli kurs (so‘m)' }).fill('23456');
  await page.route('**/api/notifications/rules/*', r => r.fulfill({ status: 503, json: { detail: 'unavailable' } }));
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByRole('dialog').getByRole('alert')).toContainText('Saqlanmadi');
  await expect(page.getByRole('textbox', { name: 'Maqsadli kurs (so‘m)' })).toHaveValue('23456');
  await page.unroute('**/api/notifications/rules/*');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toContainText('23 456');
});

test('expiry clears dialog/cache; verified account change cannot retain another account settings', async ({ page }) => {
  await launch(page); await newRule(page, '10101');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  await newRule(page, '22222');
  await page.route('**/api/notifications/rules', r => r.fulfill({ status: 401, json: { detail: 'Session expired' } }));
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0); await expect(page.locator('.rule-card')).toHaveCount(0);
  await expect(page.getByRole('switch').first()).toBeDisabled();
  await page.unroute('**/api/notifications/rules');
  const other = signed(randomInt(100000, 999999999));
  await page.evaluate(raw => { window.Telegram!.WebApp!.initData = raw; window.dispatchEvent(new Event('focus')); }, other);
  await expect(page.getByRole('button', { name: 'Chiqish', exact: true })).toBeVisible();
  await expect(page.locator('.rule-card')).toHaveCount(0);
  await expect(page.getByRole('switch').first()).toHaveAttribute('aria-checked', 'false');
});
