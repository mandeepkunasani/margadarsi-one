import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { api, ago, download as dl, fmtDate, fmtDateTime, inr, qs, today } from '../api'
import { useAuth } from '../auth'
import LiveMap, { BusState } from '../components/LiveMap'
import { Badge, Card, Empty, ErrorBox, Field, Modal, PageHeader, SimpleTable, Spinner, Stat, useConfirm, useToast } from '../components/ui'
import { subscribe } from '../live'
import { RecordForm } from '../components/ResourcePage'
import { refs } from '../resources'

/** Live fleet — super admin, director, transport manager. Updates arrive over WebSocket. */
export function FleetLive({ compact = false }: { compact?: boolean }) {
  const q = useQuery({ queryKey: ['live'], queryFn: () => api.get('/api/transport/live'), refetchInterval: 30_000 })
  const [buses, setBuses] = useState<BusState[]>([])
  const [sel, setSel] = useState<BusState | null>(null)
  const [, tick] = useState(0)
  useEffect(() => { if (q.data) setBuses(q.data.active) }, [q.data])
  useEffect(() => subscribe(ev => {
    if (ev.type === 'location') {
      setBuses(bs => bs.map(b => b.trip_id === ev.trip_id ? { ...b, gps_online: true, progress: ev.progress, position: { lat: ev.lat, lng: ev.lng, speed: ev.speed, heading: ev.heading, accuracy: ev.accuracy, recorded_at: ev.recorded_at, source: ev.source, eta: ev.eta } } : b))
    }
    if (ev.type === 'trip' || ev.type === 'alert') q.refetch()
  }), [q])
  useEffect(() => { const t = setInterval(() => tick(x => x + 1), 10_000); return () => clearInterval(t) }, [])
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} retry={q.refetch} />
  const d = q.data
  return (
    <div>
      {!compact && <PageHeader title="Live fleet map" subtitle="Positions come only from GPS trackers or the driver app during started trips." />}
      <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Buses" value={d.fleet.total} icon="🚌" />
        <Stat label="On trip now" value={d.fleet.active_trips} icon="🛰️" tone="green" />
        <Stat label="GPS offline" value={buses.filter(b => !b.gps_online).length} icon="📡" tone={buses.some(b => !b.gps_online) ? 'red' : 'slate'} />
        <Stat label="Open alerts" value={d.open_alerts.length} icon="🚨" tone={d.open_alerts.length ? 'red' : 'slate'} />
      </div>
      <div className="grid gap-4 lg:grid-cols-3">
        <div className="lg:col-span-2">
          {buses.length === 0 ? <div className="card"><Empty title="No bus is on a trip right now" hint="Buses appear here when a driver starts a trip and the tracker sends its first position." /></div>
            : <LiveMap buses={buses} school={d.school} onSelect={setSel} selectedTrip={sel?.trip_id} height={compact ? 380 : 520} />}
        </div>
        <div className="space-y-3">
          {buses.map(b => (
            <button key={b.trip_id} onClick={() => setSel(b)} className={`card w-full p-3 text-left ${sel?.trip_id === b.trip_id ? 'ring-2 ring-saffron-400' : ''}`}>
              <div className="flex items-center justify-between"><b>{b.bus_code} · R{b.route_number.replace(/^R/, '')}</b>
                <span className={`text-xs font-semibold ${b.gps_online ? 'text-emerald-600' : 'text-red-600'}`}>● {b.gps_online ? 'GPS online' : 'GPS offline'}</span></div>
              <div className="text-xs text-slate-500">{b.registration_number} · {b.direction} · {b.driver_name || 'no driver'}</div>
              <div className="mt-1 text-xs">{b.position ? <>Speed {Math.round(b.position.speed || 0)} km/h · updated {ago(b.position.recorded_at)}</> : 'Waiting for first GPS fix…'}</div>
            </button>
          ))}
          {d.open_alerts.length > 0 && <Card title="Open alerts">{d.open_alerts.map((a: any) => <div key={a.id} className="mb-2 text-sm"><Badge value={a.severity} /> <b>{a.bus_code}</b> {a.kind}: {a.message}</div>)}</Card>}
        </div>
      </div>
      {sel && (
        <Card className="mt-4" title={`${sel.bus_code} — ${sel.registration_number}`} actions={<button className="btn-ghost btn-sm" onClick={() => setSel(null)}>Close</button>}>
          <div className="grid gap-4 md:grid-cols-2">
            <div className="text-sm space-y-1">
              <div>Route <b>{sel.route_number} {sel.route_name}</b> ({sel.direction})</div>
              <div>Driver: {sel.driver_name || '—'}</div>
              {sel.position && <><div>Position: {sel.position.lat.toFixed(5)}, {sel.position.lng.toFixed(5)} (±{Math.round(sel.position.accuracy || 0)} m)</div>
                <div>Speed {Math.round(sel.position.speed || 0)} km/h · heading {Math.round(sel.position.heading || 0)}°</div>
                <div>Last GPS update {fmtDateTime(sel.position.recorded_at)} via {sel.position.source}</div></>}
            </div>
            <SimpleTable rows={sel.stops} columns={[{ key: 'sequence', label: '#' }, { key: 'name', label: 'Stop' },
              { key: 'plan', label: 'Planned', render: s => sel.direction === 'pickup' ? s.pickup_time : s.drop_time },
              { key: 'eta', label: 'ETA / status', render: s => sel.progress?.[String(s.stop_id)]?.arrive ? '✓ reached ' + fmtDateTime(sel.progress[String(s.stop_id)].arrive).slice(11)
                : sel.position?.eta?.[String(s.stop_id)] != null ? `${Math.round(sel.position.eta[String(s.stop_id)])} min` : '—' }]} />
          </div>
        </Card>
      )}
    </div>
  )
}

