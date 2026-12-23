# Noeud Haveno (reseau RetoSwap) en lecture seule : il rejoint le reseau P2P par
# Tor et expose son API gRPC au worker, qui y lit le carnet d'ordres quand
# haveno.markets ne repond pas. Aucun fonds, aucune offre publiee. L'API ecoute
# sur toutes les interfaces : seul le worker y accede (NetworkPolicy haveno-grpc)
# et elle demande un mot de passe. Monero passe en direct vers notre monerod.
FROM eclipse-temurin:21-jre-noble

ARG VERSION=1.15.0
ARG SHA256=13d639638ead7850d806b90fb8d997b7682b6f80524b643f9f2c9fc12d752b06

RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates \
 && curl -fsSL -o /opt/daemon.jar \
    "https://github.com/retoaccess1/haveno-reto/releases/download/v${VERSION}-reto/daemon-linux-x86_64.jar" \
 && echo "${SHA256}  /opt/daemon.jar" | sha256sum -c - \
 && apt-get purge -y curl && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

RUN mkdir /data && chown 1000:1000 /data
USER 1000

EXPOSE 3201
ENTRYPOINT ["sh", "-c", "exec java $JAVA_OPTS -jar /opt/daemon.jar \
  --baseCurrencyNetwork=XMR_MAINNET --useLocalhostForP2P=false --useDevPrivilegeKeys=false \
  --nodePort=9999 --appName=Haveno-reto --appDataDir=/data \
  --apiPort=3201 --apiBindAddress=0.0.0.0 --apiPassword=\"$HAVENO_API_PASSWORD\" --passwordRequired=false \
  --xmrNode=\"$XMR_NODE\" --useNativeXmrWallet=false --ignoreLocalXmrNode=true --useTorForXmr=off"]
