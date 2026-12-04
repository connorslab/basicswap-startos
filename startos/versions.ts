import { IMPOSSIBLE, VersionGraph, VersionInfo } from '@start9labs/start-sdk'

const initial = VersionInfo.of({
  version: '0.1.0:0',
  releaseNotes: {
    en_US:
      'First private build for XBT, BTC and XMR with Nostr messaging and an isolated Particl wallet.',
  },
  migrations: { up: async () => {}, down: IMPOSSIBLE },
})

const current = VersionInfo.of({
  version: '0.1.0:1',
  releaseNotes: {
    en_US: 'Keep the wallet cards within the viewport on phones and tablets.',
  },
  migrations: {},
})

export const versionGraph = VersionGraph.of({ current, other: [initial] })
