import type { BranchRecord } from './types';

export type Position = { latitude: number; longitude: number };
export function branchPosition(branch: BranchRecord): Position | null {
  const { latitude, longitude } = branch.published_coordinates;
  if (latitude === null || longitude === null) return null;
  const lat = Number(latitude), lon = Number(longitude);
  return Number.isFinite(lat) && Number.isFinite(lon) && lat >= 37 && lat <= 46 && lon >= 55 && lon <= 74 ? { latitude: lat, longitude: lon } : null;
}
export function directionsLink(branch: BranchRecord): string | null {
  const p = branchPosition(branch);
  return p ? `https://www.google.com/maps/dir/?${new URLSearchParams({ api: '1', destination: `${p.latitude},${p.longitude}` })}` : null;
}
export function phoneLink(phone: string | null): string | null {
  if (!phone) return null;
  const first = phone.split(/[,;/]/)[0].replace(/[^\d]/g, '');
  const digits = first.length === 9 ? '998' + first : first;
  return /^998\d{9}$/.test(digits) ? `tel:+${digits}` : null;
}
export function distanceKm(a: Position, b: Position): number {
  const rad = (v: number) => v * Math.PI / 180;
  const h = Math.sin(rad(b.latitude - a.latitude) / 2) ** 2 + Math.cos(rad(a.latitude)) * Math.cos(rad(b.latitude)) * Math.sin(rad(b.longitude - a.longitude) / 2) ** 2;
  return 6371 * 2 * Math.atan2(Math.sqrt(h), Math.sqrt(Math.max(0, 1 - h)));
}
export function filterBranches(records: BranchRecord[], city: string, bank: string, position: Position | null, fxOnly = false) {
  return records.filter(r => (city === 'all' || r.city_id === city) && (bank === 'all' || r.bank_id === bank) && (!fxOnly || r.fx_service_evidence.published === true))
    .sort((a, b) => {
      if (position) {
        const pa = branchPosition(a), pb = branchPosition(b);
        const delta = (pa ? distanceKm(position, pa) : Infinity) - (pb ? distanceKm(position, pb) : Infinity);
        if (!Number.isNaN(delta) && delta !== 0) return delta;
      }
      return Number(b.fx_service_evidence.published === true) - Number(a.fx_service_evidence.published === true) || a.bank_name.localeCompare(b.bank_name) || a.name.localeCompare(b.name);
    });
}
export function branchFeatures(records: BranchRecord[]) {
  return { type: 'FeatureCollection' as const, features: records.flatMap(r => {
    const p = branchPosition(r);
    return p ? [{ type: 'Feature' as const, geometry: { type: 'Point' as const, coordinates: [p.longitude, p.latitude] }, properties: { id: r.id } }] : [];
  }) };
}
