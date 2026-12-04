import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import Panel from './Panel'
import { api, timeAgo } from './api'
import { usePolledData } from './usePolledData'

/**
 * Veille des publications sur la cryptographie de Monero. Le worker releve les
 * sources toutes les dix minutes ; chaque article retenu est lu pour dire ce
 * qu'il change pour Monero, de « aucun » a « critique ».
 */
const PAGE = 5
const COLORS = ['var(--color-dim)', 'var(--color-success)', 'var(--color-warning)', '#fb923c', 'var(--color-danger)']

function pick(obj, lang) {
  if (!obj || typeof obj !== 'object') return ''
  return obj[lang] || obj.en || ''
}

function Tile({ label, children, onClick, active }) {
  const inner = <>
    <div className="text-[11px] uppercase tracking-[0.1em] group-hover:underline" style={{ color: 'var(--color-dim)' }}>{label}</div>
    <div className="mt-0.5 font-mono text-lg sm:text-xl" style={{ color: 'var(--color-text)' }}>{children}</div>
  </>
  const style = { background: 'var(--color-bg)', borderColor: active ? 'var(--color-accent)' : 'var(--color-border)' }
  // Une case n'est cliquable que si elle renvoie vers au moins un article.
  if (!onClick) return <div className="rounded-lg border px-3 py-2.5 sm:px-4" style={style}>{inner}</div>
  return (
    <button type="button" onClick={onClick} aria-pressed={active}
      className="group text-left rounded-lg border px-3 py-2.5 sm:px-4 cursor-pointer transition-colors bg-[var(--color-bg)] hover:bg-[var(--color-bg-elevated)]"
      style={{ borderColor: style.borderColor }}>{inner}</button>
  )
}

function Badge({ level, label }) {
  const c = COLORS[level] || COLORS[0]
  return (
    <span className="inline-block text-xs font-semibold px-2.5 py-0.5 rounded-full whitespace-nowrap"
      style={{ color: c, border: `1px solid ${c}` }}>{label}</span>
  )
}

function Paper({ p, lang, t, hl, dim }) {
  const family = pick(p.family, lang)
  const flag = pick(p.flag, lang)
  const c = COLORS[p.monero.level] || COLORS[0]
  return (
    <li data-paper={p.id} className="border-t transition-opacity" style={{ borderColor: 'var(--color-border)', opacity: dim ? 0.35 : 1 }}>
      <a href={p.url} target="_blank" rel="noopener noreferrer"
        className="group block py-4 -mx-2 px-2 rounded-md transition-colors hover:bg-[var(--color-bg)]"
        style={hl ? { background: 'var(--color-bg)', boxShadow: `inset 0 0 0 1px ${c}` } : undefined}>
      <div className="border-l-2 pl-3 sm:pl-4" style={{ borderColor: c }}>
        <div className="flex items-start justify-between gap-3">
          <span className="text-[15px] font-medium leading-snug group-hover:underline" style={{ color: 'var(--color-text)' }}>{p.title}</span>
          <Badge level={p.monero.level} label={t(`research.level.${p.monero.label}`)} />
        </div>
        <p className="text-sm leading-relaxed mt-1.5 max-w-[70ch]" style={{ color: 'var(--color-text-secondary)' }}>{pick(p.monero.text, lang)}</p>
        {flag && (
          <p className="text-xs leading-relaxed mt-2 rounded-md px-2.5 py-1.5 max-w-[70ch]"
            style={{ color: '#fb923c', background: 'rgba(251,146,60,0.08)' }}>⚠ {flag}</p>
        )}
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs mt-2" style={{ color: 'var(--color-dim)' }}>
          <span>{p.source}{p.ref ? ` ${p.ref}` : ''}</span>
          {p.date && <><span aria-hidden="true">·</span><span>{p.date}</span></>}
          {family && <><span aria-hidden="true">·</span><span>{family}</span></>}
        </div>
      </div>
      </a>
    </li>
  )
}

