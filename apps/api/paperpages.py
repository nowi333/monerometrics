"""Pages /paper/<slug> : un article de la veille, explique en langage simple.

Seuls les articles notes moderes ou plus, et dont le worker a ecrit
l'explication (`review.detail`), ont une page. Les autres renvoient vers
l'original. Rendu cote serveur : le lien partage montre un apercu et la page se
lit sans JavaScript.
"""
import io
import json
import re
import time
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from PIL import Image, ImageDraw

import cards
import seo
from db import get_pool

router = APIRouter(prefix='/seo', include_in_schema=False)
e = seo.e
MIN_LEVEL = 2
LANGS = ('en', 'fr', 'es')
LEVELS = {'en': ['None', 'Low', 'Moderate', 'High', 'Critical'],
          'fr': ['Aucun', 'Faible', 'Modéré', 'Élevé', 'Critique'],
          'es': ['Ninguno', 'Bajo', 'Moderado', 'Alto', 'Crítico']}
TONES = {'gray': '--dim', 'orange': '--acc', 'green': '--ok', 'amber': '--warn', 'red': '--bad', 'blue': '--info',
         'missing': '--l3'}
T = {
    'en': {'language': 'Language', 'back': 'Cryptography watch', 'risk': 'Risk for Monero', 'break': 'Practical break', 'none': 'None', 'yes': 'Yes',
           'date': 'Published', 'source': 'Source', 'share': 'Share on X', 'copy': 'Copy link', 'copied': 'Copied',
           'read': 'Read the original', 'summary': 'The paper in short', 'impact': 'What it changes for Monero',
           'small': 'smaller keys', 'large': 'larger keys', 'rating': '{} risk',
           'foot': 'Summary written by Claude from the abstract published by the authors, not from the full paper.'},
    'fr': {'language': 'Langue', 'back': 'Veille cryptographique', 'risk': 'Risque Monero', 'break': 'Cassure pratique', 'none': 'Aucune', 'yes': 'Oui',
           'date': 'Publié le', 'source': 'Source', 'share': 'Partager sur X', 'copy': 'Copier le lien', 'copied': 'Copié',
           'read': 'Lire l’article original', 'summary': 'Le papier en résumé',
           'impact': 'Ce que ça change pour Monero', 'small': 'clés plus petites', 'large': 'clés plus grandes',
           'rating': 'Risque {}',
           'foot': 'Résumé écrit par Claude à partir du résumé publié par les auteurs, pas de l’article complet.'},
    'es': {'language': 'Idioma', 'back': 'Vigilancia criptográfica', 'risk': 'Riesgo Monero', 'break': 'Ruptura práctica', 'none': 'Ninguna', 'yes': 'Sí',
           'date': 'Publicado', 'source': 'Fuente', 'share': 'Compartir en X', 'copy': 'Copiar enlace', 'copied': 'Copiado',
           'read': 'Leer el original', 'summary': 'El artículo en resumen',
           'impact': 'Qué cambia para Monero', 'small': 'claves más pequeñas', 'large': 'claves más grandes',
           'rating': 'Riesgo {}',
           'foot': 'Resumen escrito por Claude a partir del resumen publicado por los autores, no del artículo completo.'},
}


def slug(item_id: str) -> str:
    """eprint:2026/3420 -> 2026-3420, arxiv:2612.13694 -> 2612.13694, URL -> dernier segment."""
    if re.match(r'https?://', item_id):
        s = re.sub(r'\.html?$', '', item_id.split('?')[0].rstrip('/').rsplit('/', 1)[-1])
    else:
        s = re.sub(r'^(eprint|arxiv):', '', item_id)
    return re.sub(r'[^a-z0-9.]+', '-', s.lower()).strip('-.')[:80]


def path(s: str, lang: str = 'en') -> str:
    return f'/paper/{s}' if lang == 'en' else f'/{lang}/paper/{s}'


def has_page(review: dict) -> bool:
    return int(review.get('level', 0)) >= MIN_LEVEL and bool(review.get('detail'))


