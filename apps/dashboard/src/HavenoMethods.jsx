import i18n from './i18n'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { api } from './api'
import Panel from './Panel'
import { usePolledData } from './usePolledData'

const WINDOWS = ['90d', '180d', '1y', 'all']

export default function HavenoMethods() {
  const { t } = useTranslation()
  const [window, setWindow] = useState('180d')

  const { data, status } = usePolledData(
    () => api.havenoMethods(window),
    d => d && d.methods && d.methods.length > 0,
    [window],
    300000,
  )

  const wrap = (inner) => (
    <Panel
      title={t('haveno.methods.title')}
      info={t('info.havenoMethods')}
      subtitle={status === 'ok'
        ? t('haveno.methods.subtitle', { count: data.trades_total, source: data.spot_source || '—' })
        : t('haveno.methods.lead')}
      status={status}
      emptyText={t('haveno.methods.empty')}
      stateHeight={200}
      apiPath={`/haveno/methods?window=${window}&currency=USD`}
      control={
        <select value={window} onChange={e => setWindow(e.target.value)}
          className="bg-transparent border rounded px-3 py-1 text-sm shrink-0"
          style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}>
          {WINDOWS.map(w => <option key={w} value={w}>{w}</option>)}
        </select>
      }
    >{inner}</Panel>
  )

  if (status !== 'ok') return wrap(null)

  const span = Math.max(...data.methods.map(m => Math.abs(m.avg_premium_pct ?? 0)), 1)

  // Une ligne par moyen de paiement, lisible d'un coup d'oeil sur tous les
  // supports : le nom et sa nature a gauche, la prime en evidence a droite, puis
  // une barre proportionnelle a la prime avec le nombre de transactions et le
  // volume. Memes donnees que l'ancien tableau.
  const fmtVol = (v) => (v != null ? Math.round(v).toLocaleString(i18n.language) : '—')
  return wrap(
    <div>
      <div className="flex justify-between text-xs pb-2" style={{ color: 'var(--color-dim)' }}>
        <span>{t('haveno.methods.method')}</span>
        <span>{t('haveno.methods.premium')}</span>
      </div>
      <ul>
        {data.methods.map(m => {
          const p = m.avg_premium_pct ?? 0
          const color = m.reversible === true ? 'var(--color-danger)'
            : m.reversible === false ? 'var(--color-success)' : 'var(--color-dim)'
          const name = m.payment_method.replace(/_/g, ' ').toLowerCase()
          return (
            <li key={m.payment_method} className="py-2.5" style={{ borderTop: '1px solid var(--color-border)' }}>
              <div className="flex items-baseline justify-between gap-3">
                <div className="min-w-0 flex items-center gap-2 flex-wrap">
                  <span className="text-sm font-medium" style={{ color: 'var(--color-text)' }}>
                    {name.charAt(0).toUpperCase() + name.slice(1)}
                  </span>
                  {m.reversible != null && (
                    <span className="text-[10px] leading-none rounded-full px-1.5 py-0.5"
                      style={{ color, background: `color-mix(in srgb, ${color} 14%, transparent)` }}>
                      {m.reversible ? t('haveno.methods.reversible') : t('haveno.methods.final')}
                    </span>
                  )}
                </div>
                <span className="font-mono text-base font-semibold tabular-nums whitespace-nowrap" style={{ color }}>
                  {p > 0 ? '+' : ''}{p.toFixed(2)}%
                </span>
              </div>
              <div className="flex items-center gap-3 mt-1.5">
                <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: 'var(--color-bg)' }}>
                  <div className="h-full rounded-full" style={{
                    width: `${Math.max(2, (Math.abs(p) / span) * 100)}%`, background: color, opacity: 0.7,
                  }} />
                </div>
                <span className="font-mono text-[11px] tabular-nums whitespace-nowrap w-[9.5rem] text-right shrink-0" style={{ color: 'var(--color-dim)' }}>
                  {m.trades} {t('haveno.methods.trades').toLowerCase()} · {fmtVol(m.volume_xmr)} XMR
                </span>
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
