"""Regression for the installed order book with both native and external history."""
import unittest
from unittest.mock import MagicMock

from basicswap.ui.page_offers import page_offers


class OfferChartTests(unittest.TestCase):
    def test_market_cards_use_enabled_chart_coins(self):
        handler = MagicMock()
        client = handler.server.swap_client
        client.getChartCoins.return_value = ["BTC", "BTCB2"]
        client.getFilters.return_value = {}
        client.settings = {}
        handler.checkForm.return_value = None
        handler.render_template.side_effect = lambda template, context: context
        for sent in (False, True):
            result = page_offers(handler, [], None, sent=sent)
            self.assertEqual(result["historical_chart_coins"], ["BTC", "BTCB2"])
            self.assertEqual(result["show_chart"], not sent)
