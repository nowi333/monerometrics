import { useState, useEffect, useRef, lazy, Suspense } from 'react'
import { useTranslation } from 'react-i18next'
import Logo from './Logo'
import ThemeToggle from './ThemeToggle'
import LanguageSwitcher from './LanguageSwitcher'
import KPICards from './KPICards'
import ChainForkVisualizer from './ChainForkVisualizer'
import RefreshBadge from './RefreshBadge'
import BlockDeepLink from './BlockDeepLink'
import StatusBanner from './StatusBanner'
import NewsBanner from './NewsBanner'
// Bandeau d'actualites coupe temporairement : repasser a true pour le remettre.
const NEWS_BANNER = false
import SectionNav from './SectionNav'
import Freshness from './Freshness'
import ErrorBoundary from './ErrorBoundary'
import { scrollToSection } from './scrollToSection'

const Documentation = lazy(() => import('./Documentation'))
const Build = lazy(() => import('./Build'))
const Alerts = lazy(() => import('./Alerts'))

// La vue est portee par le chemin : /docs, /build, /alerts, sinon le tableau de bord.
function viewFromPath() {
  const p = window.location.pathname.replace(/^\/(fr|es)(?=\/|$)/, '').replace(/\/$/, '')
  return p === '/docs' ? 'docs' : p === '/build' ? 'build' : p === '/alerts' ? 'alerts' : 'dashboard'
}
// Chaque panneau garde son propre fichier, mais tous sont recuperes en tache de
// fond une fois la page affichee : en defilant, le code est deja la.
const panelLoaders = {
  OrphansTable: () => import('./OrphansTable'),
  ReorgsStats: () => import('./ReorgsStats'),
  PoolsDistribution: () => import('./PoolsDistribution'),
  Provenance: () => import('./Provenance'),
  HashrateChart: () => import('./HashrateChart'),
  BlocktimeChart: () => import('./BlocktimeChart'),
  MempoolChart: () => import('./MempoolChart'),
  EmissionChart: () => import('./EmissionChart'),
  FeeEstimator: () => import('./FeeEstimator'),
  FeeHistory: () => import('./FeeHistory'),
  SpreadChart: () => import('./SpreadChart'),
  HavenoLiquidity: () => import('./HavenoLiquidity'),
  OrderBookDepth: () => import('./OrderBookDepth'),
  HavenoMethods: () => import('./HavenoMethods'),
  Donation: () => import('./Donation'),
  SupportersWall: () => import('./SupportersWall'),
  ThorchainSoon: () => import('./ThorchainSoon'),
  ResearchWatch: () => import('./ResearchWatch'),
}
const OrphansTable = lazy(panelLoaders.OrphansTable)
const ReorgsStats = lazy(panelLoaders.ReorgsStats)
const PoolsDistribution = lazy(panelLoaders.PoolsDistribution)
const Provenance = lazy(panelLoaders.Provenance)
const HashrateChart = lazy(panelLoaders.HashrateChart)
const BlocktimeChart = lazy(panelLoaders.BlocktimeChart)
const MempoolChart = lazy(panelLoaders.MempoolChart)
const EmissionChart = lazy(panelLoaders.EmissionChart)
const FeeEstimator = lazy(panelLoaders.FeeEstimator)
const FeeHistory = lazy(panelLoaders.FeeHistory)
const SpreadChart = lazy(panelLoaders.SpreadChart)
const HavenoLiquidity = lazy(panelLoaders.HavenoLiquidity)
const OrderBookDepth = lazy(panelLoaders.OrderBookDepth)
const HavenoMethods = lazy(panelLoaders.HavenoMethods)
const Donation = lazy(panelLoaders.Donation)
const SupportersWall = lazy(panelLoaders.SupportersWall)
const ThorchainSoon = lazy(panelLoaders.ThorchainSoon)
const ResearchWatch = lazy(panelLoaders.ResearchWatch)

function preloadPanels() {
  for (const load of Object.values(panelLoaders)) load().catch(() => {})
}
// Le mur remplace la case de don des que la campagne Kuno a un lien.
import supporters from './supporters.json'
const WALL_ACTIVE = !!supporters.kunoUrl

