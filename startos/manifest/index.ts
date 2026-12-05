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
      en_US: 'Trade Bitcoin Blake2b with Bitcoin or Monero using BasicSwap.',
    },
    long: {
      en_US:
        'Testing beta of the BasicSwap web interface for XBT, BTC and XMR. Offers and bids use Nostr. A local, offline Particl wallet supplies messaging keys without connecting to the Particl network or synchronizing its chain.',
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
    fulcrum: { optional: true, description: 'Local SHA-256 Electrum index.', metadata: { title: 'Fulcrum', icon: 'https://raw.githubusercontent.com/Start9Labs/fulcrum-startos/HEAD/icon.png' } },
    electrs: { optional: true, description: 'Alternative local SHA-256 index.', metadata: { title: 'Electrs', icon: 'https://raw.githubusercontent.com/Start9Labs/electrs-startos/HEAD/icon.svg' } },
    'electrs-pruned': { optional: true, description: 'Local XBT Electrum index configured for Bitcoin Blake2b.', metadata: { title: 'Electrs Pruned', icon: 'https://raw.githubusercontent.com/paulscode/electrs-pruned-startos/HEAD/icon.svg' } },
  },
})
