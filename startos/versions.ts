import { sdk, data } from './sdk'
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

const marketFeedIsolation = VersionInfo.of({
  version: '0.1.0:3',
  releaseNotes: {
    en_US: 'A price history request can fail while charts for the other markets continue to load.',
  },
  migrations: {},
})

const marketMaker = VersionInfo.of({
  version: '0.1.0:4',
  releaseNotes: {
    en_US: 'Restore the automated market maker controls in the BasicSwap web interface.',
  },
  migrations: {},
})

const moneroSync = VersionInfo.of({
  version: '0.1.0:5',
  releaseNotes: {
    en_US: 'Restore Monero wallet synchronization and show wallet scan progress against the chain tip.',
  },
  migrations: {},
})

const walletRecovery = VersionInfo.of({
  version: '0.1.0:6',
  releaseNotes: {
    en_US: 'Download an encrypted recovery backup from Wallets. The server owner can also view the original recovery words and Monero restore height in a private terminal.',
  },
  migrations: {},
})

const upstream0195 = VersionInfo.of({
  version: '0.1.0:7',
  releaseNotes: {
    en_US: 'Update BasicSwap to v0.19.5 to fix a remote crash during Monero swaps.',
  },
  migrations: {},
})

const privatePairs = VersionInfo.of({
  version: '0.1.0:8',
  releaseNotes: { en_US: 'Private test of local BTC and XBT indexers and XBT pairs with LTC, ETH and USDC on Arc.' },
  migrations: {},
})

const setupWording = VersionInfo.of({
  version: '0.1.0:9',
  releaseNotes: { en_US: 'Clarify how to set up liquidity offers, choose a price and review enabled templates.' },
  migrations: {},
})

const ammSafeguards = VersionInfo.of({
  version: '0.1.0:10',
  releaseNotes: { en_US: 'Reconcile sale budgets, check bid counterparties and reserve the paying currency before trading.' },
  migrations: {},
})

const walletServerLabels = VersionInfo.of({
  version: '0.1.0:11',
  releaseNotes: { en_US: 'Simplify the local and public wallet server labels.' },
  migrations: {},
})

const walletBackends = VersionInfo.of({
  version: '0.1.0:12',
  releaseNotes: { en_US: 'Check AMM offer minimums and add matching BTC and XBT Electrum and direct node RPC settings.' },
  migrations: {},
})

const wireId = VersionInfo.of({
  version: '0.1.0:13',
  releaseNotes: { en_US: 'Use coin ID 23 for XBT offers and preserve existing wallet addresses. Finish pending XBT swaps and revoke open offers before updating.' },
  migrations: {},
})

const persistedWireId = VersionInfo.of({
  version: '0.1.0:14',
  releaseNotes: { en_US: 'Update the persisted XBT connection setting alongside the wallet database. Upgrades from revision 13 resume automatically.' },
  migrations: {},
})

const nostrRevokes = VersionInfo.of({
  version: '0.1.0:15',
  releaseNotes: { en_US: 'Lower the BTC offer minimum to 25,000 sats. Refresh open and sent offers after a Nostr relay accepts a revocation. Both peers need the lower minimum for smaller offers.' },
  migrations: {},
})

const orderbookControls = VersionInfo.of({
  version: '0.1.0:16',
  releaseNotes: { en_US: 'Fix the sort arrows and filter removal symbol on the public and personal order books. Each click advances the sort once.' },
  migrations: {},
})

const sellingCoinMinimum = VersionInfo.of({
  version: '0.1.0:17',
  releaseNotes: { en_US: 'The AMM offer editor uses the selling coin minimum. BTC offers can start at 25,000 sats.' },
  migrations: {},
})

const upstreamSwapFixes = VersionInfo.of({
  version: '0.1.0:18',
  releaseNotes: { en_US: 'Fix Smart Buy redeem-fee estimates for EVM pairs, count known counterparties in both swap roles for auto-accept, and apply the configured minimum lock time in the offer form.' },
  migrations: {},
})

const ammOffers = VersionInfo.of({
  version: '0.1.0:20',
  releaseNotes: { en_US: 'Allow the AMM to post alongside manual offers for the same pair when enough funds remain.' },
  migrations: {},
})

const miningRewardMaturity = VersionInfo.of({
  version: '0.1.0:21',
  releaseNotes: { en_US: 'The XBT light wallet tracks immature mining rewards and excludes them from swap funding until Knots allows them to be spent.' },
  migrations: {},
})

