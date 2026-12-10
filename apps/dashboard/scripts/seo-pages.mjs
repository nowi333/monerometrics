// Apres `vite build` : une page HTML par vue du SPA et par langue.
//
// Le SPA sert le meme index.html partout. Sans ce script, /build, /docs et
// /alerts portaient le titre et l'URL canonique de l'accueil, et Google les
// prenait pour des copies. /fr/ et /es/ donnent aux versions traduites une URL
// propre, reliee par hreflang, au lieu d'une traduction faite seulement dans le
// navigateur.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'

const SITE = 'https://monerometrics.net'
const dist = new URL('../dist/', import.meta.url)
const base = readFileSync(new URL('index.html', dist), 'utf8')

const esc = s => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

const HREFLANG = ['en', 'fr', 'es'].map(l =>
  `<link rel="alternate" hreflang="${l}" href="${SITE}${l === 'en' ? '/' : `/${l}/`}" />`).join('\n    ')
  + `\n    <link rel="alternate" hreflang="x-default" href="${SITE}/" />`

function page({ path, lang = 'en', title, description, h1, intro, noscript, hreflang = false }) {
  let h = base
  const set = (re, val, label) => {
    if (!re.test(h)) throw new Error(`seo-pages: ${label} introuvable dans index.html`)
    h = h.replace(re, val)
  }
  set(/<html lang="[a-z]+">/, `<html lang="${lang}">`, 'html lang')
  set(/<title>[^<]*<\/title>/, `<title>${esc(title)}</title>`, 'title')
  set(/(<meta name="description" content=")[^"]*/, `$1${esc(description)}`, 'description')
  set(/(<link rel="canonical" href=")[^"]*/, `$1${SITE}${path}`, 'canonical')
  set(/(<meta property="og:url" content=")[^"]*/, `$1${SITE}${path}`, 'og:url')
  set(/(<meta property="og:title" content=")[^"]*/, `$1${esc(title)}`, 'og:title')
  set(/(<meta property="og:description" content=")[^"]*/, `$1${esc(description)}`, 'og:description')
  set(/(<meta name="twitter:title" content=")[^"]*/, `$1${esc(title)}`, 'twitter:title')
  set(/(<meta name="twitter:description" content=")[^"]*/, `$1${esc(description)}`, 'twitter:description')
  if (lang !== 'en') {
    const loc = { fr: 'fr_FR', es: 'es_ES' }[lang]
    set(/<meta property="og:locale" content="en_US" \/>/, `<meta property="og:locale" content="${loc}" />`, 'og:locale')
    h = h.replace(`<meta property="og:locale:alternate" content="${loc}" />`, '<meta property="og:locale:alternate" content="en_US" />')
  }
  if (hreflang) set(/(<link rel="canonical"[^>]*\/>)/, `$1\n    ${HREFLANG}`, 'hreflang')
  if (noscript) set(/<noscript>[\s\S]*<\/noscript>/, `<noscript>\n      <main>\n${noscript}\n      </main>\n    </noscript>`, 'noscript')
  else set(/<noscript>\s*<main>\s*<h1>[^<]*<\/h1>\s*<p>[\s\S]*?<\/p>/,
    `<noscript>\n      <main>\n        <h1>${esc(h1)}</h1>\n        <p>${esc(intro)}</p>`, 'noscript h1')
  return h
}

