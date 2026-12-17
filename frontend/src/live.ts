// One WebSocket per session: live bus positions, alerts and personal notifications (server filters per user).
import { getAccess } from './api'

type Listener = (ev: any) => void
const listeners = new Set<Listener>()
let ws: WebSocket | null = null
let timer: any = null
let ping: any = null
export let connected = false

function url() {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws'
  return `${proto}://${location.host}/ws?token=${encodeURIComponent(getAccess())}`
}

export function connectLive() {
  if (ws || !getAccess()) return
  try { ws = new WebSocket(url()) } catch { return }
  ws.onopen = () => { connected = true; ping = setInterval(() => ws?.readyState === 1 && ws.send('ping'), 25_000); emit({ type: 'status', connected: true }) }
  ws.onmessage = e => { try { emit(JSON.parse(e.data)) } catch { /* ignore */ } }
  ws.onclose = () => {
    connected = false; ws = null; clearInterval(ping); emit({ type: 'status', connected: false })
    if (getAccess()) timer = setTimeout(connectLive, 4000)  // reconnect with a fresh token
  }
}
export function disconnectLive() { clearTimeout(timer); ws?.close(); ws = null }
function emit(ev: any) { listeners.forEach(l => l(ev)) }
export function subscribe(l: Listener) { listeners.add(l); return () => { listeners.delete(l) } }
