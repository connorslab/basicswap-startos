import { data, sdk } from './sdk'

export const main = sdk.setupMain(async ({ effects }) => {
  const service = sdk.SubContainer.of(
    effects,
    { imageId: 'basicswap' },
    data,
    'basicswap',
  )
  return sdk.Daemons.of(effects)
    .addOneshot('prepare-storage', {
      subcontainer: service,
      exec: {
        user: 'root',
        command: [
          'install',
          '-d',
          '-m',
          '0700',
          '-o',
          '1000',
          '-g',
          '1000',
          '/data/orderbook',
        ],
      },
      requires: [],
    })
    .addDaemon('basicswap', {
      subcontainer: service,
      exec: {
        command: ['/usr/local/bin/bsx-start'],
        user: '1000:1000',
        runAsInit: true,
        sigtermTimeout: 60_000,
      },
      ready: {
        display: 'Trading services',
        gracePeriod: 120_000,
        fn: async () => {
          const result = await service.exec(
            ['/usr/local/bin/bsx-health'],
            { user: '1000:1000' },
            10_000,
          )
          const message =
            result.stdout.toString().trim() || result.stderr.toString().trim()
          return result.exitCode === 0
            ? { result: 'success', message }
            : {
                result: 'failure',
                message:
                  message || 'BasicSwap has not finished its readiness checks.',
              }
        },
      },
      requires: ['prepare-storage'],
    })
})
