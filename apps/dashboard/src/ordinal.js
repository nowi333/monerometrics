const EN = new Intl.PluralRules('en', { type: 'ordinal' })
const EN_SUFFIX = { one: 'st', two: 'nd', few: 'rd', other: 'th' }

const ORD = {
  en: (n) => `${n}${EN_SUFFIX[EN.select(n)]}`,
  fr: (n) => (n === 1 ? '1er' : `${n}e`),
  es: (n) => `${n}º`,
}

/** Rang lisible dans la langue de la page : 1st, 22nd, 1er, 22e, 1º. */
export function ordinal(n, lang) {
  return (ORD[(lang || 'en').slice(0, 2)] || ORD.en)(n)
}
