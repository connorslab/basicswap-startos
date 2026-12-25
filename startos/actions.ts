import { selectElectrum, setNodeLogin } from './electrum'
import { data, sdk } from './sdk'
import { setMoneroEndpoint } from './monero'

type PasswordCommand =
  'web-password' | 'rotate-web-password' | 'wallet-password'

function passwordAction<C extends PasswordCommand>(command: C) {
  const wallet = command === 'wallet-password'
  const rotate = command === 'rotate-web-password'
  return sdk.Action.withoutInput(
    command,
    async () => ({
      name: wallet
        ? 'Show wallet password'
        : rotate
          ? 'Rotate website password'
          : 'Show website password',
      description: wallet
        ? 'Retrieve the local wallet encryption password.'
        : rotate
          ? 'Generate a new website password.'
          : 'Retrieve the BasicSwap website password.',
      warning: wallet
        ? 'This password can unlock the trading wallets. Store it privately.'
        : rotate
          ? 'Unlock the wallets first. Anyone using the old website password will need the new one.'
          : null,
      allowedStatuses: rotate ? 'only-running' : 'any',
      group: null,
      visibility: 'enabled',
      access: 'user',
    }),
    async ({ effects }) => {
      const password = await sdk.SubContainer.withTemp(
        effects,
        { imageId: 'basicswap' },
        data,
        command,
        async (sub) => {
          if (rotate) {
            const change = await sub.exec(
              ['/usr/local/bin/bsx-admin', 'rotate-web-password'],
              { user: '1000:1000' },
              30_000,
            )
            if (change.exitCode !== 0)
              throw new Error(
                'BasicSwap could not rotate the website password.',
              )
          }
          const res = await sub.exec(
            [
              '/usr/local/bin/bsx-admin',
              wallet ? 'wallet-password' : 'web-password',
            ],
            { user: '1000:1000' },
            10_000,
          )
          const value = res.stdout.toString().trim()
          if (res.exitCode !== 0 || !value || /[\r\n]/.test(value)) {
            throw new Error(
              'Credential unavailable. Start BasicSwap and allow initialization to finish.',
            )
          }
          return value
        },
      )
      return {
        version: '1',
        title: wallet ? 'Wallet access' : 'Website access',
        message: wallet
          ? 'Use this password in the Unlock wallets action.'
          : 'Enter this password on the BasicSwap sign-in page.',
        result: {
          type: 'single',
          name: wallet ? 'Wallet password' : 'Website password',
          description: null,
          value: password,
          masked: true,
          copyable: true,
          qr: false,
        },
      }
    },
  )
}

const unlockWallets = sdk.Action.withInput(
  'unlock-wallet',
  async () => ({
    name: 'Unlock wallets',
    description: 'Unlock the installed wallets with their encryption password.',
    warning:
      'Unlocking enables wallet operations for authenticated BasicSwap users.',
    allowedStatuses: 'only-running',
    group: null,
    visibility: 'enabled',
    access: 'user',
  }),
  sdk.InputSpec.of({
    password: sdk.Value.text({
      name: 'Wallet password',
      required: true,
      masked: true,
      default: null,
    }),
  }),
  async () => ({}),
  async ({ effects, input }) => {
    if (!input.password || /[\r\n]/.test(input.password))
      throw new Error('Enter the wallet password.')
    await sdk.SubContainer.withTemp(
      effects,
      { imageId: 'basicswap' },
      data,
      'unlock-wallet',
      async (sub) => {
        const res = await sub.exec(
          ['/usr/local/bin/bsx-admin', 'unlock-wallet'],
          {
            user: '1000:1000',
            input: input.password + '\n',
          },
          60_000,
        )
        if (res.exitCode !== 0)
          throw new Error(
            'BasicSwap could not unlock the wallets. Verify the wallet password and service status.',
          )
      },
    )
    return {
      version: '1',
      title: 'Wallets unlocked',
      message: 'BasicSwap accepted the wallet password.',
      result: null,
    }
  },
)

export const backupGuide = sdk.Action.withoutInput(
  'wallet-backup-guide',
  async () => ({
    name: 'Back up wallets',
    description: 'Find the encrypted recovery download and the full service backup.',
    warning: null,
    allowedStatuses: 'any',
    group: null,
    visibility: 'enabled',
    access: 'user',
  }),
  async () => ({
    version: '1',
    title: 'Back up your BasicSwap wallets',
    message: [
      'Do this before you deposit any coins.',
      '1. Open BasicSwap and choose Wallets → Back up wallets → Download encrypted backup. The file holds your 24 recovery words and your Monero restore height.',
      '2. Run Actions → Show wallet password and save that password. It is the only thing that opens the file, and it is not the website password.',
      '3. Keep the file and the password in two different places, both away from this server.',
      '4. Include BasicSwap in a StartOS backup. The recovery words alone cannot restore open swaps, signed refunds or your Nostr identity.',
      'To open the file later, use a free OpenPGP app: Gpg4win on Windows, GPG Suite on macOS, or gpg on Linux. The BasicSwap instructions show how.',
    ].join('\n\n'),
    result: null,
  }),
)

function recoveryAction(loadWallets: boolean) {
  const id = loadWallets ? 'reload-xbt-wallets' : 'reconcile-arc-refund'
  return sdk.Action.withoutInput(
  id,
  async () => ({
    name: loadWallets ? 'Reload XBT node wallets' : 'Verify a legacy Arc refund',
    description: loadWallets ? 'Load the existing spending and watch-only wallets on your XBT node after a wallet RPC error.' : 'Unblock an XBT upgrade after a missing RPC wallet interrupted an XBT offer for USDC (Arc). The Arc RPC and your synced XBT node must be online.',
    warning: loadWallets ? null : 'After verifying the Arc refund and checking for an XBT payment, this action backs up the swap database and marks the bid refunded.',
    allowedStatuses: 'only-stopped', group: null, visibility: 'enabled', access: 'user',
  }),
  async ({ effects }) => {
    const message = await sdk.SubContainer.withTemp(effects, { imageId: 'basicswap' }, data, id, async sub => {
      const args = ['/opt/venv/bin/python', '/opt/runtime/arc_refund.py']
      if (loadWallets) args.push('load-wallets')
      const result = await sub.exec(args, { user: '1000:1000' }, 900_000)
      const message = result.stdout.toString().trim()
      if (result.exitCode !== 0) throw new Error(message || 'The recovery action could not finish.')
      return message
    })
    return { version: '1', title: loadWallets ? 'XBT node wallets' : 'Legacy Arc refund', message, result: null }
  },
)
}

export const actions = sdk.Actions.of()
  .addAction(recoveryAction(false))
  .addAction(recoveryAction(true))
  .addAction(passwordAction('web-password'))
  .addAction(passwordAction('rotate-web-password'))
  .addAction(passwordAction('wallet-password'))
  .addAction(unlockWallets)
  .addAction(backupGuide)
  .addAction(setMoneroEndpoint)
  .addAction(selectElectrum)
  .addAction(setNodeLogin)