export function TransportDashboard() {
  const q = useQuery({ queryKey: ['dash-transport'], queryFn: () => api.get('/api/dashboard/transport') })
  return (
    <div>
      <PageHeader title="Transport dashboard" />
      {q.data && <div className="mb-4 grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Trips planned today" value={(q.data.trips_today.planned || 0) + (q.data.trips_today.started || 0) + (q.data.trips_today.completed || 0)} icon="🧭" />
        <Stat label="Completed" value={q.data.trips_today.completed || 0} icon="✅" tone="green" />
        <Stat label="In maintenance" value={q.data.snapshot.in_maintenance} icon="🔧" tone="amber" />
        <Stat label="Compliance items" value={q.data.compliance.length} icon="📄" tone={q.data.compliance.some((c: any) => c.overdue) ? 'red' : 'slate'} hint="expiring in 30 days" />
      </div>}
      <FleetLive compact />
      {q.data?.compliance?.length > 0 && <Card className="mt-4" title="Documents & service due (next 30 days)">
        <SimpleTable rows={q.data.compliance} columns={[{ key: 'bus_code', label: 'Bus' }, { key: 'item', label: 'Item' }, { key: 'date', label: 'Date', render: r => <span className={r.overdue ? 'font-semibold text-red-600' : ''}>{fmtDate(r.date)}{r.overdue ? ' (overdue)' : ''}</span> }]} />
      </Card>}
    </div>
  )
}

