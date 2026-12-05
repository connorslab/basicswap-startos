# BasicSwap for StartOS

Testing beta for x86_64 StartOS 0.4. Operators can trade Bitcoin Blake2b (XBT) against Bitcoin (BTC) or Monero (XMR) from a phone or desktop. The [operator instructions](instructions.md) cover setup, wallet unlock, and recovery.

## What runs on the device

- BasicSwap is pinned to [the v0.19.5 XBT release](https://github.com/connorslab/basicswap/commit/ea6007773990f5771ac6ea0c1296757abb3532a9). The package carries the Nostr sender-address fix and a change that makes browser live updates use the same HTTPS service address.
- BTC and XBT use separate Electrum wallets. XMR uses a local wallet RPC and a configurable restricted Monero node. Nostr is the only configured transport for offers and bids.
- On the offers dashboard, select **Bitcoin Blake2b (XBT)** to chart its USD price. The 24-hour, six-month and one-year views use available observations for Bitcoin Blake2b. A longer range can show a shorter history when the source has fewer observations. [XBT.live market data](https://xbt.live/developers/)
- The local Particl wallet supplies deterministic keys for BasicSwap. Its daemon starts at genesis with networking disabled. A Linux process filter also blocks outgoing socket connections from that daemon. The wallet and offer screens expose BTC, XBT and XMR. The package rejects requests to deposit or trade using its internal Particl wallet.
- Each install initializes a fresh encrypted wallet set in the StartOS service volume. An authenticated WebSocket proxy shares the browser session with BasicSwap. Its allowed origins come from the service addresses registered with StartOS. To rotate the website password, unlock the wallets first so BasicSwap can open its native settings page.

## Build the testing beta

Use an x86_64 Linux builder with Node.js, npm, the StartOS CLI, and an OCI container builder. The initial release targets StartOS 0.4.0.4. Keep the beta signing identity outside the repository and reuse it when signing updates.

```sh
npm ci
npm run check
npm run build
make x86
```

The Dockerfile pins the upstream BasicSwap source and verifies coin release archive hashes. The SDK manifest defines the image and the persistent volume. To inspect a package before sideloading, run `start-cli s9pk inspect <artifact.s9pk> manifest`. Once signed, the same artifact should be used for testing and distribution.

## Validation

Verify sign-in across browser navigation, authenticated live updates, all three wallets, Nostr relay connectivity, and both market pairs. After restarting the service, verify the same wallets unlock and the Particl component still reports zero peers and genesis height. Test backups with unfunded wallets and an isolated restore that cannot advertise duplicate orders. Only publish an offer on a public relay when an operator deliberately confirms one.
