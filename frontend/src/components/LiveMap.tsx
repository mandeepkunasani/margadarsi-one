import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useMemo } from 'react'
import { Circle, CircleMarker, MapContainer, Marker, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'
import { ago } from '../api'

export type BusState = {
  trip_id: number; vehicle_id: number; bus_code: string; registration_number: string; route_id: number; route_number: string; route_name?: string
  direction: string; driver_name?: string; gps_online?: boolean
  position: { lat: number; lng: number; speed?: number; heading?: number; accuracy?: number; recorded_at: string; source?: string; eta?: Record<string, number> } | null
  stops: { stop_id: number; name: string; lat: number; lng: number; pickup_time?: string; drop_time?: string; sequence: number }[]
  progress?: Record<string, any>
}

function busIcon(heading = 0, online = true, highlight = false) {
  const color = !online ? '#94a3b8' : highlight ? '#e8891a' : '#1c4370'
  return L.divIcon({
    className: '', iconSize: [36, 36], iconAnchor: [18, 18],
    html: `<div style="width:36px;height:36px;position:relative">
      <div style="position:absolute;inset:0;transform:rotate(${heading}deg)"><div style="position:absolute;left:14px;top:-6px;border:4px solid transparent;border-bottom:8px solid ${color}"></div></div>
      <div style="position:absolute;inset:4px;border-radius:50%;background:${color};border:3px solid white;box-shadow:0 2px 6px rgba(0,0,0,.35);display:grid;place-items:center;font-size:14px">🚌</div></div>`,
  })
}

function FitBounds({ points }: { points: [number, number][] }) {
  const map = useMap()
  const key = points.map(p => p.join(',')).join('|')
  useEffect(() => {
    if (points.length === 1) map.setView(points[0], 14)
    else if (points.length > 1) map.fitBounds(L.latLngBounds(points), { padding: [40, 40], maxZoom: 15 })
  }, [key]) // eslint-disable-line react-hooks/exhaustive-deps
  return null
}

export default function LiveMap({ buses, school, height = 460, highlightStopId, onSelect, selectedTrip }: {
  buses: BusState[]; school?: { lat: number; lng: number }; height?: number; highlightStopId?: number
  onSelect?: (b: BusState) => void; selectedTrip?: number
}) {
  const points = useMemo(() => {
    const p: [number, number][] = []
    buses.forEach(b => { if (b.position) p.push([b.position.lat, b.position.lng]); b.stops.forEach(s => p.push([s.lat, s.lng])) })
    if (school) p.push([school.lat, school.lng])
    return p
  }, [buses, school])
  const center: [number, number] = points[0] || [16.399, 81.278]
  return (
    <div style={{ height }} className="overflow-hidden rounded-xl border border-slate-200">
      <MapContainer center={center} zoom={13} style={{ height: '100%', width: '100%' }} scrollWheelZoom>
        <TileLayer attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" />
        <FitBounds points={points} />
        {school && <Circle center={[school.lat, school.lng]} radius={150} pathOptions={{ color: '#e8891a', fillOpacity: 0.15 }}><Tooltip permanent direction="top">🏫 School</Tooltip></Circle>}
        {buses.map(b => {
          const path = b.stops.map(s => [s.lat, s.lng] as [number, number])
          if (school) b.direction === 'pickup' ? path.push([school.lat, school.lng]) : path.unshift([school.lat, school.lng])
          return (
            <div key={b.trip_id}>
              <Polyline positions={path} pathOptions={{ color: selectedTrip === b.trip_id ? '#e8891a' : '#4f86c4', weight: 4, opacity: 0.6, dashArray: '6 8' }} />
              {b.stops.map(s => {
                const reached = b.progress?.[String(s.stop_id)]?.arrive
                const mine = s.stop_id === highlightStopId
                return (
                  <CircleMarker key={`${b.trip_id}-${s.stop_id}`} center={[s.lat, s.lng]} radius={mine ? 10 : 7}
                    pathOptions={{ color: mine ? '#e8891a' : '#1c4370', fillColor: reached ? '#10b981' : '#fff', fillOpacity: 1, weight: 3 }}>
                    <Tooltip>{s.sequence}. {s.name}{(b.direction === 'pickup' ? s.pickup_time : s.drop_time) ? ` · ${b.direction === 'pickup' ? s.pickup_time : s.drop_time}` : ''}
                      {b.position?.eta?.[String(s.stop_id)] !== undefined && !reached ? ` · ETA ${Math.round(b.position.eta[String(s.stop_id)])} min` : reached ? ' · reached ✓' : ''}</Tooltip>
                  </CircleMarker>
                )
              })}
              {b.position && (
                <>
                  {b.position.accuracy && b.position.accuracy > 20 && <Circle center={[b.position.lat, b.position.lng]} radius={b.position.accuracy} pathOptions={{ color: '#4f86c4', weight: 1, fillOpacity: 0.08 }} />}
                  <Marker position={[b.position.lat, b.position.lng]} icon={busIcon(b.position.heading || 0, b.gps_online !== false, selectedTrip === b.trip_id)}
                    eventHandlers={{ click: () => onSelect?.(b) }}>
                    <Popup>
                      <div className="text-sm"><b>{b.bus_code}</b> · {b.registration_number}<br />Route {b.route_number} ({b.direction})<br />
                        {b.position.speed != null && <>Speed {Math.round(b.position.speed)} km/h<br /></>}
                        Last update {ago(b.position.recorded_at)} {b.position.source === 'test_client' && <i>(test client)</i>}</div>
                    </Popup>
                  </Marker>
                </>
              )}
            </div>
          )
        })}
      </MapContainer>
    </div>
  )
}