export function Trips() {
  const [on, setOn] = useState(today())
  const toast = useToast()
  const confirm = useConfirm()
  const q = useQuery({ queryKey: ['trips', on], queryFn: () => api.get('/api/transport/trips' + qs({ on })) })
  const [track, setTrack] = useState<any>(null)
  return (
    <div>
      <PageHeader title="Trips" subtitle="Plan the day’s pickup and drop trips; drivers start/end them from their phone."
        actions={<>
          <input type="date" className="input w-40" value={on} onChange={e => setOn(e.target.value)} />
          <button className="btn-primary" onClick={async () => { const r = await api.post('/api/transport/trips/schedule', { on }); toast('success', `${r.created} trips created`); q.refetch() }}>Schedule trips for this day</button>
        </>} />
      <div className="card">
        {q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} empty="No trips for this day — click “Schedule trips”." columns={[
          { key: 'route_number', label: 'Route', render: r => `${r.route_number} ${r.route_name}` }, { key: 'direction', label: 'Direction' }, { key: 'bus_code', label: 'Bus' },
          { key: 'driver_name', label: 'Driver' }, { key: 'status', label: 'Status', render: r => <Badge value={r.status} /> },
          { key: 'started_at', label: 'Started', render: r => r.started_at ? fmtDateTime(r.started_at).slice(11) : '—' }, { key: 'ended_at', label: 'Ended', render: r => r.ended_at ? fmtDateTime(r.ended_at).slice(11) : '—' },
          { key: 'x', label: '', render: r => <div className="flex gap-1">
            {r.status !== 'planned' && <button className="btn-ghost btn-sm" onClick={async () => setTrack(await api.get(`/api/transport/trips/${r.id}/track`))}>Track</button>}
            {['planned', 'started'].includes(r.status) && <button className="btn-ghost btn-sm text-red-600" onClick={async () => {
              const reason = await confirm({ title: 'Cancel trip', message: 'Parents on this route will be notified.', reason: true, danger: true, confirmText: 'Cancel trip' })
              if (reason) { await api.post(`/api/transport/trips/${r.id}/cancel${qs({ reason })}`); q.refetch() }
            }}>Cancel</button>}
          </div> }]} />}
      </div>
      <Modal open={!!track} wide title="Recorded trip track" onClose={() => setTrack(null)}>
        {track && <div>
          <div className="mb-3 text-sm">{track.trip.bus_code} · Route {track.trip.route_number} · {track.points.length} GPS points · {track.km} km</div>
          {track.points.length ? <LiveMap height={380} buses={[{ trip_id: track.trip.id, vehicle_id: 0, bus_code: track.trip.bus_code, registration_number: track.trip.registration_number,
            route_id: track.trip.route_id, route_number: track.trip.route_number, direction: track.trip.direction, stops: [], progress: {},
            position: { lat: track.points.at(-1)[0], lng: track.points.at(-1)[1], recorded_at: track.points.at(-1)[3] } }]} /> : <Empty title="No GPS points were recorded" />}
          {track.points.length > 1 && <div className="mt-2 text-xs text-slate-500">From {fmtDateTime(track.points[0][3])} to {fmtDateTime(track.points.at(-1)[3])}</div>}
        </div>}
      </Modal>
    </div>
  )
}

export function Devices() {
  const q = useQuery({ queryKey: ['devices'], queryFn: () => api.get('/api/transport/devices') })
  const [adding, setAdding] = useState(false)
  const [key, setKey] = useState<any>(null)
  return (
    <div>
      <PageHeader title="GPS devices" subtitle="Each tracker authenticates with its own key. The key is shown once — configure it in the device straight away."
        actions={<button className="btn-primary" onClick={() => setAdding(true)}>+ Register device</button>} />
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} columns={[
        { key: 'device_uid', label: 'Device ID / IMEI' }, { key: 'kind', label: 'Type' }, { key: 'bus_code', label: 'Bus' },
        { key: 'online', label: 'Status', render: r => <span className={r.online ? 'text-emerald-600' : 'text-slate-500'}>● {r.online ? 'online' : 'offline'}</span> },
        { key: 'last_seen_at', label: 'Last seen', render: r => r.last_seen_at ? ago(r.last_seen_at) : 'never' }, { key: 'status', label: 'Enabled', render: r => <Badge value={r.status} /> },
        { key: 'x', label: '', render: r => <div className="flex gap-1">
          <button className="btn-ghost btn-sm" onClick={async () => setKey({ ...(await api.post(`/api/transport/devices/${r.id}/rotate-key`)), device_uid: r.device_uid })}>New key</button>
          <button className="btn-ghost btn-sm" onClick={async () => { await api.patch(`/api/transport/devices/${r.id}`, { status: r.status === 'active' ? 'disabled' : 'active' }); q.refetch() }}>{r.status === 'active' ? 'Disable' : 'Enable'}</button>
        </div> }]} />}</div>
      <Modal open={adding} title="Register GPS device" onClose={() => setAdding(false)}>
        <RecordForm fields={[{ name: 'device_uid', label: 'Device ID / IMEI', required: true }, { name: 'kind', label: 'Type', type: 'select', options: [['hardware', 'Hardware tracker'], ['mobile_app', 'Phone app']] },
          { name: 'vehicle_id', label: 'Bus', type: 'ref', ref: refs.vehicle }]} initial={{ kind: 'hardware' }}
          onSubmit={async d => { setKey(await api.post('/api/transport/devices', d)); setAdding(false); q.refetch() }} />
      </Modal>
      <Modal open={!!key} title="Device API key" onClose={() => setKey(null)}>
        {key && <div className="space-y-3 text-sm">
          <p className="rounded bg-amber-50 p-3 text-amber-800">Copy this key now. It will not be shown again.</p>
          <div><span className="label">Device ID</span><code className="block rounded bg-slate-100 p-2">{key.device_uid}</code></div>
          <div><span className="label">API key</span><code className="block break-all rounded bg-slate-100 p-2">{key.api_key}</code></div>
          <p>The device should POST JSON to <code>/api/transport/gps/ingest</code> with headers <code>X-Device-Id</code> and <code>X-Device-Key</code>:</p>
          <pre className="overflow-x-auto rounded bg-slate-900 p-3 text-xs text-slate-100">{`{"points":[{"lat":16.40,"lng":81.27,"speed":32,"heading":180,"accuracy":6,"timestamp":"2026-12-13T08:01:00+05:30"}]}`}</pre>
        </div>}
      </Modal>
    </div>
  )
}