# paper.js est garde en cache : changer ?v= a chaque modification du fichier.
CSS = """<style>
:root{--l3:#c2410c;--bad:#b91c1c;--info:#1d4ed8;--in:#eef1f5}
@media (prefers-color-scheme:dark){:root{--l3:#fb923c;--bad:#ef4444;--info:#3b82f6;--in:#0a0c12}}
:root[data-theme=light]{color-scheme:light;--bg:#eef1f5;--card:#fff;--chrome:#dde3eb;--bd:rgba(20,30,50,.11);--tx:#111620;--tx2:#283040;--dim:#566072;--acc:#c94a00;--ok:#15803d;--warn:#b45309;--l3:#c2410c;--bad:#b91c1c;--info:#1d4ed8;--in:#eef1f5}
:root[data-theme=dark]{color-scheme:dark;--bg:#0a0c12;--card:#151922;--chrome:#0a0c12;--bd:rgba(255,255,255,.08);--tx:#e6e8eb;--tx2:#b4b8bf;--dim:#8b9099;--acc:#ff6600;--ok:#22c55e;--warn:#f59e0b;--l3:#fb923c;--bad:#ef4444;--info:#3b82f6;--in:#0a0c12}
.pp,.pp *{min-width:0}.pp .back{display:flex;align-items:center;gap:12px;font-size:12px;letter-spacing:.14em;text-transform:uppercase;margin-bottom:12px}.pp .back a{color:var(--dim);text-decoration:none}.pp .back a:hover{color:var(--tx)}.pp .back:after{content:"";flex:1;height:1px;background:var(--bd)}
.pp .card{padding:24px;margin-bottom:16px;overflow:hidden}.pp .hd{display:flex;justify-content:space-between;align-items:flex-start;gap:16px}.pp h1{font-size:24px;line-height:1.3;font-weight:500;margin:0;text-wrap:balance}.pp h2{font-size:16px;font-weight:500;margin:0;line-height:1.4}.pp p{margin:0}
.badge{flex:none;color:var(--c);border:1px solid var(--c);border-radius:99px;padding:1px 10px;font-size:12px;font-weight:600;white-space:nowrap}.pp .sub{font-size:12px;color:var(--dim);margin-top:4px}
.ans{font-size:16px;color:var(--tx2);margin-top:12px!important;max-width:70ch}.ans b{color:var(--tx);font-weight:600}
.tiles{display:grid;grid-template-columns:repeat(4,1fr);gap:12px;margin-top:20px}.tile{background:var(--in);border:1px solid var(--bd);border-radius:8px;padding:10px 16px}.tile .l{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--dim)}.tile .v{font:18px/1.5 ui-monospace,"SF Mono",Menlo,monospace;overflow-wrap:anywhere}.tile .v.s{font-size:13px;line-height:2}
.mt{display:flex;gap:3px;margin-top:5px}.mt i{height:5px;flex:1;border-radius:1px;background:var(--bd)}.mt i.on{background:var(--c)}
.bt{display:flex;flex-wrap:wrap;gap:8px;margin-top:20px}.bt a,.bt button{display:inline-flex;align-items:center;justify-content:center;min-height:40px;padding:0 14px;border:1px solid var(--bd);border-radius:6px;font-family:inherit;font-size:13px;line-height:1.2;text-align:center;color:var(--tx);background:none;text-decoration:none;cursor:pointer}.bt a:hover,.bt button:hover{background:var(--in)}.bt .p{border-color:var(--acc);color:var(--acc)}
.g{display:grid;grid-template-columns:3fr 2fr;gap:16px}.txt{color:var(--tx2);line-height:1.7;margin-top:12px}.txt p+p{margin-top:12px}.txt .h{color:var(--tx)}
.pp .warn{font-size:13px;line-height:1.6;color:var(--l3);background:color-mix(in srgb,var(--l3) 9%,transparent);border-radius:6px;padding:8px 12px;margin-top:16px}
.bars{margin-top:20px;display:grid;gap:14px}.bars div{display:grid;grid-template-columns:240px 1fr 150px;gap:16px;align-items:center;font-size:14px}.bars b{font:14px ui-monospace,"SF Mono",Menlo,monospace;text-align:right}.bars u{display:block;height:6px;border-radius:3px;background:var(--in)}.bars i{display:block;height:6px;border-radius:3px;background:var(--k)}
.nm{display:flex;align-items:center;gap:8px}.nm:before{content:"";width:8px;height:8px;border-radius:2px;background:var(--k);flex:none}
.pp .fn{font-size:12px;color:var(--dim);margin-top:16px;max-width:90ch}.term{border-top:1px solid var(--bd);margin-top:20px;padding-top:14px;font-size:13px;color:var(--tx2)}.term b{display:block;font-size:14px;font-weight:500;color:var(--tx)}
.box{background:var(--in);border:1px solid var(--bd);border-radius:8px;margin-top:16px}.sq{--m:210px;padding:28px;display:flex;gap:64px;align-items:flex-end}.sq i{display:block;width:calc(var(--s)*var(--m));height:calc(var(--s)*var(--m));border:1px solid var(--k);border-radius:3px;background-color:color-mix(in srgb,var(--k) 22%,transparent);background-image:linear-gradient(var(--in) 1px,transparent 1px),linear-gradient(90deg,var(--in) 1px,transparent 1px);background-size:8px 8px}.sq b{display:block;font:500 20px ui-monospace,"SF Mono",Menlo,monospace;margin-top:12px;color:var(--k)}.sq span{display:block;font-size:13px;line-height:1.45;color:var(--tx2);max-width:26ch}
.chain{padding:32px 24px;display:flex}.chain div{flex:1;background:var(--card);border:1px solid var(--bd);border-left:4px solid var(--k);border-radius:4px;padding:12px 14px}.chain div.no{border-style:dashed;border-left-style:solid}.chain b{display:block;font-weight:500;font-size:14px}.chain span{display:block;font-size:13px;line-height:1.45;color:var(--dim);margin-top:3px}.chain em{flex:0 0 40px;align-self:center;height:2px;background:var(--ok)}.chain em.no{background:repeating-linear-gradient(90deg,var(--l3) 0 5px,transparent 5px 10px)}
.dots{display:grid;grid-template-columns:repeat(25,1fr);gap:5px;margin-top:20px}.dots i{height:22px;border-radius:3px;background:var(--ok);opacity:.85}.dots i.x{background:var(--l3)}.key{display:flex;flex-wrap:wrap;gap:8px 28px;margin-top:14px;font-size:13px;color:var(--tx2)}.key b{font:500 18px ui-monospace,"SF Mono",Menlo,monospace;margin-right:8px}
svg.cv{display:block;width:100%;height:auto;margin-top:16px}svg.cv text{font:12px -apple-system,Inter,sans-serif;fill:var(--dim)}.slim{display:none!important}
.lang{position:relative}.lang summary{list-style:none;width:40px;height:40px;display:flex;align-items:center;justify-content:center;border:1px solid var(--bd);border-radius:8px;cursor:pointer}.lang summary::-webkit-details-marker{display:none}.lang summary:hover{opacity:.8}.lang i{width:22px;height:15px;border-radius:3px;overflow:hidden;flex:none;box-shadow:0 0 0 1px color-mix(in srgb,var(--tx) 14%,transparent)}.lang summary i{width:20px;height:14px}.lang svg{display:block;width:100%;height:100%}
.lang div{position:absolute;right:0;top:48px;z-index:9;min-width:190px;padding:6px;background:var(--card);border:1px solid var(--bd);border-radius:12px;box-shadow:0 12px 32px rgba(0,0,0,.35)}.lang a{display:flex;align-items:center;gap:12px;padding:9px 12px;border-radius:8px;font-size:14px;font-weight:500;color:var(--tx);text-decoration:none}.lang a:hover{background:var(--in)}.lang a[aria-current]:after{content:"✓";margin-left:auto;color:var(--ok);font-weight:700}
@media(max-width:720px){header .lang{order:1}header nav{order:2;width:100%}header .live{order:3}main{padding:20px 12px}.pp .card{padding:16px}.pp h1{font-size:20px}.ans{font-size:15px}.tiles{grid-template-columns:1fr 1fr;gap:8px}.tile{padding:10px 12px}.tile .v{font-size:15px}.g{grid-template-columns:minmax(0,1fr);gap:0}.bars div{grid-template-columns:1fr auto;gap:6px 12px}.bars u{grid-column:1/-1;grid-row:2}.sq{--m:146px;padding:16px;gap:20px}.sq figure:first-child{flex:0 1 110px}.chain{flex-direction:column;padding:16px}.chain em{flex:0 0 18px;width:2px;align-self:flex-start;margin-left:20px}.chain em.no{background:repeating-linear-gradient(var(--l3) 0 4px,transparent 4px 8px)}.dots{grid-template-columns:repeat(20,1fr);gap:3px}.dots i{height:14px}.wide{display:none!important}.slim{display:block!important}.bt a,.bt button{flex:1 1 40%}}
.pp figure{margin:0}
</style><script src="/paper.js?v=2"></script>"""


