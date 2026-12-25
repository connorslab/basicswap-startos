# BasicSwap for StartOS

This testing beta runs BasicSwap on x86_64 StartOS 0.4. The base XBT pairs are BTC, XMR, LTC, native ETH and USDC on Arc. Each installation creates separate wallets. The package uses Nostr for the order book and encrypted peer messages.

XBT follows the standard swap rules for configured public wallets. The package does not install additional full nodes such as Bitcoin Cash. The internal Particl wallet stays offline and needs no chain sync.

## Choose what to report

**Existing installations** keep their reporting preferences. To expand beyond XBT/BTC, XBT/XMR and XBT/USDC (Arc), open **Settings → General**, select **Include all trading pairs in future reports** and choose **Save reporting preference**. Only future settlements qualify. If reporting is off, turn on maker reporting first. Taker reporting is optional and requires maker reporting.

**New mainnet installations** enable the 14 default pairs, maker and taker reports, per-swap reporting keys and XBT transaction references by default. Transaction references apply only to pairs that include XBT. Public references can link reports to on-chain addresses. Review these choices before trading.

## Open the service

1. Install **BasicSwap** from the testing registry or sideload the signed package, then start the service.
2. In **Actions**, choose **Show website password**. Open the service UI and sign in with that password. Signing in unlocks the trading wallets for all authenticated users, including after a restart. An enabled AMM can resume trading.
3. If the unlock screen appears, enter the website password again or use your wallet encryption password. **Actions → Show wallet password** retrieves the original encryption password for recovery. Unlock the wallets before rotating the website password.
4. In **Wallets**, check that Bitcoin Blake2b (XBT), Bitcoin (BTC), Monero (XMR), Litecoin (LTC), Ethereum (ETH) and USDC (Arc) report the expected network and sync status before depositing funds. StartOS can show the interface while the wallets are still connecting.
5. To create an offer, choose the market and enter its amounts. **Public Network** is the recipient for a public order. **New Address** creates a local messaging identity for the sender. Review the terms, including auto-accept, before publishing.

## Connections

New installations use public Electrum servers for BTC and XBT. Upgrades keep each wallet connection. In **Actions → BTC and XBT wallet servers**, both wallets offer **Local Fulcrum**, **Local Fulcrum (pruned)**, **Local Electrs**, **Local Electrs (pruned)**, **Public Electrum servers**, and **Local node (RPC)**. Install and sync an indexer built for the wallet's chain. Select a different service for each local wallet. BasicSwap verifies the chain before saving the selection and again at startup. The standard and BLAKE2b Fulcrum builds use the same StartOS package ID. Fulcrum Pruned has a separate ID and can run alongside either build.

### Connect directly to your node

1. Enable wallet RPC on the local Bitcoin service for BTC or Knots (BLAKE2b) for XBT. Create a separate RPC login for BasicSwap in that service. The login needs permission to create, load, unlock and use the swap wallets. BasicSwap uses an encrypted descriptor wallet and a separate watch-only wallet for each chain.
2. In **Actions → Set node RPC login**, select the coin and enter its RPC username and password. BasicSwap verifies the chain at block 961,640 before saving the login.
3. Select **Local node (RPC)** for that coin and restart BasicSwap after pending trades finish. This prepares the connection. In BasicSwap, unlock the wallets, open **Settings → Coins**, choose **Full Node (RPC)** for the same coin and apply. Review the balance and migration information there. Restart BasicSwap and unlock it to activate the node wallet.
4. To return to Electrum, first select **Light Wallet (Electrum)** in BasicSwap's coin settings while the node wallet is available. Then choose the Electrum server in StartOS, restart and unlock. Check the receive address and sync state after a mode change. Back up the BasicSwap service and node wallets before switching modes.

Litecoin uses public Electrum servers. ETH and USDC on Arc use their respective mainnet RPC services. The package also runs its own Monero wallet RPC. Use **Set Monero daemon** to choose a restricted HTTPS Monero node. A remote chain backend can associate wallet requests with this service.

BasicSwap uses the local Particl wallet to derive swap and messaging keys. The wallet component runs offline at genesis. It does not download a Particl blockchain, peer for Particl, or relay the order book. The browser and live updates share the StartOS service address. Wallet RPC stays inside the service.

