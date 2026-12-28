"""Guides /learn, en anglais, francais et espagnol.

Chaque guide renvoie vers les donnees du site qui l'illustrent. Les versions
traduites vivent sous /fr/learn et /es/learn, reliees par hreflang.
"""

LANGS = ('en', 'fr', 'es')

# Textes de l'habillage des pages statiques, par langue.
CHROME = {
    'en': {
        'note': ('<b>Lightweight text version.</b> This page is a plain snapshot made for search engines and slow connections. '
                 'The real monerometrics is the <a href="{home}"><b>live interactive dashboard</b></a>: live chain and fork '
                 'visualizer, charts, block details, Haveno market. Strongly recommended.'),
        'live': 'Live dashboard',
        'footer': ('Reorg-aware observatory of the Monero network. Own node, every block indexed, free read-only '
                   '<a href="/docs">API</a> and <a href="https://api.monerometrics.net/mcp">MCP server</a>. No tracking.'),
        'learn': 'Learn',
        'learn_h1': 'Learn: the Monero network, explained with live data',
        'learn_lead': 'Short guides on how the Monero network behaves, each linked to the data behind it.',
        'learn_title': 'Learn: Monero reorgs, FCMP++, post-quantum and mining pools | monerometrics',
        'learn_desc': 'Guides on Monero reorgs, selfish mining, pool attribution, the Nakamoto coefficient, FCMP++ and '
                      'post-quantum research, linked to live network data.',
        'related': 'Related guides',
        'others': 'Other guides',
    },
    'fr': {
        'note': ('<b>Version texte allégée.</b> Cette page est un instantané simple, fait pour les moteurs de recherche et les '
                 'connexions lentes. Le vrai monerometrics, c\'est le <a href="{home}"><b>tableau de bord interactif en '
                 'direct</b></a> : visualiseur de la chaîne et des forks, graphiques, détail des blocs, marché Haveno.'),
        'live': 'Tableau de bord',
        'footer': ('Observatoire du réseau Monero attentif aux réorganisations. Notre propre nœud, chaque bloc indexé, '
                   '<a href="/docs">API</a> gratuite en lecture seule et <a href="https://api.monerometrics.net/mcp">serveur MCP</a>. '
                   'Aucun pistage.'),
        'learn': 'Comprendre',
        'learn_h1': 'Comprendre le réseau Monero, données en direct à l\'appui',
        'learn_lead': 'Des guides courts sur le fonctionnement du réseau Monero, chacun relié aux données qui l\'illustrent.',
        'learn_title': 'Comprendre Monero : reorgs, FCMP++, post-quantique et pools de minage | monerometrics',
        'learn_desc': 'Guides sur les réorganisations de Monero, le minage égoïste, l\'attribution des pools, le coefficient '
                      'de Nakamoto, FCMP++ et la recherche post-quantique, reliés aux données du réseau en direct.',
        'related': 'Guides liés',
        'others': 'Autres guides',
    },
    'es': {
        'note': ('<b>Versión de texto ligera.</b> Esta página es una instantánea sencilla, pensada para buscadores y '
                 'conexiones lentas. El verdadero monerometrics es el <a href="{home}"><b>panel interactivo en vivo</b></a>: '
                 'visualizador de la cadena y sus bifurcaciones, gráficos, detalle de bloques, mercado Haveno.'),
        'live': 'Panel en vivo',
        'footer': ('Observatorio de la red Monero atento a las reorganizaciones. Nodo propio, cada bloque indexado, '
                   '<a href="/docs">API</a> gratuita de solo lectura y <a href="https://api.monerometrics.net/mcp">servidor MCP</a>. '
                   'Sin rastreo.'),
        'learn': 'Aprender',
        'learn_h1': 'Aprender: la red Monero explicada con datos en vivo',
        'learn_lead': 'Guías breves sobre cómo funciona la red Monero, cada una enlazada con los datos que la ilustran.',
        'learn_title': 'Aprender Monero: reorgs, FCMP++, poscuántica y pools de minería | monerometrics',
        'learn_desc': 'Guías sobre las reorganizaciones de Monero, la minería egoísta, la atribución de pools, el coeficiente '
                      'de Nakamoto, FCMP++ y la investigación poscuántica, enlazadas con datos de la red en vivo.',
        'related': 'Guías relacionadas',
        'others': 'Otras guías',
    },
}

