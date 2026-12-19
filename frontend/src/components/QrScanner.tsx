// Camera QR scanner that works in iPhone Safari and the installed app (no BarcodeDetector there):
// it reads frames from the back camera and decodes them with jsQR.
import jsQR from 'jsqr'
import { useEffect, useRef, useState } from 'react'
import { Modal } from './ui'

export function QrScanButton({ onCode, label = '📷 Scan', className = 'btn-primary btn-sm' }: { onCode: (text: string) => void; label?: string; className?: string }) {
  const [open, setOpen] = useState(false)
  return <>
    <button type="button" className={className} onClick={() => setOpen(true)}>{label}</button>
    <Modal open={open} title="Scan the QR code" onClose={() => setOpen(false)}>
      {open && <QrScanner onCode={t => { setOpen(false); onCode(t) }} />}
    </Modal>
  </>
}

export function QrScanner({ onCode }: { onCode: (text: string) => void }) {
  const video = useRef<HTMLVideoElement>(null)
  const [error, setError] = useState('')
  const cb = useRef(onCode)
  cb.current = onCode
  useEffect(() => {
    let stream: MediaStream | null = null
    let timer = 0
    let done = false
    const canvas = document.createElement('canvas')
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    const tick = () => {
      const v = video.current
      if (done || !v || !ctx) return
      if (v.readyState >= 2 && v.videoWidth) {
        const scale = Math.min(1, 640 / v.videoWidth)
        canvas.width = Math.round(v.videoWidth * scale)
        canvas.height = Math.round(v.videoHeight * scale)
        ctx.drawImage(v, 0, 0, canvas.width, canvas.height)
        const img = ctx.getImageData(0, 0, canvas.width, canvas.height)
        const hit = jsQR(img.data, img.width, img.height, { inversionAttempts: 'dontInvert' })
        if (hit?.data) { done = true; navigator.vibrate?.(60); cb.current(hit.data); return }
      }
      timer = window.setTimeout(tick, 200)
    }
    ;(async () => {
      if (!navigator.mediaDevices?.getUserMedia) { setError('This browser cannot open the camera. Type the student ID instead.'); return }
      try {
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: { ideal: 'environment' } }, audio: false })
        const v = video.current
        if (!v) return
        v.srcObject = stream
        v.setAttribute('playsinline', 'true')
        await v.play()
        tick()
      } catch (e: any) {
        setError(e?.name === 'NotAllowedError' ? 'Camera access was blocked. Allow the camera for this site in Settings, then try again.' : 'The camera could not be opened. Type the student ID instead.')
      }
    })()
    return () => { done = true; clearTimeout(timer); stream?.getTracks().forEach(t => t.stop()) }
  }, [])
  return (
    <div className="space-y-3">
      {error ? <p className="rounded-lg bg-amber-50 p-3 text-sm text-amber-800">{error}</p> :
        <div className="relative overflow-hidden rounded-xl bg-black">
          <video ref={video} className="aspect-square w-full object-cover" muted playsInline autoPlay />
          <div className="pointer-events-none absolute inset-8 rounded-xl border-4 border-white/70" />
        </div>}
      <p className="text-center text-sm text-slate-500">Hold the ID card's QR code inside the square.</p>
    </div>
  )
}