const REPO_URL = 'https://github.com/nowi333/monerometrics'
const X_URL = 'https://x.com/monerometrics'
const INSTAGRAM_URL = 'https://www.instagram.com/monerometrics'
const TIKTOK_URL = 'https://www.tiktok.com/@monerometricsnet'
const YOUTUBE_URL = 'https://www.youtube.com/@monerometrics'
const MATRIX_URL = ''

const ONION_HOST = '6wbhchvavey26lbtscl6w6qg76balycixtsklcggrsslyk4xah6sbbad.onion'
const ONION_URL = `http://${ONION_HOST}`

const ICON_GITHUB = 'M12 .297c-6.63 0-12 5.373-12 12 0 5.303 3.438 9.8 8.205 11.385.6.113.82-.258.82-.577 0-.285-.01-1.04-.015-2.04-3.338.724-4.042-1.61-4.042-1.61C4.422 18.07 3.633 17.7 3.633 17.7c-1.087-.744.084-.729.084-.729 1.205.084 1.838 1.236 1.838 1.236 1.07 1.835 2.809 1.305 3.495.998.108-.776.417-1.305.76-1.605-2.665-.3-5.466-1.332-5.466-5.93 0-1.31.465-2.38 1.235-3.22-.135-.303-.54-1.523.105-3.176 0 0 1.005-.322 3.3 1.23.96-.267 1.98-.399 3-.405 1.02.006 2.04.138 3 .405 2.28-1.552 3.285-1.23 3.285-1.23.645 1.653.24 2.873.12 3.176.765.84 1.23 1.91 1.23 3.22 0 4.61-2.805 5.625-5.475 5.92.42.36.81 1.096.81 2.22 0 1.606-.015 2.896-.015 3.286 0 .315.21.69.825.57C20.565 22.092 24 17.592 24 12.297c0-6.627-5.373-12-12-12'
const ICON_X = 'M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z'
const ICON_INSTAGRAM = (
  <>
    <rect x="1.6" y="1.6" width="20.8" height="20.8" rx="6" fill="none" stroke="currentColor" strokeWidth="2.2" />
    <circle cx="12" cy="12" r="4.9" fill="none" stroke="currentColor" strokeWidth="2.2" />
    <circle cx="17.9" cy="6.1" r="1.4" />
  </>
)
const ICON_TIKTOK = 'M12.525.02c1.31-.02 2.61-.01 3.91-.02.08 1.53.63 3.09 1.75 4.17 1.12 1.11 2.7 1.62 4.24 1.79v4.03c-1.44-.05-2.89-.35-4.2-.97-.57-.26-1.1-.59-1.62-.93-.01 2.92.01 5.84-.02 8.75-.08 1.4-.54 2.79-1.35 3.94-1.31 1.92-3.58 3.17-5.91 3.21-1.43.08-2.86-.31-4.08-1.03-2.02-1.19-3.44-3.37-3.65-5.71-.02-.5-.03-1-.01-1.49.18-1.9 1.12-3.72 2.58-4.96 1.66-1.44 3.98-2.13 6.15-1.72.02 1.48-.04 2.96-.04 4.44-.99-.32-2.15-.23-3.02.37-.63.41-1.11 1.04-1.36 1.75-.21.51-.15 1.07-.14 1.61.24 1.64 1.82 3.02 3.5 2.87 1.12-.01 2.19-.66 2.77-1.61.19-.33.4-.67.41-1.06.1-1.79.06-3.57.07-5.36.01-4.03-.01-8.05.02-12.07z'
const ICON_YOUTUBE = 'M23.498 6.186a3.016 3.016 0 0 0-2.122-2.136C19.505 3.545 12 3.545 12 3.545s-7.505 0-9.377.505A3.017 3.017 0 0 0 .502 6.186C0 8.07 0 12 0 12s0 3.93.502 5.814a3.016 3.016 0 0 0 2.122 2.136c1.871.505 9.376.505 9.376.505s7.505 0 9.377-.505a3.015 3.015 0 0 0 2.122-2.136C24 15.93 24 12 24 12s0-3.93-.502-5.814zM9.545 15.568V8.432L15.818 12l-6.273 3.568z'
const ICON_MATRIX = 'M.632.55v22.9H2.28V24H0V0h2.28v.55zm7.043 7.26v1.157h.033c.309-.443.683-.784 1.117-1.024.433-.245.936-.365 1.5-.365.54 0 1.033.107 1.481.314.448.208.785.582 1.02 1.108.254-.374.6-.706 1.034-.992.434-.287.95-.43 1.546-.43.453 0 .872.056 1.26.167.388.11.716.286.993.53.276.245.489.559.646.951.152.392.23.863.23 1.417v5.728h-2.349V11.52c0-.286-.01-.559-.032-.812a1.755 1.755 0 0 0-.18-.66 1.106 1.106 0 0 0-.438-.448c-.194-.11-.457-.166-.785-.166-.332 0-.6.064-.803.189a1.38 1.38 0 0 0-.48.499 1.94 1.94 0 0 0-.231.696 5.56 5.56 0 0 0-.06.785v4.677h-2.35v-4.85c0-.254-.004-.503-.018-.752a2.074 2.074 0 0 0-.143-.688 1.052 1.052 0 0 0-.415-.503c-.194-.125-.476-.19-.854-.19-.111 0-.259.024-.439.074-.18.051-.36.143-.53.282-.171.138-.319.337-.439.595-.12.259-.18.6-.18 1.02v5.014H5.46V7.81zm15.693 15.64V.55H21.72V0H24v24h-2.28v-.55z'

