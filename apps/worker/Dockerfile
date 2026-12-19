# Stubs gRPC du noeud Haveno, generes depuis les protos de la version deployee.
FROM python:3.13-alpine AS proto
RUN pip install --no-cache-dir grpcio-tools==1.76.0
COPY proto /proto
RUN mkdir /out && python -m grpc_tools.protoc -I/proto --python_out=/out --grpc_python_out=/out /proto/pb.proto /proto/grpc.proto

FROM python:3.13-alpine

# Correctifs de l'image de base et du pip embarque (urllib3, msgpack vendus).
RUN apk upgrade --no-cache && pip install --no-cache-dir -U pip

RUN apk add --no-cache libpq

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY --from=proto /out/ .
COPY indexer.py alerts.py attribution_audit.py retro_attribution.py haveno.py haveno_node.py research.py review.py pools.py pool_proofs.py pool_proofs.json .

EXPOSE 9100

RUN adduser -D -u 1000 worker
USER worker

CMD ["python", "-u", "indexer.py"]