export function FleetReport() {
  const [range, setRange] = useState({ start: today().slice(0, 8) + '01', end: today() })
  const q = useQuery({ queryKey: ['fleet-report', range], queryFn: () => api.get('/api/transport/reports/fleet' + qs(range)) })
  const download = (fmt: string) => dl('/api/transport/reports/fleet' + qs({ ...range, fmt }))
  return (
    <div>
      <PageHeader title="Transport reports" subtitle="Trips, distance (from recorded GPS), GPS availability, fuel and maintenance."
        actions={<><input type="date" className="input w-40" value={range.start} onChange={e => setRange({ ...range, start: e.target.value })} />
          <input type="date" className="input w-40" value={range.end} onChange={e => setRange({ ...range, end: e.target.value })} />
          <button className="btn-ghost" onClick={() => download('xlsx')}>Excel</button><button className="btn-ghost" onClick={() => download('pdf')}>PDF</button></>} />
      <div className="card">{q.isLoading ? <Spinner /> : <SimpleTable rows={q.data || []} columns={[
        { key: 'bus_code', label: 'Bus' }, { key: 'planned_trips', label: 'Planned' }, { key: 'completed_trips', label: 'Completed' }, { key: 'cancelled_trips', label: 'Cancelled' },
        { key: 'km', label: 'Km (GPS)' }, { key: 'gps_availability_percent', label: 'GPS availability', render: r => r.gps_availability_percent == null ? '—' : r.gps_availability_percent + '%' },
        { key: 'fuel_litres', label: 'Fuel (L)' }, { key: 'fuel_cost', label: 'Fuel cost', render: r => inr(r.fuel_cost) }, { key: 'km_per_litre', label: 'Km/L' },
        { key: 'maintenance_cost', label: 'Maintenance', render: r => inr(r.maintenance_cost) }]} />}</div>
    </div>
  )
}

