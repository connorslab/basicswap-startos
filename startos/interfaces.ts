import { sdk, uiPort } from './sdk'
import { writeSetting } from './settings'

const hostId = 'basicswap'
const interfaceId = 'ui'

export const interfaces = sdk.setupInterfaces(async ({ effects }) => {
  const host = sdk.MultiHost.of(effects, hostId)
  const origin = await host.bindPort(uiPort, { protocol: 'http' })
  const ui = sdk.createInterface(effects, {
    id: interfaceId,
    name: 'BasicSwap',
    description: 'Open the authenticated trading interface.',
    type: 'ui',
    masked: false,
    schemeOverride: null,
    username: null,
    path: '',
    query: {},
  })
  return [await origin.export([ui])]
})

export const syncOrigins = sdk.setupOnInit(async (effects) => {
  const origins = await sdk.host
    .getOwn(effects, hostId, (host) => {
      const addresses = Object.values(host?.bindings ?? {})
        .flatMap((binding) => Object.values(binding.interfaces))
        .filter((iface) => iface.id === interfaceId)
        .flatMap((iface) => iface.addressInfo.nonLocal.format('url'))
        .filter((url) => url.protocol === 'https:')
        .map((url) => url.origin)
      return [...new Set(addresses)].sort()
    })
    .const()
  await writeSetting('allowed-origins', origins.join('\n'))
})
