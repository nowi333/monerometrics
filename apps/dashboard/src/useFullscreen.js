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
    // Neutralise tout ancetre qui creerait une couche (Safari en cree une pour
    // une simple animation d'opacite) : sinon la carte « fixe » reste sous la
    // barre de menu et sous les panneaux suivants.
    const ancestors = []
    for (let a = el.parentElement; a && a !== document.body; a = a.parentElement) {
      a.classList.add('mm-fs-ancestor'); ancestors.push(a)
    }
    document.documentElement.classList.add('mm-fs-open')
    el.scrollTop = 0
    const onKey = (e) => { if (e.key === 'Escape') setPseudoFs(false) }
    window.addEventListener('keydown', onKey)
    window.dispatchEvent(new Event('resize'))
    return () => {
      el.classList.remove(PSEUDO_FS_CLASS)
      ancestors.forEach(a => a.classList.remove('mm-fs-ancestor'))
      document.documentElement.classList.remove('mm-fs-open')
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
