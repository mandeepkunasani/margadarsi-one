import { useEffect, useMemo, useRef, useState } from 'react'

/**
 * Makes every dropdown in the app searchable. When someone taps a <select> with 6 or more choices, a list opens
 * with a search box already focused (so the phone keyboard comes up); typing filters, and tapping a choice selects it.
 * It works by setting the real <select>'s value and firing its change event, so every page and form keeps working
 * unchanged. A select can opt out with data-native="1".
 */
const MIN_OPTIONS = 6

type Opt = { value: string; label: string; group: string; disabled: boolean }

function optionsOf(sel: HTMLSelectElement): Opt[] {
  return Array.from(sel.options).map(o => ({
    value: o.value, label: o.text.trim(), disabled: o.disabled,
    group: o.parentElement instanceof HTMLOptGroupElement ? o.parentElement.label : '',
  }))
}

function wanted(t: EventTarget | null): HTMLSelectElement | null {
  if (!(t instanceof HTMLSelectElement)) return null
  if (t.multiple || t.disabled || t.dataset.native === '1' || t.options.length < MIN_OPTIONS) return null
  return t
}

function pick(sel: HTMLSelectElement, value: string) {
  const setter = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, 'value')?.set
  setter ? setter.call(sel, value) : (sel.value = value)
  sel.dispatchEvent(new Event('input', { bubbles: true }))
  sel.dispatchEvent(new Event('change', { bubbles: true }))
}

function labelFor(sel: HTMLSelectElement): string {
  const aria = sel.getAttribute('aria-label')
  if (aria) return aria
  if (sel.id) {
    const l = document.querySelector(`label[for="${CSS.escape(sel.id)}"]`)
    if (l?.textContent) return l.textContent.trim()
  }
  const wrap = sel.closest('label')
  const txt = wrap?.childNodes[0]?.textContent?.trim()
  return txt || 'Choose'
}

const norm = (s: string) => s.toLowerCase().normalize('NFKD').replace(/[\u0300-\u036f]/g, '')

