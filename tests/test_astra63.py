"""Astra 6.3 packet validation and public rendering regressions."""
import json
import os
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import build
from test_build import Document

MODEL = 'gpt-6.3-astra'
FILE = 'GPT_6_3_ASTRA.json'
REV = sha256(b'synthetic mechanics source').hexdigest()[:40]


def fixture():
    return dict(schema_version=1, model=MODEL, provider='openai', access_mode='api',
        endpoint='responses', reasoning_requested='low', service_tier_requested='default',
        case_set='same-44-cases', public_base_revision=REV,
        source_variant='provider-adapter-overlay-on-public-base', date='2000-01-01',
        observations=[dict(id='observation-1', assigned=44, scored=44, excluded=0,
            aborted=0, goal_completed=28, reliable=17)], cost=None)


def encode(value):
    return (json.dumps(value) + '\n').encode()


def digest(raw):
    return sha256(raw).hexdigest()


class Astra63Tests(unittest.TestCase):
    @unittest.skipUnless(hasattr(os, 'O_NOFOLLOW') and hasattr(os, 'O_NONBLOCK'),
                         'descriptor open flags unavailable')
    def test_packet_read_opens_with_nofollow_and_nonblock(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/FILE
            raw = encode(fixture())
            path.write_bytes(raw)
            with patch.object(os, 'open', wraps=os.open) as opening:
                self.assertEqual(build.read_astra63(path, digest(raw))[1], raw)
            opening.assert_called_once()
            flags = opening.call_args.args[1]
            self.assertTrue(flags & os.O_NOFOLLOW)
            self.assertTrue(flags & os.O_NONBLOCK)
            if hasattr(os, 'mkfifo'):
                path.unlink()
                os.mkfifo(path)
                with self.assertRaisesRegex(ValueError, 'regular file'):
                    build.read_astra63(path, digest(raw))

    def test_closed_approved_packet(self):
        value = fixture()
        raw = encode(value)
        self.assertEqual(value, build.parse_astra63(raw, digest(raw)))
        for pin in (None, '', digest(raw + b' '), True):
            with self.subTest(pin=pin), self.assertRaises(ValueError):
                build.parse_astra63(raw, pin)
        for bad in (raw.replace(b'"scored": 44', b'"scored": 44, "scored": 44'),
                    raw + b' ' * 4096, b'{"hidden": NaN}', b'null', b'\xff'):
            with self.assertRaises(ValueError):
                build.parse_astra63(bad, digest(bad))
        for change in (dict(schema_version=True), dict(model='gpt-6.2-astra'),
                       dict(provider='river'), dict(access_mode='subscription'),
                       dict(endpoint='chat-completions'), dict(reasoning_requested='high'),
                       dict(service_tier_requested='priority'), dict(case_set='other44'),
                       dict(public_base_revision='/private/revision'),
                       dict(source_variant='exact-public-execution'), dict(source_revision=REV),
                       dict(date='2000-02-30'),
                       dict(date='2000-01-01\n'), dict(run_path='private'),
                       dict(observations=[]), dict(observations=value['observations'] * 2)):
            bad = encode(dict(value, **change))
            with self.subTest(change=change), self.assertRaises(ValueError):
                build.parse_astra63(bad, digest(bad))
        for change in (dict(scored=43, excluded=1), dict(scored=0, aborted=44),
                       dict(assigned=44.0), dict(excluded=False), dict(aborted=1),
                       dict(reliable=True), dict(reliable=29), dict(goal_completed=45),
                       dict(goal_completed=-1), dict(id='another'), dict(trace='private')):
            bad = encode(dict(value, observations=[dict(value['observations'][0], **change)]))
            with self.subTest(change=change), self.assertRaises(ValueError):
                build.parse_astra63(bad, digest(bad))

    def test_cost_requires_complete_verified_estimate_or_null(self):
        cost = dict(basis='complete_reported_usage_at_applicable_tariff', currency='USD',
                    scope='all_run_attempts', estimated_usd='12.345')
        raw = encode(dict(fixture(), cost=cost))
        self.assertEqual(build.parse_astra63(raw, digest(raw))['cost'], cost)
        for change in (dict(estimated_usd=12.345), dict(estimated_usd='0'),
                       dict(estimated_usd='12.30'), dict(estimated_usd='1e2'),
                       dict(estimated_usd='9'*30), dict(currency='EUR'),
                       dict(scope='scored_attempts_only'), dict(basis='invoice'),
                       dict(incomplete_usage=True), dict(notes='raw details')):
            bad = encode(dict(fixture(), cost=dict(cost, **change)))
            with self.subTest(change=change), self.assertRaises(ValueError):
                build.parse_astra63(bad, digest(bad))

    def assert_additive(self, old, new, raw):
        prior = json.loads(old['MODEL_AVERAGES.json'])
        added = json.loads(new['MODEL_AVERAGES.json'])
        row = next(r for r in added['models'] if r['model'] == MODEL)
        self.assertEqual([r for r in added['models'] if r['model'] != MODEL], prior['models'])
        self.assertEqual(set(new), set(old) | {FILE})
        for name in set(old) - {'index.html', 'MODEL_AVERAGES.json'}:
            self.assertEqual(new[name], old[name], name)
        self.assertEqual(new[FILE], raw)
        value = json.loads(raw)
        obs = value['observations'][0]
        self.assertEqual(Fraction(**row['quality_rate']), Fraction(obs['reliable'], 44))
        self.assertEqual(Fraction(**row['goal_rate']), Fraction(obs['goal_completed'], 44))
        self.assertEqual((row['canonical_model'], row['access_mode'], row['observation_count']), (MODEL, 'api', 1))
        self.assertEqual(added['astra63_provenance']['sha256'], digest(raw))
        self.assertEqual(added['astra63_provenance']['packet'], FILE)
        source_url = 'https://github.com/DwellyOrg/OperateBench/tree/' + value['public_base_revision']
        provenance = added['astra63_provenance']
        self.assertEqual(provenance['public_base_url'], source_url)
        self.assertEqual(provenance['source_variant'], 'provider-adapter-overlay-on-public-base')
        self.assertNotIn('source_url', provenance)
        for key in prior.keys() - {'models', 'method', 'cost_assumptions'}:
            self.assertEqual(added[key], prior[key], key)
        rows = sorted(added['models'], key=lambda r: (-Fraction(**r['quality_rate']),
            -Fraction(**r['goal_rate']), r['model'].casefold(), r['model']))
        self.assertEqual(rows, added['models'])
        page = new['index.html'].decode()
        doc = Document(); doc.feed(page)
        self.assertEqual(doc.models, [r['model'] for r in rows])
        self.assertIn(f'{len(rows)} models · sorted by quality', page)
        self.assertIn(f'<strong>{len(rows)}</strong><span>models observed', page)
        self.assertIn(f'href="./{FILE}"', page)
        self.assertIn(f'href="{source_url}"', page)
        self.assertIn('public base revision for gpt-6.3-astra', page)
        self.assertIn('separate provider adapter overlay', page)
        self.assertNotIn('evaluated source revision for gpt-6.3-astra', page)
        self.assertIn(f'<code>{MODEL}</code><details class="chart-coverage"><summary>1 observation</summary>', page)
        html_row = next(x for x in page.split('<li class="chart-row">') if f'<code>{MODEL}</code>' in x)
        if value['cost'] is None:
            self.assertIsNone(row['average_full_run_estimate'])
            self.assertIn('<strong>Unavailable</strong>', html_row)
            self.assertNotIn('$', html_row.split('</li>', 1)[0])
            self.assertNotIn('href="https://developers.openai.com/api/docs/models/gpt-6.3-astra"', page)
        else:
            self.assertEqual(row['average_full_run_estimate']['mean_cost_high_usd'], value['cost']['estimated_usd'])
            self.assertFalse(row['average_full_run_estimate']['incomplete_usage'])

    def test_disposable_activation_drift_and_withdrawal(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for name in ('source', 'tools'):
                shutil.copytree(build.ROOT/name, root/name)
            shutil.copyfile(build.ROOT/'LICENSE-DATA', root/'LICENSE-DATA')
            path = root/'source'/FILE
            path.unlink(missing_ok=True)
            raw = encode(fixture())

            def run(*args):
                with patch.object(sys, 'argv', ['build.py', *args]):
                    build.main()

            def site_bytes():
                return {p.name: p.read_bytes() for p in (root/'site').iterdir()}

            with patch.object(build, 'ROOT', root), patch.object(build, 'ASTRA63_DIGEST', None):
                old = build.outputs()
                self.assertNotIn(FILE, old)
                self.assertNotIn(MODEL.encode(), old['index.html'])
                with patch.object(build, 'ASTRA63_DIGEST', digest(raw)), self.assertRaises(ValueError):
                    build.outputs()
                path.write_bytes(raw)
                with self.assertRaises(ValueError):
                    build.outputs()
                with patch.object(build, 'ASTRA63_DIGEST', digest(raw + b' ')), self.assertRaises(ValueError):
                    build.outputs()
                with patch.object(build, 'ASTRA63_DIGEST', digest(raw)):
                    active = build.outputs()
                    self.assert_additive(old, active, raw)
                    run()
                    run('--check')
                    self.assertEqual(site_bytes(), active)
                    path.write_bytes(raw + b' ')
                    with self.assertRaises(ValueError):
                        run()
                    self.assertEqual(site_bytes(), active)
                complete = encode(dict(fixture(), cost=dict(basis='complete_reported_usage_at_applicable_tariff',
                    currency='USD', scope='all_run_attempts', estimated_usd='12.345')))
                path.write_bytes(complete)
                with patch.object(build, 'ASTRA63_DIGEST', digest(complete)):
                    priced = build.outputs()
                    self.assert_additive(old, priced, complete)
                    html_row = priced['index.html'].split(b'<code>' + MODEL.encode() + b'</code>', 1)[1].split(b'</li>', 1)[0]
                    self.assertIn(b'<strong>$12.35</strong>', html_row)
                path.unlink()
                path.symlink_to(root/'missing')
                with self.assertRaises(ValueError):
                    build.outputs()
                path.unlink()
                with self.assertRaisesRegex(SystemExit, 'Remove unexpected generated files'):
                    run()
                self.assertEqual(site_bytes(), active)
                (root/'site'/FILE).unlink()
                run()
                self.assertEqual(site_bytes(), old)

    def test_actual_config_preserves_predecessor_and_checks_new_export(self):
        actual = build.outputs()
        with patch.object(build, 'load_astra63', return_value=None):
            old = build.outputs()
        if build.ASTRA63_DIGEST is None:
            self.assertEqual(actual, old)
            self.assertNotIn(FILE, actual)
        else:
            self.assert_additive(old, actual, actual[FILE])

    def test_published_cost_is_one_complete_short_context_estimate(self):
        outputs = build.outputs()
        if build.ASTRA63_DIGEST is None:
            self.assertNotIn(FILE, outputs)
            report = json.loads(outputs['MODEL_AVERAGES.json'])
            self.assertFalse(any(r['model'] == MODEL for r in report['models']))
            self.assertNotIn(f'<code>{MODEL}</code>', outputs['index.html'].decode())
            return
        packet = json.loads(outputs[FILE])
        basis = 'complete_reported_usage_at_applicable_tariff'
        self.assertEqual(packet['cost'], dict(basis=basis, currency='USD',
            scope='all_run_attempts', estimated_usd='35.48'))
        report = json.loads(outputs['MODEL_AVERAGES.json'])
        row = next(r for r in report['models'] if r['model'] == MODEL)
        self.assertEqual(row['average_full_run_estimate'], dict(model=MODEL,
            pricing_basis=basis, incomplete_usage=False,
            mean_cost_low_usd='35.48', mean_cost_high_usd='35.48'))
        self.assertEqual(row['cost_summary']['status'], 'complete')
        self.assertEqual(row['cost_summary']['estimate_scope'], 'complete_reported_usage')

        page = outputs['index.html'].decode()
        html_row = page.split(f'<code>{MODEL}</code>', 1)[1].split('</li>', 1)[0]
        self.assertIn('<strong>$35.48</strong><span class="cost-status">Complete</span>', html_row)
        self.assertNotIn('Unavailable', html_row)
        note, boundary, _ = report['cost_assumptions'].partition('Additional fees are unknown; this is not an invoice. ')
        self.assertTrue(note.startswith(f'{MODEL}: '))
        self.assertTrue(boundary)
        for text in ('pre-tax USD estimate', 'complete reported usage',
                     'OpenAI Standard short-context token rates', 'TTL-based cache writes',
                     'all run attempts', 'excluding separate diagnostics'):
            with self.subTest(text=text):
                self.assertIn(text, note)
        self.assertIn('<p id="cost-note">' + note + boundary, page)
        self.assertIn('href="https://developers.openai.com/api/docs/models/gpt-6.3-astra"', page)

    def test_read_only_cli_requires_independent_pin(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root/FILE
            raw = encode(fixture())
            path.write_bytes(raw)
            cmd = ['build.py', '--verify-astra63', str(path)]
            for args in (cmd, cmd + [digest(raw + b' ')], cmd + [digest(raw), '--check']):
                with patch.object(sys, 'argv', args), self.assertRaises(SystemExit) as exc:
                    build.main()
                self.assertEqual(exc.exception.code, 2)
            with patch.object(sys, 'argv', cmd + [digest(raw)]), \
                    patch.object(build, 'outputs', side_effect=AssertionError('Must not build')):
                build.main()
            self.assertEqual(list(root.iterdir()), [path])
            self.assertEqual(path.read_bytes(), raw)
