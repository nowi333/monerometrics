// Pages /paper : reprend le theme choisi sur le tableau de bord et active le
// bouton « copier le lien », cache sans JavaScript. Le choix de langue marche sans.
try {
  const theme = localStorage.getItem('theme')
  if (theme === 'light' || theme === 'dark') document.documentElement.dataset.theme = theme
} catch { /* stockage indisponible */ }

// Le menu des langues se ferme au clic ailleurs ou avec Echap.
const closeLang = () => document.querySelector('.lang[open]')?.removeAttribute('open')
document.addEventListener('click', e => { if (!e.target.closest('.lang')) closeLang() })
document.addEventListener('keydown', e => { if (e.key === 'Escape') closeLang() })

document.addEventListener('DOMContentLoaded', () => {
  const button = document.querySelector('[data-copy]')
  if (!button || !navigator.clipboard) return
  const label = button.textContent
  button.hidden = false
  button.addEventListener('click', async () => {
    try {
      await navigator.clipboard.writeText(button.dataset.copy)
      button.textContent = button.dataset.done
      setTimeout(() => { button.textContent = label }, 2000)
    } catch { /* copie refusee */ }
  })
})
