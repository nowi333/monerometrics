import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { API_BASE } from './api'
import ShowMore from './ShowMore'

/**
 * Page « Alerts » : dernieres alertes, flux RSS et inscription d'un webhook.
 * Les alertes sont ecrites par le worker ; la page ne fait que les lire, et
 * poster une inscription quand le visiteur le demande.
 */
// Ce que le visiteur copie pointe toujours vers l'API publique ; les appels de
// la page passent par API_BASE (l'onion sert l'API sous /api).
const API = 'https://api.monerometrics.net'
const KINDS = ['reorg', 'orphans', 'pool_share', 'nakamoto', 'research']
const card = { background: 'var(--color-card)', borderColor: 'var(--color-border)' }
const SEV = { critical: 'var(--color-danger)', warning: 'var(--color-accent)', info: 'var(--color-dim)' }

const ICON = {
  reorg: <><circle cx="6" cy="5" r="2" /><circle cx="6" cy="19" r="2" /><circle cx="18" cy="7" r="2" /><path d="M6 7v10" /><path d="M18 9c0 5-6 4-11.5 8.5" /></>,
  orphans: <><rect x="2" y="13" width="8" height="8" rx="1.5" /><rect x="14" y="13" width="8" height="8" rx="1.5" /><path d="M10 17h4" /><rect x="14" y="2" width="8" height="8" rx="1.5" strokeDasharray="2.5 2" /></>,
  pool_share: <><path d="M21 12A9 9 0 1 1 12 3v9z" /><path d="M15 3.5A9 9 0 0 1 20.5 9H15z" /></>,
  nakamoto: <><path d="M12 3v18M7 21h10M5 7h14" /><path d="M5 7l-3 6a3 3 0 0 0 6 0zM19 7l-3 6a3 3 0 0 0 6 0z" /></>,
  research: <><rect x="4" y="11" width="16" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
}

const VERIFY = `import hashlib, hmac

def verify(secret: str, raw_body: bytes, header: str) -> bool:
    expected = 'sha256=' + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)

# header = request.headers['X-Monerometrics-Signature']`

function Copy({ text }) {
  const { t } = useTranslation()
  const [done, setDone] = useState(false)
  return (
    <button type="button" className="text-xs font-mono hover:opacity-80 shrink-0"
      style={{ color: done ? 'var(--color-success)' : 'var(--color-accent)' }}
      onClick={async () => {
        try { await navigator.clipboard.writeText(text); setDone(true); setTimeout(() => setDone(false), 1500) } catch { /* refuse */ }
      }}>
      {done ? t('build.copied') : t('build.copy')}
    </button>
  )
}

function Mono({ text }) {
  return (
    <div className="flex items-center gap-3 rounded-md border px-3 py-2 min-w-0" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)' }}>
      <code className="text-xs sm:text-[13px] font-mono break-all flex-1 min-w-0" style={{ color: 'var(--color-text)' }}>{text}</code>
      <Copy text={text} />
    </div>
  )
}

function ago(iso, t) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000)
  if (s < 3600) return t('alerts.agoMin', { n: Math.max(1, Math.round(s / 60)) })
  if (s < 86400) return t('alerts.agoH', { n: Math.round(s / 3600) })
  return t('alerts.agoD', { n: Math.round(s / 86400) })
}

// Les cinq dernieres, puis dix de plus a chaque clic.
const FIRST = 5
const PAGE = 10

