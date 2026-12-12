"""Presentation-only cost changes preserve the published prices and data."""
import json
import re
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import build


@patch.object(build, 'load_astra63', new=lambda: None)
class CostDisplayTests(unittest.TestCase):
    def test_plain_prices_preserve_the_37_unaffected_amounts(self):
        page = build.outputs()['index.html'].decode()
        rows = re.findall(r'<li class="chart-row">(.*?)</li>', page)
        prices = [(re.search(r'<code>(.*?)</code>', row)[1],
                   re.search(r'<strong>(\$[0-9]+\.[0-9]{2})</strong>', row)[1]) for row in rows]
        self.assertEqual(len(prices), 38)
        # Exact base amounts, independent of order and the intentionally changed Fable mean.
        retained = sorted((model, price) for model, price in prices if model != 'claude-fable-5-2')
        self.assertEqual(sha256(json.dumps(retained, sort_keys=True).encode()).hexdigest(),
                         '4112b650465a893b919a2e7a76ef8cb257f894ee98defc63d63cd62ea9953017')
        self.assertIn(('claude-fable-5-2', '$72.85'), prices)
        self.assertNotIn('≥', page)
        self.assertNotIn('aria-label="at least ', page)
        self.assertNotIn('≥ marks a recorded-usage subtotal; total cost is unknown.', page)
        for row, (_, price) in zip(rows, prices, strict=True):
            self.assertIn('<strong>' + price + '</strong>', row)
        self.assertIn('Est. run cost', page)
        self.assertIn('All costs are estimates, not invoices.', page)
        self.assertIn('Some estimates have incomplete recorded usage.', page)

    def test_all_source_downloads_are_byte_identical(self):
        files = build.outputs()
        hashes = {name: sha256(data).hexdigest() for name, data in files.items()
                  if name not in {'index.html', 'MODEL_AVERAGES.json', 'style.css'}}
        self.assertEqual(len(hashes), 20)
        self.assertEqual(sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
                         'f46e2e4d9a962fa8654f188c2788282d6253732f8be2db3bbffc1719438db70f')
