import { IMPOSSIBLE, VersionGraph, VersionInfo } from '@start9labs/start-sdk'

const initial = VersionInfo.of({
  version: '0.1.0:0',
  releaseNotes: {
    en_US:
      'First private build for XBT, BTC and XMR with Nostr messaging and an isolated Particl wallet.',
  },
  migrations: { up: async () => {}, down: IMPOSSIBLE },
})

const walletLayout = VersionInfo.of({
  version: '0.1.0:1',
  releaseNotes: {
    en_US: 'Keep the wallet cards within the viewport on phones and tablets.',
  },
  migrations: {},
})

const priceChart = VersionInfo.of({
  version: '0.1.0:2',
  releaseNotes: {
    en_US: 'Add the Bitcoin Blake2b price chart and remove the internal Particl wallet from market prices.',
  },
  migrations: {},
})

const current = VersionInfo.of({
  version: '0.1.0:3',
  releaseNotes: {
    en_US: 'A price history request can fail while charts for the other markets continue to load.',
  },
  migrations: {},
})

export const versionGraph = VersionGraph.of({ current, other: [initial, walletLayout, priceChart] })