// Un panneau qu'on ne voit pas encore n'a aucune raison d'etre charge : ni son
// code, ni la bibliotheque de graphiques qu'il tire derriere lui, ni sa requete
// a l'API. Il se monte quand il approche de l'ecran, avec 1 200 px d'avance
// pour que ses donnees soient arrivees avant qu'on le voie, puis apparait en
// fondu plutot que d'un coup.
//
// La hauteur est reservee d'avance : sans cela la page se raccourcirait, les
// ancres du menu tomberaient a cote et le defilement sauterait a chaque montage.
// Les valeurs viennent de la hauteur mesuree de chaque panneau en desktop ;
// en mobile ils sont plus hauts, la reserve n'est donc qu'une approximation.
function Deferred({ children, minHeight = 300, id, className }) {
  const ref = useRef(null)
  const [shown, setShown] = useState(false)

  useEffect(() => {
    if (shown) return
    const el = ref.current
    if (!el || typeof IntersectionObserver === 'undefined') {
      setShown(true)
      return
    }
    const io = new IntersectionObserver(
      (entries) => { if (entries.some(e => e.isIntersecting)) { setShown(true); io.disconnect() } },
      { rootMargin: '1200px 0px' },
    )
    io.observe(el)
    return () => io.disconnect()
  }, [shown])

  return (
    <div ref={ref} id={id} className={className} style={shown ? undefined : { minHeight }}>
      {shown ? <Suspense fallback={<div style={{ minHeight }} />}><div className="mm-fade-in">{children}</div></Suspense> : null}
    </div>
  )
}

function Guard({ children }) {
  const { t } = useTranslation()
  return <ErrorBoundary label={t('state.panelError')} retryLabel={t('state.retry')}>{children}</ErrorBoundary>
}

function Section({ id, label }) {
  return (
    // scroll-mt compense la barre collante : sans lui l'ancre atterrit sous elle.
    <div id={id} className="flex items-center gap-3 mt-10 mb-3 scroll-mt-16">
      <span className="text-xs uppercase tracking-[0.16em] shrink-0" style={{ color: 'var(--color-dim)' }}>{label}</span>
      <span className="h-px flex-1" style={{ background: 'var(--color-border)' }} />
    </div>
  )
}

