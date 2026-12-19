"""Lecture du carnet d'ordres Haveno sur notre propre noeud (gRPC).

Secours de haveno.markets : quand le site ne repond pas, le worker lit les
offres directement sur le reseau P2P via le noeud du cluster. Le format rendu
est celui de l'API depth level=2 de haveno.markets, pour que le reste du code
n'ait pas a savoir d'ou vient le carnet.
"""
import os
import time
import grpc

ADDR = os.getenv('HAVENO_NODE', 'haveno:3201')
PASSWORD = os.getenv('HAVENO_API_PASSWORD', '')
PICO = 1e12


def enabled() -> bool:
    return bool(PASSWORD)


def depth(currency: str, timeout: float = 20) -> dict:
    """Offres actives XMR/<currency> : asks = vendeurs de XMR, bids = acheteurs."""
    # Stubs generes au build de l'image : importes ici pour que les tests
    # tournent sans eux.
    import grpc_pb2
    import grpc_pb2_grpc

    meta = (('password', PASSWORD),)
    out = {'asks': [], 'bids': [], 'source': 'node'}
    with grpc.insecure_channel(ADDR) as ch:
        stub = grpc_pb2_grpc.OffersStub(ch)
        for direction in ('SELL', 'BUY'):
            # Le noeud limite GetOffers a 3 appels/s.
            time.sleep(0.4)
            reply = stub.GetOffers(grpc_pb2.GetOffersRequest(direction=direction, currency_code=currency),
                                   metadata=meta, timeout=timeout)
            for o in reply.offers:
                if o.is_private_offer or not o.price:
                    continue
                side = 'asks' if o.direction == 'SELL' else 'bids'
                out[side].append({
                    'offer_id': o.id,
                    'price': float(o.price),
                    'amount': o.amount / PICO,
                    'min_amount': o.min_amount / PICO,
                    'offer_date': o.date or None,
                    'payment_method': o.payment_method_id,
                    'offer_count': 1,
                })
    out['asks'].sort(key=lambda x: x['price'])
    out['bids'].sort(key=lambda x: -x['price'])
    return out


def alert(timeout: float = 10):
    """Derniere alerte signee diffusee sur le reseau Haveno (ex. suspension du
    trading), ou None. Les annonces de mise a jour ne comptent pas."""
    import grpc_pb2
    import grpc_pb2_grpc

    with grpc.insecure_channel(ADDR) as ch:
        reply = grpc_pb2_grpc.NotificationsStub(ch).GetAlert(
            grpc_pb2.GetAlertRequest(), metadata=(('password', PASSWORD),), timeout=timeout)
    a = reply.alert
    if not a.message or a.is_update_info or a.is_pre_release_info:
        return None
    return a.message.strip()
