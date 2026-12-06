"""Read the installed wallet backup for local display or passphrase-encrypted export."""
import base64
import json
import os
import sqlite3
import stat
import subprocess
import sys
import tempfile

from basicswap.contrib.mnemonic import Mnemonic
from setup_wallets import ROOT


def _private_record(path, limit):
    """Read a bounded, owner-only regular file created by package initialization."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if (stat.S_ISREG(info.st_mode) and info.st_uid == path.parent.stat().st_uid
                    and not info.st_mode & 0o077 and 0 < info.st_size <= limit):
                value = stream.read(limit + 1)
                if len(value) <= limit:
                    return value.removesuffix(b"\n")
    except OSError:
        pass
    raise ValueError("Invalid or unavailable private wallet record.")


def _saved_words(root):
    if not (root / "initialized").is_file():
        raise RuntimeError("Wallet initialization has not completed. Check the original service backup.")
    try:
        phrase = _private_record(root / "recovery-phrase", 256).decode("ascii")
    except ValueError:
        phrase = ""
    if len(phrase.split(" ")) != 24 or not Mnemonic("english").check(phrase):
        raise RuntimeError("A valid private recovery phrase is unavailable. Check the original service backup.")
    return phrase


def _restore_height(root):
    try:
        value = _private_record(root / "xmr-restore-height", 11)
    except ValueError:
        return None
    return int(value) if value.isdigit() and len(value) <= 10 else None


def _xbt_recovery(root):
    database = root / "data" / "db.sqlite"
    if not database.is_file():
        return {}
    with sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        row = db.execute("SELECT value FROM kv_int WHERE key='paperclip_xbt_wallet_key_index'").fetchone()
        return {"xbt_wallet_key_index": row[0]} if row else {}


def _backup_password(root):
    try:
        saved = _private_record(root / "wallet-password", 44)
        raw = base64.b64decode(saved + b"=", altchars=b"-_", validate=True)
        web = _private_record(root / "web-password", 4096)
        # Both packages create this password with secrets.token_urlsafe(32).
        if (len(raw) == 32 and base64.urlsafe_b64encode(raw).rstrip(b"=") == saved
                and len(set(raw)) >= 8 and saved != web):
            return saved
    except ValueError:
        pass
    raise RuntimeError("The package-generated wallet password is unavailable for encrypted backup.")


def encrypted_backup(root=ROOT):
    """Return only ASCII-armored OpenPGP ciphertext, protected by the stored wallet password."""
    phrase = _saved_words(root)
    password = _backup_password(root)
    payload = json.dumps({
        "format": "basicswap-wallet-recovery", "version": 1,
        **_xbt_recovery(root),
        "master_mnemonic": phrase, "monero_restore_height": _restore_height(root),
    }, indent=2).encode("ascii") + b"\n"
    try:
        with tempfile.TemporaryDirectory(prefix="bsx-gpg-") as home:
            read_fd, write_fd = os.pipe()
            with os.fdopen(read_fd, "rb") as password_pipe:
                with os.fdopen(write_fd, "wb") as stream:
                    stream.write(password + b"\n")
                cmd = ["/usr/bin/gpg", "--no-options", "--homedir", home, "--batch", "--no-tty",
                       "--no-autostart", "--disable-dirmngr", "--no-symkey-cache",
                       "--pinentry-mode", "loopback", "--passphrase-fd", str(read_fd),
                       "--cipher-algo", "AES256", "--s2k-mode", "3", "--s2k-digest-algo", "SHA256",
                       "--s2k-count", "65011712", "--compress-algo", "none",
                       "--armor", "--output", "-", "--symmetric"]
                result = subprocess.run(cmd, input=payload, pass_fds=(password_pipe.fileno(),),
                                        env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"},
                                        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=15)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError("Could not encrypt the wallet backup.") from None
    if (result.returncode != 0 or not result.stdout.startswith(b"-----BEGIN PGP MESSAGE-----\n")
            or not result.stdout.rstrip().endswith(b"-----END PGP MESSAGE-----")):
        raise RuntimeError("Could not encrypt the wallet backup.")
    return result.stdout


def show_recovery(root=ROOT):
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        raise RuntimeError("Open an interactive service terminal to view the recovery phrase.")

    # Write directly to the controlling terminal. CLI output may be captured by service action logs.
    with open("/dev/tty", "w", encoding="utf-8", buffering=1) as terminal:
        terminal.write("These words control your wallets. Use a private, unrecorded terminal.\n"
                       "Type SHOW to display them: ")
        terminal.flush()
        if sys.stdin.readline(8).rstrip("\r\n") != "SHOW":
            raise RuntimeError("Recovery phrase display cancelled.")

        phrase = _saved_words(root)
        height = _restore_height(root)
        terminal.write("BasicSwap master recovery phrase. Record the words in order.\n")
        for index, word in enumerate(phrase.split(), 1):
            terminal.write(f"{index:2d}. {word}\n")
        legacy = _xbt_recovery(root)
        if legacy:
            terminal.write(f"Original XBT wallet derivation index: {legacy['xbt_wallet_key_index']}\n")
        if height is None:
            terminal.write("Original Monero scan height unavailable. Use height 0 if unknown.\n")
        else:
            terminal.write(f"Saved Monero restore height: {height}\n")
