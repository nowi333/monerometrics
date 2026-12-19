import { useTranslation } from 'react-i18next'
import { api, timeAgo } from './api'
import InfoTooltip from './InfoTooltip'
import { usePolledData } from './usePolledData'

// Fond teinte des bandeaux : en clair, une nuance plus vive que la couleur du
// texte, sinon le melange avec le blanc tire vers le gris.
const tint = (tone) => tone.replace('--color-', '--tint-')

const COLOR = {
  ok: 'var(--color-success)',
  watch: 'var(--color-warn)',
  alert: 'var(--color-danger)',
}

/**
 * La reponse en une phrase a la question que le tableau de bord existe pour
 * trancher. Le verdict n'est jamais affiche seul : la ligne du dessous porte
 * les mesures qui l'ont produit, et l'infobulle les seuils, parce qu'un
 * verdict dont on ne peut pas verifier les seuils est une opinion.
 */
export default function StatusBanner() {
  const { t, i18n } = useTranslation()
  const { data, status } = usePolledData(() => api.status(), d => d && d.level, [], 60000, 0)

  // Meme carcasse que la carte reelle, aux memes tailles de texte : elle se
  // replie donc de la meme facon et reserve la bonne hauteur a toutes les
  // largeurs, au lieu de surgir apres coup et de decaler la page.
  const shell = (inner, tone) => (
    <div
      className="mb-6 rounded-2xl border px-4 py-3.5 sm:px-5 sm:py-4"
      style={{
        background: `linear-gradient(180deg, color-mix(in srgb, ${tint(tone)} var(--tint-status), var(--color-card)) 0%, color-mix(in srgb, ${tint(tone)} var(--tint-status-end), var(--color-card)) 100%)`,
        borderColor: `color-mix(in srgb, ${tone} 30%, var(--color-border))`,
      }}
    >{inner}</div>
  )

  if (status === 'loading') {
    const bar = (w) => (
      <span className="inline-block rounded" aria-hidden="true"
        style={{ width: w, height: '1em', background: 'var(--color-border)', opacity: 0.55 }} />
    )
    return shell(
      <div className="animate-pulse">
        <div className="flex items-center gap-3 flex-wrap text-lg sm:text-xl min-h-7">
          <span className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
            style={{ background: 'var(--color-border)' }} aria-hidden="true" />
          {bar('7.5em')}
        </div>
        <div className="mt-3 pt-3 border-t grid grid-cols-2 gap-x-4 gap-y-2 sm:flex sm:flex-wrap sm:gap-y-1 text-[11.5px] font-mono"
          style={{ borderColor: 'var(--color-border)' }}>
          {['13em', '16.5em', '18em', '14em'].map((w, i) => <span key={i}>{bar(w)}</span>)}
        </div>
      </div>,
      'var(--color-border-strong)',
    )
  }

  if (status !== 'ok') return null

  // Les valeurs et les seuils arrivent en chiffres : on les formule ici, dans
  // la langue du lecteur. Le texte anglais de l'API ne sert qu'en secours.
  const pct = (v) => `${Number(v).toFixed(1)}%`
  const display = (s) => {
    if (s.key === 'tip' && s.value == null) return t('status.unreachable')
    if (s.value == null) return s.display
    if (s.key === 'top_pool' || s.key === 'top2') return pct(s.value)
    if (s.key === 'reorgs') return s.value ? t('status.depth', { n: s.value, d: s.max_depth ?? 0 }) : t('status.none')
    if (s.key === 'tip') return timeAgo(s.value)
    return s.display
  }
  const threshold = (s) => {
    if (s.alert == null) return s.threshold
    if (s.key === 'top_pool' || s.key === 'top2') return t('status.th.share', { w: s.watch, a: s.alert })
    if (s.key === 'reorgs') return t('status.th.depth', { w: s.watch, a: s.alert })
    if (s.key === 'tip') return t('status.th.tip', { a: s.alert })
    return s.threshold
  }
  const seuils = data.signals.map(s => `${t(`status.sig.${s.key}`)}${i18n.language.startsWith('fr') ? ' : ' : ': '}${threshold(s)}`).join('\n')

  const tone = COLOR[data.chain === 'ok' && data.concentration === 'ok' ? 'ok' : (data.concentration === 'alert' || data.chain === 'alert' ? 'alert' : 'watch')]

  return shell(
    <>
      <div className="flex items-center gap-3 flex-wrap">
        <span className="inline-block w-2.5 h-2.5 rounded-full shrink-0"
          style={{ background: COLOR[data.chain], boxShadow: `0 0 0 4px color-mix(in srgb, ${COLOR[data.chain]} 18%, transparent)` }}
          aria-hidden="true" />
        <span className="text-lg sm:text-xl font-medium" style={{ color: 'var(--color-text)' }}>
          {t(`status.chain.${data.chain}`)}
        </span>
        <span style={{ color: 'var(--color-border-strong)' }}>·</span>
        {/* Le point d'interrogation reste solidaire du verdict : seul, il
            tombait sur une ligne a lui des que la largeur manquait. */}
        <span className="inline-flex items-center gap-2">
          <span className="text-lg sm:text-xl font-medium" style={{ color: COLOR[data.concentration] }}>
            {t(`status.conc.${data.concentration}`)}
          </span>
          <InfoTooltip text={`${t('status.info')}\n\n${seuils}`} size={14} />
        </span>
      </div>
      {/* Sur telephone, une grille de deux colonnes alignees (libelle au-dessus de
          la valeur) ; sur ordinateur, une seule ligne. */}
      <div className="mt-3 pt-3 border-t grid grid-cols-2 gap-x-4 gap-y-2 sm:flex sm:flex-wrap sm:gap-y-1 text-[11.5px] font-mono"
        style={{ color: 'var(--color-dim)', borderColor: `color-mix(in srgb, ${tone} 18%, var(--color-border))` }}>
        {data.signals.map(s => (
          <span key={s.key} className="flex flex-col sm:block min-w-0">
            <span>{t(`status.sig.${s.key}`)}</span>{' '}
            <span style={{ color: s.level === 'ok' ? 'var(--color-text-secondary)' : COLOR[s.level] }}>
              {display(s)}
            </span>
          </span>
        ))}
      </div>
    </>,
    tone,
  )
}
