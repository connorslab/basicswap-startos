ARG RUNTIME_IMAGE=ghcr.io/connorslab/basicswap-runtime:0.19.5-paperclip.29@sha256:3384f6a0b228b983276ec6282bd638c08d05608694d0428ca347e506c7dfe2e8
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