FLAGS = {
    'en': '<svg viewBox="0 0 60 30" preserveAspectRatio="xMidYMid slice"><path fill="#012169" d="M0 0h60v30H0z"/><path d="M0 0l60 30M60 0L0 30" stroke="#fff" stroke-width="6"/>'
          '<path d="M0 0l60 30M60 0L0 30" stroke="#C8102E" stroke-width="4"/><path fill="#fff" d="M25 0h10v30H25zM0 10h60v10H0z"/><path fill="#C8102E" d="M27 0h6v30h-6zM0 12h60v6H0z"/></svg>',
    'fr': '<svg viewBox="0 0 3 2" preserveAspectRatio="none"><path fill="#0055A4" d="M0 0h1v2H0z"/><path fill="#fff" d="M1 0h1v2H1z"/><path fill="#EF4135" d="M2 0h1v2H2z"/></svg>',
    'es': '<svg viewBox="0 0 3 2" preserveAspectRatio="none"><path fill="#AA151B" d="M0 0h3v2H0z"/><path fill="#F1BF00" d="M0 .5h3v1H0z"/></svg>',
}
NAMES = {'en': 'English', 'es': 'Español', 'fr': 'Français'}


def switcher(s: str, lang: str) -> str:
    """Choix de la langue, comme sur le tableau de bord. Liens relatifs : ils marchent aussi sous /api/seo (onion)."""
    up = '../' if lang == 'en' else '../../'
    items = ''.join(
        f'<a href="{up}{"" if l == "en" else l + "/"}paper/{s}" lang="{l}" hreflang="{l}"{" aria-current=true" if l == lang else ""}>'
        f'<i aria-hidden="true">{FLAGS[l]}</i>{name}</a>' for l, name in NAMES.items())
    return f'<details class="lang"><summary aria-label="{T[lang]["language"]}"><i aria-hidden="true">{FLAGS[lang]}</i></summary><div>{items}</div></details>'


