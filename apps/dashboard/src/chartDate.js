const LOCALES = { en: 'en-US', fr: 'fr-FR', es: 'es-ES' }

export function localeFor(lang) {
  return LOCALES[(lang || 'en').slice(0, 2)] || 'en-US'
}

// toLocaleString recree un Intl.DateTimeFormat a chaque appel : sur cinq ans de
// points (deux dates par point), cela pesait plusieurs centaines de
// millisecondes. Les formateurs sont crees une fois par langue et reutilises.
const cache = new Map()

function fmt(loc, opts) {
  const key = loc + JSON.stringify(opts)
  let f = cache.get(key)
  if (!f) { f = new Intl.DateTimeFormat(loc, opts); cache.set(key, f) }
  return f
}

export function makeDateFmt(lang) {
  const loc = localeFor(lang)
  const time = fmt(loc, { hour: '2-digit', minute: '2-digit' })
  const dayHour = fmt(loc, { weekday: 'short', hour: '2-digit' })
  const dayMonth = fmt(loc, { month: 'short', day: 'numeric' })
  const dayMonthHour = fmt(loc, { month: 'short', day: 'numeric', hour: 'numeric' })
  const monthYear = fmt(loc, { month: 'short', year: '2-digit' })
  const dayMonthYear = fmt(loc, { year: '2-digit', month: 'short', day: 'numeric' })
  const full = fmt(loc, { year: 'numeric', month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })
  return {
    time: (d) => time.format(d),
    dayHour: (d) => dayHour.format(d),
    dayMonth: (d) => dayMonth.format(d),
    dayMonthHour: (d) => dayMonthHour.format(d).replace(',', '').replace(/\s(AM|PM)/i, '$1'),
    monthYear: (d) => monthYear.format(d),
    dayMonthYear: (d) => dayMonthYear.format(d),
    full: (d) => full.format(d),
  }
}