const walletLogin = VersionInfo.of({
  version: '0.1.0:22',
  releaseNotes: { en_US: 'Choose any installed Electrs or Fulcrum index for either wallet. BasicSwap checks that each local index serves the selected chain. Signing in with the website password also unlocks the trading wallets.' },
  migrations: {},
})

const oracleSources = VersionInfo.of({
  version: '0.1.0:23',
  releaseNotes: { en_US: 'Choose XBT oracle markets in Settings. Wallet values and AMM oracle rates use the first enabled source with a fresh quote.' },
  migrations: {},
})

const ammMarketInputs = VersionInfo.of({
  version: '0.1.0:24',
  releaseNotes: { en_US: 'The AMM checks all pages of matching offers and explains which price input is missing when both sources are required.' },
  migrations: {},
})

const dailyChange = VersionInfo.of({
  version: '0.1.0:25',
  releaseNotes: { en_US: 'Show the daily XBT price change using the USD chart history.' },
  migrations: {},
})

const ammOrderbook = VersionInfo.of({
  version: '0.1.0:26',
  releaseNotes: { en_US: 'Fix AMM offers stopping when a matching order-book price is available.' },
  migrations: {},
})

const depositRecovery = VersionInfo.of({
  version: '0.1.0:27',
  releaseNotes: { en_US: 'Private test build. Preview BTC and XBT deposit recovery from the wallet, prefer XBT.live for XBT quotes, and opt in to individual Nostr fill reports in General settings.' },
  migrations: {},
})

const sidedFills = VersionInfo.of({
  version: '0.1.0:28',
  releaseNotes: { en_US: 'Private test build. Completed swap reports include the maker side and support XBT/XMR. Enable the updated reporting format in General settings.' },
  migrations: {},
})

const recoveryContrast = VersionInfo.of({
  version: '0.1.0:29',
  releaseNotes: { en_US: 'Private test build. Improve text and input contrast in the BTC and XBT wallet recovery panel.' },
  migrations: {},
})

const guidedRecovery = VersionInfo.of({
  version: '0.1.0:30',
  releaseNotes: { en_US: 'Private test build. Check your current deposit address in one click and review the fee and receiving address before recovering funds.' },
  migrations: {},
})

const publicRecovery = VersionInfo.of({
  version: '0.1.0:31',
  releaseNotes: { en_US: 'Recover BTC or XBT sent to the other wallet and review the fee before sending. XBT.live has first priority for XBT quotes when enabled. Individual completed swap reports can be enabled in General settings and are off by default. New offers default to auto-accepting matching bids.' },
  migrations: {},
})

const transactionReferences = VersionInfo.of({
  version: '0.1.0:32',
  releaseNotes: { en_US: 'Makers can opt in to sharing XBT transaction references with future completed swap reports. General settings explains how those references link a public Nostr key to on-chain addresses. Sharing is off by default.' },
  migrations: {},
})

const participantReporting = VersionInfo.of({
  version: '0.1.0:33',
  releaseNotes: { en_US: 'Either swap participant can report future completed XBT fills. Enable taker reporting in General settings. Charts count each shared fill once. On a stalled adaptor swap, the sender can retry a previously sent Nostr lock release after five minutes while the locks remain safe.' },
  migrations: {},
})

const rpcParams = VersionInfo.of({
  version: '0.1.0:34',
  releaseNotes: { en_US: 'Fix startup with node RPC proxies that require an empty argument list. BasicSwap can now complete the XBT readiness check on these connections.' },
  migrations: {},
})

const reportingKeys = VersionInfo.of({
  version: '0.1.0:35',
  releaseNotes: { en_US: 'New mainnet installs report completed maker swaps by default. Upgrades preserve reporting preferences. Choose a separate key for each future v3 swap in General settings. Taker reporting and transaction IDs have separate opt-ins.' },
  migrations: {},
})

const btcb2 = VersionInfo.of({
  version: '0.1.0:36',
  releaseNotes: { en_US: 'XBT now uses the BTCB2 integration and coin ID 22. Finish pending swaps and revoke open XBT offers on the previous version before upgrading. Existing wallets keep their original keys. Peers on ID 23 need to upgrade to trade XBT with this version.' },
  migrations: {},
})

const orderBook = VersionInfo.of({
  version: '0.1.0:37',
  releaseNotes: { en_US: 'Fix the order book failing to open when price charts include BTC or another exchange-priced market.' },
  migrations: {},
})

const orderIcons = VersionInfo.of({
  version: '0.1.0:38',
  releaseNotes: { en_US: 'Use the registered XBT icon on both sides of an order book row.' },
  migrations: {},
})