export default function App() {
  const { t } = useTranslation()
  // La vue est portee par l'URL : sans cela le bouton retour ne fonctionne pas,
  // la documentation ne peut pas etre mise en favori ni partagee, et un lien
  // vers une section n'existe pas.
  const [view, setView] = useState(() => typeof window !== 'undefined' ? viewFromPath() : 'dashboard')

  useEffect(() => {
    if (view !== 'dashboard') return
    const idle = window.requestIdleCallback || ((fn) => setTimeout(fn, 1500))
    const cancel = window.cancelIdleCallback || clearTimeout
    const id = idle(preloadPanels, { timeout: 3000 })
    return () => cancel(id)
  }, [view])

  useEffect(() => {
    const onPop = () => setView(viewFromPath())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  // Les pages statiques pointent vers /#section : le navigateur tente l'ancre
  // avant que les panneaux du dessus aient leur hauteur, on la reprend ensuite.
  useEffect(() => {
    const id = window.location.hash.slice(1)
    if (!/^[a-z-]{1,30}$/.test(id)) return
    const timer = setTimeout(() => scrollToSection(id, { smooth: false }), 300)
    return () => clearTimeout(timer)
  }, [])

  const navigate = (next) => {
    setView(next)
    const lang = window.location.pathname.match(/^\/(fr|es)(?=\/|$)/)
    const path = next === 'dashboard' ? (lang ? `/${lang[1]}/` : '/') : `/${next}`
    if (window.location.pathname.replace(/\/$/, '') !== path.replace(/\/$/, '')) {
      window.history.pushState({ view: next }, '', path + window.location.hash)
    }
  }


  const goToDonation = () => {
    navigate('dashboard')
    setTimeout(() => {
      scrollToSection('donation')
    }, 50)
  }

  return (
    <div className="min-h-screen">
      <div className="border-b" style={{ borderColor: 'var(--color-border)', background: 'var(--color-chrome)' }}>
      <header
        className="flex items-center justify-between p-2.5 sm:p-5 max-w-6xl mx-auto gap-2 sm:gap-3"
      >
        <Logo onClick={() => { window.location.href = '/' }} />
        <div className="flex items-center gap-1.5 sm:gap-2 shrink-0">
          <button
            onClick={() => navigate(view === 'alerts' ? 'dashboard' : 'alerts')}
            title={t('alerts.nav')}
            aria-label={t('alerts.nav')}
            aria-current={view === 'alerts' ? 'page' : undefined}
            className="h-10 w-10 lg:w-auto lg:px-3 lg:gap-1.5 inline-flex items-center justify-center rounded-lg border hover:opacity-80 transition-opacity"
            style={{ borderColor: view === 'alerts' ? 'var(--color-accent)' : 'var(--color-border)', color: view === 'alerts' ? 'var(--color-accent)' : 'var(--color-text)' }}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9" />
              <path d="M10.3 21a1.94 1.94 0 0 0 3.4 0" />
            </svg>
            <span className="hidden lg:inline text-sm font-medium whitespace-nowrap">{t('alerts.nav')}</span>
          </button>
          <button
            onClick={() => navigate(view === 'build' ? 'dashboard' : 'build')}
            title={t('build.nav')}
            aria-label={t('build.nav')}
            aria-current={view === 'build' ? 'page' : undefined}
            className="h-10 w-10 lg:w-auto lg:px-3 lg:gap-1.5 inline-flex items-center justify-center rounded-lg border hover:opacity-80 transition-opacity"
            style={{ borderColor: view === 'build' ? 'var(--color-accent)' : 'var(--color-border)', color: view === 'build' ? 'var(--color-accent)' : 'var(--color-text)' }}
          >
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="m16 18 6-6-6-6M8 6l-6 6 6 6" />
            </svg>
            <span className="hidden lg:inline text-sm font-medium whitespace-nowrap">API</span>
          </button>
          <button
            onClick={() => navigate(view === 'dashboard' ? 'docs' : 'dashboard')}
            title={view === 'dashboard' ? t('doc.nav') : t('doc.backToDashboard')}
            aria-label={view === 'dashboard' ? t('doc.nav') : t('doc.backToDashboard')}
            className="h-10 w-10 inline-flex items-center justify-center rounded-lg border hover:opacity-80 transition-opacity"
            style={{ borderColor: 'var(--color-border)', color: 'var(--color-text)' }}
          >
            {view === 'dashboard' ? (

              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="M14.5 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7.5z" />
                <path d="M14 2v6h6" />
                <path d="M8 13h8M8 17h8M8 9h2" />
              </svg>
            ) : (

              <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
                <path d="m3 9 9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
                <path d="M9 22V12h6v10" />
              </svg>
            )}
          </button>
          <button
            onClick={goToDonation}
            title={t('donate.help')}
            aria-label={t('donate.help')}
            className="mm-iridescent h-10 w-10 lg:w-auto lg:px-3 lg:gap-1.5 inline-flex items-center justify-center rounded-lg border hover:opacity-80 transition-opacity"
            style={{ borderColor: 'var(--color-border)', color: 'var(--color-accent)' }}
          >
            <svg width="15" height="15" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" className="shrink-0">
              <path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/>
            </svg>
            <span className="hidden lg:inline text-sm font-medium whitespace-nowrap">{t('donate.help')}</span>
          </button>
          <LanguageSwitcher />
          <ThemeToggle />
        </div>
      </header>
      </div>

      <SectionNav view={view} />
      {NEWS_BANNER && view === 'dashboard' && <Guard><NewsBanner /></Guard>}

      <div className="p-3 sm:p-6 pt-5 max-w-6xl mx-auto">
      {view !== 'dashboard' ? (
        <Suspense fallback={
          <div className="text-sm py-12 text-center" style={{ color: 'var(--color-dim)' }}>
            {t('state.loading')}
          </div>
        }>
          {view === 'build' ? <Build /> : view === 'alerts' ? <Alerts /> : <Documentation />}
        </Suspense>
      ) : <>
      <Guard><StatusBanner /></Guard>
      <Guard><KPICards /></Guard>

      <Section id="consensus" label={t('section.consensus')} />

      <Guard><ChainForkVisualizer hero /></Guard>

      <div className="mb-4">
        <Deferred minHeight={780}><Guard><OrphansTable /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={320}><Guard><ReorgsStats /></Guard></Deferred>
      </div>

      <Section id="mining" label={t('section.mining')} />

      <div className="mb-4">
        <Deferred minHeight={640}><Guard><PoolsDistribution /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={490}><Guard><Provenance /></Guard></Deferred>
      </div>

      <Section id="crypto" label={t('section.crypto')} />

      <div className="mb-4">
        <Deferred minHeight={900}><Guard><ResearchWatch /></Guard></Deferred>
      </div>

      <Section id="network" label={t('section.network')} />

      <div className="mb-4">
        <Deferred minHeight={530}><Guard><HashrateChart /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={440}><Guard><BlocktimeChart /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={530}><Guard><MempoolChart /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={440}><Guard><EmissionChart /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={280}><Guard><FeeEstimator /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={460}><Guard><FeeHistory /></Guard></Deferred>
      </div>

      <Section id="market" label={t('section.market')} />

      <div className="mb-4">
        <Deferred minHeight={570}><Guard><SpreadChart /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={530}><Guard><HavenoLiquidity /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={510}><Guard><OrderBookDepth /></Guard></Deferred>
      </div>

      <div className="mb-4">
        <Deferred minHeight={730}><Guard><HavenoMethods /></Guard></Deferred>
      </div>

      <Section id="thorchain" label={t('section.thorchain')} />

      <div className="mb-4">
        <Deferred minHeight={620}><Guard><ThorchainSoon /></Guard></Deferred>
      </div>

      <Deferred minHeight={310} id="donation" className="scroll-mt-4"><Guard>{WALL_ACTIVE ? <SupportersWall /> : <Donation />}</Guard></Deferred>
      </>}
      </div>

      <div className="mt-8 border-t-2" style={{ borderColor: 'var(--color-border-strong)', background: 'var(--color-chrome)' }}>
      <footer
        className="pt-6 px-3 sm:px-6 pb-3 max-w-6xl mx-auto text-center text-xs"
        style={{ color: 'var(--color-dim)' }}
      >
        <div className="flex items-center justify-center gap-4 mb-3">
          {[
            { url: REPO_URL, label: 'GitHub', soon: '', icon: ICON_GITHUB, size: 18 },
            { url: X_URL, label: 'X', soon: t('footer.xSoon'), icon: ICON_X, size: 16 },
            { url: INSTAGRAM_URL, label: 'Instagram', soon: '', icon: ICON_INSTAGRAM, size: 17 },
            { url: TIKTOK_URL, label: 'TikTok', soon: '', icon: ICON_TIKTOK, size: 17 },
            { url: YOUTUBE_URL, label: 'YouTube', soon: '', icon: ICON_YOUTUBE, size: 20 },
            { url: MATRIX_URL, label: 'Matrix', soon: t('footer.matrixSoon'), icon: ICON_MATRIX, size: 17 },
          ].map(({ url, label, soon, icon, size }) => (
            url ? (
              <a
                key={label}
                href={url}
                target="_blank"
                rel="noopener noreferrer"
                aria-label={label}
                title={label}
                className="mm-hit opacity-70 hover:opacity-100 transition-opacity"
                style={{ color: 'var(--color-text)' }}
              >
                <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">{typeof icon === 'string' ? <path d={icon} /> : icon}</svg>
              </a>
            ) : (
              <span
                key={label}
                aria-label={`${label} (${t('footer.soon')})`}
                title={soon}
                className="opacity-30 cursor-default"
                style={{ color: 'var(--color-text)' }}
              >
                <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">{typeof icon === 'string' ? <path d={icon} /> : icon}</svg>
              </span>
            )
          ))}
        </div>
        <div className="mb-1">
          {t('footer.pages')}{' '}
          {[['/pools', 'footer.pools'], ['/hashrate', 'footer.hashrate'], ['/fees', 'footer.fees'], ['/reorgs', 'footer.reorgs'], ['/orphans', 'footer.orphans'], ['/learn', 'footer.learn']].map(([href, key], i) => (
            <span key={href}>
              {i > 0 && ' · '}
              <a className="mm-hit mm-hit-y hover:underline" style={{ color: 'var(--color-info)' }} href={href}>{t(key)}</a>
            </span>
          ))}
        </div>
        {t('footer.apiLabel')}{' '}
        <a
          className="hover:underline"
          style={{ color: 'var(--color-info)' }}
          href="https://api.monerometrics.net/openapi.json"
        >
          api.monerometrics.net
        </a>
        {' · '}
        <Freshness />
        <div className="mt-1">
          <a
            className="hover:underline font-mono break-all"
            style={{ color: 'var(--color-purple)' }}
            href={ONION_URL}
            title={t('footer.tor')}
          >
            {ONION_HOST}
          </a>
        </div>
        {/* Annuaires ou le site est reference. */}
        <div className="mt-3 flex flex-col items-center gap-2">
          <div className="flex items-center justify-center gap-2 flex-wrap">
            <a
              href="https://monerica.com/site/monerometrics"
              target="_blank"
              rel="noopener noreferrer"
              title="Review monerometrics on Monerica"
              className="mm-badge inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs"
              style={{ borderColor: 'color-mix(in srgb, var(--color-accent) 28%, var(--color-border))', color: 'var(--color-text-secondary)' }}
            >
              <span className="inline-flex items-center rounded-sm bg-white px-1 py-0.5" style={{ lineHeight: 0 }}>
                <img src="/monerica-logo.png" alt="Monerica" style={{ height: 11, width: 'auto', display: 'block' }} />
              </span>
              {t('footer.monerica')}
            </a>
            <a
              href="https://xmr.club/tools/monerometrics/reviews"
              target="_blank"
              rel="noopener noreferrer"
              title={t('footer.xmrclub')}
              className="mm-badge-img inline-flex items-center"
              style={{ lineHeight: 0 }}
            >
              <img src="/xmrclub-badge.svg" alt={t('footer.xmrclub')} style={{ height: 26, width: 'auto', display: 'block' }} />
            </a>
          </div>
        </div>
      </footer>
      </div>
      <RefreshBadge />
      <BlockDeepLink />
    </div>
  )
}
