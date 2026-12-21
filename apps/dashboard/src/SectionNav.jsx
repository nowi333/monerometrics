import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { scrollToSection } from './scrollToSection'

const SECTIONS = ['consensus', 'mining', 'crypto', 'network', 'market', 'thorchain']

/**
 * Sur près de neuf écrans de contenu, une barre discrète évite de faire
 * défiler à l'aveugle. Elle pose aussi de vraies ancres : un lien vers
 * #market amène directement au marché pair-à-pair.
 */
export default function SectionNav({ view }) {
  const { t } = useTranslation()
  const [active, setActive] = useState(null)
  const [hovered, setHovered] = useState(null)
  // Destination d'un clic en cours. Tant qu'elle est posee, l'observateur se
  // tait : sans cela, les sections traversees pendant le defilement
  // deplaceraient le trait au passage avant qu'il n'arrive a bon port.
  const goingTo = useRef(null)
  const release = useRef(null)
  // Sur telephone la barre deborde : un fondu sur le bord ou il reste des
  // onglets, et une seule fois par visite un leger aller-retour, suffisent a
  // montrer qu'on peut la faire glisser.
  const scroller = useRef(null)
  const [edges, setEdges] = useState({ left: false, right: false })

  useEffect(() => {
    const el = scroller.current
    if (view !== 'dashboard' || !el) return
    const update = () => setEdges({
      left: el.scrollLeft > 4,
      right: el.scrollLeft + el.clientWidth < el.scrollWidth - 4,
    })
    update()
    el.addEventListener('scroll', update, { passive: true })
    window.addEventListener('resize', update)
    let seen = false
    try { seen = sessionStorage.getItem('mm-nav-nudge') === '1' } catch { /* stockage indisponible */ }
    const calm = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    const timers = []
    if (!seen && !calm && el.scrollWidth > el.clientWidth + 4) {
      timers.push(setTimeout(() => {
        if (el.scrollLeft > 0) return
        el.scrollTo({ left: 36, behavior: 'smooth' })
        timers.push(setTimeout(() => el.scrollTo({ left: 0, behavior: 'smooth' }), 550))
        try { sessionStorage.setItem('mm-nav-nudge', '1') } catch { /* idem */ }
      }, 1200))
    }
    return () => {
      el.removeEventListener('scroll', update)
      window.removeEventListener('resize', update)
      timers.forEach(clearTimeout)
    }
  }, [view])

  useEffect(() => {
    if (view !== 'dashboard') return
    const els = SECTIONS.map(id => document.getElementById(id)).filter(Boolean)
    if (!els.length) return
    const obs = new IntersectionObserver(
      entries => {
        const seen = entries.filter(e => e.isIntersecting)
        if (!seen.length) return
        const id = seen[0].target.id
        if (goingTo.current) {
          if (id === goingTo.current) goingTo.current = null
          return
        }
        setActive(id)
      },
      { rootMargin: '-64px 0px -70% 0px' },
    )
    els.forEach(el => obs.observe(el))
    return () => {
      obs.disconnect()
      if (release.current) clearTimeout(release.current)
    }
  }, [view])

  if (view !== 'dashboard') return null

  const go = (e, id) => {
    e.preventDefault()
    // Le trait d'abord, le defilement ensuite : on souligne, on laisse une
    // image au navigateur pour le peindre, puis seulement la page bouge.
    setActive(id)
    goingTo.current = id
    window.history.replaceState(null, '', `#${id}`)
    if (release.current) clearTimeout(release.current)
    // Filet de securite : si la section visee ne declenche jamais
    // l'observateur, le trait resterait fige sur ce choix.
    release.current = setTimeout(() => { goingTo.current = null }, 4000)
    requestAnimationFrame(() => {
      scrollToSection(id)
    })
  }

  return (
    <nav
      className="sticky top-0 z-30 border-b"
      style={{
        background: 'color-mix(in srgb, var(--color-chrome) 88%, transparent)',
        borderColor: 'var(--color-border)',
        backdropFilter: 'blur(10px)',
      }}
      aria-label={t('nav.sections')}
    >
      {/* Le trait court d'un bord a l'autre ; seuls les liens restent alignes
          sur le contenu, comme l'en-tete et le pied de page. */}
      <div className="relative max-w-6xl mx-auto">
      <div ref={scroller} className="px-3 sm:px-6 overflow-x-auto flex gap-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden">
        {SECTIONS.map(id => (
          <a
            key={id}
            href={`#${id}`}
            onClick={e => go(e, id)}
            onMouseEnter={() => setHovered(id)}
            onMouseLeave={() => setHovered(prev => (prev === id ? null : prev))}
            className="px-3 py-2.5 text-xs whitespace-nowrap border-b-2 transition-colors"
            style={{
              color: active === id ? 'var(--color-text)' : 'var(--color-dim)',
              // Le survol s'annonce dans le meme orange, simplement eclairci :
              // la section ou l'on est garde le trait plein, celle que l'on
              // pointe n'en recoit qu'une esquisse.
              borderColor: active === id
                ? 'var(--color-accent)'
                : hovered === id
                  ? 'color-mix(in srgb, var(--color-accent) 45%, transparent)'
                  : 'transparent',
            }}
          >{t(`section.${id}`)}</a>
        ))}
      </div>
      {[['left', 'M7.5 3 4.5 6l3 3'], ['right', 'M4.5 3l3 3-3 3']].map(([side, d]) => (
        <div key={side} aria-hidden="true"
          className={`absolute inset-y-0 ${side === 'right' ? 'right-0' : 'left-0'} w-10 flex items-center pointer-events-none transition-opacity duration-300 ${side === 'right' ? 'justify-end pr-1' : 'justify-start pl-1'}`}
          style={{
            opacity: edges[side] ? 1 : 0,
            color: 'var(--color-dim)',
            background: `linear-gradient(to ${side === 'right' ? 'left' : 'right'}, var(--color-chrome) 35%, transparent)`,
          }}>
          <svg width="12" height="12" viewBox="0 0 12 12" fill="none">
            <path d={d} stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </div>
      ))}
      </div>
    </nav>
  )
}
