FROM docker.io/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
ARG TARGETARCH=amd64
RUN test "$TARGETARCH" = amd64 && apt-get update && apt-get install -y --no-install-recommends build-essential ca-certificates cmake curl git pkg-config && rm -rf /var/lib/apt/lists/*
WORKDIR /tmp/build
ADD https://codeload.github.com/connorslab/basicswap/tar.gz/a70605ff2a70f66068ec2423d7f0cb98fcc5c7a8 /tmp/build/basicswap.tgz
RUN echo '396902638a3425d5f97253bbf963cd971f8aac48d88ff77dced76ea52b926f4e  basicswap.tgz' | sha256sum -c - && mkdir -p /opt/basicswap && tar -xf basicswap.tgz --strip-components=1 -C /opt/basicswap
COPY runtime/gateway-requirements.txt /tmp/build/
RUN python -m venv /opt/venv && CMAKE_BUILD_PARALLEL_LEVEL=2 /opt/venv/bin/pip install --no-cache-dir --require-hashes -r /opt/basicswap/requirements.txt -r /tmp/build/gateway-requirements.txt
ARG PART_URL=https://github.com/particl/particl-core/releases/download/v27.2.6.0/particl-27.2.6.0_nousb-x86_64-linux-gnu.tar.gz
ARG XMR_URL=https://downloads.getmonero.org/cli/monero-linux-x64-v0.18.5.4.tar.bz2
RUN curl -fsSL --retry 3 "$PART_URL" -o particl.tar.gz && curl -fsSL --retry 3 "$XMR_URL" -o monero.tar.bz2 && \
    echo '1b27d8d7a52602ffe009945d0a2af811837f53cf5943ceb6e7d12be3a1468518  particl.tar.gz' | sha256sum -c - && \
    echo 'ba2928962c101b609434bf8c1b43ad59ebe96c5525977284ca599d8bf0f02d10  monero.tar.bz2' | sha256sum -c - && \
    mkdir -p /opt/coins/particl /opt/coins/monero && tar -xf particl.tar.gz --strip-components=2 -C /opt/coins/particl \
    particl-27.2.6.0_nousb/bin/particld particl-27.2.6.0_nousb/bin/particl-cli particl-27.2.6.0_nousb/bin/particl-wallet && \
    mv /opt/coins/particl/particld /opt/coins/particl/particld.real && tar -xf monero.tar.bz2 --strip-components=1 -C /opt/coins/monero monero-x86_64-linux-gnu-v0.18.5.4/monero-wallet-rpc
COPY runtime/offline-particl.c /tmp/build/
RUN cc -Wall -Wextra -Werror -O2 -o /opt/coins/particl/particld offline-particl.c
COPY patches/ /tmp/build/patches/
RUN cd /opt/basicswap && git apply /tmp/build/patches/draft-xbt-pairs.patch && git apply /tmp/build/patches/nostr-local-sender.patch && \
    git apply /tmp/build/patches/startos-same-origin-ws.patch && \
    git apply /tmp/build/patches/startos-internal-particl.patch && \
    git apply /tmp/build/patches/startos-mobile-wallets.patch && \
    git apply /tmp/build/patches/wallet-recovery-backup.patch && \
    git apply /tmp/build/patches/startos-xbt-price-chart.patch && git apply /tmp/build/patches/startos-amm-worker.patch && \
    git apply /tmp/build/patches/startos-monero-sync.patch && git apply /tmp/build/patches/amm-setup-wording.patch && git apply /tmp/build/patches/amm-trading-safeguards.patch && git apply /tmp/build/patches/amm-offer-minimum.patch && git apply /tmp/build/patches/startos-node-rpc.patch && git apply /tmp/build/patches/xbt-wallet-derivation.patch && \
    git apply /tmp/build/patches/amm-selling-coin-minimum.patch

FROM docker.io/library/python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
ENV HOME=/data/orderbook PYTHONPATH=/opt/basicswap PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PATH=/opt/venv/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates gnupg libgomp1 && rm -rf /var/lib/apt/lists/* && useradd -u 1000 -M -d /data/orderbook basicswap
COPY --from=build /opt/ /opt/
COPY runtime/ /opt/runtime/
RUN chmod 755 /opt/runtime/bsx && for cmd in bsx-start bsx-admin bsx-health bsx-orderbook; do ln -s /opt/runtime/bsx /usr/local/bin/$cmd; done
WORKDIR /opt/basicswap
USER 1000:1000
EXPOSE 12701
ENTRYPOINT ["/usr/local/bin/bsx-start"]