def _pick(o, lang: str) -> str:
    v = (o.get(lang) or o.get('en') or '') if isinstance(o, dict) else ''
    v = re.sub(r'(?<=\d) (?=\d{3}(?!\d)|%)', '\u00a0', str(v).strip())
    if lang == 'fr':
        v = re.sub(r' (?=[:;?!»])', '\u00a0', v).replace('« ', '«\u00a0')
    return v


def _tone(item: dict) -> str:
    return f'--k:var({TONES.get(item.get("tone"), "--dim")})'


def _bars(items, lang):
    top = max((float(i.get('amount') or 0) for i in items), default=0) or 1
    return '<div class="bars">' + ''.join(
        f'<div style="{_tone(i)}"><span class="nm">{e(_pick(i["label"], lang))}</span>'
        f'<u><i style="width:{max(1.0, min(100.0, 100 * float(i.get("amount") or 0) / top)):.1f}%"></i></u>'
        f'<b>{e(_pick(i["value"], lang))}</b></div>' for i in items) + '</div>'


def _squares(items, lang):
    # La surface, pas le cote, est proportionnelle a la valeur.
    items = items[:2]
    top = max((float(i.get('amount') or 0) for i in items), default=0) or 1
    return '<div class="box sq">' + ''.join(
        f'<figure style="{_tone(i)};--s:{max(0.03, (float(i.get("amount") or 0) / top) ** .5):.3f}"><i></i>'
        f'<b>{e(_pick(i["value"], lang))}</b><span>{e(_pick(i["label"], lang))}</span></figure>' for i in items) + '</div>'


