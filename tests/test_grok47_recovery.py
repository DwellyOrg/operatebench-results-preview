"""The selected-six Grok observation gains only verified technical replacements."""
import json
from fractions import Fraction
from hashlib import sha256
from html import unescape
import os
import re
import unittest
from unittest.mock import patch

from tools import build

FILE = 'GROK_4_7_RECOVERY_20261213.json'
MODEL = 'grok-4.7'


class Grok47RecoveryTests(unittest.TestCase):
    def test_active_build_updates_only_the_existing_observation(self):
        active = build.outputs()
        report = json.loads(active['MODEL_AVERAGES.json'])
        models = {r['model']: r for r in report['models']}
        self.assertEqual(len(models), 39 + len(build.load_december()))
        row = models.pop(MODEL)
        self.assertEqual((Fraction(**row['quality_rate']), Fraction(**row['goal_rate'])),
                         (Fraction(12, 43), Fraction(39, 43)))
        self.assertEqual(row['observation_count'], 1)
        self.assertIsNone(row['average_full_run_estimate'])
        self.assertEqual(row['latest_recovery_cost'], {
            'scope': 'latest_technical_recovery', 'currency': 'USD',
            'reported_subtotal_usd': '11.129104', 'unpriced_requests': 1,
        })
        chart_row = next(x for x in re.findall(r'<li class="chart-row">.*?</li>',
                                              active['index.html'].decode())
                         if '<code>grok-4.7</code>' in x)
        cost_cell = chart_row.split('<span class="chart-stat chart-cost">', 1)[1]
        self.assertEqual(cost_cell, '<strong>$11.12</strong></span></li>')
        self.assertNotIn('Est. run cost', chart_row)
        html = active['index.html'].decode()
        chart_header = html.split('<div class="chart-header"', 1)[1].split('</div>', 1)[0]
        self.assertTrue(chart_header.endswith('<span>Cost</span>'))
        chart_note = html.split('<p id="chart-note">', 1)[1].split('</p>', 1)[0]
        self.assertIn('excludes one unpriced request', chart_note)
        self.assertIn('not a full-run estimate', chart_note)
        self.assertEqual(row['effective_coverage'], dict(assigned=44, scored=43, excluded=1, aborted=0))
        self.assertIn(b'43 of 44 cases scored', active['index.html'])
        self.assertIn(b'href="./' + FILE.encode() + b'"', active['index.html'])
        self.assertEqual(active[FILE], (build.ROOT / 'source' / FILE).read_bytes())
        self.assertEqual(sha256(active[FILE]).hexdigest(), report['grok47_recovery_provenance']['sha256'])
        with patch.object(build, 'load_grok47_recovery', return_value=None):
            historical = build.outputs()
        before = json.loads(historical['MODEL_AVERAGES.json'])
        self.assertEqual(models, {r['model']:r for r in before['models'] if r['model'] != MODEL})
        self.assertNotIn(FILE, historical)
        for name in set(historical) - {'index.html', 'MODEL_AVERAGES.json'}:
            self.assertEqual(historical[name], active[name], name)

    def test_resealed_malformed_counts_are_rejected(self):
        raw = (build.ROOT / 'source' / FILE).read_bytes()
        parsed = json.loads(raw)
        self.assertEqual(build.parse_grok47_recovery(raw, sha256(raw).hexdigest()), parsed)
        for mutation in ({'scored': True}, {'scored': 7}, {'goal_completed': 7}, {'reliable': 4}):
            value = json.loads(raw)
            value['latest_recovery'].update(mutation)
            changed = json.dumps(value).encode()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                build.parse_grok47_recovery(changed, sha256(changed).hexdigest())

    def test_resealed_packet_for_a_different_baseline_is_rejected(self):
        raw = (build.ROOT / 'source' / FILE).read_bytes()
        value = json.loads(raw)
        value['baseline_sha256'] = '0' * 64
        changed = json.dumps(value).encode()
        with self.assertRaises(ValueError):
            build.parse_grok47_recovery(changed, sha256(changed).hexdigest())

    def test_build_with_optional_open_flags_unavailable(self):
        with patch.dict(os.__dict__):
            for flag in ('O_NONBLOCK', 'O_NOFOLLOW'):
                os.__dict__.pop(flag, None)
            self.assertIn(FILE, build.outputs())

    def test_active_cost_scope_separates_historical_grok(self):
        active = build.outputs()
        html = active['index.html'].decode()
        note = unescape(html.split('<p id="cost-note">', 1)[1].split('</p>', 1)[0])
        self.assertEqual(note, json.loads(active['MODEL_AVERAGES.json'])['cost_assumptions'])
        self.assertIn('five displayed October-cohort estimates', note)
        self.assertNotIn('mistral-large-4, grok-4.7, GLM-5.3', note)
        self.assertIn('historical October cost aggregates and assumptions</a>', html)

    def test_resealed_recovery_cost_must_remain_partial_and_scoped(self):
        raw = (build.ROOT / 'source' / FILE).read_bytes()
        for mutation in ({'unpriced_requests': False}, {'unpriced_requests': 0},
                         {'scope': 'full_run'}, {'reported_subtotal_usd': 'NaN'}):
            value = json.loads(raw)
            value['latest_recovery_cost'].update(mutation)
            changed = json.dumps(value).encode()
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                build.parse_grok47_recovery(changed, sha256(changed).hexdigest())
