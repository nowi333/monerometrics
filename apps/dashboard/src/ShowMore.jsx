import { useTranslation } from 'react-i18next'

/** Pastille « afficher la suite » sous une liste tronquee, avec le nombre restant. */
export default function ShowMore({ rest, onClick, expanded = null }) {
  const { t } = useTranslation()
  // Mode bascule (expanded non nul) : « Afficher tout » deroule la liste
  // entiere, « Réduire » revient aux premiers elements.
  if (expanded === null && rest <= 0) return null
  return (
    <div className="flex justify-center pt-3 border-t" style={{ borderColor: 'var(--color-border)' }}>
      <button type="button" onClick={onClick} aria-expanded={expanded ?? undefined}
        className="group inline-flex items-center gap-2 rounded-full border px-4 py-1.5 text-xs cursor-pointer transition-colors
          border-[var(--color-border-strong)] text-[var(--color-text-secondary)] hover:border-[var(--color-accent)] hover:text-[var(--color-accent)]">
        {expanded === null ? t('showMore') : expanded ? t('showLess') : t('showAll')}
        {!expanded && <span className="font-mono text-[11px] rounded-full px-1.5 transition-colors bg-[var(--color-bg)] group-hover:bg-[rgba(255,102,0,0.12)]">{rest}</span>}
        <svg width="12" height="12" viewBox="0 0 12 12" fill="none" aria-hidden="true"
          className={`transition-transform ${expanded ? 'rotate-180 group-hover:-translate-y-0.5' : 'group-hover:translate-y-0.5'}`}>
          <path d="M3 4.5 6 7.5 9 4.5" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
    </div>
  )
}