function Feed() {
  const { t } = useTranslation()
  const [kind, setKind] = useState('')
  const [state, setState] = useState({ status: 'loading', alerts: [] })
  const [shown, setShown] = useState(FIRST)
  useEffect(() => {
    let live = true
    fetch(`${API_BASE}/alerts?limit=200${kind ? `&kind=${kind}` : ''}`)
      .then(r => (r.ok ? r.json() : Promise.reject(r.status)))
      .then(j => live && setState({ status: 'ok', alerts: Array.isArray(j.alerts) ? j.alerts : [] }))
      .catch(() => live && setState({ status: 'error', alerts: [] }))
    return () => { live = false }
  }, [kind])

  return (
    <section className="rounded-lg border p-4 sm:p-6" style={card}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>{t('alerts.latest')}</h2>
        <div className="flex flex-wrap gap-1.5">
          {['', ...KINDS].map(k => (
            <button key={k || 'all'} type="button" onClick={() => { if (k !== kind) { setKind(k); setShown(FIRST); setState(s => ({ ...s, status: 'loading' })) } }}
              className="text-xs px-2.5 py-1 rounded-full border"
              style={{ borderColor: kind === k ? 'var(--color-accent)' : 'var(--color-border)', color: kind === k ? 'var(--color-accent)' : 'var(--color-text-secondary)' }}>
              {k ? t(`alerts.kind.${k}`) : t('alerts.all')}
            </button>
          ))}
        </div>
      </div>
      {state.status === 'loading' && <p className="text-sm mt-4" style={{ color: 'var(--color-dim)' }}>{t('state.loading')}</p>}
      {state.status === 'error' && <p className="text-sm mt-4" style={{ color: 'var(--color-dim)' }}>{t('alerts.error')}</p>}
      {state.status === 'ok' && state.alerts.length === 0 && (
        <p className="text-sm mt-4 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>{t('alerts.empty')}</p>
      )}
      <ul className="mt-4 space-y-2">
        {state.alerts.slice(0, shown).map(a => (
          <li key={a.id} id={`alert-${a.id}`} className="rounded-md border p-3" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg-elevated)' }}>
            <div className="flex flex-wrap items-center gap-2 text-[11px] uppercase tracking-wide">
              <span className="font-semibold" style={{ color: SEV[a.severity] || 'var(--color-dim)' }}>{t(`alerts.sev.${a.severity}`, a.severity)}</span>
              <span style={{ color: 'var(--color-dim)' }}>{t(`alerts.kind.${a.kind}`, a.kind)}</span>
              <span className="ml-auto normal-case tracking-normal" style={{ color: 'var(--color-dim)' }}>{ago(a.created_at, t)}</span>
            </div>
            <p className="text-sm font-medium mt-1" style={{ color: 'var(--color-text)' }}>{a.title}</p>
            <p className="text-xs mt-1 leading-relaxed" style={{ color: 'var(--color-text-secondary)' }}>{a.body}</p>
            {a.kind === 'research' && a.data?.paper_url && /^https:\/\//.test(a.data.paper_url) && (
              <a href={a.data.paper_url} target="_blank" rel="noopener noreferrer" className="text-xs mt-1 inline-block" style={{ color: 'var(--color-accent)' }}>{t('alerts.readPaper')}</a>
            )}
          </li>
        ))}
      </ul>
      {state.status === 'ok' && <div className="mt-3"><ShowMore rest={state.alerts.length - shown} onClick={() => setShown(n => n + PAGE)} /></div>}
    </section>
  )
}