const publicElectrum = VersionInfo.of({
  version: '0.1.0:39',
  releaseNotes: { en_US: 'New installations use public Electrum for BTC and XBT. Upgrades preserve wallet connections and keys. Before upgrading from XBT coin ID 23, finish pending swaps and revoke or let open XBT offers expire.' },
  migrations: { up: async ({ effects }) => {
    await sdk.SubContainer.withTemp(effects, { imageId: 'basicswap' }, data, 'preserve-wallet-servers', async sub => {
      const result = await sub.exec(['/opt/venv/bin/python', '/opt/runtime/preserve_wallet_servers.py'], { user: 'root' }, 30_000)
      if (result.exitCode !== 0) throw new Error('Could not preserve the existing wallet server selection.')
    })
  } },
})

const bidExpiry = VersionInfo.of({
  version: '0.1.0:40',
  releaseNotes: { en_US: 'The XBT upgrade can now expire unfunded bids that timed out before acceptance. If a bid still needs attention, the logs show its state and count.' },
  migrations: {},
})

const balanceScan = VersionInfo.of({
  version: '0.1.0:41',
  releaseNotes: { en_US: 'Preserves the XBT bid migration fix. The AMM now waits for the initial XBT Electrum wallet scan before making balance decisions.' },
  migrations: {},
})

const walletLabels = VersionInfo.of({
  version: '0.1.0:42',
  releaseNotes: { en_US: 'Wallet and price cards now show Bitcoin Blake2b (XBT). Balances use XBT. The readiness check identifies when the first XBT Electrum balance scan is still running.' },
  migrations: {},
})

const offerLabels = VersionInfo.of({
  version: '0.1.0:43',
  releaseNotes: { en_US: 'Offer and bid details show Bitcoin Blake2b (XBT), and amounts use XBT. New mainnet installations report completed swaps as maker and taker, sign supported reports with a per-swap key, and share XBT transaction references for amount matching. Public references can link wallet activity. Change these options in Settings > General. Upgrades preserve existing choices.' },
  migrations: {},
})

const contractStatus = VersionInfo.of({
  version: '0.1.0:44',
  releaseNotes: { en_US: 'Contract escrow swap status, progress and deadline labels now use display tickers such as XBT and USDC. The API retains BTCB2 and USDC_ARC.' },
  migrations: {},
})

const smartBuy = VersionInfo.of({
  version: '0.1.0:45',
  releaseNotes: { en_US: 'Smart Buy checks spendable Electrum outputs for Max and percentage bids, including before the first balance refresh. If Electrum is unavailable, the bid can be retried once the wallet is synced.' },
  migrations: {},
})

const settledRefunds = VersionInfo.of({
  version: '0.1.0:46',
  releaseNotes: { en_US: 'Historical refunded or swiped XBT bids can now migrate from coin ID 23 after deactivation. Pending recovery work still blocks the upgrade.' },
  migrations: {},
})

const freshMoneroFallback = VersionInfo.of({
  version: '0.1.0:47',
  releaseNotes: { en_US: 'Fresh installations verify a second public Monero daemon if the default is unavailable or out of sync. Saved endpoints and existing wallets keep their selection.' },
  migrations: {},
})

const publicMoneroNodes = VersionInfo.of({
  version: '0.1.0:48',
  releaseNotes: { en_US: 'Monero One is the default Monero daemon. A fresh wallet verifies Seth For Privacy as a fallback if needed. Explicitly selected nodes keep priority.' },
  migrations: {},
})

const websocketRouting = VersionInfo.of({
  version: '0.1.0:49',
  releaseNotes: { en_US: 'Live updates use the configured WebSocket port on direct HTTP installs and the same-origin endpoint behind the package gateway.' },
  migrations: {},
})

const arcRefund = VersionInfo.of({
  version: '0.1.0:50',
  releaseNotes: { en_US: 'Adds a stopped-service action to verify an Arc refund when an XBT wallet RPC error blocks a legacy upgrade.' },
  migrations: {},
})

const marketViews = VersionInfo.of({
  version: '0.1.0:51',
  releaseNotes: { en_US: 'See what you send and receive on offers, bids and swaps. Filter your own offers and compare trades with a recent market price when available. This update also speeds up long lists, refreshes cached scripts, reuses Electrum fee estimates and resumes Monero scans from the wallet height.' },
  migrations: {},
})

