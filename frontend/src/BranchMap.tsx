import { useEffect, useRef, useState } from 'react';
import { Map, NavigationControl, AttributionControl, LngLatBounds, setWorkerUrl, type GeoJSONSource } from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';
import 'maplibre-gl/dist/maplibre-gl.css';
import { branchFeatures } from './data/branchMap';
import type { BranchRecord } from './data/types';

setWorkerUrl(workerUrl);
export default function BranchMap({ records, selectedId, onSelect }: { records: BranchRecord[]; selectedId: string | null; onSelect: (r: BranchRecord) => void }) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<Map | null>(null);
  const current = useRef({ records, onSelect });
  current.current = { records, onSelect };
  const [status, setStatus] = useState<'loading' | 'ready' | 'error'>('loading');
  const [attempt, setAttempt] = useState(0);
  const [loaded, setLoaded] = useState(0);
  useEffect(() => {
    let map: Map | undefined;
    let failed = false;
    setStatus('loading');
    const timeout = window.setTimeout(() => setStatus('error'), 15000);
    try {
      map = new Map({ container: container.current!, style: import.meta.env.VITE_MAP_STYLE_URL || 'https://tiles.openfreemap.org/styles/positron', center: [69.28, 41.31], zoom: 11, attributionControl: false });
      mapRef.current = map;
      map.addControl(new NavigationControl({ showCompass: false }), 'top-right');
      map.addControl(new AttributionControl({ compact: false }), 'bottom-right');
      map.on('error', () => { failed = true; setStatus('error'); });
      map.on('load', () => {
        window.clearTimeout(timeout);
        map!.addSource('branches', { type: 'geojson', data: branchFeatures(current.current.records), cluster: true, clusterMaxZoom: 15, clusterRadius: 42 });
        map!.addLayer({ id: 'branch-clusters', type: 'circle', source: 'branches', filter: ['has', 'point_count'], paint: { 'circle-color': '#087f64', 'circle-radius': 22, 'circle-stroke-width': 3, 'circle-stroke-color': '#fff' } });
        map!.addLayer({ id: 'branch-count', type: 'symbol', source: 'branches', filter: ['has', 'point_count'], layout: { 'text-field': '{point_count_abbreviated}', 'text-font': ['Noto Sans Regular'], 'text-size': 13 }, paint: { 'text-color': '#fff' } });
        map!.addLayer({ id: 'branch-points', type: 'circle', source: 'branches', filter: ['!', ['has', 'point_count']], paint: { 'circle-color': '#087f64', 'circle-radius': 11, 'circle-stroke-width': 3, 'circle-stroke-color': '#fff' } });
        map!.on('click', 'branch-points', e => {
          const r = current.current.records.find(b => b.id === e.features?.[0]?.properties.id);
          if (r) current.current.onSelect(r);
        });
        map!.on('click', 'branch-clusters', async e => {
          const feature = e.features?.[0];
          if (!feature || feature.geometry.type !== 'Point') return;
          try {
            const zoom = await (map!.getSource('branches') as GeoJSONSource).getClusterExpansionZoom(feature.properties.cluster_id);
            map!.easeTo({ center: feature.geometry.coordinates as [number, number], zoom });
          } catch { /* A style reload may have removed this cluster. */ }
        });
        for (const layer of ['branch-points', 'branch-clusters']) {
          map!.on('mouseenter', layer, () => { map!.getCanvas().style.cursor = 'pointer'; });
          map!.on('mouseleave', layer, () => { map!.getCanvas().style.cursor = ''; });
        }
        setLoaded(v => v + 1);
        setStatus(failed ? 'error' : 'ready');
      });
    } catch { window.clearTimeout(timeout); setStatus('error'); }
    const resize = new ResizeObserver(() => map?.resize());
    if (container.current) resize.observe(container.current);
    return () => { window.clearTimeout(timeout); resize.disconnect(); mapRef.current = null; map?.remove(); };
  }, [attempt]);
  useEffect(() => {
    const map = mapRef.current, data = branchFeatures(records);
    const source = map?.getSource('branches') as GeoJSONSource | undefined;
    if (!map || !source) return;
    source.setData(data);
    if (data.features.length) {
      const bounds = new LngLatBounds();
      data.features.forEach(f => bounds.extend(f.geometry.coordinates as [number, number]));
      map.fitBounds(bounds, { padding: 55, maxZoom: 13, duration: 0 });
    }
  }, [records, loaded]);
  useEffect(() => {
    const map = mapRef.current;
    if (map?.getLayer('branch-points')) map.setPaintProperty('branch-points', 'circle-color', ['case', ['==', ['get', 'id'], selectedId || ''], '#14263d', '#087f64']);
  }, [selectedId, loaded]);
  return <div className="real-map-wrap"><div ref={container} className="real-map" aria-label="Bank filiallari xaritasi"/>{status !== 'ready' && <div className="map-status" role="status">{status === 'loading' ? 'Xarita yuklanmoqda…' : <>Xarita yuklanmadi. Filiallar ro‘yxati ishlaydi. <button className="text-button" onClick={() => setAttempt(v => v + 1)}>Qayta urinish</button></>}</div>}</div>;
}