const views = {
  'build.html': {
    path: '/build', title: 'Build with Monero data: free API, MCP server and badges | monerometrics',
    description: 'Free JSON API, MCP server for AI agents and embeddable SVG badges for Monero network data: reorgs, orphan blocks, pool shares with proof, Haveno prices. No key, no account.',
    h1: 'Build with monerometrics',
    intro: 'Every number on monerometrics is yours to reuse: a free, keyless JSON API, an MCP server for AI agents and embeddable badges. Recipes for reorg alert bots, payment confirmations, Haveno premium alerts and THORChain watchers.',
  },
  'docs.html': {
    path: '/docs', title: 'Monero metrics API documentation | monerometrics',
    description: 'Reference for the free monerometrics API: Monero reorgs, orphan blocks, pool distribution, hashrate, fees, confirmations, Haveno and THORChain endpoints, with OpenAPI schema.',
    h1: 'monerometrics API documentation',
    intro: 'Reference for the free, read-only monerometrics API: every endpoint for Monero reorgs, orphan blocks, mining pool distribution, hashrate, fees, recommended confirmations, Haveno market data and THORChain status. OpenAPI schema at api.monerometrics.net/openapi.json.',
  },
  'alerts.html': {
    path: '/alerts', title: 'Free Monero network alerts: reorgs, orphans, pool share, Nakamoto | monerometrics',
    description: 'Free alerts when Monero leaves the ordinary: deep reorgs, orphan-rate spikes, a pool above 40% or 50%, the Nakamoto coefficient dropping, serious cryptography papers. RSS feed and signed webhooks.',
    h1: 'Monero network alerts',
    intro: 'Free alerts when Monero leaves the ordinary: reorgs of depth 2 or more, unusual orphan spikes, the largest pool above 40% or 50%, the Nakamoto coefficient dropping to 2 or 1, and research papers rated a moderate threat or higher. Read them on the page, in any RSS reader, or on your server with signed webhooks.',
  },
}
for (const [file, v] of Object.entries(views)) writeFileSync(new URL(file, dist), page(v))

