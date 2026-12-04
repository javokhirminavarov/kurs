import { describe, expect, it } from 'vitest';
import { readFileSync } from 'node:fs';
import { createHash } from 'node:crypto';
import logos from './data/bankLogos.json';

describe('official bank assets', () => {
  it('covers the complete inventory independently of rate availability', () => {
    const catalog = JSON.parse(readFileSync(new URL('../../kurs/bank_catalog.json', import.meta.url), 'utf8'));
    expect(Object.keys(logos).sort()).toEqual(Object.values(catalog).map(bank => bank.bank_id).sort());
    expect(Object.keys(logos)).toHaveLength(29);
    expect(Object.values(logos).filter(logo => logo.asset)).toHaveLength(28);
  });

  it('bundles integrity-checked images and only inert, allowlisted SVG markup', () => {
    const tags = new Set(['svg', 'g', 'path', 'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'line', 'defs', 'clipPath', 'linearGradient', 'radialGradient', 'stop']);
    const attrs = new Set(['xmlns', 'id', 'width', 'height', 'viewBox', 'fill', 'fill-rule', 'clip-rule', 'd', 'transform', 'clip-path', 'x', 'y', 'rx', 'ry', 'cx', 'cy', 'r', 'points', 'x1', 'y1', 'x2', 'y2', 'stroke', 'stroke-width', 'stroke-miterlimit', 'stroke-linecap', 'stroke-linejoin', 'opacity', 'fill-opacity', 'stroke-opacity', 'offset', 'stop-color', 'stop-opacity', 'gradientUnits', 'gradientTransform', 'preserveAspectRatio', 'shape-rendering', 'text-rendering', 'image-rendering']);
    for (const logo of Object.values(logos)) {
      expect(logo.source).toMatch(/^https:\/\//);
      if (!logo.asset) { expect('fallbackReason' in logo).toBe(true); continue; }
      expect(logo.asset).toMatch(/^\/bank-logos\/cbu-\d+\.(svg|png)$/);
      const data = readFileSync(new URL(`../public${logo.asset}`, import.meta.url));
      expect(createHash('sha256').update(data).digest('hex')).toBe('sha256' in logo ? logo.sha256 : undefined);
      if (logo.asset.endsWith('.png')) {
        expect(data.subarray(0, 8).toString('hex')).toBe('89504e470d0a1a0a');
        continue;
      }
      const svg = data.toString('utf8');
      expect(svg).not.toMatch(/<!|<\?|javascript:|data:|@|currentColor/i);
      for (const tag of svg.matchAll(/<\/?([\w:-]+)/g)) expect(tags.has(tag[1])).toBe(true);
      for (const attr of svg.matchAll(/\s([\w:-]+)="([^"]*)"/g)) {
        expect(attrs.has(attr[1])).toBe(true);
        if (attr[1] !== 'xmlns') expect(attr[2]).not.toMatch(/https?:|\/\//i);
      }
      for (const ref of svg.matchAll(/url\(([^)]+)\)/g)) expect(ref[1]).toMatch(/^#[\w-]+$/);
    }
  });

});