function Webhook() {
  const { t } = useTranslation()
  const [url, setUrl] = useState('')
  const [kinds, setKinds] = useState(KINDS)
  const [state, setState] = useState({ status: 'idle' })
  const toggle = k => setKinds(ks => (ks.includes(k) ? ks.filter(x => x !== k) : [...ks, k]))
  const submit = async e => {
    e.preventDefault()
    if (!kinds.length) return
    setState({ status: 'sending' })
    try {
      const r = await fetch(`${API_BASE}/alerts/webhooks`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ url: url.trim(), kinds }),
      })
      const j = await r.json().catch(() => ({}))
      if (!r.ok) throw new Error(r.status === 422 ? t('alerts.hook.invalid') : r.status === 503 ? t('alerts.hook.full') : r.status === 429 ? t('alerts.hook.slow') : t('alerts.hook.failed'))
      setState({ status: 'ok', hook: j })
    } catch (err) {
      setState({ status: 'error', message: err instanceof TypeError ? t('alerts.hook.failed') : err.message })
    }
  }

  return (
    <section className="rounded-lg border p-4 sm:p-6" style={card}>
      <h2 className="text-lg font-semibold" style={{ color: 'var(--color-text)' }}>{t('alerts.hook.title')}</h2>
      <p className="text-sm mt-1 leading-relaxed" style={{ color: 'var(--color-text-secondary)', maxWidth: '62ch' }}>{t('alerts.hook.lead')}</p>
      {state.status === 'ok' ? (
        <div className="mt-4 space-y-3">
          <p className="text-sm font-medium" style={{ color: 'var(--color-success)' }}>{t('alerts.hook.done')}</p>
          <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>{t('alerts.hook.secret')}</p>
          <Mono text={state.hook.secret} />
          <p className="text-xs" style={{ color: 'var(--color-text-secondary)' }}>{t('alerts.hook.token')}</p>
          <Mono text={`curl -X DELETE ${API}/alerts/webhooks/${state.hook.id} -H 'Authorization: Bearer ${state.hook.delete_token}'`} />
        </div>
      ) : (
        <form onSubmit={submit} className="mt-4 space-y-3">
          <input type="url" required inputMode="url" placeholder="https://example.com/monero-alerts" value={url}
            onChange={e => setUrl(e.target.value)} aria-label={t('alerts.hook.url')}
            className="w-full rounded-md border px-3 py-2 text-sm font-mono"
            style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)', color: 'var(--color-text)' }} />
          <fieldset className="flex flex-wrap gap-x-4 gap-y-2">
            <legend className="sr-only">{t('alerts.hook.kinds')}</legend>
            {KINDS.map(k => (
              <label key={k} className="inline-flex items-center gap-2 text-sm" style={{ color: 'var(--color-text-secondary)' }}>
                <input type="checkbox" checked={kinds.includes(k)} onChange={() => toggle(k)} style={{ accentColor: 'var(--color-accent)' }} />
                {t(`alerts.kind.${k}`)}
              </label>
            ))}
          </fieldset>
          <div className="flex flex-wrap items-center gap-3">
            <button type="submit" disabled={state.status === 'sending' || !kinds.length}
              className="rounded-md px-4 py-2 text-sm font-semibold disabled:opacity-50"
              style={{ background: 'var(--color-accent)', color: '#111' }}>
              {state.status === 'sending' ? t('alerts.hook.sending') : t('alerts.hook.submit')}
            </button>
            {state.status === 'error' && <span className="text-xs" style={{ color: SEV.critical }}>{state.message}</span>}
          </div>
          <p className="text-xs" style={{ color: 'var(--color-dim)' }}>{t('alerts.hook.rules')}</p>
        </form>
      )}
      <details className="mt-5">
        <summary className="text-sm cursor-pointer" style={{ color: 'var(--color-accent)' }}>{t('alerts.hook.verify')}</summary>
        <pre className="mt-2 p-3 rounded-md border text-xs overflow-x-auto font-mono" style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg)', color: 'var(--color-text)' }}><code>{VERIFY}</code></pre>
      </details>
    </section>
  )
}

export default function Alerts() {
  const { t } = useTranslation()
  const rss = `${API}/alerts/rss`
  return (
    <div className="space-y-5">
      <section className="rounded-lg border p-5 sm:p-8 relative overflow-hidden" style={card}>
        <div aria-hidden="true" className="pointer-events-none absolute -top-32 -right-28 w-[28rem] h-[28rem]"
          style={{ background: 'radial-gradient(closest-side, color-mix(in srgb, var(--color-accent) 14%, transparent), transparent)' }} />
        <div className="relative">
          <h1 className="text-2xl sm:text-3xl font-semibold" style={{ color: 'var(--color-text)' }}>{t('alerts.title')}</h1>
          <p className="text-sm sm:text-base mt-2 leading-relaxed" style={{ color: 'var(--color-text-secondary)', maxWidth: '62ch' }}>{t('alerts.lead')}</p>
          <ul className="mt-5 grid grid-cols-2 sm:grid-cols-6 lg:grid-cols-5 gap-2">
            {KINDS.map((k, i) => (
              <li key={k} className={`rounded-md border p-3 ${i === KINDS.length - 1 ? 'col-span-2' : ''} ${i < 3 ? 'sm:col-span-2' : 'sm:col-span-3'} lg:col-span-1`} style={{ borderColor: 'var(--color-border)', background: 'var(--color-bg-elevated)' }}>
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="var(--color-accent)" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{ICON[k]}</svg>
                <p className="text-sm font-medium mt-2" style={{ color: 'var(--color-text)' }}>{t(`alerts.kind.${k}`)}</p>
                <p className="text-xs mt-0.5 leading-snug" style={{ color: 'var(--color-text-secondary)' }}>{t(`alerts.rule.${k}`)}</p>
              </li>
            ))}
          </ul>
          <div className="mt-5">
            <p className="text-xs uppercase tracking-wide mb-1.5" style={{ color: 'var(--color-dim)' }}>{t('alerts.rss')}</p>
            <Mono text={rss} />
          </div>
        </div>
      </section>
      <Feed />
      <Webhook />
    </div>
  )
}
