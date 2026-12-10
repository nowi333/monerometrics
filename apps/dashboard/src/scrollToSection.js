// Amene une section en haut de l'ecran et l'y garde le temps que la page se
// stabilise.
//
// Les panneaux ne se montent qu'a l'approche (Deferred) et leur hauteur reelle
// differe de la reserve, surtout en mobile. Pendant et juste apres le
// defilement, ceux qui se montent au-dessus de la cible la deplacent : un
// simple scrollIntoView s'arrete a l'ancienne position et affiche une autre
// section. On verifie donc la position de la cible a intervalles courts et on
// la recale tant que la page bouge.
const TICK_MS = 100
const SETTLE_MS = 800
const MAX_MS = 5000
const USER_EVENTS = ['wheel', 'touchstart', 'keydown', 'mousedown']

let cancelCurrent = null

export function scrollToSection(id, { smooth = true } = {}) {
  const el = document.getElementById(id)
  if (!el) return
  if (cancelCurrent) cancelCurrent()

  // Un long defilement doux traverse des dizaines de panneaux qui se montent en
  // route : au-dela de deux ecrans on saute, on ne glisse que vers les
  // sections proches.
  const far = Math.abs(el.getBoundingClientRect().top) > window.innerHeight * 2
  const behavior = smooth && !far ? 'smooth' : 'auto'
  el.scrollIntoView({ behavior, block: 'start' })

  // Ou la section doit se poser : sous la barre collante, que compense son
  // scroll-margin-top.
  const target = parseFloat(getComputedStyle(el).scrollMarginTop) || 0
  const started = Date.now()
  let lastTop = null
  let stillSince = Date.now()

  const timer = setInterval(() => {
    const top = el.getBoundingClientRect().top
    const atBottom = window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2
    if (lastTop === null || Math.abs(top - lastTop) > 1) stillSince = Date.now()
    lastTop = top
    const moving = Date.now() - stillSince < 150
    // Pendant un glissement doux, la cible se rapproche : on ne le coupe pas.
    if (!moving && Math.abs(top - target) > 2 && !atBottom) {
      el.scrollIntoView({ behavior: 'auto', block: 'start' })
      stillSince = Date.now()
    }
    if (Date.now() - stillSince > SETTLE_MS || Date.now() - started > MAX_MS) stop()
  }, TICK_MS)

  function stop() {
    clearInterval(timer)
    for (const ev of USER_EVENTS) window.removeEventListener(ev, stop)
    if (cancelCurrent === stop) cancelCurrent = null
  }
  // Le visiteur reprend la main : on ne le ramene pas de force.
  for (const ev of USER_EVENTS) window.addEventListener(ev, stop, { passive: true })
  cancelCurrent = stop
}