const NOSCRIPT = {
  fr: `        <h1>monerometrics — métriques du réseau Monero</h1>
        <p>monerometrics est un observatoire gratuit du réseau Monero (XMR), attentif aux réorganisations. Il mesure et
        historise les réorganisations de chaîne (reorgs), les blocs orphelins, le hashrate du réseau, le temps de bloc,
        l'état de la mempool et la répartition des pools de minage, avec des mesures de centralisation comme la part du
        plus gros pool et le coefficient de Nakamoto. Un visualiseur interactif montre la chaîne canonique et les blocs
        orphelins concurrents en temps réel, et chaque mesure est aussi disponible par une API publique gratuite.</p>
        <ul>
          <li><a href="https://monerometrics.net/fr/">Tableau de bord des métriques Monero</a></li>
          <li><a href="https://monerometrics.net/fr/learn">Guides : reorgs, FCMP++, post-quantique, pools de minage</a></li>
          <li><a href="https://monerometrics.net/pools">Répartition des pools de minage Monero</a></li>
          <li><a href="https://monerometrics.net/docs">API publique gratuite</a></li>
        </ul>
        <section>
          <h2>Définitions</h2>
          <dl>
            <dt>Réorganisation de chaîne (reorg)</dt>
            <dd>Quand le réseau Monero remplace un ou plusieurs blocs récents par une branche concurrente qui devient canonique. monerometrics les détecte en revérifiant une fenêtre glissante de blocs récents sur son propre nœud, et enregistre le point de fork, la profondeur et les transactions touchées.</dd>
            <dt>Bloc orphelin</dt>
            <dd>Un bloc valide qui a été miné mais ne fait pas partie de la chaîne canonique finale, parce qu'un bloc concurrent à la même hauteur l'a emporté.</dd>
            <dt>Coefficient de Nakamoto</dt>
            <dd>Le nombre minimal de pools de minage qui produisent ensemble plus de 50 % des blocs. Plus il est bas, plus le minage est centralisé.</dd>
            <dt>Attribution des pools</dt>
            <dd>Vérifiée, pas devinée : quand un pool publie la clé de vue de son portefeuille, la sortie coinbase est vérifiée cryptographiquement, et recoupée avec les listes de blocs publiques des pools. Les blocs sans correspondance restent non attribués.</dd>
          </dl>
        </section>
        <section>
          <h2>Questions fréquentes</h2>
          <h3>L'API est-elle gratuite ?</h3>
          <p>Oui : gratuite, publique, en lecture seule, sans compte, sans clé, sans pistage ni publicité.</p>
          <h3>Puis-je être alerté d'une reorg ?</h3>
          <p>Oui, des alertes gratuites existent par flux RSS et par webhook signé : reorgs profondes, pics d'orphelins, pool au-dessus de 40 %, chute du coefficient de Nakamoto.</p>
        </section>`,
  es: `        <h1>monerometrics — métricas de la red Monero</h1>
        <p>monerometrics es un observatorio gratuito de la red Monero (XMR), atento a las reorganizaciones. Mide e
        historiza las reorganizaciones de la cadena (reorgs), los bloques huérfanos, el hashrate de la red, el tiempo de
        bloque, el estado de la mempool y la distribución de los pools de minería, con métricas de centralización como la
        cuota del mayor pool y el coeficiente de Nakamoto. Un visualizador interactivo muestra la cadena canónica y los
        bloques huérfanos en tiempo real, y cada métrica está disponible en una API pública gratuita.</p>
        <ul>
          <li><a href="https://monerometrics.net/es/">Panel de métricas de Monero</a></li>
          <li><a href="https://monerometrics.net/es/learn">Guías: reorgs, FCMP++, poscuántica, pools de minería</a></li>
          <li><a href="https://monerometrics.net/pools">Distribución de los pools de minería de Monero</a></li>
          <li><a href="https://monerometrics.net/docs">API pública gratuita</a></li>
        </ul>
        <section>
          <h2>Definiciones</h2>
          <dl>
            <dt>Reorganización de la cadena (reorg)</dt>
            <dd>Cuando la red Monero reemplaza uno o varios bloques recientes por una rama competidora que pasa a ser canónica. monerometrics las detecta revisando una ventana móvil de bloques recientes en su propio nodo, y registra el punto de bifurcación, la profundidad y las transacciones afectadas.</dd>
            <dt>Bloque huérfano</dt>
            <dd>Un bloque válido que se minó pero no forma parte de la cadena canónica final, porque ganó un bloque competidor a la misma altura.</dd>
            <dt>Coeficiente de Nakamoto</dt>
            <dd>El número mínimo de pools de minería que juntos producen más del 50 % de los bloques. Cuanto más bajo, más centralizada está la minería.</dd>
            <dt>Atribución de pools</dt>
            <dd>Verificada, no adivinada: cuando un pool publica la clave de vista de su cartera, la salida coinbase se comprueba criptográficamente y se contrasta con las listas públicas de bloques de los pools. Los bloques sin coincidencia quedan sin atribuir.</dd>
          </dl>
        </section>
        <section>
          <h2>Preguntas frecuentes</h2>
          <h3>¿La API es gratuita?</h3>
          <p>Sí: gratuita, pública, de solo lectura, sin cuenta, sin clave, sin rastreo ni publicidad.</p>
          <h3>¿Puedo recibir avisos de una reorg?</h3>
          <p>Sí, hay alertas gratuitas por RSS y por webhook firmado: reorgs profundas, picos de huérfanos, un pool por encima del 40 %, caída del coeficiente de Nakamoto.</p>
        </section>`,
}
const HOME = {
  fr: { title: 'Métriques du réseau Monero : reorgs, blocs orphelins, pools | monerometrics',
    description: 'Métriques du réseau Monero (XMR) en direct depuis notre propre nœud : réorganisations, blocs orphelins, hashrate, frais et concentration des pools de minage. API et serveur MCP gratuits.' },
  es: { title: 'Métricas de la red Monero: reorgs, bloques huérfanos, pools | monerometrics',
    description: 'Métricas de la red Monero (XMR) en vivo desde nuestro propio nodo: reorganizaciones, bloques huérfanos, hashrate, comisiones y concentración de pools de minería. API y servidor MCP gratuitos.' },
}
for (const lang of ['fr', 'es']) {
  mkdirSync(new URL(`${lang}/`, dist), { recursive: true })
  writeFileSync(new URL(`${lang}/index.html`, dist),
    page({ path: `/${lang}/`, lang, ...HOME[lang], noscript: NOSCRIPT[lang], hreflang: true }))
}
// L'accueil anglais annonce aussi ses traductions.
writeFileSync(new URL('index.html', dist), base.replace(/(<link rel="canonical"[^>]*\/>)/, `$1\n    ${HREFLANG}`))
console.log('seo-pages: build, docs, alerts, fr, es')
