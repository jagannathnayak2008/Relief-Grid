import React, { useEffect, useRef } from 'react';
import {
  MapContainer,
  TileLayer,
  Circle,
  Marker,
  Polyline,
  Popup,
  Tooltip,
  useMap,
} from 'react-leaflet';
import L from 'leaflet';

const PRIORITY_COLORS = {
  Critical: '#C62828',
  High: '#E65100',
  Medium: '#F9A825',
  Low: '#2E7D32',
  Neutral: '#64748B',
};

function createWarehouseIcon(id, active) {
  return L.divIcon({
    className: 'warehouse-div-icon',
    html: `<div style="
      display:inline-flex;
      align-items:center;
      justify-content:center;
      width:30px;
      height:30px;
      border-radius:8px;
      background:${active ? '#0B1F3A' : '#64748B'};
      color:#FFFFFF;
      font-weight:700;
      font-size:11px;
      border:2px solid #FFFFFF;
      box-shadow:0 2px 6px rgba(0,0,0,0.3);
      font-family:Inter, sans-serif;
    ">${id}</div>`,
    iconSize: [30, 30],
    iconAnchor: [15, 15],
  });
}

function MapResizeHandler() {
  const map = useMap();
  const timerRef = useRef(null);

  useEffect(() => {
    const invalidate = () => {
      map.invalidateSize();
    };
    timerRef.current = setTimeout(invalidate, 120);
    window.addEventListener('resize', invalidate);

    const container = map.getContainer();
    let observer;
    if (typeof ResizeObserver !== 'undefined' && container) {
      observer = new ResizeObserver(() => {
        map.invalidateSize();
      });
      observer.observe(container);
    }

    return () => {
      clearTimeout(timerRef.current);
      window.removeEventListener('resize', invalidate);
      if (observer) observer.disconnect();
    };
  }, [map]);

  return null;
}

export default function ZoneMap({ scenario, planZones = null }) {
  if (!scenario) return null;

  const { mapCenter, mapZoom, zones = [], warehouses = [], roads = [] } = scenario;
  const planZoneMap = Array.isArray(planZones) && planZones.length
    ? Object.fromEntries(planZones.map((pz) => [pz.id, pz]))
    : null;

  const findPoint = (id) => {
    const wh = warehouses.find((w) => w.id === id);
    if (wh) return [wh.lat, wh.lng];
    const zn = zones.find((z) => z.id === id);
    if (zn) return [zn.lat, zn.lng];
    return null;
  };

  return (
    <div>
      <div className="zone-map-wrap" aria-label="Interactive flood zones and supply routes map">
        <MapContainer
          center={mapCenter || [3.195, 101.69]}
          zoom={mapZoom || 12}
          scrollWheelZoom={false}
          style={{ width: '100%', height: '100%' }}
        >
          <MapResizeHandler />
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />

          {roads.map((road) => {
            const fromPos = findPoint(road.from);
            const toPos = findPoint(road.to);
            if (!fromPos || !toPos) return null;

            return (
              <Polyline
                key={road.id}
                positions={[fromPos, toPos]}
                pathOptions={{
                  color: road.open ? '#64748B' : '#C62828',
                  weight: road.open ? 3 : 3.5,
                  opacity: road.open ? 0.8 : 0.9,
                  dashArray: road.open ? undefined : '8, 8',
                }}
              >
                <Tooltip sticky>
                  <div>
                    <strong>{road.label}</strong>
                    <div>
                      Status: {road.open ? 'Open' : 'Closed'} · Distance {road.distanceKm} km
                    </div>
                  </div>
                </Tooltip>
              </Polyline>
            );
          })}

          {zones.map((zone) => {
            const pz = planZoneMap?.[zone.id];
            const color = pz
              ? pz.rank === 1 || pz.score >= 85
                ? PRIORITY_COLORS.Critical
                : pz.score >= 65
                ? PRIORITY_COLORS.High
                : pz.score >= 45
                ? PRIORITY_COLORS.Medium
                : PRIORITY_COLORS.Low
              : PRIORITY_COLORS.Neutral;
            return (
              <Circle
                key={zone.id}
                center={[zone.lat, zone.lng]}
                radius={zone.radius || 700}
                pathOptions={{
                  color,
                  fillColor: color,
                  fillOpacity: 0.28,
                  weight: 2,
                }}
              >
                <Popup>
                  <div style={{ minWidth: 180 }}>
                    <strong>{zone.name}</strong>
                    <div style={{ fontSize: 12, marginTop: 4 }}>
                      {pz ? (
                        <>Priority: <strong>Rank #{pz.rank} (Score {pz.score})</strong></>
                      ) : (
                        <>Priority: <strong>Pending agent run</strong></>
                      )}
                    </div>
                    <div style={{ fontSize: 12 }}>
                      Severity: <strong>{zone.severity}</strong> ({zone.waterDepthM} m)
                    </div>
                    <div style={{ fontSize: 12 }}>
                      Population: <strong>{zone.population.toLocaleString()}</strong>
                    </div>
                    <div style={{ fontSize: 12 }}>
                      Vulnerability: <strong>{zone.vulnerability}</strong>
                    </div>
                  </div>
                </Popup>
              </Circle>
            );
          })}

          {warehouses.map((wh) => (
            <Marker
              key={wh.id}
              position={[wh.lat, wh.lng]}
              icon={createWarehouseIcon(wh.id, wh.active)}
            >
              <Popup>
                <div style={{ minWidth: 170 }}>
                  <strong>{wh.name}</strong>
                  <div style={{ fontSize: 12, marginTop: 4 }}>
                    Status: <strong>{wh.active ? 'Active' : 'Inactive'}</strong>
                  </div>
                  <div style={{ fontSize: 12 }}>
                    Water: {wh.stock.water} · Food: {wh.stock.food} · Medical: {wh.stock.medical}
                  </div>
                </div>
              </Popup>
            </Marker>
          ))}
        </MapContainer>
      </div>

      <div className="map-legend">
        <span className="map-legend-item">
          <span className="legend-dot" style={{ background: '#C62828' }} />
          Critical zone
        </span>
        <span className="map-legend-item">
          <span className="legend-dot" style={{ background: '#E65100' }} />
          High / Medium-High zone
        </span>
        <span className="map-legend-item">
          <span className="legend-dot" style={{ background: '#F9A825' }} />
          Medium zone
        </span>
        <span className="map-legend-item">
          <span className="legend-dot" style={{ background: '#2E7D32' }} />
          Low zone
        </span>
        <span className="map-legend-item">
          <span className="legend-dot" style={{ background: '#64748B' }} />
          Pending priority run
        </span>
        <span className="map-legend-item">
          <span className="legend-line" />
          Open route
        </span>
        <span className="map-legend-item">
          <span className="legend-line legend-line--closed" />
          Closed route
        </span>
      </div>
    </div>
  );
}
