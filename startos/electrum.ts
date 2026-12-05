import { FileHelper, z } from '@start9labs/start-sdk'
import { sdk } from './sdk'

const btc = z.enum(['fulcrum', 'electrs', 'public'])
const xbt = z.enum(['electrs-pruned', 'public'])
const defaults = { btc: 'fulcrum', xbt: 'electrs-pruned' } as const
const settings = FileHelper.json(
  { base: sdk.volumes.main, subpath: '/electrum.json' },
  z.object({ btc, xbt }),
)

export const electrumDependencies = sdk.setupDependencies(async ({ effects }) => {
  const selection = (await settings.read().const(effects)) ?? defaults
  const required = { kind: 'running' as const, versionRange: '*', healthChecks: [] }
  return Object.fromEntries(Object.values(selection)
    .filter(id => id !== 'public')
    .map(id => [id, required]))
})

export const selectElectrum = sdk.Action.withInput(
  'select-electrum',
  async () => ({
    name: 'BTC and XBT wallet servers',
    description: 'Select an indexer for each wallet. Local mode keeps address lookups on this server.',
    warning: 'Restart BasicSwap after current swaps finish to apply the change.',
    allowedStatuses: 'any', group: null, visibility: 'enabled', access: 'user',
  }),
  sdk.InputSpec.of({
    btc: sdk.Value.select({ name: 'Bitcoin (SHA-256)', default: defaults.btc,
      values: { fulcrum: 'Local Fulcrum', electrs: 'Local Electrs', public: 'Public light wallet servers' } }),
    xbt: sdk.Value.select({ name: 'Bitcoin Blake2b', default: defaults.xbt,
      values: { 'electrs-pruned': 'Local Electrs Pruned (BLAKE2b index)', public: 'Public light wallet servers' } }),
  }),
  async () => (await settings.read().once()) ?? defaults,
  async ({ effects, input }) => {
    await settings.merge(effects, { btc: btc.parse(input.btc), xbt: xbt.parse(input.xbt) })
    return { version: '1', title: 'Wallet servers saved',
      message: 'Restart BasicSwap after current swaps finish.', result: null }
  },
)
