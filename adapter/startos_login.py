"""Unlock the StartOS wallets following a successful interactive service sign-in."""
from pathlib import Path
from threading import Lock

from basicswap.util.rfc2440 import verify_rfc2440_password

WALLET_PASSWORD = Path("/data/orderbook/wallet-password")
_login_lock = Lock()


def stored_wallet_password():
    password = WALLET_PASSWORD.read_text(encoding="utf-8").rstrip("\r\n")
    if not password:
        raise ValueError("Wallet password unavailable")
    return password


def unlock_after_login(client):
    # Two browsers may sign in while wallets are still loading.
    with _login_lock:
        if not client.isSystemUnlocked():
            client.unlockWallets(stored_wallet_password())


def manual_unlock_password(client, entered):
    auth_hash = client.settings.get("client_auth_hash")
    if auth_hash and verify_rfc2440_password(auth_hash, entered):
        return stored_wallet_password()
    return entered
