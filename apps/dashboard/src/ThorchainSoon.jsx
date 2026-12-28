import { useTranslation } from 'react-i18next'
import Panel from './Panel'
import { api, timeAgo } from './api'
import { usePolledData } from './usePolledData'

/**
 * Section THORChain avant l'activation de XMR : ce qui va etre mesure, et une
 * liste de verification en direct de l'integration (pool, vault, echanges).
 */
const Node = ({ label, sub, accent }) => (
  <div
    className="flex flex-col items-center justify-center rounded-full w-16 h-16 sm:w-20 sm:h-20 shrink-0 border-2"
    style={{
      borderColor: accent ? 'var(--color-accent)' : 'var(--color-border-strong)',
      background: 'var(--color-bg-elevated)',
    }}
  >
    <span className="text-sm sm:text-base font-semibold" style={{ color: accent ? 'var(--color-accent)' : 'var(--color-text)' }}>{label}</span>
    <span className="text-[10px]" style={{ color: 'var(--color-dim)' }}>{sub}</span>
  </div>
)

const Flow = ({ reverse }) => (
  <div className="relative flex-1 h-0.5 min-w-6 overflow-hidden" style={{ background: 'var(--color-border-strong)' }}>
    <span className={`tc-flow absolute inset-y-0 w-1/3 ${reverse ? 'tc-rev' : ''}`}
      style={{ background: 'linear-gradient(90deg, transparent, var(--color-accent), transparent)' }} />
  </div>
)

// « 17 h 40 min » : lisible dans les trois langues sans traduction.
function duration(sec) {
  const h = Math.floor(sec / 3600)
  const m = Math.floor((sec % 3600) / 60)
  return h ? `${h} h ${String(m).padStart(2, '0')} min` : `${m} min`
}

const WATCH = ['volume', 'netflow', 'depth', 'cost', 'large', 'health']

const ST = {
  done: { c: 'var(--color-success)', bg: 'var(--color-success-bg)', b: 'var(--color-success-border)' },
  now: { c: 'var(--color-accent)', bg: 'rgba(255,102,0,0.10)', b: 'var(--color-accent)' },
  halted: { c: 'var(--color-warn)', bg: 'color-mix(in srgb, var(--color-warn) 12%, transparent)', b: 'var(--color-warn)' },
  next: { c: 'var(--color-dim)', bg: 'transparent', b: 'var(--color-border-strong)' },
}

// Une etape de la feuille de route : pastille, titre, mesure et barre si on en a une.
function Step({ i, state, title, meta, bar, unseen, children }) {
  const { t } = useTranslation()
  const s = ST[state]
  return (
    <li className="relative pl-10 pb-4 last:pb-0">
      <span className="absolute left-[13px] top-7 bottom-0 w-px last:hidden" style={{ background: 'var(--color-border)' }} aria-hidden="true" />
      <span className="absolute left-0 top-0 w-7 h-7 rounded-full inline-flex items-center justify-center text-xs font-semibold"
        style={{ color: s.c, background: s.bg, border: `1.5px ${state === 'next' ? 'dashed' : 'solid'} ${s.b}` }} aria-hidden="true">
        {state === 'done' ? '✓' : state === 'halted' ? '⏸\uFE0E' : i}
      </span>
      <div className="flex flex-wrap items-baseline gap-x-2">
        <span className="text-sm font-medium" style={{ color: state === 'next' ? 'var(--color-text-secondary)' : 'var(--color-text)' }}>{title}</span>
        <span className="text-[10px] uppercase tracking-wide" style={{ color: s.c }}>{t(unseen && state !== 'halted' ? 'thorchain.unseen' : `thorchain.${state}`)}</span>
      </div>
      {meta && <div className="text-xs mt-0.5" style={{ color: 'var(--color-dim)' }}>{meta}</div>}
      {bar != null && (
        <div className="h-1.5 rounded-full mt-1.5 max-w-xs overflow-hidden" style={{ background: 'var(--color-border)' }}>
          <div className="h-full rounded-full" style={{ width: `${Math.min(100, Math.max(2, bar * 100))}%`, background: s.c }} />
        </div>
      )}
      {children}
    </li>
  )
}

