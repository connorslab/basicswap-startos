# BasicSwap for StartOS

BasicSwap for x86-64 StartOS 0.4 supports XBT/BTC, XBT/XMR, XBT/LTC, XBT/ETH and XBT/USDC on Arc. The [operator instructions](instructions.md) cover setup, wallet unlock, and recovery.

BasicSwap 0.19.6 improves swap recovery, Electrum fee handling and Nostr delivery. The AMM can replace offers as rates change. This release keeps XBT, existing reporting choices and offline Particl. Finish active swaps and back up the service before updating. The database upgrades from version 43 to 47.

## What runs on the device

Completed swap reports can cover all 14 supported pairs. Upgrades retain the three original reporting markets until you opt in. See [reporting preferences and new installation defaults](instructions.md#choose-what-to-report).

- BasicSwap uses the [Paperclip runtime engine](https://github.com/connorslab/basicswap/tree/dev) based on v0.19.6. The package carries the Nostr sender-address fix and a change that makes browser live updates use the same HTTPS service address.
- BTC and XBT each support a local Electrum server, public Electrum servers or direct node RPC. XMR uses a local wallet RPC and a configurable restricted Monero node. Nostr is the only configured transport for offers and bids.
- On the offers dashboard, select **Bitcoin Blake2b (XBT)** to chart its USD price. The 24-hour, six-month and one-year views use available observations for Bitcoin Blake2b. A longer range can show a shorter history when the source has fewer observations. [XBT.live market data](https://xbt.live/developers/)
- The local Particl wallet supplies deterministic keys for BasicSwap. Its daemon starts at genesis with networking disabled. A Linux process filter also blocks outgoing socket connections from that daemon. The wallet and offer screens expose the six trading wallets. The package rejects requests to deposit or trade using its internal Particl wallet.
- Each install initializes a fresh encrypted wallet set in the StartOS service volume. An authenticated WebSocket proxy shares the browser session with BasicSwap. Its allowed origins come from the service addresses registered with StartOS. To rotate the website password, unlock the wallets first so BasicSwap can open its native settings page.

## Collaborating on the StartOS package

Use [`startos-dev`](https://github.com/connorslab/basicswap-startos/tree/startos-dev) as the base for package changes. Fork the repository, create a topic branch from `startos-dev`, then open a pull request targeting `startos-dev`. The StartOS definitions live in `startos/`. The launcher, wallet adapters and patched engine come from the [shared runtime](https://github.com/connorslab/basicswap-docker).

Every push to `startos-dev` and pull request targeting it builds the x86-64 package on GitHub. To try a change, open its [build run](https://github.com/connorslab/basicswap-startos/actions/workflows/startos-build.yml), download the commit-labelled artifact under **Artifacts**, and unzip it. On Linux, run `sha256sum -c SHA256SUMS` in that directory. The bundle contains the installable `basicswap_x86_64.s9pk` and its StartOS manifest. Pull request artifacts identify the tested merge commit. Sign in to GitHub to download Actions artifacts, which are retained for 30 days.

Each CI run generates a disposable signing key. Sideload these builds on a test StartOS instance with disposable wallets. For an existing installation, get the Paperclip-signed package and signed checksums from [GitHub Releases](https://github.com/connorslab/basicswap-startos/releases). These downloads work independently of the Paperclip registry.

## Build the testing beta

On x86-64 Linux, use Node.js 22, npm, Podman, OpenSSL and StartOS CLI 2.5.2. The following creates a local development key on the first build. Reuse that key for subsequent updates on your test device.

```sh
npm ci
npm run check
npm run build
mkdir -p .startos
if [ ! -e .startos/build.key.pem ]; then
  (umask 077 && openssl genpkey -algorithm ED25519 -out .startos/build.key.pem)
fi
STARTOS_USE_PODMAN=1 start-cli --id-key-path .startos/build.key.pem s9pk pack --arch=x86_64 --no-assets -o basicswap_x86_64.s9pk
```

The Dockerfile consumes the shared linux/amd64 runtime directly. The base reference includes the immutable GHCR manifest digest. To test a specific build, pass `--build-arg RUNTIME_IMAGE=<reference>` to Podman, then set `BSX_PACKAGE_IMAGE_ID` to the tested local image ID (including `sha256:`) before both `npm run build` and packing. The SDK manifest defines the image and the persistent volume. To inspect a package before sideloading, run `start-cli s9pk inspect <artifact.s9pk> manifest`. Once signed, the same artifact should be used for testing and distribution.

## Validation

Verify sign-in across browser navigation, authenticated live updates, the enabled wallets, Nostr relay connectivity, and the markets affected by your change. After restarting the service, verify the same wallets unlock and the Particl component still reports zero peers and genesis height. Test backups with unfunded wallets and an isolated restore that cannot advertise duplicate orders. Only publish an offer on a public relay when an operator deliberately confirms one.