## Backups and recovery

Back up your wallets before you deposit any coins. A new installation shows this as a task on the service page.

Open **Wallets → Back up wallets → Download encrypted backup** in BasicSwap. Save the file and keep the wallet password separately. Use **Actions → Show wallet password** in StartOS to retrieve it. The file protects the wallet recovery words and the original Monero scan height.

### Open the encrypted backup

`basicswap-wallet-recovery.asc` is a standard OpenPGP file, encrypted with the wallet password. Open it on a private computer:

- **Windows:** install [Gpg4win](https://www.gpg4win.org), then right-click the file and choose **Decrypt and verify**.
- **macOS:** install [GPG Suite](https://gpgtools.org), then right-click the file and choose **Services → OpenPGP: Decrypt File**.
- **Linux:** run `gpg --decrypt basicswap-wallet-recovery.asc` in a terminal.

Enter the wallet password, not the website password. The 24 recovery words are listed as `master_mnemonic`. The Linux command only displays them. The Windows and macOS apps save a decrypted copy, so delete that copy once you have checked the words.

### Show the words on the server

To see the words on the server, SSH into StartOS from a private terminal, then run these commands one at a time. The first opens the BasicSwap service shell. The second asks for confirmation before displaying the words. Record them in order, together with the Monero restore height, then exit the shell. [Start9's service terminal instructions](https://docs.start9.com/start-os/0.4.0.x/service-containers.html)

```sh
start-cli package attach basicswap -n basicswap
bsx-admin recovery-phrase
exit
```

Back up the full BasicSwap service using StartOS as well. That backup includes the Nostr identity, swap database and signed refunds. A seed phrase alone cannot recover an in-progress trade. Keep the StartOS backup credential securely.

For an orderly migration, settle or refund open swaps and withdraw outstanding offers, take a current backup, then shut down the old instance before starting the restored one. Unlock the restored wallets and check the market, balances, and swap history before trading. Inspect each swap independently if the backup predates a live trade.

Use disposable wallets for initial testing.

## Upgrading an XBT wallet from coin ID 23

If an XBT offer for USDC (Arc) reached the escrow lock and then failed with wallet RPC error `-18`, stop BasicSwap. In **Actions & Config**, choose **Reload XBT node wallets** to load the existing spending and watch-only wallets. If a wallet is missing from the XBT node, restore the original wallet before proceeding.

If this bid blocks the upgrade, choose **Verify a legacy Arc refund** with the service stopped. This checks the sender's refund on Arc and looks for payments to the swap address in XBT block history and the mempool. After a verified refund with no XBT payment, the action backs up the database and records the bid as refunded. Start BasicSwap to continue the upgrade. If the escrow remains open, the USDC sender should check its refund status on their installation.

The package now uses coin ID 22 for XBT. Before upgrading from ID 23, finish or recover pending XBT swaps and revoke your open XBT offers or let them expire. Make a full service-volume backup. The first startup identifies the old wallet from local records, saves a verified SQLite snapshot beside the database, and keeps the same XBT receive addresses. Create fresh offers once both peers have updated. Public offers from the previous ID cannot identify their chain reliably.

The encrypted recovery download and the terminal recovery screen include the original XBT wallet derivation index for upgraded wallets. Record it with the recovery phrase. A full volume restore preserves it automatically. To recover from words alone, use the original package for that wallet or derive the original BasicSwap wallet root at `44445555h/1h/<saved index>/1` from the Particl master account. Returning to an older release requires the complete pre-update backup.

## Additional XBT markets

On direct connections, BCH, DOGE, DASH, FIRO and PIVX use lightweight public indexes and sign locally. Each trades with XBT in either direction. Use standard transparent deposits. FIRO Spark, mining rewards and staking rewards are unsupported in these wallets. No extra blockchain download is needed.

Public services can associate address or script lookups with your IP. Two sources must agree before spending. Under **Settings → Coins → Backup RPC nodes**, you can add a read-only node to verify a payment if one public source is unavailable. At least one public index must still work. RPC credentials are stored in the service data and may be included in backups. Use a dedicated read-only login.

Keep a full service backup, including the internal wallet, address counters and active swap records. Finish swaps before switching network modes. These five wallets require direct access and do not operate over Tor.
