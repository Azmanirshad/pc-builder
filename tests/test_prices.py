import csv
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from pcbuilder import prices

INDEX = {("gpu", "ABC123"): "p1", ("cpu", "5012345678900"): "p2"}


def offer(price, day, store="Shop A", source="Awin"):
    return dict(part_id="p1", category="gpu", country="GB", store=store, price=price, currency="GBP", url="",
                source=source, checked_on=day)


class Prices(unittest.TestCase):
    def test_new_price_replaces_old_and_stale_ones_go(self):
        kept = prices.merge([offer(100, "2026-12-01"), offer(90, "2026-10-01", "Shop B")], [offer(80, "2026-12-10")])
        self.assertEqual([(o["store"], o["price"]) for o in kept], [("Shop A", 80)])

    def test_awin_feed(self):
        raw = (b"merchant_name,ean,mpn,search_price,currency,in_stock,aw_deep_link\n"
               b"Shop A,,ABC-123,499.99,GBP,1,https://example.com/a\n"
               b"Shop A,05012345678900,,199.00,GBP,1,https://example.com/b\n"
               b"Shop A,,ABC-123,1.00,GBP,0,https://example.com/out-of-stock\n"
               b"Shop A,,UNKNOWN,50.00,GBP,1,https://example.com/c\n")
        found = list(prices.from_awin(raw, INDEX, "2026-12-18"))
        self.assertEqual([(o["part_id"], o["price"], o["country"]) for o in found], [("p1", 499.99, "GB"), ("p2", 199.0, "GB")])

    def test_failed_update_keeps_old_prices(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            with open(data / "offers.csv", "w", newline="") as f:
                w = csv.DictWriter(f, prices.FIELDS)
                w.writeheader()
                w.writerow(offer(100, "2026-12-01"))
            before = (data / "offers.csv").read_text()
            secret = {"AWIN_FEED_URLS": "https://example.com/apikey/SECRET"}
            with mock.patch.object(prices, "part_index", return_value=INDEX), mock.patch.dict("os.environ", secret), \
                    mock.patch.object(prices, "fetch", side_effect=OSError("SECRET")):
                log = prices.update(data)
            self.assertEqual((data / "offers.csv").read_text(), before)
            self.assertNotIn("SECRET", " ".join(log))


if __name__ == "__main__":
    unittest.main()
