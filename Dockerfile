ARG RUNTIME_IMAGE=ghcr.io/connorslab/basicswap-runtime:0.19.5-paperclip.19@sha256:284a3a2a5d7698f16768fb9fa1b31eaa0990efce866c7795794e959bd4db91d5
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
# Migration hotfix from the shared runtime, pending its next image release.
ADD https://raw.githubusercontent.com/connorslab/basicswap-docker/a1513502984976a66e0de34e7500b749a19d4097/runtime/xbt_upgrade.py /tmp/xbt_upgrade.py
RUN echo '91b5e20240fd6a95b8d7e1bfd05216feb753e3043112a8d8af3b1e4c69b8f628  /tmp/xbt_upgrade.py' | sha256sum -c - && chmod 644 /tmp/xbt_upgrade.py

FROM runtime
COPY --from=adapter /overlay/ /opt/basicswap/basicswap/
COPY --from=adapter /tmp/xbt_upgrade.py /opt/runtime/xbt_upgrade.py
COPY adapter/preserve_wallet_servers.py /opt/runtime/
