"""CORS : lecture ouverte a toutes les origines, ecriture reservee au site."""
from starlette.datastructures import Headers
from starlette.middleware.cors import CORSMiddleware


class PublicReadCORS:
    """`GET` lisible depuis n'importe quelle page, `POST` et `DELETE` depuis les
    notres seulement. CORSMiddleware n'a qu'une liste d'origines pour toutes les
    methodes, d'ou deux instances ; une requete preliminaire suit la methode
    qu'elle annonce."""

    def __init__(self, app, own_origins, expose_headers=()):
        self.read = CORSMiddleware(app, allow_origins=['*'], allow_methods=['GET'],
                                   allow_headers=['*'], expose_headers=expose_headers)
        self.write = CORSMiddleware(app, allow_origins=own_origins, allow_methods=['GET', 'POST', 'DELETE'],
                                    allow_headers=['*'], expose_headers=expose_headers)

    async def __call__(self, scope, receive, send):
        method = scope.get('method')
        if method == 'OPTIONS':
            method = Headers(scope=scope).get('access-control-request-method')
        await (self.read if method in ('GET', 'HEAD') else self.write)(scope, receive, send)
