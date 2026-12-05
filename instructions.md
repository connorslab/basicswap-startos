# BasicSwap for StartOS

This testing beta runs BasicSwap on x86_64 StartOS 0.4. This private build also enables XBT pairs with Litecoin, native Ethereum and USDC on Arc mainnet. Each installation creates separate wallets. The package uses Nostr for the order book and encrypted peer messages.

## Open the service

1. Install **BasicSwap** from the testing registry or sideload the signed package, then start the service.
2. In **Actions**, show the website password. Select **Open UI** and sign in. Your browser keeps its session as you navigate.
3. In **Actions**, show the wallet password and store it privately. Use **Unlock wallets** after a service restart. Unlock the wallets before using **Rotate website password** so BasicSwap can update its sign-in settings. Wallet encryption and website sign-in use different passwords.
4. In **Wallets**, check that Bitcoin Blake2b (XBT), Bitcoin (BTC), Monero (XMR), Litecoin (LTC), Ethereum (ETH) and USDC (Arc) report the expected network and sync status before depositing funds. StartOS can show the interface while the wallets are still connecting.
5. To create an offer, choose the market and enter its amounts. **Public Network** is the recipient for a public order. **New Address** creates a local messaging identity for the sender. Review the terms, including auto-accept, before publishing.

## Connections

BTC uses local Fulcrum by default and XBT uses local Electrs Pruned. Configure Electrs Pruned to index the BLAKE2b chain. In **Actions → BTC and XBT wallet servers**, choose **Local server (Electrs)** to use Electrs for BTC, or **Public servers** for either wallet. Restart BasicSwap with no pending trades to apply the settings. The wallets keep their keys and addresses. Litecoin uses public Electrum servers. ETH and USDC on Arc use their respective mainnet RPC services. The package also runs its own Monero wallet RPC. Use **Set Monero daemon** to choose a restricted HTTPS Monero node. A remote chain backend can associate wallet requests with this service.

BasicSwap uses the local Particl wallet to derive swap and messaging keys. The wallet component runs offline at genesis. It does not download a Particl blockchain, peer for Particl, or relay the order book. The browser and live updates share the StartOS service address. Wallet RPC stays inside the service.

## Backups and recovery

Open **Wallets → Back up wallets → Download encrypted backup** in BasicSwap. Save the file and keep the wallet password separately. Use **Actions → Show wallet password** in StartOS to retrieve it. The file protects the wallet recovery words and the original Monero scan height.

To see the words on the server, SSH into StartOS from a private terminal, then run these commands one at a time. The first opens the BasicSwap service shell. The second asks for confirmation before displaying the words. Record them in order, together with the Monero restore height, then exit the shell. [Start9's service terminal instructions](https://docs.start9.com/start-os/0.4.0.x/service-containers.html)

```sh
start-cli package attach basicswap -n basicswap
bsx-admin recovery-phrase
exit
```

Back up the full BasicSwap service using StartOS as well. That backup includes the Nostr identity, swap database and signed refunds. A seed phrase alone cannot recover an in-progress trade. Keep the StartOS backup credential securely.

For an orderly migration, settle or refund open swaps and withdraw outstanding offers, take a current backup, then shut down the old instance before starting the restored one. Unlock the restored wallets and check the market, balances, and swap history before trading. Inspect each swap independently if the backup predates a live trade.

Use disposable wallets for initial testing.