// ── Driver app: start/end trips and share the phone's GPS during the trip ──
function useGeoSharing(tripId: number | null, active: boolean) {
  const [state, setState] = useState<{ status: string; last?: string; acc?: number; error?: string; sent: number }>({ status: 'idle', sent: 0 })
  const buffer = useRef<any[]>([])
  useEffect(() => {
    if (!active || !tripId) { setState(s => ({ ...s, status: 'idle' })); return }
    if (!('geolocation' in navigator)) { setState(s => ({ ...s, status: 'error', error: 'This phone/browser has no GPS access' })); return }
    setState(s => ({ ...s, status: 'waiting' }))
    const watch = navigator.geolocation.watchPosition(p => {
      buffer.current.push({ lat: p.coords.latitude, lng: p.coords.longitude, accuracy: p.coords.accuracy,
        speed: p.coords.speed != null ? p.coords.speed * 3.6 : null, heading: p.coords.heading != null && !isNaN(p.coords.heading) ? p.coords.heading : null,
        timestamp: new Date(p.timestamp).toISOString() })
      setState(s => ({ ...s, status: 'sharing', acc: p.coords.accuracy, error: undefined }))
    }, err => setState(s => ({ ...s, status: 'error', error: err.code === 1 ? 'Location permission denied — allow location for this site' : err.message })),
    { enableHighAccuracy: true, maximumAge: 5000, timeout: 20000 })
    const flush = setInterval(async () => {
      if (!buffer.current.length) return
      const points = buffer.current.splice(0, buffer.current.length)
      try {
        await api.post('/api/transport/gps/ingest', { trip_id: tripId, source: 'mobile_app', points })
        setState(s => ({ ...s, last: new Date().toISOString(), sent: s.sent + points.length }))
      } catch (e: any) {
        buffer.current.unshift(...points.slice(-50))  // keep recent points for retry when the network returns
        setState(s => ({ ...s, error: e.message }))
      }
    }, 8000)
    return () => { navigator.geolocation.clearWatch(watch); clearInterval(flush) }
  }, [tripId, active])
  return state
}

function Manifest({ tripId, canMark }: { tripId: number; canMark: boolean }) {
  const q = useQuery({ queryKey: ['manifest', tripId], queryFn: () => api.get(`/api/transport/trips/${tripId}/manifest`) })
  const toast = useToast()
  const mark = async (sid: number, event: string) => {
    let pos: any = {}
    try { pos = await new Promise(res => navigator.geolocation.getCurrentPosition(p => res({ lat: p.coords.latitude, lng: p.coords.longitude }), () => res({}), { timeout: 3000 })) } catch { /* */ }
    try { await api.post(`/api/transport/trips/${tripId}/events`, { student_id: sid, event, ...pos }); toast('success', 'Recorded — parents notified'); q.refetch() } catch (e: any) { toast('error', e.message) }
  }
  if (q.isLoading) return <Spinner />
  const trip = q.data.trip
  return (
    <div className="space-y-2">
      {q.data.passengers.length === 0 && <Empty title="No students assigned to this route" />}
      {q.data.passengers.map((p: any) => (
        <div key={p.student_id} className="flex flex-wrap items-center gap-2 rounded-lg border border-slate-200 p-3">
          <div className="min-w-0 flex-1"><div className="font-medium">{p.name} <span className="text-xs text-slate-500">{p.class}</span></div>
            <div className="text-xs text-slate-500">📍 {p.stop}{p.emergency_contact && <> · 📞 <a className="text-brand-600" href={`tel:${p.emergency_contact.phone}`}>{p.emergency_contact.name} {p.emergency_contact.phone}</a></>}</div>
            {p.events.length > 0 && <div className="mt-1 flex gap-1">{p.events.map((e: string) => <Badge key={e} value={e} />)}</div>}</div>
          {canMark && trip.status === 'started' && (trip.direction === 'pickup' ? <>
            <button className="btn-primary btn-sm" disabled={p.events.includes('picked_up')} onClick={() => mark(p.student_id, 'picked_up')}>Picked up</button>
            <button className="btn-ghost btn-sm" disabled={p.events.length > 0} onClick={() => mark(p.student_id, 'absent')}>Absent</button>
          </> : <button className="btn-primary btn-sm" disabled={p.events.includes('dropped')} onClick={() => mark(p.student_id, 'dropped')}>Dropped</button>)}
        </div>
      ))}
    </div>
  )
}

