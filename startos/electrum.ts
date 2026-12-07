import { FileHelper, z } from '@start9labs/start-sdk'
import { data, sdk } from './sdk'

// Every local indexer can be built for either chain, so each wallet may point at any of them.
// The chain a local indexer actually serves is chosen in that indexer's own settings, and
// verify_index checks it at startup, so the two wallets are not restricted to a fixed pairing.
const btc = z.enum(['fulcrum', 'fulcrum-pruned', 'electrs', 'electrs-pruned', 'public', 'rpc'])
const xbt = z.enum(['fulcrum', 'fulcrum-pruned', 'electrs', 'electrs-pruned', 'public', 'rpc'])
const defaults = { btc: 'fulcrum', xbt: 'electrs-pruned' } as const
const settings = FileHelper.json(
  { base: sdk.volumes.main, subpath: '/electrum.json' },
  z.object({ btc, xbt }),
)
const local = {
  fulcrum: 'Local Fulcrum',
  'fulcrum-pruned': 'Local Fulcrum (pruned)',
  electrs: 'Local Electrs',
  'electrs-pruned': 'Local Electrs (pruned)',
}
const other = { public: 'Public Electrum servers', rpc: 'Local node (RPC)' }
const nodes = { btc: 'bitcoind', xbt: 'knots-blake2b' } as const

export const electrumDependencies = sdk.setupDependencies(async ({ effects }) => {
  const selection = (await settings.read().const(effects)) ?? defaults
  const required = { kind: 'running' as const, versionRange: '*', healthChecks: [] }
  return Object.fromEntries((['btc', 'xbt'] as const)
    .filter(coin => selection[coin] !== 'public')
    .map(coin => [selection[coin] === 'rpc' ? nodes[coin] : selection[coin], required]))
})

export const selectElectrum = sdk.Action.withInput(
  'select-electrum',
  async () => ({
    name: 'BTC and XBT wallet servers',
    description: 'Choose a server for each wallet. For node RPC, save the node login first.',
    warning: 'Restart BasicSwap after current swaps finish. Wallet mode changes require confirmation in BasicSwap.',
    allowedStatuses: 'any', group: null, visibility: 'enabled', access: 'user',
  }),
  sdk.InputSpec.of({
    btc: sdk.Value.select({ name: 'Bitcoin (BTC)', default: defaults.btc,
      values: { ...local, ...other } }),
    xbt: sdk.Value.select({ name: 'Bitcoin Blake2b (XBT)', default: defaults.xbt,
      values: { ...local, ...other } }),
  }),
  async () => (await settings.read().once()) ?? defaults,
  async ({ effects, input }) => {
    const selected = { btc: btc.parse(input.btc), xbt: xbt.parse(input.xbt) }
    if (selected.btc === selected.xbt && !['public', 'rpc'].includes(selected.btc))
      throw new Error('Each local indexer serves one chain. Select a different server for the other wallet.')
    await sdk.SubContainer.withTemp(effects, { imageId: 'basicswap' }, data, 'check-servers', async sub => {
      const result = await sub.exec(['/usr/local/bin/bsx-admin', 'check-servers'], {
        user: '1000:1000', input: JSON.stringify(selected),
      }, 60_000)
      if (result.exitCode !== 0) throw new Error('Check that the selected server is running on the correct chain. For RPC, save its login first. Before leaving RPC, select Light Wallet in BasicSwap.')
    })
    await settings.merge(effects, selected)
    const rpc = Object.values(selected).includes('rpc')
    return { version: '1', title: 'Wallet servers saved',
      message: rpc ? 'Restart BasicSwap to load the node connection. To activate RPC, select Full Node (RPC) in BasicSwap’s coin settings and restart after current swaps finish.' : 'Restart BasicSwap after current swaps finish.', result: null }
  },
)

export const setNodeLogin = sdk.Action.withInput(
  'set-node-login',
  async () => ({
    name: 'Set node RPC login',
    description: 'Verify and save a login for the Bitcoin node on this StartOS server.',
    warning: null, allowedStatuses: 'any', group: null, visibility: 'enabled', access: 'user',
  }),
  sdk.InputSpec.of({
    coin: sdk.Value.select({ name: 'Wallet', default: 'btc', values: { btc: 'Bitcoin (BTC)', xbt: 'Bitcoin Blake2b (XBT)' } }),
    user: sdk.Value.text({ name: 'RPC username', required: true, default: null }),
    password: sdk.Value.text({ name: 'RPC password', description: 'Use a generated URL-safe password for the dedicated RPC login.', required: true, masked: true, default: null }),
  }),
  async () => ({}),
  async ({ effects, input }) => {
    await sdk.SubContainer.withTemp(effects, { imageId: 'basicswap' }, data, 'node-login', async sub => {
      const result = await sub.exec(['/usr/local/bin/bsx-admin', 'set-node-login'], {
        user: '1000:1000', input: JSON.stringify(input),
      }, 40_000)
      if (result.exitCode !== 0) throw new Error('Could not verify the node, its chain and its wallet RPC using this login.')
    })
    return { version: '1', title: 'Node login verified', message: 'Select Local node (RPC) under BTC and XBT wallet servers.', result: null }
  },
)
