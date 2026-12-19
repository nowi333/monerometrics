import { useCallback, useEffect, useState } from 'react'

// Safari sur iPhone n'offre pas l'API Fullscreen pour un element autre qu'une
// video : requestFullscreen y est absent. On replie alors sur un plein ecran
// simule, la carte posee en position fixe par-dessus la page.
const native = (el) => el && (el.requestFullscreen || el.webkitRequestFullscreen)
const fsElement = () => document.fullscreenElement || document.webkitFullscreenElement

export const PSEUDO_FS_CLASS = 'mm-pseudo-fs'

export function useFullscreen(ref) {
  const [nativeFs, setNativeFs] = useState(false)
  const [pseudoFs, setPseudoFs] = useState(false)

  useEffect(() => {
    const onChange = () => setNativeFs(!!ref.current && fsElement() === ref.current)
    document.addEventListener('fullscreenchange', onChange)
    document.addEventListener('webkitfullscreenchange', onChange)
    return () => {
      document.removeEventListener('fullscreenchange', onChange)
      document.removeEventListener('webkitfullscreenchange', onChange)
    }
  }, [ref])

  useEffect(() => {
    const el = ref.current
    if (!el || !pseudoFs) return
    el.classList.add(PSEUDO_FS_CLASS)
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    const onKey = (e) => { if (e.key === 'Escape') setPseudoFs(false) }
    window.addEventListener('keydown', onKey)
    window.dispatchEvent(new Event('resize'))
    return () => {
      el.classList.remove(PSEUDO_FS_CLASS)
      document.body.style.overflow = prev
      window.removeEventListener('keydown', onKey)
      window.dispatchEvent(new Event('resize'))
    }
  }, [ref, pseudoFs])

  const toggle = useCallback(() => {
    const el = ref.current
    if (!el) return
    if (pseudoFs) { setPseudoFs(false); return }
    if (fsElement()) {
      (document.exitFullscreen || document.webkitExitFullscreen)?.call(document)
      return
    }
    const req = native(el)
    if (!req) { setPseudoFs(true); return }
    try {
      const p = req.call(el)
      if (p && typeof p.catch === 'function') p.catch(() => setPseudoFs(true))
    } catch {
      setPseudoFs(true)
    }
  }, [ref, pseudoFs])

  return [nativeFs || pseudoFs, toggle]
}
