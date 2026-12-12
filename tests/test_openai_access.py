import copy
import json
from fractions import Fraction
from hashlib import sha256
import unittest
from unittest.mock import patch

from tools import build
from test_build import Document
from test_averages import legacy_rows


API_MODELS = frozenset(('gpt-6.2-sol', 'gpt-6.2-astra', 'gpt-6.1-sol', 'gpt-6.1-terra',
                        'gpt-6-astra', 'gpt-6-sol', 'gpt-6-luna'))


def encode_canonical(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=False).encode()).hexdigest()


@patch.object(build, 'load_astra63', new=lambda: None)
class OpenAIAccessTests(unittest.TestCase):
    def test_api_labels_and_all_provider_results_are_preserved(self):
        files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        rows = report['models']
        api = [r for r in rows if r.get('access_mode') == 'api']
        other = [r for r in rows if 'access_mode' not in r]
        self.assertEqual(len(api), 7)
        self.assertEqual({(r['model'], r['canonical_model']) for r in api},
                         {(m, m) for m in API_MODELS})
        self.assertEqual(len(other), 31)
        self.assertEqual(len(rows), 38)
        # Independent pin of every retained row object, in the original API order.
        self.assertEqual(encode_canonical(legacy_rows(rows)),
                         '82a49577cdd56ab0faa40e99c284ee744f25b2cf5aa2359a8786d3b0406e847f')
        self.assertEqual(rows, sorted(rows, key=lambda r: (-Fraction(**r['quality_rate']),
            -Fraction(**r['goal_rate']), r['model'].casefold(), r['model'])))
        # Retain the pre-access-label golden for the complete API report/provenance.
        baseline = copy.deepcopy(report)
        baseline['schema_version'] = 1
        baseline['models'] = legacy_rows(rows)
        baseline['method'] = ('Unweighted mean of one or two per-observation rates; '
                              'technical corrections replace original technical cells; exact rational arithmetic. '
                              'Fable 5.2 instead uses one whole best-quality observation of two, ordered by exact '
                              'quality rate, goal rate, then observation ID. Each OpenAI 6.2 model uses one observation. '
                              'Each additional intake model uses one observation.')
        historical = json.loads((build.ROOT/'tests/fixtures/pre_carbon_models.json').read_bytes())
        historical_fable, marker, _ = historical['cost_assumptions'].partition('November costs')
        self.assertTrue(marker)
        self.assertEqual(baseline['cost_assumptions'].count(build.FABLE_COST_SCOPE), 1)
        baseline['cost_assumptions'] = baseline['cost_assumptions'].replace(build.FABLE_COST_SCOPE, historical_fable, 1)
        for old in baseline['models']:
            if old.pop('access_mode', None) == 'api':
                old['model'] = old.pop('canonical_model')
        self.assertEqual(encode_canonical(baseline),
                         '571385cb1fcdbc1b92b496d69481a69b4c723bc96432c28c7440ac25896eb487')
        page = files['index.html'].decode()
        doc = Document(); doc.feed(page)
        self.assertEqual(doc.models, [r['model'] for r in rows])
        self.assertIn('38 models · sorted by quality', page)
        chart = page.split('<ul class="chart" role="list">', 1)[1].split('</ul>', 1)[0].split('<li class="chart-row">')
        sol_api = next(s for s in chart if '<code>gpt-6.2-sol</code>' in s)
        for text in ('97.7%', '$9.58'):
            self.assertIn(text, sol_api)

    def test_only_seven_display_strings_change_from_published_api_rows(self):
        rows = json.loads(build.outputs()['MODEL_AVERAGES.json'])['models']
        self.assertEqual(len(rows), 38)
        self.assertEqual(len({r['model'] for r in rows}), 38)
        self.assertEqual(len({r.get('canonical_model', r['model']) for r in rows}), 38)
        original = legacy_rows(rows)
        changed = []
        for row in original:
            if row.get('canonical_model') in API_MODELS:
                self.assertEqual(row['access_mode'], 'api')
                self.assertEqual(row['model'], row['canonical_model'])
                changed.append(row['canonical_model'])
                row['model'] += '-API'
        self.assertEqual(set(changed), API_MODELS)
        self.assertEqual(len(changed), 7)
        # Restore only the old labels: every other field and row position must
        # match the independent golden from the API-only publication.
        self.assertEqual(encode_canonical(original),
                         '7d41840a3f2323033a03bdc59107131e3f3933ed6829159ff5f7502b6a5a998d')
