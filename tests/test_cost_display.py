"""Presentation-only cost changes preserve the published prices and data."""
import json
import re
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import build


@patch.object(build, 'load_astra63', new=lambda: None)
@patch.object(build, 'load_december', new=lambda: [])
@patch.object(build, 'load_grok47_recovery', new=lambda _baseline: None)
class CostDisplayTests(unittest.TestCase):
    def test_plain_prices_preserve_all_38_published_amounts(self):
        page = build.outputs()['index.html'].decode()
        rows = re.findall(r'<li class="chart-row">(.*?)</li>', page)
        prices = [(re.search(r'<code>(.*?)</code>', row)[1],
                   re.findall(r'\$[0-9]+\.[0-9]{2}', row)[-1]) for row in rows]
        self.assertEqual(len(prices), 38)
        # Frozen from the published baseline, independently of the cost renderer.
        self.assertEqual(sha256(json.dumps(prices).encode()).hexdigest(),
                         '3cc963077718120178979d4e4ff0c0287373b14d861cbd175f139fd162779743')
        self.assertNotIn('≥', page)
        self.assertNotIn('aria-label="at least ', page)
        self.assertNotIn('≥ marks a recorded-usage subtotal; total cost is unknown.', page)
        for row, (_, price) in zip(rows, prices, strict=True):
            self.assertIn('<strong>' + price + '</strong>', row)
        self.assertIn('Est. run cost', page)
        self.assertIn('All costs are estimates, not invoices.', page)
        self.assertIn('Some estimates have incomplete recorded usage.', page)

    def test_all_other_downloads_and_uncertainty_metadata_are_byte_identical(self):
        files = build.outputs()
        # Pins include full cost ranges, usage flags, grades and provenance.
        self.assertEqual(sha256(files['MODEL_AVERAGES.json']).hexdigest(),
                         '5d96683928028fd97783ca3982ed0bb84f2dda436e85f24726e1539414aca9e4')
        hashes = {name: sha256(data).hexdigest() for name, data in files.items()
                  if name != 'index.html'}
        self.assertEqual(sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest(),
                         'eddb4a1784c4bb216f5315af73191f5ad38e423da183b9d058aaa289564845cc')
