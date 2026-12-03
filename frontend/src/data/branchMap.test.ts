import { describe, expect, it } from 'vitest';
import { branchFeatures, branchPosition, directionsLink, distanceKm, filterBranches, phoneLink } from './branchMap';
import type { BranchRecord } from './types';
const branch = (id: string, city = 'Toshkent', bank = 'a', mapped = true) => ({ id, city_id: city, bank_id: bank, bank_name: bank, name: id, address: 'Synthetic address', published_coordinates: { latitude: mapped ? 41.31 : null, longitude: mapped ? 69.28 : null }, fx_service_evidence: { published: true } }) as BranchRecord;
describe('branch map contract', () => {
  it('uses the same filtered records for markers and list, omitting only missing pins', () => {
    const rows = [branch('one'), branch('two', 'Toshkent', 'a', false), branch('three','Buxoro'), branch('four','Toshkent','b')];
    const filtered = filterBranches(rows, 'Toshkent','a',null);
    expect(filtered.map(r => r.id)).toEqual(['one','two']);
    expect(branchFeatures(filtered).features.map(f => f.properties.id)).toEqual(['one']);
    expect(branchFeatures(filtered).features[0].geometry.coordinates).toEqual([69.28,41.31]);
  });
  it('encodes actual coordinates and only calls a published number', () => {
    const link = new URL(directionsLink(branch('one'))!);
    expect(link.searchParams.get('destination')).toBe('41.31,69.28');
    expect(directionsLink(branch('missing','Toshkent','a',false))).toBeNull();
    expect(phoneLink('78-140-69-00, 78-140-78-00')).toBe('tel:+998781406900');
    expect(phoneLink(null)).toBeNull();
  });
  it('rejects inversions and sorts straight-line distances with list-only records last', () => {
    const one = branch('one'), two = branch('two'), missing = branch('missing','Toshkent','a',false);
    two.published_coordinates = { latitude: 42, longitude: 69 };
    expect(filterBranches([two,missing,one],'all','all',{latitude:41.31,longitude:69.28}).map(r=>r.id)).toEqual(['one','two','missing']);
    expect(distanceKm({latitude:41.31,longitude:69.28},{latitude:41.31,longitude:69.28})).toBe(0);
    one.published_coordinates = {latitude:69.28,longitude:41.31};
    expect(branchPosition(one)).toBeNull();
  });
});
