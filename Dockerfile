ARG RUNTIME_IMAGE=ghcr.io/connorslab/basicswap-runtime:0.19.7-paperclip.39@sha256:c89b0dc61d6da1f71685129b90d1e490b40b70549bbc6b593100401e0bfc461d
FROM ${RUNTIME_IMAGE} AS runtime

FROM runtime AS adapter
USER root
RUN apt-get update && apt-get install -y --no-install-recommends patch
COPY adapter/service-login.patch /tmp/service-login.patch
WORKDIR /opt/basicswap/basicswap
RUN mkdir -p /overlay && \
    sed -n 's|^--- a/||p' /tmp/service-login.patch | xargs cp --parents -t /overlay && \
    patch -d /overlay -p1 --batch --forward --fuzz=0 < /tmp/service-login.patch
COPY adapter/startos_login.py /overlay/ui/startos_login.py

FROM runtime
COPY --from=adapter /overlay/ /opt/basicswap/basicswap/
COPY adapter/preserve_wallet_servers.py /opt/runtime/
COPY adapter/arc_refund.py /opt/runtime/