# slug -> langue -> (titre, description, html). {tip} = hauteur du dernier bloc.
LEARN = {
    'monero-reorg': {
        'en': (
            'What is a Monero reorg?',
            'How chain reorganizations happen on Monero, why deep reorgs matter for confirmations, and how to watch them live.',
            '<p>A blockchain reorganization (reorg) happens when nodes switch from the chain they were following to a competing '
            'branch with more cumulative work. Blocks on the abandoned branch become orphans; their transactions go back to the '
            'mempool and are usually mined again in the new branch.</p>'
            '<h2>Shallow reorgs are normal</h2><p>Two miners sometimes find a block at the same height within seconds. For a short '
            'time, part of the network follows each block, until the next block settles it. A reorg of depth 1 is routine and '
            'harmless. With a two-minute block target and blocks travelling across the globe in a few seconds, a handful of these '
            'races every week is expected. You can see every such case on the <a href="/orphans">orphan blocks</a> page.</p>'
            '<h2>Deep reorgs are an attack signal</h2><p>When a miner or pool with a large share of the hashrate withholds blocks '
            'and publishes a longer private branch at once, several blocks are replaced together. On 14 September 2025, an '
            'alternate chain replaced 18 Monero blocks, past the ten confirmations most services treat as final. Payments that '
            'looked confirmed can be reversed by a reorg that deep.</p>'
            '<h2>What it means for confirmations</h2><p>Monero locks outputs for ten blocks, and most exchanges wait for ten '
            'confirmations or more. That is safe against accidental forks, not against a miner who controls a large share of the '
            'hashrate. The more concentrated mining is, the more confirmations a large payment deserves. Our '
            '<a href="/confirmations">confirmations page</a> turns the current pool concentration into a recommendation.</p>'
            '<h2>How we detect them</h2><p>Our own node is re-checked every 30 seconds against a rolling window of recent blocks. '
            'When a block we had recorded is no longer in the canonical chain, we store the fork point, the depth, the blocks '
            'on each side and the transactions that were displaced. Nothing is inferred from third-party explorers.</p>'
            '<h2>Watch it live</h2><p>Every reorg we have seen, with its fork point and depth: '
            '<a href="/reorgs">reorg history</a>. The <a href="/">dashboard</a> draws the chain and its forks in real time, and '
            'free <a href="/alerts">alerts</a> can notify you of any reorg of depth 2 or more.</p>'),
        'fr': (
            'Qu\'est-ce qu\'une réorganisation (reorg) Monero ?',
            'Comment se produisent les réorganisations de la chaîne Monero, pourquoi les reorgs profondes comptent pour les '
            'confirmations, et comment les suivre en direct.',
            '<p>Une réorganisation de la chaîne (reorg) se produit quand les nœuds abandonnent la chaîne qu\'ils suivaient pour une '
            'branche concurrente qui cumule plus de travail. Les blocs de la branche abandonnée deviennent orphelins ; leurs '
            'transactions retournent dans la mempool et sont en général minées à nouveau dans la nouvelle branche.</p>'
            '<h2>Les reorgs peu profondes sont normales</h2><p>Deux mineurs trouvent parfois un bloc à la même hauteur à quelques '
            'secondes d\'écart. Pendant un court instant, une partie du réseau suit chaque bloc, jusqu\'à ce que le bloc suivant '
            'tranche. Une reorg de profondeur 1 est courante et sans danger. Avec un bloc visé toutes les deux minutes et quelques '
            'secondes de propagation dans le monde, quelques courses de ce genre par semaine sont attendues. Elles sont toutes '
            'visibles sur la page des <a href="/orphans">blocs orphelins</a>.</p>'
            '<h2>Les reorgs profondes signalent une attaque</h2><p>Quand un mineur ou un pool qui détient une grosse part du hashrate '
            'garde ses blocs pour lui puis publie d\'un coup une branche privée plus longue, plusieurs blocs sont remplacés ensemble. '
            'Le 14 septembre 2025, une chaîne alternative a remplacé 18 blocs Monero, au-delà des dix confirmations que la plupart '
            'des services jugent définitives. Un paiement qui semblait confirmé peut être annulé par une reorg aussi profonde.</p>'
            '<h2>Ce que ça change pour les confirmations</h2><p>Monero bloque les sorties pendant dix blocs, et la plupart des '
            'plateformes attendent dix confirmations ou plus. C\'est sûr face aux forks accidentels, pas face à un mineur qui '
            'contrôle une grosse part du hashrate. Plus le minage est concentré, plus un gros paiement mérite de confirmations. '
            'Notre <a href="/confirmations">page des confirmations</a> traduit la concentration actuelle des pools en recommandation.</p>'
            '<h2>Comment nous les détectons</h2><p>Notre propre nœud est revérifié toutes les 30 secondes sur une fenêtre '
            'glissante de blocs récents. Quand un bloc enregistré ne fait plus partie de la chaîne canonique, nous gardons le point '
            'de fork, la profondeur, les blocs de chaque côté et les transactions déplacées. Rien n\'est déduit d\'explorateurs tiers.</p>'
            '<h2>Suivre en direct</h2><p>Toutes les reorgs que nous avons vues, avec leur point de fork et leur profondeur : '
            '<a href="/reorgs">historique des reorgs</a>. Le <a href="/fr/">tableau de bord</a> dessine la chaîne et ses forks en '
            'temps réel, et des <a href="/alerts">alertes</a> gratuites peuvent vous prévenir de toute reorg de profondeur 2 ou plus.</p>'),
        'es': (
            '¿Qué es una reorganización (reorg) de Monero?',
            'Cómo ocurren las reorganizaciones de la cadena de Monero, por qué las reorgs profundas importan para las '
            'confirmaciones y cómo seguirlas en vivo.',
            '<p>Una reorganización de la cadena (reorg) ocurre cuando los nodos abandonan la cadena que seguían por una rama '
            'competidora con más trabajo acumulado. Los bloques de la rama abandonada quedan huérfanos; sus transacciones vuelven '
            'a la mempool y normalmente se minan de nuevo en la nueva rama.</p>'
            '<h2>Las reorgs poco profundas son normales</h2><p>A veces dos mineros encuentran un bloque a la misma altura con '
            'segundos de diferencia. Durante un momento, parte de la red sigue cada bloque, hasta que el siguiente bloque decide. '
            'Una reorg de profundidad 1 es habitual e inofensiva. Con un bloque cada dos minutos y unos segundos de propagación '
            'por el mundo, se esperan varias carreras así por semana. Todas aparecen en la página de '
            '<a href="/orphans">bloques huérfanos</a>.</p>'
            '<h2>Las reorgs profundas son una señal de ataque</h2><p>Cuando un minero o un pool con una gran parte del hashrate '
            'retiene sus bloques y publica de golpe una rama privada más larga, se reemplazan varios bloques a la vez. El 14 de '
            'septiembre de 2025, una cadena alternativa reemplazó 18 bloques de Monero, más allá de las diez confirmaciones que la '
            'mayoría de servicios considera definitivas. Un pago que parecía confirmado puede revertirse con una reorg así.</p>'
            '<h2>Qué significa para las confirmaciones</h2><p>Monero bloquea las salidas durante diez bloques, y la mayoría de '
            'exchanges espera diez confirmaciones o más. Es seguro frente a bifurcaciones accidentales, no frente a un minero que '
            'controla una gran parte del hashrate. Cuanto más concentrada está la minería, más confirmaciones merece un pago '
            'grande. Nuestra <a href="/confirmations">página de confirmaciones</a> convierte la concentración actual en una recomendación.</p>'
            '<h2>Cómo las detectamos</h2><p>Nuestro propio nodo se revisa cada 30 segundos sobre una ventana móvil de bloques '
            'recientes. Cuando un bloque registrado deja de estar en la cadena canónica, guardamos el punto de bifurcación, la '
            'profundidad, los bloques de cada lado y las transacciones desplazadas. Nada se deduce de exploradores de terceros.</p>'
            '<h2>Seguirlo en vivo</h2><p>Todas las reorgs que hemos visto, con su punto de bifurcación y profundidad: '
            '<a href="/reorgs">historial de reorgs</a>. El <a href="/es/">panel</a> dibuja la cadena y sus bifurcaciones en tiempo '
            'real, y las <a href="/alerts">alertas</a> gratuitas pueden avisarte de cualquier reorg de profundidad 2 o más.</p>'),
    },
    'selfish-mining': {
        'en': (
            'Selfish mining on Monero, explained',
            'What selfish mining is, how it shows up in orphan blocks and reorgs, and how to check pool concentration on Monero.',
            '<p>Selfish mining is a strategy where a miner keeps the blocks it finds private instead of publishing them at once. '
            'While honest miners work on the public chain, the selfish miner extends its own branch, then publishes it when that '
            'makes honest blocks lose the race. The honest blocks become orphans and their rewards are lost.</p>'
            '<h2>Why it pays</h2><p>Above roughly a third of the hashrate, a selfish miner can earn more than its fair share, '
            'because it wastes the work of others. The threshold drops if the attacker is well connected and wins most ties. '
            'With a majority of the hashrate, it can rewrite recent history at will.</p>'
            '<h2>How it shows up in the data</h2><ul><li>More orphan blocks than usual, often lost by the same pools '
            '(<a href="/orphans">orphan blocks</a>);</li><li>reorgs deeper than one block (<a href="/reorgs">reorg history</a>);</li>'
            '<li>one pool\'s share of blocks rising quickly (<a href="/pools">pool distribution</a>);</li>'
            '<li>bursts of blocks from the same miner published within seconds of each other.</li></ul>'
            '<h2>Monero has seen it</h2><p>In 2025, the Qubic project directed a large share of the hashrate at Monero and '
            'published withheld blocks in batches, causing repeated reorgs including the 18-block reorg of 14 September. It '
            'showed that the attack is not theoretical on a CPU-mined chain.</p>'
            '<h2>The defense is decentralization</h2><p>No single pool should approach a third of the blocks. The '
            '<a href="/learn/nakamoto-coefficient">Nakamoto coefficient</a>, the smallest number of pools that together produce '
            'more than half of the blocks, summarizes it in one number. Mining on P2Pool or a small pool keeps it high.</p>'),
        'fr': (
            'Le minage égoïste sur Monero, expliqué',
            'Ce qu\'est le minage égoïste, comment il apparaît dans les blocs orphelins et les reorgs, et comment vérifier la '
            'concentration des pools sur Monero.',
            '<p>Le minage égoïste (selfish mining) est une stratégie où un mineur garde secrets les blocs qu\'il trouve au lieu de '
            'les publier aussitôt. Pendant que les mineurs honnêtes travaillent sur la chaîne publique, le mineur égoïste prolonge '
            'sa propre branche, puis la publie au moment où les blocs honnêtes perdent la course. Ces derniers deviennent '
            'orphelins et leurs récompenses sont perdues.</p>'
            '<h2>Pourquoi c\'est rentable</h2><p>Au-delà d\'environ un tiers du hashrate, un mineur égoïste peut gagner plus que sa '
            'juste part, parce qu\'il gaspille le travail des autres. Le seuil baisse si l\'attaquant est bien connecté et gagne '
            'la plupart des égalités. Avec la majorité du hashrate, il peut réécrire l\'historique récent à volonté.</p>'
            '<h2>Ce que montrent les données</h2><ul><li>Plus de blocs orphelins que d\'habitude, souvent perdus par les mêmes '
            'pools (<a href="/orphans">blocs orphelins</a>) ;</li><li>des reorgs de plus d\'un bloc (<a href="/reorgs">historique '
            'des reorgs</a>) ;</li><li>la part d\'un pool qui grimpe vite (<a href="/pools">répartition des pools</a>) ;</li>'
            '<li>des rafales de blocs du même mineur publiés à quelques secondes d\'écart.</li></ul>'
            '<h2>Monero l\'a déjà vécu</h2><p>En 2025, le projet Qubic a dirigé une grosse part du hashrate vers Monero et publié '
            'des blocs retenus par paquets, provoquant des reorgs répétées, dont celle de 18 blocs du 14 septembre. L\'attaque '
            'n\'a rien de théorique sur une chaîne minée au processeur.</p>'
            '<h2>La défense, c\'est la décentralisation</h2><p>Aucun pool ne devrait approcher le tiers des blocs. Le '
            '<a href="/fr/learn/nakamoto-coefficient">coefficient de Nakamoto</a>, le plus petit nombre de pools qui produisent '
            'ensemble plus de la moitié des blocs, le résume en un chiffre. Miner sur P2Pool ou sur un petit pool le maintient élevé.</p>'),
        'es': (
            'La minería egoísta en Monero, explicada',
            'Qué es la minería egoísta, cómo aparece en los bloques huérfanos y las reorgs, y cómo comprobar la concentración '
            'de pools en Monero.',
            '<p>La minería egoísta (selfish mining) es una estrategia en la que un minero guarda en secreto los bloques que '
            'encuentra en lugar de publicarlos enseguida. Mientras los mineros honestos trabajan en la cadena pública, el minero '
            'egoísta alarga su propia rama y la publica cuando eso hace perder la carrera a los bloques honestos. Esos bloques '
            'quedan huérfanos y sus recompensas se pierden.</p>'
            '<h2>Por qué es rentable</h2><p>Por encima de aproximadamente un tercio del hashrate, un minero egoísta puede ganar más '
            'de lo que le corresponde, porque desperdicia el trabajo de los demás. El umbral baja si el atacante está bien '
            'conectado y gana la mayoría de los empates. Con la mayoría del hashrate, puede reescribir la historia reciente a voluntad.</p>'
            '<h2>Cómo se ve en los datos</h2><ul><li>Más bloques huérfanos de lo normal, a menudo perdidos por los mismos pools '
            '(<a href="/orphans">bloques huérfanos</a>);</li><li>reorgs de más de un bloque (<a href="/reorgs">historial de '
            'reorgs</a>);</li><li>la cuota de un pool que sube rápido (<a href="/pools">distribución de pools</a>);</li>'
            '<li>ráfagas de bloques del mismo minero publicados con segundos de diferencia.</li></ul>'
            '<h2>Monero ya lo ha vivido</h2><p>En 2025, el proyecto Qubic dirigió una gran parte del hashrate hacia Monero y '
            'publicó bloques retenidos por lotes, causando reorgs repetidas, entre ellas la de 18 bloques del 14 de septiembre. '
            'El ataque no es teórico en una cadena minada con CPU.</p>'
            '<h2>La defensa es la descentralización</h2><p>Ningún pool debería acercarse a un tercio de los bloques. El '
            '<a href="/es/learn/nakamoto-coefficient">coeficiente de Nakamoto</a>, el menor número de pools que juntos producen '
            'más de la mitad de los bloques, lo resume en una cifra. Minar en P2Pool o en un pool pequeño lo mantiene alto.</p>'),
    },
    'pool-attribution': {
        'en': (
            'How Monero blocks are attributed to mining pools',
            'Why attributing Monero blocks to pools is hard, and how monerometrics verifies it with view keys and pool block lists.',
            '<p>A Monero block does not say who mined it: the coinbase output goes to a one-time stealth address, unreadable '
            'without the wallet\'s private view key. Attribution has to come from somewhere else.</p>'
            '<h2>Proven by view key</h2><p>Some pools publish the view key of their payout wallet. With it, anyone can check '
            'cryptographically that a block\'s coinbase output belongs to that pool. This is the strongest form of attribution: '
            'it does not depend on the pool telling the truth, only on mathematics.</p>'
            '<h2>Listed by the pool</h2><p>Most pools publish the list of blocks they found. We match each block hash against those '
            'lists. This depends on the pool being honest and on its API being up; a pool\'s list can also arrive late, so the most '
            'recent blocks may be attributed with a delay. A pool claiming far more blocks than its stated hashrate allows is a '
            'warning sign, and we cross-check claims over time.</p>'
            '<h2>Unattributed stays unattributed</h2><p>Blocks that match no known pool are not guessed. They are counted as '
            'unattributed, and they stay in the denominator of every share, so no pool looks larger than it is. Solo miners, '
            'private farms and pools without a public API all end up here.</p>'
            '<h2>Why it matters</h2><p>Every centralization metric, from the largest pool\'s share to the '
            '<a href="/learn/nakamoto-coefficient">Nakamoto coefficient</a>, is only as good as the attribution behind it. '
            'Each block page shows how its pool was identified.</p>'
            '<p>See the result on the <a href="/pools">pool distribution</a> page, or check a single block, for example '
            'the <a href="/block/{tip}">latest block</a>.</p>'),
        'fr': (
            'Comment les blocs Monero sont attribués aux pools de minage',
            'Pourquoi attribuer un bloc Monero à un pool est difficile, et comment monerometrics le vérifie avec les clés '
            'de vue et les listes de blocs des pools.',
            '<p>Un bloc Monero ne dit pas qui l\'a miné : la sortie coinbase part vers une adresse furtive à usage unique, '
            'illisible sans la clé de vue privée du portefeuille. L\'attribution doit donc venir d\'ailleurs.</p>'
            '<h2>Prouvée par clé de vue</h2><p>Certains pools publient la clé de vue de leur portefeuille de paiement. Avec elle, '
            'n\'importe qui peut vérifier cryptographiquement que la sortie coinbase d\'un bloc appartient à ce pool. C\'est la '
            'forme d\'attribution la plus solide : elle ne dépend pas de l\'honnêteté du pool, seulement des mathématiques.</p>'
            '<h2>Déclarée par le pool</h2><p>La plupart des pools publient la liste des blocs qu\'ils ont trouvés. Nous comparons '
            'chaque hash de bloc à ces listes. Cela suppose que le pool soit honnête et que son API réponde ; une liste peut aussi '
            'arriver en retard, donc les blocs les plus récents peuvent être attribués avec un délai. Un pool qui revendique bien '
            'plus de blocs que son hashrate ne le permet est un signal d\'alerte, et nous recoupons les déclarations dans le temps.</p>'
            '<h2>Non attribué reste non attribué</h2><p>Les blocs qui ne correspondent à aucun pool connu ne sont pas devinés. Ils '
            'sont comptés comme non attribués et restent au dénominateur de chaque part, pour qu\'aucun pool ne paraisse plus gros '
            'qu\'il ne l\'est. Mineurs solo, fermes privées et pools sans API publique finissent tous ici.</p>'
            '<h2>Pourquoi c\'est important</h2><p>Chaque mesure de centralisation, de la part du plus gros pool au '
            '<a href="/fr/learn/nakamoto-coefficient">coefficient de Nakamoto</a>, ne vaut que par l\'attribution qui la sous-tend. '
            'Chaque page de bloc indique comment son pool a été identifié.</p>'
            '<p>Voir le résultat sur la page de <a href="/pools">répartition des pools</a>, ou vérifier un bloc précis, par exemple '
            'le <a href="/block/{tip}">dernier bloc</a>.</p>'),
        'es': (
            'Cómo se atribuyen los bloques de Monero a los pools de minería',
            'Por qué atribuir un bloque de Monero a un pool es difícil, y cómo monerometrics lo verifica con claves de vista y '
            'listas de bloques de los pools.',
            '<p>Un bloque de Monero no dice quién lo minó: la salida coinbase va a una dirección oculta de un solo uso, ilegible '
            'sin la clave de vista privada de la cartera. La atribución tiene que venir de otra parte.</p>'
            '<h2>Probada con clave de vista</h2><p>Algunos pools publican la clave de vista de su cartera de pagos. Con ella, '
            'cualquiera puede comprobar criptográficamente que la salida coinbase de un bloque pertenece a ese pool. Es la forma '
            'de atribución más sólida: no depende de la honestidad del pool, solo de las matemáticas.</p>'
            '<h2>Declarada por el pool</h2><p>La mayoría de pools publica la lista de bloques que encontró. Comparamos cada hash '
            'con esas listas. Eso depende de que el pool sea honesto y de que su API responda; una lista también puede llegar '
            'tarde, así que los bloques más recientes pueden atribuirse con retraso. Un pool que reclama muchos más bloques de los '
            'que permite su hashrate es una señal de alerta, y contrastamos las declaraciones en el tiempo.</p>'
            '<h2>Lo no atribuido sigue sin atribuir</h2><p>Los bloques que no coinciden con ningún pool conocido no se adivinan. '
            'Se cuentan como no atribuidos y permanecen en el denominador de cada cuota, para que ningún pool parezca más grande '
            'de lo que es. Mineros en solitario, granjas privadas y pools sin API pública terminan aquí.</p>'
            '<h2>Por qué importa</h2><p>Cada métrica de centralización, desde la cuota del mayor pool hasta el '
            '<a href="/es/learn/nakamoto-coefficient">coeficiente de Nakamoto</a>, vale lo que vale la atribución que la sostiene. '
            'Cada página de bloque indica cómo se identificó su pool.</p>'
            '<p>Mira el resultado en la página de <a href="/pools">distribución de pools</a>, o comprueba un bloque concreto, por '
            'ejemplo el <a href="/block/{tip}">último bloque</a>.</p>'),
    },
    'nakamoto-coefficient': {
        'en': (
            'The Nakamoto coefficient of Monero',
            'What the Nakamoto coefficient measures, how it is computed for Monero mining pools, and why a low value is a risk.',
            '<p>The Nakamoto coefficient is the smallest number of independent entities that together control more than half '
            'of a system. For Monero mining, it is the smallest number of pools that together found more than 50% of the '
            'recent blocks.</p>'
            '<h2>How we compute it</h2><p>We sort the pools by the number of blocks they found over a window (24 hours, 7 days '
            'or 30 days), then add their shares from the largest down until the total passes 50%. The number of pools needed is '
            'the coefficient. Unattributed blocks stay in the total but are credited to no pool, which makes the figure a '
            'ceiling: if some of them belong to a pool already counted, the true coefficient is lower, never higher.</p>'
            '<h2>Why 50% matters</h2><p>An entity with a majority of the hashrate can build a private chain faster than everyone '
            'else and replace recent blocks at will: reverse payments, censor transactions, orphan competitors. A coefficient of '
            '1 means one pool could do it alone; 2 or 3 means a handful of operators would only need to agree. Well before 50%, '
            'a pool above a third of the hashrate can already profit from <a href="/learn/selfish-mining">selfish mining</a>.</p>'
            '<h2>Pools are not miners</h2><p>A pool is an operator that coordinates thousands of individual miners. Miners can '
            'leave a pool in minutes, which limits abuse, but the pool operator still chooses which blocks to build on and which '
            'transactions to include. P2Pool removes that operator: it is a decentralized pool where every miner builds its own '
            'blocks, so its share counts towards decentralization.</p>'
            '<h2>Read it live</h2><p>The current value, and how it moved over time, is on the <a href="/pools">pool distribution</a> '
            'page and in the mining section of the <a href="/#mining">dashboard</a>. Free <a href="/alerts">alerts</a> fire when '
            'it drops to 2 or 1 and stays there, or when one pool holds more than 40% of the blocks.</p>'),
        'fr': (
            'Le coefficient de Nakamoto de Monero',
            'Ce que mesure le coefficient de Nakamoto, comment il se calcule pour les pools de minage Monero, et pourquoi une '
            'valeur basse est un risque.',
            '<p>Le coefficient de Nakamoto est le plus petit nombre d\'entités indépendantes qui contrôlent ensemble plus de la '
            'moitié d\'un système. Pour le minage de Monero, c\'est le plus petit nombre de pools qui ont trouvé ensemble plus de '
            '50 % des blocs récents.</p>'
            '<h2>Comment nous le calculons</h2><p>Nous classons les pools selon le nombre de blocs trouvés sur une période '
            '(24 heures, 7 jours ou 30 jours), puis nous additionnons leurs parts du plus gros au plus petit jusqu\'à dépasser '
            '50 %. Le nombre de pools nécessaires est le coefficient. Les blocs non attribués restent dans le total mais ne sont '
            'crédités à aucun pool, ce qui fait de ce chiffre un plafond : si une partie appartient à un pool déjà compté, le vrai '
            'coefficient est plus bas, jamais plus haut.</p>'
            '<h2>Pourquoi 50 %</h2><p>Une entité qui détient la majorité du hashrate peut construire une chaîne privée plus vite '
            'que tous les autres et remplacer les blocs récents à volonté : annuler des paiements, censurer des transactions, '
            'rendre orphelins ses concurrents. Un coefficient de 1 signifie qu\'un pool pourrait le faire seul ; 2 ou 3, qu\'il '
            'suffirait à une poignée d\'opérateurs de s\'entendre. Bien avant 50 %, un pool au-delà du tiers du hashrate peut déjà '
            'tirer profit du <a href="/fr/learn/selfish-mining">minage égoïste</a>.</p>'
            '<h2>Un pool n\'est pas un mineur</h2><p>Un pool est un opérateur qui coordonne des milliers de mineurs. Les mineurs '
            'peuvent le quitter en quelques minutes, ce qui limite les abus, mais l\'opérateur choisit toujours sur quels blocs '
            'construire et quelles transactions inclure. P2Pool supprime cet opérateur : c\'est un pool décentralisé où chaque '
            'mineur construit ses propres blocs, sa part compte donc pour la décentralisation.</p>'
            '<h2>À suivre en direct</h2><p>La valeur actuelle et son évolution sont sur la page de <a href="/pools">répartition des '
            'pools</a> et dans la section minage du <a href="/fr/#mining">tableau de bord</a>. Des <a href="/alerts">alertes</a> '
            'gratuites se déclenchent quand il tombe à 2 ou 1 et y reste, ou quand un pool garde plus de 40 % des blocs.</p>'),
        'es': (
            'El coeficiente de Nakamoto de Monero',
            'Qué mide el coeficiente de Nakamoto, cómo se calcula para los pools de minería de Monero y por qué un valor bajo '
            'es un riesgo.',
            '<p>El coeficiente de Nakamoto es el menor número de entidades independientes que juntas controlan más de la mitad '
            'de un sistema. En la minería de Monero, es el menor número de pools que juntos encontraron más del 50 % de los '
            'bloques recientes.</p>'
            '<h2>Cómo lo calculamos</h2><p>Ordenamos los pools por el número de bloques encontrados en un periodo (24 horas, '
            '7 días o 30 días) y sumamos sus cuotas de mayor a menor hasta superar el 50 %. El número de pools necesarios es el '
            'coeficiente. Los bloques no atribuidos siguen en el total pero no se asignan a ningún pool, así que la cifra es '
            'un techo: si algunos pertenecen a un pool ya contado, el coeficiente real es más bajo, nunca más alto.</p>'
            '<h2>Por qué el 50 %</h2><p>Una entidad con la mayoría del hashrate puede construir una cadena privada más rápido que '
            'todos los demás y reemplazar bloques recientes a voluntad: revertir pagos, censurar transacciones, dejar huérfanos '
            'a sus competidores. Un coeficiente de 1 significa que un pool podría hacerlo solo; 2 o 3, que bastaría con que un '
            'puñado de operadores se pusiera de acuerdo. Mucho antes del 50 %, un pool por encima de un tercio del hashrate ya '
            'puede beneficiarse de la <a href="/es/learn/selfish-mining">minería egoísta</a>.</p>'
            '<h2>Un pool no es un minero</h2><p>Un pool es un operador que coordina a miles de mineros. Los mineros pueden irse '
            'en minutos, lo que limita los abusos, pero el operador sigue eligiendo sobre qué bloques construir y qué '
            'transacciones incluir. P2Pool elimina ese operador: es un pool descentralizado donde cada minero construye sus '
            'propios bloques, así que su cuota cuenta a favor de la descentralización.</p>'
            '<h2>Síguelo en vivo</h2><p>El valor actual y su evolución están en la página de <a href="/pools">distribución de '
            'pools</a> y en la sección de minería del <a href="/es/#mining">panel</a>. Las <a href="/alerts">alertas</a> '
            'gratuitas se activan cuando baja a 2 o 1 y se mantiene, o cuando un pool conserva más del 40 % de los bloques.</p>'),
    },
    'fcmp-plus-plus': {
        'en': (
            'FCMP++: full-chain membership proofs for Monero',
            'What FCMP++ changes in Monero, why it replaces ring signatures, where the upgrade stands and what to expect '
            'from the hard fork.',
            '<p>Today, every Monero input hides the coin being spent among 16 candidates: the real one and 15 decoys picked from '
            'the chain. This ring is what makes the sender ambiguous. FCMP++ (full-chain membership proofs, plus spend '
            'authorization and linkability) replaces the ring with a proof that the coin being spent is one of every output '
            'ever created on the chain, without revealing which.</p>'
            '<h2>Why rings were not enough</h2><p>Decoys are chosen by an algorithm, and an observer can sometimes tell real '
            'inputs from decoys: when decoy selection does not match real spending habits, when an output is known to be spent '
            'elsewhere, or when a powerful adversary floods the chain with its own outputs so that they show up as decoys. '
            'Research such as OSPEAD worked on these weaknesses for years. With FCMP++, the anonymity set is the whole chain, so '
            'these statistical attacks lose their grip.</p>'
            '<h2>How it works</h2><p>The outputs of the chain are organized in a large tree. A transaction proves, in zero '
            'knowledge, that it knows a path from one leaf of the tree to its root, and that it is allowed to spend that leaf. '
            'The construction builds on the Curve Trees research and uses a cycle of two elliptic curves, Helios and Selene. '
            'It ships with Carrot, a new addressing scheme that keeps existing addresses working.</p>'
            '<h2>Where it stands</h2><p>The research, the development and an integration audit have been funded by the Monero '
            'community through the CCS. A public beta of the next major release, v0.19, is being tested on a dedicated stress '
            'test network, and the developers track a launch checklist in the open. No hard fork date has been announced.</p>'
            '<h2>What changes for users</h2><p>Wallets and services will have to upgrade before the hard fork, and transactions '
            'will be heavier to verify than today. In exchange, the sender of a transaction becomes far harder to trace, and the '
            'Rust node Cuprate is also adding support. We follow the upgrade in the cryptography section of the '
            '<a href="/#crypto">dashboard</a>, next to our watch of <a href="/learn/post-quantum-monero">post-quantum research</a>.</p>'),
        'fr': (
            'FCMP++ : les preuves d\'appartenance à toute la chaîne pour Monero',
            'Ce que FCMP++ change dans Monero, pourquoi il remplace les signatures en anneau, où en est la mise à jour et à quoi '
            's\'attendre au hard fork.',
            '<p>Aujourd\'hui, chaque entrée Monero cache la pièce dépensée parmi 16 candidates : la vraie et 15 leurres tirés de la '
            'chaîne. Cet anneau rend l\'expéditeur ambigu. FCMP++ (full-chain membership proofs, avec autorisation de dépense et '
            'liaison) remplace l\'anneau par une preuve que la pièce dépensée fait partie de toutes les sorties jamais créées sur '
            'la chaîne, sans révéler laquelle.</p>'
            '<h2>Pourquoi les anneaux ne suffisaient pas</h2><p>Les leurres sont choisis par un algorithme, et un observateur peut '
            'parfois distinguer la vraie entrée des leurres : quand la sélection ne ressemble pas aux vraies habitudes de '
            'dépense, quand une sortie est connue comme dépensée ailleurs, ou quand un adversaire puissant inonde la chaîne de ses '
            'propres sorties pour qu\'elles servent de leurres. Des travaux comme OSPEAD ont combattu ces faiblesses pendant des '
            'années. Avec FCMP++, l\'ensemble d\'anonymat devient la chaîne entière, et ces attaques statistiques perdent prise.</p>'
            '<h2>Comment ça marche</h2><p>Les sorties de la chaîne sont rangées dans un grand arbre. Une transaction prouve, sans '
            'rien divulguer, qu\'elle connaît un chemin d\'une feuille jusqu\'à la racine, et qu\'elle a le droit de dépenser cette '
            'feuille. La construction s\'appuie sur la recherche Curve Trees et utilise un cycle de deux courbes elliptiques, '
            'Helios et Selene. Elle arrive avec Carrot, un nouveau schéma d\'adresses qui garde les adresses existantes valides.</p>'
            '<h2>Où en est le projet</h2><p>La recherche, le développement et un audit d\'intégration ont été financés par la '
            'communauté Monero via le CCS. Une bêta publique de la prochaine version majeure, v0.19, est testée sur un réseau de '
            'test de charge dédié, et les développeurs tiennent une liste de lancement publique. Aucune date de hard fork n\'est '
            'annoncée.</p>'
            '<h2>Ce qui change pour les utilisateurs</h2><p>Portefeuilles et services devront se mettre à jour avant le hard fork, '
            'et les transactions seront plus lourdes à vérifier qu\'aujourd\'hui. En échange, l\'expéditeur d\'une transaction '
            'devient bien plus difficile à tracer, et le nœud Rust Cuprate ajoute aussi la prise en charge. Nous suivons la mise à '
            'jour dans la section cryptographie du <a href="/fr/#crypto">tableau de bord</a>, à côté de notre veille sur la '
            '<a href="/fr/learn/post-quantum-monero">recherche post-quantique</a>.</p>'),
        'es': (
            'FCMP++: pruebas de pertenencia a toda la cadena para Monero',
            'Qué cambia FCMP++ en Monero, por qué reemplaza las firmas en anillo, en qué punto está la actualización y qué '
            'esperar del hard fork.',
            '<p>Hoy, cada entrada de Monero oculta la moneda gastada entre 16 candidatas: la real y 15 señuelos tomados de la '
            'cadena. Ese anillo es lo que hace ambiguo al remitente. FCMP++ (full-chain membership proofs, con autorización de '
            'gasto y vinculación) reemplaza el anillo por una prueba de que la moneda gastada es una de todas las salidas creadas '
            'en la cadena, sin revelar cuál.</p>'
            '<h2>Por qué los anillos no bastaban</h2><p>Los señuelos los elige un algoritmo, y un observador a veces puede '
            'distinguir la entrada real: cuando la selección no se parece a los hábitos reales de gasto, cuando se sabe que una '
            'salida se gastó en otro lugar, o cuando un adversario poderoso inunda la cadena con sus propias salidas para que '
            'aparezcan como señuelos. Trabajos como OSPEAD combatieron estas debilidades durante años. Con FCMP++, el conjunto de '
            'anonimato es toda la cadena y esos ataques estadísticos pierden fuerza.</p>'
            '<h2>Cómo funciona</h2><p>Las salidas de la cadena se organizan en un gran árbol. Una transacción demuestra, sin revelar '
            'nada, que conoce un camino de una hoja hasta la raíz y que puede gastar esa hoja. La construcción se basa en la '
            'investigación Curve Trees y usa un ciclo de dos curvas elípticas, Helios y Selene. Llega junto con Carrot, un nuevo '
            'esquema de direcciones que mantiene válidas las direcciones existentes.</p>'
            '<h2>En qué punto está</h2><p>La investigación, el desarrollo y una auditoría de integración han sido financiados por '
            'la comunidad de Monero a través del CCS. Una beta pública de la próxima versión mayor, v0.19, se prueba en una red de '
            'pruebas de carga dedicada, y los desarrolladores mantienen una lista de lanzamiento pública. No se ha anunciado '
            'fecha para el hard fork.</p>'
            '<h2>Qué cambia para los usuarios</h2><p>Carteras y servicios tendrán que actualizarse antes del hard fork, y las '
            'transacciones serán más pesadas de verificar que hoy. A cambio, el remitente de una transacción será mucho más '
            'difícil de rastrear, y el nodo en Rust Cuprate también está añadiendo soporte. Seguimos la actualización en la '
            'sección de criptografía del <a href="/es/#crypto">panel</a>, junto a nuestro seguimiento de la '
            '<a href="/es/learn/post-quantum-monero">investigación poscuántica</a>.</p>'),
    },
    'post-quantum-monero': {
        'en': (
            'Monero and quantum computers: the post-quantum question',
            'What a large quantum computer would break in Monero, what stays safe, and what the Monero Research Lab is '
            'studying to prepare.',
            '<p>Monero\'s cryptography rests on elliptic curves. Its signatures, stealth addresses and key images all assume that '
            'recovering a private key from a public key is infeasible. A large enough quantum computer running Shor\'s algorithm '
            'would make that feasible. No such machine exists today, but the question is open because the chain is public '
            'forever.</p>'
            '<h2>What would break</h2><ul><li><b>Spending:</b> an attacker could derive the private key behind a public key and '
            'sign spends that are not theirs.</li><li><b>Privacy of the past:</b> data recorded today could be analyzed later. '
            'This is the "harvest now, decrypt later" risk: transaction graphs hidden today could be partly reopened by a future '
            'quantum adversary.</li><li><b>Supply checks:</b> the proofs that no coins are created out of thin air rely on the '
            'same hardness assumptions.</li></ul>'
            '<h2>What stays safe</h2><p>Amounts are hidden with Pedersen commitments, which are perfectly hiding: even unlimited '
            'computing power cannot recover the amount from the commitment alone. Hash functions and the RandomX proof of work '
            'are only weakened, not broken, by known quantum algorithms. Carrot, the addressing scheme that ships with '
            '<a href="/learn/fcmp-plus-plus">FCMP++</a>, is designed so that someone who does not know your address cannot use a '
            'quantum computer to find the outputs you received.</p>'
            '<h2>What researchers are studying</h2><p>The Monero Research Lab has open discussions on post-quantum signatures, '
            'lattice-based schemes such as Raccoon for spend authorization, post-quantum key exchange for addresses, and larger '
            'elliptic curves as an interim margin. None of these is scheduled yet: post-quantum schemes are much larger than '
            'today\'s, and fitting them into a private, compact chain is an open problem.</p>'
            '<h2>How we follow it</h2><p>Our research watch looks for new papers and Monero Research Lab issues every ten minutes and rates '
            'how much each one threatens Monero\'s cryptography. It is in the cryptography section of the '
            '<a href="/#crypto">dashboard</a>, and free <a href="/alerts">alerts</a> can notify you when a paper is rated moderate '
            'or higher.</p>'),
        'fr': (
            'Monero et les ordinateurs quantiques : la question post-quantique',
            'Ce qu\'un grand ordinateur quantique casserait dans Monero, ce qui resterait sûr, et ce qu\'étudie le Monero '
            'Research Lab pour s\'y préparer.',
            '<p>La cryptographie de Monero repose sur les courbes elliptiques. Ses signatures, ses adresses furtives et ses key '
            'images supposent toutes qu\'il est impossible de retrouver une clé privée à partir d\'une clé publique. Un ordinateur '
            'quantique assez puissant, avec l\'algorithme de Shor, le rendrait possible. Une telle machine n\'existe pas '
            'aujourd\'hui, mais la question se pose parce que la chaîne reste publique pour toujours.</p>'
            '<h2>Ce qui casserait</h2><ul><li><b>Les dépenses :</b> un attaquant pourrait retrouver la clé privée derrière une clé '
            'publique et signer des dépenses qui ne sont pas les siennes.</li><li><b>La confidentialité du passé :</b> les données '
            'enregistrées aujourd\'hui pourraient être analysées plus tard. C\'est le risque « collecter maintenant, déchiffrer '
            'plus tard » : des graphes de transactions cachés aujourd\'hui pourraient être en partie rouverts par un futur '
            'adversaire quantique.</li><li><b>Le contrôle de l\'offre :</b> les preuves qu\'aucune pièce n\'est créée à partir de '
            'rien reposent sur les mêmes hypothèses.</li></ul>'
            '<h2>Ce qui resterait sûr</h2><p>Les montants sont cachés par des engagements de Pedersen, parfaitement masquants : '
            'même une puissance de calcul illimitée ne retrouve pas le montant à partir du seul engagement. Les fonctions de '
            'hachage et la preuve de travail RandomX ne sont qu\'affaiblies, pas cassées, par les algorithmes quantiques connus. '
            'Carrot, le schéma d\'adresses qui arrive avec <a href="/fr/learn/fcmp-plus-plus">FCMP++</a>, est conçu pour que '
            'quelqu\'un qui ne connaît pas votre adresse ne puisse pas se servir d\'un ordinateur quantique pour retrouver les '
            'sorties que vous avez reçues.</p>'
            '<h2>Ce qu\'étudient les chercheurs</h2><p>Le Monero Research Lab a des discussions ouvertes sur les signatures '
            'post-quantiques, les schémas à base de réseaux euclidiens comme Raccoon pour l\'autorisation de dépense, l\'échange '
            'de clés post-quantique pour les adresses, et des courbes elliptiques plus grandes comme marge provisoire. Rien n\'est '
            'encore planifié : les schémas post-quantiques sont bien plus volumineux que ceux d\'aujourd\'hui, et les faire tenir '
            'dans une chaîne privée et compacte reste un problème ouvert.</p>'
            '<h2>Comment nous le suivons</h2><p>Notre veille cherche toutes les dix minutes les nouveaux articles et les issues du Monero '
            'Research Lab, et note à quel point chacun menace la cryptographie de Monero. Elle se trouve dans la section '
            'cryptographie du <a href="/fr/#crypto">tableau de bord</a>, et des <a href="/alerts">alertes</a> gratuites peuvent '
            'vous prévenir quand un article est jugé modéré ou plus.</p>'),
        'es': (
            'Monero y los ordenadores cuánticos: la cuestión poscuántica',
            'Qué rompería en Monero un gran ordenador cuántico, qué seguiría siendo seguro y qué estudia el Monero Research Lab '
            'para prepararse.',
            '<p>La criptografía de Monero se basa en curvas elípticas. Sus firmas, direcciones ocultas y key images suponen que '
            'es imposible recuperar una clave privada a partir de una clave pública. Un ordenador cuántico lo bastante grande, '
            'con el algoritmo de Shor, lo haría posible. Esa máquina no existe hoy, pero la pregunta sigue abierta porque la '
            'cadena es pública para siempre.</p>'
            '<h2>Qué se rompería</h2><ul><li><b>El gasto:</b> un atacante podría obtener la clave privada detrás de una clave '
            'pública y firmar gastos que no son suyos.</li><li><b>La privacidad del pasado:</b> los datos registrados hoy podrían '
            'analizarse más tarde. Es el riesgo de «recolectar ahora, descifrar después»: grafos de transacciones ocultos hoy '
            'podrían reabrirse en parte por un futuro adversario cuántico.</li><li><b>El control del suministro:</b> las pruebas '
            'de que no se crean monedas de la nada dependen de las mismas hipótesis.</li></ul>'
            '<h2>Qué seguiría siendo seguro</h2><p>Los importes se ocultan con compromisos de Pedersen, que son perfectamente '
            'ocultantes: ni siquiera una potencia de cálculo ilimitada recupera el importe solo a partir del compromiso. Las '
            'funciones hash y la prueba de trabajo RandomX solo se debilitan, no se rompen, con los algoritmos cuánticos '
            'conocidos. Carrot, el esquema de direcciones que llega con <a href="/es/learn/fcmp-plus-plus">FCMP++</a>, está '
            'diseñado para que alguien que no conoce tu dirección no pueda usar un ordenador cuántico para encontrar las salidas '
            'que recibiste.</p>'
            '<h2>Qué estudian los investigadores</h2><p>El Monero Research Lab tiene debates abiertos sobre firmas poscuánticas, '
            'esquemas basados en retículos como Raccoon para la autorización de gasto, intercambio de claves poscuántico para las '
            'direcciones y curvas elípticas más grandes como margen provisional. Nada está planificado todavía: los esquemas '
            'poscuánticos son mucho más grandes que los actuales, y encajarlos en una cadena privada y compacta es un problema abierto.</p>'
            '<h2>Cómo lo seguimos</h2><p>Nuestro seguimiento busca cada diez minutos los nuevos artículos y los issues del Monero Research '
            'Lab, y valora cuánto amenaza cada uno la criptografía de Monero. Está en la sección de criptografía del '
            '<a href="/es/#crypto">panel</a>, y las <a href="/alerts">alertas</a> gratuitas pueden avisarte cuando un artículo se '
            'valora como moderado o más.</p>'),
    },
}

# Guides proposes en fin de page de bloc et de pool.
RELATED = {
    'block': ('monero-reorg', 'pool-attribution', 'selfish-mining'),
    'pool': ('nakamoto-coefficient', 'pool-attribution', 'selfish-mining'),
}