export function DriverApp({ attendant = false }: { attendant?: boolean }) {
  const q = useQuery({ queryKey: ['driver-today'], queryFn: () => api.get('/api/transport/driver/today'), refetchInterval: 60_000 })
  const toast = useToast()
  const confirm = useConfirm()
  const qc = useQueryClient()
  const active = q.data?.trips?.find((t: any) => t.status === 'started')
  const geo = useGeoSharing(active?.id ?? null, !attendant && !!active)
  const [alertOpen, setAlertOpen] = useState(false)
  const act = async (url: string, msg: string) => { try { await api.post(url); toast('success', msg); qc.invalidateQueries({ queryKey: ['driver-today'] }) } catch (e: any) { toast('error', e.message) } }
  const raise = async (kind: string, extra: any = {}) => {
    let pos: any = {}
    try { pos = await new Promise(res => navigator.geolocation.getCurrentPosition(p => res({ lat: p.coords.latitude, lng: p.coords.longitude }), () => res({}), { timeout: 4000 })) } catch { /* */ }
    const tripId = active?.id || q.data?.trips?.[0]?.id
    if (!tripId) return toast('error', 'No trip today')
    await api.post(`/api/transport/trips/${tripId}/alerts`, { kind, ...extra, ...pos })
    toast('success', kind === 'sos' ? 'SOS sent to transport manager, headmaster and director' : 'Alert sent')
    setAlertOpen(false)
  }
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  return (
    <div className="mx-auto max-w-lg">
      <PageHeader title={`Namaskaram, ${d.staff.name}`} subtitle={d.vehicle ? `${d.vehicle.bus_code} · ${d.vehicle.registration_number}` : 'No bus assigned yet'} />
      {!attendant && <button className="btn-danger mb-4 w-full py-4 text-lg" onClick={async () => { if (await confirm({ title: 'Send SOS?', message: 'This alerts the transport manager, headmaster and director immediately with your location.', danger: true, confirmText: 'Send SOS' })) raise('sos', { message: 'SOS from driver' }) }}>🆘 SOS EMERGENCY</button>}
      {active && !attendant && (
        <div className={`mb-4 rounded-xl p-4 text-sm ${geo.status === 'sharing' ? 'bg-emerald-50 text-emerald-800' : geo.status === 'error' ? 'bg-red-50 text-red-700' : 'bg-amber-50 text-amber-800'}`}>
          <b>📡 Location sharing: {geo.status}</b>
          {geo.acc != null && <> · accuracy ±{Math.round(geo.acc)} m</>}<br />
          {geo.error || (geo.last ? `Last sent ${ago(geo.last)} · ${geo.sent} points` : 'Keep this screen open during the trip.')}
        </div>
      )}
      {d.trips.length === 0 && <div className="card"><Empty title="No trips today" hint="Your route has no bus assigned, or the transport manager hasn’t scheduled trips." /></div>}
      {d.trips.map((t: any) => (
        <Card key={t.id} className="mb-4" title={<>{t.direction === 'pickup' ? '🌅 Morning pickup' : '🌇 Evening drop'} · Route {t.route_number} <Badge value={t.status} /></>}
          actions={!attendant && <>
            {t.status === 'planned' && <button className="btn-primary" disabled={!!active} onClick={() => act(`/api/transport/trips/${t.id}/start`, 'Trip started — sharing location')}>Start trip</button>}
            {t.status === 'started' && <button className="btn-accent" onClick={async () => { if (await confirm({ title: 'End trip?', message: 'Location sharing stops when the trip ends.', confirmText: 'End trip' })) act(`/api/transport/trips/${t.id}/end`, 'Trip completed') }}>End trip</button>}
          </>}>
          <ol className="mb-3 space-y-1 text-sm">{t.stops.map((s: any) => <li key={s.id}>{s.sequence}. {s.name} <span className="text-slate-500">{t.direction === 'pickup' ? s.pickup_time : s.drop_time}</span></li>)}</ol>
          {(t.status === 'started' || attendant) && <Manifest tripId={t.id} canMark={t.status === 'started'} />}
        </Card>
      ))}
      <div className="grid grid-cols-2 gap-2">
        <button className="btn-ghost py-3" onClick={() => setAlertOpen(true)}>⚠️ Report delay / breakdown</button>
        {d.transport_manager_phones?.[0] ? <a className="btn-ghost py-3" href={`tel:${d.transport_manager_phones[0]}`}>📞 Call transport manager</a> : <span className="btn-ghost py-3 opacity-50">No manager phone</span>}
      </div>
      <Modal open={alertOpen} title="Report a problem" onClose={() => setAlertOpen(false)}>
        <AlertForm onSend={raise} attendant={attendant} />
      </Modal>
    </div>
  )
}