def _chain(items, lang):
    out, prev = '', None
    for i in items[:4]:
        no = i.get('tone') == 'missing'
        if prev is not None:
            out += f'<em{" class=no" if no or prev else ""}></em>'
        out += (f'<div{" class=no" if no else ""} style="{_tone(i)}"><b>{e(_pick(i["label"], lang))}</b>'
                f'<span>{e(_pick(i["value"], lang))}</span></div>')
        prev = no
    return f'<div class="box chain">{out}</div>'


def _dots(items, lang):
    n = max(0, min(100, round(float(items[0].get('amount') or 0))))
    return ('<div class="dots">' + '<i class="x"></i>' * n + '<i></i>' * (100 - n) + '</div>'
            f'<div class="key"><span><b style="color:var(--l3)">{n}</b>{e(_pick(items[0]["label"], lang))}</span>'
            f'<span><b style="color:var(--ok)">{100 - n}</b>{e(_pick(items[1]["label"], lang))}</span></div>')


def _curve(w, h, cls, labels, t, narrow):
    def x(f): return 14 + f * (w - 28)
    def y(f): return h - 30 - f * (h - 50)
    def known(f): return .04 + .92 * f
    def new(f): return .3 + .34 * f / (f * .6 + .45) * .6
    cross = next(k / 1000 for k in range(1001) if known(k / 1000) >= new(k / 1000))

    def line(fn, a, b):
        return 'L'.join(f'{x(a + (b - a) * i / 40):.1f} {y(fn(a + (b - a) * i / 40)):.1f}' for i in range(41))
    m = .13
    grid = ''.join(f'<path d="M14 {y(g / 4):.1f}H{w - 14}" stroke="var(--bd)"/>' for g in range(5))
    dx, dy = (4, 34) if narrow else (12, 26)
    return (f'<svg class="cv {cls}" viewBox="0 0 {w} {h}" role="img" aria-label="{e(labels[3])}">{grid}'
            f'<path d="M{line(known, cross, 1)}L{line(new, 1, cross)}z" fill="var(--l3)" opacity=".12"/>'
            f'<path d="M{line(known, 0, 1)}" fill="none" stroke="var(--info)" stroke-width="1.8"/>'
            f'<path d="M{line(new, 0, 1)}" fill="none" stroke="var(--l3)" stroke-width="1.8"/>'
            f'<path d="M{x(m):.1f} {y(0)}V{y(1)}" stroke="var(--ok)" stroke-dasharray="4 4"/>'
            f'<circle cx="{x(m):.1f}" cy="{y(known(m)):.1f}" r="4" fill="var(--ok)"/>'
            f'<text x="{x(m) + 8:.1f}" y="{y(.93):.1f}" style="fill:var(--ok)">{e(labels[2])}</text>'
            f'<circle cx="{x(cross):.1f}" cy="{y(known(cross)):.1f}" r="4" fill="var(--card)" stroke="var(--l3)" stroke-width="2"/>'
            f'<text x="{x(cross) + dx:.1f}" y="{y(known(cross)) + dy:.1f}">{e(labels[3])}</text>'
            f'<text x="14" y="{h - 8}">{t["small"]}</text><text x="{w - 14}" y="{h - 8}" text-anchor="end">{t["large"]}</text></svg>')


def _crossover(items, lang):
    labels = [_pick(i['label'], lang) for i in items[:4]]
    return (_curve(1000, 300, 'wide', labels, T[lang], False) + _curve(340, 240, 'slim', labels, T[lang], True)
            + f'<div class="key"><span class="nm" style="--k:var(--info)">{e(labels[0])}</span>'
              f'<span class="nm" style="--k:var(--l3)">{e(labels[1])}</span></div>')


FIGURES = {'bars': (_bars, 2), 'squares': (_squares, 2), 'chain': (_chain, 2), 'dots': (_dots, 2), 'crossover': (_crossover, 4)}


