import copy
import json
import shutil
from contextlib import ExitStack
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import build
from test_build import Document


API_MODELS = frozenset(('gpt-6.2-sol', 'gpt-6.2-astra', 'gpt-6.1-sol', 'gpt-6.1-terra',
                        'gpt-6-astra', 'gpt-6-sol', 'gpt-6-luna'))
FILE = 'OPENAI_SUBSCRIPTIONS.json'
SUBS_METHOD = 'Each subscription entry uses one observation, separate from API results.'
LEGACY_SCOPE = SUBS_METHOD + ' For non-subscription entries: '


def encode(value):
    raw = json.dumps(value, ensure_ascii=False).encode()
    return raw, sha256(raw).hexdigest()


def fixture() -> dict:
    return dict(schema_version=1, route='openai-codex', access_mode='subscription',
                decision_format='codex-json-envelope', requested_reasoning='low',
                requested_service_tier='standard', case_set='same-44-cases',
                observations=[dict(model='gpt-6.2-sol', date='2026-11-27', assigned=44,
                    scored=44, goal_completed=30, reliable=22, canonical_decisions=534)])


@patch.object(build, 'load_subscription_fleet', new=lambda: None)
class OpenAIAccessTests(unittest.TestCase):
    def test_api_labels_and_separate_audited_subscription_row(self):
        files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        rows = report['models']
        api = [r for r in rows if r.get('access_mode') == 'api']
        subs = [r for r in rows if r.get('access_mode') == 'subscription']
        other = [r for r in rows if 'access_mode' not in r]
        self.assertEqual(len(api), 7)
        self.assertEqual({(r['model'], r['canonical_model']) for r in api},
                         {(m + '-API', m) for m in API_MODELS})
        self.assertEqual(len(other), 31)
        self.assertEqual(len(subs), 1)
        row = subs[0]
        self.assertEqual((row['model'], row['canonical_model'], row['observation_count']),
                         ('gpt-6.2-sol-subs', 'gpt-6.2-sol', 1))
        self.assertIsNone(row['average_full_run_estimate'])
        self.assertEqual(Fraction(**row['quality_rate']), Fraction(18, 44))
        self.assertEqual(Fraction(**row['goal_rate']), Fraction(43, 44))
        self.assertEqual(rows, sorted(rows, key=lambda r: (-Fraction(**r['quality_rate']),
            -Fraction(**r['goal_rate']), r['model'].casefold(), r['model'])))
        # Undo only the presentation change and compare the entire legacy report.
        baseline = copy.deepcopy(report)
        self.assertTrue(baseline['method'].startswith(LEGACY_SCOPE), baseline['method'])
        baseline['method'] = baseline['method'].removeprefix(LEGACY_SCOPE)
        baseline.pop('openai_subscription_provenance')
        baseline['models'] = [dict(r) for r in rows if r.get('access_mode') != 'subscription']
        for old in baseline['models']:
            if old.pop('access_mode', None) == 'api':
                old['model'] = old.pop('canonical_model')
        self.assertEqual(encode_canonical(baseline),
                         '571385cb1fcdbc1b92b496d69481a69b4c723bc96432c28c7440ac25896eb487')
        packet = json.loads(files[FILE])
        self.assertEqual(packet['observations'], [dict(model='gpt-6.2-sol', date='2026-11-28',
            assigned=44, scored=44, goal_completed=43, reliable=18, canonical_decisions=1088)])
        self.assertEqual({k:v for k,v in packet.items() if k != 'observations'},
                         {k:v for k,v in fixture().items() if k != 'observations'})
        self.assertEqual(files[FILE], (build.ROOT / 'source' / FILE).read_bytes())
        self.assertEqual(report['openai_subscription_provenance'],
                         dict(packet=FILE, sha256=sha256(files[FILE]).hexdigest()))
        page = files['index.html'].decode()
        doc = Document(); doc.feed(page)
        self.assertEqual(doc.models, [r['model'] for r in rows])
        chart = page.split('<ol class="chart">', 1)[1].split('</ol>', 1)[0].split('<li class="chart-row">')
        sol_api = next(s for s in chart if '<code>gpt-6.2-sol-API</code>' in s)
        for text in ('97.7%', '$9.58'):
            self.assertIn(text, sol_api)
        sol_subs = next(s for s in chart if '<code>gpt-6.2-sol-subs</code>' in s)
        for text in ('40.9%', '97.7%', 'Not available'):
            self.assertIn(text, sol_subs)
        self.assertNotIn('$', sol_subs)
        self.assertIn(f'href="./{FILE}"', page)
        self.assertIn('39 entries · sorted by quality', page)
        self.assertIn('not native function calling', page)
        self.assertIn('no per-run USD estimate', page)
        self.assertIn('Low reasoning and Standard service tier were requested', page)
        chart_note = page.split('<p id="chart-note">', 1)[1].split('</p>', 1)[0]
        self.assertIn(SUBS_METHOD, chart_note)
        self.assertIn('additional intake models use one observation each', chart_note)
        methodology = page.split('<summary>Methodology &amp; sources</summary>', 1)[1]
        self.assertIn(LEGACY_SCOPE + 'Fable 5.2 uses the best-quality of two runs', methodology)

    def test_subscription_methodology_without_other_optional_packets(self):
        with ExitStack() as stack:
            for name in ('selected_six', 'november', 'fable', 'carbon', 'openai62', 'five'):
                disabled = [] if name in ('openai62', 'five') else None
                stack.enter_context(patch.object(build, 'load_' + name, return_value=disabled))
            files = build.outputs()
            page = files['index.html'].decode()
            self.assertEqual(page, build.render())
            with patch.object(build, 'load_subscriptions', return_value=None):
                legacy = build.outputs()

        chart_note = page.split('<p id="chart-note">', 1)[1].split('</p>', 1)[0]
        methodology = page.split('<summary>Methodology &amp; sources</summary><p>', 1)[1].split('</p>', 1)[0]
        with self.subTest(surface='chart note'):
            self.assertNotIn('Both are average percentages across two observations.', chart_note)
            self.assertIn(SUBS_METHOD, chart_note)
        with self.subTest(surface='detailed methodology'):
            self.assertTrue(methodology.startswith(
                LEGACY_SCOPE + 'Unweighted average of two original per-observation rates'), methodology)
        report = json.loads(files['MODEL_AVERAGES.json'])
        baseline = json.loads(legacy['MODEL_AVERAGES.json'])
        with self.subTest(surface='JSON method'):
            self.assertEqual(report['method'], LEGACY_SCOPE + baseline['method'])
        rows = [r for r in report['models'] if r.get('access_mode') == 'subscription']
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row['observation_count'], 1)
        self.assertEqual(Fraction(**row['quality_rate']), Fraction(18, 44))
        self.assertEqual(Fraction(**row['goal_rate']), Fraction(43, 44))
        self.assertIsNone(row['average_full_run_estimate'])
        self.assertEqual([r for r in report['models'] if r.get('access_mode') != 'subscription'],
                         baseline['models'])
        self.assertNotIn(SUBS_METHOD, legacy['index.html'].decode())
        self.assertNotIn(SUBS_METHOD, baseline['method'])

    def test_closed_subscription_aggregate_and_exact_bytes(self):
        packet = fixture()
        raw, pin = encode(packet)
        self.assertEqual(build.parse_subscriptions(raw, pin), packet)
        for bad_pin in (None, '', 'g'*64, '0'*64):
            with self.subTest(pin=bad_pin), self.assertRaises(ValueError):
                build.parse_subscriptions(raw, bad_pin)
        with self.assertRaises(ValueError):
            build.parse_subscriptions(raw + b' ', pin)
        for key, value in [('schema_version', True), ('route', 'responses'), ('access_mode', 'api'),
                           ('requested_reasoning', 'high'), ('requested_service_tier', 'priority'),
                           ('decision_format', 'native-function-calling'), ('case_set', '54-cases'),
                           ('source_revision', 'a'*40), ('observations', []), ('observations', None)]:
            bad = dict(packet, **{key: value})
            with self.subTest(packet_key=key), self.assertRaises(ValueError):
                build.parse_subscriptions(*encode(bad))
        for key, value in [('model', 'gpt-6.2-sol-API'), ('model', 'claude-fable-5-2'),
                           ('model', []), ('date', '2026-02-29'), ('assigned', 43), ('scored', 43),
                           ('scored', 44.0), ('goal_completed', 45), ('goal_completed', -1),
                           ('reliable', 31), ('reliable', True), ('canonical_decisions', 0),
                           ('canonical_decisions', '534'), ('cost_usd', 0), ('trace', [])]:
            bad = dict(packet, observations=[dict(packet['observations'][0], **{key:value})])
            with self.subTest(row_key=key, value=value), self.assertRaises(ValueError):
                build.parse_subscriptions(*encode(bad))
        for bad in (dict(packet, observations=[dict(packet['observations'][0], model='gpt-6.2-astra')]),
                    dict(packet, observations=packet['observations'] * 2),
                    dict(packet, observations=[{'model': 'gpt-6.2-sol'}])):
            with self.assertRaises(ValueError):
                build.parse_subscriptions(*encode(bad))
        for token in (b'"schema_version": 1', b'"assigned": 44'):
            duplicate = raw.replace(token, token + b', ' + token)
            with self.assertRaises(ValueError):
                build.parse_subscriptions(duplicate, sha256(duplicate).hexdigest())

    def test_missing_unapproved_or_drifted_packet_fails_closed(self):
        raw, pin = encode(fixture())
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / 'source').mkdir()
            path = root / 'source' / FILE
            with patch.object(build, 'ROOT', root):
                with patch.object(build, 'SUBSCRIPTIONS_DIGEST', pin), self.assertRaises(ValueError):
                    build.load_subscriptions()
                with patch.object(build, 'SUBSCRIPTIONS_DIGEST', None):
                    self.assertIsNone(build.load_subscriptions())
                    path.write_bytes(raw)
                    with self.assertRaises(ValueError):
                        build.load_subscriptions()
                with patch.object(build, 'SUBSCRIPTIONS_DIGEST', pin):
                    self.assertIsNotNone(build.load_subscriptions())
                    path.write_bytes(raw + b' ')
                    with self.assertRaises(ValueError):
                        build.load_subscriptions()
        with patch.object(build, 'load_subscriptions', return_value=None):
            files = build.outputs()
        report = json.loads(files['MODEL_AVERAGES.json'])
        self.assertEqual(len(report['models']), 38)
        self.assertEqual(sum(r.get('access_mode') == 'api' for r in report['models']), 7)
        self.assertNotIn(FILE, files)
        self.assertNotIn('openai_subscription_provenance', report)

    def test_disabled_subscription_download_requires_explicit_cleanup(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('source', 'tools'):
                shutil.copytree(build.ROOT / name, root / name)
            shutil.copyfile(build.ROOT / 'LICENSE-DATA', root / 'LICENSE-DATA')
            site = root / 'site'
            source = root / 'source' / FILE
            download = site / FILE

            def run_build(*args):
                with patch('sys.argv', ['build.py', *args]):
                    build.main()

            def site_bytes():
                return {path.relative_to(site): path.read_bytes() for path in site.rglob('*') if path.is_file()}

            with patch.object(build, 'ROOT', root):
                run_build()
                run_build('--check')
                self.assertEqual(download.read_bytes(), source.read_bytes())
                original = site_bytes()
                source.unlink()
                with patch.object(build, 'SUBSCRIPTIONS_DIGEST', None):
                    with self.assertRaisesRegex(SystemExit, 'Generated site differs'):
                        run_build('--check')
                    self.assertEqual(site_bytes(), original)
                    with self.assertRaisesRegex(SystemExit, r'Remove site/OPENAI_SUBSCRIPTIONS\.json'):
                        run_build()
                    self.assertEqual(site_bytes(), original)

                    download.unlink()
                    run_build()
                    run_build('--check')
                    self.assertFalse(download.exists())
                    self.assertNotIn(f'href="./{FILE}"', (site / 'index.html').read_text(encoding='utf-8'))
                    report = json.loads((site / 'MODEL_AVERAGES.json').read_bytes())
                    self.assertNotIn('openai_subscription_provenance', report)
                    self.assertFalse(any(row.get('access_mode') == 'subscription' for row in report['models']))


def encode_canonical(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':'),
                             ensure_ascii=False).encode()).hexdigest()