export default function SearchableSelects() {
  const [sel, setSel] = useState<HTMLSelectElement | null>(null)
  const [q, setQ] = useState('')
  const [hi, setHi] = useState(0)
  const input = useRef<HTMLInputElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const lastPointer = useRef(0)

  useEffect(() => {
    const open = (s: HTMLSelectElement) => { setQ(''); setHi(0); setSel(s) }
    const onPointer = (e: PointerEvent | MouseEvent | TouchEvent) => {
      const s = wanted(e.target)
      if (!s) return
      lastPointer.current = Date.now()
      e.preventDefault() // keep the phone's own wheel picker closed
      if (e.type !== 'touchstart') open(s)
    }
    const onTouchEnd = (e: TouchEvent) => {
      const s = wanted(e.target)
      if (!s) return
      e.preventDefault()
      open(s)
    }
    const onFocus = (e: FocusEvent) => {
      const s = wanted(e.target)
      if (s && Date.now() - lastPointer.current < 800) { s.blur(); open(s) }
    }
    const onKey = (e: KeyboardEvent) => {
      const s = wanted(e.target)
      if (s && (e.key === 'Enter' || e.key === ' ' || (e.altKey && e.key === 'ArrowDown'))) { e.preventDefault(); open(s) }
    }
    document.addEventListener('mousedown', onPointer, true)
    document.addEventListener('touchstart', onPointer, { capture: true, passive: false })
    document.addEventListener('touchend', onTouchEnd, { capture: true, passive: false })
    document.addEventListener('focusin', onFocus, true)
    document.addEventListener('keydown', onKey, true)
    return () => {
      document.removeEventListener('mousedown', onPointer, true)
      document.removeEventListener('touchstart', onPointer, true)
      document.removeEventListener('touchend', onTouchEnd, true)
      document.removeEventListener('focusin', onFocus, true)
      document.removeEventListener('keydown', onKey, true)
    }
  }, [])

  useEffect(() => {
    if (!sel) return
    // focusing inside the same tap keeps iPhone Safari willing to raise the keyboard
    input.current?.focus({ preventScroll: true })
    const t = setTimeout(() => input.current?.focus({ preventScroll: true }), 60)
    return () => clearTimeout(t)
  }, [sel])

  const all = useMemo(() => (sel ? optionsOf(sel) : []), [sel])
  const shown = useMemo(() => {
    const words = norm(q).split(/\s+/).filter(Boolean)
    if (!words.length) return all
    return all.filter(o => { const h = norm(`${o.label} ${o.group}`); return words.every(w => h.includes(w)) })
  }, [all, q])

  useEffect(() => { setHi(0) }, [q])
  useEffect(() => {
    list.current?.querySelector<HTMLElement>(`[data-i="${hi}"]`)?.scrollIntoView({ block: 'nearest' })
  }, [hi])

  if (!sel) return null
  const current = sel.value
  const close = () => { const s = sel; setSel(null); setTimeout(() => s?.focus({ preventScroll: true }), 0) }
  const choose = (o: Opt) => { if (o.disabled) return; pick(sel, o.value); setSel(null) }

  return (
    <div className="fixed inset-0 z-[2000] flex items-start justify-center bg-slate-900/40 p-3 pt-[max(1rem,env(safe-area-inset-top))] sm:pt-16"
      onMouseDown={e => e.target === e.currentTarget && close()}>
      <div role="dialog" aria-modal="true" aria-label={labelFor(sel)}
        className="card flex max-h-[80vh] w-full max-w-md flex-col overflow-hidden">
        <div className="flex items-center gap-2 border-b border-slate-100 p-3 dark:border-slate-700">
          <input ref={input} type="search" inputMode="search" autoFocus value={q} placeholder={`Search ${labelFor(sel).toLowerCase()}`}
            aria-label="Search the list" enterKeyHint="go" autoComplete="off" autoCorrect="off" spellCheck={false}
            className="input flex-1 text-base" data-native="1"
            onChange={e => setQ(e.target.value)}
            onKeyDown={e => {
              if (e.key === 'ArrowDown') { e.preventDefault(); setHi(h => Math.min(h + 1, shown.length - 1)) }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setHi(h => Math.max(h - 1, 0)) }
              else if (e.key === 'Enter') { e.preventDefault(); shown[hi] && choose(shown[hi]) }
              else if (e.key === 'Escape') { e.preventDefault(); close() }
            }} />
          <button type="button" className="rounded px-2 py-1 text-sm text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800" onClick={close}>Cancel</button>
        </div>
        <div ref={list} role="listbox" className="flex-1 overflow-y-auto overscroll-contain py-1">
          {shown.length === 0 && <p className="px-4 py-6 text-center text-sm text-slate-500">Nothing matches "{q}"</p>}
          {shown.map((o, i) => {
            const showGroup = o.group && (i === 0 || shown[i - 1].group !== o.group)
            return (
              <div key={`${o.value}-${i}`}>
                {showGroup && <div className="px-4 pb-1 pt-2 text-xs font-semibold uppercase text-slate-400">{o.group}</div>}
                <button type="button" role="option" aria-selected={o.value === current} data-i={i} disabled={o.disabled}
                  onMouseEnter={() => setHi(i)} onClick={() => choose(o)}
                  className={`flex w-full items-center justify-between gap-3 px-4 py-2.5 text-left text-sm
                    ${i === hi ? 'bg-brand-50 dark:bg-slate-800' : ''} ${o.disabled ? 'opacity-40' : ''}`}>
                  <span className={o.value === '' ? 'text-slate-400' : ''}>{o.label || '—'}</span>
                  {o.value === current && <span className="text-brand-600">✓</span>}
                </button>
              </div>
            )
          })}
        </div>
        <div className="border-t border-slate-100 px-4 py-2 text-xs text-slate-400 dark:border-slate-700">
          {shown.length} of {all.length}
        </div>
      </div>
    </div>
  )
}
