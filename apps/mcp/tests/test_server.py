import ast
import asyncio
import os
import sys

import httpx
import pytest
from mcp import Client

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
import server  # noqa: E402


def test_one_of_accepts_listed_values():
    assert server._one_of('24h', server.AGG_WINDOWS, 'window') == '24h'


def test_one_of_rejects_other_values():
    with pytest.raises(server.ApiError):
        server._one_of('2d', server.AGG_WINDOWS, 'window')


def test_api_errors_do_not_leak_the_internal_url():
    request = httpx.Request('GET', 'http://api.monerometrics.svc.cluster.local/orphans/recent')
    response = httpx.Response(404, json={'detail': 'nope'}, request=request)
    with pytest.raises(server.ApiError) as err:
        server._check(response, '/orphans/recent')
    assert 'svc.cluster.local' not in str(err.value)
    assert '404' in str(err.value) and 'nope' in str(err.value)


def test_client_ip_is_forwarded_to_the_api():
    seen = {}

    async def app(scope, receive, send):
        request = httpx.Request('GET', 'http://api/network/info')
        await server._forward_client_ip(request)
        seen['header'] = request.headers.get('CF-Connecting-IP')

    wrapped = server.ClientIPMiddleware(app)
    scope = {'type': 'http', 'headers': [(b'cf-connecting-ip', b'203.0.113.7')]}
    asyncio.run(wrapped(scope, None, None))
    assert seen['header'] == '203.0.113.7'
    # Hors requete, rien n'est transmis.
    assert server._client_ip.get() is None


def test_expected_tools_are_registered():
    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    for tool in ('network_info', 'price', 'recent_orphans', 'lookup_transaction', 'search_block', 'chain_fork_window'):
        assert tool in names


def test_published_tool_list_matches_the_server():
    """L'API publie la liste des outils (server-card.json) : elle annoncait des
    outils inexistants."""
    source = open(os.path.join(os.path.dirname(__file__), '..', '..', 'api', 'discovery.py')).read()
    block = source.split('SKILLS = [', 1)[1].split('\n]\n', 1)[0]
    published = {row[0] for row in ast.literal_eval('[' + block + ']')}
    assert published == {t.name for t in asyncio.run(server.mcp.list_tools())}


def test_a_failed_call_says_why(monkeypatch):
    async def refuse(path, params=None):
        return server._check(httpx.Response(404, json={'detail': 'block not found'}), path)
    monkeypatch.setattr(server, '_get', refuse)

    async def ask(name, args):
        async with Client(server.mcp) as client:
            return await client.call_tool(name, args)
    r = asyncio.run(ask('get_block', {'hash': 'a' * 64}))
    assert r.is_error and 'block not found' in r.content[0].text
    r = asyncio.run(ask('pool_distribution', {'window': '2d'}))
    assert r.is_error and 'window must be one of' in r.content[0].text