def figure(f: dict | None, lang: str) -> str:
    draw, need = FIGURES.get((f or {}).get('type'), (None, 0))
    if not draw or len(f.get('items') or []) < need:
        return ''
    note, term = _pick(f.get('note'), lang), _pick(f.get('term'), lang)
    return (f'<section class="card"><h2>{e(_pick(f["title"], lang))}</h2><p class="sub">{e(_pick(f["sub"], lang))}</p>'
            + draw(f['items'], lang) + (f'<p class="fn">{e(note)}</p>' if note else '')
            + (f'<div class="term"><b>{e(term)}</b>{e(_pick(f.get("term_text"), lang))}</div>' if term else '') + '</section>')


def body(p: dict, lang: str) -> str:
    t, rv, d = T[lang], p['review'], p['review']['detail']
    level = max(0, min(4, int(rv['level'])))
    c = '--c:var(' + ['--dim', '--ok', '--warn', '--l3', '--bad'][level] + ')'
    meter = '<div class="mt">' + ''.join(f'<i{" class=on" if i <= level else ""}></i>' for i in range(5)) + '</div>'
    link = seo.SITE + path(p['slug'], lang)
    broken = bool(rv.get('practical_break'))
    source = rv.get('source') or p['source']
    home = '/' if lang == 'en' else f'/{lang}/'
    question = _pick(d['question'], lang)
    caution, note = _pick(d.get('caution'), lang), _pick(d.get('note'), lang)
    url = p['url'] if re.match(r'https?://', p['url'] or '') else '#'
    tiles = ''.join(f'<div class="tile"><div class="l">{label}</div>{value}</div>' for label, value in [
        (t['risk'], f'<div class="v" style="color:var(--c)">{LEVELS[lang][level]}</div>{meter}'),
        (t['break'], f'<div class="v" style="color:var({"--bad" if broken else "--ok"})">{t["yes"] if broken else t["none"]}</div>'),
        (t['date'], f'<div class="v">{e(p["date"] or "-")}</div>'),
        (t['source'], f'<div class="v{" s" if len(source) > 14 else ""}">{e(source)}</div>')])
    return (
        f'<div class="pp" style="{c}"><p class="back"><a href="{home}#crypto">← {t["back"]}</a></p>'
        f'<section class="card"><div class="hd"><h1>{e(question)}</h1><span class="badge">{LEVELS[lang][level]}</span></div>'
        f'<p class="sub">{e(p["title"])}</p><p class="ans"><b>{e(_pick(d["lead"], lang))}</b> {e(_pick(d["answer"], lang))}</p>'
        f'<div class="tiles">{tiles}</div><div class="bt">'
        f'<button class="p" type="button" hidden data-copy="{e(link)}" data-done="{t["copied"]}">{t["copy"]}</button>'
        f'<a href="https://x.com/intent/post?text={quote(question)}&amp;url={quote(link, safe="")}" target="_blank" rel="noopener noreferrer">{t["share"]}</a>'
        f'<a href="{e(url)}" target="_blank" rel="noopener noreferrer">{t["read"]}</a></div></section>'
        f'<div class="g"><section class="card"><h2>{t["summary"]}</h2><div class="txt">'
        + ''.join(f'<p>{e(_pick(x, lang))}</p>' for x in d['summary']) + '</div></section>'
        f'<section class="card"><h2>{t["impact"]}</h2><div class="txt"><p class="h">{e(_pick(d["impact_head"], lang))}</p>'
        f'<p>{e(_pick(d["impact"], lang))}</p></div>' + (f'<p class="warn">⚠ {e(caution)}</p>' if caution else '') + '</section></div>'
        + figure(d.get('figure'), lang) + f'<p class="sub">{t["foot"]}{" " + e(note) if note else ""}</p></div>')


