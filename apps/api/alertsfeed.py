"""Flux RSS des alertes et controle des adresses de webhook, sans acces reseau.

Les alertes sont ecrites par le worker (apps/worker/alerts.py). L'API ne fait
que les lire, et inscrire ou retirer des webhooks.
"""
import ipaddress
from email.utils import format_datetime
from urllib.parse import urlsplit
from xml.sax.saxutils import escape

SITE = 'https://monerometrics.net'
KINDS = ('reorg', 'orphans', 'pool_share', 'nakamoto', 'research')


def valid_url(url: str) -> bool:
    """https, port 443, sans identifiants, et pas une IP non publique ecrite en
    clair. La resolution du nom est verifiee a part, et de nouveau par le worker
    a chaque envoi."""
    try:
        u = urlsplit(url)
        port = u.port
    except ValueError:
        return False
    if u.scheme != 'https' or not u.hostname or port not in (None, 443) or u.username or u.password:
        return False
    if len(url) > 512:
        return False
    try:
        ip = ipaddress.ip_address(u.hostname)
    except ValueError:
        return '.' in u.hostname and u.hostname not in ('localhost',) and not u.hostname.endswith(
            ('.local', '.internal', '.localhost', '.svc', '.cluster.local'))
    return ip.is_global


def all_public(addrs: list[str]) -> bool:
    if not addrs:
        return False
    for a in addrs:
        ip = ipaddress.ip_address(a.split('%')[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            return False
    return True


def rss(alerts: list[dict], self_url: str) -> str:
    items = []
    for a in alerts:
        items.append(
            '<item>'
            f'<title>{escape(a["title"])}</title>'
            f'<link>{SITE}/alerts#alert-{a["id"]}</link>'
            f'<guid isPermaLink="false">monerometrics-alert-{a["id"]}</guid>'
            f'<category>{escape(a["kind"])}</category>'
            f'<pubDate>{format_datetime(a["created_at"], usegmt=True)}</pubDate>'
            f'<description>{escape("[" + a["severity"] + "] " + a["body"])}</description>'
            '</item>')
    return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom"><channel>'
            '<title>monerometrics alerts</title>'
            f'<link>{SITE}/alerts</link>'
            f'<atom:link href="{escape(self_url)}" rel="self" type="application/rss+xml"/>'
            '<description>Monero reorgs, orphan-rate anomalies, largest-pool share and Nakamoto coefficient.</description>'
            '<language>en</language>'
            + ''.join(items) +
            '</channel></rss>\n')
