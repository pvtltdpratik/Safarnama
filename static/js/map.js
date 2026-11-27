/* Results map (Leaflet + Mapbox tiles). Markers and list results stay in sync in both directions. */
(function () {
  'use strict';
  const el = document.getElementById('map');
  const data = document.getElementById('map-markers');
  if (!el || !data || !window.L) return;
  const token = el.dataset.token;
  const markers = JSON.parse(data.textContent);
  const map = L.map(el, { scrollWheelZoom: false });
  L.tileLayer(`https://api.mapbox.com/styles/v1/mapbox/outdoors-v12/tiles/256/{z}/{x}/{y}@2x?access_token=${encodeURIComponent(token)}`, {
    maxZoom: 18, tileSize: 256,
    attribution: '© <a href="https://www.mapbox.com/about/maps/">Mapbox</a> © <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>',
  }).on('tileerror', () => {
    if (el.dataset.failed) return;
    el.dataset.failed = '1';
    window.tsToast && window.tsToast('Map tiles could not be loaded. The list still shows every result.', 'warning');
  }).addTo(map);

  const icon = (selected) => L.divIcon({ className: '', html: `<div class="ts-marker${selected ? ' is-selected' : ''}"></div>`, iconSize: [28, 28], iconAnchor: [14, 28] });
  const byId = {};
  let selected = null;

  function select(id, fromMap) {
    if (selected && byId[selected]) byId[selected].setIcon(icon(false));
    document.querySelectorAll('.result.is-selected').forEach((r) => r.classList.remove('is-selected'));
    selected = id;
    const m = byId[id];
    if (m) { m.setIcon(icon(true)); m.openPopup(); if (!fromMap) map.panTo(m.getLatLng()); }
    const card = document.getElementById(`place-${id}`);
    if (card) { card.classList.add('is-selected'); if (fromMap) { card.scrollIntoView({ behavior: 'smooth', block: 'nearest' }); card.focus({ preventScroll: true }); } }
  }

  const bounds = [];
  markers.forEach((p) => {
    const m = L.marker([p.lat, p.lng], { icon: icon(false), title: p.name, keyboard: true })
      .bindPopup(`<strong></strong><br><span></span>`)
      .addTo(map);
    m.getPopup().setContent(() => { const d = document.createElement('div'); const s = document.createElement('strong'); s.textContent = p.name; d.append(s, document.createElement('br'), `${p.category} · ${p.destination}`); return d; });
    m.on('click', () => select(p.id, true));
    byId[p.id] = m;
    bounds.push([p.lat, p.lng]);
  });
  if (bounds.length === 1) map.setView(bounds[0], 13); else map.fitBounds(bounds, { padding: [32, 32] });

  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-show-on-map]');
    if (!b) return;
    const split = document.getElementById('split');
    if (getComputedStyle(document.querySelector('.view-switch')).display !== 'none') {
      split.dataset.view = 'map';
      document.querySelectorAll('[data-view-target="split"]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.view === 'map')));
    }
    setTimeout(() => { map.invalidateSize(); select(Number(b.dataset.showOnMap), false); }, 50);
  });
  window.addEventListener('ts:map-visible', () => setTimeout(() => map.invalidateSize(), 50));
})();
