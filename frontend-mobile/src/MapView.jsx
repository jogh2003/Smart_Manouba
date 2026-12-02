import { useEffect, useMemo, useRef } from 'react'
import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { haversine, nearestCompatibleBin } from './gps'

export default function MapView({ position, bins, tickets, zones, category, selectedBin, onSelectBin }) {
  const mapRef = useRef(null)
  const map = useRef(null)
  const layers = useRef({ bins: null, tickets: null, zones: null, route: null, position: null })

  useEffect(() => {
    if (!mapRef.current || map.current) return
    map.current = L.map(mapRef.current).setView([36.8089, 10.0972], 12)
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', { maxZoom: 19, attribution: '© OpenStreetMap' }).addTo(map.current)
    Object.keys(layers.current).forEach((key) => { layers.current[key] = L.layerGroup().addTo(map.current) })
  }, [])

  const nearest = useMemo(() => position ? nearestCompatibleBin(position, bins, category) : null, [position, bins, category])

  useEffect(() => {
    if (!map.current) return
    Object.values(layers.current).forEach((g) => g.clearLayers())

    zones.filter((z) => z.is_hotspot).forEach((z) => L.circle([z.center.lat, z.center.lng], {
      radius: z.radius_m || 900, color: '#ef4444', weight: 2, dashArray: '7 7', fillOpacity: 0.06
    }).bindTooltip(`${z.name} — zone sensible`).addTo(layers.current.zones))

    bins.forEach((b) => {
      const color = b.status === 'plein' ? '#f97316' : b.status === 'hors_service' ? '#dc2626' : '#16a34a'
      const marker = L.circleMarker([b.lat, b.lng], { radius: 7, color: '#fff', weight: 2, fillColor: color, fillOpacity: 1 })
        .bindPopup(`<b>${b.name}</b><br>${b.status} · ${b.fill_level}%<br>${(b.accepted_categories || []).join(', ')}`)
        .on('click', () => onSelectBin?.(b))
      marker.addTo(layers.current.bins)
    })

    tickets.filter((t) => t.status !== 'resolu').forEach((t) => {
      const color = t.priority?.label === 'critique' ? '#dc2626' : t.priority?.label === 'haute' ? '#f97316' : '#eab308'
      L.circleMarker([t.lat, t.lng], { radius: 6 + (t.priority?.score || 0) / 20, color: '#fff', weight: 1, fillColor: color, fillOpacity: 0.9 })
        .bindPopup(`#${t.id} — ${t.category_label || t.category}<br>${t.status_label}<br>Priorité ${t.priority?.label}`)
        .addTo(layers.current.tickets)
    })

    if (position) {
      L.circle([position.lat, position.lng], { radius: position.accuracy || 20, color: '#2563eb', fillOpacity: 0.08 }).addTo(layers.current.position)
      L.circleMarker([position.lat, position.lng], { radius: 8, color: '#fff', weight: 3, fillColor: '#2563eb', fillOpacity: 1 })
        .bindTooltip(`Ma position · précision ${Math.round(position.accuracy || 0)} m`).addTo(layers.current.position)
      map.current.setView([position.lat, position.lng], 14)

      const target = selectedBin || nearest
      if (target) {
        const d = haversine(position.lat, position.lng, target.lat, target.lng)
        L.polyline([[position.lat, position.lng], [target.lat, target.lng]], { color: '#2563eb', weight: 4, dashArray: '8 8' }).addTo(layers.current.route)
        L.circleMarker([target.lat, target.lng], { radius: 10, color: '#2563eb', weight: 3, fillColor: '#fff', fillOpacity: 1 })
          .bindPopup(`<b>Bac compatible le plus proche</b><br>${target.name}<br>${Math.round(d)} m · remplissage ${target.fill_level}%<br><a target="_blank" href="https://www.google.com/maps/dir/?api=1&origin=${position.lat},${position.lng}&destination=${target.lat},${target.lng}&travelmode=walking">Itinéraire à pied</a>`)
          .addTo(layers.current.route)
      }
    }
  }, [position, bins, tickets, zones, nearest, selectedBin])

  return <div className="map-card"><div ref={mapRef} className="leaflet-map" /><div className="map-route">
    <b>{selectedBin?.name || nearest?.name || 'Aucun bac compatible disponible'}</b>
    {(selectedBin || nearest) && <><span>{Math.round((selectedBin ? haversine(position?.lat || 0, position?.lng || 0, selectedBin.lat, selectedBin.lng) : nearest.distance))} m · remplissage { (selectedBin || nearest).fill_level}%</span>
      {position && <a target="_blank" href={`https://www.google.com/maps/dir/?api=1&origin=${position.lat},${position.lng}&destination=${(selectedBin || nearest).lat},${(selectedBin || nearest).lng}&travelmode=walking`}>🧭 Itinéraire à pied</a>}</>}
  </div></div>
}
