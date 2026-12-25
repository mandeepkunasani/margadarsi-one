// Margadarsi One service worker. It keeps no copy of pages or data, so the app is always the latest version;
// it only shows a short offline note when there is no internet.
const OFFLINE = '<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1"><body style="font-family:sans-serif;text-align:center;padding:3rem;color:#1c4370"><h2>No internet connection</h2><p>Margadarsi One needs the internet. Please check your connection and try again.</p><button onclick="location.reload()" style="padding:.6rem 1.2rem;border:0;border-radius:8px;background:#1c4370;color:#fff">Try again</button></body>'
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', e => e.waitUntil((async () => {
  for (const k of await caches.keys()) await caches.delete(k)
  await self.clients.claim()
})()))
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate') return
  e.respondWith(fetch(e.request).catch(() => new Response(OFFLINE, { headers: { 'Content-Type': 'text/html; charset=utf-8' } })))
})
