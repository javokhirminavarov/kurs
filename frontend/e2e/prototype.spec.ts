import { expect, test, type Page } from '@playwright/test';
import { mkdirSync, writeFileSync } from 'node:fs';
const nav = (page: Page, label: string) => page.getByRole('navigation').getByRole('button', { name: label, exact: true });
async function noOverflow(page: Page) {
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  const offenders = await page.locator('button:visible, select:visible, input:visible').evaluateAll(elements => elements.filter(el => el.getBoundingClientRect().height < 43.5 || el.getBoundingClientRect().width < 43.5).map(el => el.textContent || el.getAttribute('aria-label')));
  expect(offenders).toEqual([]);
}
async function shot(page: Page, name: string, project: string) {
  mkdirSync('review/screenshots', { recursive: true });
  await page.screenshot({ path: `review/screenshots/${project}-${name}.png`, fullPage: !project.startsWith('mobile') && !name.includes('detail') && name !== 'alert-creation', animations: 'disabled' });
  if (project.startsWith('mobile') && ['kurslar', 'xarita', 'bildirishnomalar'].includes(name)) {
    // A second, complete-page review image omits the fixed nav to avoid stitching it over content.
    await page.screenshot({ path: `review/screenshots/${project}-${name}-full.png`, fullPage: true, animations: 'disabled', style: '.main-nav { visibility: hidden !important; }' });
  }
}
test.beforeEach(async ({ page }) => { await page.goto('/'); });

