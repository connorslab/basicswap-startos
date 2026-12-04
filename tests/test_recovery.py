"""Exercise disposable recovery records, a real TTY, and independent GnuPG decryption."""
import errno
import json
import os
import pty
import secrets
import select
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from basicswap.contrib.mnemonic import Mnemonic
from recovery import encrypted_backup, show_recovery
from setup_wallets import atomic_file


class RecoveryTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.words = Mnemonic("english").generate(256)
        self.password = secrets.token_urlsafe(32)
        for name, value in (("recovery-phrase", self.words), ("initialized", "1"),
                            ("wallet-password", self.password), ("web-password", secrets.token_urlsafe(24)),
                            ("xmr-restore-height", "3100000")):
            atomic_file(self.root / name, value + "\n")

    def decrypt(self, ciphertext, password):
        # Independent GnuPG invocation with a different keyring per decryption.
        with tempfile.TemporaryDirectory() as home:
            backup = Path(home, "backup.asc")
            backup.write_bytes(ciphertext)
            return subprocess.run(["/usr/bin/gpg", "--homedir", home, "--no-options", "--batch",
                                   "--no-autostart", "--no-symkey-cache", "--pinentry-mode", "loopback",
                                   "--passphrase-fd", "0", "--decrypt", str(backup)],
                                  input=(password + "\n").encode(), capture_output=True, timeout=15)

    def test_encrypted_backup(self):
        before = {f.name: f.read_bytes() for f in self.root.iterdir()}
        ciphertext = encrypted_backup(self.root)
        self.assertTrue(ciphertext.startswith(b"-----BEGIN PGP MESSAGE-----"))
        self.assertFalse(self.words.encode() in ciphertext or self.password.encode() in ciphertext)
        self.assertFalse(encrypted_backup(self.root) == ciphertext)
        wrong = self.decrypt(ciphertext, (self.root / "web-password").read_text().strip())
        self.assertNotEqual(wrong.returncode, 0)
        self.assertFalse(bool(wrong.stdout))
        correct = self.decrypt(ciphertext, self.password)
        self.assertEqual(correct.returncode, 0)
        self.assertTrue(json.loads(correct.stdout) == {"format": "basicswap-wallet-recovery",
                        "version": 1, "master_mnemonic": self.words, "monero_restore_height": 3100000})
        self.assertTrue(before == {f.name: f.read_bytes() for f in self.root.iterdir()})

    def test_optional_scan_height(self):
        height = self.root / "xmr-restore-height"
        for value in (None, "unknown"):
            if value is None:
                height.unlink()
            else:
                atomic_file(height, value)
            result = self.decrypt(encrypted_backup(self.root), self.password)
            self.assertEqual(result.returncode, 0)
            self.assertIsNone(json.loads(result.stdout)["monero_restore_height"])

    def test_invalid_records(self):
        seed = self.root / "recovery-phrase"
        seed.unlink()
        with self.assertRaisesRegex(RuntimeError, "valid private recovery phrase"):
            encrypted_backup(self.root)
        seed.symlink_to(self.root / "web-password")
        with self.assertRaisesRegex(RuntimeError, "valid private recovery phrase"):
            encrypted_backup(self.root)
        seed.unlink()
        os.mkfifo(seed, mode=0o600)
        with self.assertRaisesRegex(RuntimeError, "valid private recovery phrase"):
            encrypted_backup(self.root)
        seed.unlink()
        for value in ("abandon " * 23 + "abandon", self.words + "\x1b[2J"):
            atomic_file(seed, value)
            with self.assertRaisesRegex(RuntimeError, "valid private recovery phrase"):
                encrypted_backup(self.root)
        atomic_file(seed, self.words)
        seed.chmod(0o644)
        with self.assertRaisesRegex(RuntimeError, "valid private recovery phrase"):
            encrypted_backup(self.root)

    def test_rejects_incomplete_setup_and_weak_or_shared_passwords(self):
        for value in ("short", "A" * 43):
            atomic_file(self.root / "wallet-password", value)
            with self.assertRaisesRegex(RuntimeError, "package-generated wallet password"):
                encrypted_backup(self.root)
        atomic_file(self.root / "wallet-password", self.password)
        atomic_file(self.root / "web-password", self.password)
        with self.assertRaisesRegex(RuntimeError, "package-generated wallet password"):
            encrypted_backup(self.root)
        (self.root / "initialized").unlink()
        with self.assertRaisesRegex(RuntimeError, "initialization"):
            encrypted_backup(self.root)

    def test_encryption_failure_returns_no_plaintext(self):
        for failure in (FileNotFoundError(), subprocess.TimeoutExpired("gpg", 15)):
            with patch("recovery.subprocess.run", side_effect=failure):
                with self.assertRaisesRegex(RuntimeError, "^Could not encrypt the wallet backup"):
                    encrypted_backup(self.root)

    def test_redirection_will_not_display_phrase(self):
        for stdin_tty, stdout_tty in ((False, True), (True, False), (False, False)):
            with patch("sys.stdin.isatty", return_value=stdin_tty), patch("sys.stdout.isatty", return_value=stdout_tty):
                with self.assertRaisesRegex(RuntimeError, "interactive service terminal"):
                    show_recovery(self.root)

    def terminal(self, confirm):
        pid, fd = pty.fork()
        if not pid:
            try:
                show_recovery(self.root)
            except Exception:
                os._exit(1)
            os._exit(0)
        output = bytearray()
        try:
            os.write(fd, confirm + b"\n")
            while select.select([fd], [], [], 3)[0]:
                try:
                    chunk = os.read(fd, 4096)
                except OSError as error:
                    if error.errno != errno.EIO:
                        raise
                    break
                if not chunk:
                    break
                output.extend(chunk)
        finally:
            os.close(fd)
        _, status = os.waitpid(pid, 0)
        return os.waitstatus_to_exitcode(status), output.decode()

    def test_numbered_recovery_requires_confirmation_in_terminal(self):
        code, text = self.terminal(b"NO")
        self.assertNotEqual(code, 0)
        self.assertFalse(" 1. " in text)
        code, text = self.terminal(b"SHOW")
        self.assertEqual(code, 0)
        rows = [row.strip().split(". ", 1) for row in text.splitlines() if ". " in row and row.strip()[0].isdigit()]
        self.assertTrue(rows == [[str(i), word] for i, word in enumerate(self.words.split(), 1)])
        self.assertIn("Monero restore height: 3100000", text)
        self.assertFalse(self.password in text)


if __name__ == "__main__":
    unittest.main()
