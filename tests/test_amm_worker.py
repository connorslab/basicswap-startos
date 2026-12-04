"""Run inside the packaged image with --network none. The only API is a read-only local stub."""
import base64
import concurrent.futures
import json
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from basicswap.ui import page_amm as amm


class WorkerTest(unittest.TestCase):
    def test_worker_lifecycle(self):
        with tempfile.TemporaryDirectory() as data_dir:
            client = SimpleNamespace(data_dir=data_dir, debug=False, log=MagicMock(),
                                     settings={}, _amm_api_token=None)
            authenticated = threading.Event()
            requests = []
            unexpected = []

            class Handler(BaseHTTPRequestHandler):
                def do_GET(self):
                    requests.append(self.path)
                    if self.path != "/json/coins":
                        unexpected.append(self.path)
                        self.send_error(403)
                        return
                    token = client._amm_api_token
                    basic = base64.b64encode(("amm:" + (token or "")).encode()).decode()
                    if not token or self.headers.get("Authorization") != "Basic " + basic:
                        self.send_error(401)
                        return
                    self.send_response(200)
                    self.end_headers()
                    self.wfile.write(b'[]')
                    authenticated.set()

                def do_POST(self):
                    unexpected.append(self.path)
                    self.send_error(403)

                def log_message(self, *_):
                    pass

            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                port = server.server_port
                client.settings["htmlport"] = port
                threading.Thread(target=server.serve_forever, daemon=True).start()
                self.addCleanup(server.shutdown)
                self.addCleanup(amm.stop_amm_process, client)

                # Another local Python task mentions the worker, but does not execute it.
                decoy = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(45)",
                                          str(amm.AMM_SCRIPT)])
                self.addCleanup(lambda: (decoy.terminate(), decoy.wait(timeout=5)))
                self.assertNotIn(decoy.pid, amm.check_existing_amm_processes())
                self.assertTrue(amm.AMM_SCRIPT.is_file())
                self.assertTrue((amm.AMM_SCRIPT.parent / "template_createoffers.json").is_file())

                def start():
                    return amm.start_amm_process(client, "127.0.0.1", port)

                self.assertFalse(amm.start_amm_process(client, "other.invalid", port)[0])
                self.assertIsNone(client._amm_api_token)
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as threads:
                    results = list(threads.map(lambda _: start(), range(2)))
                self.assertEqual(sorted(r[0] for r in results), [False, True])
                self.assertTrue(authenticated.wait(10))
                worker = amm.amm_process
                self.assertEqual(amm.get_amm_status(), "running")
                self.assertEqual(amm.check_existing_amm_processes(), [worker.pid])
                cfg_path = Path(amm.get_amm_config_path(client))
                cfg = json.loads(cfg_path.read_text())
                self.assertEqual((cfg["offers"], cfg["bids"]), ([], []))
                first = client._amm_api_token
                cmdline = Path(f"/proc/{worker.pid}/cmdline").read_bytes()
                self.assertNotIn(first.encode(), cmdline)

                # Restart recovery can find an actual orphan without its Popen handle.
                amm.amm_process = None
                authenticated.clear()
                ok, message = amm.start_amm_process_force(client, "127.0.0.1", port)
                self.assertTrue(ok, message)
                self.assertTrue(authenticated.wait(10))
                worker.wait(timeout=5)
                second = client._amm_api_token
                self.assertNotEqual(first, second)
                self.assertEqual(amm.check_existing_amm_processes(), [amm.amm_process.pid])
                self.assertIsNone(decoy.poll())
                logs = str(client.log.method_calls) + str(amm.get_amm_logs()) + cfg_path.read_text()
                for secret in (first, second):
                    self.assertNotIn(secret, logs)
                    encoded = base64.b64encode(("amm:" + secret).encode()).decode()
                    self.assertNotIn(encoded, logs)
                self.assertTrue(amm.stop_amm_process(client)[0])
                self.assertEqual(amm.check_existing_amm_processes(), [])
                self.assertEqual(amm.get_amm_status(), "stopped")
                self.assertIsNone(client._amm_api_token)
                self.assertEqual(unexpected, [])
                self.assertGreaterEqual(requests.count("/json/coins"), 4)
                with patch.object(amm.subprocess, "Popen", side_effect=OSError("simulated spawn failure")):
                    self.assertFalse(start()[0])
                self.assertIsNone(client._amm_api_token)


if __name__ == "__main__":
    unittest.main()