const vnum = v => String(v || '').split('.').map(Number)
const vge = (a, b) => { const x = vnum(a), y = vnum(b); for (let i = 0; i < 3; i++) { if ((x[i] || 0) !== (y[i] || 0)) return (x[i] || 0) > (y[i] || 0) } return true }
const atLeast = (versions, cur) => versions ? Object.entries(versions).reduce((a, [v, c]) => a + (vge(v, cur) ? c : 0), 0) : null

export default function ThorchainSoon() {
  const { t, i18n } = useTranslation()
  const { data } = usePolledData(
    // L'age se calcule a la reception : Date.now() n'a pas sa place dans le rendu.
    () => api.thorchainStatus().then(d => d && { ...d, received: Date.now(), age: d.checked_at ? Date.now() / 1000 - d.checked_at : null }),
    d => d && d.source, [], 300000)
  const lang = i18n.language
  const pool = data?.pool
  const up = data?.upgrade
  const nodes = data?.nodes
  const ago = data?.age != null ? timeAgo(Math.max(0, data.age)) : null
  const total = nodes?.active || 0
  const q = nodes?.quorum || 0

  // Chaque etape est faite si elle-meme ou une suivante l'est : un vault publie
  // prouve que la chaine a ete activee, meme si on a rate le vote.
  // Ordre officiel (annonce 3.22 de THORChain) : les noeuds lancent leur scanner
  // XMR, puis votent EnableMonovaultKeygen (2/3), puis le vault est cree a un
  // churn suivant, puis la tresorerie amorce la liquidite. Le scanner d'un noeud
  // n'est pas visible on-chain : seul le vote le confirme.
  const kv = nodes?.keygen_votes || 0
  const voted = !!data?.keygen_enabled || (!!q && kv >= q)
  const raw = [!!up?.active, voted, voted, !!data?.inbound_address, !!data?.live]
  const done = raw.map((_, i) => raw.slice(i).some(Boolean))
  const cur = done.indexOf(false)
  // Les reglages du reseau qui arretent Monero, quel que soit l'avancement des votes.
  const halts = Object.entries(data?.mimir || {})
    .filter(([k, v]) => k.toUpperCase().startsWith('HALT') && Number(v) > 0).map(([k]) => k)
  const scannerHalted = !data?.live && halts.some(k => k.toUpperCase() === 'HALTSCANNERXMR')
  // Le scanner et le vote avancent ensemble : les deux sont en cours. Un scanner
  // que le reseau a arrete n'est pas « fait », meme si le vote est passe.
  const state = i => (i === 1 && scannerHalted ? 'halted' : done[i] ? 'done' : i === cur || (cur === 1 && i === 2) ? 'now' : 'next')
  const fmt = n => Number(n).toLocaleString(lang)

  const steps = [
    {
      title: t('thorchain.s.upgrade', { name: up?.active ? up.current : up?.name || '3.22.0' }),
      meta: up?.active
        ? t('thorchain.s.upgradeDone', { n: atLeast(nodes?.versions, up.current) ?? '?', total: total || '?', name: up.current })
        : up?.approved ? t('thorchain.s.upgradeVote', { pct: fmt(up.approved_percent) }) : null,
      extra: up && !up.active && up.height && (
        <div className="text-xs mt-1" style={{ color: 'var(--color-text-secondary)' }}>
          {t('thorchain.upgradeAt', { height: up.height.toLocaleString(lang) })} · {up.eta && up.eta * 1000 > (data?.received || 0)
            ? t('thorchain.upgradeIn', { time: duration(up.eta - data.received / 1000), when: new Date(up.eta * 1000).toLocaleString(lang, { weekday: 'short', hour: '2-digit', minute: '2-digit' }) })
            : t('thorchain.upgradeSoon')}
        </div>
      ),
    },
    { title: t('thorchain.s.scanner'), meta: t('thorchain.s.scannerMeta'), unseen: true },
    {
      title: t('thorchain.s.keygen'),
      meta: total ? t('thorchain.s.keygenMeta', { n: kv, q, total }) : null,
      bar: total ? kv / q : null,
    },
    {
      title: t('thorchain.s.vault'),
      meta: data?.inbound_address ? t('thorchain.s.vaultMeta', { n: nodes?.xmr_observing || 0, total }) : t('thorchain.s.vaultWait'),
    },
    { title: t('thorchain.s.pool'), meta: pool ? t('thorchain.s.poolMeta', { xmr: pool.xmr_depth.toLocaleString(lang, { maximumFractionDigits: 1 }) }) : null },
  ]

  return (
    <Panel
      title={t('thorchain.title')}
      apiPath="/thorchain/status"
      control={
        <span className="text-xs font-semibold px-2 py-1 rounded-full uppercase tracking-wide"
          style={{ color: 'var(--color-accent)', border: '1px solid var(--color-accent)' }}>
          {data?.live ? t('thorchain.live') : t('thorchain.stepOf', { n: Math.max(1, cur + 1), total: steps.length })}
        </span>
      }
    >
      <style>{`
        @keyframes tc-flow { from { transform: translateX(-100%) } to { transform: translateX(300%) } }
        .tc-flow { animation: tc-flow 2.4s linear infinite }
        .tc-rev { animation-direction: reverse; animation-delay: -1.2s }
        @media (prefers-reduced-motion: reduce) { .tc-flow { animation: none; display: none } }
      `}</style>

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-6">
        <div className="lg:col-span-2">
          <div className="flex items-center gap-2 sm:gap-3 max-w-xs my-2" aria-hidden="true">
            <Node label="BTC" sub="native" />
            <Flow />
            <Node label="RUNE" sub="pool" />
            <Flow reverse />
            <Node label="XMR" sub="native" accent />
          </div>
          <p className="text-sm leading-relaxed mt-3" style={{ color: 'var(--color-text-secondary)' }}>{t('thorchain.lead2')}</p>
          <p className="text-xs mt-4 mb-2" style={{ color: 'var(--color-dim)' }}>{t('thorchain.watchLead')}</p>
          <ul className="flex flex-wrap gap-1.5">
            {WATCH.map(k => (
              <li key={k} title={t(`thorchain.w.${k}Desc`)} className="text-xs px-2.5 py-1 rounded-full border"
                style={{ borderColor: 'var(--color-border)', color: 'var(--color-text-secondary)' }}>{t(`thorchain.w.${k}`)}</li>
            ))}
          </ul>
        </div>

        <div className="order-first lg:order-none lg:col-span-3 rounded-md border p-4" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg-elevated)' }}>
          <h4 className="text-xs uppercase tracking-wide mb-4" style={{ color: 'var(--color-dim)' }}>{t('thorchain.statusTitle')}</h4>
          {!data?.live && data?.halted && halts.length > 0 && (
            <p className="text-sm leading-relaxed rounded-md border px-3 py-2 mb-4" role="status"
              style={{ borderColor: 'color-mix(in srgb, var(--color-warn) 45%, var(--color-border))', background: 'color-mix(in srgb, var(--color-warn) 10%, transparent)', color: 'var(--color-text-secondary)' }}>
              <strong style={{ color: 'var(--color-warn)' }}>{t('thorchain.pausedTitle')}</strong>{' '}
              {t('thorchain.paused')} <span className="font-mono text-xs break-words">{halts.join(', ')}</span>
            </p>
          )}
          <ol>
            {steps.map((s, i) => (
              <Step key={i} i={i + 1} state={state(i)} unseen={s.unseen && state(i) !== 'done'} title={s.title} meta={s.meta} bar={state(i) === 'done' ? null : s.bar}>{s.extra}</Step>
            ))}
          </ol>
          <p className="text-xs mt-4" style={{ color: 'var(--color-dim)' }}>
            {data?.source === 'thornode'
              ? t('thorchain.checked', { ago, count: data.chains_live.length })
              : t('thorchain.unavailable')}
          </p>
        </div>
      </div>

      <p className="text-xs mt-4 leading-relaxed" style={{ color: 'var(--color-dim)' }}>{t('thorchain.footer2')}</p>
    </Panel>
  )
}
