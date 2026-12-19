import InfoTooltip from './InfoTooltip'
import PanelState from './PanelState'
import ApiCall from './ApiCall'
import SponsorCredit from './SponsorCredit'

/**
 * Coquille commune a tous les panneaux : carte, en-tete et etat de chargement.
 * Les panneaux qui rendent eux-memes leur vide (table d'orphelins par exemple)
 * omettent `status` et gerent leurs enfants.
 */
export default function Panel({
  title, info = null, subtitle = null, control = null,
  status = null, emptyText = null, stateHeight = 240, stateVariant = 'block',
  footer = null, apiPath = null, sponsor = null, className = '', children,
}) {
  const showState = status != null && status !== 'ok'
  return (
    <div
      className={`rounded-lg border p-4 sm:p-6 ${className}`}
      style={{ background: 'var(--color-card)', borderColor: 'var(--color-border)' }}
    >
      {/* Sur telephone : le « ? » reste colle au dernier mot, le sponsor passe a
          la ligne, et le sous-titre prend toute la largeur sous le controle. */}
      <div className="mb-4">
        {/* Le controle passe sous le titre quand il lui laisserait moins de 10rem. */}
        <div className="flex flex-wrap justify-between items-start gap-x-3 gap-y-2">
          <h3 className="min-w-0 flex-1 basis-[10rem] text-base font-medium leading-snug" style={{ color: 'var(--color-text)' }}>
            {title}
            {info ? <span className="whitespace-nowrap">{'\u00a0'}<InfoTooltip text={info} /></span> : null}
            {sponsor && <span className="hidden sm:inline sm:ml-2"><SponsorCredit panel={sponsor} /></span>}
          </h3>
          {control && <div className="flex items-center gap-3 shrink-0">{control}</div>}
        </div>
        {sponsor && <p className="sm:hidden mt-0.5"><SponsorCredit panel={sponsor} /></p>}
        {subtitle && (
          <p className="text-xs mt-1" style={{ color: 'var(--color-dim)' }}>{subtitle}</p>
        )}
      </div>
      {showState
        ? <PanelState status={status} height={stateHeight} variant={stateVariant} emptyText={emptyText} />
        : children}
      {!showState && footer}
      {!showState && <ApiCall path={apiPath} />}
    </div>
  )
}
