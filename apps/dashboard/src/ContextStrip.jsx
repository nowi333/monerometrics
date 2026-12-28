import { useTranslation } from 'react-i18next'
import InfoTooltip from './InfoTooltip'
import { ordinal } from './ordinal'

/** Seuils volontairement larges : on qualifie l'inhabituel, pas le bon ou le mauvais. */
function band(pct) {
  if (pct >= 90) return { key: 'high', color: 'var(--color-warn)' }
  if (pct <= 10) return { key: 'low', color: 'var(--color-warn)' }
  return null
}

// Meme carte sur tous les supports : libelle court en casse normale (les
// majuscules espacees passaient sur deux lignes sur telephone), « ? » colle au
// dernier mot, valeur en avant, precision discrete dessous.
function Cell({ label, value, sub, color, info }) {
  return (
    <div className="px-3 py-3 flex flex-col gap-1 min-w-0" style={{ background: 'var(--color-card)' }}>
      <div className="text-xs leading-tight" style={{ color: 'var(--color-dim)' }}>
        {label}{info ? <span className="whitespace-nowrap">{'\u00a0'}<InfoTooltip text={info} size={12} /></span> : null}
      </div>
      <div className="font-mono text-base font-semibold flex items-center gap-1.5 flex-wrap leading-tight"
        style={{ color: color || 'var(--color-text)' }}>{value}</div>
      {sub && <div className="text-[11px] leading-snug" style={{ color: 'var(--color-dim)' }}>{sub}</div>}
    </div>
  )
}

/**
 * Situe la valeur courante dans son propre historique.
 *
 * Le panneau ne l'affiche pas quand l'API renvoie `stats: null`, c'est-a-dire
 * quand la serie est trop courte : un percentile sur quelques points aurait
 * l'air autoritaire sans rien signifier.
 *
 * `points` : la serie est deja en %, sa variation s'exprime donc en points. Un
 * pourcentage de pourcentage affichait « +478 % » pour un aller-retour passe de
 * 2 a 11,6 %. `neutral` : ni hausse ni baisse n'est une bonne nouvelle.
 */
export default function ContextStrip({ stats, format = (v) => v, lowerIsBetter = false, neutral = false, points = false }) {
  const { t, i18n } = useTranslation()
  if (!stats || stats.percentile == null) return null

  const b = band(stats.percentile)
  const days = stats.span_days
  const span = days == null ? null
    : days >= 360 ? t('ctx.spanYear')
    : t('ctx.spanDays', { count: Math.max(1, Math.round(days)) })

  const change = points ? stats.change : stats.change_pct
  const changeText = change == null ? null
    : `${change > 0 ? '+' : ''}${points ? t('ctx.points', { value: change.toFixed(1) }) : `${change.toFixed(1)}%`}`
  const good = lowerIsBetter ? change <= 0 : change >= 0

  return (
    <div className="grid grid-cols-2 sm:grid-cols-[repeat(auto-fit,minmax(146px,1fr))] [&>*:last-child:nth-child(odd)]:col-span-2 sm:[&>*:last-child:nth-child(odd)]:col-span-1 gap-px mt-4 rounded-lg overflow-hidden border"
      style={{ background: 'var(--color-border)', borderColor: 'var(--color-border)' }}>
      <Cell
        label={t('ctx.percentile')}
        info={t('ctx.percentileInfo')}
        value={<>
          {ordinal(stats.percentile, i18n.language)}
          {b && <span className="text-[10px] font-medium px-1.5 py-0.5 rounded font-sans"
            style={{ background: 'color-mix(in srgb, var(--color-warn) 15%, transparent)', color: 'var(--color-warn)' }}>
            {t(`ctx.${b.key}`)}
          </span>}
        </>}
        sub={span ? t('ctx.percentileSub', { span }) : null}
        color={b ? b.color : null}
      />
      {stats.z_robust != null && (
        <Cell label={t('ctx.deviation')} info={t('ctx.deviationInfo')} value={`${stats.z_robust > 0 ? '+' : ''}${stats.z_robust.toFixed(1)}σ`}
          sub={t('ctx.deviationSub', { median: format(stats.median) })} />
      )}
      {change != null && (
        <Cell label={span ? t('ctx.changeOver', { span }) : t('ctx.change')} info={t('ctx.changeInfo')} value={changeText}
          sub={stats.first != null ? t('ctx.changeSub', { from: format(stats.first) }) : null}
          color={neutral ? null : good ? 'var(--color-success)' : 'var(--color-danger)'} />
      )}
      <Cell label={t('ctx.range')} info={t('ctx.rangeInfo')} value={format(stats.maximum)}
        sub={t('ctx.rangeSub', { min: format(stats.minimum) })} />
    </div>
  )
}