test('three screens, calculator state, bank and branch sheets, review screenshots', async ({ page }, info) => {
  const errors: string[] = [];
  page.on('pageerror', e => errors.push(e.message));
  await expect(page.locator('.best-total')).toContainText('12 100 000');
  await noOverflow(page); await shot(page, 'kurslar', info.project.name);
  await page.getByRole('textbox', { name: 'Valyuta miqdori', exact: true }).fill('100,25');
  await page.locator('#currency').selectOption('EUR');
  await page.getByRole('button', { name: 'Sotib olaman', exact: true }).click();
  await page.locator('.bank-row').first().click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await noOverflow(page); await shot(page, 'bank-detail', info.project.name);
  await page.getByRole('button', { name: 'Filiallarni ko‘rish', exact: true }).click();
  await expect(page.getByRole('combobox', { name: 'Bank', exact: true })).toHaveValue('ipak');
  await page.getByRole('button', { name: 'Filtrlarni tozalash', exact: true }).click();
  await noOverflow(page); await shot(page, 'xarita', info.project.name);
  await page.locator('.map-marker').first().click();
  await expect(page.getByRole('dialog')).toContainText('Bu filialga xos kotirovka emas');
  await page.getByRole('button', { name: 'Yo‘lni ko‘rish', exact: true }).click();
  await expect(page.getByRole('status')).toContainText('haqiqiy yo‘nalish ochilmaydi');
  await noOverflow(page); await shot(page, 'branch-detail', info.project.name);
  await page.keyboard.press('Escape');
  await expect(page.locator('.map-marker').first()).toBeFocused();
  await nav(page, 'Kurslar').click();
  await expect(page.locator('#amount')).toHaveValue('100,25');
  await expect(page.locator('#currency')).toHaveValue('EUR');
  await expect(page.getByRole('button', { name: 'Sotib olaman', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await nav(page, 'Bildirishnomalar').click();
  await noOverflow(page); await shot(page, 'bildirishnomalar', info.project.name);
  await page.getByRole('button', { name: 'Ogohlantirish qo‘shish', exact: true }).click();
  await page.getByLabel('Maqsadli kurs (so‘m)', { exact: true }).fill('12900');
  await expect(page.getByRole('combobox', { name: 'Shart', exact: true })).toHaveValue('lte');
  await noOverflow(page); await shot(page, 'alert-creation', info.project.name);
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  await expect(page.getByRole('switch', { name: 'Kurs bo‘yicha ogohlantirishlar' })).toHaveAttribute('aria-checked', 'false');
  expect(errors).toEqual([]);
});

test('notification switches, full rule lifecycle and reload persistence', async ({ page }) => {
  await nav(page, 'Bildirishnomalar').click();
  const daily = page.getByRole('switch', { name: 'Kunlik kurslar', exact: true });
  const conditional = page.getByRole('switch', { name: 'Kurs bo‘yicha ogohlantirishlar', exact: true });
  await expect(daily).toHaveAttribute('aria-checked', 'false'); await expect(conditional).toHaveAttribute('aria-checked', 'false');
  await daily.click(); await expect(daily).toHaveAttribute('aria-checked', 'true'); await expect(conditional).toHaveAttribute('aria-checked', 'false');
  await conditional.click(); await expect(daily).toHaveAttribute('aria-checked', 'true'); await expect(conditional).toHaveAttribute('aria-checked', 'true');
  await daily.click(); await expect(daily).toHaveAttribute('aria-checked', 'false'); await expect(conditional).toHaveAttribute('aria-checked', 'true');
  await conditional.click();
  await page.getByRole('button', { name: 'Ogohlantirish qo‘shish', exact: true }).click();
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(page.getByLabel('Maqsadli kurs (so‘m)', { exact: true })).toHaveAttribute('aria-invalid', 'true');
  await page.getByLabel('Maqsadli kurs (so‘m)', { exact: true }).fill('12100');
  await page.getByRole('button', { name: 'Sotib olaman', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('combobox', { name: 'Shart', exact: true })).toHaveValue('lte');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await expect(conditional).toHaveAttribute('aria-checked', 'false');
  await page.getByRole('button', { name: 'Tahrirlash', exact: true }).click();
  await page.getByLabel('Maqsadli kurs (so‘m)', { exact: true }).fill('12200');
  await page.getByRole('combobox', { name: 'Takrorlanishi', exact: true }).selectOption('recurring');
  await page.getByRole('button', { name: 'Saqlash', exact: true }).click();
  await page.getByRole('button', { name: 'To‘xtatish', exact: true }).click();
  await expect(page.locator('.rule-card')).toContainText('To‘xtatilgan');
  await page.reload(); await nav(page, 'Bildirishnomalar').click();
  await expect(page.locator('.rule-card')).toContainText('12 200'); await expect(page.locator('.rule-card')).toContainText('To‘xtatilgan');
  await page.getByRole('button', { name: 'Davom ettirish', exact: true }).click();
  await expect(page.locator('.rule-card')).not.toContainText('To‘xtatilgan');
  await page.getByRole('button', { name: 'O‘chirish: USD', exact: true }).click();
  await page.getByRole('button', { name: 'Bekor qilish', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(1);
  await page.getByRole('button', { name: 'O‘chirish: USD', exact: true }).click();
  await page.getByRole('button', { name: 'O‘chirish', exact: true }).click();
  await expect(page.locator('.rule-card')).toHaveCount(0);
  await page.reload(); await nav(page, 'Bildirishnomalar').click();
  await expect(page.locator('.rule-card')).toHaveCount(0);
});

test('search basis, input validation and isolated scenarios', async ({ page }) => {
  await page.getByRole('textbox', { name: 'Bankni qidirish' }).fill('Ipak');
  await expect(page.locator('.bank-row')).toHaveCount(1);
  await expect(page.locator('.bank-row')).toContainText('15 000 so‘m kam');
  await expect(page.locator('.winner-names')).toContainText('Kapitalbank');
  await page.locator('#amount').fill('');
  await expect(page.locator('.best-total')).toHaveCount(0);
  await page.locator('#amount').fill('1,000.25');
  await expect(page.locator('#amount')).toHaveAttribute('aria-invalid', 'true');
  await page.locator('#amount').fill('1000');
  await page.getByRole('button', { name: 'Qidiruvni tozalash', exact: true }).click();
  await page.getByText('Prototip ssenariylari', { exact: true }).click();
  const scenario = page.getByRole('combobox', { name: 'Holat', exact: true });
  await scenario.selectOption('tie'); await expect(page.locator('.best-row')).toHaveCount(2);
  await scenario.selectOption('limited'); await expect(page.locator('.bank-row')).toHaveCount(1);
  for (const state of ['none', 'stale', 'loading', 'error']) {
    await scenario.selectOption(state); await expect(page.locator('.best-total')).toHaveCount(0); await expect(page.locator('.bank-row')).toHaveCount(0); await noOverflow(page);
  }
  await page.getByRole('button', { name: 'Qayta urinish', exact: true }).click();
  await expect(page.locator('.bank-row')).toHaveCount(7);
});

test('map filter empty state, list and marker synchronization, unknown hours', async ({ page }) => {
  await nav(page, 'Xarita').click();
  await page.getByRole('combobox', { name: 'Shahar', exact: true }).selectOption('Buxoro');
  await expect(page.locator('.map-marker')).toHaveCount(0);
  await expect(page.locator('.map-empty')).toBeVisible();
  await page.locator('.map-filters').getByRole('button', { name: 'Filtrlarni tozalash' }).click();
  if (page.viewportSize()!.width < 700) await page.getByRole('button', { name: 'Ro‘yxat · 6', exact: true }).click();
  await page.locator('.branch-row').filter({ hasText: 'O‘zmilliybank' }).click();
  await expect(page.getByRole('dialog')).toContainText('Ish vaqti noma’lum');
  await page.keyboard.press('Escape');
  await expect(page.locator('.branch-row.selected')).toContainText('O‘zmilliybank');
  if (page.viewportSize()!.width < 700) await page.locator('.mobile-map-tabs').getByRole('button', { name: 'Xarita', exact: true }).click();
  await expect(page.locator('.map-marker.selected')).toHaveAttribute('aria-label', /O‘zmilliybank/);
  await page.getByRole('button', { name: 'Xaritani kattalashtirish' }).click();
  await expect(page.locator('.map-art')).toHaveCSS('transform', /1.25/);
  await page.getByRole('button', { name: 'Xaritani kichraytirish' }).click();
  await noOverflow(page);
});

test('rendered contrast, keyboard containment, large amounts and local-only requests', async ({ page }, info) => {
  const remote: string[] = [];
  page.on('request', req => { if (!req.url().startsWith('http://127.0.0.1:5173/') && !req.url().startsWith('data:')) remote.push(req.url()); });
  await page.reload();
  await expect(page.locator('.best-total')).toBeVisible();
  const contrast = await page.evaluate(() => {
    const rgb = (color: string) => color.match(/[\d.]+/g)!.slice(0, 3).map(Number);
    const luminance = (channels: number[]) => channels.map(v => v / 255).map(v => v <= .04045 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4).reduce((sum, v, i) => sum + v * [.2126, .7152, .0722][i], 0);
    const samples = ['h1', '.page-heading>p:last-child', '.coverage', '.basis-note', '.best-total', '.winner-names', '.summary-label', '.supporting-label', '.summary-bottom', '.bank-name strong', '.bank-result>span', '.demo-label', '.main-nav .active', '.reference-section>p'];
    return samples.map(selector => {
      const el = document.querySelector(selector)!;
      const color = getComputedStyle(el).color;
      let parent: Element | null = el; let background = 'rgb(255, 255, 255)';
      while (parent) { const bg = getComputedStyle(parent).backgroundColor; if (bg !== 'rgba(0, 0, 0, 0)') { background = bg; break; } parent = parent.parentElement; }
      const values = [luminance(rgb(color)), luminance(rgb(background))].sort((a, b) => b - a);
      return { selector, color, background, ratio: Number(((values[0] + .05) / (values[1] + .05)).toFixed(2)) };
    });
  });
  for (const sample of contrast) expect(sample.ratio, sample.selector).toBeGreaterThanOrEqual(4.5);
  mkdirSync('review', { recursive: true });
  writeFileSync(`review/contrast-${info.project.name}.json`, JSON.stringify(contrast, null, 2));
  await page.locator('#amount').fill('1000000000'); await noOverflow(page);
  await page.locator('.bank-row').first().click(); await noOverflow(page);
  await page.keyboard.press('Tab');
  expect(await page.evaluate(() => !!document.activeElement?.closest('dialog'))).toBe(true);
  await page.keyboard.press('Shift+Tab');
  expect(await page.evaluate(() => !!document.activeElement?.closest('dialog'))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(page.locator('.bank-row').first()).toBeFocused();
  await nav(page, 'Bildirishnomalar').click();
  await page.getByRole('button', { name: 'Ogohlantirish qo‘shish', exact: true }).click();
  if (info.project.name.startsWith('mobile')) {
    await page.setViewportSize({ width: page.viewportSize()!.width, height: 480 });
    await page.getByLabel('Maqsadli kurs (so‘m)', { exact: true }).fill('12100');
    await page.getByRole('button', { name: 'Saqlash', exact: true }).scrollIntoViewIfNeeded();
    const box = await page.getByRole('button', { name: 'Saqlash', exact: true }).boundingBox();
    expect(box!.y + box!.height).toBeLessThanOrEqual(480);
    await noOverflow(page);
  }
  await page.getByRole('button', { name: 'Bekor qilish', exact: true }).click();
  await nav(page, 'Xarita').click(); await noOverflow(page);
  expect(remote).toEqual([]);
});