function AlertForm({ onSend, attendant }: { onSend: (k: string, x: any) => void; attendant: boolean }) {
  const [d, setD] = useState<any>({ kind: 'delay', delay_minutes: 10, message: '' })
  return (
    <div className="space-y-3">
      <Field label="Type"><select className="input" value={d.kind} onChange={e => setD({ ...d, kind: e.target.value })}>
        <option value="delay">Delay</option>{!attendant && <option value="breakdown">Breakdown</option>}<option value="incident">Incident</option></select></Field>
      {d.kind === 'delay' && <Field label="Delay (minutes)"><input type="number" className="input" value={d.delay_minutes} onChange={e => setD({ ...d, delay_minutes: Number(e.target.value) })} /></Field>}
      <Field label="Details"><textarea className="input" rows={3} value={d.message} onChange={e => setD({ ...d, message: e.target.value })} /></Field>
      <button className="btn-primary w-full" onClick={() => onSend(d.kind, d)}>Send</button>
    </div>
  )
}

/** Parent / student view: only the bus assigned to the child; live only while that trip is active. */
export function MyBus({ studentId }: { studentId?: number }) {
  const q = useQuery({ queryKey: ['mybus', studentId], queryFn: () => api.get('/api/transport/my-bus' + qs({ student_id: studentId })), refetchInterval: 45_000 })
  const [live, setLive] = useState<any>(null)
  const [, tick] = useState(0)
  useEffect(() => { setLive(q.data?.live || null) }, [q.data])
  useEffect(() => subscribe(ev => {
    if (ev.type === 'location' && live && ev.trip_id === live.trip_id) {
      setLive((l: any) => ({ ...l, gps_online: true, progress: ev.progress, position: { lat: ev.lat, lng: ev.lng, speed: ev.speed, heading: ev.heading, accuracy: ev.accuracy, recorded_at: ev.recorded_at, eta: ev.eta } }))
    }
    if (ev.type === 'trip') q.refetch()
  }), [live, q])
  useEffect(() => { const t = setInterval(() => tick(x => x + 1), 10_000); return () => clearInterval(t) }, [])
  if (q.isLoading) return <Spinner />
  if (q.error) return <ErrorBox error={q.error} />
  const d = q.data
  if (!d.assigned) return <div className="card"><Empty title="No school bus assigned" hint="Contact the school office to add transport." /></div>
  const myStop = live ? (live.direction === 'pickup' ? d.pickup_stop : d.drop_stop) : d.pickup_stop
  const eta = live?.position?.eta?.[String(myStop.id)]
  const reached = live?.progress?.[String(myStop.id)]?.arrive
  const morning = new Date().getHours() < 12
  const nextStop = morning ? d.pickup_stop : d.drop_stop
  const banner = live
    ? (reached ? { tone: 'bg-emerald-50 text-emerald-800 border-emerald-200', text: `The bus has reached ${myStop.name}.` }
      : eta != null ? { tone: 'bg-amber-50 text-amber-900 border-amber-200', text: Math.round(eta) <= 1 ? `The bus is arriving at ${myStop.name} now.` : `The bus is about ${Math.round(eta)} min from ${myStop.name}.` }
      : { tone: 'bg-sky-50 text-sky-900 border-sky-200', text: 'The bus is on its trip. Waiting for its location.' })
    : { tone: 'bg-slate-50 text-slate-700 border-slate-200', text: `The bus is not on a trip now. ${morning ? 'Pickup' : 'Drop'} at ${nextStop.name}${nextStop.time ? ` is at ${nextStop.time}` : ''}.` }
  const routeView: any = live || { trip_id: 0, vehicle_id: 0, bus_code: d.vehicle?.bus_code || '', registration_number: d.vehicle?.registration_number || '', route_id: d.route.id,
    route_number: d.route.route_number, route_name: d.route.name, direction: morning ? 'pickup' : 'drop', gps_online: false, position: null, stops: d.stops || [] }
  return (
    <div className="space-y-4">
      <div className="grid gap-3 md:grid-cols-4">
        <Stat label="Bus" value={d.vehicle?.bus_code || '—'} hint={d.vehicle?.registration_number} icon="🚌" />
        <Stat label="Route" value={d.route.route_number} hint={d.route.name} icon="🗺️" />
        <Stat label="Pickup stop" value={d.pickup_stop.name} hint={`Scheduled ${d.pickup_stop.time || '—'}`} icon="📍" />
        <Stat label={live ? 'Arriving at your stop' : 'Status'} tone={live ? 'green' : 'slate'} icon="⏱️"
          value={!live ? 'Not on trip' : reached ? 'Reached ✓' : eta != null ? `${Math.round(eta)} min` : 'Locating…'}
          hint={live?.position ? `Updated ${ago(live.position.recorded_at)}` : live ? 'Waiting for GPS' : 'Live location shows only during the trip'} />
      </div>
      <div className={`fade-in rounded-xl border px-4 py-3 text-sm font-medium ${banner.tone}`}>{live && !reached && <span className="mr-2 inline-block h-2 w-2 animate-pulse rounded-full bg-emerald-500" />}{banner.text}</div>
      <LiveMap buses={[routeView]} highlightStopId={myStop.id} height={420} />
      {!live && <p className="text-xs text-slate-500">The map shows the route and its stops. When the driver starts the trip, the bus appears on it with a live arrival time.</p>}
      {d.events.length > 0 && <Card title="Today on the bus">{d.events.map((e: any) => <div key={e.id} className="text-sm"><Badge value={e.event} /> at {fmtDateTime(e.created_at).slice(11)}</div>)}</Card>}
      {d.driver && <div className="text-sm text-slate-500">Driver: {d.driver.name} {d.driver.phone && <a className="text-brand-600" href={`tel:${d.driver.phone}`}>📞 {d.driver.phone}</a>}</div>}
    </div>
  )
}

