import { sdk } from './sdk'
import { writeSetting } from './settings'

export const setMoneroEndpoint = sdk.Action.withInput(
  'set-monero-endpoint',
  async () => ({
    name: 'Set Monero daemon',
    description:
      'Choose a restricted, synchronized Monero mainnet RPC server reachable over HTTPS.',
    warning:
      'BasicSwap will use this endpoint after its next restart. Schedule the restart when no swaps are active.',
    allowedStatuses: 'any',
    group: null,
    visibility: 'enabled',
    access: 'user',
  }),
  sdk.InputSpec.of({
    endpoint: sdk.Value.text({
      name: 'Restricted HTTPS RPC endpoint',
      placeholder: 'https://node.example.com:18089',
      required: true,
      default: null,
    }),
  }),
  async () => {
    try {
      const saved = await sdk.volumes.main.readFile(
        'orderbook/xmr-endpoint',
        'utf8',
      )
      return { endpoint: saved.toString().trim() }
    } catch (error) {
      if ((error as NodeJS.ErrnoException).code === 'ENOENT') return {}
      throw error
    }
  },
  async ({ input }) => {
    const endpoint = new URL(input.endpoint.trim())
    if (
      endpoint.protocol !== 'https:' ||
      endpoint.username ||
      endpoint.password ||
      endpoint.pathname !== '/' ||
      endpoint.search ||
      endpoint.hash
    ) {
      throw new Error(
        'Enter an HTTPS hostname and port without a username, password, path, query, or fragment.',
      )
    }
    await writeSetting(
      'xmr-endpoint',
      `https://${endpoint.hostname}:${endpoint.port || 443}`,
    )
    return {
      version: '1',
      title: 'Monero daemon saved',
      message: 'Restart BasicSwap when your current swaps have finished.',
      result: null,
    }
  },
)
