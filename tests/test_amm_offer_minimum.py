import unittest
from basicswap.ui.page_amm import offer_coin_minimums, validate_amm_config


class AmmOfferMinimumTest(unittest.TestCase):
    def errors(self, coin, amount, step):
        return validate_amm_config({"offers": [{
            "name": "test", "coin_from": coin, "coin_to": "Monero",
            "amount": amount, "amount_step": step,
        }]})

    def test_btc_boundary_by_name_and_ticker(self):
        for coin in ("BTC", "Bitcoin", "bitcoin"):
            with self.subTest(coin=coin):
                self.assertEqual(self.errors(coin, "0.00025", "0.00025"), [])
                # The increment controls rounding. The actual offer must meet the floor.
                self.assertEqual(self.errors(coin, "0.00025", "0.00024999"), [])
                self.assertTrue(self.errors(coin, "0.00025", "0"))
                self.assertTrue(self.errors(coin, "0.00024999", "0.00024999"))
                self.assertTrue(self.errors(coin, "0.00025", "0.00026"))

    def test_other_coins_use_their_own_limits(self):
        minimums = offer_coin_minimums("mainnet")
        self.assertNotEqual(minimums["eth"], minimums["btc"])
        self.assertTrue(self.errors("ETH", "0.00025", "0.00025"))
        self.assertEqual(self.errors("ETH", "1", "0.00025"), [])
        self.assertEqual(self.errors("ETH", "1", minimums["eth"]), [])
        self.assertEqual(minimums["particl blind"], minimums["part"])