export function TransportStaff() {
  const q = useQuery({ queryKey: ['pending-transport'], queryFn: () => api.get('/api/admin/pending') })
  const toast = useToast()
  const [invite, setInvite] = useState<any>(null)
  const staff = useQuery({ queryKey: ['transport-staff'], queryFn: () => api.get('/api/hr/staff?page_size=200').catch(() => ({ items: [] })) })
  return (
    <div>
      <PageHeader title="Drivers & attendants" subtitle="Approve driver/attendant sign-ups or issue activation codes for staff records." />
      <Card title="Waiting for approval">
        <SimpleTable rows={q.data || []} empty="No pending requests" columns={[{ key: 'full_name', label: 'Name' }, { key: 'phone', label: 'Phone' }, { key: 'requested_role', label: 'Requested' },
          { key: 'x', label: '', render: r => <div className="flex gap-1">
            <button className="btn-primary btn-sm" onClick={async () => { await api.post(`/api/admin/users/${r.id}/approve`, {}); toast('success', 'Approved'); q.refetch() }}>Approve</button>
            <button className="btn-ghost btn-sm" onClick={async () => { await api.post(`/api/admin/users/${r.id}/reject`); q.refetch() }}>Reject</button></div> }]} />
      </Card>
      {staff.data?.items?.length > 0 && <Card className="mt-4" title="Transport staff records">
        <SimpleTable rows={staff.data.items.filter((s: any) => ['driver', 'attendant'].includes(s.staff_type))} columns={[{ key: 'full_name', label: 'Name' }, { key: 'staff_type', label: 'Role' }, { key: 'phone', label: 'Phone' },
          { key: 'license_expiry', label: 'Licence expiry', render: r => fmtDate(r.license_expiry) }, { key: 'has_account', label: 'Login', render: r => r.has_account ? '✓' : <button className="btn-ghost btn-sm" onClick={async () => setInvite(await api.post('/api/admin/invitations', { kind: 'staff', target_id: r.id }))}>Issue activation code</button> }]} />
      </Card>}
      <Modal open={!!invite} title="Activation code" onClose={() => setInvite(null)}>{invite && <div className="space-y-2 text-sm"><div className="text-3xl font-bold tracking-widest">{invite.code}</div><p>{invite.instructions}</p></div>}</Modal>
    </div>
  )
}
