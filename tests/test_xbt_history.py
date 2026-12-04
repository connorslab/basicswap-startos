"""Offline contract tests. Run with the packaged Basicswap Python interpreter."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from basicswap.chainparams import Coins
from basicswap.js_server import js_coinhistory
from basicswap.util.xbt_history import XbtPriceHistory


NOW = 1_800_000_000
HOUR = 3_600_000


def series(rows):
    return json.dumps({"m": "price", "unit": "usd", "points": rows})


class XbtHistoryTest(unittest.TestCase):
    def test_window_and_cache(self):
        last = NOW * 1000 - 5000
        prices = [[last - 25 * HOUR, 2], [last - HOUR, 3], [last, 4],
                  [last - HOUR, 3.5], [last - 3500, False], [last - 2100, -5]]
        fetch = Mock(return_value=series(prices))
        cache = XbtPriceHistory(fetch)
        expected = [(last - HOUR, 3.5), (last, 4)]
        with patch("basicswap.util.xbt_history.time.time", return_value=NOW):
            self.assertEqual(cache.get(1), expected)
            self.assertEqual(cache.get(1), expected)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args.args[0], "https://xbt.live/api/series?m=price&p=24h")
        fetch.side_effect = TimeoutError("test feed unavailable")
        with patch("basicswap.util.xbt_history.time.time", return_value=NOW + 301):
            self.assertEqual(cache.get(1), expected)
            self.assertEqual(cache.get(1), expected)
        self.assertEqual(fetch.call_count, 2)
        with patch("basicswap.util.xbt_history.time.time", return_value=NOW + 3601):
            self.assertEqual(cache.get(1), [])

    def test_sparse_or_malformed_feed(self):
        last = NOW * 1000 - 2000
        with patch("basicswap.util.xbt_history.time.time", return_value=NOW):
            for payload in (series([[last, 8]]), "[]", '{"m":"price","unit":"btc","points":[]}'):
                with self.subTest(payload=payload):
                    self.assertEqual(XbtPriceHistory(Mock(return_value=payload)).get(1), [])

    def test_asset_isolation(self):
        btc = [[NOW * 1000 - HOUR, 60001], [NOW * 1000, 60022]]
        xbt = [[NOW * 1000 - HOUR, 98], [NOW * 1000, 103]]
        legacy = Mock(return_value={Coins.BTC: btc})
        feed = Mock()
        feed.get.return_value = xbt
        client = SimpleNamespace(lookupHistoricalData=legacy, xbt_price_history=feed)
        handler = SimpleNamespace(server=SimpleNamespace(swap_client=client))

        def history(coins):
            return json.loads(js_coinhistory(handler, [], json.dumps({"coins": coins}).encode(), True))

        self.assertEqual(history("BTC")["data"], {"BTC": btc})
        feed.get.assert_not_called()
        self.assertEqual(history("BTC,XBT")["data"], {"BTC": btc, "XBT": xbt})
        self.assertEqual(legacy.call_args.args[0], [Coins.BTC])
        legacy.reset_mock()
        self.assertEqual(history("XBT")["source"], "xbt.live")
        legacy.assert_not_called()


if __name__ == "__main__":
    unittest.main()