def card(question: str, lead: str, answer: str, level: int, lang: str) -> bytes:
    """Image de partage 1200x630, dans les couleurs du theme sombre."""
    color = [(139, 144, 153), (34, 197, 94), (245, 158, 11), (251, 146, 60), (239, 68, 68)][level]
    img = Image.new('RGB', (1200, 630), cards.BG)
    d = ImageDraw.Draw(img)
    s, ox, oy = .48, 56, 44
    for x, y in ((6, 40), (40, 40), (74, 40), (124, 14), (158, 14), (124, 66), (158, 66)):
        d.rounded_rectangle((ox + x * s, oy + y * s, ox + (x + 20) * s, oy + (y + 20) * s), 2, outline=cards.ACCENT, width=3)
    for pts in (((27, 50), (39, 50)), ((61, 50), (73, 50)), ((145, 24), (157, 24)), ((145, 76), (157, 76)),
                ((95, 50), (105, 44), (113, 28), (123, 24)), ((95, 50), (105, 56), (113, 72), (123, 76))):
        d.line([(ox + x * s, oy + y * s) for x, y in pts], fill=cards.ACCENT, width=3)
    d.text((168, 51), 'monerometrics.net', font=cards._font(False, 28), fill=cards.TEXT)
    tag = T[lang]['rating'].format(LEVELS[lang][level] if lang == 'en' else LEVELS[lang][level].lower())
    font = cards._font(True, 24)
    w = d.textlength(tag, font=font)
    d.rounded_rectangle((1144 - w - 44, 42, 1144, 92), 25, outline=color, width=2)
    d.text((1144 - w - 22, 52), tag, font=font, fill=color)
    size = 62
    while size > 34 and len(cards._wrap(d, question, cards._font(True, size), 1080)) > 3:
        size -= 4
    lines = cards._wrap(d, question, cards._font(True, size), 1080)[:4]
    text = cards._wrap(d, f'{lead} {answer}', cards._font(False, 31), 1080)[:4]
    y = 318 - (len(lines) * size * 1.2 + 24 + len(text) * 45) / 2
    for line in lines:
        d.text((60, y), line, font=cards._font(True, size), fill=cards.TEXT)
        y += size * 1.2
    y += 24
    for line in text:
        d.text((60, y), line, font=cards._font(False, 31), fill=(180, 184, 191))
        y += 45
    for i in range(5):
        d.rounded_rectangle((60 + i * 217, 560, 60 + i * 217 + 209, 571), 3, fill=color if i <= level else cards.BORDER)
    buf = io.BytesIO()
    img.save(buf, 'PNG', optimize=True)
    return buf.getvalue()


_rows: dict = {'at': 0.0, 'data': {}}


async def papers() -> dict[str, dict]:
    """Articles qui ont une page, par slug."""
    if time.time() - _rows['at'] < 60:
        return _rows['data']
    async with get_pool().acquire() as conn:
        rows = await conn.fetch("""
            SELECT id, source, url, title, published, review FROM research_items
            WHERE status = 'reviewed' AND (review->>'level')::int >= $1 AND review ? 'detail'
            ORDER BY found_at DESC LIMIT 500""", MIN_LEVEL)
    data = {}
    for r in rows:
        rv = r['review'] if isinstance(r['review'], dict) else json.loads(r['review'])
        if has_page(rv):
            s = slug(r['id'])
            data.setdefault(s, {'slug': s, 'source': r['source'], 'url': r['url'], 'title': rv.get('title') or r['title'],
                                'date': rv.get('date') or (r['published'].date().isoformat() if r['published'] else None),
                                'review': rv})
    _rows.update(at=time.time(), data=data)
    return data


async def _render(s: str, lang: str):
    if lang not in LANGS:
        raise HTTPException(404)
    p = (await papers()).get(s)
    if not p:
        raise HTTPException(404)
    d, level = p['review']['detail'], max(0, min(4, int(p['review']['level'])))
    question, lead, answer = (_pick(d[k], lang) for k in ('question', 'lead', 'answer'))
    og = cards.register_drawn(f'paper-{lang}-{s}', lambda: card(question, lead, answer, level, lang))
    here = path(s, lang)
    home = '/' if lang == 'en' else f'/{lang}/'
    page = seo._layout(f'{question} | monerometrics', f'{lead} {answer}', here, body(p, lang),
                       seo._breadcrumb([('monerometrics', home), (question, here)]) + CSS, og, lang=lang,
                       alternates={l: path(s, l) for l in LANGS}, note=False, header=switcher(s, lang))
    return seo._page(page, 300)


@router.get('/paper/{s}')
async def paper_page(s: str):
    return await _render(s, 'en')


@router.get('/{lang}/paper/{s}')
async def paper_page_lang(lang: str, s: str):
    if lang == 'en':
        raise HTTPException(404)
    return await _render(s, lang)