const allPairs = VersionInfo.of({
  version: '0.1.0:52',
  releaseNotes: {
    en_US: 'Completed swap reports can cover all 14 supported pairs. Existing installations keep their preferences. To opt in, open Settings > General, select Include all trading pairs in future reports and save. New mainnet installations enable all pairs, maker and taker reports, per-swap keys and XBT transaction references by default. References apply only to XBT pairs and can reveal on-chain addresses.',
  },
  migrations: {},
})

const pendingSends = VersionInfo.of({
  version: '0.1.0:53',
  releaseNotes: { en_US: 'BTC, LTC and XBT wallets using Electrum now clear confirmed sends from pending totals. Older sends are checked in small batches during background wallet refreshes. Unconfirmed sends stay pending, and failed lookups retry automatically. No wallet reset or rescan is needed.' },
  migrations: {},
})

const upstream0196 = VersionInfo.of({
  version: '0.1.0:54',
  releaseNotes: { en_US: 'BasicSwap 0.19.6 improves swap recovery, Electrum fee handling and Nostr delivery. The AMM can replace offers as rates change. This release keeps XBT, existing reporting choices and offline Particl. Finish active swaps and back up the service before updating. The database upgrades from version 43 to 47.' },
  migrations: {},
})

const xbtRateLabels = VersionInfo.of({
  version: '0.1.0:55',
  releaseNotes: { en_US: 'The order book now shows XBT in both directions of each Bitcoin Blake2b rate. Prices, wallet links and swap settings are unchanged. Finish active swaps and back up before updating.' },
  migrations: {},
})

const xbtPriceRetry = VersionInfo.of({
  version: '0.1.0:56',
  releaseNotes: { en_US: 'The order book now retries missing XBT prices automatically when other quotes arrive first. The card shows N/A while waiting for a price. Finish active swaps and back up before updating.' },
  migrations: {},
})

const upstream0197 = VersionInfo.of({
  version: '0.1.0:57',
  releaseNotes: { en_US: 'BasicSwap 0.19.7 improves Nostr bid delivery, lock checks, refunds and Electrum failover. New AMM offers default to four hours where supported. Includes Monero wallet RPC 0.18.5.5. Finish active swaps and back up before updating.' },
  migrations: {},
})

const headerSync = VersionInfo.of({
  version: '0.1.0:58',
  releaseNotes: { en_US: 'Fix XBT Electrum header sync and 24-hour price changes. XBT now follows BasicSwap pair rules. Particl stays offline. Back up and finish active swaps before updating.' },
  migrations: {},
})

const lightWallets = VersionInfo.of({
  version: '0.1.0:59',
  releaseNotes: { en_US: 'Adds BCH, DOGE, DASH, FIRO and PIVX wallets for XBT swaps with local signing on direct connections. Retries the initial XBT balance scan. Finish active swaps and back up before updating.' },
  migrations: {},
})

const walletLayout60 = VersionInfo.of({
  version: '0.1.0:60',
  releaseNotes: { en_US: 'Keep XBT first and show all enabled wallets while balances load. Adds BCH, DOGE, DASH, FIRO and PIVX for XBT swaps with local signing on direct connections. Back up and finish active swaps before updating.' },
  migrations: {},
})

const current = VersionInfo.of({
  version: '0.1.0:61',
  releaseNotes: { en_US: 'Fix missing XBT spend references in completed USDC (Arc) and ETH swaps when transaction reporting is enabled. This applies to new redemptions and keeps your existing privacy settings. Finish active swaps and back up before updating.' },
  migrations: {},
})

export const versionGraph = VersionGraph.of({
  current,
  other: [initial, walletLayout, priceChart, marketFeedIsolation, marketMaker, moneroSync, walletRecovery, upstream0195, privatePairs, setupWording, ammSafeguards, walletServerLabels, walletBackends, wireId, persistedWireId, nostrRevokes, orderbookControls, sellingCoinMinimum, upstreamSwapFixes, ammOffers, miningRewardMaturity, walletLogin, oracleSources, ammMarketInputs, dailyChange, ammOrderbook, depositRecovery, sidedFills, recoveryContrast, guidedRecovery, publicRecovery, transactionReferences, participantReporting, rpcParams, reportingKeys, btcb2, orderBook, orderIcons, publicElectrum, bidExpiry, balanceScan, walletLabels, offerLabels, contractStatus, smartBuy, settledRefunds, freshMoneroFallback, publicMoneroNodes, websocketRouting, arcRefund, marketViews, allPairs, pendingSends, upstream0196, xbtRateLabels, xbtPriceRetry, upstream0197, headerSync, lightWallets, walletLayout60],
})
