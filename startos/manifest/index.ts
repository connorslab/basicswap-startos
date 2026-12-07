import { setupManifest } from '@start9labs/start-sdk'

// Release packing can select the exact image already exercised by the runtime tests.
const testedImage = process.env.BSX_PACKAGE_IMAGE_ID
if (testedImage && !/^sha256:[a-f0-9]{64}$/.test(testedImage)) {
  throw new Error('BSX_PACKAGE_IMAGE_ID must be an immutable local image ID.')
}

export const manifest = setupManifest({
  id: 'basicswap',
  title: 'BasicSwap',
  license: 'MIT',
  packageRepo: 'https://github.com/connorslab/basicswap-startos',
  upstreamRepo: 'https://github.com/basicswap/basicswap',
  marketingUrl: 'https://basicswapdex.com',
  donationUrl: null,
  description: {
    short: {
      en_US: 'Trade Bitcoin Blake2b with BTC, XMR, LTC, ETH or USDC on Arc.',
    },
    long: {
      en_US:
        'BasicSwap beta with local and remote BTC and XBT wallet backends. Offers and bids use Nostr. A local, offline Particl wallet supplies messaging keys without connecting to the Particl network or synchronizing its chain.',
    },
  },
  volumes: ['main'],
  images: {
    basicswap: {
      source: testedImage
        ? { dockerTag: testedImage }
        : { dockerBuild: { dockerfile: 'Dockerfile', workdir: '.' } },
      arch: ['x86_64'],
    },
  },
  dependencies: {
    fulcrum: { optional: true, description: 'Local Electrum index for the chain selected in Fulcrum.', metadata: { title: 'Fulcrum', icon: 'https://raw.githubusercontent.com/Start9Labs/fulcrum-startos/HEAD/icon.png' } },
    'fulcrum-pruned': { optional: true, description: 'Local Fulcrum index with pruned-node support.', metadata: { title: 'Fulcrum Pruned', icon: 'https://raw.githubusercontent.com/paulscode/fulcrum-pruned/HEAD/dep-icon.png' } },
    bitcoind: { optional: true, description: 'Local Bitcoin wallet RPC.', metadata: { title: 'Bitcoin', icon: 'https://raw.githubusercontent.com/Start9Labs/bitcoin-core-startos/HEAD/dep-icon.svg' } },
    'knots-blake2b': { optional: true, description: 'Local Bitcoin Blake2b wallet RPC.', metadata: { title: 'Bitcoin Knots (BLAKE2b)', icon: 'https://raw.githubusercontent.com/paulscode/knots-blake2b-startos/HEAD/icon.png' } },
    electrs: { optional: true, description: 'Alternative local Electrum index. Configure it for either chain.', metadata: { title: 'Electrs', icon: 'https://raw.githubusercontent.com/Start9Labs/electrs-startos/HEAD/icon.svg' } },
    'electrs-pruned': { optional: true, description: 'Local Electrs index with pruned-node support. Configure it for either chain.', metadata: { title: 'Electrs Pruned', icon: 'https://raw.githubusercontent.com/paulscode/electrs-pruned-startos/HEAD/dep-icon.png' } },
  },
})