export default function ResearchWatch() {
  const { t, i18n } = useTranslation()
  const lang = (i18n.language || 'en').split('-')[0]
  const { data, status } = usePolledData(
    () => api.researchPapers().then(d => d && { ...d, age: d.checked_at ? Date.now() / 1000 - d.checked_at : null }),
    d => d && Array.isArray(d.papers), [], 120000)
  const s = data?.summary
  const [focus, setFocus] = useState(null)
  const [sort, setSort] = useState('risk')
  const [shown, setShown] = useState(PAGE)
  const papers = !data ? [] : sort === 'date'
    ? [...data.papers].sort((a, b) => (b.date || '').localeCompare(a.date || ''))
    : data.papers
  const listRef = useRef(null)
  const match = {
    touch: p => p.monero.level >= 2,
    break: p => p.practical_break,
  }
  const toggle = key => {
    // La surbrillance doit viser des articles visibles : on deplie jusqu'au dernier concerne.
    const last = papers.reduce((i, p, k) => (match[key](p) ? k : i), -1)
    if (focus !== key && last >= 0) setShown(n => Math.max(n, last + 1 + data.pending.length))
    setFocus(f => (f === key ? null : key))
  }
  const visible = papers.slice(0, Math.max(0, shown - (data?.pending.length || 0)))
  const rest = papers.length - visible.length
  useEffect(() => {
    if (!focus || !data) return
    const first = papers.find(match[focus])
    const el = first && listRef.current?.querySelector(`[data-paper="${CSS.escape(first.id)}"]`)
    el?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [focus]) // eslint-disable-line react-hooks/exhaustive-deps
  const broken = s?.practical_break
  const strip = broken
    ? { color: 'var(--color-danger)', background: 'var(--color-danger-bg)', border: 'var(--color-danger-border)' }
    : { color: 'var(--color-success)', background: 'var(--color-success-bg)', border: 'var(--color-success-border)' }

  return (
    <Panel
      title={t('research.title')}
      info={t('research.info')}
      subtitle={data ? t('research.subtitleChecked', { min: Math.round((data.interval_s || 600) / 60), ago: data.age != null ? timeAgo(Math.max(0, data.age)) : '-' }) : t('research.subtitle')}
      status={status === 'ok' && !data?.papers ? 'empty' : status}
      apiPath="/research/papers"
      control={data?.papers?.length > 1 && (
        <select value={sort} onChange={e => { setSort(e.target.value); setShown(PAGE) }} aria-label={t('research.sort')}
          className="bg-transparent border rounded px-3 py-1 text-sm"
          style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}>
          <option value="risk">{t('research.sortRisk')}</option>
          <option value="date">{t('research.sortDate')}</option>
        </select>
      )}
    >
      {data && <>
        {broken && (
          <div className="rounded-lg border px-3 py-2.5 sm:px-4 mb-3 text-sm font-semibold"
            style={{ background: strip.background, borderColor: strip.border, color: strip.color }}>
            {t('research.broken')}
          </div>
        )}

        <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 sm:gap-3 mb-1">
          <Tile label={t('research.papers')}>{s.papers}</Tile>
          <Tile label={t('research.sources')}>{t('research.feeds', { n: data.sources.length })}</Tile>
          <Tile label={t('research.touch')} active={focus === 'touch'}
            onClick={s.touch_ed25519 ? () => toggle('touch') : undefined}><span style={{ color: s.touch_ed25519 ? 'var(--color-warning)' : undefined }}>{s.touch_ed25519}</span></Tile>
          <Tile label={t('research.break')} active={focus === 'break'}
            onClick={broken ? () => toggle('break') : undefined}>
            <span style={{ color: broken ? 'var(--color-danger)' : 'var(--color-success)' }}>{broken ? t('research.yes') : t('research.none')}</span>
          </Tile>
        </div>

        <ul ref={listRef}>
          {data.pending.map(p => (
            <li key={p.id} className="border-t transition-opacity" style={{ borderColor: 'var(--color-border)', opacity: focus ? 0.35 : 1 }}>
              <a href={p.url} target="_blank" rel="noopener noreferrer"
                className="group block py-4 -mx-2 px-2 rounded-md transition-colors hover:bg-[var(--color-bg)]">
              <div className="border-l-2 border-dashed pl-3 sm:pl-4" style={{ borderColor: 'var(--color-accent)' }}>
                <div className="flex items-start justify-between gap-3">
                  <span className="text-[15px] font-medium leading-snug group-hover:underline"
                    style={{ color: 'var(--color-text)' }}>{p.title}</span>
                  <span className="inline-block text-xs px-2.5 py-0.5 rounded-full whitespace-nowrap"
                    style={{ color: 'var(--color-accent)', border: '1px dashed var(--color-accent)' }}>{t('research.pending')}</span>
                </div>
                <div className="text-xs mt-2" style={{ color: 'var(--color-dim)' }}>{p.source}</div>
              </div>
              </a>
            </li>
          ))}
          {visible.map(p => {
            const hl = focus ? match[focus](p) : false
            return <Paper key={p.id} p={p} lang={lang} t={t} hl={hl} dim={focus && !hl} />
          })}
        </ul>
        {rest > 0 && (
          <div className="flex justify-center pt-3 border-t" style={{ borderColor: 'var(--color-border)' }}>
            <button type="button" onClick={() => setShown(n => n + PAGE)}
              className="group inline-flex items-center gap-2 rounded-full border px-4 py-1.5 text-xs cursor-pointer transition-colors
                border-[var(--color-border-strong)] text-[var(--color-text-secondary)] hover:border-[var(--color-accent)] hover:text-[var(--color-accent)]">
              {t('research.more')}
              <span className="font-mono text-[11px] rounded-full px-1.5 transition-colors bg-[var(--color-bg)] group-hover:bg-[rgba(255,102,0,0.12)]">{rest}</span>
              <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true" className="transition-transform group-hover:translate-y-0.5">
                <path d="M3 4.5 6 7.5 9 4.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
          </div>
        )}
      </>}
    </Panel>
  )
}
